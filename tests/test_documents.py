# -*- coding: utf-8 -*-
r"""ניהול מסמכים קיימים של לקוח: רשימה, השחרה מחדש עם OCR שמור, מחיקה.

הרצה:  .venv\Scripts\python.exe -m pytest tests\test_documents.py
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP          # לפני import של core

from backend import core, clients as cl, documents as dm  # noqa: E402


def _fake_job(job_id, files, source_dir, redacted=()):
    """בונה תיקיית משימה כאילו עברה OCR (ואולי צריבה)."""
    job = core.new_job(job_id)
    docs = []
    for fn in files:
        with open(os.path.join(job.input, fn), "wb") as f:
            f.write(b"%PDF-1.4 fake " + fn.encode())
        key = dm._doc_key(fn)
        kd = os.path.join(job.out, key)
        os.makedirs(os.path.join(kd, "pages"))
        with open(os.path.join(kd, "pages", "page_0001.png"), "wb") as f:
            f.write(b"\x89PNG" + b"0" * 2000)
        with open(os.path.join(kd, "words.tsv"), "w", encoding="utf-8") as f:
            f.write("page\tleft\ttop\twidth\theight\tconf\ttext\n1\t1\t1\t5\t5\t90\tשלום\n")
        with open(os.path.join(kd, "redaction_plan.json"), "w", encoding="utf-8") as f:
            json.dump({"pages": {"1": [{"left": 1}]}}, f)
        docs.append({"key": key, "filename": fn, "rel_path": fn, "pages": 1,
                     "status": "done", "ocr": {"method": "tesseract"}})
        if fn in redacted:
            with open(os.path.splitext(os.path.join(job.input, fn))[0] + ".redacted.pdf", "wb") as f:
                f.write(b"%PDF redacted")
        with open(os.path.join(source_dir, fn), "wb") as f:
            f.write(b"orig")
    dm._write_manifest(job.out, {"root": job.input, "documents": docs})
    return job


def _setup(name):
    st = cl.ClientStore(os.path.join(TMP, name))
    cid = st.save({"full_name": "תמי אביטל"})
    src = os.path.join(TMP, name + "_src")
    os.makedirs(src)
    return st, cid, src


def test_list_rerun_delete():
    st, cid, src = _setup("a")
    j1 = _fake_job("1000000000001", ["א.pdf", "ב.pdf"], src, redacted=("א.pdf",))
    st.add_documents(cid, [os.path.join(src, "א.pdf"), os.path.join(src, "ב.pdf")], "1000000000001")
    j2 = _fake_job("1000000000002", ["א.pdf"], src)
    st.add_documents(cid, [src], "1000000000002")          # נבחרה תיקייה שלמה

    items = dm.list_documents(st, cid)
    assert len(items) == 3
    by = {(it["job_id"], it["filename"]): it for it in items}
    a1 = by[("1000000000001", "א.pdf")]
    assert a1["state"] == "redacted" and a1["redacted"].endswith("א.redacted.pdf")
    assert a1["has_ocr"] and a1["source_exists"] and a1["size"] > 2000
    assert by[("1000000000001", "ב.pdf")]["state"] == "ocr"
    assert by[("1000000000002", "א.pdf")]["source"] == src

    # השחרה מחדש: שני מסמכים באותו שם משתי הרצות — שניהם נכנסים, בלי OCR
    new = core.new_job("1000000000003")
    sources = dm.prepare_rerun(st, cid, [a1["id"], by[("1000000000002", "א.pdf")]["id"]], new)
    man = dm._read_manifest(new.out)
    names = sorted(d["filename"] for d in man["documents"])
    assert names == ["א (2).pdf", "א.pdf"]
    assert man["root"] == os.path.abspath(new.input)
    for d in man["documents"]:
        kd = os.path.join(new.out, d["key"])
        assert d["key"] == dm._doc_key(d["filename"])
        assert os.path.isfile(os.path.join(kd, "pages", "page_0001.png"))
        assert os.path.isfile(os.path.join(kd, "words.tsv"))
        assert not os.path.exists(os.path.join(kd, "redaction_plan.json"))   # נבנה מחדש
        assert d["rerun_of"]
    assert os.path.join(src, "א.pdf") in sources

    # מחיקה: מסמך מושחר אחד מתוך הרצה עם שניים
    res = dm.delete_documents(st, cid, [a1["id"]])
    assert res["deleted"] == 1 and res["freed"] > 2000
    assert not os.path.exists(os.path.join(j1.input, "א.redacted.pdf"))
    assert not os.path.exists(os.path.join(j1.out, a1["key"]))
    assert os.path.isfile(os.path.join(src, "א.pdf"))               # המקור לא נוגע
    # ההרצה החוזרת לא נפגעה (קישור קשיח / העתקה)
    for d in dm._read_manifest(new.out)["documents"]:
        assert os.path.isfile(os.path.join(new.out, d["key"], "pages", "page_0001.png"))
    left = {it["filename"] for it in dm.list_documents(st, cid) if it["job_id"] == "1000000000001"}
    assert left == {"ב.pdf"}

    # מחיקת המסמך האחרון בהרצה: כל תיקיית ההרצה והשורות שלה נמחקות
    b1 = next(it for it in dm.list_documents(st, cid) if it["job_id"] == "1000000000001")
    dm.delete_documents(st, cid, [b1["id"]])
    assert not os.path.exists(j1.dir)
    assert all(r["job_id"] != "1000000000001" for r in st.document_rows(cid))
    assert os.path.isdir(j2.dir)


def test_missing_and_guards():
    st, cid, src = _setup("b")
    st.add_documents(cid, [os.path.join(src, "x.pdf")], "1000000000009")   # אין תיקייה
    items = dm.list_documents(st, cid)
    assert len(items) == 1 and items[0]["state"] == "missing" and not items[0]["has_ocr"]
    new = core.new_job("1000000000010")
    try:
        dm.prepare_rerun(st, cid, [items[0]["id"]], new)
        assert False, "rerun without OCR must fail"
    except dm.DocError:
        pass
    try:
        dm.delete_documents(st, cid, ["1000000000009:../../etc"])
        assert False
    except dm.DocError:
        pass
    dm.delete_documents(st, cid, [items[0]["id"]])
    assert dm.list_documents(st, cid) == []

    # מסמך בעיבוד פעיל לא נמחק
    _fake_job("1000000000011", ["c.pdf"], src)
    st.add_documents(cid, [os.path.join(src, "c.pdf")], "1000000000011")
    core.get_job("1000000000011").status = "running"
    it = dm.list_documents(st, cid)[0]
    assert it["busy"]
    try:
        dm.delete_documents(st, cid, [it["id"]])
        assert False
    except dm.DocError:
        pass
    assert dm._job_paths("1000000000011")
    try:
        dm._job_paths("..\\x")
        assert False
    except dm.DocError:
        pass


def test_server_routes():
    from backend import server
    st, cid, src = _setup("c")
    server._STORE = st
    _fake_job("1000000000020", ["d.pdf"], src, redacted=("d.pdf",))
    st.add_documents(cid, [os.path.join(src, "d.pdf")], "1000000000020")
    c = server.app.test_client()
    r = c.get(f"/api/clients/{cid}/documents").get_json()
    assert len(r["documents"]) == 1
    doc_id = r["documents"][0]["id"]
    assert c.post("/api/job/rerun", json={"client_id": cid, "ids": []}).status_code == 400
    assert c.post("/api/job/rerun", json={"client_id": "nope", "ids": [doc_id]}).status_code == 404
    r = c.post(f"/api/clients/{cid}/documents/delete", json={"ids": [doc_id]}).get_json()
    assert r["deleted"] == 1 and r["documents"] == []


if __name__ == "__main__":
    test_list_rerun_delete()
    test_missing_and_guards()
    test_server_routes()
    print("OK")
