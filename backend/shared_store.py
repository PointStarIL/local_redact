# -*- coding: utf-8 -*-
r"""
shared_store.py — מסד לקוחות משותף לכמה מחשבים במשרד.

איך זה עובד:
- המשתמש בוחר תיקייה משותפת (כונן רשת / NAS / תיקיית Synology Drive). בתוכה נוצרת
  התיקייה MarcusRedact-clients ובה:
      office.json        פרמטרי גזירת המפתח (scrypt + salt) ובדיקת סיסמה. בלי שום פרט לקוח.
      clients\<id>.mrc   קובץ מוצפן לכל לקוח: הכרטיס, כללי "לא להשחיר", יומן ומסמכים.
      public\<hash>.mrc  ערך ציבורי (טלפון מוקד וכו') שלא מושחר בשום תיק.
- ההצפנה AES-256-GCM במחשב עצמו. ה-NAS רואה רק מידע מוצפן. המפתח נגזר מ"סיסמת משרד"
  שמוזנת פעם אחת בכל מחשב, ונשמר מקומית עטוף ב-DPAPI (כמו המפתח של המסד המקומי).
- בכל מחשב יש עותק מקומי (מטמון מוצפן ב-%APPDATA%\MarcusRedact\shared_cache). כשהתיקייה
  המשותפת לא זמינה עובדים מהעותק, והשינויים נדחפים כשהיא חוזרת.
- שני מחשבים שערכו את אותו לקוח: המיזוג לפי שדה (השינוי האחרון בכל שדה גובר). רשימות
  המסמכים, כללי הלמידה והיומן מתאחדות. מחיקת לקוח גוברת תמיד ומוחקת את התוכן מהקובץ.
- כתיבה לקובץ משותף נעשית תחת קובץ נעילה קצר (<id>.lock) והחלפה אטומית, כך שאין מסד
  SQLite על כונן רשת ואין סכנה להשחתה כשכמה מחשבים כותבים יחד.

המחלקה SharedClientStore חושפת בדיוק את הממשק של clients.ClientStore, ולכן השרת, הגשר
וכלי ה-MCP לא צריכים לדעת באיזה מצב הם עובדים. get_store() בוחר לפי shared.json.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import clients as C

SUBDIR = "MarcusRedact-clients"
FORMAT = 1
CONFIG_NAME = "shared.json"
KEY_NAME = "office.key"
CACHE_NAME = "shared_cache"
_MAGIC = b"MRC1"
_CHECK = b"marcus-redact-office"
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
MIN_PASSPHRASE = 8
LOCK_WAIT = 5.0          # שניות להמתנה לנעילה של מחשב אחר
LOCK_STALE = 30.0        # נעילה ישנה מזה = מחשב שנפל באמצע; מותר לשבור
PULL_EVERY = 3.0         # תדירות בדיקת שינויים בתיקייה המשותפת
HISTORY_CAP = 300


class SharedError(Exception):
    """שגיאה שמוצגת למשתמש כמות שהיא (בעברית)."""


# ---------------------------------------------------------------- מפתח משרדי
def _kdf(passphrase, kdf):
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=base64.b64decode(kdf["salt"]),
                          n=kdf["n"], r=kdf["r"], p=kdf["p"], maxmem=2 ** 27, dklen=32)


def _check_blob(key, key_id):
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, _CHECK, b"check:" + key_id.encode())).decode()


def _check_ok(key, office):
    try:
        raw = base64.b64decode(office["check"])
        return AESGCM(key).decrypt(raw[:12], raw[12:], b"check:" + office["key_id"].encode()) == _CHECK
    except Exception:
        return False


def data_dir(root):
    return os.path.join(root, SUBDIR)


def read_office(root):
    p = os.path.join(data_dir(root), "office.json")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise SharedError(f"לא ניתן לקרוא את הגדרות המשרד בתיקייה המשותפת: {e}")


def _new_office(passphrase):
    kdf = dict(_SCRYPT, name="scrypt", salt=base64.b64encode(secrets.token_bytes(16)).decode())
    key = _kdf(passphrase, kdf)
    key_id = secrets.token_hex(4)
    return key, {"format": FORMAT, "kdf": kdf, "key_id": key_id,
                 "check": _check_blob(key, key_id), "created": time.time()}


def _write_json_atomic(path, obj):
    tmp = f"{path}.tmp-{secrets.token_hex(4)}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def unlock(root, passphrase):
    """מחזיר (key, office). יוצר משרד חדש אם עוד אין office.json בתיקייה."""
    if not passphrase:
        raise SharedError("חסרה סיסמת משרד")
    office = read_office(root)
    if office is None:
        if len(passphrase) < MIN_PASSPHRASE:
            raise SharedError(f"סיסמת המשרד צריכה להיות באורך {MIN_PASSPHRASE} תווים לפחות")
        os.makedirs(os.path.join(data_dir(root), "clients"), exist_ok=True)
        os.makedirs(os.path.join(data_dir(root), "public"), exist_ok=True)
        key, office = _new_office(passphrase)
        _write_json_atomic(os.path.join(data_dir(root), "office.json"), office)
        return key, office
    if office.get("format") != FORMAT:
        raise SharedError("התיקייה המשותפת נוצרה בגרסה אחרת של האפליקציה. עדכן את האפליקציה.")
    key = _kdf(passphrase, office["kdf"])
    if not _check_ok(key, office):
        raise SharedError("סיסמת המשרד שגויה")
    return key, office


# ---------------------------------------------------------------- הגדרות מקומיות
def _cfg_path(appdata):
    return os.path.join(appdata, CONFIG_NAME)


def load_config(appdata):
    try:
        with open(_cfg_path(appdata), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"mode": "local"}


def _save_local_key(appdata, key):
    if sys.platform == "win32":
        payload = b"DPAPI:" + base64.b64encode(C._dpapi(key, protect=True))
    else:
        payload = b"PLAIN:" + base64.b64encode(key)
    p = os.path.join(appdata, KEY_NAME)
    with open(p, "wb") as f:
        f.write(payload)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _load_local_key(appdata):
    p = os.path.join(appdata, KEY_NAME)
    if not os.path.exists(p):
        raise SharedError("מפתח המשרד לא נמצא במחשב הזה. התחבר מחדש למסד המשותף בהגדרות.")
    with open(p, "rb") as f:
        raw = f.read()
    if raw.startswith(b"DPAPI:"):
        return C._dpapi(base64.b64decode(raw[6:]), protect=False)
    if raw.startswith(b"PLAIN:"):
        return base64.b64decode(raw[6:])
    raise SharedError("קובץ מפתח המשרד לא מזוהה")


def resolve_root(path):
    """התיקייה המשותפת שמכילה את MarcusRedact-clients.

    משתמש שמצטרף למסד קיים בוחר לרוב את תיקיית המסד עצמה (MarcusRedact-clients, שבה
    office.json). בלי התיקון הזה read_office לא מוצא אותה, האפליקציה חושבת שזה מסד חדש,
    מבקשת סיסמה פעמיים, ויוצרת מסד ריק בתוך המסד הקיים."""
    root = (path or "").strip().strip('"').rstrip("\\/")
    if (root and os.path.basename(root).lower() == SUBDIR.lower()
            and os.path.isfile(os.path.join(root, "office.json"))
            and not os.path.isfile(os.path.join(data_dir(root), "office.json"))):
        return os.path.dirname(root)
    return (path or "").strip().strip('"')


def connect(appdata, root, passphrase):
    """מחבר את המחשב למסד משותף (או יוצר אותו). שומר מפתח מקומי ו-shared.json."""
    root = resolve_root(root)
    if not root:
        raise SharedError("לא נבחרה תיקייה משותפת")
    if not os.path.isdir(root):
        raise SharedError("התיקייה לא נמצאה או שאין אליה גישה מהמחשב הזה")
    created = read_office(root) is None
    key, office = unlock(root, passphrase)
    os.makedirs(appdata, exist_ok=True)
    _save_local_key(appdata, key)
    _write_json_atomic(_cfg_path(appdata), {"mode": "shared", "path": root,
                                            "key_id": office["key_id"]})
    reset_cache()
    return {"created": created}


def disconnect(appdata):
    """חוזר למסד המקומי. העותק המקומי של המסד המשותף נשאר מוצפן בדיסק עד החיבור הבא."""
    _write_json_atomic(_cfg_path(appdata), {"mode": "local"})
    try:
        os.remove(os.path.join(appdata, KEY_NAME))
    except OSError:
        pass
    reset_cache()


# ---------------------------------------------------------------- רשומה ומיזוג
def _new_rec(cid, now):
    return {"id": cid, "created": now, "updated": now, "deleted": 0, "card": {}, "field_ts": {},
            "keep": [], "history": [], "documents": [], "removed_docs": []}


def _tomb(rec):
    """לקוח שנמחק: נשאר רק סימן מחיקה, בלי תוכן."""
    return {"id": rec["id"], "created": rec.get("created", 0), "updated": rec.get("updated", 0),
            "deleted": rec["deleted"], "card": {}, "field_ts": {}, "keep": [], "history": [],
            "documents": [], "removed_docs": []}


def _key(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def _union(a, b, keyf=_key):
    out, seen = [], set()
    for x in list(a or []) + list(b or []):
        k = keyf(x)
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def merge_records(a, b):
    """מיזוג שתי גרסאות של אותו לקוח. a = מקומית (גוברת בתיקו)."""
    if a is None:
        return b
    if b is None:
        return a
    deleted = max(a.get("deleted") or 0, b.get("deleted") or 0)
    out = {"id": a["id"], "created": min(a.get("created") or 0, b.get("created") or 0) or
           (a.get("created") or b.get("created") or 0),
           "updated": max(a.get("updated") or 0, b.get("updated") or 0), "deleted": deleted}
    if deleted:
        return _tomb(out)
    card, ts = {}, {}
    fa, fb = a.get("field_ts") or {}, b.get("field_ts") or {}
    ca, cb = a.get("card") or {}, b.get("card") or {}
    for f in set(ca) | set(cb) | set(fa) | set(fb):
        if fb.get(f, 0) > fa.get(f, 0) or (f not in ca and f in cb):
            if f in cb:
                card[f] = cb[f]
            ts[f] = fb.get(f, 0)
        else:
            if f in ca:
                card[f] = ca[f]
            ts[f] = fa.get(f, 0)
    out["card"], out["field_ts"] = card, ts
    out["keep"] = _union(a.get("keep"), b.get("keep"))
    hist = _union(a.get("history"), b.get("history"))
    hist.sort(key=lambda h: h.get("time", 0))
    out["history"] = hist[-HISTORY_CAP:]
    removed = sorted(set(a.get("removed_docs") or []) | set(b.get("removed_docs") or []))
    out["removed_docs"] = removed
    rm = set(removed)
    out["documents"] = [d for d in _union(a.get("documents"), b.get("documents"),
                                          keyf=lambda d: d.get("rowid"))
                        if d.get("rowid") not in rm]
    return out


def _alive(rec):
    return rec is not None and not rec.get("deleted")


# ---------------------------------------------------------------- המסד המשותף
class SharedClientStore:
    shared = True

    def __init__(self, appdata, root, key, key_id):
        self.appdata = appdata
        self.root = root
        self.key_id = key_id
        self.dir = data_dir(root)
        self.cache = os.path.join(appdata, CACHE_NAME, key_id)
        self.db_path = None
        self._aead = AESGCM(key)
        self._hkey = hashlib.sha256(b"public-name:" + key).digest()
        self._lock = threading.RLock()
        self._recs, self._pub = {}, {}
        self._seen = {}           # שם קובץ משותף -> (mtime, size) שכבר מוזג
        self._seen_all = {}
        self._served = {}         # הכרטיס כפי שהוצג למשתמש (בסיס למיזוג בשמירה)
        self._last_pull = 0.0
        self.online = False
        self.error = ""
        for sub in ("clients", "public"):
            os.makedirs(os.path.join(self.cache, sub), exist_ok=True)
        self._pending = set(self._read_pending())
        self._load_cache()
        self._refresh(force=True)

    # --- הצפנה וקבצים ---
    def _enc(self, obj, aad):
        nonce = secrets.token_bytes(12)
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return _MAGIC + nonce + self._aead.encrypt(nonce, data, aad.encode())

    def _dec(self, blob, aad):
        if not blob.startswith(_MAGIC):
            raise ValueError("bad file")
        blob = blob[len(_MAGIC):]
        return json.loads(self._aead.decrypt(blob[:12], blob[12:], aad.encode()).decode("utf-8"))

    @staticmethod
    def _aad(kind, name):
        return f"{kind}:{name}"

    def _read_file(self, path, kind, name):
        with open(path, "rb") as f:
            return self._dec(f.read(), self._aad(kind, name))

    def _write_file(self, path, kind, name, obj):
        tmp = f"{path}.tmp-{secrets.token_hex(4)}"
        with open(tmp, "wb") as f:
            f.write(self._enc(obj, self._aad(kind, name)))
        os.replace(tmp, path)

    def _pending_path(self):
        return os.path.join(self.cache, "pending.json")

    def _read_pending(self):
        try:
            with open(self._pending_path(), "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def _save_pending(self):
        _write_json_atomic(self._pending_path(), sorted(self._pending))

    def _load_cache(self):
        for kind, table in (("clients", self._recs), ("public", self._pub)):
            d = os.path.join(self.cache, kind)
            for fn in os.listdir(d):
                if not fn.endswith(".mrc"):
                    continue
                name = fn[:-4]
                try:
                    table[name] = self._read_file(os.path.join(d, fn), kind, name)
                except Exception:
                    continue

    # --- נעילה בתיקייה המשותפת ---
    def _acquire(self, path):
        lock = path + ".lock"
        start = time.time()
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.environ.get('COMPUTERNAME', '')} {time.time()}".encode())
                os.close(fd)
                return lock
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(lock) > LOCK_STALE:
                        os.remove(lock)
                        continue
                except OSError:
                    pass
                if time.time() - start > LOCK_WAIT:
                    raise OSError("הקובץ נעול על ידי מחשב אחר")
                time.sleep(0.1)

    @staticmethod
    def _release(lock):
        try:
            os.remove(lock)
        except OSError:
            pass

    # --- סנכרון ---
    def _check_office(self):
        office = read_office(self.root)
        if office is None:
            raise OSError("office.json missing")
        if office.get("key_id") != self.key_id:
            self.error = ("סיסמת המשרד הוחלפה במחשב אחר. הזן את הסיסמה החדשה בהגדרות "
                          "(מסד לקוחות). עד אז עובדים מהעותק המקומי.")
            return False
        return True

    def _merge_in(self, kind, name, remote):
        table = self._recs if kind == "clients" else self._pub
        local = table.get(name)
        merged = merge_records(local, remote) if kind == "clients" else _merge_public(local, remote)
        if merged != local:
            table[name] = merged
            self._write_file(os.path.join(self.cache, kind, name + ".mrc"), kind, name, merged)
        return merged

    def _refresh(self, force=False):
        """מושך שינויים מהתיקייה המשותפת ודוחף שינויים מקומיים שממתינים."""
        with self._lock:
            now = time.time()
            if not force and now - self._last_pull < PULL_EVERY:
                return
            self._last_pull = now
            try:
                if not self._check_office():
                    self.online = False
                    return
                # תהליך אחר במחשב (האפליקציה / Claude) אולי הוסיף שינויים ממתינים
                self._pending |= set(self._read_pending())
                for kind in ("clients", "public"):
                    d = os.path.join(self.dir, kind)
                    os.makedirs(d, exist_ok=True)
                    names = set()
                    for fn in os.listdir(d):
                        if not fn.endswith(".mrc"):
                            continue
                        p = os.path.join(d, fn)
                        try:
                            st = os.stat(p)
                        except OSError:
                            continue
                        sig = (st.st_mtime, st.st_size)
                        if self._seen.get((kind, fn)) == sig:
                            continue
                        try:
                            remote = self._read_file(p, kind, fn[:-4])
                        except OSError:
                            continue
                        except Exception:
                            continue      # קובץ פגום או ממפתח אחר: מדלגים, לא מוחקים
                        names.add(fn[:-4])
                        if self._merge_in(kind, fn[:-4], remote) != remote:
                            self._pending.add(f"{kind}/{fn[:-4]}")   # במטמון יש משהו חדש יותר
                        self._seen[(kind, fn)] = sig
                    if not self._seen_all.get(kind):
                        # בפעם הראשונה: רשומות שקיימות רק במטמון המקומי עוד לא הגיעו לתיקייה
                        present = {n for (k, f) in self._seen if k == kind for n in [f[:-4]]} | names
                        table = self._recs if kind == "clients" else self._pub
                        self._pending |= {f"{kind}/{n}" for n in table if n not in present}
                        self._seen_all[kind] = True
                self.online = True
                self.error = ""
            except OSError:
                self.online = False
                return
            for item in sorted(self._pending):
                kind, name = item.split("/", 1)
                try:
                    self._push(kind, name)
                except OSError:
                    self.online = False
                    break

    def _push(self, kind, name):
        table = self._recs if kind == "clients" else self._pub
        path = os.path.join(self.dir, kind, name + ".mrc")
        lock = self._acquire(path)
        try:
            remote = None
            if os.path.exists(path):
                try:
                    remote = self._read_file(path, kind, name)
                except OSError:
                    raise
                except Exception:
                    remote = None
            merged = self._merge_in(kind, name, remote) if remote else table[name]
            self._write_file(path, kind, name, merged)
            st = os.stat(path)
            self._seen[(kind, name + ".mrc")] = (st.st_mtime, st.st_size)
        finally:
            self._release(lock)
        self._pending.discard(f"{kind}/{name}")
        self._save_pending()

    def _commit(self, kind, name, obj):
        """שמירה מקומית מיידית, ואז ניסיון דחיפה לתיקייה המשותפת."""
        table = self._recs if kind == "clients" else self._pub
        table[name] = obj
        self._write_file(os.path.join(self.cache, kind, name + ".mrc"), kind, name, obj)
        self._pending.add(f"{kind}/{name}")
        self._save_pending()
        if self.error:
            return
        try:
            self._push(kind, name)
            self.online = True
        except OSError:
            self.online = False

    def sync(self):
        self._refresh(force=True)
        return self.status()

    def status(self):
        with self._lock:
            return {"mode": "shared", "path": self.root, "online": self.online,
                    "pending": len(self._pending), "error": self.error,
                    "clients": sum(1 for r in self._recs.values() if _alive(r))}

    # --- ממשק זהה ל-ClientStore ---
    def _rec(self, client_id):
        rec = self._recs.get(client_id)
        return rec if _alive(rec) else None

    def save(self, card, client_id=None):
        card = C.normalize_card(card)
        if not card["full_name"]:
            raise ValueError("חסר שם הלקוח")
        with self._lock:
            self._refresh()
            now = time.time()
            if client_id:
                old = self._rec(client_id)
                if old is None:
                    raise KeyError(client_id)
                rec = json.loads(json.dumps(old))
            else:
                client_id = secrets.token_hex(8)
                rec = _new_rec(client_id, now)
            # בסיס = הכרטיס שהמשתמש ראה. שדה שלא שינה נשאר כמו שהוא עכשיו, גם אם מחשב
            # אחר עדכן אותו בינתיים; רק שדות שהמשתמש שינה בפועל נכתבים.
            base = (self._served.get(client_id) or C.normalize_card(rec["card"])) if rec["card"] else {}
            for f, v in card.items():
                if v != base.get(f) and rec["card"].get(f) != v:
                    rec["card"][f] = v
                    rec["field_ts"][f] = now
            rec["updated"] = now
            self._commit("clients", client_id, rec)
            self._served[client_id] = C.normalize_card(self._recs[client_id]["card"])
        return client_id

    def get(self, client_id):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            if not rec:
                return None
            card = C.normalize_card(rec["card"])
            self._served[client_id] = json.loads(json.dumps(card))
            return {"id": client_id, "card": card,
                    "created": rec["created"], "updated": rec["updated"]}

    def _cards(self):
        self._refresh()
        return [(cid, C.normalize_card(r["card"])) for cid, r in self._recs.items() if _alive(r)]

    def list(self):
        with self._lock:
            self._refresh()
            rows = sorted((r for r in self._recs.values() if _alive(r)),
                          key=lambda r: r["updated"], reverse=True)
            return [{"id": r["id"], "full_name": r["card"].get("full_name", ""),
                     "case_numbers": r["card"].get("case_numbers") or [],
                     "documents": len(r.get("documents") or []), "updated": r["updated"]}
                    for r in rows]

    def search(self, query):
        with self._lock:
            return C.search_cards(self._cards(), query)

    def find_match(self, card):
        with self._lock:
            return C.match_card(self._cards(), card)

    def delete(self, client_id):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            if not rec:
                return False
            now = time.time()
            tomb = _tomb(dict(rec, deleted=now, updated=now))
            self._commit("clients", client_id, tomb)
            return True

    def _update(self, client_id, fn):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            if not rec:
                return
            rec = json.loads(json.dumps(rec))
            if fn(rec) is False:
                return
            self._commit("clients", client_id, rec)

    def add_keep_rule(self, client_id, value, ctx):
        value = (value or "").strip()
        if not value:
            return
        rule = {"value": value, "ctx": sorted(set(ctx or []))}

        def fn(rec):
            if rule in rec["keep"]:
                return False
            rec["keep"].append(rule)
        self._update(client_id, fn)

    def keep_rules(self, client_id):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            return list(rec["keep"]) if rec else []

    def add_history(self, client_id, source, changes):
        entry = {"time": time.time(), "source": source or "", "changes": changes,
                 "pc": os.environ.get("COMPUTERNAME", "")}

        def fn(rec):
            rec["history"] = (rec["history"] + [entry])[-HISTORY_CAP:]
        self._update(client_id, fn)

    def history(self, client_id, limit=20):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            if not rec:
                return []
            return sorted(rec["history"], key=lambda h: h.get("time", 0), reverse=True)[:limit]

    # --- ערכים ציבוריים ---
    def _pub_name(self, value):
        return hmac.new(self._hkey, value.encode("utf-8"), hashlib.sha256).hexdigest()[:24]

    def add_public(self, value):
        value = (value or "").strip()
        if not value or value in self.public_values():
            return
        with self._lock:
            name = self._pub_name(value)
            old = self._pub.get(name) or {"value": value, "added": 0, "deleted": 0}
            self._commit("public", name, dict(old, value=value, added=time.time()))

    def public_values(self):
        with self._lock:
            self._refresh()
            return [p["value"] for p in self._pub.values() if _pub_alive(p)]

    def remove_public(self, value):
        with self._lock:
            self._refresh()
            name = self._pub_name((value or "").strip())
            old = self._pub.get(name)
            if old and _pub_alive(old):
                self._commit("public", name, dict(old, deleted=time.time()))

    # --- מסמכים ---
    def add_documents(self, client_id, paths, job_id=None):
        now = time.time()

        def fn(rec):
            for p in paths:
                rec["documents"].append({"rowid": secrets.randbelow(2 ** 52) + 1, "path": p,
                                         "job_id": job_id, "added": now})
        self._update(client_id, fn)

    def document_rows(self, client_id):
        with self._lock:
            self._refresh()
            rec = self._rec(client_id)
            docs = [dict(d) for d in (rec["documents"] if rec else [])]
        return sorted(docs, key=lambda d: d.get("added", 0), reverse=True)

    def documents(self, client_id):
        return [{k: v for k, v in d.items() if k != "rowid"} for d in self.document_rows(client_id)]

    def remove_document_rows(self, client_id, rowids):
        drop = set(int(r) for r in rowids)

        def fn(rec):
            rec["removed_docs"] = sorted(set(rec["removed_docs"]) | drop)
            rec["documents"] = [d for d in rec["documents"] if d.get("rowid") not in drop]
        self._update(client_id, fn)

    # --- החלפת סיסמת משרד ---
    def rekey(self, old_passphrase, new_passphrase):
        """מצפין מחדש את כל הקבצים המשותפים במפתח חדש (למשל כשעובד עוזב)."""
        if len(new_passphrase or "") < MIN_PASSPHRASE:
            raise SharedError(f"סיסמת המשרד צריכה להיות באורך {MIN_PASSPHRASE} תווים לפחות")
        with self._lock:
            unlock(self.root, old_passphrase)          # מוודא את הסיסמה הנוכחית
            self._refresh(force=True)
            if self._pending or not self.online:
                raise SharedError("יש שינויים שעוד לא סונכרנו או שהתיקייה המשותפת לא זמינה. נסה שוב.")
            key, office = _new_office(new_passphrase)
            new = SharedClientStore.__new__(SharedClientStore)
            new._aead = AESGCM(key)
            new._hkey = hashlib.sha256(b"public-name:" + key).digest()
            lock = self._acquire(os.path.join(self.dir, "office.json"))
            try:
                for kind, table in (("clients", self._recs), ("public", self._pub)):
                    d = os.path.join(self.dir, kind)
                    staged = []
                    for name, obj in table.items():
                        nn = new._pub_name(obj["value"]) if kind == "public" else name
                        tmp = os.path.join(d, f"{nn}.rekey")
                        with open(tmp, "wb") as f:
                            f.write(new._enc(obj, self._aad(kind, nn)))
                        staged.append((tmp, os.path.join(d, nn + ".mrc"), name, nn))
                    for tmp, final, old_name, nn in staged:
                        os.replace(tmp, final)
                        if old_name != nn:
                            try:
                                os.remove(os.path.join(d, old_name + ".mrc"))
                            except OSError:
                                pass
                _write_json_atomic(os.path.join(self.dir, "office.json"), office)
            finally:
                self._release(lock)
            _save_local_key(self.appdata, key)
            _write_json_atomic(_cfg_path(self.appdata), {"mode": "shared", "path": self.root,
                                                         "key_id": office["key_id"]})
            reset_cache()


def _pub_alive(p):
    return p is not None and (p.get("added") or 0) > (p.get("deleted") or 0)


def _merge_public(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return {"value": a.get("value") or b.get("value"),
            "added": max(a.get("added") or 0, b.get("added") or 0),
            "deleted": max(a.get("deleted") or 0, b.get("deleted") or 0)}


# ---------------------------------------------------------------- העברה מהמסד המקומי
def migrate(local, shared):
    """מעתיק את כל הכרטיסים מהמסד המקומי למשותף. בטוח להריץ שוב: לקוח קיים ממוזג."""
    created = merged = 0
    for row in local.list():
        cid = row["id"]
        rec_l = local.get(cid)
        card = C.normalize_card(rec_l["card"])
        target = cid if shared.get(cid) else shared.find_match(card)
        if target:
            cur = shared.get(target)["card"]
            new = dict(cur)
            for f, v in card.items():
                if isinstance(v, list):
                    new[f] = _union(cur.get(f), v)
                elif not cur.get(f):
                    new[f] = v
            shared.save(new, target)
            merged += 1
        else:
            with shared._lock:
                rec = _new_rec(cid, rec_l["created"])
                rec["card"] = card
                rec["field_ts"] = {f: rec_l["updated"] for f in card}
                rec["updated"] = rec_l["updated"]
                shared._commit("clients", cid, rec)
            target = cid
            created += 1
        for rule in local.keep_rules(cid):
            shared.add_keep_rule(target, rule.get("value"), rule.get("ctx"))
        hist = local.history(cid, limit=HISTORY_CAP)
        docs = local.documents(cid)

        def fn(rec, hist=hist, docs=docs):
            rec["history"] = _union(rec["history"], hist)
            rec["history"].sort(key=lambda h: h.get("time", 0))
            have = {(d.get("path"), d.get("job_id")) for d in rec["documents"]}
            for d in docs:
                if (d.get("path"), d.get("job_id")) not in have:
                    rec["documents"].append(dict(d, rowid=secrets.randbelow(2 ** 52) + 1))
        shared._update(target, fn)
    pub = 0
    for v in local.public_values():
        if v not in shared.public_values():
            shared.add_public(v)
            pub += 1
    return {"created": created, "merged": merged, "public": pub}


# ---------------------------------------------------------------- בחירת המסד
_CACHE = {"sig": None, "store": None}
_CACHE_LOCK = threading.Lock()


def reset_cache():
    with _CACHE_LOCK:
        _CACHE["sig"] = None
        _CACHE["store"] = None


def open_store(appdata):
    cfg = load_config(appdata)
    if cfg.get("mode") == "shared" and cfg.get("path"):
        key = _load_local_key(appdata)
        return SharedClientStore(appdata, cfg["path"], key, cfg.get("key_id") or "office")
    return C.ClientStore(appdata)


def get_store(appdata):
    """המסד הפעיל (מקומי או משותף). נפתח מחדש אם shared.json השתנה (למשל בתהליך אחר)."""
    try:
        sig = os.path.getmtime(_cfg_path(appdata))
    except OSError:
        sig = 0
    with _CACHE_LOCK:
        if _CACHE["store"] is None or _CACHE["sig"] != (appdata, sig):
            _CACHE["store"] = open_store(appdata)
            _CACHE["sig"] = (appdata, sig)
        return _CACHE["store"]


def status(appdata):
    cfg = load_config(appdata)
    if cfg.get("mode") != "shared":
        return {"mode": "local"}
    try:
        st = get_store(appdata)
        return st.status() if getattr(st, "shared", False) else {"mode": "local"}
    except SharedError as e:
        return {"mode": "shared", "path": cfg.get("path", ""), "online": False, "error": str(e)}
