# -*- coding: utf-8 -*-
"""
app.py — נקודת הכניסה. מריץ שרת Flask מקומי בתהליכון רקע ופותח חלון pywebview.

שני התפקידים:
  1. מפרש-מנוע: כשנארז ל-exe, ה-exe מריץ את עצמו עם --engine-exec כדי להריץ
     סקריפט מנוע (subprocess) — ראה core._python_prefix().
  2. אפליקציה: מפעיל את השרת ופותח חלון דסקטופ.
"""

import sys
import os

# --- הרצה ללא קונסולה (pythonw) ---
# ב-pythonw אין חלון קונסולה ולכן sys.stdout/sys.stderr הם None; כל print ייפול.
# מפנים ל-devnull (בתהליכי-משנה של המנוע יש pipe תקין, ולכן זה לא משפיע עליהם).
if sys.stdout is None or sys.stderr is None:
    _devnull = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = _devnull
    if sys.stderr is None:
        sys.stderr = _devnull

# SSLKEYLOGFILE שמצביע לנתיב ללא הרשאת כתיבה (למשל C:\ssl-keys.log) מפיל כל
# חיבור HTTPS בתהליך. מנטרלים אותו כאן בלבד — הגדרות המערכת לא משתנות.
os.environ.pop("SSLKEYLOGFILE", None)

# --- מצב מפרש-מנוע (לאריזת PyInstaller) ---
if len(sys.argv) >= 3 and sys.argv[1] == "--engine-exec":
    _script = sys.argv[2]
    sys.argv = [_script] + sys.argv[3:]
    import runpy
    # אלץ פלט UTF-8 — ב-exe ארוז ברירת המחדל היא cp1252 והעברית יוצאת מקושקשת בלוג.
    for _s in ("stdout", "stderr"):
        try:
            getattr(sys, _s).reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    # כמו 'python script.py' — הוסף את תיקיית הסקריפט ל-sys.path כדי שיִמצא את siblings (_common וכו')
    sys.path.insert(0, os.path.dirname(os.path.abspath(_script)))
    # ב-exe חלוני (console=False) חריגה שלא נתפסה קופצת כחלון "Unhandled exception" אצל
    # המשתמש. סקריפט מנוע שנכשל מדפיס את השגיאה לפלט (שהאפליקציה קוראת) ויוצא בקוד 1.
    try:
        runpy.run_path(_script, run_name="__main__")
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        raise SystemExit(1)
    raise SystemExit(0)

# --- מצב שרת MCP (Claude Desktop מפעיל דרך התוסף) — בלי חלון ובלי webview ---
if len(sys.argv) >= 2 and sys.argv[1] == "--mcp":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from backend import mcp_server
    mcp_server.serve()
    raise SystemExit(0)

import threading
import time
import webview

# ודא ש-root על sys.path (הרצה כ-exe או כ-script)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backend import server, core  # noqa: E402

try:  # מצביע קבוע לתוסף של Claude: איך להפעיל את שרת כרטיסי הלקוח במחשב הזה
    core.write_mcp_launcher()
except Exception:  # noqa: BLE001
    pass

try:  # הפעלה ראשונה: יוצר %APPDATA%\MarcusRedact\.env עם שורות ריקות למילוי הסודות
    core.ensure_env_file()
except Exception:  # noqa: BLE001
    pass

PORT = 8765
RESTART_FLAG = "--restarted"


def _wait_port_free(timeout=15.0):
    """אחרי הפעלה מחדש: ממתין שהעותק הקודם ישחרר את הפורט."""
    import socket
    end = time.time() + timeout
    while time.time() < end:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", PORT))
            return True
        except OSError:
            time.sleep(0.3)
        finally:
            s.close()
    return False


# pywebview 5+ החליף את הקבועים OPEN_DIALOG/FOLDER_DIALOG ב-FileDialog.
# נופלים חזרה לישנים כדי לתמוך גם בגרסאות ותיקות.
_DLG_OPEN = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
if _DLG_OPEN is None:
    _DLG_OPEN = webview.OPEN_DIALOG
_DLG_FOLDER = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
if _DLG_FOLDER is None:
    _DLG_FOLDER = webview.FOLDER_DIALOG


class Api:
    """גשר ל-JS: דיאלוגי קבצים נייטיביים של Windows."""

    def pick_files(self):
        w = webview.windows[0]
        res = w.create_file_dialog(
            _DLG_OPEN, allow_multiple=True,
            file_types=(
                "מסמכים (*.pdf;*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp;*.webp)",
                "כל הקבצים (*.*)",
            ),
        )
        return list(res) if res else []

    def pick_folder(self):
        w = webview.windows[0]
        res = w.create_file_dialog(_DLG_FOLDER)
        return list(res) if res else []

    def close_app(self):
        """סגירת האפליקציה מכפתור הסגירה שב-UI."""
        try:
            webview.windows[0].destroy()
        except Exception:  # noqa: BLE001
            os._exit(0)
        return True

    def restart_app(self):
        """הפעלה מחדש (אחרי עדכון): מפעיל עותק חדש ואז סוגר את הנוכחי.

        העותק החדש מקבל --restarted ומחכה שהפורט יתפנה לפני שהוא עולה.
        """
        import subprocess
        if getattr(sys, "frozen", False):
            cmd = [sys.executable]
        else:
            cmd = [sys.executable, os.path.abspath(__file__)]
        cmd.append(RESTART_FLAG)
        kw = {"cwd": os.path.dirname(os.path.abspath(__file__)), "close_fds": True}
        if os.name == "nt":
            # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP — העותק החדש לא תלוי בחלון הנוכחי
            kw["creationflags"] = 0x00000008 | 0x00000200
        else:
            kw["start_new_session"] = True
        subprocess.Popen(cmd, **kw)
        # סוגרים אחרי שהתשובה חזרה ל-JS; אם הסגירה נתקעת — יציאה כפויה
        threading.Timer(0.3, self.close_app).start()
        threading.Timer(5.0, lambda: os._exit(0)).start()
        return True


WIN_W, WIN_H = 1180, 820          # גודל מבוקש (מוקטן אם המסך קטן יותר)
MIN_W, MIN_H = 960, 520         # 12" ב-125%: אזור תוכן 1093x535
MARGIN = 90                       # מרווח לשורת המשימות ולמסגרת החלון


def _fit_and_center():
    """מתאים את גודל החלון למסך הראשי וממרכז אותו.

    בלי זה, על מסך נמוך (למשל 1280x800) חלון בגובה 820 גדול מהמסך —
    התחתית שלו יוצאת מהתצוגה והוא נראה כאילו 'ברח'.
    מחזיר (width, height, x, y); x/y יכולים להיות None אם אין מידע על המסך.
    """
    try:
        screens = getattr(webview, "screens", None) or []
        if not screens:
            return WIN_W, WIN_H, None, None
        sw, sh = int(screens[0].width), int(screens[0].height)
        if sw <= 0 or sh <= 0:
            return WIN_W, WIN_H, None, None
        w = max(MIN_W, min(WIN_W, sw - MARGIN))
        h = max(MIN_H, min(WIN_H, sh - MARGIN))
        # אם גם המינימום לא נכנס — שמור על גבולות המסך
        w, h = min(w, sw), min(h, sh)
        return w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 2)
    except Exception:  # noqa: BLE001
        return WIN_W, WIN_H, None, None


def _on_start(window):
    """רץ כשהחלון מוכן: מוודא שהחלון ממוקסם (יש גרסאות שמתעלמות מ-maximized) ומחבר גרירת קבצים."""
    import logging
    try:
        window.maximize()
    except Exception as e:  # noqa: BLE001
        logging.getLogger("app").info("maximize failed: %s", e)
    _wire_drop(window)


def _wire_drop(window):
    """גרירת קבצים מהסייר: רק צד ה-Python מקבל את הנתיב המלא (pywebviewFullPath).

    נרשמים לאירוע drop של המסמך ומעבירים את הנתיבים ל-JS (window.onNativeDrop).
    כל כשל כאן לא מפריע לאפליקציה — הכפתורים 'בחר קבצים/תיקייה' ממשיכים לעבוד.
    """
    import json
    import logging
    log = logging.getLogger("app")
    try:
        from webview.dom import DOMEventHandler
    except Exception as e:  # noqa: BLE001  (pywebview ישן ללא dom API)
        log.info("drag&drop disabled: %s", e)
        return

    def on_drop(e):
        try:
            files = ((e or {}).get("dataTransfer") or {}).get("files") or []
            paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
            window.evaluate_js(f"window.onNativeDrop && window.onNativeDrop({json.dumps(paths)})")
        except Exception:  # noqa: BLE001
            log.exception("drop handler failed")

    try:
        window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
    except Exception:  # noqa: BLE001
        log.exception("could not register drop handler")


def _serve():
    server.run(host="127.0.0.1", port=PORT)


def main():
    os.makedirs(core.JOBS_DIR, exist_ok=True)
    import logging
    logging.basicConfig(filename=os.path.join(core.APPDATA, "app.log"),
                        level=logging.DEBUG,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("app")
    if RESTART_FLAG in sys.argv:
        log.info("restarted; port free: %s", _wait_port_free())
    threading.Thread(target=_serve, daemon=True).start()
    for _ in range(50):
        time.sleep(0.1)
    # התאמה למסך + מרכוז (בלי זה החלון גדול מהמסך ו'בורח' מהתצוגה)
    w, h, x, y = _fit_and_center()
    log.info("window %dx%d at (%s,%s)", w, h, x, y)
    # נפתח ממוקסם (מסך מלא עם שורת המשימות), כך שאין סרגל גלילה וכל המסך מנוצל.
    # הגודל המחושב משמש כשהמשתמש מחזיר את החלון לגודל רגיל.
    kwargs = dict(js_api=Api(), width=w, height=h, maximized=True,
                  min_size=(min(MIN_W, w), min(MIN_H, h)))
    if x is not None:
        kwargs.update(x=x, y=y)
    try:
        window = webview.create_window("השחרת מסמכים", f"http://127.0.0.1:{PORT}/", **kwargs)
    except TypeError:  # pywebview ישן בלי maximized
        kwargs.pop("maximized", None)
        window = webview.create_window("השחרת מסמכים", f"http://127.0.0.1:{PORT}/", **kwargs)
    # אלץ מנוע Edge/WebView2 (רינדור מלא של עברית/אמוג'י); נפילה חזרה רק אם נכשל.
    for gui in ("edgechromium", None):
        try:
            log.info("starting webview gui=%s", gui)
            if gui:
                webview.start(_on_start, window, gui=gui)
            else:
                webview.start(_on_start, window)
            return
        except Exception as e:  # noqa: BLE001
            log.exception("webview.start(gui=%s) failed: %s", gui, e)


if __name__ == "__main__":
    main()
