# -*- coding: utf-8 -*-
"""
clients.py — כרטיסי לקוח מוצפנים ושיוך מסמכים ללקוח.

כרטיס לקוח מוזן פעם אחת ומשמש להשחרה של כל המסמכים של אותו לקוח.
האחסון: SQLite מקומי ב-%APPDATA%\\MarcusRedact\\clients.db. תוכן כל כרטיס (שם, ת"ז,
כתובת וכו') מוצפן ב-AES-256-GCM; בטבלה גלויים רק מזהה אקראי ותאריכים.
מפתח ההצפנה נשמר ב-clients.key, עטוף ב-Windows DPAPI (קשור למשתמש ה-Windows),
כך שהעתקת שני הקבצים למחשב או למשתמש אחר אינה מאפשרת לפתוח אותם.
מחוץ ל-Windows (בדיקות/פיתוח) המפתח נשמר כקובץ רגיל, עם אזהרה.

הכרטיס עצמו לעולם אינו נשלח לשרת מרוחק: ממנו נגזרים מונחים להשחרה מקומית
ולחיטוי הטקסט לפני שליחה.
"""

import base64
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# שדות הכרטיס. רשימות = כמה ערכים (שורה לכל ערך בממשק).
CARD_FIELDS = {
    "full_name": str,        # שם מלא כפי שמופיע בתעודה
    "aliases": list,         # כינויים וכתיבים נוספים ("שחרי", "אברהמי-כץ")
    "id_number": str,        # ת"ז / דרכון
    "birth_date": str,       # כפי שהוזן: 3.4.1979 / 03/04/1979 / 1979-04-03
    "addresses": list,
    "phones": list,
    "emails": list,
    "accounts": list,        # חשבון בנק / IBAN / כרטיס אשראי / רכב
    "family": list,          # [{"name": "הדס שקד", "relation": "אשתו"}]
    "case_numbers": list,    # לשיוך בלבד, לא להשחרה
    "notes": str,
    "folder": str,           # תיקיית הלקוח במחשב (לזיהוי אוטומטי), לא מושחר
}

_PREFIXES = "והבלמשכ"


# ---------- הצפנה ----------
def _dpapi(data, protect):
    """עטיפת DPAPI דרך ctypes (בלי תלות חיצונית). Windows בלבד."""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = BLOB()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out))
    if not ok:
        raise OSError("DPAPI נכשל: לא ניתן לפתוח את מפתח מאגר הלקוחות במשתמש הזה.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def _load_or_create_key(path):
    win = sys.platform == "win32"
    if os.path.exists(path):
        with open(path, "rb") as f:
            raw = f.read()
        if raw.startswith(b"DPAPI:"):
            return _dpapi(base64.b64decode(raw[6:]), protect=False)
        if raw.startswith(b"PLAIN:"):
            return base64.b64decode(raw[6:])
        raise ValueError("קובץ מפתח לא מזוהה")
    key = AESGCM.generate_key(bit_length=256)
    if win:
        payload = b"DPAPI:" + base64.b64encode(_dpapi(key, protect=True))
    else:
        payload = b"PLAIN:" + base64.b64encode(key)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(payload)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


class ClientStore:
    def __init__(self, base_dir):
        self.db_path = os.path.join(base_dir, "clients.db")
        self.key_path = os.path.join(base_dir, "clients.key")
        os.makedirs(base_dir, exist_ok=True)
        self._aead = AESGCM(_load_or_create_key(self.key_path))
        self._lock = threading.Lock()
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS clients ("
                      "id TEXT PRIMARY KEY, created REAL, updated REAL, blob BLOB)")
            c.execute("CREATE TABLE IF NOT EXISTS documents ("
                      "client_id TEXT, added REAL, blob BLOB)")

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _enc(self, obj, aad):
        nonce = secrets.token_bytes(12)
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return nonce + self._aead.encrypt(nonce, data, aad.encode())

    def _dec(self, blob, aad):
        return json.loads(self._aead.decrypt(blob[:12], blob[12:], aad.encode()).decode("utf-8"))

    # --- כרטיסים ---
    def save(self, card, client_id=None):
        card = normalize_card(card)
        if not card["full_name"]:
            raise ValueError("חסר שם הלקוח")
        now = time.time()
        with self._lock, self._conn() as c:
            if client_id:
                cur = c.execute("UPDATE clients SET updated=?, blob=? WHERE id=?",
                                (now, self._enc(card, client_id), client_id))
                if cur.rowcount == 0:
                    raise KeyError(client_id)
            else:
                client_id = secrets.token_hex(8)
                c.execute("INSERT INTO clients VALUES (?,?,?,?)",
                          (client_id, now, now, self._enc(card, client_id)))
        return client_id

    def get(self, client_id):
        with self._conn() as c:
            row = c.execute("SELECT blob, created, updated FROM clients WHERE id=?",
                            (client_id,)).fetchone()
        if not row:
            return None
        return {"id": client_id, "card": self._dec(row[0], client_id),
                "created": row[1], "updated": row[2]}

    def list(self):
        with self._conn() as c:
            rows = c.execute("SELECT id, blob, updated FROM clients ORDER BY updated DESC").fetchall()
            counts = dict(c.execute("SELECT client_id, COUNT(*) FROM documents GROUP BY client_id").fetchall())
        out = []
        for cid, blob, updated in rows:
            card = self._dec(blob, cid)
            out.append({"id": cid, "full_name": card["full_name"],
                        "case_numbers": card.get("case_numbers") or [],
                        "documents": counts.get(cid, 0), "updated": updated})
        return out

    def find_match(self, card):
        """לקוח קיים שתואם לכרטיס: אותה תיקייה, אותה ת"ז, או אותו שם מלא."""
        card = normalize_card(card)
        with self._conn() as c:
            rows = c.execute("SELECT id, blob FROM clients").fetchall()
        for key in ("folder", "id_number", "full_name"):
            want = card.get(key)
            if not want:
                continue
            for cid, blob in rows:
                if self._dec(blob, cid).get(key) == want:
                    return cid
        return None

    def delete(self, client_id):
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM documents WHERE client_id=?", (client_id,))
            n = c.execute("DELETE FROM clients WHERE id=?", (client_id,)).rowcount
        return n > 0

    # --- מסמכים ---
    def add_documents(self, client_id, paths, job_id=None):
        now = time.time()
        with self._lock, self._conn() as c:
            for p in paths:
                c.execute("INSERT INTO documents VALUES (?,?,?)",
                          (client_id, now, self._enc({"path": p, "job_id": job_id}, client_id)))

    def documents(self, client_id):
        with self._conn() as c:
            rows = c.execute("SELECT added, blob FROM documents WHERE client_id=? ORDER BY added DESC",
                             (client_id,)).fetchall()
        return [dict(self._dec(b, client_id), added=a) for a, b in rows]


# ---------- נרמול הכרטיס ----------
def _as_list(v):
    if v is None:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.splitlines() if x.strip()]
    return [x for x in v if x]


def normalize_card(card):
    card = card or {}
    out = {}
    for k, typ in CARD_FIELDS.items():
        v = card.get(k)
        if typ is str:
            out[k] = (v or "").strip() if isinstance(v, str) else ""
        elif k == "family":
            fam = []
            for m in v or []:
                if isinstance(m, str):
                    m = {"name": m}
                name = (m.get("name") or "").strip()
                if name:
                    fam.append({"name": name, "relation": (m.get("relation") or "").strip()})
            out[k] = fam
        else:
            out[k] = [x.strip() for x in _as_list(v) if isinstance(x, str) and x.strip()]
    return out


# ---------- גזירת מונחי השחרה ----------
def _digits(s):
    return re.sub(r"\D", "", s or "")


def id_variants(v):
    d = _digits(v)
    if len(d) < 5:
        return [v] if v else []
    out = {v.strip(), d}
    if len(d) <= 9:
        d9 = d.zfill(9)
        out |= {d9, d9.lstrip("0"), f"{d9[:8]}-{d9[8]}", f"{d9[:2]}-{d9[2:8]}-{d9[8]}"}
    return sorted(x for x in out if x)


def date_variants(v):
    m = re.match(r"^\s*(\d{1,4})[./\-](\d{1,2})[./\-](\d{1,4})\s*$", v or "")
    if not m:
        return [v.strip()] if v and v.strip() else []
    a, b, c = m.groups()
    if len(a) == 4:
        y, mo, d = a, b, c
    else:
        d, mo, y = a, b, c
    if len(y) == 2:
        y = ("19" if int(y) > 30 else "20") + y
    d, mo = int(d), int(mo)
    out = set()
    for dd in {str(d), f"{d:02d}"}:
        for mm in {str(mo), f"{mo:02d}"}:
            for sep in "./-":
                out.add(f"{dd}{sep}{mm}{sep}{y}")
                out.add(f"{dd}{sep}{mm}{sep}{y[2:]}")
    out.add(f"{y}-{mo:02d}-{d:02d}")
    return sorted(out)


def phone_variants(v):
    d = _digits(v)
    if d.startswith("972"):
        d = "0" + d[3:]
    if len(d) < 9:
        return [v.strip()] if v and v.strip() else []
    out = {v.strip(), d}
    if len(d) == 10:          # נייד 05X
        out |= {f"{d[:3]}-{d[3:]}", f"{d[:3]}-{d[3:6]}-{d[6:]}", f"+972-{d[1:3]}-{d[3:]}",
                f"+972{d[1:]}", f"972{d[1:]}"}
    elif len(d) == 9:         # קווי 0X
        out |= {f"{d[:2]}-{d[2:]}", f"+972-{d[1]}-{d[2:]}", f"+972{d[1:]}"}
    return sorted(out)


def _name_parts(name):
    return [p for p in re.split(r"[\s\-־]+", name) if len(p) >= 2]


def client_terms(card):
    """מונחים להשחרה מהכרטיס. מחזיר dict:
       certain   — רב-מיליים, מספרים, דוא"ל: מושחרים בכל מופע.
       ambiguous — שם פרטי / משפחה בודד: עשוי להיות גם מילה רגילה (שחר, גפן, אלון).
    כרגע שתי הקבוצות נכנסות לרשימת השמות (עדיף להסתיר יותר); בשלב הבא
    ambiguous יישלחו למודל להכרעה לפי ההקשר."""
    card = normalize_card(card)
    certain, ambiguous = set(), set()

    def add_name(n):
        n = n.strip()
        if not n:
            return
        parts = _name_parts(n)
        if len(parts) >= 2 or re.search(r"[\-־]", n):
            certain.add(n)
        for p in parts:
            ambiguous.add(p)
        if len(parts) == 1:
            ambiguous.add(n)

    add_name(card["full_name"])
    for a in card["aliases"]:
        add_name(a)
    for m in card["family"]:
        add_name(m["name"])
    if card["id_number"]:
        certain.update(id_variants(card["id_number"]))
    if card["birth_date"]:
        certain.update(date_variants(card["birth_date"]))
    for p in card["phones"]:
        certain.update(phone_variants(p))
    for e in card["emails"]:
        certain.add(e)
    for a in card["addresses"]:
        certain.add(a)
        # "הרימון 9, דירה 3, באר שבע, מיקוד 8400000" -> גם "הרימון 9" לבד
        first = a.split(",")[0].strip()
        if first != a and re.search(r"\d", first) and len(first.split()) >= 2:
            certain.add(first)
        m = re.search(r"מיקוד\s*(\d{5,7})", a)
        if m:
            certain.add(m.group(1))
    for a in card["accounts"]:
        certain.add(a)
        d = _digits(a)
        if len(d) >= 6 and d != a:
            certain.add(d)
    ambiguous -= certain
    return {"certain": sorted(certain, key=len, reverse=True),
            "ambiguous": sorted(ambiguous, key=len, reverse=True)}


def terms_text(card):
    t = client_terms(card)
    return "\n".join(t["certain"] + t["ambiguous"])


# ---------- ייבוא מכרטיס התיק (תיקיית הלקוח) ----------
CASE_CARD_NAME = "כרטיס התיק.md"
_FIELD_RE = re.compile(r"^\s*[-*]\s*([^:]{1,40}):\s*(.*)$")


def find_case_card(path, max_up=5):
    """מחפש את כרטיס התיק מנתיב של קובץ או תיקייה: בתיקייה עצמה, בתת-תיקייה שבשמה
    'ריכוז', ובתיקיות שמעליה (עד max_up רמות). מחזיר נתיב או None."""
    cur = os.path.abspath(path)
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    for _ in range(max_up + 1):
        direct = os.path.join(cur, CASE_CARD_NAME)
        if os.path.isfile(direct):
            return direct
        try:
            subs = sorted(os.listdir(cur))
        except OSError:
            subs = []
        for d in subs:
            if "ריכוז" in d and os.path.isdir(os.path.join(cur, d)):
                cand = os.path.join(cur, d, CASE_CARD_NAME)
                if os.path.isfile(cand):
                    return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def parse_case_card(text):
    """מחלץ מכרטיס התיק רק את פרטי הלקוח/ה ומספרי התיק.
    שדות של צדדים אחרים (עו"ד, סניף, שופטים, רופאים) לא נקראים בכלל.
    מבנה: '# <שם> - <מספר פנימי>', ובפרק '## פרטי התיק' שורות '- <תווית>: <ערך>'."""
    card = {"full_name": "", "id_number": "", "phones": [], "emails": [],
            "addresses": [], "case_numbers": []}
    section = ""
    header_name = ""
    for line in (text or "").splitlines():
        if line.startswith("# ") and not header_name:
            header_name = re.split(r"\s+[-–]\s+", line[2:].strip())[0].strip()
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if "פרטי התיק" not in section:
            continue
        m = _FIELD_RE.match(line)
        if not m:
            continue
        label, value = m.group(1).strip(), m.group(2).strip()
        if label in ("הלקוחה", "הלקוח"):
            name, _, rest = value.partition(",")
            card["full_name"] = name.strip()
            idm = re.search(r"\b(\d{5,9})\b", rest)
            if idm:
                card["id_number"] = idm.group(1)
        elif label.startswith("טלפון"):
            card["phones"] += [x.strip() for x in re.split(r"[;,/]", value) if re.search(r"\d{6}", re.sub(r"\D", "", x))]
        elif label in ("דואר אלקטרוני", 'דוא"ל', "מייל", "אימייל"):
            card["emails"] += re.findall(r"[\w.+-]+@[\w.-]+\.\w+", value)
        elif label == "כתובת":
            if value and "טרם" not in value:
                card["addresses"].append(value)
        elif label.startswith("מספר תיק"):
            num = re.sub(r"\(.*?\)", "", value).strip()
            if num and re.search(r"\d", num):
                card["case_numbers"].append(num)
    if not card["full_name"]:
        card["full_name"] = header_name
    return normalize_card(card)


def import_from_path(path):
    """מנתיב של מסמך/תיקייה: מאתר את כרטיס התיק ומחזיר (card, card_path) או (None, None)."""
    cp = find_case_card(path)
    if not cp:
        return None, None
    with open(cp, encoding="utf-8-sig") as f:
        card = parse_case_card(f.read())
    folder = os.path.dirname(os.path.dirname(cp)) if "ריכוז" in os.path.basename(os.path.dirname(cp)) \
        else os.path.dirname(cp)
    card["folder"] = folder
    return (card if card["full_name"] else None), cp
