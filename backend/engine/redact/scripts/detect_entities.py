#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
detect_entities.py — שלב 2: זיהוי ישויות מול Gemma המקומי.

שולח את טקסט המסמך עמוד-עמוד ל-endpoint התואם-OpenAI, ומבקש רשימת ישויות
מזהות ב-JSON מובנה. כותב entities.json מקומי לכל מסמך.

חוק הברזל: הסקריפט מדבר עם Gemma; המתזמר אינו רואה את הטקסט ולא את פלט Gemma.
"""

import os
import sys
import json
import argparse

from sanitize import Sanitizer, has_tag

from _common import chat_completion, extract_json, eprint, _import_llm_config

SYSTEM_PROMPT = (
    "אתה מנוע לזיהוי פרטים מזהים של הלקוח/התובע/העורר בלבד במסמכים משפטיים בעברית. "
    "קבל טקסט של עמוד אחד, והחזר אך ורק פרטים מזהים ששייכים ללקוח/לתובע/לעורר עצמו "
    "(או לבן/בת זוגו, ילדיו או הוריו) ומופיעים בטקסט מילולית: "
    "שם מלא, שם פרטי או שם משפחה כשהם מתייחסים אליו, מספר תעודת זהות/דרכון, כתובת מגורים, "
    "מספר טלפון פרטי, דוא\"ל פרטי, מספר חשבון בנק/IBAN/כרטיס אשראי. "
    "הכרע לפי ההקשר ולא לפי המילה לבדה: "
    "(1) מילה שהיא גם שם וגם מילה רגילה (למשל חיים, שמחה, אור, טל, ברק, שלום) מסמנים רק כשבהקשר היא שם של אדם; "
    "(2) קבע את תפקידו של כל אדם לפי מה שנאמר עליו (\"העורר\", \"התובע\", \"בנו של\", \"אשתו\", "
    "\"ב\"כ\", \"כב' השופט\", \"ד\"ר\", \"חבר הוועדה\") וסמן רק את הלקוח ובני משפחתו; "
    "(3) כתובת מסמנים רק כשהיא כתובת המגורים של הלקוח, לא כתובת של בית משפט, סניף או משרד. "
    "אל תסמן: שמות של חברי ועדה, רופאים, מומחים, פקידים, שופטים או עורכי דין; "
    "מספרי טלפון/פקס או כתובות אתר של גופים ציבוריים (ביטוח לאומי, בתי דין, לשכות); "
    "תאריכים; סכומי כסף או קצבה; מספרי תיק/ועדה/הליך; מזהי חתימה דיגיטלית; אחוזי נכות. "
    "בשדה text העתק את הרצף בדיוק כפי שהוא מופיע בטקסט, כולל אות שימוש צמודה "
    "(ו/ה/ב/ל/מ/ש/כ) אם יש, ובלי לתקן כתיב. רשום כל צורה שונה פעם אחת. "
    "בשדה context העתק את הישות יחד עם 2-3 המילים שלפניה ו-2-3 המילים שאחריה, בדיוק כפי שהן בטקסט. "
    "אם אותה מחרוזת מופיעה בעמוד כמה פעמים, החזר רשומה נפרדת לכל מופע שמתייחס ללקוח, כל אחת עם ה-context שלה, "
    "ואל תחזיר מופע שאינו מתייחס ללקוח (למשל \"עץ אלון\" כשהלקוח הוא אלון). "
    "תגיות בסוגריים מרובעים (פרטים שכבר הוסתרו לפני השליחה) אינן ישויות; אל תחזיר אותן. "
    "חריג אחד: תגית ממוספרת כמו [טלפון-2], [דוא\"ל-1] או [ת\"ז-3] היא מספר שהוסתר ולא ידוע של מי הוא; "
    "אם לפי ההקשר הוא שייך ללקוח או לבן משפחתו, החזר את התגית עצמה בשדה text, עם type מתאים. "
    "אם הוא של גוף ציבורי, מעסיק, עו\"ד או רופא, אל תחזיר אותו. "
    "החזר JSON תקין במבנה: {\"entities\":[{\"text\":\"...\",\"type\":\"...\",\"context\":\"...\"}]}. "
    "ערכי type אפשריים: name, id, phone, email, address, account. "
    "אל תמציא ערכים שאינם בטקסט. אל תוסיף הסברים מחוץ ל-JSON. "
    "אם אין פרטים מזהים של הלקוח, החזר {\"entities\":[]}."
)

ENTITIES_SCHEMA = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "type": {"type": "string"},
                    # המילים סביב המופע — ההשחרה תחול רק על המופע הזה (map_boxes)
                    "context": {"type": "string"},
                },
                "required": ["text", "type", "context"],
            },
        }
    },
    "required": ["entities"],
}


PROFILE_PROMPT = (
    "אתה מנתח מסמך משפטי בעברית כדי לקבוע מי הלקוח/התובע/העורר ומי האנשים הקשורים אליו. "
    "קבל טקסט של מסמך שלם (העמודים מופרדים בשורת ---עמוד N---). "
    "החזר JSON במבנה: {\"parties\":[{\"role\":\"client|relative|employer\",\"forms\":[\"...\"]}]}. "
    "client = הלקוח/התובע/העורר עצמו. relative = בן/בת זוג, ילד או הורה שלו. "
    "employer = מעסיק או חברה שמזהים את הלקוח. "
    "בשדה forms רשום את כל הצורות שבהן הישות מופיעה מילולית בטקסט: שם מלא, שם פרטי בלבד, "
    "שם משפחה בלבד, ראשי תיבות, כינוי, וצורות עם אותיות שימוש (ל/ה/מ/ב). "
    "אל תכלול שופטים, רופאים, מומחים, פקידים, עורכי דין או גופים ציבוריים. "
    "אל תמציא צורות שאינן בטקסט. אם אין, החזר {\"parties\":[]}."
)

PROFILE_SCHEMA = {
    "type": "object",
    "properties": {
        "parties": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "role": {"type": "string"},
                    "forms": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["role", "forms"],
            },
        }
    },
    "required": ["parties"],
}


def _remote_mode():
    return bool(getattr(_import_llm_config(), "REMOTE", False))


def _load_names(out_dir):
    """names.txt שנכתב על-ידי המתזמר (core._write_terms) — לחיטוי לפני שליחה."""
    for base in (out_dir, os.path.dirname(out_dir)):
        p = os.path.join(base, "names.txt")
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    return []


def _load_client(out_dir):
    """client.json שנכתב על-ידי המתזמר כשנבחר לקוח (כרטיס לקוח). None אם אין."""
    for base in (out_dir, os.path.dirname(out_dir)):
        p = os.path.join(base, "client.json")
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    return None


def _card_hint(client, remote, page_text=None):
    """הקשר מכרטיס הלקוח לפרומפט. במצב מרוחק הפרטים הוודאיים כבר הוחלפו בתגיות,
    ולכן מוסברות רק התגיות והמילים הדו-משמעיות שנשארו גלויות."""
    entries = (client or {}).get("entries") or []
    if not entries:
        return ""
    ambiguous = sorted({e["text"] for e in entries if not e.get("certain")})
    if page_text is not None:   # רק מילים שמופיעות בעמוד הזה — לא שולחים שמות שאינם בטקסט
        ambiguous = [w for w in ambiguous if w in page_text]
    lines = ["", "", "כרטיס הלקוח (ידוע בוודאות):"]
    if remote:
        lines.append("- תגיות כמו [שם הלקוח], [שם אשתו], [ת\"ז הלקוח], [טלפון הלקוח], [כתובת הלקוח] "
                     "מחליפות פרטים של הלקוח ובני משפחתו שכבר הוסתרו. אל תחזיר אותן, אבל השתמש בהן "
                     "כדי לדעת מי הלקוח בטקסט.")
    else:
        names = sorted({e["text"] for e in entries if e.get("certain") and e.get("category") == "NAME"})
        if names:
            lines.append("- שמות הלקוח ובני משפחתו: " + " | ".join(names))
    if ambiguous:
        lines.append("- המילים הבאות הן חלקי שם של הלקוח או בני משפחתו, אבל עשויות להופיע גם כמילה "
                     "רגילה או כשם של אדם אחר: " + " | ".join(ambiguous) + ". "
                     "בכל מופע שלהן בעמוד החלט לפי ההקשר: אם המופע מתייחס ללקוח או לבן משפחתו, "
                     "החזר אותו כישות עם context משלו; אם לא (למשל \"עם שחר\" במובן זריחה, \"עץ גפן\", "
                     "או אדם אחר עם אותו שם משפחה), אל תחזיר אותו.")
    return "\n".join(lines)


def build_profile(doc_text, sanitizer=None):
    """מעבר 1 (מרוחק בלבד): מי הלקוח ובני משפחתו, על כל צורות הכתיבה שלהם.
    מחזיר רשימת {role, forms}. כישלון אינו עוצר את הזיהוי — מחזיר [].
    """
    text = sanitizer.sanitize(doc_text) if sanitizer else doc_text
    if not text.strip():
        return []
    try:
        content = chat_completion(PROFILE_PROMPT, text, schema=PROFILE_SCHEMA)
    except Exception as e:  # noqa: BLE001
        eprint(f"  [אזהרה] בניית פרופיל נכשלה: {e}")
        return []
    obj = extract_json(content)
    out = []
    if isinstance(obj, dict) and isinstance(obj.get("parties"), list):
        for p in obj["parties"]:
            if not isinstance(p, dict):
                continue
            forms = [str(f).strip() for f in (p.get("forms") or [])
                     if isinstance(f, str) and len(f.strip()) >= 2]
            forms = [f for f in forms if not has_tag(f)]
            if forms:
                out.append({"role": str(p.get("role", "client")), "forms": forms})
    return out


def _profile_hint(profile):
    if not profile:
        return ""
    lines = []
    for p in profile:
        lines.append(f"- {p['role']}: " + " | ".join(p["forms"]))
    header = "\n\nהקשר מהמסמך (זהויות שכבר זוהו; סמן כל מופע שלהן בעמוד, בכל צורת כתיבה):\n"
    return header + "\n".join(lines)


def load_manifest(out_dir):
    p = os.path.join(out_dir, "manifest.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def detect_page(page_text, retries=2, sanitizer=None, profile=None, card_hint=""):
    """שולח עמוד ל-Gemma ומחזיר רשימת ישויות. תיקון JSON + retry.

    sanitizer: במצב מרוחק — מחליף מזהים וודאיים ושמות מוכרים בתגיות לפני השליחה.
    profile:   זהויות שזוהו במעבר המסמך; מצורפות כהקשר לפרומפט.
    """
    if not page_text.strip():
        return []
    hint = _profile_hint(profile)
    if sanitizer is not None:
        hint = sanitizer.sanitize(hint)   # גם ההקשר עובר חיטוי לפני היציאה
    prompt = SYSTEM_PROMPT + hint + (card_hint or "")
    if sanitizer is not None:
        page_text = sanitizer.sanitize(page_text)
    last_err = None
    bad_json = False
    for attempt in range(retries + 1):
        try:
            # אחרי תשובה לא תקינה (למשל לולאת רווחים/טאבים בתוך פענוח מוגבל-סכימה)
            # מנסים שוב בלי אכיפת סכימה: המודל כותב JSON תקין בעצמו
            content = chat_completion(prompt, page_text,
                                      schema=None if bad_json else ENTITIES_SCHEMA)
        except Exception as e:  # noqa: BLE001
            last_err = e
            continue
        obj = extract_json(content)
        if not isinstance(obj, dict):
            bad_json = True
        if isinstance(obj, dict) and isinstance(obj.get("entities"), list):
            out = []
            for ent in obj["entities"]:
                if not (isinstance(ent, dict) and ent.get("text")):
                    continue
                text = str(ent["text"]).strip()
                ctx = ent.get("context") if isinstance(ent.get("context"), str) else ""
                if sanitizer is not None and text in sanitizer.tag_values:
                    # המודל קבע שמספר שהוסתר ([טלפון-2]) שייך ללקוח — ממפים חזרה לערך
                    text = sanitizer.tag_values[text]
                    ctx = sanitizer.restore(ctx)
                if has_tag(text):
                    continue
                item = {"text": text, "type": str(ent.get("type", "other"))}
                if ctx.strip():
                    item["context"] = ctx.strip()
                out.append(item)
            return out
    if last_err:
        raise last_err
    return []


def detect_document(out_dir, doc, names=None, client=None):
    """מזהה ישויות למסמך אחד. מחזיר מטא-דאטה (ספירות בלבד)."""
    doc_dir = os.path.join(out_dir, doc["key"])
    txt_path = os.path.join(doc_dir, "text.txt")
    if not os.path.isfile(txt_path):
        raise FileNotFoundError(f"חסר text.txt עבור {doc['filename']}")

    with open(txt_path, "r", encoding="utf-8") as f:
        full = f.read()
    pages = full.split("\f")

    sanitizer = None
    profile = None
    if client is None:
        client = _load_client(out_dir)
    card = (client or {}).get("entries") or []
    remote = _remote_mode()
    if remote:
        # הטקסט יוצא מהמחשב: חיטוי מקומי קודם (פרטי הכרטיס -> תגיות תפקיד)
        sanitizer = Sanitizer(names if names is not None else _load_names(out_dir), card=card)
        if not card:
            # בלי כרטיס: מעבר הקשר על המסמך כולו כדי לגלות מי הלקוח
            doc_text = "\n".join(f"---עמוד {i}---\n{t}" for i, t in enumerate(pages, 1))
            profile = build_profile(doc_text, sanitizer)

    per_page = {}
    counts = {}
    for i, page_text in enumerate(pages, 1):
        ents = detect_page(page_text, sanitizer=sanitizer, profile=profile, card_hint=_card_hint(client, remote, page_text))
        per_page[str(i)] = ents
        for e in ents:
            counts[e["type"]] = counts.get(e["type"], 0) + 1

    with open(os.path.join(doc_dir, "entities.json"), "w", encoding="utf-8") as f:
        json.dump({"key": doc["key"], "pages": per_page,
                   "profile": profile or []}, f, ensure_ascii=False, indent=2)

    meta = {"pages": len(pages), "total": sum(counts.values()), "by_type": counts}
    if sanitizer is not None:
        meta["sanitized"] = dict(sanitizer.stats)
    return meta


def main():
    ap = argparse.ArgumentParser(description="זיהוי ישויות מול Gemma")
    ap.add_argument("out_dir", help="נתיב לתיקיית _ocr_out")
    ap.add_argument("--key", default=None, help="עבד רק מסמך בעל key זה")
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out_dir)
    manifest = load_manifest(out_dir)
    docs = manifest["documents"]
    if args.key:
        docs = [d for d in docs if d["key"] == args.key]

    print(f"זיהוי ישויות ל-{len(docs)} מסמכים מול Gemma...")
    for d in docs:
        try:
            meta = detect_document(out_dir, d)
            by = ", ".join(f"{k}:{v}" for k, v in meta["by_type"].items()) or "אין"
            print(f"  [OK] {d['filename']} — {meta['total']} ישויות ({by})")
        except Exception as e:  # noqa: BLE001
            eprint(f"  [שגיאה] {d['filename']}: {e}")


if __name__ == "__main__":
    main()
