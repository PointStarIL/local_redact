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
    assert "https://runpod.io?ref=vkktvriv" in guide   # קישור הפניה של המשרד להרשמה
    assert "api.runpod.ai/v2/" in guide


# ---------- עדכון אוטומטי בהתקנת exe ----------
def test_pick_asset_prefers_setup_exe():
    from backend import updater
    assets = [{"name": "MarcusRedact.mcpb", "url": "u0"},
              {"name": "old-win64.zip", "url": "u1"},
              {"name": "DocRedact-Setup.exe", "url": "u2", "size": 5}]
    assert updater.pick_asset(assets)["url"] == "u2"
    assert updater.pick_asset(assets[:2])["url"] == "u1"
    assert updater.pick_asset(assets[:1]) is None


def test_installer_bat_waits_then_runs_setup_silently():
    from backend import updater
    exe = r"C:\Users\חיים\AppData\Local\Programs\DocRedact\DocRedact.exe"
    bat = updater.installer_bat(r"C:\Temp\DocRedact-Setup-update.exe", exe)
    lines = bat.split("\r\n")
    assert lines[1] == "chcp 65001 >nul"          # נתיב עם עברית
    wait = next(i for i, ln in enumerate(lines) if ln.startswith("tasklist"))
    setup = next(i for i, ln in enumerate(lines) if "/VERYSILENT" in ln)
    restart = next(i for i, ln in enumerate(lines) if ln == f'start "" "{exe}"')
    kill = next(i for i, ln in enumerate(lines) if ln.startswith("taskkill"))
    assert wait < kill < setup < restart
    assert 'start "" /wait' in lines[setup]
    assert '/im "DocRedact.exe"' in lines[kill]     # עותק --mcp של Claude Desktop נסגר בכוח


def test_redirect_to_other_host_drops_token():
    import urllib.request
    from backend import updater
    req = urllib.request.Request("https://api.github.com/repos/x/y/releases/assets/1",
                                 headers={"Authorization": "Bearer t", "Accept": "application/octet-stream"})
    h = updater._StripAuthOnRedirect()
    new = h.redirect_request(req, None, 302, "Found", {}, "https://objects.githubusercontent.com/abc")
    assert "Authorization" not in new.headers and new.get_header("Authorization") is None
    same = h.redirect_request(req, None, 302, "Found", {}, "https://api.github.com/other")
    assert same.get_header("Authorization") == "Bearer t"


def test_download_reads_file_url(tmp_path):
    from backend import updater
    src = tmp_path / "s.bin"
    src.write_bytes(b"x" * 3_000_000)
    dest = tmp_path / "d.bin"
    updater._download(src.as_uri(), "", str(dest))
    assert dest.read_bytes() == src.read_bytes()


def test_source_install_does_not_run_setup(monkeypatch):
    from backend import updater
    monkeypatch.setattr(updater, "install_kind", lambda: "source")
    called = []
    monkeypatch.setattr(updater, "update_via_installer", lambda *a, **k: called.append(1) or (True, ""))
    ok, _ = updater.apply_update({"available": True, "asset": {"name": "DocRedact-Setup.exe", "url": "u"}})
    assert not ok and not called


# ---------- בלי שרת מקומי כברירת מחדל ----------
def test_no_office_lan_server_by_default():
    from backend import core
    assert core.DEFAULT_CONFIG["gemma_base_url"] == ""
    assert core.engine_choice(dict(core.DEFAULT_CONFIG)) == "regex"
    assert core.engine_choice({**core.DEFAULT_CONFIG, "gemma_base_url": "http://10.0.0.5:1234/v1"}) == "both"
    assert core.engine_choice({**core.DEFAULT_CONFIG, "detect_mode": "remote"}) == "both"
    for p in ("web/index.html", "backend/core.py", "backend/engine/redact/references/llm_config.py",
              "eval/synthetic/README.md"):
        with open(os.path.join(ROOT, p), encoding="utf-8") as f:
            assert "192.168." not in f.read(), p
