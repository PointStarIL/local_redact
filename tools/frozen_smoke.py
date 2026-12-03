# -*- coding: utf-8 -*-
"""Smoke test for the packaged exe (CI only, see .github/workflows/release.yml).

    MarcusRedact.exe --engine-exec tools/frozen_smoke.py <report.txt>

Runs inside the frozen interpreter, exactly like the engine scripts do: checks that
every library the engine needs is bundled and that Tesseract (with Hebrew) works.
The exe is windowed (no console), so results go to a file. Exit code 0 = OK.
Uses a generated image only: no documents.
"""
import os
import sys
import traceback

REPORT = sys.argv[1] if len(sys.argv) > 1 else "frozen_smoke.txt"
ENGINE = os.path.join(getattr(sys, "_MEIPASS", ""), "backend", "engine")
lines, failed = [], False


def check(name, fn):
    global failed
    try:
        lines.append(f"OK   {name}: {fn()}")
    except Exception:  # noqa: BLE001
        failed = True
        lines.append(f"FAIL {name}:\n{traceback.format_exc()}")


def _imports():
    import cv2, fitz, numpy, PIL, pytesseract, cryptography, flask, webview  # noqa: E401,F401
    return f"cv2 {cv2.__version__}, fitz {fitz.VersionBind}, numpy {numpy.__version__}"


def _engine_files():
    need = [os.path.join(ENGINE, "ocr", "scripts", "ocr_folder.py"),
            os.path.join(ENGINE, "redact", "scripts", "redact_folder.py"),
            os.path.join(ENGINE, "redact", "references", "public_allowlist.txt")]
    missing = [p for p in need if not os.path.isfile(p)]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return "engine scripts present"


def _tesseract():
    sys.path.insert(0, os.path.join(ENGINE, "ocr", "scripts"))
    import _common  # noqa: E402
    from PIL import Image, ImageDraw
    pt = _common.resolve_tesseract()
    exe = _common.find_tesseract_exe()
    if not exe:
        raise RuntimeError("tesseract not found")
    langs = pt.get_languages(config="")
    if "heb" not in langs:
        raise RuntimeError(f"heb.traineddata missing; languages: {langs}")
    img = Image.new("RGB", (600, 120), "white")
    ImageDraw.Draw(img).text((20, 40), "SMOKE TEST 12345", fill="black")
    img = img.resize((1800, 360))
    text = pt.image_to_string(img, lang="heb+eng")
    if "12345" not in text:
        raise RuntimeError(f"unexpected OCR output: {text!r}")
    return f"{exe}; langs={sorted(langs)}"


check("imports", _imports)
check("engine files", _engine_files)
check("tesseract", _tesseract)

with open(REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
sys.exit(1 if failed else 0)
