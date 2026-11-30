#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
map_boxes.py — שלב 3: מיפוי ישויות למיקומים (bounding boxes) לפי ה-TSV.

מקורות הישויות:
  - Gemma  : entities.json (כאשר engine ב-{gemma, both})
  - regex  : תבניות מובנות (כאשר engine ב-{regex, both}) — ראה references/redaction-patterns.md
  - names  : רשימת מונחים לכפיית השחרה
מחסיר מונחי allowlist. מפיק redaction_plan.json (מקומי, רגיש).
"""

import os
import re
import sys
import json
import argparse

from _common import (
    read_tsv, rows_by_page, group_lines, find_entity_boxes, find_entity_spans,
    _bbox, eprint, normalize_heb, similar,
)

# ---- תבניות regex (מנוע ה-fallback) ----
PHONE_RE = re.compile(r"(?:\+?972[-\s.]?|0)(?:\d[-\s.]?){7,9}\d")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
IBAN_RE = re.compile(r"IL\d{2}(?:[\s]?\d){16,20}", re.IGNORECASE)
CREDIT_RE = re.compile(r"\b\d{4}[-\s]\d{4}[-\s]\d{4}[-\s]\d{2,4}\b")
PLATE_RE = re.compile(r"\b\d{2,3}-\d{2,3}-\d{2,3}\b")
DATE_RE = re.compile(r"\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
ID_CANDIDATE_RE = re.compile(r"\d{5,9}")
# תוויות ת"ז — בודקים נוכחות מילת-מפתח בלבד (עמיד לכיוון RTL: "מספר זהות" מופיע
# בשורה המשוחזרת כ-"זהות מספר", לכן לא מסתמכים על סדר המילים).
ID_LABEL_RE = re.compile(r'(זהות|תעודת|ת["״\'.\s]?ז|ז["״\'.\s]?ת)')


def israeli_id_valid(num):
    s = "".join(ch for ch in num if ch.isdigit())
    if not (5 <= len(s) <= 9):
        return False
    s = s.zfill(9)
    total = 0
    for i, ch in enumerate(s):
        d = int(ch) * (1 if i % 2 == 0 else 2)
        total += d if d < 10 else d - 9
    return total % 10 == 0


def read_terms(path):
    if not path or not os.path.isfile(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            t = line.strip()
            if t and not t.startswith("#"):
                out.append(t)
    return out


def _builtin_allowlist():
    """רשימת היתר מובנית (מספרים ציבוריים) — references/public_allowlist.txt."""
    p = os.path.join(os.path.dirname(__file__), "..", "references", "public_allowlist.txt")
    return read_terms(os.path.abspath(p))


def _line_string(line):
    """מחזיר (text, spans) — מחרוזת השורה וטווחי התווים של כל מילה."""
    parts = []
    spans = []
    pos = 0
    for r in line:
        w = r["text"]
        spans.append((pos, pos + len(w)))
        parts.append(w)
        pos += len(w) + 1  # רווח מפריד
    return " ".join(parts), spans


def _rows_in_span(line, spans, a, b):
    return [line[i] for i, (s, e) in enumerate(spans) if s < b and e > a]


def regex_boxes(lines, enable_dates=False):
    """מפיק תיבות regex לשורות עמוד. מחזיר רשימת (box, category, value)."""
    results = []

    def add(rows, category, value):
        if rows:
            results.append((_bbox(rows), category, value))

    for line in lines:
        text, spans = _line_string(line)

        for m in PHONE_RE.finditer(text):
            digits = sum(ch.isdigit() for ch in m.group())
            if digits >= 9:
                add(_rows_in_span(line, spans, m.start(), m.end()), "PHONE", m.group())
        for m in EMAIL_RE.finditer(text):
            add(_rows_in_span(line, spans, m.start(), m.end()), "EMAIL", m.group())
        for m in IBAN_RE.finditer(text):
            add(_rows_in_span(line, spans, m.start(), m.end()), "IBAN", m.group())
        for m in CREDIT_RE.finditer(text):
            add(_rows_in_span(line, spans, m.start(), m.end()), "CREDIT_CARD", m.group())
        for m in PLATE_RE.finditer(text):
            add(_rows_in_span(line, spans, m.start(), m.end()), "CAR_PLATE", m.group())
        if enable_dates:
            for m in DATE_RE.finditer(text):
                add(_rows_in_span(line, spans, m.start(), m.end()), "DATE", m.group())

        # ת"ז — ספרת ביקורת (8-9 ספרות, כולל בלי אפס מוביל) או תווית סמוכה משני הצדדים
        for m in ID_CANDIDATE_RE.finditer(text):
            digits = m.group()
            a, b = max(0, m.start() - 18), min(len(text), m.end() + 18)
            context = text[a:m.start()] + " " + text[m.end():b]  # לפני ואחרי (RTL)
            has_label = bool(ID_LABEL_RE.search(context))
            valid_id = len(digits) in (8, 9) and israeli_id_valid(digits)
            if valid_id or has_label:
                add(_rows_in_span(line, spans, m.start(), m.end()), "ISRAELI_ID", digits)

    return results


# ---- השחרה לפי מופע ----
# המודל מחזיר לכל ישות גם context (הישות + המילים סביבה). כשאותה מחרוזת מופיעה בעמוד
# כמה פעמים ("אלון" הלקוח לעומת "עץ אלון"), משחירים רק את המופע שה-context שלו תואם.
# אם אי אפשר להכריע (אין context, או שאף מופע לא תואם) — משחירים את כל המופעים,
# כי עדיף להשחיר יותר מדי מאשר לפספס.

CONTEXT_WINDOW = 4   # כמה מילים מכל צד של המופע נבדקות מול ה-context
_TAG_TOKEN_RE = re.compile(r"[\[\]]")   # תגיות חיטוי ([שם-1], [טלפון]) — לא מילות הקשר


def _context_words(context, entity_text):
    """מילות ה-context שאינן חלק מהישות עצמה ואינן תגיות חיטוי, מנורמלות."""
    ent_words = [normalize_heb(w) for w in (entity_text or "").split()]
    ent_words = [w for w in ent_words if w]
    out = []
    for tok in (context or "").split():
        if _TAG_TOKEN_RE.search(tok):
            continue
        w = normalize_heb(tok)
        if len(w) < 2:
            continue
        # מילה של הישות (גם עם אות שימוש: "ואלון", "לאלון") אינה מילת הקשר
        if any(w == e or (len(e) >= 3 and w.endswith(e) and len(w) - len(e) <= 3)
               for e in ent_words):
            continue
        out.append(w)
    return out


def _word_match(a, b):
    return a == b or (min(len(a), len(b)) >= 3 and similar(a, b) >= 0.8)


def _span_score(line, i, j, ctx_words, window=CONTEXT_WINDOW):
    near = [normalize_heb(r["text"]) for r in line[max(0, i - window):i] + line[j + 1:j + 1 + window]]
    near = [w for w in near if w]
    return sum(1 for c in ctx_words if any(_word_match(c, w) for w in near))


def pick_spans(entity_text, context, lines, threshold=0.82):
    """המופעים של entity_text בעמוד שה-context מצביע עליהם.
    מחזיר (spans, resolved): resolved=False => לא הוכרע, והוחזרו כל המופעים."""
    spans = find_entity_spans(entity_text, lines, threshold)
    ctx_words = _context_words(context, entity_text)
    if len(spans) <= 1 or not ctx_words:
        return spans, len(spans) <= 1
    scored = [(_span_score(lines[li], i, j, ctx_words), (li, i, j)) for li, i, j in spans]
    best = max(sc for sc, _ in scored)
    if best == 0:
        return spans, False
    return [sp for sc, sp in scored if sc == best], True


def _ambiguous_term(term):
    """מילה אחת בלי ספרות ("אלון", "חיים") — יכולה להיות גם מילה רגילה.
    במצב מופעים לא מחילים אותה על כל המסמך, רק במקום שהמודל הצביע עליו."""
    t = (term or "").strip()
    return len(t.split()) == 1 and not any(ch.isdigit() for ch in t)


def _overlap_ratio(a, b):
    ax2, ay2 = a["left"] + a["width"], a["top"] + a["height"]
    bx2, by2 = b["left"] + b["width"], b["top"] + b["height"]
    ix = max(0, min(ax2, bx2) - max(a["left"], b["left"]))
    iy = max(0, min(ay2, by2) - max(a["top"], b["top"]))
    inter = ix * iy
    if inter == 0:
        return 0.0
    return inter / min(a["width"] * a["height"], b["width"] * b["height"])


def _dedupe(items):
    """items: list of dict {left,top,width,height,category,value}. ממזג חופפים."""
    kept = []
    for it in sorted(items, key=lambda x: -x["width"] * x["height"]):
        if any(_overlap_ratio(it, k) > 0.6 for k in kept):
            continue
        kept.append(it)
    return kept


def map_document(out_dir, doc, engine="both", names=None, allowlist=None,
                 enable_dates=False, threshold=0.82):
    doc_dir = os.path.join(out_dir, doc["key"])
    tsv_path = os.path.join(doc_dir, "words.tsv")
    if not os.path.isfile(tsv_path):
        raise FileNotFoundError(f"חסר words.tsv עבור {doc['filename']}")

    rows = read_tsv(tsv_path)
    pages = rows_by_page(rows)
    names = names or []
    allowlist = (allowlist or []) + _builtin_allowlist()

    use_gemma = engine in ("gemma", "both")
    use_regex = engine in ("regex", "both")

    entities = {}
    profile_terms = []
    occurrence_mode = False
    if use_gemma:
        ent_path = os.path.join(doc_dir, "entities.json")
        if os.path.isfile(ent_path):
            with open(ent_path, "r", encoding="utf-8") as f:
                ent_json = json.load(f)
            entities = ent_json.get("pages", {})
            occurrence_mode = any(e.get("context") for ents in entities.values() for e in ents)
            # פרופיל מהמעבר ההקשרי (מצב מרוחק): כל צורות הכתיבה של הלקוח ובני משפחתו
            for party in ent_json.get("profile", []) or []:
                cat = "EMPLOYER" if party.get("role") == "employer" else "NAME"
                for form in party.get("forms", []):
                    if len(normalize_heb(form)) >= 3:
                        profile_terms.append((form, cat))
            if occurrence_mode:
                profile_terms = [(t, c) for t, c in profile_terms if not _ambiguous_term(t)]
        else:
            eprint(f"  [אזהרה] אין entities.json ל-{doc['filename']} — דילוג על Gemma")

    # פרופגציה בין-עמודית: זהות הלקוח שזוהתה בעמוד אחד (שם/ת"ז/כתובת/חשבון)
    # תוחל על כל העמודים — מכסה מקרים שבהם Gemma פספס מופע בעמוד מסוים.
    propagated = []
    if use_gemma:
        seen = set()
        for ents in entities.values():
            for e in ents:
                if e.get("type") in ("name", "id", "address", "account"):
                    t = (e.get("text") or "").strip()
                    k = normalize_heb(t)
                    if occurrence_mode and _ambiguous_term(t):
                        continue
                    if t and len(k) >= 4 and k not in seen:
                        seen.add(k)
                        propagated.append((t, e.get("type", "other").upper()))

    plan_pages = {}
    counts = {}
    occ_stats = {"resolved": 0, "fallback_all": 0}

    for page_num, page_rows in pages.items():
        lines = group_lines(page_rows)
        items = []

        if use_gemma:
            for ent in entities.get(str(page_num), []):
                spans, resolved = pick_spans(ent["text"], ent.get("context"), lines, threshold)
                if ent.get("context"):
                    occ_stats["resolved" if resolved else "fallback_all"] += 1
                for li, i, j in spans:
                    items.append({**_bbox(lines[li][i:j + 1]),
                                  "category": ent.get("type", "other").upper(),
                                  "value": ent["text"]})
            # החלת הזהות הגלובלית על עמוד זה (dedupe בהמשך מונע כפילות)
            for term, cat in propagated + profile_terms:
                for box in find_entity_boxes(term, lines, threshold):
                    items.append({**box, "category": cat, "value": term})

        if use_regex:
            for box, cat, val in regex_boxes(lines, enable_dates=enable_dates):
                items.append({**box, "category": cat, "value": val})

        for term in names:
            for box in find_entity_boxes(term, lines, threshold):
                items.append({**box, "category": "NAME", "value": term})

        # החסרת allowlist
        if allowlist:
            allow_boxes = []
            for term in allowlist:
                allow_boxes.extend(find_entity_boxes(term, lines, threshold))
            items = [it for it in items
                     if not any(_overlap_ratio(it, ab) > 0.5 for ab in allow_boxes)]

        items = _dedupe(items)
        if items:
            plan_pages[str(page_num)] = items
            for it in items:
                counts[it["category"]] = counts.get(it["category"], 0) + 1

    # ביקורת פערי-מיפוי: ערכים מזהים שזוהו (Gemma/רשימת שמות) אך לא אותרו בשום עמוד.
    mapped_vals = {normalize_heb(str(b["value"]))
                   for boxes in plan_pages.values() for b in boxes}
    intended = {}
    if use_gemma:
        for ents in entities.values():
            for e in ents:
                if e.get("type") in ("name", "id", "address", "account"):
                    t = str(e.get("text", "")).strip()
                    if t:
                        intended[normalize_heb(t)] = t
    for term in (names or []):
        t = str(term).strip()
        if t:
            intended[normalize_heb(t)] = t
    unmapped = sorted({v for k, v in intended.items()
                       if k and len(k) >= 4 and k not in mapped_vals})

    plan = {"key": doc["key"], "filename": doc["filename"],
            "engine": engine, "pages": plan_pages, "unmapped": unmapped,
            "occurrence_mode": occurrence_mode, "occurrences": occ_stats}
    with open(os.path.join(doc_dir, "redaction_plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    total = sum(counts.values())
    return {"total": total, "by_category": counts,
            "pages_with_redactions": len(plan_pages), "unmapped": unmapped,
            "occurrences": occ_stats}


def load_manifest(out_dir):
    with open(os.path.join(out_dir, "manifest.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description="מיפוי ישויות למלבנים")
    ap.add_argument("out_dir")
    ap.add_argument("--engine", choices=["gemma", "regex", "both"], default="both")
    ap.add_argument("--names", default=None)
    ap.add_argument("--allowlist", default=None)
    ap.add_argument("--enable-dates", action="store_true")
    ap.add_argument("--key", default=None)
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out_dir)
    manifest = load_manifest(out_dir)
    docs = manifest["documents"]
    if args.key:
        docs = [d for d in docs if d["key"] == args.key]

    names = read_terms(args.names)
    allowlist = read_terms(args.allowlist)

    print(f"מיפוי מלבנים ל-{len(docs)} מסמכים (engine={args.engine})...")
    for d in docs:
        try:
            meta = map_document(out_dir, d, engine=args.engine, names=names,
                                allowlist=allowlist, enable_dates=args.enable_dates)
            by = ", ".join(f"{k}:{v}" for k, v in meta["by_category"].items()) or "אין"
            print(f"  [OK] {d['filename']} — {meta['total']} מלבנים ({by})")
        except Exception as e:  # noqa: BLE001
            eprint(f"  [שגיאה] {d['filename']}: {e}")


if __name__ == "__main__":
    main()
