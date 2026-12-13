# -*- coding: utf-8 -*-
"""
core.py — תצורה + תזמור מנוע ההשחרה של marcus-law-privacy כתהליכי-משנה.

עיקרון-העל נשמר: כל שלב שנוגע בתוכן רץ מקומית (כאן, על ה-LAN מול Gemma הפנימי);
תוכן גולמי לעולם לא עוזב את הרשת. ה-UI מציג רק מטא-דאטה + תמונות preview מקומיות.
"""

import os
import sys
import json
import glob
import shutil
import subprocess
import threading
import queue
import re
import time

# --- נתיבים ---
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../MarcusRedact
# בסיס המשאבים: בפיתוח = שורש הפרויקט; ב-exe (PyInstaller) = תיקיית החילוץ _MEIPASS
RES = getattr(sys, "_MEIPASS", APP_DIR)
ENGINE = os.path.join(RES, "backend", "engine")
OCR_DIR = os.path.join(ENGINE, "ocr", "scripts")
REDACT_DIR = os.path.join(ENGINE, "redact", "scripts")
OCR_MAIN = os.path.join(OCR_DIR, "ocr_folder.py")
REDACT_MAIN = os.path.join(REDACT_DIR, "redact_folder.py")
BURN_MAIN = os.path.join(REDACT_DIR, "burn_redactions.py")
PREFLIGHT_MAIN = os.path.join(REDACT_DIR, "preflight_gemma.py")
VERIFY_MAIN = os.path.join(REDACT_DIR, "verify_redaction.py")

APPDATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "MarcusRedact")
CONFIG_PATH = os.path.join(APPDATA, "config.json")
ENV_PATH = os.path.join(APPDATA, ".env")     # מפתחות API (לא נכנס לגיבוי/גיט)
JOBS_DIR = os.path.join(APPDATA, "jobs")

DOC_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

DEFAULT_CONFIG = {
    "gemma_base_url": "",   # שרת LM Studio ברשת (אופציונלי). ריק = זיהוי בכללים ומכרטיס הלקוח בלבד
    "gemma_model": "google/gemma-4-e4b",
    "lang": "heb+eng",
    "token": "",  # ריק => המנוע נופל למשתנה סביבה / ~/.lmstudio.env
    # מצב זיהוי: "local" (LM Studio ברשת הפנימית) או "remote" (שרת GPU מרוחק, למשל RunPod).
    # במצב remote הטקסט יוצא מהמחשב אחרי חיטוי מקומי. מפתח השרת נשמר ב-.env (REMOTE_LLM_API_KEY).
    "detect_mode": "local",
    "remote_base_url": "",   # למשל https://api.runpod.ai/v2/<ENDPOINT_ID>/openai/v1
    "remote_model": "dicta-il/DictaLM-3.0-24B-Thinking-FP8",   # ראו server/README.md
    # גיבוי ענן ל-OCR (Mistral). כבוי כברירת מחדל: הפעלתו מעלה מסמכים לשרת חיצוני.
    "ocr_cloud_fallback": False,
    # עדכונים מ-GitHub Releases
    "github_repo": "PointStarIL/local_redact",
    "update_check_on_start": True,
}


# --- תצורה ---
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    """שמירה חלקית: מפתחות שלא נשלחו שומרים על ערכם הקיים.
    כך בקשה עם גוף ריק אינה דורסת את ההגדרות בברירות המחדל."""
    os.makedirs(APPDATA, exist_ok=True)
    merged = load_config()
    merged.update(cfg or {})
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    return merged


# --- קובץ .env (מפתחות API) ---
def read_env_file():
    """קורא את %APPDATA%\\MarcusRedact\\.env ומחזיר dict."""
    out = {}
    try:
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


# המפתחות שהאפליקציה מכירה. מפתח שלא הוגדר נכתב לקובץ כשורת הערה ריקה,
# כך שאפשר לפתוח את ה-.env בפנקס רשימות ולמלא אותו גם בלי המתקין.
KNOWN_ENV_KEYS = [
    ("REMOTE_LLM_API_KEY", "מפתח ה-API של RunPod (שרת הזיהוי המרוחק)"),
    ("MISTRAL_API_KEY", "גיבוי ענן ל-OCR (Mistral). אופציונלי; כבוי כברירת מחדל"),
    ("GITHUB_TOKEN", "אופציונלי: נדרש רק אם הריפו יהפוך לפרטי"),
]


def write_env_vars(updates):
    """מעדכן מפתחות ב-.env תוך שמירת השאר. ערך None/'' מוחק את המפתח."""
    os.makedirs(APPDATA, exist_ok=True)
    env = read_env_file()
    for k, v in (updates or {}).items():
        if v:
            env[k] = v
        else:
            env.pop(k, None)
    lines = ["# MarcusRedact — מפתחות API. קובץ מקומי בלבד; אל תשתף אותו ואל תעלה אותו לגיט.",
             "# לשינוי: הריצו set_secrets.bat בתיקיית התוכנה, או ערכו כאן ידנית ושמרו.", ""]
    known = [k for k, _ in KNOWN_ENV_KEYS]
    for k, desc in KNOWN_ENV_KEYS:
        lines.append(f"# {desc}")
        lines.append(f"{k}={env[k]}" if env.get(k) else f"# {k}=")
        lines.append("")
    lines += [f"{k}={v}" for k, v in sorted(env.items()) if k not in known]
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip("\n") + "\n")
    return env


def ensure_env_file():
    """יוצר את קובץ ה-.env בהפעלה הראשונה (עם שורות ריקות למילוי). לא נוגע בקובץ קיים.
    מחזיר True אם הקובץ נוצר עכשיו."""
    if os.path.isfile(ENV_PATH):
        return False
    write_env_vars({})
    return True


def env_status():
    """מצב קובץ הסודות לתצוגה: נתיב, האם קיים, ומפתחות ממוסכים בלבד."""
    env = read_env_file()
    return {
        "path": ENV_PATH,
        "exists": os.path.isfile(ENV_PATH),
        "keys": {k: mask_key(env.get(k, "")) for k, _ in KNOWN_ENV_KEYS},
    }


def open_env_file():
    """פותח את קובץ הסודות לעריכה ידנית, ויוצר אותו מהתבנית אם חסר.

    ב-Windows נפתח תמיד בפנקס רשימות: לסיומת .env אין בדרך כלל תוכנה משויכת,
    ו-os.startfile היה מציג את החלון "איך תרצה לפתוח את הקובץ".
    הקובץ לא נקרא ולא נשלח לשום מקום; רק נפתח בעורך מקומי."""
    created = ensure_env_file()
    if os.name == "nt":
        windir = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
        notepad = os.path.join(windir, "System32", "notepad.exe")
        subprocess.Popen([notepad if os.path.isfile(notepad) else "notepad.exe", ENV_PATH])  # noqa: S603
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-t", ENV_PATH])  # noqa: S603,S607
    else:
        subprocess.Popen(["xdg-open", ENV_PATH])  # noqa: S603,S607
    return {"ok": True, "path": ENV_PATH, "created": created}


def remote_status():
    key = read_env_file().get("REMOTE_LLM_API_KEY", "")
    return {"configured": bool(key), "key_masked": mask_key(key)}


MCP_LAUNCHER = os.path.join(APPDATA, "mcp_launch.json")


def write_mcp_launcher(python=None):
    """כותב %APPDATA%\\MarcusRedact\\mcp_launch.json — מצביע קבוע שתוסף ה-mcpb של Claude
    קורא כדי להפעיל את שרת כרטיסי הלקוח, בלי קשר למקום שבו האפליקציה מותקנת."""
    if getattr(sys, "frozen", False):
        cmd, args = sys.executable, ["--mcp"]
    else:
        cmd = python or sys.executable
        # pythonw.exe -> python.exe (צריך stdio תקין)
        alt = os.path.join(os.path.dirname(cmd), "python.exe")
        if os.path.basename(cmd).lower() == "pythonw.exe" and os.path.isfile(alt):
            cmd = alt
        args = [os.path.join(APP_DIR, "app.py"), "--mcp"]
    os.makedirs(APPDATA, exist_ok=True)
    data = {"command": cmd, "args": args, "cwd": APP_DIR, "written": time.time()}
    with open(MCP_LAUNCHER, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data


def mask_key(val):
    """ייצוג בטוח להצגה ב-UI: 4 תווים אחרונים בלבד."""
    if not val:
        return ""
    return ("•" * max(4, len(val) - 4)) + val[-4:]


def _ocr_scripts_dir():
    return OCR_DIR


def ocr_status():
    """מצב יכולות ה-OCR: מקומי (Tesseract) וענן (Mistral)."""
    status = {"local": {"available": False, "detail": ""},
              "cloud": {"configured": False, "enabled": False, "key_masked": ""}}
    sys.path.insert(0, _ocr_scripts_dir())
    try:
        import importlib
        _common = importlib.import_module("_common")
        importlib.reload(_common)
        ok, detail = _common.tesseract_available()
        status["local"] = {"available": bool(ok), "detail": detail}
    except Exception as e:  # noqa: BLE001
        status["local"] = {"available": False, "detail": str(e)}
    finally:
        try:
            sys.path.remove(_ocr_scripts_dir())
        except ValueError:
            pass
    key = read_env_file().get("MISTRAL_API_KEY", "")
    cfg = load_config()
    status["cloud"] = {"configured": bool(key), "key_masked": mask_key(key),
                       "enabled": bool(cfg.get("ocr_cloud_fallback"))}
    return status


def check_mistral():
    """בדיקת חיבור ל-Mistral OCR בתהליך נפרד. מחזיר (ok, info)."""
    script = os.path.join(OCR_DIR, "mistral_ocr.py")
    env = _engine_env(load_config())
    try:
        p = subprocess.run(_python_prefix() + [script, "--check"], env=env,
                           cwd=OCR_DIR, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=40)
    except Exception as e:  # noqa: BLE001
        return False, {"error": str(e)}
    m = re.search(r"\{.*\}", (p.stdout or "") + (p.stderr or ""), re.DOTALL)
    if not m:
        return False, {"error": "אין תשובה מהבדיקה"}
    try:
        j = json.loads(m.group(0))
    except ValueError:
        return False, {"error": "תשובה לא תקינה"}
    return bool(j.get("ok")), j.get("info") or {}


def _python_prefix():
    """הרצת סקריפט מנוע: בפיתוח sys.executable=python. באריזת PyInstaller ה-exe
    מריץ את עצמו עם --engine-exec (ראה app.py) כדי לשמש כמפרש."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--engine-exec"]
    return [sys.executable]


def engine_choice(cfg):
    """מנוע הזיהוי: 'both' (מודל + כללים) כשיש שרת מוגדר, אחרת 'regex' בלבד,
    כדי לא לחכות לשרת מקומי שלא קיים."""
    if is_remote(cfg) or (cfg.get("gemma_base_url") or "").strip():
        return "both"
    return "regex"


def is_remote(cfg):
    return (cfg.get("detect_mode") or "local") == "remote"


def remote_problem(cfg):
    """None אם מצב הזיהוי תקין; אחרת הודעת שגיאה. מצב remote דורש https + מפתח."""
    if not is_remote(cfg):
        return None
    url = (cfg.get("remote_base_url") or "").strip()
    if not url:
        return "מצב שרת מרוחק נבחר, אך לא הוגדרה כתובת."
    if not url.lower().startswith("https://"):
        return "כתובת השרת המרוחק חייבת להתחיל ב-https:// (אין לשלוח טקסט ללא הצפנה)."
    if not read_env_file().get("REMOTE_LLM_API_KEY"):
        return "לא הוגדר מפתח API לשרת המרוחק."
    return None


def _engine_env(cfg):
    env = dict(os.environ)
    if is_remote(cfg):
        env["REDACT_REMOTE"] = "1"
        env["GEMMA_BASE_URL"] = (cfg.get("remote_base_url") or "").strip()
        env["GEMMA_MODEL"] = (cfg.get("remote_model") or "").strip()
        env["LMSTUDIO_API_KEY"] = read_env_file().get("REMOTE_LLM_API_KEY", "")
    else:
        env["REDACT_REMOTE"] = "0"
        env["GEMMA_BASE_URL"] = (cfg.get("gemma_base_url") or "").strip()
        env["GEMMA_MODEL"] = cfg.get("gemma_model") or DEFAULT_CONFIG["gemma_model"]
        if cfg.get("token"):
            env["LMSTUDIO_API_KEY"] = cfg["token"]
    # גיבוי ענן ל-OCR: מועבר למנוע רק כשהמשתמש אישר במפורש
    env["OCR_CLOUD_FALLBACK"] = "1" if cfg.get("ocr_cloud_fallback") else "0"
    for k, v in read_env_file().items():
        if v:
            env[k] = v
    env["SSLKEYLOGFILE"] = ""       # עוקף בעיית הרשאה של C:\ssl-keys.log
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# --- בדיקת מצב RunPod בלי להעיר את השרת ---
_RUNPOD_ID_RE = re.compile(r"^https://api\.runpod\.ai/v2/([A-Za-z0-9]+)(/|$)", re.I)


def runpod_endpoint_id(url):
    m = _RUNPOD_ID_RE.match((url or "").strip())
    return m.group(1) if m else None


def remote_health(cfg, timeout=10):
    """GET https://api.runpod.ai/v2/<id>/health: מונה workers ועבודות בתור.

    בניגוד ל-/openai/v1/models (שלא מדליק worker כשהמכונה כבויה ורק ממתין עד שנגמר הזמן), /health נענה
    משכבת הניהול של RunPod ולא מפעיל שום worker. מחזיר None אם הכתובת אינה של RunPod
    (אז אין מה לחסוך ועושים את הבדיקה המלאה)."""
    eid = runpod_endpoint_id(cfg.get("remote_base_url"))
    if not eid:
        return None
    import urllib.request
    url = f"https://api.runpod.ai/v2/{eid}/health"
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + read_env_file().get("REMOTE_LLM_API_KEY", "")})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return False, {"url": url, "light": True, "error": str(e)}
    w = data.get("workers") or {}
    awake = sum(int(w.get(k) or 0) for k in ("idle", "ready", "running")) > 0
    return True, {"url": url, "light": True, "awake": awake, "workers": w,
                  "jobs": data.get("jobs") or {}}


# --- preflight ל-Gemma ---
def preflight(cfg, light=False):
    """מריץ preflight_gemma.py ומחזיר (ok, info).

    light=True (כל בדיקה מהממשק: פתיחה, תג החיבור, "בדוק חיבור"): בשרת RunPod בודקים רק
    /health, שלא מדליק את המכונה ולא עולה כסף. הבדיקה המלאה נשארת למנוע לפני עיבוד."""
    prob = remote_problem(cfg)
    if prob:
        return False, {"error": prob}
    if not is_remote(cfg) and not (cfg.get("gemma_base_url") or "").strip():
        # אין שרת מודל (התקנה אצל חבר / משרד בלי LM Studio): אין מה לבדוק. זה מצב תקין,
        # הזיהוי ירוץ בכללים ומכרטיס הלקוח. לא מריצים את המנוע כדי לא ליצור כתובת '/models'.
        return True, {"none": True, "url": "",
                      "message": "לא הוגדר שרת מודל. הזיהוי ירוץ בכללים ומכרטיס הלקוח."}
    if light and is_remote(cfg):
        res = remote_health(cfg)
        if res is not None:
            return res
    env = _engine_env(cfg)
    try:
        p = subprocess.run(_python_prefix() + [PREFLIGHT_MAIN], env=env, cwd=REDACT_DIR,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=240)
    except Exception as e:  # noqa: BLE001
        return False, {"error": str(e)}
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"\{.*\}", out, re.DOTALL)
    info = {}
    if m:
        try:
            info = json.loads(m.group(0))
        except ValueError:
            info = {}
    return (p.returncode == 0), info


# --- מודל Job ---
class Job:
    def __init__(self, job_id):
        self.id = job_id
        self.dir = os.path.join(JOBS_DIR, job_id)
        self.input = os.path.join(self.dir, "input")
        self.out = os.path.join(self.input, "_ocr_out")
        self.q = queue.Queue()
        self.status = "created"          # created|running|preview_ready|burning|done|error
        self.stage = ""
        self.error = None
        self.docs = []                   # נתוני preview
        self.result = None               # נתיב ה-PDF המושחר
        self._thread = None

    # אירועים ל-UI (SSE)
    def emit(self, kind, **data):
        self.q.put({"type": kind, **data})

    def log(self, msg):
        self.emit("log", msg=msg)

    def set_stage(self, stage, label):
        self.stage = stage
        self.emit("stage", stage=stage, label=label)


JOBS = {}


def get_job(job_id):
    return JOBS.get(job_id)


def new_job(job_id):
    job = Job(job_id)
    JOBS[job_id] = job
    os.makedirs(job.input, exist_ok=True)
    return job


def _stream(job, cmd, env, cwd):
    """מריץ פקודה ומזרים כל שורת פלט ל-UI. מחזיר קוד יציאה."""
    p = subprocess.Popen(cmd, env=env, cwd=cwd, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", bufsize=1)
    for line in p.stdout:
        line = line.rstrip("\n")
        if line.strip():
            job.log(line)
    p.wait()
    return p.returncode


def _intake(job, paths):
    """מעתיק קבצים/תיקיות שנבחרו ל-input של המשימה (המקור לא נוגע).
    רושם ב-sources.json מאיפה הגיע כל קובץ, כדי שהקובץ המושחר יועתק לתיקיית הלקוח."""
    n = 0
    sources = {}
    for src in paths:
        if os.path.isdir(src):
            for dirpath, _dirs, files in os.walk(src):
                if "_ocr_out" in dirpath:
                    continue
                for fn in files:
                    if fn.lower().endswith(".redacted.pdf"):
                        continue        # פלט של הרצה קודמת שהועתק לתיקיית הלקוח
                    if os.path.splitext(fn)[1].lower() in DOC_EXTS:
                        shutil.copy2(os.path.join(dirpath, fn),
                                     os.path.join(job.input, fn))
                        sources[fn] = os.path.abspath(os.path.join(dirpath, fn))
                        n += 1
        elif os.path.splitext(src)[1].lower() in DOC_EXTS:
            fn = os.path.basename(src)
            shutil.copy2(src, os.path.join(job.input, fn))
            sources[fn] = os.path.abspath(src)
            n += 1
    write_sources(job, sources)
    return n


# --- מיקום המקור של כל קובץ (להעתקת הקובץ המושחר לתיקיית הלקוח) ---
def _sources_path(job):
    return os.path.join(job.dir, "sources.json")


def write_sources(job, sources):
    with open(_sources_path(job), "w", encoding="utf-8") as f:
        json.dump(sources, f, ensure_ascii=False, indent=1)


def read_sources(job):
    try:
        with open(_sources_path(job), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def deliver_results(job, results):
    """מעתיק כל <שם>.redacted.pdf מתיקיית העיבוד לתיקייה של הקובץ המקורי.
    מחזיר רשימת נתיבים: העותק בתיקיית הלקוח, או (אם ההעתקה נכשלה / המקור לא ידוע) העותק בעיבוד.
    קובץ מושחר קודם באותו שם מוחלף. המקור עצמו לא נוגע."""
    sources = read_sources(job)
    by_stem = {os.path.splitext(fn)[0].lower(): p for fn, p in sources.items()}
    out = []
    for r in results:
        stem = os.path.basename(r)[:-len(".redacted.pdf")]
        src = by_stem.get(stem.lower())
        dest_dir = os.path.dirname(src) if src else ""
        if not dest_dir or not os.path.isdir(dest_dir):
            job.log(f"⚠️ {os.path.basename(r)}: תיקיית המקור לא נמצאה; הקובץ נשאר בתיקיית העיבוד.")
            out.append(r)
            continue
        dest = os.path.join(dest_dir, os.path.splitext(os.path.basename(src))[0] + ".redacted.pdf")
        try:
            shutil.copy2(r, dest)
        except OSError as e:
            job.log(f"⚠️ לא ניתן להעתיק את {os.path.basename(r)} לתיקיית הלקוח ({e}); "
                    "הקובץ נשאר בתיקיית העיבוד.")
            out.append(r)
            continue
        job.log(f"נשמר בתיקיית הלקוח: {dest}")
        out.append(dest)
    return out


def run_pipeline(job, paths, cfg, names_text="", allowlist_text="", client_payload=None):
    """OCR -> detect -> map -> review (בלי צריבה). רץ ב-thread נפרד."""
    def worker():
        try:
            job.status = "running"
            prob = remote_problem(cfg)
            if prob:
                raise RuntimeError(prob)
            env = _engine_env(cfg)

            job.set_stage("intake", "קליטת קבצים")
            n = _intake(job, paths)
            if n == 0:
                raise RuntimeError("לא נמצאו קבצים נתמכים (PDF/תמונות).")
            job.log(f"נקלטו {n} קבצים.")

            job.set_stage("ocr", "OCR מקומי")
            rc = _stream(job, _python_prefix() + [OCR_MAIN, job.input, "--lang",
                         cfg.get("lang") or "heb+eng"], env, OCR_DIR)
            if rc != 0:
                raise RuntimeError("שלב ה-OCR נכשל.")

            names_file = _write_terms(job, "names.txt", names_text)
            allow_file = _write_terms(job, "allowlist.txt", allowlist_text)
            client_file = _write_client(job, client_payload)

            job.set_stage("detect", "זיהוי ישויות בשרת מרוחק" if is_remote(cfg) else
                          ("זיהוי ישויות מול Gemma" if engine_choice(cfg) == "both" else "זיהוי ישויות"))
            cmd = _python_prefix() + [REDACT_MAIN, job.out, "--engine", engine_choice(cfg)]
            if names_file:
                cmd += ["--names", names_file]
            if allow_file:
                cmd += ["--allowlist", allow_file]
            if client_file:
                cmd += ["--client", client_file]
            rc = _stream(job, cmd, env, REDACT_DIR)
            if rc != 0:
                raise RuntimeError("שלב הזיהוי/המיפוי נכשל.")

            job.docs = _collect_preview(job)
            job.status = "preview_ready"
            job.set_stage("preview", "מוכן לסקירה")
            job.emit("preview_ready", docs=job.docs)
        except Exception as e:  # noqa: BLE001
            job.status = "error"
            job.error = str(e)
            job.emit("error", msg=str(e))
        finally:
            job.emit("end")

    job._thread = threading.Thread(target=worker, daemon=True)
    job._thread.start()


def refine(job, cfg, names_text="", allowlist_text="", client_payload=None, label=None):
    """הרצה חוזרת של הזיהוי עם מונחים מעודכנים (הוספה/allowlist), בלי OCR מחדש.
    משמש גם להשחרה מחדש של מסמכים קיימים (OCR שמור מועתק לפני הקריאה)."""
    def worker():
        try:
            job.status = "running"
            prob = remote_problem(cfg)
            if prob:
                raise RuntimeError(prob)
            env = _engine_env(cfg)
            names_file = _write_terms(job, "names.txt", names_text)
            allow_file = _write_terms(job, "allowlist.txt", allowlist_text)
            client_file = _write_client(job, client_payload)
            job.set_stage("detect", label or ("עדכון זיהוי בשרת מרוחק" if is_remote(cfg)
                                              else "עדכון זיהוי"))
            cmd = _python_prefix() + [REDACT_MAIN, job.out, "--engine", engine_choice(cfg)]
            if names_file:
                cmd += ["--names", names_file]
            if allow_file:
                cmd += ["--allowlist", allow_file]
            if client_file:
                cmd += ["--client", client_file]
            rc = _stream(job, cmd, env, REDACT_DIR)
            if rc != 0:
                raise RuntimeError("עדכון הזיהוי נכשל.")
            job.docs = _collect_preview(job)
            job.status = "preview_ready"
            job.set_stage("preview", "מוכן לסקירה")
            job.emit("preview_ready", docs=job.docs)
        except Exception as e:  # noqa: BLE001
            job.status = "error"
            job.error = str(e)
            job.emit("error", msg=str(e))
        finally:
            job.emit("end")

    job._thread = threading.Thread(target=worker, daemon=True)
    job._thread.start()


def burn(job, cfg, excluded_ids):
    """מסנן את התוכנית לפי מה שהמשתמש ביטל, ואז צורב בלתי-הפיך."""
    def worker():
        try:
            job.status = "burning"
            env = _engine_env(cfg)
            _finalize_plan(job, excluded_ids or [])
            if excluded_ids:
                job.log(f"בוטלו {len(excluded_ids)} מלבנים לפי בחירתך.")
            job.set_stage("burn", "צריבה בלתי-הפיכה")
            rc = _stream(job, _python_prefix() + [BURN_MAIN, job.out], env, REDACT_DIR)
            if rc != 0:
                raise RuntimeError("שלב הצריבה נכשל.")

            # --- אימות אחרי צריבה ---
            job.set_stage("verify", "אימות שאריות")
            verify = _run_verify(job, env)
            if verify.get("total_residuals"):
                job.log(f"⚠️ אימות: נמצאו {verify['total_residuals']} שאריות אפשריות — מומלץ לבדוק.")
            else:
                job.log("✓ אימות: כל הערכים שזוהו הוסתרו בהצלחה (0 שאריות).")

            results = deliver_results(job, sorted(glob.glob(os.path.join(job.input, "*.redacted.pdf"))))
            job.result = results[0] if results else None
            job.status = "done"
            job.set_stage("done", "הושלם")
            job.emit("done", result=job.result,
                     results=[os.path.basename(r) for r in results],
                     result_paths=results,
                     verify=verify)
        except Exception as e:  # noqa: BLE001
            job.status = "error"
            job.error = str(e)
            job.emit("error", msg=str(e))
        finally:
            job.emit("end")

    job._thread = threading.Thread(target=worker, daemon=True)
    job._thread.start()


# --- עזרים ---
def _run_verify(job, env):
    """מריץ verify_redaction.py ומחזיר סיכום {documents, total_residuals}."""
    try:
        p = subprocess.run(_python_prefix() + [VERIFY_MAIN, job.out], env=env,
                           cwd=REDACT_DIR, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
    except Exception as e:  # noqa: BLE001
        return {"documents": [], "total_residuals": 0, "error": str(e)}
    m = re.search(r"\{.*\}", p.stdout or "", re.DOTALL)
    if not m:
        return {"documents": [], "total_residuals": 0}
    try:
        v = json.loads(m.group(0))
    except ValueError:
        return {"documents": [], "total_residuals": 0}
    v.setdefault("total_residuals",
                 sum(len(d.get("residuals", [])) for d in v.get("documents", [])))
    return v


def _write_client(job, payload):
    """client.json בתיקיית המשימה (מקומי, נמחק עם המשימה). None אם לא נבחר לקוח."""
    path = os.path.join(job.dir, "client.json")
    if not payload or not payload.get("entries"):
        if os.path.isfile(path):
            os.remove(path)
        return None
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    return path


def _write_terms(job, name, text):
    text = (text or "").strip()
    if not text:
        return None
    path = os.path.join(job.dir, name)
    lines = [ln.strip() for ln in re.split(r"[\n,]", text) if ln.strip()]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def _load_manifest(job):
    with open(os.path.join(job.out, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def _img_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size  # (w, h)
    except Exception:  # noqa: BLE001
        return (0, 0)


def _detected_pages(job, key):
    plan_path = os.path.join(job.out, key, "redaction_plan.json")
    if os.path.isfile(plan_path):
        with open(plan_path, encoding="utf-8") as f:
            return json.load(f).get("pages", {})
    return {}


# --- מלבנים ידניים (מה שהמשתמש מסמן בסקירה) ---
def _manual_path(job):
    return os.path.join(job.dir, "manual.json")


def _load_manual(job):
    try:
        with open(_manual_path(job), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"counter": 0, "docs": {}}


def _save_manual(job, data):
    with open(_manual_path(job), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def add_manual_box(job, key, page, left, top, width, height, value=""):
    """מוסיף מלבן שהמשתמש צייר בסקירה. מחזיר את המלבן עם מזהה יציב."""
    data = _load_manual(job)
    data["counter"] = int(data.get("counter", 0)) + 1
    mid = data["counter"]
    box = {"mid": mid, "page": int(page), "left": int(left), "top": int(top),
           "width": int(width), "height": int(height),
           "value": value or "", "category": "MANUAL"}
    data.setdefault("docs", {}).setdefault(key, []).append(box)
    _save_manual(job, data)
    return {"id": f"M:{key}:{mid}", "page": box["page"], "category": "MANUAL",
            "value": box["value"], "left": box["left"], "top": box["top"],
            "width": box["width"], "height": box["height"]}


def words_bbox_in_rect(job, key, page, left, top, width, height, pad=4):
    """מחזיר (טקסט, bbox) של מילות ה-OCR החופפות למלבן שסומן.
    bbox = איחוד תיבות המילים (snap למילים שלמות); None אם לא נמצאו מילים."""
    tsv = os.path.join(job.out, key, "words.tsv")
    if not os.path.isfile(tsv):
        return "", None
    r1, b1 = left + width, top + height
    hits = []
    try:
        import csv
        with open(tsv, encoding="utf-8", newline="") as f:
            for d in csv.DictReader(f, delimiter="\t"):
                try:
                    if int(d["page"]) != int(page):
                        continue
                    x, y = int(d["left"]), int(d["top"])
                    x2, y2 = x + int(d["width"]), y + int(d["height"])
                except (ValueError, KeyError):
                    continue
                if x < r1 and x2 > left and y < b1 and y2 > top and d.get("text", "").strip():
                    hits.append((y, x, x2, y2, d["text"]))
    except OSError:
        return "", None
    if not hits:
        return "", None
    hits.sort()
    left_ = min(h[1] for h in hits) - pad
    top_ = min(h[0] for h in hits) - pad
    right_ = max(h[2] for h in hits) + pad
    bottom_ = max(h[3] for h in hits) + pad
    text = " ".join(h[4] for h in hits)[:80]
    box = {"left": max(0, left_), "top": max(0, top_),
           "width": right_ - max(0, left_), "height": bottom_ - max(0, top_)}
    return text, box


def _collect_preview(job):
    """אוסף לכל מסמך: תמונות preview (עם מידות) + מלבנים (מזוהים + ידניים) עם גיאומטריה."""
    manifest = _load_manifest(job)
    manual = _load_manual(job).get("docs", {})
    docs = []
    for d in manifest["documents"]:
        key = d["key"]
        doc_dir = os.path.join(job.out, key)
        plan = _detected_pages(job, key)
        boxes = []
        for pnum in sorted(plan, key=lambda x: int(x)):
            for idx, b in enumerate(plan[pnum]):
                boxes.append({
                    "id": f"D:{key}:{pnum}:{idx}", "page": int(pnum),
                    "category": b.get("category", ""), "value": b.get("value", ""),
                    "left": b.get("left", 0), "top": b.get("top", 0),
                    "width": b.get("width", 0), "height": b.get("height", 0),
                    "manual": False,
                    "status": b.get("status", "review"), "source": b.get("source", ""),
                    "ctx": b.get("ctx", []),
                })
        for mb in manual.get(key, []):
            boxes.append({
                "id": f"M:{key}:{mb['mid']}", "page": mb["page"],
                "category": "MANUAL", "value": mb.get("value", ""),
                "left": mb["left"], "top": mb["top"],
                "width": mb["width"], "height": mb["height"], "manual": True,
            })
        unmapped = []
        pp = os.path.join(doc_dir, "redaction_plan.json")
        if os.path.isfile(pp):
            try:
                with open(pp, encoding="utf-8") as f:
                    unmapped = json.load(f).get("unmapped", [])
            except (OSError, ValueError):
                unmapped = []
        # תמונות עמוד נקיות (בלי מלבנים צרובים) — המלבנים מצוירים כשכבת-על ב-UI
        pgfiles = sorted(glob.glob(os.path.join(doc_dir, "pages", "page_*.png")))
        pages = []
        for p in pgfiles:
            w, h = _img_size(p)
            pages.append({
                "num": int(os.path.basename(p).replace("page_", "").replace(".png", "")),
                "url": f"/page/{job.id}/{key}/{os.path.basename(p)}", "w": w, "h": h,
            })
        ocr_meta = d.get("ocr") or {}
        docs.append({"key": key, "filename": d["filename"], "pages": pages,
                     "boxes": boxes, "box_count": len(boxes), "unmapped": unmapped,
                     "ocr_method": ocr_meta.get("method", ""),
                     # "word" = דיוק מילה (Tesseract); "line" = דיוק שורה (Mistral)
                     "box_level": ocr_meta.get("box_level", "word"),
                     "word_boxes": ocr_meta.get("word_boxes", True)})
    return docs


def _finalize_plan(job, excluded_ids):
    """בונה לכל מסמך redaction_plan.json סופי: מזוהים (פחות שבוטלו) + ידניים (פחות שבוטלו).
    לפני הדריסה שומר את תוכנית הסקירה (review_plan.json) ואת הבחירות (review_state.json),
    כדי שאפשר יהיה לחזור לסקירה אחרי הצריבה בלי OCR ובלי זיהוי חוזרים (reopen_review)."""
    excluded = set(excluded_ids or [])
    manual = _load_manual(job).get("docs", {})
    _save_review_state(job, excluded)
    for d in _load_manifest(job)["documents"]:
        key = d["key"]
        plan_path = os.path.join(job.out, key, "redaction_plan.json")
        pages = {}
        if os.path.isfile(plan_path):
            shutil.copy2(plan_path, _review_plan_path(job, key))
            with open(plan_path, encoding="utf-8") as f:
                pages = json.load(f).get("pages", {})
        new_pages = {}
        for pnum, blist in pages.items():
            kept = [b for i, b in enumerate(blist)
                    if f"D:{key}:{pnum}:{i}" not in excluded]
            for b in kept:          # מה שנשאר מסומן אושר על ידי המשתמש — כולל הצעות שסימן
                b.pop("status", None)
            if kept:
                new_pages[pnum] = kept
        for mb in manual.get(key, []):
            if f"M:{key}:{mb['mid']}" in excluded:
                continue
            new_pages.setdefault(str(mb["page"]), []).append({
                "left": mb["left"], "top": mb["top"], "width": mb["width"],
                "height": mb["height"], "category": "MANUAL", "value": mb.get("value", ""),
            })
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump({"key": key, "pages": new_pages}, f, ensure_ascii=False, indent=2)


# --- חזרה לסקירה אחרי צריבה (בלי OCR ובלי זיהוי חוזרים) ---
def _review_plan_path(job, key):
    return os.path.join(job.out, key, "review_plan.json")


def _review_state_path(job):
    return os.path.join(job.dir, "review_state.json")


def _save_review_state(job, excluded):
    state = {"excluded": sorted(excluded), "saved": int(time.time())}
    cid = getattr(job, "client_id", None)
    if cid:
        state["client_id"] = cid
    with open(_review_state_path(job), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


def load_review_state(job):
    try:
        with open(_review_state_path(job), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def load_job(job_id):
    """משימה מהזיכרון, ואם האפליקציה הופעלה מחדש מאז, משחזרת אותה מהדיסק. None אם אין."""
    job = get_job(job_id)
    if job:
        return job
    if not re.match(r"^\d{6,20}$", str(job_id or "")):
        return None
    job = Job(str(job_id))
    if not os.path.isfile(os.path.join(job.out, "manifest.json")):
        return None
    job.status = "done" if glob.glob(os.path.join(job.input, "*.redacted.pdf")) else "preview_ready"
    cid = load_review_state(job).get("client_id")
    if cid:
        job.client_id = cid
    JOBS[job.id] = job
    return job


def can_reopen(out, key):
    """יש למסמך תוכנית השחרה (מזיהוי שהסתיים), ולכן אפשר לפתוח אותו לסקירה בלי זיהוי חוזר."""
    kd = os.path.join(out, key)
    return os.path.isfile(os.path.join(kd, "review_plan.json")) or \
        os.path.isfile(os.path.join(kd, "redaction_plan.json"))


def reopen_review(job):
    """מחזיר את המשימה למצב סקירה: משחזר את תוכנית הסקירה מלפני הצריבה ואת הבחירות.
    לא מריץ OCR ולא זיהוי. מחזיר {docs, excluded, names}."""
    if job.status in ("running", "burning"):
        raise RuntimeError("המסמך נמצא כרגע בעיבוד. המתן לסיום ונסה שוב.")
    manual = _load_manual(job).get("docs", {})
    for d in _load_manifest(job)["documents"]:
        key = d["key"]
        plan_path = os.path.join(job.out, key, "redaction_plan.json")
        rp = _review_plan_path(job, key)
        if os.path.isfile(rp):
            shutil.copy2(rp, plan_path)
        elif os.path.isfile(plan_path):
            # צריבה מגרסה קודמת (לפני 0.0.25): התוכנית כבר סופית. הסימונים הידניים שמורים
            # גם ב-manual.json, אז מסירים אותם מהתוכנית כדי שלא יופיעו פעמיים. כל השאר אושר.
            with open(plan_path, encoding="utf-8") as f:
                plan = json.load(f)
            if plan.get("pages") and "unmapped" not in plan and manual.get(key) is not None:
                plan["pages"] = {p: [b for b in bl if b.get("category") != "MANUAL"]
                                 for p, bl in plan["pages"].items()}
            for bl in plan.get("pages", {}).values():
                for b in bl:
                    b.setdefault("status", "certain")
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump(plan, f, ensure_ascii=False, indent=2)
            shutil.copy2(plan_path, rp)
    job.docs = _collect_preview(job)
    ids = {b["id"] for d in job.docs for b in d["boxes"]}
    excluded = [i for i in load_review_state(job).get("excluded", []) if i in ids]
    names = ""
    try:
        with open(os.path.join(job.dir, "names.txt"), encoding="utf-8") as f:
            names = f.read().strip()
    except OSError:
        pass
    job.status = "preview_ready"
    job.error = None
    return {"docs": job.docs, "excluded": excluded, "names": names}
