# -*- coding: utf-8 -*-
"""
updater.py — בדיקת ריליס חדש ב-GitHub ועדכון האפליקציה.

שני מצבי התקנה נתמכים:
  1. עותק עבודה של git (הרצה מהמקור) — עדכון ב-`git pull --ff-only`.
     זהו המסלול המומלץ, והוא היחיד שמעדכן גם את קוד המנוע.
  2. exe ארוז — הורדת נכס הריליס (zip) והחלפת התיקייה דרך סקריפט חיצוני,
     כי חלונות אינו מרשה לדרוס קובץ exe שרץ כרגע.

הטוקן ל-GitHub (לריפו פרטי; fine-grained עם הרשאת Contents: read) נלקח מ-
%APPDATA%\\MarcusRedact\\.env תחת GITHUB_TOKEN.
"""

import os
import re
import io
import sys
import json
import shutil
import zipfile
import subprocess
import urllib.error
import urllib.request

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = getattr(sys, "_MEIPASS", APP_DIR)

DEFAULT_API = "https://api.github.com"
DEFAULT_REPO = "PointStarIL/local_redact"

TIMEOUT = 20


# ---------- גרסה נוכחית ----------
def _read_version_file():
    for base in (RES, APP_DIR):
        p = os.path.join(base, "VERSION")
        try:
            with open(p, encoding="utf-8") as f:
                v = f.read().strip()
                if v:
                    return v
        except OSError:
            continue
    return "0.0.0"


CURRENT_VERSION = _read_version_file()


def parse_version(s):
    """'v1.2.3-beta' -> (1,2,3). חלקים חסרים = 0."""
    m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(s or ""))
    if not m:
        return (0, 0, 0)
    return tuple(int(g) if g else 0 for g in m.groups())


def is_newer(latest, current):
    return parse_version(latest) > parse_version(current)


# ---------- תצורה ----------
def _cfg():
    from . import core
    c = core.load_config()
    env = core.read_env_file()
    return {
        "api": DEFAULT_API,
        "repo": (c.get("github_repo") or DEFAULT_REPO).strip("/"),
        "token": (env.get("GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip(),
    }


def _api(url, token, binary=False):
    # ראה app.py: נתיב לא כתיב ב-SSLKEYLOGFILE מפיל כל חיבור HTTPS
    os.environ.pop("SSLKEYLOGFILE", None)
    accept = "application/octet-stream" if binary else "application/vnd.github+json"
    req = urllib.request.Request(url, headers={
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "MarcusRedact-updater",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = r.read()
    return data if binary else json.loads(data.decode("utf-8"))


# ---------- זיהוי סוג ההתקנה ----------
def is_frozen():
    return bool(getattr(sys, "frozen", False))


def git_root():
    """מחזיר את שורש עותק העבודה של git, או None."""
    if is_frozen():
        return None
    if not os.path.isdir(os.path.join(APP_DIR, ".git")):
        return None
    return APP_DIR


def install_kind():
    return "git" if git_root() else ("exe" if is_frozen() else "source")


# ---------- בדיקת עדכון ----------
def check_for_update():
    """מחזיר dict עם מצב העדכון. לעולם לא זורק."""
    info = {"current": CURRENT_VERSION, "latest": None, "available": False,
            "kind": install_kind(), "error": None, "url": None, "notes": ""}
    cfg = _cfg()
    url = f"{cfg['api']}/repos/{cfg['repo']}/releases/latest"
    try:
        rel = _api(url, cfg["token"])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            info["error"] = ("לא נמצא ריליס (או שהריפו פרטי וחסר טוקן). "
                             "הגדר טוקן GitHub בהגדרות.")
        elif e.code in (401, 403):
            info["error"] = "אין הרשאה ל-GitHub — בדוק את הטוקן."
        else:
            info["error"] = f"שגיאת שרת {e.code}"
        return info
    except Exception as e:  # noqa: BLE001
        info["error"] = f"אין תקשורת לשרת העדכונים ({e})"
        return info

    tag = rel.get("tag_name") or rel.get("name") or ""
    info["latest"] = tag
    info["url"] = rel.get("html_url")
    info["notes"] = (rel.get("body") or "").strip()[:2000]
    info["available"] = is_newer(tag, CURRENT_VERSION)
    assets = [a for a in (rel.get("assets") or [])
              if str(a.get("name", "")).lower().endswith(".zip")]
    info["asset"] = ({"name": assets[0].get("name"),
                      # בריפו פרטי רק כתובת ה-API של הנכס עובדת עם טוקן
                      "url": assets[0].get("url") or assets[0].get("browser_download_url"),
                      "size": assets[0].get("size")} if assets else None)
    return info


# ---------- ביצוע העדכון ----------
def _run_git(args, cwd):
    p = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _file_digest(path):
    import hashlib
    try:
        with open(path, "rb") as f:
            # בלי הבדלי סוף-שורה: git עלול להחליף LF/CRLF בלי שינוי תוכן
            return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def _pip_install_requirements(root):
    """pip install -r requirements.txt במפרש שמריץ את האפליקציה (ה-.venv)."""
    exe = sys.executable
    alt = os.path.join(os.path.dirname(exe), "python.exe")
    if os.path.basename(exe).lower() == "pythonw.exe" and os.path.isfile(alt):
        exe = alt
    try:
        p = subprocess.run([exe, "-m", "pip", "install", "--disable-pip-version-check",
                            "-r", os.path.join(root, "requirements.txt")],
                           cwd=root, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1200,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    return p.returncode == 0, (p.stdout or "") + (p.stderr or "")


def github_git_url():
    """כתובת ה-git של הריפו שממנו נבדק הריליס (ברירת מחדל: הריפו הציבורי ב-GitHub)."""
    return f"https://github.com/{_cfg()['repo']}.git"


def update_via_git(log=None):
    """מושך את הגרסה החדשה. מסרב אם יש שינויים מקומיים לא שמורים."""
    def say(m):
        if log:
            log(m)

    root = git_root()
    if not root:
        return False, "ההתקנה אינה עותק עבודה של git"

    rc, out = _run_git(["status", "--porcelain"], root)
    if rc != 0:
        return False, f"git לא זמין: {out.strip()[:200]}"
    if out.strip():
        return False, ("יש שינויים מקומיים שלא נשמרו — העדכון בוטל כדי לא לדרוס אותם.\n"
                       + out.strip()[:400])

    say("מוריד עדכונים מהשרת…")
    rc, out = _run_git(["fetch", "--tags", "--prune"], root)
    pull = None
    if rc != 0:
        # ה-remote של העותק עלול להצביע למקום שאינו זמין (למשל מראה פרטית ב-Gitea
        # שדורשת הזדהות). הריליס שנבדק הוא ב-GitHub, ולכן מושכים ישירות משם.
        _, branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], root)
        if branch.strip() != "main":
            return False, f"fetch נכשל: {out.strip()[:300]}"
        say("השרת המוגדר בעותק אינו זמין — מושך ישירות מ-GitHub…")
        rc2, out2 = _run_git(["fetch", "--tags", github_git_url(), "main"], root)
        if rc2 != 0:
            return False, (f"fetch נכשל: {out.strip()[:200]}\n"
                           f"וגם מ-GitHub: {out2.strip()[:200]}")
        pull = ["merge", "--ff-only", "FETCH_HEAD"]

    if pull is None:
        # ענף בלי upstream (למשל ענף בדיקה שנוצר מ-FETCH_HEAD) — 'git pull' לבד נכשל.
        # על main מושכים ישירות מ-origin/main; על ענף אחר מסבירים מה לעשות.
        rc_u, _ = _run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], root)
        pull = ["pull", "--ff-only"]
        if rc_u != 0:
            _, branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], root)
            if branch.strip() != "main":
                return False, (f"העדכון האוטומטי עובד מהענף main, וכרגע פעיל הענף '{branch.strip()}'.\n"
                               "כדי לעבור: git checkout main")
            pull = ["pull", "--ff-only", "origin", "main"]

    req_before = _file_digest(os.path.join(root, "requirements.txt"))
    say("מחיל עדכון…")
    rc, out = _run_git(pull, root)
    if rc != 0:
        return False, f"pull נכשל: {out.strip()[:300]}"

    say(out.strip()[:300] or "עודכן.")

    # גרסה חדשה שהוסיפה ספרייה: מתקינים אותה כאן, אחרת התוכנה לא תעלה אחרי ההפעלה מחדש
    if _file_digest(os.path.join(root, "requirements.txt")) != req_before:
        say("רשימת הספריות השתנתה — מתקין ספריות חדשות… (עשוי לקחת כמה דקות)")
        ok_pip, pip_out = _pip_install_requirements(root)
        if not ok_pip:
            return False, ("הקוד עודכן, אבל התקנת הספריות החדשות נכשלה. "
                           "הריצו install.bat בתיקיית התוכנה.\n" + pip_out[-400:])
    global CURRENT_VERSION
    CURRENT_VERSION = _read_version_file()
    return True, f"עודכן בהצלחה לגרסה {CURRENT_VERSION}. הפעל מחדש את התוכנה."


def update_via_asset(asset_url, log=None):
    """מוריד zip של ריליס ומחליף את תיקיית ההתקנה דרך סקריפט חיצוני."""
    def say(m):
        if log:
            log(m)

    if not asset_url:
        return False, "אין קובץ להורדה בריליס"
    cfg = _cfg()
    say("מוריד את הגרסה החדשה…")
    try:
        blob = _api(asset_url, cfg["token"], binary=True)
    except Exception as e:  # noqa: BLE001
        return False, f"ההורדה נכשלה: {e}"

    install_dir = os.path.dirname(sys.executable)
    staging = os.path.join(os.environ.get("TEMP") or install_dir, "MarcusRedact_update")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging, exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            z.extractall(staging)
    except zipfile.BadZipFile:
        return False, "הקובץ שהתקבל אינו zip תקין"

    # אם ה-zip עוטף תיקייה אחת — משתמשים בתוכן שלה
    entries = os.listdir(staging)
    if len(entries) == 1 and os.path.isdir(os.path.join(staging, entries[0])):
        staging = os.path.join(staging, entries[0])

    bat = os.path.join(os.environ.get("TEMP") or install_dir, "marcusredact_update.bat")
    exe = sys.executable
    with open(bat, "w", encoding="utf-8") as f:
        f.write(
            "@echo off\r\n"
            "rem ממתין לסגירת התוכנה, מחליף קבצים ומפעיל מחדש\r\n"
            ":wait\r\n"
            f'tasklist /fi "imagename eq {os.path.basename(exe)}" | find /i '
            f'"{os.path.basename(exe)}" >nul && (timeout /t 1 >nul & goto wait)\r\n'
            f'robocopy "{staging}" "{install_dir}" /E /IS /NFL /NDL /NJH /NJS >nul\r\n'
            f'start "" "{exe}"\r\n'
            f'rmdir /s /q "{staging}" 2>nul\r\n'
        )
    say("מפעיל מחדש להשלמת העדכון…")
    subprocess.Popen(["cmd", "/c", bat], creationflags=0x00000008)  # DETACHED_PROCESS
    return True, "העדכון יושלם בהפעלה מחדש (התוכנה תיסגר ותיפתח אוטומטית)."


def apply_update(info=None, log=None):
    """מבצע את העדכון במסלול המתאים להתקנה."""
    info = info or check_for_update()
    if info.get("error"):
        return False, info["error"]
    if not info.get("available"):
        return False, f"אין עדכון — הגרסה {CURRENT_VERSION} היא העדכנית."
    if install_kind() == "git":
        return update_via_git(log=log)
    asset = info.get("asset") or {}
    return update_via_asset(asset.get("url"), log=log)
