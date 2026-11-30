# -*- coding: utf-8 -*-
r"""כרטיס לקוח: אחסון מוצפן, גזירת כתיבים, ושילוב בבקשת השחרה.

הרצה:  .venv\Scripts\python.exe tests\test_clients.py
"""
import os
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP          # לפני import של core

from backend import clients as cl  # noqa: E402

CARD = {
    "full_name": "אלון שקד",
    "aliases": "שקדי",
    "id_number": "031258742",
    "birth_date": "3.4.1979",
    "addresses": ["הדקל 17, רמת גן"],
    "phones": ["052-5550147"],
    "emails": ["alon.shaked@example.com"],
    "family": [{"name": "הדס שקד", "relation": "אשתו"}, "אורי"],
    "case_numbers": ["54321-08-25"],
}


def test_store():
    st = cl.ClientStore(os.path.join(TMP, "s1"))
    cid = st.save(CARD)
    rec = st.get(cid)
    assert rec["card"]["full_name"] == "אלון שקד"
    assert rec["card"]["aliases"] == ["שקדי"]
    assert rec["card"]["family"][1] == {"name": "אורי", "relation": ""}
    # שום פרט גלוי בקובץ המסד
    raw = open(st.db_path, "rb").read()
    for secret in ["אלון", "031258742", "alon.shaked", "הדקל"]:
        assert secret.encode("utf-8") not in raw, secret
    # מסמכים
    st.add_documents(cid, [r"C:\תיקים\שקד\ערר.pdf"], "job1")
    assert st.documents(cid)[0]["path"].endswith("ערר.pdf")
    assert st.list()[0]["documents"] == 1
    # עדכון ומחיקה
    st.save(dict(CARD, full_name="אלון שקד-לוי"), cid)
    assert st.get(cid)["card"]["full_name"] == "אלון שקד-לוי"
    # מפתח אחר לא פותח
    other = cl.ClientStore(os.path.join(TMP, "s2"))
    with sqlite3.connect(st.db_path) as c:
        blob = c.execute("SELECT blob FROM clients").fetchone()[0]
    try:
        other._dec(blob, cid)
        raise AssertionError("פוענח במפתח אחר")
    except Exception as e:  # noqa: BLE001
        assert not isinstance(e, AssertionError)
    assert st.delete(cid) and st.get(cid) is None and st.documents(cid) == []
    # שם חובה
    try:
        st.save({"id_number": "1"})
        raise AssertionError("נשמר בלי שם")
    except ValueError:
        pass


def test_terms():
    t = cl.client_terms(CARD)
    c, a = set(t["certain"]), set(t["ambiguous"])
    assert {"אלון שקד", "הדס שקד"} <= c
    assert {"אלון", "שקד", "אורי", "שקדי", "הדס"} <= a
    assert {"031258742", "03125874-2", "31258742"} <= c
    assert {"3.4.1979", "03/04/1979", "1979-04-03", "3.4.79"} <= c
    assert {"0525550147", "052-555-0147", "+972525550147"} <= c
    assert "alon.shaked@example.com" in c and "הדקל 17, רמת גן" in c
    assert "54321-08-25" not in c | a                    # מספר תיק לשיוך בלבד
    assert not (c & a)


def test_server():
    from backend import server
    app = server.app.test_client()
    r = app.post("/api/clients", json={"card": CARD}).get_json()
    cid = r["id"]
    lst = app.get("/api/clients").get_json()["clients"]
    assert lst[0]["full_name"] == "אלון שקד"
    rec = app.get(f"/api/clients/{cid}").get_json()
    assert "031258742" in rec["terms"]["certain"]
    text = server._with_client_terms(rec, "מונח ידני")
    assert "אלון שקד" in text and text.endswith("מונח ידני")
    assert app.post("/api/clients", json={"card": {}}).status_code == 400
    assert app.post("/api/job", json={"paths": ["x.pdf"], "client_id": "nope"}).status_code == 404
    assert app.delete(f"/api/clients/{cid}").get_json()["ok"]


if __name__ == "__main__":
    test_store()
    test_terms()
    test_server()
    print("OK — כרטיס לקוח: אחסון מוצפן, כתיבים שונים, ו-API.")
