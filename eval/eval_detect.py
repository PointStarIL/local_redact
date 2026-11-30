# -*- coding: utf-8 -*-
r"""מדידת איכות זיהוי מול מודל (מקומי או מרוחק) על מסמכים סינתטיים.

השוואה בין מודלים/פרומפטים = הרצה אחת לכל יעד והשוואת P/R.
דורש משתני סביבה: GEMMA_BASE_URL, GEMMA_MODEL, LMSTUDIO_API_KEY (ולמרוחק גם REDACT_REMOTE=1).

  .venv\Scripts\python.exe eval\eval_detect.py [--json]

הדוח: recall (כמה מהרגיש נתפס), precision, ופסילות (must_not = ישויות שאסור לסמן).
recall הוא המדד הקריטי: פספוס = דליפה. precision = יותר מדי טשטוש.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "redact", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "redact", "references"))

import detect_entities as de          # noqa: E402
from sanitize import Sanitizer        # noqa: E402
from _common import normalize_heb     # noqa: E402


def covered(gold_text, found):
    g = normalize_heb(gold_text)
    return any(g and (g in normalize_heb(f) or normalize_heb(f) in g) for f in found)


def run(cases):
    rows = []
    remote = de._remote_mode()
    for c in cases:
        sanitizer = Sanitizer(c.get("names")) if remote else None
        profile = de.build_profile(c["text"], sanitizer) if remote else None
        ents = de.detect_page(c["text"], sanitizer=sanitizer, profile=profile)
        found = [e["text"] for e in ents]
        # רגיל: הפרופיל גם מוסיף צורות שנצרבות ע"י map_boxes — נחשבות כזיהוי
        if profile:
            found += [f for p in profile for f in p["forms"]]
        gold = c["gold"]
        hit = [g for g in gold if covered(g["text"], found)]
        miss = [g for g in gold if g not in hit]
        # נחשבת "שגויה": ישות שנמצאה, אינה בזהב, ושייכת ל-must_not
        bad = [f for f in found if any(normalize_heb(m) in normalize_heb(f) for m in c.get("must_not", []))]
        extra = [f for f in found if not any(covered(g["text"], [f]) for g in gold)]
        rows.append({"id": c["id"], "recall": len(hit) / max(1, len(gold)),
                     "missed": [m["text"] for m in miss], "forbidden": bad,
                     "extra": extra, "found": len(found)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gold", default=os.path.join(ROOT, "eval", "gold_synthetic.json"))
    args = ap.parse_args()
    with open(args.gold, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    rows = run(cases)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    tot = sum(len(c["gold"]) for c in cases)
    got = sum(round(r["recall"] * len(c["gold"])) for r, c in zip(rows, cases))
    print(f"מצב: {'מרוחק' if de._remote_mode() else 'מקומי'} | recall כולל: {got}/{tot}")
    for r in rows:
        print(f"- {r['id']}: recall={r['recall']:.0%} פוספס={r['missed']} "
              f"אסור-שסומן={r['forbidden']} עודף={r['extra']}")


if __name__ == "__main__":
    main()
