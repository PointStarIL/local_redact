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
    assert rec["card"]["family"][1] == {"name": "אורי", "relation": "", "id_number": "", "phones": []}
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
    payload = server._client_payload(cid)
    texts = {e["text"]: e for e in payload["entries"]}
    assert texts["אלון שקד"]["tag"] == "[שם הלקוח]" and texts["אלון שקד"]["certain"]
    assert texts["הדס שקד"]["tag"] == "[שם אשתו]"
    assert not texts["אלון"]["certain"] and texts["031258742"]["category"] == "ISRAELI_ID"
    server._store().add_public("*6050")
    assert "*6050" in server._with_public("04-1")
    assert app.post("/api/clients", json={"card": {}}).status_code == 400
    assert app.post("/api/job", json={"paths": ["x.pdf"], "client_id": "nope"}).status_code == 404
    assert app.delete(f"/api/clients/{cid}").get_json()["ok"]


# כרטיס תיק בדוי, במבנה של כרטיסי התיק במשרד
FAKE_CARD_MD = """# רותם בן-דוד - 77

נפתח: 2026-01-05 | עודכן: 2026-11-20

הכרטיס מסכם את החומר שהתקבל עד 20.11.26.

## פרטי התיק
- מקור התיק: הסיוע המשפטי מחוז דמה; מספר תיק סיוע 1234567; כתב מינוי מיום 5.1.26
- עו"ד מטפל בסיוע: עו"ד נועה פלד. החתומה על המינוי: עו"ד נועה פלד
- מספר תיק פנימי: 77
- מספר תיק בבית הדין: ב"ל 11111-02-26 (בן-דוד נ' המוסד)
- מספר תיק בביטוח לאומי: טרם ידוע
- סניף: חולון
- עורך הדין המטפל במשרד: טרם ידוע
- הלקוחה: רותם בן-דוד, ת"ז 000000018
- טלפון: 050-0000001
- דואר אלקטרוני: rotem.fake@example.com
- כתובת: הזית 4, דירה 2, עיר-דמה, מיקוד 1234567

## מועדים קריטיים
- מועד דיון: 1.3.27 לפני כב' השופטת דמה כהן

## משימות פתוחות
- לבקש חוות דעת מד"ר אבי רופא
"""


def test_case_card():
    root = os.path.join(TMP, "לקוחות", "רותם בן-דוד - 77")
    os.makedirs(os.path.join(root, "00_ריכוז"))
    os.makedirs(os.path.join(root, "03_כתבי טענות"))
    with open(os.path.join(root, "00_ריכוז", "כרטיס התיק.md"), "w", encoding="utf-8") as f:
        f.write(FAKE_CARD_MD)
    doc = os.path.join(root, "03_כתבי טענות", "ערעור.pdf")
    open(doc, "wb").close()

    card, src = cl.import_from_path(doc)            # מסמך בתוך תת-תיקייה
    assert src.endswith("כרטיס התיק.md")
    assert card["full_name"] == "רותם בן-דוד" and card["id_number"] == "000000018"
    assert card["phones"] == ["050-0000001"] and card["emails"] == ["rotem.fake@example.com"]
    assert card["addresses"] == ["הזית 4, דירה 2, עיר-דמה, מיקוד 1234567"]
    assert card["case_numbers"] == ["77", 'ב"ל 11111-02-26']
    assert card["folder"] == root
    terms = cl.client_terms(card)
    allt = " | ".join(terms["certain"] + terms["ambiguous"])
    for other in ["נועה", "פלד", "חולון", "אבי", "רופא", "דמה כהן"]:   # צדדים אחרים לא נכנסים
        assert other not in allt, other
    assert "הזית 4" in terms["certain"] and "1234567" in terms["certain"]

    # זיהוי לקוח קיים לפי התיקייה
    st = cl.ClientStore(os.path.join(TMP, "s3"))
    cid = st.save(card)
    assert st.find_match(card) == cid
    assert cl.import_from_path(os.path.join(TMP, "אחר")) == (None, None)


if __name__ == "__main__":
    test_store()
    test_terms()
    test_server()
    test_case_card()
    print("OK — כרטיס לקוח: אחסון מוצפן, כתיבים שונים, ו-API.")
