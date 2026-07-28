#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mistral_ocr.py — גיבוי ענן ל-OCR באמצעות ה-API של Mistral.

*** אזהרת פרטיות ***
בניגוד לכל שאר המנוע, השלב הזה **מעלה את המסמך המלא לשרת חיצוני** (api.mistral.ai).
הוא מיועד אך ורק למקרה שבו אין OCR מקומי (Tesseract חסר/תקול), והוא כבוי כברירת מחדל.
ההפעלה דורשת אישור מפורש של המשתמש בהגדרות (ocr_cloud_fallback=true).

מגבלה מהותית — קרא לפני שימוש:
Mistral OCR מחזיר טקסט (markdown) לכל עמוד, אך **אינו מחזיר תיבות (coordinates)
ברמת המילה**. ההשחרה בתוכנה מתבססת על words.tsv כדי לדעת *היכן* לצייר מלבן.
לכן במסלול הזה נוצר words.tsv ריק, ולא ייווצרו מלבנים אוטומטיים:
Gemma עדיין יזהה *אילו* פרטים מופיעים ובאיזה עמוד, אך את המלבנים יש לסמן ידנית
בגרירה במסך הסקירה. המנוע מסמן זאת ב-word_boxes=False וה-UI מציג אזהרה.

מפתח ה-API נלקח ממשתנה הסביבה MISTRAL_API_KEY או מקובץ .env (ראה load_env).
"""

import os
import io
import json
import base64

API_URL = "https://api.mistral.ai/v1/ocr"
DEFAULT_MODEL = "mistral-ocr-latest"
DEFAULT_TIMEOUT = int(os.environ.get("MISTRAL_TIMEOUT", "180"))

# גודל מרבי למסמך שנשלח (מגן מפני העלאה ענקית בטעות)
MAX_UPLOAD_MB = int(os.environ.get("MISTRAL_MAX_UPLOAD_MB", "45"))


def _env_candidates():
    """קבצי .env אפשריים, לפי סדר עדיפות יורד."""
    paths = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        # המיקום המומלץ: נשאר יציב גם כשהאפליקציה ארוזה ל-exe
        paths.append(os.path.join(appdata, "MarcusRedact", ".env"))
    # תיקיית העבודה ועד 4 רמות מעלה (פיתוח)
    d = os.getcwd()
    paths.append(os.path.join(d, ".env"))
    for _ in range(4):
        parent = os.path.dirname(d)
        if not parent or parent == d:
            break
        d = parent
        paths.append(os.path.join(d, ".env"))
    home = os.path.expanduser("~")
    paths.append(os.path.join(home, ".mistral.env"))
    paths.append(os.path.join(home, ".lmstudio.env"))
    return paths


def load_env():
    """טוען קבצי .env לתוך os.environ בלי לדרוס משתנים שכבר מוגדרים."""
    for path in _env_candidates():
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
        except OSError:
            continue


def get_api_key():
    """מחזיר את מפתח ה-API של Mistral, או None אם לא הוגדר."""
    load_env()
    key = (os.environ.get("MISTRAL_API_KEY") or "").strip()
    return key or None


def is_configured():
    return get_api_key() is not None


def _b64_data_url(data, mime):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _check_size(data, label):
    mb = len(data) / (1024 * 1024)
    if mb > MAX_UPLOAD_MB:
        raise RuntimeError(
            f"{label}: הקובץ גדול מדי לשליחה ({mb:.1f}MB > {MAX_UPLOAD_MB}MB)")


def _http_error(status, body):
    if status == 401:
        return RuntimeError("Mistral: מפתח API שגוי או חסר (401)")
    if status == 429:
        return RuntimeError("Mistral: חריגה ממכסת הבקשות (429)")
    detail = ""
    try:
        j = json.loads(body)
        detail = j.get("message") or j.get("detail") or ""
        if isinstance(detail, (list, dict)):
            detail = json.dumps(detail, ensure_ascii=False)
    except (ValueError, AttributeError):
        detail = body or ""
    return RuntimeError(f"Mistral: שגיאת שרת {status} {detail[:300]}".strip())


def _post(payload, api_key, timeout=None):
    """POST ל-API. משתמש ב-urllib בלבד — כמו שאר המנוע, בלי תלות חיצונית."""
    import urllib.request
    import urllib.error

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout or DEFAULT_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        raise _http_error(e.code, body) from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Mistral: אין תקשורת לשרת ({e.reason})") from None


def _blocks_from_page(p):
    """מחלץ בלוקים (שורות/פסקאות) עם תיבות מעמוד בתשובה.

    כל בלוק: {left, top, width, height, text, type}.
    הקואורדינטות הן במרחב התמונה **כפי שנשלחה** ל-API.
    """
    raw = p.get("blocks")
    if not isinstance(raw, list):
        return []
    out = []
    for b in raw:
        if not isinstance(b, dict):
            continue
        try:
            x1 = int(b["top_left_x"]); y1 = int(b["top_left_y"])
            x2 = int(b["bottom_right_x"]); y2 = int(b["bottom_right_y"])
        except (KeyError, TypeError, ValueError):
            continue
        if x2 <= x1 or y2 <= y1:
            continue
        text = (b.get("content") or b.get("markdown") or b.get("text") or "").strip()
        if not text:
            continue
        out.append({"left": x1, "top": y1, "width": x2 - x1, "height": y2 - y1,
                    "text": text, "type": b.get("type") or "text"})
    return out


def _pages_from_response(resp):
    """מחלץ טקסט + בלוקים + מידות לכל עמוד, עמיד לשינויי סכימה קלים."""
    pages = resp.get("pages")
    if not isinstance(pages, list):
        return []
    out = []
    for p in pages:
        if not isinstance(p, dict):
            continue
        txt = p.get("markdown")
        if txt is None:
            txt = p.get("text") or ""
        dims = p.get("dimensions") or {}
        out.append({"index": p.get("index", len(out)), "text": txt or "",
                    "blocks": _blocks_from_page(p),
                    "width": dims.get("width") or 0,
                    "height": dims.get("height") or 0})
    out.sort(key=lambda x: x["index"] if isinstance(x["index"], int) else 0)
    return out


def ocr_document(src_path, model=None, timeout=None):
    """שולח מסמך שלם (PDF/תמונה) ל-Mistral OCR — טקסט בלבד.

    שים לב: הקואורדינטות שיחזרו כאן הן במרחב ה-PDF כפי ש-Mistral רסטר אותו,
    ולא במרחב תמונות העמודים שלנו. לכן להפקת מלבנים משתמשים ב-ocr_page_images.

    מחזיר {"pages": [{"text","blocks","width","height"}], "model", "pages_processed"}.
    """
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Mistral: לא הוגדר MISTRAL_API_KEY (ראה קובץ .env)")

    with open(src_path, "rb") as f:
        data = f.read()
    _check_size(data, os.path.basename(src_path))

    ext = os.path.splitext(src_path)[1].lower()
    if ext == ".pdf":
        document = {"type": "document_url",
                    "document_url": _b64_data_url(data, "application/pdf")}
    else:
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".tif": "image/tiff", ".tiff": "image/tiff", ".bmp": "image/bmp",
                ".webp": "image/webp"}.get(ext, "image/png")
        document = {"type": "image_url", "image_url": _b64_data_url(data, mime)}

    payload = {
        "model": model or os.environ.get("MISTRAL_OCR_MODEL") or DEFAULT_MODEL,
        "document": document,
        "include_image_base64": False,
        "include_blocks": True,
    }
    resp = _post(payload, api_key, timeout=timeout)
    pages = _pages_from_response(resp)
    if not pages:
        raise RuntimeError("Mistral: התקבלה תשובה ריקה (0 עמודים)")
    usage = resp.get("usage_info") or {}
    return {
        "pages": pages,
        "model": resp.get("model") or payload["model"],
        "pages_processed": usage.get("pages_processed", len(pages)),
    }


def ocr_page_images(pages_dir, model=None, timeout=None, progress=None):
    """שולח את תמונות העמודים אחת-אחת ומחזיר טקסט + בלוקים עם תיבות.

    שולחים דווקא את תמונות העמודים (ולא את ה-PDF המקורי) כדי שהקואורדינטות
    יחזרו במרחב הפיקסלים של אותה תמונה שעליה נצרבים המלבנים — אחרת יישור/סיבוב
    שבוצע בעיבוד המקדים היה מזיז את המלבנים.

    מחזיר {"pages": [{"text","blocks","width","height"}], "model", "pages_processed"}.
    """
    api_key = get_api_key()
    if not api_key:
        raise RuntimeError("Mistral: לא הוגדר MISTRAL_API_KEY (ראה קובץ .env)")

    files = sorted(f for f in os.listdir(pages_dir)
                   if f.lower().startswith("page_") and f.lower().endswith(".png"))
    if not files:
        raise RuntimeError("Mistral: לא נמצאו תמונות עמודים לשליחה")

    out_pages = []
    mdl = model or os.environ.get("MISTRAL_OCR_MODEL") or DEFAULT_MODEL
    for i, fn in enumerate(files, 1):
        with open(os.path.join(pages_dir, fn), "rb") as f:
            data = f.read()
        _check_size(data, fn)
        payload = {
            "model": mdl,
            "document": {"type": "image_url",
                         "image_url": _b64_data_url(data, "image/png")},
            "include_image_base64": False,
            "include_blocks": True,      # תיבות ברמת שורה/פסקה
        }
        resp = _post(payload, api_key, timeout=timeout)
        pages = _pages_from_response(resp)
        pg = pages[0] if pages else {"text": "", "blocks": [], "width": 0, "height": 0}
        out_pages.append(pg)
        if progress:
            progress(i, len(files), len(pg.get("blocks") or []))
    return {"pages": out_pages, "model": mdl, "pages_processed": len(out_pages)}


def check_connection(timeout=20):
    """בדיקת חיבור קלה: שולח תמונה לבנה זעירה. מחזיר (ok, info)."""
    api_key = get_api_key()
    if not api_key:
        return False, {"error": "לא הוגדר MISTRAL_API_KEY"}
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), "white").save(buf, format="PNG")
        payload = {
            "model": os.environ.get("MISTRAL_OCR_MODEL") or DEFAULT_MODEL,
            "document": {"type": "image_url",
                         "image_url": _b64_data_url(buf.getvalue(), "image/png")},
            "include_image_base64": False,
        }
        resp = _post(payload, api_key, timeout=timeout)
        return True, {"model": resp.get("model") or payload["model"]}
    except Exception as e:  # noqa: BLE001
        return False, {"error": str(e)}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="בדיקת חיבור ל-Mistral OCR")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    ok, info = check_connection()
    print(json.dumps({"ok": ok, "info": info, "configured": is_configured()},
                     ensure_ascii=False))
    raise SystemExit(0 if ok else 1)
