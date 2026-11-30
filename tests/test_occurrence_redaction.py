# -*- coding: utf-8 -*-
r"""השחרה לפי מופע: כשהמודל מחזיר context, רק המופע שלו מושחר.

"אלון" הלקוח מושחר; "עץ אלון" באותו עמוד ובעמוד אחר לא. ישות בלי context
(מודל ישן / מקומי) ממשיכה להשחיר את כל המופעים, וכך גם context שלא תואם לאף מופע.

הרצה:  .venv\Scripts\python.exe tests\test_occurrence_redaction.py
"""
import csv
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "redact", "scripts"))

import map_boxes as mb  # noqa: E402


def _rtl_line(words, page, top):
    """מילים בסדר קריאה (ימין לשמאל) -> שורות TSV עם left יורד, כמו ב-OCR של עברית."""
    rows, x = [], 1000
    for w in words:
        width = 20 * len(w)
        x -= width + 15
        rows.append([page, x, top, width, 30, 95, w])
    return rows


def _make_doc(entities, profile=None):
    out_dir = tempfile.mkdtemp()
    key = "doc1"
    d = os.path.join(out_dir, key)
    os.makedirs(d)
    rows = []
    rows += _rtl_line("העורר אלון טען כי נפגע בעבודה".split(), 1, 100)
    rows += _rtl_line("בחצר המפעל עומד עץ אלון ישן".split(), 1, 200)
    rows += _rtl_line("ליד עץ אלון נמצא המחסן".split(), 2, 100)
    with open(os.path.join(d, "words.tsv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["page", "left", "top", "width", "height", "conf", "text"])
        w.writerows(rows)
    with open(os.path.join(d, "entities.json"), "w", encoding="utf-8") as f:
        json.dump({"key": key, "pages": entities, "profile": profile or []}, f, ensure_ascii=False)
    return out_dir, {"key": key, "filename": "x.pdf"}


def _boxes(out_dir, page):
    plan = json.load(open(os.path.join(out_dir, "doc1", "redaction_plan.json"), encoding="utf-8"))
    return plan["pages"].get(str(page), []), plan


def main():
    # 1. context מצביע על הלקוח -> רק המופע בשורה הראשונה, ובלי פרופגציה לעמוד 2
    out, doc = _make_doc(
        {"1": [{"text": "אלון", "type": "name", "context": "העורר אלון טען כי"}]},
        profile=[{"role": "client", "forms": ["אלון"]}],
    )
    meta = mb.map_document(out, doc, engine="gemma")
    p1, plan = _boxes(out, 1)
    p2, _ = _boxes(out, 2)
    assert len(p1) == 1 and p1[0]["top"] == 100, p1
    assert p2 == [], f"'עץ אלון' בעמוד 2 הושחר: {p2}"
    assert plan["occurrence_mode"] and meta["occurrences"] == {"resolved": 1, "fallback_all": 0}, meta

    # 2. בלי context (מנוע ישן) -> כל המופעים בעמוד, כמו קודם
    out, doc = _make_doc({"1": [{"text": "אלון", "type": "name"}]})
    mb.map_document(out, doc, engine="gemma")
    p1, plan = _boxes(out, 1)
    assert len(p1) == 2 and not plan["occurrence_mode"], p1

    # 3. context שלא תואם לאף מופע -> לא מהמרים: משחירים את כל המופעים
    out, doc = _make_doc({"1": [{"text": "אלון", "type": "name", "context": "מילים שאינן בעמוד"}]})
    meta = mb.map_document(out, doc, engine="gemma")
    p1, _ = _boxes(out, 1)
    assert len(p1) == 2 and meta["occurrences"]["fallback_all"] == 1, (p1, meta)

    # 4. שם מלא (לא דו-משמעי) עדיין מופץ לכל העמודים
    out, doc = _make_doc(
        {"1": [{"text": "אלון", "type": "name", "context": "העורר אלון טען"}]},
        profile=[{"role": "client", "forms": ["עץ אלון"]}],   # צורה רב-מילית: מוחלת בכל מקום
    )
    mb.map_document(out, doc, engine="gemma")
    p2, _ = _boxes(out, 2)
    assert len(p2) == 1, p2

    # 5. רצף רב-מילי לא "בולע" מילה זרה: "שקד ועץ אלון" אינו "אלון שקד"
    from _common import find_entity_spans
    line = [{"text": w} for w in reversed("עץ שקד ועץ אלון".split())]
    assert find_entity_spans("אלון שקד", [line]) == [], find_entity_spans("אלון שקד", [line])
    line = [{"text": w} for w in reversed("העורר אלון שקד טען".split())]
    assert len(find_entity_spans("אלון שקד", [line])) == 1

    print("OK — השחרה לפי מופע: context, נפילה בטוחה לכל המופעים, ופרופגציה רק לצורות חד-משמעיות.")


if __name__ == "__main__":
    main()
