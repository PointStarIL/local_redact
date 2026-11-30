# -*- coding: utf-8 -*-
r"""בדיקות מהירות לתיקונים שמדידת מסמכי הדמה חשפה (ללא Tesseract).

  .venv\Scripts\python.exe tests\test_preprocess_and_lines.py
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend", "engine", "ocr", "scripts"))


def _text_page(angle):
    """עמוד סינתטי: פסי "טקסט" אופקיים, מסובב בזווית נתונה, עם פס פקס ישר."""
    import cv2
    h, w = 1754, 1240
    img = np.full((h, w), 255, np.uint8)
    rng = np.random.default_rng(0)
    for y in range(150, h - 150, 45):
        x = 120
        while x < w - 200:
            ww = int(rng.integers(40, 160))
            cv2.rectangle(img, (x, y), (x + ww, y + 18), 0, -1)
            x += ww + 25
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    img = cv2.warpAffine(img, m, (w, h), borderValue=255)
    img[900:902, :] = 0          # פס אופקי ישר כמו בפקס — אסור שימשוך לזווית 0
    return img


def test_deskew_recovers_angle():
    import preprocess as pp
    for angle in (-2.2, -0.9, 0.6, 1.3, 3.5):
        _, found = pp.deskew(_text_page(angle))
        assert abs(found + angle) <= 0.2, (angle, found)
    _, found = pp.deskew(_text_page(0.0))
    assert found == 0.0, found


def test_flatten_background_removes_gradient():
    import preprocess as pp
    h, w = 800, 600
    grad = np.tile(np.linspace(240, 90, w), (h, 1)).astype(np.uint8)   # צד ימין כהה
    out = pp.flatten_background(grad)
    assert out[:, -50:].mean() > 200, out[:, -50:].mean()


def test_group_lines_sorted_by_left():
    import importlib.util
    # ל-ocr ול-redact יש מודול בשם _common — טוענים את של redact בשם נפרד
    spec = importlib.util.spec_from_file_location(
        "redact_common", os.path.join(ROOT, "backend", "engine", "redact", "scripts", "_common.py"))
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    group_lines, normalize_heb, find_entity_boxes = rc.group_lines, rc.normalize_heb, rc.find_entity_boxes
    # שורה מוטה: המילה השמאלית נמוכה ב-6 פיקסלים מהימנית
    rows = [{"page": 1, "left": 500, "top": 100, "width": 80, "height": 30, "conf": 90, "text": "העורר:"},
            {"page": 1, "left": 400, "top": 103, "width": 80, "height": 30, "conf": 90, "text": "אלון"},
            {"page": 1, "left": 300, "top": 106, "width": 80, "height": 30, "conf": 90, "text": "שקד‏"}]
    lines = group_lines(rows)
    assert len(lines) == 1
    assert [r["left"] for r in lines[0]] == [300, 400, 500]
    assert normalize_heb("שקד‏,") == "שקד"
    assert find_entity_boxes("אלון שקד", lines), "שם מלא בשורה מוטה לא נמצא"


if __name__ == "__main__":
    test_deskew_recovers_angle()
    test_flatten_background_removes_gradient()
    test_group_lines_sorted_by_left()
    print("OK — יישור הטיה, נרמול תאורה וסדר מילים בשורה.")
