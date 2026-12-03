# -*- coding: utf-8 -*-
"""מתקין ה-exe לחברים: Tesseract המצורף נמצא, והאריזה לא מכניסה סודות או הגדרות משרד."""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OCR_COMMON = os.path.join(ROOT, "backend", "engine", "ocr", "scripts", "_common.py")


def _load_ocr_common():
    spec = importlib.util.spec_from_file_location("ocr_common_test", OCR_COMMON)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bundled_tesseract_wins_when_frozen(tmp_path, monkeypatch):
    app_dir = tmp_path / "DocRedact"
    (app_dir / "tesseract").mkdir(parents=True)
    bundled = app_dir / "tesseract" / "tesseract.exe"
    bundled.write_bytes(b"")
    other = tmp_path / "other"
    other.mkdir()
    (other / "tesseract").write_bytes(b"")
    (other / "tesseract").chmod(0o755)

    mod = _load_ocr_common()
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setenv("PATH", str(other))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "DocRedact.exe"))
    assert mod.find_tesseract_exe() == str(bundled)


def test_bundled_tesseract_ignored_when_not_frozen(tmp_path, monkeypatch):
    app_dir = tmp_path / "py"
    (app_dir / "tesseract").mkdir(parents=True)
    (app_dir / "tesseract" / "tesseract.exe").write_bytes(b"")
    mod = _load_ocr_common()
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "executable", str(app_dir / "python.exe"))
    assert mod.find_tesseract_exe() != str(app_dir / "tesseract" / "tesseract.exe")


def test_installer_ships_no_secrets_or_office_config():
    with open(os.path.join(ROOT, "installer", "DocRedact.iss"), encoding="utf-8-sig") as f:
        iss = f.read()
    sources = [ln for ln in iss.splitlines() if ln.strip().startswith("Source:")]
    assert sources, "no [Files] entries"
    for ln in sources:
        assert "dist\\DocRedact\\" in ln or '"runpod-guide.html"' in ln, ln
        low = ln.lower()
        for bad in (".env", "appdata", "config.json", ".key", "clients", "jobs"):
            assert bad not in low, ln
    # התקנה למשתמש (בלי מנהל) כדי שהעדכון מתוך התוכנה יוכל להחליף קבצים
    assert "PrivilegesRequired=lowest" in iss


def test_spec_collects_engine_imports():
    """סקריפטי המנוע רצים מקבצי נתונים (--engine-exec), ולכן ה-spec חייב לאסוף את הייבואים שלהם."""
    import ast
    with open(os.path.join(ROOT, "MarcusRedact.spec"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "engine_imports")
    ns = {"os": os, "ast": ast, "ENGINE": os.path.join(ROOT, "backend", "engine")}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "spec", "exec"), ns)
    mods = ns["engine_imports"]()
    for m in ("cv2", "fitz", "pytesseract", "argparse", "csv", "difflib"):
        assert m in mods, m
    # סקריפטים אחים (מצורפים כקבצים) לא נכנסים כ-hiddenimports
    for local in ("_common", "sanitize", "map_boxes", "llm_config"):
        assert local not in mods, local


def test_installer_names_and_runpod_guide():
    with open(os.path.join(ROOT, "installer", "DocRedact.iss"), encoding="utf-8-sig") as f:
        iss = f.read()
    assert "AppName=DocRedact" in iss and "OutputBaseFilename=DocRedact-Setup" in iss
    assert "MarcusRedact" not in iss.replace("MarcusRedact.spec", "").replace("%APPDATA%\\MarcusRedact", "")
    assert '{userdesktop}\\השחרת מסמכים"' in iss
    assert '{userdesktop}\\איך פותחים חשבון RunPod"; Filename: "{app}\\docs\\runpod-guide.html"' in iss
    with open(os.path.join(ROOT, "installer", "runpod-guide.html"), encoding="utf-8") as f:
        guide = f.read()
    assert 'dir="rtl"' in guide and "<script" not in guide  # עמוד מקומי, בלי טעינה מהרשת
    assert "api.runpod.ai/v2/" in guide
