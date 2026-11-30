# -*- coding: utf-8 -*-
r"""כרטיס לקוח במנוע ההשחרה: מצב לכל מלבן (ודאי / לבדיקה / הצעה), תגיות תפקיד,
הכרעת המודל בשם דו-משמעי, טלפון שלא בכרטיס כהצעה, וזיכרון תיקונים.

הרצה:  .venv\Scripts\python.exe tests\test_card_engine.py
"""
import csv
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "redact", "scripts"))
os.environ["APPDATA"] = tempfile.mkdtemp()

import map_boxes as mb  # noqa: E402
from sanitize import Sanitizer  # noqa: E402
from backend import clients as cl  # noqa: E402

CARD = {"full_name": "שחר טל", "phones": ["052-5550147"], "family": [{"name": "גפן טל", "relation": "בתו"}]}


def _rtl_line(words, page, top):
    rows, x = [], 1400
    for w in words:
        width = 20 * len(w)
        x -= width + 15
        rows.append([page, x, top, width, 30, 95, w])
    return rows


def _doc(entities=None):
    out = tempfile.mkdtemp()
    d = os.path.join(out, "doc1")
    os.makedirs(d)
    rows = []
    rows += _rtl_line("אני שחר טל מצהיר כדלקמן".split(), 1, 100)
    rows += _rtl_line("יצאתי מהבית עם שחר בבוקר".split(), 1, 200)
    rows += _rtl_line("בחצר גדלה גפן ישנה".split(), 1, 300)
    rows += _rtl_line("בתי גפן למדה בבית".split(), 1, 400)
    rows += _rtl_line("טלפון המוקד 03-5550123 וטלפון שלי 052-5550147".split(), 1, 500)
    with open(os.path.join(d, "words.tsv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["page", "left", "top", "width", "height", "conf", "text"])
        w.writerows(rows)
    if entities is not None:
        with open(os.path.join(d, "entities.json"), "w", encoding="utf-8") as f:
            json.dump({"key": "doc1", "pages": entities, "profile": []}, f, ensure_ascii=False)
    return out, {"key": "doc1", "filename": "x.pdf"}


def _boxes(out):
    plan = json.load(open(os.path.join(out, "doc1", "redaction_plan.json"), encoding="utf-8"))
    return plan["pages"].get("1", [])


def _status(boxes, top, value):
    dg = lambda v: "".join(ch for ch in v if ch.isdigit())  # noqa: E731
    st = [b["status"] for b in boxes if b["top"] == top and
          (value in b["value"] or (dg(value) and dg(value) == dg(b["value"])))]
    assert st, (top, value, [(b["top"], b["value"], b["status"]) for b in boxes])
    return st[0]


def main():
    client = cl.engine_payload(CARD)

    # 1. עם מודל: "גפן" בתו מאושרת, "עם שחר" ו"גפן ישנה" לא -> הצעה; טלפון מוקד -> הצעה
    ents = {"1": [{"text": "גפן", "type": "name", "context": "בתי גפן למדה"}]}
    out, doc = _doc(ents)
    mb.map_document(out, doc, engine="both", client=client)
    bx = _boxes(out)
    assert _status(bx, 100, "שחר טל") == "certain"
    assert _status(bx, 200, "שחר") == "suggested"
    assert _status(bx, 300, "גפן") == "suggested"
    assert _status(bx, 400, "גפן") == "certain"
    assert _status(bx, 500, "052-5550147") == "certain"
    assert _status(bx, 500, "03-5550123") == "suggested"

    # 2. בלי מודל (regex בלבד): שם דו-משמעי מושחר בכל מקום, אבל "לבדיקה"
    out, doc = _doc(None)
    mb.map_document(out, doc, engine="regex", client=client)
    bx = _boxes(out)
    assert _status(bx, 200, "שחר") == "review" and _status(bx, 300, "גפן") == "review"

    # 3. זיכרון תיקונים: "גפן" בהקשר "גדלה ... ישנה" בוטל בעבר -> הצעה; "בתי גפן" לא נפגע
    st = cl.ClientStore(os.path.join(os.environ["APPDATA"], "s"))
    cid = st.save(CARD)
    boxes = [dict(b, id=f"D:{i}") for i, b in enumerate(bx)]
    gefen_tree = next(b for b in boxes if b["top"] == 300)
    call_center = next(b for b in boxes if "03-5550123" in b["value"])
    learned = cl.learn_from_review(st, cid, boxes, [gefen_tree["id"], call_center["id"]])
    assert learned["keep"] == 1 and learned["public"] == 0     # טלפון שכבר "הצעה" לא נלמד
    out, doc = _doc(None)
    mb.map_document(out, doc, engine="regex",
                    client=cl.engine_payload(CARD, st.keep_rules(cid)))
    bx = _boxes(out)
    assert _status(bx, 300, "גפן") == "suggested" and _status(bx, 400, "גפן") == "review"

    # 4. הצעה שהמשתמש סימן (טלפון שלא בכרטיס) נכנסת לכרטיס; ודאי שבוטל -> רשימה ציבורית
    boxes = [{"id": "a", "category": "PHONE", "value": "03-5550123", "status": "suggested", "ctx": []},
             {"id": "b", "category": "EMAIL", "value": "hr@example.org", "status": "review", "ctx": []}]
    learned = cl.learn_from_review(st, cid, boxes, ["b"])
    assert learned == {"public": 1, "keep": 0, "card": 1}
    assert "03-5550123" in st.get(cid)["card"]["phones"] and "hr@example.org" in st.public_values()

    # 5. תגיות תפקיד בחיטוי: הפרטים הוודאיים מוסתרים, השם הדו-משמעי נשאר גלוי למודל
    san = Sanitizer(card=client["entries"])
    t = san.sanitize("אני שחר טל, טלפון 052-5550147. בתי גפן טל. יצאתי עם שחר.")
    assert "[שם הלקוח]" in t and "[טלפון הלקוח]" in t and "[שם בתו]" in t, t
    assert "052" not in t and "עם שחר" in t, t

    # 6. צריבה מדלגת על הצעה
    import burn_redactions  # noqa: F401  (רק לוודא שהמודול נטען)
    print("OK — כרטיס במנוע: ודאי/לבדיקה/הצעה, הכרעת מודל, תגיות תפקיד וזיכרון תיקונים.")


if __name__ == "__main__":
    main()
