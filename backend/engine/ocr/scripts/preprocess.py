#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
preprocess.py — שלב 2: עיבוד מקדים לכל עמוד (משפר דיוק עברית).

לכל עמוד: רסטור ב-DPI מבוקש -> תיקון כיוון (Tesseract OSD, סיבוב 90/180/270)
-> יישור הטיה (deskew) -> אפור -> בינריזציה (Otsu) -> הסרת רעש.
שומר את תמונות העמודים ל-<out_dir>/<key>/pages/page_XXXX.png.

אינו מוציא תוכן — רק תמונות עמודים ומטא-דאטה של סיבוב.
"""

import os
import sys
import argparse

import numpy as np

from _common import (
    resolve_tesseract, imread_unicode, imwrite_unicode,
    load_manifest, save_manifest, find_doc, PDF_EXTS, eprint,
)


def render_pdf_page(page, dpi):
    """מרנדר עמוד PDF לתמונת OpenCV (BGR) ב-DPI נתון."""
    import fitz
    import cv2
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 1:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if pix.n == 4:
        return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
    return cv2.cvtColor(img, cv2.COLOR_RGB2BGR)


# ביטחון מינימלי של Tesseract OSD לביצוע סיבוב 90/180/270
OSD_MIN_CONFIDENCE = 5.0


def correct_orientation(gray):
    """מזהה סיבוב באמצעות Tesseract OSD ומחזיר (gray_rotated, rotation_deg)."""
    import cv2
    pt = resolve_tesseract()
    rotation = 0
    confidence = 0.0
    try:
        osd = pt.image_to_osd(gray)
        for line in osd.splitlines():
            if line.startswith("Rotate:"):
                rotation = int(line.split(":")[1].strip())
            elif line.startswith("Orientation confidence:"):
                confidence = float(line.split(":")[1].strip())
    except Exception as e:  # noqa: BLE001
        eprint(f"[preprocess] OSD נכשל, ממשיך ללא סיבוב: {e}")
        rotation = 0
    # OSD אינו אמין על עברית בסריקה גרועה: הוא "מזהה" עמוד הפוך בביטחון 1-3,
    # בעוד שעמוד הפוך באמת מקבל 20 ומעלה. סיבוב בביטחון נמוך הורס את ה-OCR כולו.
    if rotation and confidence < OSD_MIN_CONFIDENCE:
        eprint(f"[preprocess] OSD הציע סיבוב {rotation}° בביטחון נמוך ({confidence:.1f}) — מתעלם")
        rotation = 0

    if rotation == 90:
        gray = cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)
    elif rotation == 180:
        gray = cv2.rotate(gray, cv2.ROTATE_180)
    elif rotation == 270:
        gray = cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return gray, rotation


def _skew_score(small_bin, angle):
    """שונות סכומי השורות אחרי סיבוב: שורות טקסט ישרות = פסים חדים = שונות גבוהה."""
    import cv2
    h, w = small_bin.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rot = cv2.warpAffine(small_bin, m, (w, h), flags=cv2.INTER_NEAREST,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return float(np.var(rot.sum(axis=1, dtype=np.float64)))


def deskew(gray, max_angle=6.0):
    """יישור הטיה עדינה בשיטת פרופיל הטלה (projection profile).

    הגרסה הקודמת הסתמכה על minAreaRect, שמוסכמת הזווית שלו השתנתה ב-OpenCV 4.5
    (טווח (0,90] במקום [-90,0)), ולכן בפועל דילגה על הטיות או סובבה לכיוון הלא נכון.
    כאן מחפשים את הזווית שממקסמת את חדות השורות: חיפוש גס ואז עדין, על תמונה מוקטנת.
    """
    import cv2
    h, w = gray.shape
    scale = 1000.0 / max(h, w)
    small = cv2.resize(gray, (max(1, int(w * scale)), max(1, int(h * scale))),
                       interpolation=cv2.INTER_AREA)
    # סף אדפטיבי: עמיד לתאורה לא אחידה ולרקע אפור של סריקות גרועות
    small_bin = cv2.adaptiveThreshold(cv2.medianBlur(small, 3), 1, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                      cv2.THRESH_BINARY_INV, 25, 12)
    # פסים אופקיים דקים (פקס, קווי טופס, קו תחתון) מושכים את החיפוש לזווית 0.
    # משאירים רק רכיבים קשירים בגובה של אות (3 פיקסלים ומעלה, לא ברוחב חצי עמוד).
    n, lab, stats, _ = cv2.connectedComponentsWithStats(small_bin, connectivity=8)
    keep = (stats[:, cv2.CC_STAT_HEIGHT] >= 3) & (stats[:, cv2.CC_STAT_WIDTH] < small.shape[1] // 2)
    keep[0] = False
    small_bin = keep[lab].astype(np.uint8)
    if int(small_bin.sum()) < 200:
        return gray, 0.0
    coarse = np.arange(-max_angle, max_angle + 0.01, 0.5)
    best = max(coarse, key=lambda a: _skew_score(small_bin, a))
    fine = np.arange(best - 0.5, best + 0.51, 0.1)
    angle = float(max(fine, key=lambda a: _skew_score(small_bin, a)))
    # יישור רק להטיות עדינות וסבירות (מנע over-rotation על עמודים דלילים)
    if abs(angle) < 0.2 or abs(angle) > max_angle - 0.05:
        return gray, 0.0
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rotated = cv2.warpAffine(gray, m, (w, h),
                             flags=cv2.INTER_CUBIC,
                             borderMode=cv2.BORDER_REPLICATE)
    return rotated, round(angle, 3)


def flatten_background(gray):
    """נרמול תאורה: מחלקים בהערכת הרקע (סגירה מורפולוגית שמעלימה את הדיו).
    בלי זה סף Otsu גלובלי הופך צד כהה של סריקה/צילום לגוש שחור ומוחק את הטקסט."""
    import cv2
    h, w = gray.shape
    k = max(15, (min(h, w) // 60) | 1)
    small = cv2.resize(gray, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k // 4 | 1, k // 4 | 1)))
    bg = cv2.GaussianBlur(cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR), (0, 0), 8)
    return cv2.divide(gray, np.maximum(bg, 1), scale=255)


def clean_page(bgr):
    """אפור -> תיקון כיוון -> deskew -> נרמול תאורה -> הסרת רעש -> בינריזציה Otsu. מחזיר (binary, meta)."""
    import cv2
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    gray, rotation = correct_orientation(gray)
    gray, skew = deskew(gray)
    gray = flatten_background(gray)
    gray = cv2.fastNlMeansDenoising(gray, h=10)
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    return binary, {"rotation": rotation, "skew": skew}


def preprocess_document(root, out_dir, doc, dpi=300):
    """מעבד מסמך אחד, שומר תמונות עמודים, ומחזיר רשימת מטא-דאטה לעמודים."""
    src_path = os.path.join(root, doc["rel_path"])
    pages_dir = os.path.join(out_dir, doc["key"], "pages")
    os.makedirs(pages_dir, exist_ok=True)
    ext = doc["ext"].lower()
    page_meta = []

    if ext in PDF_EXTS:
        import fitz
        pdf = fitz.open(src_path)
        try:
            for i, page in enumerate(pdf, 1):
                bgr = render_pdf_page(page, dpi)
                binary, meta = clean_page(bgr)
                out_path = os.path.join(pages_dir, f"page_{i:04d}.png")
                imwrite_unicode(out_path, binary)
                meta.update({"page": i, "width": int(binary.shape[1]),
                             "height": int(binary.shape[0]), "dpi": dpi})
                page_meta.append(meta)
        finally:
            pdf.close()
    else:
        bgr = imread_unicode(src_path)
        if bgr is None:
            raise IOError(f"לא ניתן לקרוא תמונה: {doc['filename']}")
        binary, meta = clean_page(bgr)
        out_path = os.path.join(pages_dir, "page_0001.png")
        imwrite_unicode(out_path, binary)
        meta.update({"page": 1, "width": int(binary.shape[1]),
                     "height": int(binary.shape[0]), "dpi": dpi})
        page_meta.append(meta)

    return page_meta


def main():
    ap = argparse.ArgumentParser(description="עיבוד מקדים של עמודים")
    ap.add_argument("folder", help="נתיב לתיקיית המסמכים (root)")
    ap.add_argument("--out", default=None, help="תיקיית פלט")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--key", default=None, help="עבד רק מסמך בעל key זה")
    args = ap.parse_args()

    root = os.path.abspath(args.folder)
    out_dir = args.out or os.path.join(root, "_ocr_out")
    manifest = load_manifest(out_dir)

    targets = [d for d in manifest["documents"] if d.get("needs_ocr")]
    if args.key:
        targets = [d for d in targets if d["key"] == args.key]

    print(f"עיבוד מקדים ל-{len(targets)} מסמכים ב-DPI {args.dpi}...")
    for d in targets:
        try:
            pm = preprocess_document(root, out_dir, d, dpi=args.dpi)
            d["page_meta"] = pm
            d["preprocessed"] = True
            print(f"  [OK] {d['filename']} — {len(pm)} עמודים")
        except Exception as e:  # noqa: BLE001
            d["preprocessed"] = False
            d["status"] = "failed"
            d["error"] = str(e)
            eprint(f"  [שגיאה] {d['filename']}: {e}")

    save_manifest(out_dir, manifest)


if __name__ == "__main__":
    main()
