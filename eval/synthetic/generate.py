# -*- coding: utf-8 -*-
r"""מחולל מסמכי דמה לבדיקת השחרה — כל הפרטים בדויים.

לכל תבנית ב-templates.py ולכל רמת איכות נוצרים:
  docs/<מסמך>__<איכות>.pdf     המסמך עצמו (להרצה באפליקציה או ב-eval_quality.py)
  gold/<מסמך>__<איכות>.json    תיוג אמת: כל פרט, סוגו, אם חובה/אסור להשחיר,
                               ומיקומו המדויק בעמוד (קואורדינטות יחסיות 0..1)
  gold_text.json               אותו תיוג ברמת טקסט, בפורמט של eval_detect.py

התוצרים דטרמיניסטיים (seed קבוע), כך שהרצה חוזרת מפיקה אותם קבצים.

  python eval\synthetic\generate.py            # הכול
  python eval\synthetic\generate.py --only 03_affidavit --quality scan_poor

תלויות: pillow, numpy, opencv-python, pymupdf (כבר ב-requirements.txt) + python-bidi.
"""
import argparse
import io
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import templates as T  # noqa: E402

try:
    from bidi.algorithm import get_display
except ImportError:  # python-bidi >= 0.5
    from bidi import get_display  # type: ignore

FONTS = os.path.join(HERE, "fonts")
FONT_FILES = {
    "david": ("DavidLibre-Regular.ttf", "DavidLibre-Bold.ttf"),
    "noto": ("NotoSansHebrew.ttf", "NotoSansHebrew.ttf"),
    "hand": ("PlaypenSansHebrew.ttf", "PlaypenSansHebrew.ttf"),
}

DPI = 300
PAGE_W, PAGE_H = 2480, 3508            # A4 ב-300dpi
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 230, 260, 260
PT = DPI / 72.0

PATTERN_TYPES = {"id", "phone", "email", "iban", "card", "plate"}
HEB = re.compile(r"[֐-׿]")
LAT = re.compile(r"[A-Za-z]")
MARK = re.compile(r"\[\[(.+?)\]\]")


# ---------------------------------------------------------------- סימון
def parse_line(text):
    """מחזיר (plain_text, entities). כל ישות: start,end,value,type,label,difficulty."""
    out, ents, pos = [], [], 0
    for m in MARK.finditer(text):
        out.append(text[pos:m.start()])
        parts = m.group(1).split("|")
        value, typ = parts[0], parts[1]
        label = parts[2] if len(parts) > 2 else "must"
        diff = parts[3] if len(parts) > 3 else ("pattern" if typ in PATTERN_TYPES else "context")
        start = sum(len(x) for x in out)
        out.append(value)
        ents.append({"start": start, "end": start + len(value), "value": value,
                     "type": typ, "label": label, "difficulty": diff})
        pos = m.end()
    out.append(text[pos:])
    return "".join(out), ents


def words_with_entities(plain, ents, ent_offset):
    """מפצל לשורת מילים; לכל מילה מזהה ישות (או None)."""
    words = []
    for m in re.finditer(r"\S+", plain):
        eid = None
        for k, e in enumerate(ents):
            if m.start() < e["end"] and m.end() > e["start"]:
                eid = ent_offset + k
                break
        words.append({"text": m.group(), "ent": eid})
    return words


def word_dir(w):
    if HEB.search(w):
        return "R"
    if LAT.search(w):
        return "L"
    return "N"


# ---------------------------------------------------------------- פריסה
class Style:
    def __init__(self, family, size=48, line=1.62, jitter=0, color=20, seed=0):
        reg, bold = FONT_FILES[family]
        self.font = ImageFont.truetype(os.path.join(FONTS, reg), size,
                                       layout_engine=ImageFont.Layout.BASIC)
        self.bold = ImageFont.truetype(os.path.join(FONTS, bold), int(size * 1.18),
                                       layout_engine=ImageFont.Layout.BASIC)
        self.font.path = os.path.join(FONTS, reg)
        self.bold.path = os.path.join(FONTS, bold)
        self.size, self.line_h, self.jitter, self.color = size, int(size * line), jitter, color
        self.rng = np.random.default_rng(seed)



def _units(line_words):
    """מקבץ מילים לטור RTL: מילה עברית/ניטרלית בודדת, או רצף לטיני שלם (LTR)."""
    units, i, n = [], 0, len(line_words)
    dirs = [word_dir(w["text"]) for w in line_words]
    while i < n:
        if dirs[i] == "L":
            j = i
            # ניטרלי בין שתי מילים לטיניות, או מספר מיד אחרי מילה לטינית (כלל W7) — נכנס לרצף
            while j + 1 < n and (dirs[j + 1] == "L" or
                                 (dirs[j + 1] == "N" and j + 2 < n and dirs[j + 2] == "L") or
                                 (dirs[j + 1] == "N" and re.search(r"\d", line_words[j + 1]["text"]))):
                j += 1
            units.append(("L", line_words[i:j + 1]))
            i = j + 1
        else:
            units.append(("R", [line_words[i]]))
            i += 1
    return units


def layout_document(doc, style):
    """מחזיר (pages, entities). pages = רשימת עמודים, כל עמוד רשימת מילים מצוירות."""
    entities, pages, page = [], [], []
    line_no = 0
    y = MARGIN_TOP
    max_w = PAGE_W - 2 * MARGIN_X

    def new_page():
        nonlocal page, y
        pages.append(page)
        page, y = [], MARGIN_TOP

    for raw in doc["lines"]:
        kind = "p"
        if raw == "~":
            y += style.line_h // 2
            continue
        if raw == "^":          # מעבר עמוד יזום
            new_page()
            continue
        for pre, k in (("# ", "title"), ("> ", "center"), ("< ", "left")):
            if raw.startswith(pre):
                kind, raw = k, raw[len(pre):]
        plain, ents = parse_line(raw)
        words = words_with_entities(plain, ents, len(entities))
        entities.extend(ents)
        font = style.bold if kind == "title" else style.font
        for w in words:
            w["vis"] = get_display(w["text"], base_dir="L" if word_dir(w["text"]) == "L" else "R")
            w["w"] = font.getlength(w["vis"])
        space = font.getlength(" ")   # רווח אמיתי של הגופן, כדי ששכבת הטקסט תתיישב על התמונה

        # שבירת שורות
        lines, cur, cur_w = [], [], 0
        for w in words:
            add = w["w"] + (space if cur else 0)
            if cur and cur_w + add > max_w:
                lines.append(cur)
                cur, cur_w = [], 0
                add = w["w"]
            cur.append(w)
            cur_w += add
        if cur:
            lines.append(cur)

        for ln in lines:
            line_no += 1
            lh = int(style.line_h * (1.25 if kind == "title" else 1))
            if y + lh > PAGE_H - MARGIN_BOTTOM:
                new_page()
            total = sum(w["w"] for w in ln) + space * (len(ln) - 1)
            if kind in ("title", "center"):
                x = (PAGE_W + total) // 2
            elif kind == "left":
                x = MARGIN_X + total
            else:
                x = PAGE_W - MARGIN_X
            baseline = y + int(style.size * 1.05)
            for udir, unit in _units(ln):
                if udir == "L":
                    for w in unit:
                        w["vis"] = get_display(w["text"], base_dir="L")
                uw = sum(w["w"] for w in unit) + space * (len(unit) - 1)
                left = x - uw
                for w in unit:     # בתוך יחידה: משמאל לימין (מילה בודדת / רצף לטיני)
                    dy = int(style.rng.normal(0, style.jitter)) if style.jitter else 0
                    page.append({**w, "x": left, "baseline": baseline + dy, "base0": baseline,
                                 "line": line_no, "font": font})
                    left += w["w"] + space
                x -= uw + space
            y += lh
    pages.append(page)
    return [p for p in pages if p], entities


def render_pages(pages, style):
    """מצייר עמודים נקיים (L, 300dpi) ומחשב תיבת דיו מדויקת לכל מילה."""
    images = []
    for page in pages:
        img = Image.new("L", (PAGE_W, PAGE_H), 255)
        d = ImageDraw.Draw(img)
        for w in page:
            d.text((round(w["x"]), w["baseline"]), w["vis"], font=w["font"], fill=style.color, anchor="ls")
        arr = np.asarray(img)
        for w in page:
            asc = int(w["font"].size * 1.1)
            x0, x1 = max(0, int(w["x"]) - 4), min(PAGE_W, int(w["x"] + w["w"]) + 4)
            y0, y1 = max(0, w["baseline"] - asc), min(PAGE_H, w["baseline"] + int(w["font"].size * 0.45))
            ink = np.argwhere(arr[y0:y1, x0:x1] < 160)
            if ink.size:
                (ty, tx), (by, bx) = ink.min(0), ink.max(0)
                w["box"] = [x0 + int(tx), y0 + int(ty), x0 + int(bx) + 1, y0 + int(by) + 1]
            else:
                w["box"] = [int(w["x"]), y0, int(w["x"] + w["w"]), y1]
        images.append(img)
    return images


# ---------------------------------------------------------------- השחתה
def _rot_matrix(angle_deg):
    import cv2
    return cv2.getRotationMatrix2D((PAGE_W / 2, PAGE_H / 2), angle_deg, 1.0)


def _transform_box(box, M):
    if M is None:
        return box
    x0, y0, x1, y1 = box
    pts = np.array([[x0, y0, 1], [x1, y0, 1], [x0, y1, 1], [x1, y1, 1]], dtype=float)
    t = pts @ M.T
    return [float(t[:, 0].min()), float(t[:, 1].min()), float(t[:, 0].max()), float(t[:, 1].max())]


def degrade(img, quality, rng):
    """מחזיר (image_bytes, ext, matrix). matrix = הטרנספורמציה שהופעלה על הקואורדינטות."""
    import cv2
    a = np.asarray(img).astype(np.float32)
    if quality == "digital":
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return buf.getvalue(), "png", None

    params = {
        "scan_good": dict(angle=0.6, blur=0.6, noise=5, fg=25, bg=246, dpi=200, jpeg=72),
        "scan_poor": dict(angle=-2.2, blur=1.25, noise=14, fg=85, bg=212, dpi=150, jpeg=33,
                          illum=0.22, speckle=0.0015),
        "fax": dict(angle=1.3, blur=0.5, noise=0, fg=0, bg=255, dpi=100, binary=True,
                    saltpepper=0.004, streaks=7),
        "handwritten": dict(angle=-0.9, blur=0.8, noise=8, fg=35, bg=240, dpi=200, jpeg=60),
    }[quality]

    # צבעי דיו/רקע
    a = params["bg"] - (255 - a) / 255.0 * (params["bg"] - params["fg"])
    M = _rot_matrix(params["angle"])
    a = cv2.warpAffine(a, M, (PAGE_W, PAGE_H), flags=cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_CONSTANT, borderValue=params["bg"])
    if params.get("illum"):
        gx = np.linspace(0, 1, PAGE_W)[None, :]
        gy = np.linspace(0, 1, PAGE_H)[:, None]
        a = a * (1 - params["illum"] * (0.6 * gx + 0.4 * gy))
    if params["blur"]:
        a = cv2.GaussianBlur(a, (0, 0), params["blur"] * 2)
    if params["noise"]:
        a = a + rng.normal(0, params["noise"], a.shape)
    if params.get("speckle"):
        m = rng.random(a.shape) < params["speckle"]
        a[m] = rng.uniform(0, 120, m.sum())
    a = np.clip(a, 0, 255).astype(np.uint8)

    scale = params["dpi"] / DPI
    small = cv2.resize(a, (int(PAGE_W * scale), int(PAGE_H * scale)), interpolation=cv2.INTER_AREA)
    if params.get("binary"):
        small = np.where(small < 150, 0, 255).astype(np.uint8)
        sp = rng.random(small.shape)
        small[sp < params["saltpepper"] / 2] = 0
        small[sp > 1 - params["saltpepper"] / 2] = 255
        for _ in range(params["streaks"]):
            r = int(rng.integers(0, small.shape[0]))
            small[r:r + 1, :] = np.where(rng.random(small.shape[1]) < 0.5, 0, small[r, :])
        buf = io.BytesIO()
        Image.fromarray(small).convert("1").save(buf, "PNG")
        return buf.getvalue(), "png", M
    buf = io.BytesIO()
    Image.fromarray(small).save(buf, "JPEG", quality=params["jpeg"])
    return buf.getvalue(), "jpg", M


# ---------------------------------------------------------------- PDF
def build_pdf(page_images, pages, text_layer, out_path):
    import fitz
    pdf = fitz.open()
    for blob, page in zip(page_images, pages):
        p = pdf.new_page(width=PAGE_W / PT, height=PAGE_H / PT)
        p.insert_image(p.rect, stream=blob)
        if text_layer:
            # שכבת טקסט בלתי נראית, שורה אחר שורה בסדר חזותי ובאותו גופן ומידה — כמו
            # ש-Word שומר PDF בעברית. MuPDF מחלץ אותה בעצמו (כולל היפוך רצפי עברית).
            lines = {}
            for w in page:
                lines.setdefault(w["line"], []).append(w)
            fonts = {}
            for ws in lines.values():
                ws.sort(key=lambda w: w["x"])
                f = ws[0]["font"]
                if f.path not in fonts:
                    fonts[f.path] = f"F{len(fonts)}"
                    p.insert_font(fontname=fonts[f.path], fontfile=f.path)
                p.insert_text((ws[0]["x"] / PT, ws[0]["base0"] / PT),
                              " ".join(w["vis"] for w in ws), fontname=fonts[f.path],
                              fontsize=f.size / PT, render_mode=3)
    pdf.set_metadata({"title": "מסמך דמה — כל הפרטים בדויים", "producer": "eval/synthetic/generate.py",
                      "creationDate": "D:20250101000000", "modDate": "D:20250101000000"})
    pdf.save(out_path, deflate=True, garbage=3, no_new_id=True)   # קובץ זהה בכל הרצה
    pdf.close()


# ---------------------------------------------------------------- gold
def gold_entities(pages, entities, M):
    """לכל ישות: תיבות לפי עמוד ושורה, בקואורדינטות יחסיות לעמוד."""
    by_ent = {}
    for pi, page in enumerate(pages, 1):
        for w in page:
            if w["ent"] is None:
                continue
            by_ent.setdefault(w["ent"], []).append((pi, w["baseline"], w["box"]))
    out = []
    for k, e in enumerate(entities):
        boxes = []
        groups = {}
        for pi, bl, b in by_ent.get(k, []):
            groups.setdefault((pi, bl // 40), []).append(b)
        for (pi, _), bs in sorted(groups.items()):
            box = [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)]
            t = _transform_box(box, M)
            boxes.append({"page": pi, "box": [round(t[0] / PAGE_W, 5), round(t[1] / PAGE_H, 5),
                                              round(t[2] / PAGE_W, 5), round(t[3] / PAGE_H, 5)]})
        out.append({"id": k, "value": e["value"], "type": e["type"], "label": e["label"],
                    "difficulty": e["difficulty"], "boxes": boxes})
    return out


def page_texts(pages):
    """טקסט לוגי לכל עמוד, שורה אחרי שורה (לפי סדר הפריסה)."""
    out = []
    for page in pages:
        lines, cur, last = [], [], None
        for w in page:
            if last is not None and w["baseline"] // 40 != last:
                lines.append(" ".join(cur))
                cur = []
            cur.append(w["text"])
            last = w["baseline"] // 40
        if cur:
            lines.append(" ".join(cur))
        out.append("\n".join(lines))
    return out


def generate(only=None, qualities=None, out_root=HERE):
    docs_dir = os.path.join(out_root, "docs")
    gold_dir = os.path.join(out_root, "gold")
    os.makedirs(docs_dir, exist_ok=True)
    os.makedirs(gold_dir, exist_ok=True)
    text_cases = []
    for di, doc in enumerate(T.DOCS):
        if only and doc["id"] not in only:
            continue
        for qi, (q, q_desc) in enumerate(T.QUALITIES):
            if qualities and q not in qualities:
                continue
            seed = 1000 * di + qi
            if q == "handwritten":
                style = Style("hand", size=50, line=1.85, jitter=4, color=30, seed=seed)
            else:
                style = Style(doc["font"], size=46 if doc["font"] == "david" else 42, seed=seed)
            pages, entities = layout_document(doc, style)
            images = render_pages(pages, style)
            rng = np.random.default_rng(seed)
            blobs, M = [], None
            for img in images:
                blob, _ext, M = degrade(img, q, rng)
                blobs.append(blob)
            name = f"{doc['id']}__{q}"
            build_pdf(blobs, pages, q == "digital", os.path.join(docs_dir, name + ".pdf"))
            gold = {
                "note": "מסמך דמה — כל השמות, המספרים והכתובות בדויים.",
                "doc": doc["id"], "title": doc["title"], "quality": q, "quality_desc": q_desc,
                "tests": doc["tests"], "client_names": doc["client_names"],
                "client_card": doc.get("client_card"),
                "pages": len(pages), "entities": gold_entities(pages, entities, M),
            }
            with open(os.path.join(gold_dir, name + ".json"), "w", encoding="utf-8") as f:
                json.dump(gold, f, ensure_ascii=False, indent=1)
            if q == "digital":
                text_cases.append(_text_case(doc, pages, entities))
            print(f"  {name}.pdf — {len(pages)} עמ', {len(entities)} פריטים מתויגים")
    if text_cases and not only and not qualities:
        with open(os.path.join(out_root, "gold_text.json"), "w", encoding="utf-8") as f:
            json.dump({"note": "תיוג טקסט של מסמכי הדמה (נוצר ע\"י generate.py). כל הפרטים בדויים.",
                       "cases": text_cases}, f, ensure_ascii=False, indent=1)


def _text_case(doc, pages, entities):
    must = {}
    for e in entities:
        if e["label"] == "must":
            must.setdefault(e["value"], {"text": e["value"], "type": e["type"],
                                         "difficulty": e["difficulty"]})
    must_vals = {e["value"] for e in entities if e["label"] == "must"}
    keep = sorted({e["value"] for e in entities if e["label"] == "keep"} - must_vals)
    return {"id": doc["id"], "names": [], "client_names": doc["client_names"],
            "text": "\f".join(page_texts(pages)), "gold": list(must.values()), "must_not": keep}


def main():
    ap = argparse.ArgumentParser(description="מחולל מסמכי דמה לבדיקת השחרה")
    ap.add_argument("--only", nargs="*", help="מזהי מסמכים (למשל 03_affidavit)")
    ap.add_argument("--quality", nargs="*", help="רמות איכות: " + ", ".join(q for q, _ in T.QUALITIES))
    ap.add_argument("--out", default=HERE)
    args = ap.parse_args()
    generate(args.only, args.quality, args.out)


if __name__ == "__main__":
    main()
