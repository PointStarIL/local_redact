# -*- coding: utf-8 -*-
"""
documents.py — ניהול המסמכים הקיימים של לקוח: רשימה, השחרה מחדש בלי OCR, ומחיקה.

כל עיבוד נשמר ב-%APPDATA%\\MarcusRedact\\jobs\\<job_id>\\input:
    <קובץ>                    עותק של המקור (המקור עצמו לא נוגע)
    <stem>.redacted.pdf       התוצר המושחר (אחרי צריבה)
    _ocr_out\\manifest.json   רשימת המסמכים במשימה
    _ocr_out\\<key>\\         תוצרי ה-OCR (pages\\*.png, words.tsv, text.txt) + תוכנית ההשחרה

מסמך מזוהה בממשק כ-"<job_id>:<key>". השחרה מחדש יוצרת משימה חדשה שמקבלת את תוצרי
ה-OCR הקיימים (קישור קשיח כשאפשר, כדי לא לתפוס מקום כפול) ומריצה רק זיהוי ומיפוי.
"""

import hashlib
import json
import os
import re
import shutil

from . import core

# קבצי OCR שעוברים להרצה חוזרת. כל השאר (תוכנית, preview, צריבה) נבנה מחדש.
_OCR_FILES = ("words.tsv", "text.txt", "searchable.pdf")
_JOB_RE = re.compile(r"^\d{6,20}$")
_BUSY = ("running", "burning")


class DocError(Exception):
    pass


# ---------- עזרים ----------
def _job_paths(job_id):
    if not _JOB_RE.match(str(job_id or "")):
        raise DocError("מזהה עיבוד לא תקין")
    d = os.path.join(core.JOBS_DIR, job_id)
    inp = os.path.join(d, "input")
    return d, inp, os.path.join(inp, "_ocr_out")


def _safe_name(name):
    return bool(name) and not any(ch in name for ch in "/\\:") and name not in (".", "..")


def _read_manifest(out):
    try:
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_manifest(out, manifest):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def _tree_size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for dp, _dn, fns in os.walk(path):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except OSError:
                pass
    return total


def _redacted_path(inp, filename):
    return os.path.join(inp, os.path.splitext(filename)[0] + ".redacted.pdf")


def _has_ocr(out, key):
    kd = os.path.join(out, key)
    return os.path.isfile(os.path.join(kd, "words.tsv")) and \
        os.path.isdir(os.path.join(kd, "pages")) and \
        any(fn.startswith("page_") for fn in os.listdir(os.path.join(kd, "pages")))


def _busy(job_id):
    job = core.get_job(job_id)
    return bool(job and job.status in _BUSY)


def _doc_key(filename):
    """זהה ל-doc_key של מנוע ה-OCR כשהשורש הוא תיקיית input (נתיב יחסי = שם הקובץ)."""
    stem = os.path.splitext(filename)[0]
    safe = re.sub(r"[^\w֐-׿ .()\-]", "_", stem).strip() or "doc"
    return f"{safe}__{hashlib.sha1(filename.encode('utf-8')).hexdigest()[:6]}"


# ---------- רשימה ----------
def list_documents(store, client_id):
    """כל המסמכים שעובדו ללקוח, מסמך לכל קובץ (גם כשנבחרה תיקייה שלמה)."""
    rows = store.document_rows(client_id)
    by_job = {}
    for r in rows:
        by_job.setdefault(r.get("job_id") or "", []).append(r)
    items = []
    for job_id, jrows in by_job.items():
        added = max(r["added"] for r in jrows)
        manifest = None
        out = inp = None
        if job_id:
            try:
                _d, inp, out = _job_paths(job_id)
                manifest = _read_manifest(out)
            except DocError:
                manifest = None
        docs = (manifest or {}).get("documents") or []
        if not docs:
            # העיבוד נכשל או שהקבצים נמחקו ידנית: שורה לכל נתיב שנבחר
            for r in jrows:
                p = r.get("path") or ""
                items.append({
                    "id": f"row:{r['rowid']}", "job_id": job_id, "key": "",
                    "filename": os.path.basename(p.rstrip("\\/")) or p, "source": p,
                    "source_exists": bool(p) and os.path.exists(p), "added": r["added"],
                    "pages": None, "has_ocr": False, "redacted": "", "size": 0,
                    "busy": False, "state": "missing",
                })
            continue
        busy = _busy(job_id)
        files = {os.path.basename(r.get("path") or ""): r.get("path") for r in jrows}
        folders = [r.get("path") for r in jrows if r.get("path") and os.path.isdir(r.get("path"))]
        for d in docs:
            key, fn = d.get("key", ""), d.get("filename", "")
            src = files.get(fn) or (folders[0] if folders else "")
            red = _redacted_path(inp, fn)
            has_ocr = _has_ocr(out, key) if key else False
            size = _tree_size(os.path.join(out, key)) if key else 0
            for p in (os.path.join(inp, fn), red):
                if os.path.isfile(p):
                    size += os.path.getsize(p)
            items.append({
                "id": f"{job_id}:{key}", "job_id": job_id, "key": key, "filename": fn,
                "source": src or "", "source_exists": bool(src) and os.path.exists(src),
                "added": added, "pages": d.get("pages"),
                "ocr_method": (d.get("ocr") or {}).get("method", ""),
                "has_ocr": has_ocr, "redacted": red if os.path.isfile(red) else "",
                "size": size, "busy": busy, "rerun": bool(d.get("rerun_of")),
                "can_review": bool(key) and has_ocr and core.can_reopen(out, key),
                "state": "redacted" if os.path.isfile(red) else ("ocr" if has_ocr else "failed"),
            })
    items.sort(key=lambda x: (-x["added"], x["filename"]))
    return items


def _find(items, doc_ids):
    by_id = {it["id"]: it for it in items}
    missing = [i for i in doc_ids if i not in by_id]
    if missing:
        raise DocError("חלק מהמסמכים שנבחרו לא נמצאו. רענן את הרשימה ונסה שוב.")
    return [by_id[i] for i in doc_ids]


# ---------- השחרה מחדש ----------
def prepare_rerun(store, client_id, doc_ids, job):
    """מעתיק לתוך job את תוצרי ה-OCR של המסמכים שנבחרו ובונה manifest חדש.
    לא מריץ OCR. מחזיר את רשימת נתיבי המקור (לשיוך המשימה החדשה ללקוח)."""
    chosen = _find(list_documents(store, client_id), doc_ids)
    bad = [it["filename"] for it in chosen if not it["has_ocr"]]
    if bad:
        raise DocError("אין OCR שמור עבור: " + ", ".join(bad) + ". יש לעבד אותם מחדש מהקובץ המקורי.")
    used = set()
    new_docs, sources = [], []
    origin = {}                 # שם בעיבוד החדש -> הקובץ המקורי (להעתקת הפלט לתיקיית הלקוח)
    for it in chosen:
        _d, inp, out = _job_paths(it["job_id"])
        old = next(d for d in _read_manifest(out)["documents"] if d.get("key") == it["key"])
        fn = old["filename"]
        stem, ext = os.path.splitext(fn)
        n = 2
        while fn.lower() in used:            # אותו שם משתי הרצות שונות
            fn = f"{stem} ({n}){ext}"
            n += 1
        used.add(fn.lower())
        key = _doc_key(fn)
        src_in = os.path.join(inp, old["filename"])
        if os.path.isfile(src_in):
            _link_or_copy(src_in, os.path.join(job.input, fn))
        src_kd, dst_kd = os.path.join(out, it["key"]), os.path.join(job.out, key)
        os.makedirs(os.path.join(dst_kd, "pages"), exist_ok=True)
        for pf in os.listdir(os.path.join(src_kd, "pages")):
            if pf.startswith("page_") and pf.endswith(".png"):
                _link_or_copy(os.path.join(src_kd, "pages", pf), os.path.join(dst_kd, "pages", pf))
        for name in _OCR_FILES:
            p = os.path.join(src_kd, name)
            if os.path.isfile(p):
                shutil.copy2(p, os.path.join(dst_kd, name))
        nd = {k: v for k, v in old.items() if k not in ("error",)}
        nd.update({"key": key, "filename": fn, "rel_path": fn,
                   "rerun_of": f"{it['job_id']}:{it['key']}"})
        new_docs.append(nd)
        if it.get("source"):
            sources.append(it["source"])
        orig = _original_file(it["job_id"], old["filename"], it.get("source"))
        if orig:
            origin[fn] = orig
    core.write_sources(job, origin)
    _write_manifest(job.out, {"root": os.path.abspath(job.input),
                              "out_dir": os.path.abspath(job.out), "documents": new_docs})
    return sorted(set(sources)) or [d["filename"] for d in new_docs]


def _original_file(job_id, filename, source):
    """הנתיב של הקובץ המקורי בתיקיית הלקוח: מ-sources.json של העיבוד הקודם, ואם אין (עיבוד
    מלפני 0.0.14) לפי מה שנבחר אז: הקובץ עצמו, או חיפוש לפי שם בתוך התיקייה שנבחרה."""
    try:
        with open(os.path.join(_job_paths(job_id)[0], "sources.json"), encoding="utf-8") as f:
            p = json.load(f).get(filename)
        if p and os.path.isfile(p):
            return p
    except (OSError, ValueError, DocError):
        pass
    if not source:
        return ""
    if os.path.isfile(source):
        return source if os.path.basename(source) == filename else ""
    if os.path.isdir(source):
        for dp, _dn, fns in os.walk(source):
            if filename in fns:
                return os.path.join(dp, filename)
    return ""


def _link_or_copy(src, dst):
    """קישור קשיח (אותו כונן, בלי מקום נוסף) ואם לא אפשרי — העתקה.
    בטוח כי המנוע לעולם לא כותב לתוך תמונות העמודים אחרי ה-OCR."""
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


# ---------- מחיקה ----------
def delete_documents(store, client_id, doc_ids):
    """מוחק את העותקים, תוצרי ה-OCR והקובץ המושחר מתיקיית האפליקציה.
    הקובץ המקורי של הלקוח לא נמחק לעולם. מחזיר {deleted, freed}."""
    items = _find(list_documents(store, client_id), doc_ids)
    if any(it["busy"] for it in items):
        raise DocError("אחד המסמכים נמצא כרגע בעיבוד. המתן לסיום ונסה שוב.")
    rows = store.document_rows(client_id)
    freed, drop_rows, touched = 0, set(), set()
    for it in items:
        if it["id"].startswith("row:"):
            drop_rows.add(int(it["id"][4:]))
            if it["job_id"]:
                touched.add(it["job_id"])
            continue
        _d, inp, out = _job_paths(it["job_id"])
        if not _safe_name(it["key"]) or not _safe_name(it["filename"]):
            raise DocError("שם מסמך לא תקין")
        for p in (os.path.join(out, it["key"]), os.path.join(inp, it["filename"]),
                  _redacted_path(inp, it["filename"])):
            if os.path.exists(p):
                freed += _tree_size(p)
                shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
        manifest = _read_manifest(out) or {"documents": []}
        manifest["documents"] = [d for d in manifest.get("documents", []) if d.get("key") != it["key"]]
        _write_manifest(out, manifest)
        for r in rows:          # שורת קובץ בודד שנבחר ישירות
            if r.get("job_id") == it["job_id"] and \
                    os.path.basename(r.get("path") or "") == it["filename"]:
                drop_rows.add(r["rowid"])
        touched.add(it["job_id"])
    # עיבוד שלא נשאר בו אף מסמך: מוחקים את כל התיקייה ואת כל השורות שלו
    for job_id in touched:
        d, _inp, out = _job_paths(job_id)
        if not (_read_manifest(out) or {}).get("documents"):
            if os.path.isdir(d) and not _busy(job_id):
                freed += _tree_size(d)
                shutil.rmtree(d, ignore_errors=True)
            core.JOBS.pop(job_id, None)
            drop_rows.update(r["rowid"] for r in rows if r.get("job_id") == job_id)
    store.remove_document_rows(client_id, sorted(drop_rows))
    return {"deleted": len(items), "freed": freed}
