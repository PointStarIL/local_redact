# -*- coding: utf-8 -*-
"""
install.py — התקנה והגדרה של MarcusRedact.

מריצים אותו פעם אחת על כל מחשב חדש (או שוב, כדי לשנות הגדרות). הוא:
  1. מאתר מפרש Python מתאים — ואם הוא עצמו רץ תחת גרסה לא נתמכת, עובר לגרסה טובה.
  2. יוצר סביבה וירטואלית `.venv` בתיקיית הפרויקט ומתקין לתוכה את requirements.txt.
  3. בודק Tesseract (OCR מקומי) ומדווח מה חסר.
  4. שואל איפה ירוץ זיהוי הישויות: שרת מרוחק (RunPod, ברירת המחדל) או LM Studio ברשת.
  5. שואל את הסודות (מפתח RunPod, Mistral) וכותב אותם ל-%APPDATA%\\MarcusRedact\\.env.
     הקובץ נמצא מחוץ לתיקיית הקוד ולכן לעולם לא נכנס לגיט.
  6. כותב config.json, מרענן את run.bat כך שיצביע ל-.venv, ומציע קיצור-דרך בשולחן העבודה.
  7. מריץ preflight אמיתי דרך המנוע עצמו כדי לאמת שהכול עובד מקצה לקצה.

חוק ברזל: הקובץ הזה משתמש בספריית התקן בלבד — הוא רץ לפני שיש תלויות מותקנות.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit

HERE = os.path.dirname(os.path.abspath(__file__))
VENV_DIR = os.path.join(HERE, ".venv")
REQ_PATH = os.path.join(HERE, "requirements.txt")
ICON_PATH = os.path.join(HERE, "icon.ico")
RUN_BAT = os.path.join(HERE, "run.bat")

# טווח הגרסאות שנבדק. מתחת למינימום — האפליקציה לא תרוץ; מעל למקסימום — ייתכן
# שאין wheels ל-opencv/pymupdf והתקנת התלויות תיכשל בקומפילציה.
MIN_PY = (3, 10)
MAX_PY = (3, 13)

# (שם החבילה ב-pip, שם המודול לייבוא) — בדיקת "מותקן" נעשית לפי המודול.
MODULES = [
    ("flask", "flask"),
    ("pywebview", "webview"),
    ("pymupdf", "fitz"),
    ("pytesseract", "pytesseract"),
    ("pillow", "PIL"),
    ("opencv-python", "cv2"),
    ("numpy", "numpy"),
    ("cryptography", "cryptography"),
]

PY_DOWNLOAD = "https://www.python.org/downloads/windows/"
TESSERACT_DOWNLOAD = "https://github.com/UB-Mannheim/tesseract/wiki"

# core.py מייבא ספריית תקן בלבד, ולכן אפשר לטעון אותו עוד לפני התקנת התלויות.
# כך ברירות המחדל, נתיבי הקונפיג וכתיבת ה-.env נשארים במקור-אמת אחד.
sys.path.insert(0, HERE)
from backend import core  # noqa: E402


# ----------------------------------------------------------------- פלט וקלט

def title(text):
    print("\n" + "=" * 68)
    print(text)
    print("=" * 68)


def step(num, text):
    print(f"\n[{num}] {text}")
    print("-" * 68)


def ok(text):
    print(f"  [OK] {text}")


def warn(text):
    print(f"  [!]  {text}")


def fail(text):
    print(f"  [X]  {text}")


INTERACTIVE = True


def mask(val):
    """Like core.mask_key, but ASCII only (the Windows console may not show other characters)."""
    if not val:
        return ""
    return ("*" * max(4, len(val) - 4)) + val[-4:]


def ask(prompt, default=""):
    """שאלה עם ברירת מחדל. Enter ריק => ברירת המחדל."""
    if not INTERACTIVE:
        return default
    suffix = f"\n    [{default}]" if default else ""
    try:
        val = input(f"  {prompt}{suffix}\n  > ").strip()
    except EOFError:
        return default
    return val or default


def ask_yes_no(prompt, default=True):
    if not INTERACTIVE:
        return default
    hint = "Y/n" if default else "y/N"
    while True:
        try:
            val = input(f"  {prompt} [{hint}] ").strip().lower()
        except EOFError:
            return default
        if not val:
            return default
        if val in ("y", "yes", "1"):
            return True
        if val in ("n", "no", "0"):
            return False
        print("     Please answer y or n.")


def ask_secret(prompt, current_masked=""):
    """קלט מוסתר. Enter ריק => אין שינוי (לעולם לא מוחק מפתח קיים בטעות)."""
    if not INTERACTIVE:
        return ""
    import getpass
    if current_masked:
        hint = f" (current: {current_masked} - press Enter to keep it)"
    else:
        hint = " (press Enter to skip)"
    try:
        return getpass.getpass(f"  {prompt}{hint}\n  > ").strip()
    except EOFError:
        return ""


# ------------------------------------------------------- איתור מפרש מתאים

def _py_version(exe):
    try:
        p = subprocess.run(
            [exe, "-c", "import sys;print('%d.%d' % sys.version_info[:2])"],
            capture_output=True, text=True, timeout=25,
            encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.match(r"(\d+)\.(\d+)", (p.stdout or "").strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def find_interpreters():
    """מחזיר [(version_tuple, path)] של כל מפרשי ה-Python שנמצאו במחשב."""
    candidates = []

    # ה-py launcher הוא המקור האמין ביותר ברשימת ההתקנות
    try:
        p = subprocess.run(["py", "-0p"], capture_output=True, text=True,
                           timeout=25, encoding="utf-8", errors="replace")
        for line in (p.stdout or "").splitlines():
            m = re.search(r"([A-Za-z]:\\[^\r\n]*?python\.exe)", line)
            if m:
                candidates.append(m.group(1))
    except (OSError, subprocess.SubprocessError):
        pass

    for name in ("python", "python3"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    localapp = os.environ.get("LOCALAPPDATA", "")
    progfiles = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    for minor in range(MAX_PY[1], MIN_PY[1] - 1, -1):
        tag = f"Python3{minor}"
        if localapp:
            candidates.append(os.path.join(localapp, "Programs", "Python", tag, "python.exe"))
        candidates.append(os.path.join(rf"C:\Python3{minor}", "python.exe"))
        candidates.append(os.path.join(progfiles, tag, "python.exe"))

    seen, out = set(), []
    for cand in candidates:
        cand = os.path.normpath(cand)
        if not os.path.isfile(cand) or cand.lower() in seen:
            continue
        seen.add(cand.lower())
        ver = _py_version(cand)
        if ver:
            out.append((ver, cand))
    return out


def pick_base_python(allow_switch):
    """מחזיר נתיב למפרש שאיתו תיבנה ה-venv, או None אם אין מתאים."""
    current = sys.version_info[:2]
    ver_str = "%d.%d" % current

    if MIN_PY <= current <= MAX_PY:
        ok(f"Python {ver_str} - supported  ({sys.executable})")
        return sys.executable

    if current < MIN_PY:
        warn(f"Python {ver_str} is too old ({MIN_PY[0]}.{MIN_PY[1]} or newer is required).")
    else:
        warn(f"Python {ver_str} is newer than the tested version ({MAX_PY[0]}.{MAX_PY[1]}); "
             "ready-made opencv/pymupdf packages may be missing.")

    others = [(v, p) for v, p in find_interpreters() if MIN_PY <= v <= MAX_PY]
    if others:
        best_ver, best_path = max(others)
        ok("Found a suitable version: Python %d.%d  (%s)" % (best_ver + (best_path,)))
        if allow_switch:
            return best_path
        return best_path

    fail("No supported Python version was found on this computer.")
    print(f"     Install Python {MIN_PY[0]}.{MIN_PY[1]}-{MAX_PY[0]}.{MAX_PY[1]} from:")
    print(f"     {PY_DOWNLOAD}")
    print('     and tick "Add python.exe to PATH" during setup.')
    if current > MAX_PY and ask_yes_no(f"Continue anyway with Python {ver_str}?", default=False):
        return sys.executable
    return None


# --------------------------------------------------------------- venv ותלויות

def venv_python(kind="python"):
    sub = "Scripts" if os.name == "nt" else "bin"
    suffix = ".exe" if os.name == "nt" else ""
    return os.path.join(VENV_DIR, sub, kind + suffix)


def ensure_venv(base_python):
    """יוצר את .venv אם צריך. מחזיר נתיב ל-python.exe שבתוכה, או None בכישלון."""
    vpy = venv_python("python")

    if os.path.isfile(vpy):
        ver = _py_version(vpy)
        if ver and MIN_PY <= ver <= MAX_PY:
            ok("Virtual environment exists: .venv  (Python %d.%d)" % ver)
            return vpy
        warn(".venv exists but is broken or uses an unsupported Python.")
        if not ask_yes_no("Delete and rebuild it?", default=True):
            return None
        shutil.rmtree(VENV_DIR, ignore_errors=True)
    elif os.path.isdir(VENV_DIR):
        warn(".venv exists but has no Scripts folder - it will be rebuilt.")
        if not ask_yes_no("Delete and rebuild it?", default=True):
            return None
        shutil.rmtree(VENV_DIR, ignore_errors=True)

    print("  Creating virtual environment in .venv ... (a few seconds)")
    p = subprocess.run([base_python, "-m", "venv", VENV_DIR],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0 or not os.path.isfile(vpy):
        fail("Creating the virtual environment failed.")
        print((p.stderr or p.stdout or "").strip()[:1500])
        return None
    ok("Virtual environment created: .venv")
    return vpy


def missing_modules(vpy):
    """מחזיר רשימת שמות מודולים שאינם מותקנים ב-venv."""
    code = (
        "import importlib.util, json, sys\n"
        "out = []\n"
        "for name in json.loads(sys.argv[1]):\n"
        "    try:\n"
        "        if importlib.util.find_spec(name) is None:\n"
        "            out.append(name)\n"
        "    except Exception:\n"
        "        out.append(name)\n"
        "print(json.dumps(out))\n"
    )
    names = [imp for _, imp in MODULES]
    p = subprocess.run([vpy, "-c", code, json.dumps(names)],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return json.loads((p.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return names  # לא הצלחנו לבדוק — נניח שהכול חסר ונתקין


def install_requirements(vpy):
    missing = missing_modules(vpy)
    if not missing:
        ok("All dependencies are already installed.")
        return True

    pkgs = [pkg for pkg, imp in MODULES if imp in missing]
    print(f"  Missing dependencies: {', '.join(pkgs)}")
    print("  Installing from requirements.txt ... (the first download may take a few minutes)\n")
    p = subprocess.run([vpy, "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", REQ_PATH])
    print()
    if p.returncode != 0:
        fail("pip failed. Check the internet connection / permissions and try again.")
        return False

    still = missing_modules(vpy)
    if still:
        fail(f"Still missing modules: {', '.join(still)}")
        return False
    ok("All dependencies installed successfully.")
    return True


# ------------------------------------------------------------------ Tesseract

def check_tesseract(vpy):
    """מריץ את בדיקת ה-OCR של המנוע עצמו, כדי שהתשובה תהיה זהה לזו של האפליקציה."""
    ocr_dir = os.path.join(HERE, "backend", "engine", "ocr", "scripts")
    code = (
        "import sys, json\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import _common\n"
        "avail, detail = _common.tesseract_available()\n"
        "exe = _common.find_tesseract_exe() or ''\n"
        "print(json.dumps({'ok': bool(avail), 'detail': detail, 'exe': exe}))\n"
    )
    p = subprocess.run([vpy, "-c", code, ocr_dir], cwd=ocr_dir,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        info = json.loads((p.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        warn("Could not check Tesseract: " + ((p.stderr or "").strip()[:200] or "unknown error"))
        return False

    if not info.get("ok"):
        warn("Local OCR is not available.")
        print("     Without Tesseract, scanned documents cannot be read.")
        print(f"     Download (also tick Hebrew during setup): {TESSERACT_DOWNLOAD}")
        return False

    ok("Tesseract is available: " + (info.get("exe") or ""))

    # שפת עברית — בלעדיה ה-OCR ירוץ אך יחזיר ג'יבריש על מסמכים בעברית
    exe = info.get("exe") or ""
    tessdata = os.environ.get("TESSDATA_PREFIX") or (
        os.path.join(os.path.dirname(exe), "tessdata") if exe else "")
    if tessdata and os.path.isdir(tessdata):
        if os.path.isfile(os.path.join(tessdata, "heb.traineddata")):
            ok("Hebrew language pack (heb.traineddata) is installed.")
        else:
            warn("Hebrew language pack heb.traineddata is missing.")
            print(f"     Reinstall Tesseract with Hebrew ticked, or download the file into {tessdata}")
    return True


# --------------------------------------------------------------- שרת Gemma

HOSTNAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")


def normalize_base_url(raw, default_port=1234):
    """הופך '10.0.0.5' / 'host:1234' / URL מלא לכתובת בסיס תקנית שמסתיימת ב-/v1.

    פורט 1234 (ברירת המחדל של LM Studio) מתווסף רק כשהמשתמש לא ציין סכימה —
    כלומר כשהקליד IP בלבד. 'https://host/v1' נשאר על הפורט התקני של https.
    מחזיר '' אם הקלט אינו כתובת תקינה.
    """
    s = (raw or "").strip().strip('"').strip("'")
    if not s:
        return ""
    had_scheme = "://" in s
    if not had_scheme:
        s = "http://" + s
    try:
        p = urlsplit(s)
        host, port = p.hostname, p.port
    except ValueError:      # פורט לא מספרי
        return ""
    if not host or not HOSTNAME_RE.match(host):
        return ""
    if port is None and not had_scheme:
        port = default_port

    path = (p.path or "").rstrip("/")
    for tail in ("/chat/completions", "/models"):   # המשתמש הדביק endpoint מלא
        if path.endswith(tail):
            path = path[: -len(tail)]
            break
    if not path.endswith("/v1"):
        path = path + "/v1"

    netloc = f"{host}:{port}" if port is not None else host
    return urlunsplit((p.scheme or "http", netloc, path, "", ""))


def probe_models(base_url, token, timeout=12):
    """GET {base}/models — אותה בדיקה שהמנוע עושה. מחזיר (ok, models, error)."""
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token or 'lm-studio'}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return True, [m.get("id") for m in data.get("data", []) if m.get("id")], ""
    except urllib.error.HTTPError as e:
        return False, [], f"HTTP {e.code} {e.reason}"
    except urllib.error.URLError as e:
        return False, [], str(e.reason)
    except Exception as e:  # noqa: BLE001
        return False, [], str(e)


def configure_gemma(cfg):
    """שואל כתובת, טוקן ומודל — ומאמת מול השרת. מחזיר dict עדכון לקונפיג."""
    current_url = cfg.get("gemma_base_url") or core.DEFAULT_CONFIG["gemma_base_url"]
    token = cfg.get("token") or ""
    models = []
    base_url = current_url

    while True:
        raw = ask("LM Studio server address - an IP is enough (port 1234 and /v1 are added):",
                  default=current_url)
        candidate = normalize_base_url(raw)
        if not candidate:
            fail("Invalid address. Example: 10.0.0.5")
            continue
        base_url = candidate
        print(f"  Checking connection to {base_url}/models ...")
        reachable, models, err = probe_models(base_url, token)
        if reachable:
            ok(f"Server responds. Loaded models: {', '.join(models) or '(none)'}")
            break

        fail(f"No response: {err}")
        if "401" in err or "403" in err:
            print("     The server seems to require a token - continuing; it will be checked again after the token.")
            break
        print("     Make sure LM Studio is running on the server with the model loaded,")
        print("     serving on the LAN (Server -> Serve on Local Network), and the port is open in the firewall.")
        if not ask_yes_no("Try another address?", default=True):
            warn("Continuing with this address without verification.")
            break
        current_url = base_url

    # --- טוקן ---
    print()
    print("  Server access token (LM Studio usually accepts any string; if none is set, press Enter).")
    new_token = ask_secret("Token:", mask(token))
    if new_token:
        token = new_token
        print("  Checking again with the new token ...")
        reachable, models2, err = probe_models(base_url, token)
        if reachable:
            models = models2
            ok("Token accepted.")
        else:
            fail(f"Check with the token failed: {err}")

    # --- מודל ---
    print()
    current_model = cfg.get("gemma_model") or core.DEFAULT_CONFIG["gemma_model"]
    if models:
        if current_model in models:
            ok(f"Target model '{current_model}' is loaded on the server.")
        else:
            warn(f"Target model '{current_model}' is not among the loaded models.")
        print("  Available models:")
        for i, m in enumerate(models, 1):
            print(f"     {i}. {m}")
        choice = ask("Choose a number, or type a model name:", default=current_model)
        if choice.isdigit() and 1 <= int(choice) <= len(models):
            current_model = models[int(choice) - 1]
        elif choice:
            current_model = choice
    else:
        current_model = ask("Model name:", default=current_model)
    ok(f"Model: {current_model}")

    return {"gemma_base_url": base_url, "gemma_model": current_model, "token": token}


# ------------------------------------------------------- שרת מרוחק (RunPod)

RUNPOD_ID_RE = re.compile(r"^[a-z0-9]{6,40}$")


def normalize_remote_url(raw):
    """מזהה Endpoint של RunPod ('6abc...') או כתובת https מלאה -> כתובת בסיס תואמת OpenAI.
    מחזיר '' אם הקלט אינו תקין. http רגיל נדחה: הטקסט יוצא מהמחשב ולכן רק בהצפנה."""
    s = (raw or "").strip().strip('"').strip("'").rstrip("/")
    if not s:
        return ""
    if RUNPOD_ID_RE.match(s):
        return f"https://api.runpod.ai/v2/{s}/openai/v1"
    if not s.lower().startswith("https://"):
        return ""
    try:
        p = urlsplit(s)
        if not p.hostname or not HOSTNAME_RE.match(p.hostname):
            return ""
    except ValueError:
        return ""
    for tail in ("/chat/completions", "/models"):   # המשתמש הדביק endpoint מלא
        if s.endswith(tail):
            s = s[: -len(tail)]
            break
    return s


def configure_remote(cfg):
    """שואל כתובת/מזהה Endpoint, מודל ומפתח API. מחזיר dict עדכון לקונפיג."""
    env = core.read_env_file()
    current_url = cfg.get("remote_base_url") or ""
    print("  NOTE: in this mode sanitized text leaves the computer for the remote server")
    print("  (the redaction itself always happens locally).")
    print("  Find the Endpoint ID in RunPod -> Serverless -> your endpoint (a string like 6abc12xyz).")
    while True:
        raw = ask("RunPod Endpoint ID, or a full https address:", default=current_url)
        if not raw:
            warn("No address entered - remote server not configured. You can set it later (set_secrets.bat).")
            return {}
        url = normalize_remote_url(raw)
        if url:
            break
        fail("Invalid input. Example: 6abc12xyz  or  https://api.runpod.ai/v2/6abc12xyz/openai/v1")
    ok(f"Address: {url}")

    model = ask("Model name on the server:", default=cfg.get("remote_model")
                or core.DEFAULT_CONFIG["remote_model"])

    print()
    print("  RunPod API key (Settings -> API Keys). Typing is hidden and will not show on screen.")
    key = ask_secret("RunPod API key:", mask(env.get("REMOTE_LLM_API_KEY", "")))
    if key:
        core.write_env_vars({"REMOTE_LLM_API_KEY": key})
        ok("Key saved to the local .env file.")
    elif not env.get("REMOTE_LLM_API_KEY"):
        warn("No key entered. You can add it later with set_secrets.bat or in the app settings.")
    return {"detect_mode": "remote", "remote_base_url": url, "remote_model": model}


def configure_detection(cfg):
    """בחירת מנוע הזיהוי. מחזיר dict עדכון לקונפיג (ריק = ללא שינוי)."""
    current = cfg.get("detect_mode") or "local"
    has_remote = bool(cfg.get("remote_base_url"))
    default = "2" if (current == "local" and not has_remote and os.path.isfile(core.CONFIG_PATH)
                      and cfg.get("gemma_base_url") != core.DEFAULT_CONFIG["gemma_base_url"]) else "1"
    print("  Where should identifying details be detected?")
    print("     1. Remote server (RunPod) - recommended")
    print("     2. Local server on the office network (LM Studio)")
    print("     3. Not now (can be set later in the app settings)")
    while True:
        choice = ask("Choose 1, 2 or 3:", default=default)
        if choice in ("1", "2", "3"):
            break
        print("     Please answer 1, 2 or 3.")
    if choice == "1":
        return configure_remote(cfg)
    if choice == "2":
        upd = configure_gemma(cfg)
        upd["detect_mode"] = "local"
        return upd
    warn("Skipped. Without a detection server, redaction falls back to patterns and the names list only.")
    return {}


# ------------------------------------------------------------- קובץ המפתחות

def configure_keys():
    """יוצר/מעדכן את %APPDATA%\\MarcusRedact\\.env."""
    env = core.read_env_file()
    updates = {}

    print("  Cloud OCR fallback (Mistral) - optional.")
    print("  Note: it uploads documents to an external server, so it is off by default")
    print("  and can only be turned on in the app settings.")
    key = ask_secret("Mistral API key:", mask(env.get("MISTRAL_API_KEY", "")))
    if key:
        updates["MISTRAL_API_KEY"] = key

    print()
    print("  GitHub token - not needed: the repo is public and auto-update works without it.")
    print("  (Enter one only if the repo becomes private; fine-grained with Contents: read.)")
    tok = ask_secret("GitHub token:", mask(env.get("GITHUB_TOKEN", "")))
    if tok:
        updates["GITHUB_TOKEN"] = tok

    # נכתב גם כשאין עדכונים — כדי שהקובץ יווצר עם הכותרת שלו
    core.write_env_vars(updates)
    ok(f"Secrets file: {core.ENV_PATH}")
    if updates:
        ok("Saved: " + ", ".join(sorted(updates)))
    return updates


# ------------------------------------------------------- קיצורי הפעלה

RUN_BAT_CONTENT = """@echo off
rem ---------------------------------------------------------------------------
rem  MarcusRedact launcher. Generated by install.py -- run install.bat to refresh.
rem
rem  ASCII ONLY -- see the note at the top of install.bat for why.
rem
rem  Points explicitly at the .venv interpreter next to this file. That is what
rem  prevents the silent failure: a bare "pythonw" from PATH may resolve to a
rem  Python without the dependencies, and because pythonw has no console the
rem  ModuleNotFoundError is swallowed and the window simply never opens.
rem
rem  Runtime errors are logged to %APPDATA%\\MarcusRedact\\app.log
rem ---------------------------------------------------------------------------
if not exist "%~dp0.venv\\Scripts\\pythonw.exe" (
  echo.
  echo   Not installed yet - starting the installer...
  echo.
  call "%~dp0install.bat"
  exit /b
)
start "" "%~dp0.venv\\Scripts\\pythonw.exe" "%~dp0app.py"
exit
"""


def write_run_bat():
    """כותב run.bat שמצביע ל-.venv בנתיב יחסי.

    נתיב יחסי ולא מוחלט, כדי שאפשר יהיה להעביר/לשנות שם לתיקייה — ובעיקר כדי
    שהקובץ יהיה תקף גם כשמפיצים את הפרויקט כ-ZIP למחשב אחר.
    """
    # אם התוכן זהה (בהתעלמות מסוף-שורה) לא כותבים: run.bat נמצא בגיט, ושינוי בו
    # היה גורם לעדכון האוטומטי (git pull) לסרב בגלל "שינויים מקומיים".
    try:
        with open(RUN_BAT, encoding="ascii", newline="") as f:
            if f.read().replace("\r\n", "\n") == RUN_BAT_CONTENT:
                ok("run.bat points to the .venv in the project folder")
                return
    except (OSError, UnicodeDecodeError):
        pass
    # בלי BOM: cmd.exe היה מפרש אותו כחלק מהפקודה הראשונה ונופל
    with open(RUN_BAT, "w", encoding="ascii", newline="\r\n") as f:
        f.write(RUN_BAT_CONTENT)
    ok("run.bat points to the .venv in the project folder")


def create_shortcut(vpyw):
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.join(os.environ.get("USERPROFILE", ""), "OneDrive", "Desktop")
    if not os.path.isdir(desktop):
        warn("Desktop folder not found - skipping the shortcut.")
        return
    lnk = os.path.join(desktop, "השחרת מסמכים.lnk")

    ps = os.path.join(HERE, "_shortcut.ps1")
    icon = ICON_PATH if os.path.isfile(ICON_PATH) else vpyw
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut({lnk})\n"
        "$s.TargetPath = {target}\n"
        "$s.Arguments = {args}\n"
        "$s.WorkingDirectory = {wd}\n"
        "$s.IconLocation = {icon}\n"
        "$s.Description = 'MarcusRedact — השחרת מסמכים'\n"
        "$s.Save()\n"
    ).format(
        lnk=_ps_quote(lnk), target=_ps_quote(vpyw),
        args=_ps_quote('"%s"' % os.path.join(HERE, "app.py")),
        wd=_ps_quote(HERE), icon=_ps_quote(icon),
    )
    try:
        with open(ps, "w", encoding="utf-8-sig") as f:
            f.write(script)
        p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-File", ps], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        if p.returncode == 0 and os.path.isfile(lnk):
            ok("Desktop shortcut created.")
        else:
            warn("Creating the shortcut failed: " + ((p.stderr or "").strip()[:200]))
    except (OSError, subprocess.SubprocessError) as e:
        warn(f"Creating the shortcut failed: {e}")
    finally:
        try:
            os.remove(ps)
        except OSError:
            pass


def _ps_quote(s):
    """מחרוזת PowerShell בגרשיים בודדים (ללא הרחבת משתנים)."""
    return "'" + str(s).replace("'", "''") + "'"


# ---------------------------------------------------------------- אימות סופי

def final_check(vpy):
    """מריץ את preflight האמיתי של המנוע — הבדיקה הקרובה ביותר להרצה אמיתית."""
    code = (
        "import sys, json\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from backend import core\n"
        "good, info = core.preflight(core.load_config())\n"
        "print(json.dumps({'ok': bool(good), 'info': info}, ensure_ascii=False))\n"
    )
    p = subprocess.run([vpy, "-c", code, HERE], cwd=HERE,
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        res = json.loads((p.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        warn("The preflight check returned no answer:")
        print((p.stderr or "").strip()[:800])
        return False

    info = res.get("info") or {}
    if res.get("ok") and info.get("none"):
        ok("No model server configured: detection will use rules and the client card.")
        return True
    if res.get("ok"):
        ok("Preflight passed: the engine talks to the detection server.")
        if info.get("target_present") is False:
            warn(f"But the target model '{info.get('target')}' is not loaded on the server right now.")
        return True

    fail("Preflight failed (details are shown in the app: Settings -> Test connection).")
    print(f"     Address checked: {info.get('url')}")
    print("     The app will open, but smart redaction will not work until the server is reachable.")
    return False


# --------------------------------------------------------------------- main

def main():
    global INTERACTIVE

    parser = argparse.ArgumentParser(description="MarcusRedact setup")
    parser.add_argument("--skip-deps", action="store_true",
                        help="skip creating the venv and installing dependencies")
    parser.add_argument("--skip-config", action="store_true",
                        help="skip the configuration questions (dependencies only)")
    parser.add_argument("--no-input", action="store_true",
                        help="no questions - use the existing values")
    parser.add_argument("--secrets", action="store_true",
                        help="only the detection server and secrets (.env) - no install")
    parser.add_argument("--no-switch", action="store_true",
                        help="internal: do not switch to another Python interpreter")
    args = parser.parse_args()

    INTERACTIVE = not args.no_input and sys.stdin is not None and sys.stdin.isatty()

    # SSLKEYLOGFILE שמצביע לנתיב ללא הרשאת כתיבה מפיל כל חיבור HTTPS בתהליך
    os.environ.pop("SSLKEYLOGFILE", None)

    title("MarcusRedact setup - document redaction")
    print(f"Project folder: {HERE}")

    if args.secrets:
        step(1, "Detection server")
        cfg = core.save_config(configure_detection(core.load_config()))
        ok(f"Saved: {core.CONFIG_PATH}")
        step(2, "Secrets (.env)")
        configure_keys()
        title("Secrets saved. Restart the app for them to take effect.")
        return 0

    # --- 1. מפרש ---
    step(1, "Checking Python")
    base_python = pick_base_python(allow_switch=not args.no_switch)
    if not base_python:
        return 1
    if os.path.normcase(base_python) != os.path.normcase(sys.executable) and not args.no_switch:
        print(f"\n  Continuing the setup with {base_python}\n")
        rest = [a for a in sys.argv[1:] if a != "--no-switch"]
        return subprocess.run([base_python, os.path.abspath(__file__),
                               "--no-switch"] + rest).returncode

    # --- 2. venv + תלויות ---
    vpy = venv_python("python")
    if args.skip_deps:
        step(2, "Installing dependencies - skipped (--skip-deps)")
        if not os.path.isfile(vpy):
            fail("No .venv. Run without --skip-deps.")
            return 1
    else:
        step(2, "Virtual environment and dependencies")
        vpy = ensure_venv(base_python)
        if not vpy:
            return 1
        if not install_requirements(vpy):
            return 1

        step(3, "Local OCR (Tesseract)")
        check_tesseract(vpy)

    if args.skip_config:
        title("Dependencies installed (configuration skipped).")
        return 0

    # --- 4. שרת הזיהוי ---
    step(4, "Detection server")
    cfg = core.load_config()
    updates = configure_detection(cfg)
    cfg = core.save_config(updates)
    ok(f"Saved: {core.CONFIG_PATH}")

    # --- 5. מפתחות ---
    step(5, "Secrets (.env)")
    configure_keys()

    # --- 6. קיצורי הפעלה ---
    step(6, "Launch shortcuts")
    vpyw = venv_python("pythonw")
    if not os.path.isfile(vpyw):
        vpyw = vpy
    write_run_bat()
    try:
        core.write_mcp_launcher(python=vpy)
        ok("Claude connection: the MarcusRedact.mcpb extension will find the app automatically")
    except OSError as e:
        warn(f"Could not write the Claude connection file ({e})")
    if ask_yes_no("Create a desktop shortcut?", default=True):
        create_shortcut(vpyw)

    # --- 7. אימות ---
    step(7, "Final check")
    if core.is_remote(cfg):
        print("  A RunPod check may wake a worker (up to ~3 minutes on a cold start, small cost).")
        if ask_yes_no("Test the server connection now?", default=True):
            final_check(vpy)
        else:
            warn("Check skipped. You can test in the app: Settings -> Test connection.")
    elif updates:
        final_check(vpy)
    else:
        warn("No detection server configured - skipping the check.")

    title("Setup complete")
    print("To start the app:")
    print(f"  -  double-click  {RUN_BAT}")
    print("  -  or use the desktop shortcut")
    print()
    print("Saved settings:")
    if core.is_remote(cfg):
        print("  Mode      : remote server")
        print(f"  Address   : {cfg.get('remote_base_url')}")
        print(f"  Model     : {cfg.get('remote_model')}")
        print(f"  API key   : {mask(core.read_env_file().get('REMOTE_LLM_API_KEY', '')) or '(not set)'}")
    else:
        print(f"  LM Studio : {cfg.get('gemma_base_url')}")
        print(f"  Model     : {cfg.get('gemma_model')}")
        print(f"  Token     : {mask(cfg.get('token')) or '(not set)'}")
    print(f"  Config    : {core.CONFIG_PATH}")
    print(f"  Secrets   : {core.ENV_PATH}")
    print(f"  Log       : {os.path.join(core.APPDATA, 'app.log')}")
    print()
    print("To change secrets: set_secrets.bat. Other settings: the app settings screen or install.bat.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nSetup cancelled.")
        sys.exit(130)
