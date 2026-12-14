# -*- coding: utf-8 -*-
"""
server.py — שרת Flask מקומי (127.0.0.1) המחבר בין ה-UI למנוע.
מגיש את ה-UI, מקבל בקשות, מזרים התקדמות ב-SSE, ומגיש תמונות preview מקומיות.
"""

import os
import json
import time
import queue

from flask import (Flask, request, jsonify, send_from_directory,
                   Response, abort)

from . import core
from . import clients as clients_mod
from . import shared_store as shared_mod
from . import documents as docs_mod

WEB = os.path.join(core.RES, "web")

app = Flask(__name__, static_folder=WEB, static_url_path="")


@app.route("/")
def index():
    return send_from_directory(WEB, "index.html")


@app.route("/api/config", methods=["GET"])
def get_config():
    return jsonify(core.load_config())


@app.route("/api/config", methods=["POST"])
def set_config():
    return jsonify(core.save_config(request.get_json(force=True) or {}))


@app.route("/api/ocr_status", methods=["GET"])
def ocr_status():
    """מצב יכולות ה-OCR: Tesseract מקומי + הגדרת גיבוי הענן."""
    return jsonify(core.ocr_status())


@app.route("/api/ocr_key", methods=["POST"])
def set_ocr_key():
    """שומר את מפתח ה-API של Mistral בקובץ .env המקומי.
    המפתח לעולם אינו מוחזר ל-UI במלואו — רק ממוסך."""
    data = request.get_json(force=True) or {}
    key = (data.get("mistral_api_key") or "").strip()
    if key.startswith("•"):          # המסכה חזרה כמות שהיא => אין שינוי
        return jsonify(core.ocr_status())
    core.write_env_vars({"MISTRAL_API_KEY": key})
    return jsonify(core.ocr_status())


@app.route("/api/env", methods=["GET"])
def env_status():
    """נתיב קובץ הסודות ומפתחות ממוסכים (לרענון מסך ההגדרות אחרי עריכה ידנית)."""
    return jsonify(core.env_status())


@app.route("/api/env/open", methods=["POST"])
def open_env():
    """פותח את קובץ הסודות (.env) בפנקס רשימות, ויוצר אותו אם חסר."""
    try:
        return jsonify(core.open_env_file())
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e), "path": core.ENV_PATH}), 500


@app.route("/api/remote_status", methods=["GET"])
def remote_status():
    return jsonify(core.remote_status())


@app.route("/api/remote_key", methods=["POST"])
def set_remote_key():
    """שומר את מפתח ה-API של שרת הזיהוי המרוחק ב-.env המקומי (ממוסך בחזרה)."""
    data = request.get_json(force=True) or {}
    key = (data.get("remote_api_key") or "").strip()
    if key.startswith("•"):
        return jsonify(core.remote_status())
    core.write_env_vars({"REMOTE_LLM_API_KEY": key})
    return jsonify(core.remote_status())


@app.route("/api/ocr_check", methods=["POST"])
def check_ocr_cloud():
    """בדיקת חיבור ל-Mistral OCR."""
    ok, info = core.check_mistral()
    return jsonify({"ok": ok, "info": info})


@app.route("/api/version", methods=["GET"])
def version():
    """גרסה מוצגת בכותרת: מספר מקובץ VERSION + מזהה ה-commit (בהתקנת git)."""
    from . import updater
    return jsonify({"version": updater._read_version_file(), **_git_info()})


def _git_info():
    """מזהה commit וענף נוכחיים, אם התוכנה רצה מתוך שכפול git. אחרת ריק."""
    import subprocess
    root = core.APP_DIR
    if not os.path.isdir(os.path.join(root, ".git")):
        return {"commit": "", "branch": ""}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # בלי הבהוב קונסולה ב-Windows

    def git(*args):
        try:
            r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                               timeout=5, creationflags=flags)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:  # noqa: BLE001  (git לא מותקן וכו')
            return ""
    return {"commit": git("rev-parse", "--short", "HEAD"),
            "branch": git("rev-parse", "--abbrev-ref", "HEAD")}


@app.route("/api/update/check", methods=["GET"])
def update_check():
    """בודק אם יש ריליס חדש ב-GitHub."""
    from . import updater
    info = updater.check_for_update()
    info["token_masked"] = core.mask_key(core.read_env_file().get("GITHUB_TOKEN", ""))
    return jsonify(info)


@app.route("/api/update/token", methods=["POST"])
def update_token():
    """שומר טוקן GitHub בקובץ .env המקומי (לריפו פרטי)."""
    data = request.get_json(force=True) or {}
    tok = (data.get("github_token") or "").strip()
    if tok.startswith("•"):
        return jsonify({"ok": True})
    core.write_env_vars({"GITHUB_TOKEN": tok})
    return jsonify({"ok": True})


@app.route("/api/update/apply", methods=["POST"])
def update_apply():
    """מבצע את העדכון (git pull או החלפת קבצים לפי סוג ההתקנה)."""
    from . import updater
    logs = []
    ok, msg = updater.apply_update(log=logs.append)
    return jsonify({"ok": ok, "msg": msg, "log": logs,
                    "kind": updater.install_kind()})


@app.route("/api/preflight", methods=["POST"])
def preflight():
    data = request.get_json(silent=True) or {}
    light = bool(data.pop("light", False))
    cfg = core.load_config()
    cfg.update(data)
    ok, info = core.preflight(cfg, light=light)
    return jsonify({"ok": ok, "info": info})


@app.route("/api/job", methods=["POST"])
def start_job():
    data = request.get_json(force=True) or {}
    paths = data.get("paths") or []
    if not paths:
        return jsonify({"error": "לא נבחרו קבצים"}), 400
    cfg = core.load_config()
    job_id = str(int(time.time() * 1000))
    job = core.new_job(job_id)
    client_id = data.get("client_id") or None
    if client_id:
        if not _store().get(client_id):
            return jsonify({"error": "הלקוח לא נמצא"}), 404
        _store().add_documents(client_id, paths, job_id)
    job.client_id = client_id
    core.run_pipeline(job, paths, cfg,
                      names_text=data.get("names", ""),
                      allowlist_text=_with_public(data.get("allowlist", "")),
                      client_payload=_client_payload(client_id))
    return jsonify({"job_id": job_id})


# ---------- כרטיסי לקוח ----------
_STORE = None


def _store():
    """המסד הפעיל: מקומי, או משותף למשרד אם הוגדר (shared_store). _STORE = עקיפה לבדיקות."""
    return _STORE or shared_mod.get_store(core.APPDATA)


def _client_payload(client_id):
    """client.json למנוע: רשומות הכרטיס + כללי "לא להשחיר" שנלמדו ללקוח."""
    rec = _store().get(client_id) if client_id else None
    if not rec:
        return None
    return clients_mod.engine_payload(rec["card"], _store().keep_rules(client_id))


def _with_public(allowlist_text):
    """טלפונים/דוא"ל ציבוריים שהמשתמש לימד את האפליקציה — לא מושחרים בשום תיק."""
    pub = _store().public_values()
    return "\n".join([x for x in [(allowlist_text or "").strip()] + pub if x])


# ---------- מסד לקוחות משותף למשרד ----------
@app.route("/api/shared", methods=["GET"])
def shared_status():
    st = shared_mod.status(core.APPDATA)
    cfg = shared_mod.load_config(core.APPDATA)
    st.setdefault("path", cfg.get("path", ""))
    return jsonify(st)


@app.route("/api/shared/probe", methods=["POST"])
def shared_probe():
    """האם בתיקייה כבר יש מסד משרדי (הצטרפות) או שייווצר חדש."""
    path = shared_mod.resolve_root((request.get_json(force=True) or {}).get("path"))
    if not path or not os.path.isdir(path):
        return jsonify({"ok": False, "error": "התיקייה לא נמצאה או שאין אליה גישה"})
    try:
        return jsonify({"ok": True, "exists": shared_mod.read_office(path) is not None,
                        "path": path})
    except shared_mod.SharedError as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/api/shared/connect", methods=["POST"])
def shared_connect():
    """מתחבר למסד המשותף (או יוצר אותו), ומעביר אליו את הכרטיסים המקומיים אם התבקש."""
    data = request.get_json(force=True) or {}
    try:
        res = shared_mod.connect(core.APPDATA, data.get("path"), data.get("passphrase") or "")
        st = shared_mod.get_store(core.APPDATA)
        if data.get("migrate", True):
            res["migrated"] = shared_mod.migrate(clients_mod.ClientStore(core.APPDATA), st)
        res["status"] = st.status()
        return jsonify(dict(res, ok=True))
    except shared_mod.SharedError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except OSError as e:
        return jsonify({"ok": False, "error": f"אין גישה לתיקייה המשותפת: {e}"}), 400


@app.route("/api/shared/disconnect", methods=["POST"])
def shared_disconnect():
    shared_mod.disconnect(core.APPDATA)
    return jsonify({"ok": True})


@app.route("/api/shared/sync", methods=["POST"])
def shared_sync():
    return jsonify(_store().sync())


@app.route("/api/shared/rekey", methods=["POST"])
def shared_rekey():
    data = request.get_json(force=True) or {}
    st = _store()
    if not getattr(st, "shared", False):
        return jsonify({"ok": False, "error": "המחשב לא מחובר למסד משותף"}), 400
    try:
        st.rekey(data.get("old") or "", data.get("new") or "")
        return jsonify({"ok": True})
    except shared_mod.SharedError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except OSError as e:
        return jsonify({"ok": False, "error": f"אין גישה לתיקייה המשותפת: {e}"}), 400


@app.route("/api/clients", methods=["GET"])
def list_clients():
    return jsonify({"clients": _store().list()})


@app.route("/api/clients", methods=["POST"])
def save_client():
    data = request.get_json(force=True) or {}
    try:
        cid = _store().save(data.get("card") or {}, data.get("id") or None)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except KeyError:
        return jsonify({"error": "הלקוח לא נמצא"}), 404
    return jsonify({"id": cid})


@app.route("/api/clients/detect", methods=["POST"])
def detect_client():
    """מנתיבי המסמכים שנבחרו: מאתר את כרטיס התיק בתיקיית הלקוח.
    מחזיר לקוח קיים תואם, או טיוטת כרטיס לאישור המשתמש (לא נשמרת אוטומטית)."""
    for p in (request.get_json(force=True) or {}).get("paths") or []:
        card, src = clients_mod.import_from_path(p)
        if card:
            cid = _store().find_match(card)
            return jsonify({"found": True, "client_id": cid, "card": card,
                            "source": os.path.basename(src)})
    return jsonify({"found": False})


@app.route("/api/clients/<client_id>", methods=["GET"])
def get_client(client_id):
    rec = _store().get(client_id)
    if not rec:
        return jsonify({"error": "הלקוח לא נמצא"}), 404
    rec["documents"] = _store().documents(client_id)
    rec["terms"] = clients_mod.client_terms(rec["card"])
    return jsonify(rec)


@app.route("/api/clients/<client_id>", methods=["DELETE"])
def delete_client(client_id):
    return jsonify({"ok": _store().delete(client_id)})


@app.route("/api/clients/<client_id>/documents", methods=["GET"])
def client_documents(client_id):
    """המסמכים שכבר עובדו ללקוח: שם, עמודים, האם יש OCR שמור, האם יש קובץ מושחר, נפח."""
    if not _store().get(client_id):
        return jsonify({"error": "הלקוח לא נמצא"}), 404
    return jsonify({"documents": docs_mod.list_documents(_store(), client_id)})


@app.route("/api/clients/<client_id>/documents/delete", methods=["POST"])
def delete_client_documents(client_id):
    """מוחק מתיקיית האפליקציה את העותק, ה-OCR והקובץ המושחר. המקור לא נמחק."""
    ids = (request.get_json(force=True) or {}).get("ids") or []
    if not ids:
        return jsonify({"error": "לא נבחרו מסמכים"}), 400
    try:
        res = docs_mod.delete_documents(_store(), client_id, ids)
    except docs_mod.DocError as e:
        return jsonify({"error": str(e)}), 400
    res["documents"] = docs_mod.list_documents(_store(), client_id)
    return jsonify(res)


@app.route("/api/job/rerun", methods=["POST"])
def rerun_job():
    """השחרה מחדש של מסמכים קיימים: משתמש ב-OCR השמור, מריץ רק זיהוי ומיפוי."""
    data = request.get_json(force=True) or {}
    client_id = data.get("client_id") or ""
    ids = data.get("ids") or []
    if not client_id or not _store().get(client_id):
        return jsonify({"error": "הלקוח לא נמצא"}), 404
    if not ids:
        return jsonify({"error": "לא נבחרו מסמכים"}), 400
    job_id = str(int(time.time() * 1000))
    job = core.new_job(job_id)
    try:
        sources = docs_mod.prepare_rerun(_store(), client_id, ids, job)
    except docs_mod.DocError as e:
        core.JOBS.pop(job_id, None)
        import shutil
        shutil.rmtree(job.dir, ignore_errors=True)
        return jsonify({"error": str(e)}), 400
    _store().add_documents(client_id, sources, job_id)
    job.client_id = client_id
    job.log(f"השחרה מחדש של {len(ids)} מסמכים עם ה-OCR השמור (בלי OCR חוזר).")
    core.refine(job, core.load_config(), names_text=data.get("names", ""),
                allowlist_text=_with_public(data.get("allowlist", "")),
                client_payload=_client_payload(client_id),
                label="השחרה מחדש עם ה-OCR השמור")
    return jsonify({"job_id": job_id})


@app.route("/api/refine", methods=["POST"])
def refine_job():
    data = request.get_json(force=True) or {}
    job = core.get_job(data.get("job_id"))
    if not job:
        return jsonify({"error": "job not found"}), 404
    cfg = core.load_config()
    client_id = getattr(job, "client_id", None)
    added = (data.get("added_term") or "").strip()
    saved_field = None
    if client_id and added:
        if data.get("case_wide"):
            # "השחר בכל מסמכי התיק": נשמר בשדה המתאים בכרטיס (טלפון, מזהה, כתובת…)
            saved_field = clients_mod.add_case_term(_store(), client_id, added,
                                                    data.get("category", ""))
        else:
            clients_mod.add_alias(_store(), client_id, added)
    core.refine(job, cfg, names_text=data.get("names", ""),
                allowlist_text=_with_public(data.get("allowlist", "")),
                client_payload=_client_payload(client_id))
    return jsonify({"ok": True, "saved_field": saved_field, "has_client": bool(client_id)})


@app.route("/api/burn", methods=["POST"])
def burn_job():
    data = request.get_json(force=True) or {}
    job = core.get_job(data.get("job_id"))
    if not job:
        return jsonify({"error": "job not found"}), 404
    cfg = core.load_config()
    excluded = data.get("excluded") or []
    learned = {}
    try:
        boxes = [b for d in (job.docs or []) for b in d.get("boxes", [])]
        learned = clients_mod.learn_from_review(_store(), getattr(job, "client_id", None),
                                                boxes, excluded)
    except Exception as e:  # noqa: BLE001  — למידה לעולם לא עוצרת צריבה
        job.log(f"אזהרה: שמירת התיקונים נכשלה ({e})")
    core.burn(job, cfg, excluded)
    return jsonify({"ok": True, "learned": learned})


@app.route("/api/job/reopen", methods=["POST"])
def reopen_job():
    """חזרה למסך הסקירה של עיבוד קיים (גם אחרי צריבה): בלי OCR ובלי זיהוי חוזרים.
    משחזר את הסימונים והביטולים מהצריבה הקודמת; צריבה חוזרת מחליפה את הקובץ המושחר."""
    data = request.get_json(force=True) or {}
    client_id = data.get("client_id") or ""
    if client_id and not _store().get(client_id):
        return jsonify({"error": "הלקוח לא נמצא"}), 404
    job = core.load_job(str(data.get("job_id") or ""))
    if not job:
        return jsonify({"error": "העיבוד לא נמצא. ייתכן שנמחק מ'מסמכים קיימים'."}), 404
    if client_id and not getattr(job, "client_id", None):
        job.client_id = client_id
    try:
        res = core.reopen_review(job)
    except (RuntimeError, OSError, ValueError) as e:
        return jsonify({"error": str(e)}), 400
    res["job_id"] = job.id
    return jsonify(res)


@app.route("/api/add_box", methods=["POST"])
def add_box():
    data = request.get_json(force=True) or {}
    job = core.get_job(data.get("job_id"))
    if not job:
        return jsonify({"error": "job not found"}), 404
    try:
        key = data["key"]
        page = int(data["page"])
        left, top = int(data["left"]), int(data["top"])
        width, height = int(data["width"]), int(data["height"])
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "bad box"}), 400
    if width < 3 or height < 3:
        return jsonify({"error": "too small"}), 400
    value, snap = core.words_bbox_in_rect(job, key, page, left, top, width, height)
    if snap:  # snap למילים שלמות
        left, top, width, height = snap["left"], snap["top"], snap["width"], snap["height"]
    box = core.add_manual_box(job, key, page, left, top, width, height, value)
    return jsonify(box)


@app.route("/api/events/<job_id>")
def events(job_id):
    job = core.get_job(job_id)
    if not job:
        abort(404)

    def stream():
        # שולח מיד מצב נוכחי
        yield f"data: {json.dumps({'type':'hello','status':job.status})}\n\n"
        while True:
            try:
                msg = job.q.get(timeout=15)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
            if msg.get("type") == "end":
                break

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _safe_png(fname):
    return not (os.path.sep in fname or "/" in fname or ".." in fname) and fname.endswith(".png")


@app.route("/preview/<job_id>/<key>/<fname>")
def preview_image(job_id, key, fname):
    job = core.get_job(job_id)
    if not job or not _safe_png(fname):
        abort(400)
    return send_from_directory(os.path.join(job.out, key, "_preview"), fname)


@app.route("/page/<job_id>/<key>/<fname>")
def page_image(job_id, key, fname):
    job = core.get_job(job_id)
    if not job or not _safe_png(fname):
        abort(400)
    return send_from_directory(os.path.join(job.out, key, "pages"), fname)


@app.route("/api/open", methods=["POST"])
def open_path():
    """פותח קובץ או את התיקייה המכילה אותו במעטפת של Windows."""
    data = request.get_json(force=True) or {}
    path = data.get("path")
    reveal = data.get("reveal", False)
    if not path or not os.path.exists(path):
        return jsonify({"error": "not found"}), 404
    try:
        if reveal:
            os.startfile(os.path.dirname(path))  # noqa: S606 (Windows only)
        else:
            os.startfile(path)  # noqa: S606
        return jsonify({"ok": True})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 500


def run(host="127.0.0.1", port=8765):
    # ביטול באנר הפתיחה של שרת הפיתוח — אין קונסולה, והוא רק מלכלך את הלוג
    try:
        from flask import cli
        cli.show_server_banner = lambda *a, **k: None
    except Exception:  # noqa: BLE001
        pass
    app.run(host=host, port=port, threaded=True, debug=False, use_reloader=False)
