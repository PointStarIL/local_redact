# -*- coding: utf-8 -*-
"""
bridge.py — גשר stdio בין אפליקציית Claude (Artifact מותקן) לבין המנוע המקומי.

האפליקציה מפעילה:  python backend/bridge.py
ומדברת איתו בשורות JSON (אחת לכל שורה):
  בקשה:   {"id": 1, "cmd": "hello", ...}
  תשובה:  {"id": 1, "ok": true, "result": {...}}  או  {"id": 1, "ok": false, "error": "..."}
  אירוע:  {"event": "job", "job_id": "...", "msg": {...}}   (התקדמות משימה, כמו ה-SSE של השרת)

שום תוכן מסמך לא יוצא מהמחשב: הגשר עובד רק על stdin/stdout של תהליך מקומי.
תמונות העמודים נקראות ישירות מהדיסק על ידי האפליקציה (נתיב מלא נשלח באירוע).
"""

import os
import sys
import json
import time
import inspect
import threading

# הרצה כסקריפט: שורש ההתקנה הוא הארגומנט הראשון (כשהגשר מועתק מחוץ להתקנה,
# למשל ל-%APPDATA%\MarcusRedact\bridge), אחרת התיקייה שמעל backend/.
if len(sys.argv) > 1 and os.path.isdir(os.path.join(sys.argv[1], "backend")):
    _ROOT = os.path.abspath(sys.argv[1])
else:
    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    os.environ.pop("SSLKEYLOGFILE", None)

# ערוץ הפרוטוקול: stdout המקורי בלבד. כל print אחר (של המנוע) הולך ל-stderr.
_OUT = sys.stdout
try:
    _OUT.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass
sys.stdout = sys.stderr
try:
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

# אם הגשר רץ מתוך תיקייה אחרת שיש בה backend/ משלה, אל תטען אותה בטעות
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(os.path.abspath(__file__))]
sys.path.insert(0, _ROOT)
from backend import core  # noqa: E402

try:  # כרטיסי לקוח קיימים רק בגרסאות שכוללות את backend/clients.py
    from backend import clients as clients_mod  # noqa: E402
except Exception:  # noqa: BLE001
    clients_mod = None

BRIDGE_VERSION = 3
_LOCK = threading.Lock()


def send(obj):
    line = json.dumps(obj, ensure_ascii=False)
    with _LOCK:
        _OUT.write(line + "\n")
        _OUT.flush()


def _read_version():
    try:
        with open(os.path.join(core.APP_DIR, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _with_paths(job, docs):
    """מוסיף לכל עמוד נתיב מלא בדיסק, כדי שהאפליקציה תקרא את התמונה ישירות."""
    out = []
    for d in docs or []:
        d = dict(d)
        pages = []
        for p in d.get("pages") or []:
            p = dict(p)
            fname = os.path.basename(p.get("url", "")) or f"page_{int(p.get('num', 0)):03d}.png"
            p["path"] = os.path.join(job.out, d["key"], "pages", fname)
            pages.append(p)
        d["pages"] = pages
        out.append(d)
    return out


def _pump(job):
    """מעביר את תור האירועים של המשימה לאפליקציה, עד 'end'."""
    def run():
        while True:
            msg = job.q.get()
            if msg.get("type") == "preview_ready":
                msg = dict(msg, docs=_with_paths(job, msg.get("docs")))
            send({"event": "job", "job_id": job.id, "msg": msg})
            if msg.get("type") == "end":
                break
    threading.Thread(target=run, daemon=True).start()


def _client_args(fn, card):
    """ממיר כרטיס לקוח לטקסט שמות ול-client_payload (אם הגרסה תומכת)."""
    if not card:
        return "", {}
    extra = {}
    if clients_mod is not None:
        try:
            card = clients_mod.normalize_card(card)
            names = clients_mod.terms_text(card)
            if "client_payload" in inspect.signature(fn).parameters:
                extra["client_payload"] = clients_mod.engine_payload(card, [])
            return names, extra
        except Exception:  # noqa: BLE001
            pass
    # גרסה בלי מודול לקוחות: רשימת מונחים פשוטה
    vals = []
    for k in ("full_name", "id_number", "birth_date"):
        if card.get(k):
            vals.append(str(card[k]))
    for k in ("aliases", "addresses", "phones", "emails", "accounts",
              "employers", "other_ids", "places"):
        vals += [str(x) for x in card.get(k) or [] if x]
    for m in card.get("family") or []:
        if isinstance(m, dict):
            vals += [m.get("name", ""), m.get("id_number", "")] + list(m.get("phones") or [])
    return "\n".join(v.strip() for v in vals if v and v.strip()), {}


_STORE = None


def _store():
    """מסד כרטיסי הלקוח המוצפן המקומי (אותו מסד שהאפליקציה הרגילה ו-Claude Desktop משתמשים בו)."""
    global _STORE
    if clients_mod is None:
        raise RuntimeError("בגרסת המנוע הזו אין כרטיסי לקוח מקומיים")
    if _STORE is None:
        _STORE = clients_mod.ClientStore(core.APPDATA)
    return _STORE


def _with_public(allowlist_text):
    """טלפונים/דוא"ל ציבוריים שהמשתמש לימד את המערכת: לא מושחרים בשום תיק."""
    if clients_mod is None:
        return allowlist_text or ""
    try:
        pub = _store().public_values()
    except Exception:  # noqa: BLE001
        pub = []
    return "\n".join([x for x in [(allowlist_text or "").strip()] + pub if x])


def _local_payload(fn, client_id):
    """client_payload מהמסד המקומי (כולל כללי 'לא להשחיר' שנלמדו), כמו בשרת."""
    rec = _store().get(client_id)
    if not rec:
        raise LookupError("הלקוח לא נמצא במסד המקומי")
    if "client_payload" in inspect.signature(fn).parameters:
        return "", {"client_payload": clients_mod.engine_payload(rec["card"], _store().keep_rules(client_id))}
    return clients_mod.terms_text(rec["card"]), {}


def _join(*texts):
    return "\n".join(t for t in texts if t and t.strip())


def _job(req):
    job = core.get_job(req.get("job_id"))
    if not job:
        raise LookupError("המשימה לא נמצאה (ייתכן שהגשר הופעל מחדש)")
    return job


# ---------- פקודות ----------
def cmd_hello(req):
    try:
        ocr = core.ocr_status()
    except Exception as e:  # noqa: BLE001
        ocr = {"error": str(e)}
    return {"bridge": BRIDGE_VERSION, "version": _read_version(),
            "app_dir": core.APP_DIR, "appdata": core.APPDATA, "jobs_dir": core.JOBS_DIR,
            "python": sys.executable, "platform": sys.platform,
            "clients_module": clients_mod is not None, "ocr": ocr,
            "detect_mode": core.load_config().get("detect_mode", "")}


def cmd_preflight(req):
    cfg = core.load_config()
    cfg.update(req.get("config") or {})
    ok, info = core.preflight(cfg)
    return {"ok": ok, "info": info}


def cmd_config_get(req):
    return core.load_config()


def cmd_config_set(req):
    return core.save_config(req.get("config") or {})


def cmd_job_start(req):
    paths = [p for p in req.get("paths") or [] if p]
    if not paths:
        raise ValueError("לא נבחרו קבצים")
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        raise FileNotFoundError("קובץ לא נמצא: " + missing[0])
    os.makedirs(core.JOBS_DIR, exist_ok=True)
    cfg = core.load_config()
    job_id = str(int(time.time() * 1000))
    job = core.new_job(job_id)
    client_id = req.get("client_id") or None
    if client_id:
        names, extra = _local_payload(core.run_pipeline, client_id)
        _store().add_documents(client_id, paths, job_id)
    else:
        names, extra = _client_args(core.run_pipeline, req.get("client_card"))
    job.client_id = client_id
    _pump(job)
    core.run_pipeline(job, paths, cfg, names_text=_join(names, req.get("names", "")),
                      allowlist_text=_with_public(req.get("allowlist", "")), **extra)
    return {"job_id": job_id}


def cmd_refine(req):
    job = _job(req)
    client_id = getattr(job, "client_id", None)
    if client_id:
        added = (req.get("added_term") or "").strip()
        if added:
            clients_mod.add_alias(_store(), client_id, added)
        names, extra = _local_payload(core.refine, client_id)
    else:
        names, extra = _client_args(core.refine, req.get("client_card"))
    _pump(job)
    core.refine(job, core.load_config(), names_text=_join(names, req.get("names", "")),
                allowlist_text=_with_public(req.get("allowlist", "")), **extra)
    return {"ok": True}


def cmd_burn(req):
    job = _job(req)
    excluded = req.get("excluded") or []
    learned = {}
    if clients_mod is not None:
        try:  # למידה מהסקירה, כמו באפליקציה הרגילה. לעולם לא עוצרת צריבה.
            boxes = [b for d in (job.docs or []) for b in d.get("boxes", [])]
            learned = clients_mod.learn_from_review(_store(), getattr(job, "client_id", None),
                                                    boxes, excluded)
        except Exception as e:  # noqa: BLE001
            job.log(f"אזהרה: שמירת התיקונים נכשלה ({e})")
    _pump(job)
    core.burn(job, core.load_config(), excluded)
    return {"ok": True, "learned": learned}


def cmd_add_box(req):
    job = _job(req)
    key, page = req["key"], int(req["page"])
    left, top = int(req["left"]), int(req["top"])
    width, height = int(req["width"]), int(req["height"])
    if width < 3 or height < 3:
        raise ValueError("המלבן קטן מדי")
    value, snap = core.words_bbox_in_rect(job, key, page, left, top, width, height)
    if snap:
        left, top, width, height = snap["left"], snap["top"], snap["width"], snap["height"]
    return core.add_manual_box(job, key, page, left, top, width, height, value)


def cmd_clients_list(req):
    out = []
    for row in _store().list():
        rec = _store().get(row["id"]) or {}
        out.append({"id": row["id"], "card": rec.get("card") or {}, "updated": row.get("updated"),
                    "documents": _store().documents(row["id"])})
    return out


def cmd_client_save(req):
    # שים לב: "id" הוא מזהה הבקשה בפרוטוקול; מזהה הלקוח נשלח כ-client_id
    return {"id": _store().save(req.get("card") or {}, req.get("client_id") or None)}


def cmd_client_delete(req):
    return {"ok": _store().delete(req["client_id"])}


def cmd_client_detect(req):
    """מאתר את כרטיס התיק (כרטיס התיק.md) ליד המסמכים שנבחרו."""
    for p in req.get("paths") or []:
        card, src = clients_mod.import_from_path(p)
        if card:
            return {"found": True, "client_id": _store().find_match(card), "card": card,
                    "source": os.path.basename(src)}
    return {"found": False}


# ---------- הגדרות ועדכונים (כמו מסך ההגדרות של האפליקציה הרגילה) ----------
_SECRET_KEYS = ("MISTRAL_API_KEY", "REMOTE_LLM_API_KEY", "GITHUB_TOKEN")


def cmd_settings_get(req):
    env = core.read_env_file()
    out = {"config": core.load_config(), "ocr": core.ocr_status(), "remote": core.remote_status(),
           "secrets": {k: core.mask_key(env.get(k, "")) for k in _SECRET_KEYS},
           "env_path": core.ENV_PATH, "config_path": core.CONFIG_PATH,
           "version": _read_version(), "app_dir": core.APP_DIR}
    try:
        from backend import updater
        out["install_kind"] = updater.install_kind()
    except Exception:  # noqa: BLE001
        out["install_kind"] = ""
    return out


def cmd_settings_save(req):
    """שומר הגדרות ומפתחות. מפתח שחזר ממוסך (מתחיל ב-•) לא משתנה. מפתחות לא חוזרים במלואם."""
    cfg = req.get("config") or {}
    if cfg:
        core.save_config(cfg)
    updates = {}
    for k, v in (req.get("secrets") or {}).items():
        if k in _SECRET_KEYS and isinstance(v, str) and not v.startswith("•"):
            updates[k] = v.strip()
    if updates:
        core.write_env_vars(updates)
    return cmd_settings_get(req)


def cmd_ocr_check(req):
    ok, info = core.check_mistral()
    return {"ok": ok, "info": info}


def cmd_update_check(req):
    from backend import updater
    return updater.check_for_update()


def cmd_update_apply(req):
    from backend import updater
    logs = []
    ok, msg = updater.apply_update(log=logs.append)
    return {"ok": ok, "msg": msg, "log": logs, "kind": updater.install_kind()}


def cmd_write_launcher(req):
    """רושם את מיקום ההתקנה ב-mcp_launch.json (כמו בהפעלה של האפליקציה הרגילה)."""
    core.write_mcp_launcher()
    return {"ok": True, "path": core.MCP_LAUNCHER}


COMMANDS = {
    "settings_get": cmd_settings_get, "settings_save": cmd_settings_save,
    "ocr_check": cmd_ocr_check, "update_check": cmd_update_check,
    "update_apply": cmd_update_apply, "write_launcher": cmd_write_launcher,
    "clients_list": cmd_clients_list, "client_save": cmd_client_save,
    "client_delete": cmd_client_delete, "client_detect": cmd_client_detect,
    "hello": cmd_hello, "preflight": cmd_preflight,
    "config_get": cmd_config_get, "config_set": cmd_config_set,
    "job_start": cmd_job_start, "refine": cmd_refine, "burn": cmd_burn,
    "add_box": cmd_add_box,
}


def handle(line):
    try:
        req = json.loads(line)
    except ValueError:
        send({"ok": False, "error": "שורה לא תקינה"})
        return
    rid = req.get("id")
    fn = COMMANDS.get(req.get("cmd"))
    if not fn:
        send({"id": rid, "ok": False, "error": f"פקודה לא מוכרת: {req.get('cmd')}"})
        return
    try:
        send({"id": rid, "ok": True, "result": fn(req)})
    except Exception as e:  # noqa: BLE001
        send({"id": rid, "ok": False, "error": str(e), "kind": type(e).__name__})


def main():
    send({"event": "ready", "bridge": BRIDGE_VERSION, "version": _read_version()})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        if line == '{"cmd":"quit"}':
            break
        # פקודות ארוכות רצות בתהליכונים של המנוע עצמו; כאן הטיפול קצר
        handle(line)


if __name__ == "__main__":
    main()
