# -*- coding: utf-8 -*-
r"""מדידת ההשחרה מקצה לקצה על מסמכי הדמה, לפי רמת איכות ולפי מנוע.

השרשרת זהה לאפליקציה: OCR (או חילוץ שכבת טקסט) → זיהוי → מיפוי למלבנים.
הציון נקבע לפי *מיקום*: האם המלבנים השחורים מכסים בפועל את הפרט בעמוד.
כך נתפסים גם פרטים שה-OCR קרא לא נכון — הם עדיין גלויים בתמונה, כלומר דליפה.

  python eval\eval_quality.py                          # regex + names על כל המסמכים
  python eval\eval_quality.py --engines regex names llm llm+names
  python eval\eval_quality.py --quality scan_poor fax --only 03_affidavit

מנועים:
  regex      ביטויים רגולריים בלבד (ת"ז, טלפון, דוא"ל, IBAN, אשראי, רכב)
  names      regex + שם הלקוח כפי שמשתמש היה מקליד באפליקציה
  llm        regex + מודל שפה (Gemma ב-LM Studio, או השרת המרוחק כש-REDACT_REMOTE=1)
  llm+names  שניהם יחד — המצב המלא באפליקציה
  card       regex + כרטיס הלקוח (client_card בתבניות: מה שכרטיס התיק במשרד מכיל), בלי מודל
  llm+card   מודל + כרטיס לקוח — המצב המלא אחרי שנבחר לקוח באפליקציה

"הצעה" (status=suggested) אינה נצרבת אלא אם המשתמש סימן אותה, ולכן לא נספרת כהשחרה.
העמודה "לבדיקה" = ממוצע מלבנים למסמך שסומנו "לבדיקה" (עבודת הסקירה שנשארת למשתמש).

המדדים (לכל איכות × מנוע):
  recall      אחוז הפרטים שחובה להשחיר שכוסו במלואם (≥85% משטחם). פספוס = דליפה.
  חלקי        כוסו בחלקם בלבד (חלק מהספרות/האותיות עדיין גלוי)
  pattern / context / ambig   recall לפי רמת קושי (ראה eval/synthetic/templates.py)
  OCR         אחוז הפרטים שה-OCR קרא נכון. מתחת לזה אף מנוע טקסטואלי לא יעזור.
  השחרת-יתר   אחוז הפריטים שאסור להשחיר (שופטים, רופאים, מילים רגילות) שהושחרו
  precision   אחוז המלבנים שנפלו על פרט מתויג (חובה או תלוי-מדיניות)

התוצאות נשמרות ב-eval/results/<מנוע>.json ומסוכמות ב-eval/results/report.md.
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL = os.path.join(ROOT, "eval")
SYN = os.path.join(EVAL, "synthetic")
REDACT_SCRIPTS = os.path.join(ROOT, "backend", "engine", "redact", "scripts")
OCR_FOLDER = os.path.join(ROOT, "backend", "engine", "ocr", "scripts", "ocr_folder.py")
sys.path.insert(0, REDACT_SCRIPTS)
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "redact", "references"))

QUALITY_ORDER = ["digital", "scan_good", "scan_poor", "fax", "handwritten"]
QUALITY_HE = {"digital": "דיגיטלי", "scan_good": "סריקה טובה", "scan_poor": "סריקה גרועה",
              "fax": "פקס", "handwritten": "כתב יד"}
DIFFS = ["pattern", "context", "ambig"]
FULL, PARTIAL, KEEP_HIT = 0.85, 0.15, 0.5
PAD = 2   # כמו burn_redactions (ברירת המחדל באפליקציה)


# ------------------------------------------------------------------ OCR
def run_ocr(src_dir, out_dir, reocr):
    man = os.path.join(out_dir, "manifest.json")
    if os.path.isfile(man) and not reocr:
        with open(man, encoding="utf-8") as f:
            m = json.load(f)
        have = {d["filename"] for d in m.get("documents", []) if d.get("ocr")}
        need = {os.path.basename(p) for p in glob.glob(os.path.join(src_dir, "*.pdf"))}
        if need <= have:
            print(f"OCR: משתמש בתוצאות קיימות ({len(have)} מסמכים). --reocr כדי להריץ מחדש.")
            return m
    print("OCR: מריץ את שרשרת ה-OCR של האפליקציה (Tesseract heb+eng)…")
    r = subprocess.run([sys.executable, OCR_FOLDER, src_dir, "--out", out_dir],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise SystemExit("שרשרת ה-OCR נכשלה")
    with open(man, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ גיאומטריה
def page_size(out_dir, key, page):
    from PIL import Image
    p = os.path.join(out_dir, key, "pages", f"page_{page:04d}.png")
    with Image.open(p) as im:
        return im.size


def gold_to_pixels(box, meta, size):
    """תיבה יחסית (של העמוד המקורי) → מצולע (4 פינות) בפיקסלים של תמונת העמוד שאחרי
    העיבוד המקדים (סיבוב 90/180/270 ויישור הטיה, לפי page_meta של המניפסט)."""
    import cv2
    w, h = size
    rot = (meta or {}).get("rotation", 0)
    w0, h0 = (h, w) if rot in (90, 270) else (w, h)   # מידות לפני סיבוב 90/270
    x0, y0, x1, y1 = box[0] * w0, box[1] * h0, box[2] * w0, box[3] * h0
    pts = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], dtype=float)
    if rot == 180:
        pts = np.c_[w0 - pts[:, 0], h0 - pts[:, 1]]
    elif rot == 90:      # cv2.ROTATE_90_CLOCKWISE
        pts = np.c_[h0 - pts[:, 1], pts[:, 0]]
    elif rot == 270:     # cv2.ROTATE_90_COUNTERCLOCKWISE
        pts = np.c_[pts[:, 1], w0 - pts[:, 0]]
    skew = (meta or {}).get("skew", 0.0) or 0.0
    if skew:
        M = cv2.getRotationMatrix2D((w / 2, h / 2), skew, 1.0)
        pts = np.c_[pts, np.ones(4)] @ M.T
    return pts


def plan_mask(plan_boxes, size):
    w, h = size
    m = np.zeros((h, w), dtype=bool)
    for b in plan_boxes:
        if b.get("status") == "suggested":
            continue
        x0, y0 = max(0, b["left"] - PAD), max(0, b["top"] - PAD)
        x1, y1 = min(w, b["left"] + b["width"] + PAD), min(h, b["top"] + b["height"] + PAD)
        m[y0:y1, x0:x1] = True
    return m


def poly_bbox(pts, size):
    w, h = size
    return [int(max(0, pts[:, 0].min())), int(max(0, pts[:, 1].min())),
            int(min(w, np.ceil(pts[:, 0].max()))), int(min(h, np.ceil(pts[:, 1].max())))]


def coverage(mask, pts):
    """איזה חלק משטח הפרט (המצולע המדויק, לא המלבן החוסם) מכוסה במלבנים שחורים."""
    import cv2
    x0, y0, x1, y1 = poly_bbox(pts, (mask.shape[1], mask.shape[0]))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    local = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    cv2.fillPoly(local, [np.round(pts - [x0, y0]).astype(np.int32)], 1)
    area = local.sum()
    if not area:
        return 0.0
    return float((mask[y0:y1, x0:x1] & (local > 0)).sum() / area)


# ------------------------------------------------------------------ OCR נקרא?
def ocr_read(words_by_page, ent, pixboxes, normalize_heb, similar):
    """האם ה-OCR קרא את הפרט: המילים שבתוך התיבה דומות לערך."""
    target = normalize_heb(ent["value"])
    got = []
    for (page, pts) in pixboxes:
        x0, y0, x1, y1 = poly_bbox(pts, (10 ** 6, 10 ** 6))
        for r in words_by_page.get(page, []):
            cx, cy = r["left"] + r["width"] / 2, r["top"] + r["height"] / 2
            if x0 - 4 <= cx <= x1 + 4 and y0 - 4 <= cy <= y1 + 4:
                got.append(r)
    if not got:
        return False
    got.sort(key=lambda r: r["left"])
    a = normalize_heb("".join(r["text"] for r in got))
    b = normalize_heb("".join(r["text"] for r in reversed(got)))
    return max(similar(a, target), similar(b, target)) >= 0.8


# ------------------------------------------------------------------ הרצת מנוע
def run_engine(engine, out_dir, docs, golds):
    import map_boxes as mb
    import detect_entities as de
    from _common import list_models

    use_llm = engine.startswith("llm")
    if use_llm:
        ok, info = list_models()
        if not ok:
            print(f"  [{engine}] מודל השפה אינו זמין ({info.get('error')}) — מדלג.")
            return False
    for d in docs:
        g = golds[d["key"]]
        names = g["client_names"] if engine in ("names", "llm+names") else []
        client = None
        if engine.endswith("card"):
            sys.path.insert(0, ROOT)
            from backend import clients as cl
            client = cl.engine_payload(g.get("client_card") or {"full_name": g["client_names"][0]})
        if use_llm:
            # names משמש גם לחיטוי לפני שליחה במצב מרוחק — כמו באפליקציה
            de.detect_document(out_dir, d, names=names, client=client)
            shutil.copyfile(os.path.join(out_dir, d["key"], "entities.json"),
                            os.path.join(out_dir, d["key"], f"entities.{llm_label()}.{engine}.json"))
        mb.map_document(out_dir, d, engine="both" if use_llm else "regex", names=names,
                        client=client if client else {"entries": []})
        shutil.copyfile(os.path.join(out_dir, d["key"], "redaction_plan.json"),
                        os.path.join(out_dir, d["key"], f"redaction_plan.{engine}.json"))
    return True


def llm_label():
    import detect_entities as de
    return "remote" if de._remote_mode() else "local"


# ------------------------------------------------------------------ ציון
def score(engine, out_dir, docs, golds):
    from _common import read_tsv, rows_by_page, normalize_heb, similar
    per_doc = []
    for d in docs:
        g = golds[d["key"]]
        with open(os.path.join(out_dir, d["key"], f"redaction_plan.{engine}.json"), encoding="utf-8") as f:
            plan = json.load(f)
        words = rows_by_page(read_tsv(os.path.join(out_dir, d["key"], "words.tsv")))
        metas = {m["page"]: m for m in (d.get("page_meta") or [])}
        masks, gold_masks, sizes = {}, {}, {}
        for p in range(1, (g["pages"] or 1) + 1):
            sizes[p] = page_size(out_dir, d["key"], p)
            masks[p] = plan_mask(plan["pages"].get(str(p), []), sizes[p])
            gold_masks[p] = np.zeros((sizes[p][1], sizes[p][0]), dtype=bool)

        ents = []
        for e in g["entities"]:
            pix = [(b["page"], gold_to_pixels(b["box"], metas.get(b["page"]), sizes[b["page"]]))
                   for b in e["boxes"]]
            covs = [coverage(masks[p], px) for p, px in pix]
            if e["label"] in ("must", "opt"):
                for p, pts in pix:
                    x0, y0, x1, y1 = poly_bbox(pts, sizes[p])
                    gold_masks[p][max(0, y0 - 6):y1 + 6, max(0, x0 - 6):x1 + 6] = True
            ents.append({"value": e["value"], "type": e["type"], "label": e["label"],
                         "difficulty": e["difficulty"], "min_cov": round(min(covs), 3) if covs else 0,
                         "max_cov": round(max(covs), 3) if covs else 0,
                         "ocr_ok": ocr_read(words, e, pix, normalize_heb, similar)})
        boxes_total = boxes_ok = 0
        for p, bs in plan["pages"].items():
            p = int(p)
            for b in bs:
                if b.get("status") == "suggested":
                    continue
                boxes_total += 1
                m = plan_mask([b], sizes[p])
                if (m & gold_masks[p]).sum() >= 0.5 * m.sum():
                    boxes_ok += 1
        per_doc.append({"key": d["key"], "doc": g["doc"], "quality": g["quality"],
                        "method": (d.get("ocr") or {}).get("method"),
                        "boxes": boxes_total, "boxes_on_target": boxes_ok,
                        "statuses": plan.get("statuses") or {},
                        "unmapped": len(plan.get("unmapped") or []), "entities": ents})
    return per_doc


def summarize(per_doc):
    rows = {}
    for q in QUALITY_ORDER + ["סה\"כ"]:
        docs = [x for x in per_doc if x["quality"] == q or q == "סה\"כ"]
        if not docs:
            continue
        must = [e for x in docs for e in x["entities"] if e["label"] == "must"]
        keep = [e for x in docs for e in x["entities"] if e["label"] == "keep"]
        full = [e for e in must if e["min_cov"] >= FULL]
        part = [e for e in must if e["min_cov"] < FULL and e["max_cov"] >= PARTIAL]
        r = {"docs": len(docs), "must": len(must),
             "recall": len(full) / max(1, len(must)), "partial": len(part),
             "ocr": sum(e["ocr_ok"] for e in must) / max(1, len(must)),
             "over": sum(e["max_cov"] >= KEEP_HIT for e in keep) / max(1, len(keep)),
             "keep": len(keep),
             "review": sum((x.get("statuses") or {}).get("review", 0) for x in docs) / max(1, len(docs)),
             "precision": sum(x["boxes_on_target"] for x in docs) / max(1, sum(x["boxes"] for x in docs))}
        for df in DIFFS:
            sub = [e for e in must if e["difficulty"] == df]
            r[df] = (sum(e["min_cov"] >= FULL for e in sub) / len(sub)) if sub else None
        rows[q] = r
    return rows


def pct(v):
    return "—" if v is None else f"{v * 100:.0f}%"


def table(engine, rows):
    head = ("| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision | לבדיקה |\n"
            "|---|---|---|---|---|---|---|---|---|---|")
    out = [f"### מנוע: {engine}", "", head]
    for q, r in rows.items():
        out.append(f"| {QUALITY_HE.get(q, q)} | {pct(r['recall'])} | {r['partial']} | {pct(r['pattern'])} | "
                   f"{pct(r['context'])} | {pct(r['ambig'])} | {pct(r['ocr'])} | {pct(r['over'])} | "
                   f"{pct(r['precision'])} | {r.get('review', 0):.1f} |")
    return "\n".join(out)


def misses(per_doc, limit=40):
    out = []
    for x in per_doc:
        for e in x["entities"]:
            if e["label"] == "must" and e["min_cov"] < FULL:
                why = "OCR לא קרא" if not e["ocr_ok"] else "לא זוהה"
                if e["max_cov"] >= PARTIAL:
                    why = "כוסה חלקית"
                out.append(f"- {x['doc']} / {QUALITY_HE.get(x['quality'])}: `{e['value']}` "
                           f"({e['type']}, {e['difficulty']}) — {why}")
    return out[:limit] + ([f"- … ועוד {len(out) - limit}"] if len(out) > limit else [])


def write_report(results_dir):
    parts = ["# דוח השחרה על מסמכי הדמה", "",
             "נוצר ע\"י `eval/eval_quality.py`. כל המסמכים והפרטים בדויים.", ""]
    for p in sorted(glob.glob(os.path.join(results_dir, "*.json"))):
        with open(p, encoding="utf-8") as f:
            r = json.load(f)
        parts += [table(r["engine"], r["summary"]), "",
                  f"<details><summary>פספוסים ({r['engine']})</summary>", "",
                  *misses(r["per_doc"]), "", "</details>", ""]
    path = os.path.join(results_dir, "report.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    return path


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="מדידת השחרה לפי איכות ומנוע")
    ap.add_argument("--docs", default=os.path.join(SYN, "docs"))
    ap.add_argument("--gold", default=os.path.join(SYN, "gold"))
    ap.add_argument("--work", default=os.path.join(EVAL, "_work"))
    ap.add_argument("--results", default=os.path.join(EVAL, "results"))
    ap.add_argument("--engines", nargs="+", default=["regex", "names"],
                    choices=["regex", "names", "llm", "llm+names", "card", "llm+card"])
    ap.add_argument("--quality", nargs="*", choices=QUALITY_ORDER)
    ap.add_argument("--only", nargs="*", help="מזהי מסמכים, למשל 03_affidavit")
    ap.add_argument("--reocr", action="store_true", help="הרץ OCR מחדש גם אם יש תוצאות")
    args = ap.parse_args()

    src = os.path.join(args.work, "src")
    out_dir = os.path.join(args.work, "_ocr_out")
    os.makedirs(src, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(args.docs, "*.pdf"))):
        stem = os.path.splitext(os.path.basename(p))[0]
        doc_id, q = stem.split("__")
        if (args.quality and q not in args.quality) or (args.only and doc_id not in args.only):
            continue
        dst = os.path.join(src, os.path.basename(p))
        if not os.path.isfile(dst):
            shutil.copyfile(p, dst)

    manifest = run_ocr(src, out_dir, args.reocr)
    docs, golds = [], {}
    for d in manifest["documents"]:
        stem = os.path.splitext(d["filename"])[0]
        gp = os.path.join(args.gold, stem + ".json")
        doc_id, q = stem.split("__")
        if not os.path.isfile(gp) or not d.get("ocr"):
            continue
        if (args.quality and q not in args.quality) or (args.only and doc_id not in args.only):
            continue
        with open(gp, encoding="utf-8") as f:
            golds[d["key"]] = json.load(f)
        docs.append(d)
    print(f"{len(docs)} מסמכים לבדיקה.")

    os.makedirs(args.results, exist_ok=True)
    for engine in args.engines:
        print(f"== מנוע: {engine} ==")
        if not run_engine(engine, out_dir, docs, golds):
            continue
        label = engine.replace("llm", f"llm-{llm_label()}") if engine.startswith("llm") else engine
        per_doc = score(engine, out_dir, docs, golds)
        rows = summarize(per_doc)
        print(table(label, rows))
        with open(os.path.join(args.results, f"{label}.json"), "w", encoding="utf-8") as f:
            json.dump({"engine": label, "summary": rows, "per_doc": per_doc}, f, ensure_ascii=False, indent=1)
    print(f"\nדוח מסכם: {write_report(args.results)}")


if __name__ == "__main__":
    main()
