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
    print(f"  \u2713 {text}")


def warn(text):
    print(f"  ! {text}")


def fail(text):
    print(f"  \u2717 {text}")


INTERACTIVE = True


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
        if val in ("y", "yes", "כ", "כן", "1"):
            return True
        if val in ("n", "no", "ל", "לא", "0"):
            return False
        print("     ענה y או n.")


def ask_secret(prompt, current_masked=""):
    """קלט מוסתר. Enter ריק => אין שינוי (לעולם לא מוחק מפתח קיים בטעות)."""
    if not INTERACTIVE:
        return ""
    import getpass
    if current_masked:
        hint = f" (קיים: {current_masked} — Enter כדי להשאיר)"
    else:
        hint = " (Enter כדי לדלג)"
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
        ok(f"Python {ver_str} — נתמך  ({sys.executable})")
        return sys.executable

    if current < MIN_PY:
        warn(f"Python {ver_str} ישן מדי (נדרש {MIN_PY[0]}.{MIN_PY[1]} ומעלה).")
    else:
        warn(f"Python {ver_str} חדש מהגרסה שנבדקה ({MAX_PY[0]}.{MAX_PY[1]}); "
             "ייתכן שאין חבילות מוכנות ל-opencv/pymupdf.")

    others = [(v, p) for v, p in find_interpreters() if MIN_PY <= v <= MAX_PY]
    if others:
        best_ver, best_path = max(others)
        ok("נמצאה גרסה מתאימה: Python %d.%d  (%s)" % (best_ver + (best_path,)))
        if allow_switch:
            return best_path
        return best_path

    fail("לא נמצאה במחשב גרסת Python נתמכת.")
    print(f"     התקן Python {MIN_PY[0]}.{MIN_PY[1]}–{MAX_PY[0]}.{MAX_PY[1]} מ:")
    print(f"     {PY_DOWNLOAD}")
    print('     בהתקנה סמן "Add python.exe to PATH".')
    if current > MAX_PY and ask_yes_no(f"להמשיך בכל זאת עם Python {ver_str}?", default=False):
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
            ok("סביבה וירטואלית קיימת: .venv  (Python %d.%d)" % ver)
            return vpy
        warn(".venv קיימת אך פגומה או בגרסה לא נתמכת.")
        if not ask_yes_no("למחוק ולבנות אותה מחדש?", default=True):
            return None
        shutil.rmtree(VENV_DIR, ignore_errors=True)
    elif os.path.isdir(VENV_DIR):
        warn(".venv קיימת אך חסרה בה תיקיית Scripts — נבנה מחדש.")
        if not ask_yes_no("למחוק ולבנות אותה מחדש?", default=True):
            return None
        shutil.rmtree(VENV_DIR, ignore_errors=True)

    print("  בונה סביבה וירטואלית ב-.venv … (עשוי לקחת כמה שניות)")
    p = subprocess.run([base_python, "-m", "venv", VENV_DIR],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0 or not os.path.isfile(vpy):
        fail("יצירת הסביבה הווירטואלית נכשלה.")
        print((p.stderr or p.stdout or "").strip()[:1500])
        return None
    ok("נוצרה סביבה וירטואלית: .venv")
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
        ok("כל התלויות כבר מותקנות.")
        return True

    pkgs = [pkg for pkg, imp in MODULES if imp in missing]
    print(f"  חסרות תלויות: {', '.join(pkgs)}")
    print("  מתקין מ-requirements.txt … (הורדה ראשונה עשויה לקחת כמה דקות)\n")
    p = subprocess.run([vpy, "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", REQ_PATH])
    print()
    if p.returncode != 0:
        fail("pip נכשל. בדוק חיבור לאינטרנט / הרשאות ונסה שוב.")
        return False

    still = missing_modules(vpy)
    if still:
        fail(f"עדיין חסרים המודולים: {', '.join(still)}")
        return False
    ok("כל התלויות הותקנו בהצלחה.")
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
        warn("לא ניתן לבדוק את Tesseract: " + ((p.stderr or "").strip()[:200] or "שגיאה לא ידועה"))
        return False

    if not info.get("ok"):
        warn("OCR מקומי לא זמין — " + (info.get("detail") or ""))
        print("     בלי Tesseract לא ניתן לקרוא מסמכים סרוקים.")
        print(f"     הורדה (סמן בהתקנה גם Hebrew): {TESSERACT_DOWNLOAD}")
        return False

    ok(info.get("detail") or "Tesseract זמין")

    # שפת עברית — בלעדיה ה-OCR ירוץ אך יחזיר ג'יבריש על מסמכים בעברית
    exe = info.get("exe") or ""
    tessdata = os.environ.get("TESSDATA_PREFIX") or (
        os.path.join(os.path.dirname(exe), "tessdata") if exe else "")
    if tessdata and os.path.isdir(tessdata):
        if os.path.isfile(os.path.join(tessdata, "heb.traineddata")):
            ok("חבילת השפה העברית (heb.traineddata) מותקנת.")
        else:
            warn("חסרה חבילת השפה העברית heb.traineddata.")
            print(f"     התקן מחדש את Tesseract וסמן Hebrew, או הורד את הקובץ אל {tessdata}")
    return True


# --------------------------------------------------------------- שרת Gemma

HOSTNAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")


def normalize_base_url(raw, default_port=1234):
    """הופך '192.168.10.216' / 'host:1234' / URL מלא לכתובת בסיס תקנית שמסתיימת ב-/v1.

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
        raw = ask("כתובת שרת ה-Gemma — מספיק כתובת IP (הפורט 1234 ו-/v1 יתווספו לבד):",
                  default=current_url)
        candidate = normalize_base_url(raw)
        if not candidate:
            fail("כתובת לא תקינה. דוגמה: 192.168.10.216")
            continue
        base_url = candidate
        print(f"  בודק חיבור אל {base_url}/models …")
        reachable, models, err = probe_models(base_url, token)
        if reachable:
            ok(f"השרת עונה. מודלים טעונים: {', '.join(models) or '(אין)'}")
            break

        fail(f"אין מענה: {err}")
        if "401" in err or "403" in err:
            print("     נראה שהשרת דורש טוקן — נמשיך, והבדיקה תחזור אחרי הזנת הטוקן.")
            break
        print("     ודא ש-LM Studio פועל על השרת, שהמודל טעון,")
        print("     ושהשרת מאזין ל-LAN (Server → Serve on Local Network) ושהפורט פתוח בחומת האש.")
        if not ask_yes_no("לנסות כתובת אחרת?", default=True):
            warn("ממשיכים עם הכתובת הזו בלי אימות.")
            break
        current_url = base_url

    # --- טוקן ---
    print()
    print("  טוקן הגישה לשרת (LM Studio מקבל בדרך כלל כל מחרוזת; אם לא הוגדר טוקן — Enter).")
    new_token = ask_secret("טוקן:", core.mask_key(token))
    if new_token:
        token = new_token
        print(f"  בודק שוב עם הטוקן החדש …")
        reachable, models2, err = probe_models(base_url, token)
        if reachable:
            models = models2
            ok("הטוקן התקבל.")
        else:
            fail(f"הבדיקה עם הטוקן נכשלה: {err}")

    # --- מודל ---
    print()
    current_model = cfg.get("gemma_model") or core.DEFAULT_CONFIG["gemma_model"]
    if models:
        if current_model in models:
            ok(f"מודל היעד '{current_model}' טעון בשרת.")
        else:
            warn(f"מודל היעד '{current_model}' אינו ברשימת המודלים הטעונים.")
        print("  מודלים זמינים:")
        for i, m in enumerate(models, 1):
            print(f"     {i}. {m}")
        choice = ask("בחר מספר, או הקלד שם מודל:", default=current_model)
        if choice.isdigit() and 1 <= int(choice) <= len(models):
            current_model = models[int(choice) - 1]
        elif choice:
            current_model = choice
    else:
        current_model = ask("שם המודל:", default=current_model)
    ok(f"מודל: {current_model}")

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
    print("  ⚠️  במצב זה טקסט מחוטא יוצא מהמחשב לשרת המרוחק (ההשחרה עצמה תמיד מקומית).")
    print("  את מזהה ה-Endpoint מוצאים ב-RunPod → Serverless → שם ה-Endpoint (מחרוזת כמו 6abc12xyz).")
    while True:
        raw = ask("מזהה ה-Endpoint ב-RunPod, או כתובת https מלאה:", default=current_url)
        if not raw:
            warn("לא הוזנה כתובת — השרת המרוחק לא הוגדר. אפשר להגדיר אחר כך (set_secrets.bat).")
            return {}
        url = normalize_remote_url(raw)
        if url:
            break
        fail("קלט לא תקין. דוגמה: 6abc12xyz  או  https://api.runpod.ai/v2/6abc12xyz/openai/v1")
    ok(f"כתובת: {url}")

    model = ask("שם המודל בשרת:", default=cfg.get("remote_model")
                or core.DEFAULT_CONFIG["remote_model"])

    print()
    print("  מפתח ה-API של RunPod (Settings → API Keys). ההקלדה מוסתרת ולא תוצג על המסך.")
    key = ask_secret("מפתח RunPod:", core.mask_key(env.get("REMOTE_LLM_API_KEY", "")))
    if key:
        core.write_env_vars({"REMOTE_LLM_API_KEY": key})
        ok("המפתח נשמר בקובץ ה-.env המקומי.")
    elif not env.get("REMOTE_LLM_API_KEY"):
        warn("לא הוזן מפתח. אפשר להוסיף אותו אחר כך דרך set_secrets.bat או מסך ההגדרות.")
    return {"detect_mode": "remote", "remote_base_url": url, "remote_model": model}


def configure_detection(cfg):
    """בחירת מנוע הזיהוי. מחזיר dict עדכון לקונפיג (ריק = ללא שינוי)."""
    current = cfg.get("detect_mode") or "local"
    has_remote = bool(cfg.get("remote_base_url"))
    default = "2" if (current == "local" and not has_remote and os.path.isfile(core.CONFIG_PATH)
                      and cfg.get("gemma_base_url") != core.DEFAULT_CONFIG["gemma_base_url"]) else "1"
    print("  איפה ירוץ זיהוי הפרטים המזהים?")
    print("     1. שרת מרוחק (RunPod) — מומלץ")
    print("     2. שרת מקומי ברשת המשרד (LM Studio)")
    print("     3. לא עכשיו (אפשר להגדיר אחר כך במסך ההגדרות)")
    while True:
        choice = ask("בחר 1, 2 או 3:", default=default)
        if choice in ("1", "2", "3"):
            break
        print("     ענה 1, 2 או 3.")
    if choice == "1":
        return configure_remote(cfg)
    if choice == "2":
        upd = configure_gemma(cfg)
        upd["detect_mode"] = "local"
        return upd
    warn("דילגנו. בלי שרת זיהוי ההשחרה תיפול לזיהוי לפי תבניות ורשימת שמות בלבד.")
    return {}


# ------------------------------------------------------------- קובץ המפתחות

def configure_keys():
    """יוצר/מעדכן את %APPDATA%\\MarcusRedact\\.env."""
    env = core.read_env_file()
    updates = {}

    print("  גיבוי ענן ל-OCR (Mistral) — אופציונלי.")
    print("  שים לב: הפעלתו מעלה מסמכים לשרת חיצוני, ולכן הוא כבוי כברירת מחדל")
    print("  וניתן להדליק אותו רק ממסך ההגדרות באפליקציה.")
    key = ask_secret("מפתח Mistral API:", core.mask_key(env.get("MISTRAL_API_KEY", "")))
    if key:
        updates["MISTRAL_API_KEY"] = key

    print()
    print("  טוקן GitHub — לא נדרש: הריפו ציבורי והעדכון האוטומטי עובד בלעדיו.")
    print("  (הזינו רק אם הריפו יהפוך לפרטי; fine-grained עם Contents: read.)")
    tok = ask_secret("טוקן GitHub:", core.mask_key(env.get("GITHUB_TOKEN", "")))
    if tok:
        updates["GITHUB_TOKEN"] = tok

    # נכתב גם כשאין עדכונים — כדי שהקובץ יווצר עם הכותרת שלו
    core.write_env_vars(updates)
    ok(f"קובץ המפתחות: {core.ENV_PATH}")
    if updates:
        ok("נשמרו: " + ", ".join(sorted(updates)))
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
                ok("run.bat מצביע ל-.venv שבתיקיית הפרויקט")
                return
    except (OSError, UnicodeDecodeError):
        pass
    # בלי BOM: cmd.exe היה מפרש אותו כחלק מהפקודה הראשונה ונופל
    with open(RUN_BAT, "w", encoding="ascii", newline="\r\n") as f:
        f.write(RUN_BAT_CONTENT)
    ok("run.bat מצביע ל-.venv שבתיקיית הפרויקט")


def create_shortcut(vpyw):
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.join(os.environ.get("USERPROFILE", ""), "OneDrive", "Desktop")
    if not os.path.isdir(desktop):
        warn("לא נמצאה תיקיית שולחן העבודה — מדלג על קיצור הדרך.")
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
            ok(f"נוצר קיצור דרך: {lnk}")
        else:
            warn("יצירת קיצור הדרך נכשלה: " + ((p.stderr or "").strip()[:200]))
    except (OSError, subprocess.SubprocessError) as e:
        warn(f"יצירת קיצור הדרך נכשלה: {e}")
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
        warn("בדיקת ה-preflight לא החזירה תשובה:")
        print((p.stderr or "").strip()[:800])
        return False

    info = res.get("info") or {}
    if res.get("ok"):
        ok("preflight עבר: המנוע מדבר עם שרת הזיהוי.")
        if info.get("target_present") is False:
            warn(f"אבל מודל היעד '{info.get('target')}' אינו טעון בשרת כרגע.")
        return True

    fail(f"preflight נכשל: {info.get('error') or 'שגיאה לא ידועה'}")
    print(f"     כתובת שנבדקה: {info.get('url')}")
    print("     האפליקציה תיפתח, אבל ההשחרה החכמה לא תעבוד עד שהשרת יהיה זמין.")
    return False


# --------------------------------------------------------------------- main

def main():
    global INTERACTIVE

    parser = argparse.ArgumentParser(description="התקנה והגדרה של MarcusRedact")
    parser.add_argument("--skip-deps", action="store_true",
                        help="דלג על יצירת venv והתקנת תלויות")
    parser.add_argument("--skip-config", action="store_true",
                        help="דלג על שאלות ההגדרה (רק התקנת תלויות)")
    parser.add_argument("--no-input", action="store_true",
                        help="בלי שאלות — משתמש בערכים הקיימים")
    parser.add_argument("--secrets", action="store_true",
                        help="רק שרת הזיהוי והסודות (.env) — בלי התקנה")
    parser.add_argument("--no-switch", action="store_true",
                        help="פנימי: אל תעבור למפרש Python אחר")
    args = parser.parse_args()

    INTERACTIVE = not args.no_input and sys.stdin is not None and sys.stdin.isatty()

    # SSLKEYLOGFILE שמצביע לנתיב ללא הרשאת כתיבה מפיל כל חיבור HTTPS בתהליך
    os.environ.pop("SSLKEYLOGFILE", None)

    title("התקנת MarcusRedact — השחרת מסמכים")
    print(f"תיקיית הפרויקט: {HERE}")

    if args.secrets:
        step(1, "שרת הזיהוי")
        cfg = core.save_config(configure_detection(core.load_config()))
        ok(f"נשמר: {core.CONFIG_PATH}")
        step(2, "סודות (.env)")
        configure_keys()
        title("הסודות נשמרו. הפעילו מחדש את התוכנה כדי שייכנסו לתוקף.")
        return 0

    # --- 1. מפרש ---
    step(1, "בדיקת Python")
    base_python = pick_base_python(allow_switch=not args.no_switch)
    if not base_python:
        return 1
    if os.path.normcase(base_python) != os.path.normcase(sys.executable) and not args.no_switch:
        print(f"\n  עובר להמשך ההתקנה עם {base_python}\n")
        rest = [a for a in sys.argv[1:] if a != "--no-switch"]
        return subprocess.run([base_python, os.path.abspath(__file__),
                               "--no-switch"] + rest).returncode

    # --- 2. venv + תלויות ---
    vpy = venv_python("python")
    if args.skip_deps:
        step(2, "התקנת תלויות — מדולג (--skip-deps)")
        if not os.path.isfile(vpy):
            fail("אין .venv. הרץ בלי --skip-deps.")
            return 1
    else:
        step(2, "סביבה וירטואלית ותלויות")
        vpy = ensure_venv(base_python)
        if not vpy:
            return 1
        if not install_requirements(vpy):
            return 1

        step(3, "OCR מקומי (Tesseract)")
        check_tesseract(vpy)

    if args.skip_config:
        title("התקנת התלויות הושלמה (ההגדרות דולגו).")
        return 0

    # --- 4. שרת הזיהוי ---
    step(4, "שרת הזיהוי")
    cfg = core.load_config()
    updates = configure_detection(cfg)
    cfg = core.save_config(updates)
    ok(f"נשמר: {core.CONFIG_PATH}")

    # --- 5. מפתחות ---
    step(5, "סודות (.env)")
    configure_keys()

    # --- 6. קיצורי הפעלה ---
    step(6, "קיצורי הפעלה")
    vpyw = venv_python("pythonw")
    if not os.path.isfile(vpyw):
        vpyw = vpy
    write_run_bat()
    try:
        core.write_mcp_launcher(python=vpy)
        ok("חיבור ל-Claude: התוסף MarcusRedact.mcpb ימצא את האפליקציה אוטומטית")
    except OSError as e:
        warn(f"לא נכתב קובץ החיבור ל-Claude ({e})")
    if ask_yes_no("ליצור קיצור דרך בשולחן העבודה?", default=True):
        create_shortcut(vpyw)

    # --- 7. אימות ---
    step(7, "אימות סופי")
    if core.is_remote(cfg):
        print("  בדיקה מול RunPod עשויה להעיר שרת (עד כ-3 דקות בהפעלה קרה, ובעלות קטנה).")
        if ask_yes_no("לבדוק חיבור לשרת עכשיו?", default=True):
            final_check(vpy)
        else:
            warn("הבדיקה דולגה. אפשר לבדוק במסך ההגדרות → בדוק חיבור.")
    elif updates:
        final_check(vpy)
    else:
        warn("לא הוגדר שרת זיהוי — דילוג על הבדיקה.")

    title("ההתקנה הושלמה")
    print("להפעלת האפליקציה:")
    print(f"  •  לחיצה כפולה על  {RUN_BAT}")
    print("  •  או על קיצור הדרך בשולחן העבודה")
    print()
    print("הגדרות שנשמרו:")
    if core.is_remote(cfg):
        print(f"  מצב       : שרת מרוחק")
        print(f"  כתובת     : {cfg.get('remote_base_url')}")
        print(f"  מודל      : {cfg.get('remote_model')}")
        print(f"  מפתח      : {core.remote_status()['key_masked'] or '(לא הוגדר)'}")
    else:
        print(f"  שרת Gemma : {cfg.get('gemma_base_url')}")
        print(f"  מודל      : {cfg.get('gemma_model')}")
        print(f"  טוקן      : {core.mask_key(cfg.get('token')) or '(לא הוגדר)'}")
    print(f"  קונפיג    : {core.CONFIG_PATH}")
    print(f"  מפתחות    : {core.ENV_PATH}")
    print(f"  לוג ריצה  : {os.path.join(core.APPDATA, 'app.log')}")
    print()
    print("לשינוי הסודות: set_secrets.bat. לשאר ההגדרות: מסך ההגדרות באפליקציה או install.bat.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\nההתקנה בוטלה.")
        sys.exit(130)
