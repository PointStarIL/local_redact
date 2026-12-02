# -*- coding: utf-8 -*-
r"""הקובץ המושחר מועתק לתיקייה של הקובץ המקורי (תיקיית הלקוח), כולל בהשחרה מחדש.

הרצה:  .venv\Scripts\python.exe -m pytest tests\test_deliver.py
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


def _w(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _burned(job, fn):
    """מדמה את הצריבה: <שם>.redacted.pdf בתיקיית ה-input של העיבוד."""
    p = os.path.join(job.input, os.path.splitext(fn)[0] + ".redacted.pdf")
    _w(p, b"%PDF redacted " + fn.encode())
    return p


def test_intake_records_sources_and_delivers():
    client = os.path.join(TMP, "לקוח א")
    _w(os.path.join(client, "מכתב.pdf"), b"orig1")
    _w(os.path.join(client, "רפואי", "סיכום.pdf"), b"orig2")
    _w(os.path.join(client, "ישן.redacted.pdf"), b"old output")   # לא נקלט שוב
    job = core.new_job("1100000000001")
    assert core._intake(job, [client]) == 2
    src = core.read_sources(job)
    assert src["סיכום.pdf"] == os.path.join(client, "רפואי", "סיכום.pdf")

    res = core.deliver_results(job, [_burned(job, "מכתב.pdf"), _burned(job, "סיכום.pdf")])
    assert res == [os.path.join(client, "מכתב.redacted.pdf"),
                   os.path.join(client, "רפואי", "סיכום.redacted.pdf")]
    with open(res[1], "rb") as f:
        assert f.read() == "%PDF redacted סיכום.pdf".encode()
    with open(os.path.join(client, "מכתב.pdf"), "rb") as f:     # המקור לא נוגע
        assert f.read() == b"orig1"
    # הרצה שנייה מחליפה את הקובץ המושחר הקודם
    res2 = core.deliver_results(job, [_burned(job, "מכתב.pdf")])
    assert res2 == res[:1]


def test_unknown_source_stays_in_job():
    job = core.new_job("1100000000002")
    core.write_sources(job, {})
    r = _burned(job, "x.pdf")
    assert core.deliver_results(job, [r]) == [r]


def test_rerun_delivers_to_original_folder():
    st = cl.ClientStore(os.path.join(TMP, "store"))
    cid = st.save({"full_name": "תמי אביטל"})
    client = os.path.join(TMP, "לקוח ב")
    orig = os.path.join(client, "תיק", "א.pdf")
    _w(orig, b"orig")
    # עיבוד ישן (לפני 0.0.14, בלי sources.json) שנבחרה בו תיקייה שלמה
    old = core.new_job("1100000000003")
    _w(os.path.join(old.input, "א.pdf"), b"copy")
    key = dm._doc_key("א.pdf")
    _w(os.path.join(old.out, key, "pages", "page_0001.png"), b"\x89PNG")
    _w(os.path.join(old.out, key, "words.tsv"), b"page\n")
    dm._write_manifest(old.out, {"root": old.input, "documents": [
        {"key": key, "filename": "א.pdf", "rel_path": "א.pdf", "pages": 1}]})
    st.add_documents(cid, [client], "1100000000003")
    item = dm.list_documents(st, cid)[0]

    new = core.new_job("1100000000004")
    dm.prepare_rerun(st, cid, [item["id"]], new)
    assert core.read_sources(new) == {"א.pdf": orig}
    res = core.deliver_results(new, [_burned(new, "א.pdf")])
    assert res == [os.path.join(client, "תיק", "א.redacted.pdf")]
    with open(os.path.join(new.dir, "sources.json"), encoding="utf-8") as f:
        assert json.load(f)


if __name__ == "__main__":
    test_intake_records_sources_and_delivers()
    test_unknown_source_stays_in_job()
    test_rerun_delivers_to_original_folder()
    print("OK")
