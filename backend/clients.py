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
    "family": list,          # [{"name": "הדס שקד", "relation": "אשתו", "id_number": "", "phones": []}]
    "employers": list,       # מעסיק / חברה שמזהים את הלקוח
    "other_ids": list,       # דרכון, מספר חבר בקופה, מספר עובד, מספר רישוי וכו'
    "places": list,          # מקום עבודה/לימודים/יישוב קטן שמזהה את הלקוח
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
    shared = False

    def status(self):
        return {"mode": "local"}

    def sync(self):
        return self.status()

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
            # זיכרון תיקונים: kind=keep (ללקוח) / public (טלפון/דוא"ל ציבורי, לכל הלקוחות)
            c.execute("CREATE TABLE IF NOT EXISTS learned ("
                      "client_id TEXT, kind TEXT, added REAL, blob BLOB)")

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

    # --- זיכרון תיקונים ---
    _PUBLIC_AAD = "public"

    def add_keep_rule(self, client_id, value, ctx):
        """המשתמש ביטל השחרה של value בהקשר ctx — בפעם הבאה זו תהיה הצעה בלבד."""
        value = (value or "").strip()
        if not value:
            return
        rule = {"value": value, "ctx": sorted(set(ctx or []))}
        if rule in self.keep_rules(client_id):
            return
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO learned VALUES (?,?,?,?)",
                      (client_id, "keep", time.time(), self._enc(rule, client_id)))

    def keep_rules(self, client_id):
        with self._conn() as c:
            rows = c.execute("SELECT blob FROM learned WHERE client_id=? AND kind='keep'",
                             (client_id,)).fetchall()
        return [self._dec(b, client_id) for (b,) in rows]

    def add_public(self, value):
        """טלפון/דוא"ל שהמשתמש קבע שאינו של לקוח (מוקד, בית חולים) — לא יושחר בשום תיק."""
        value = (value or "").strip()
        if not value or value in self.public_values():
            return
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO learned VALUES (?,?,?,?)",
                      ("", "public", time.time(), self._enc({"value": value}, self._PUBLIC_AAD)))

    def public_values(self):
        with self._conn() as c:
            rows = c.execute("SELECT blob FROM learned WHERE kind='public'").fetchall()
        return [self._dec(b, self._PUBLIC_AAD)["value"] for (b,) in rows]

    def remove_public(self, value):
        with self._conn() as c:
            rows = c.execute("SELECT rowid, blob FROM learned WHERE kind='public'").fetchall()
        with self._lock, self._conn() as c:
            for rid, b in rows:
                if self._dec(b, self._PUBLIC_AAD)["value"] == value:
                    c.execute("DELETE FROM learned WHERE rowid=?", (rid,))

    # --- יומן שינויים בכרטיס ---
    def add_history(self, client_id, source, changes):
        entry = {"time": time.time(), "source": source or "", "changes": changes}
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO learned VALUES (?,?,?,?)",
                      (client_id, "history", entry["time"], self._enc(entry, client_id)))

    def history(self, client_id, limit=20):
        with self._conn() as c:
            rows = c.execute("SELECT blob FROM learned WHERE client_id=? AND kind='history' "
                             "ORDER BY added DESC LIMIT ?", (client_id, limit)).fetchall()
        return [self._dec(b, client_id) for (b,) in rows]

    def _cards(self):
        with self._conn() as c:
            rows = c.execute("SELECT id, blob FROM clients").fetchall()
        return [(cid, self._dec(blob, cid)) for cid, blob in rows]

    def search(self, query):
        """חיפוש לקוח לפי שם, כינוי, ת"ז, מספר תיק או תיקייה (התאמה חלקית)."""
        return search_cards(self._cards(), query)

    def find_match(self, card):
        """לקוח קיים שתואם לכרטיס: אותה תיקייה, אותה ת"ז, או אותו שם מלא."""
        return match_card(self._cards(), card)

    def delete(self, client_id):
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM documents WHERE client_id=?", (client_id,))
            c.execute("DELETE FROM learned WHERE client_id=?", (client_id,))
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

    def document_rows(self, client_id):
        """כמו documents(), עם rowid (לצורך מחיקה)."""
        with self._conn() as c:
            rows = c.execute("SELECT rowid, added, blob FROM documents WHERE client_id=? "
                             "ORDER BY added DESC", (client_id,)).fetchall()
        return [dict(self._dec(b, client_id), added=a, rowid=r) for r, a, b in rows]

    def remove_document_rows(self, client_id, rowids):
        with self._lock, self._conn() as c:
            for r in rowids:
                c.execute("DELETE FROM documents WHERE client_id=? AND rowid=?", (client_id, r))


# ---------- חיפוש (משותף למסד המקומי ולמשותף) ----------
def search_cards(pairs, query):
    """pairs = [(client_id, card)]. התאמה חלקית לשם, כינוי, תיקייה, ת"ז או מספר תיק."""
    q = (query or "").strip()
    qd = _digits(q)
    out = []
    for cid, card in pairs:
        hay = [card.get("full_name", ""), card.get("folder", "")] + \
              list(card.get("aliases") or []) + list(card.get("case_numbers") or [])
        hit = any(q and q in h for h in hay)
        if not hit and len(qd) >= 5:
            hit = qd in _digits(card.get("id_number", "")) or \
                any(qd in _digits(x) for x in card.get("case_numbers") or [])
        if hit or not q:
            out.append({"id": cid, "full_name": card["full_name"],
                        "id_number": card.get("id_number", ""),
                        "case_numbers": card.get("case_numbers") or [],
                        "folder": card.get("folder", "")})
    return out


def match_card(pairs, card):
    card = normalize_card(card)
    for key in ("folder", "id_number", "full_name"):
        want = card.get(key)
        if not want:
            continue
        for cid, c in pairs:
            if c.get(key) == want:
                return cid
    return None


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
                    fam.append({"name": name, "relation": (m.get("relation") or "").strip(),
                                "id_number": (m.get("id_number") or "").strip(),
                                "phones": [x.strip() for x in _as_list(m.get("phones"))
                                           if isinstance(x, str) and x.strip()]})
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


def _relation_tag(rel):
    rel = re.sub(r"[^א-ת ]", "", rel or "").strip()
    return f"[שם {rel}]" if rel else "[שם בן משפחה]"


def card_entries(card):
    """כל מה שנגזר מהכרטיס, עם קטגוריה ותגית חיטוי:
       {"text", "category", "tag", "certain"}.
    certain=True  — רב-מילי / מספר / דוא"ל: מושחר בכל מופע, ומוחלף בתגית לפני שליחה.
    certain=False — שם פרטי או משפחה בודד (שחר, גפן, אלון): עשוי להיות מילה רגילה,
                    ולכן המודל מכריע לפי ההקשר בכל מופע (או, בלי מודל, מושחר בכל מקום)."""
    card = normalize_card(card)
    out = {}

    def put(text, category, tag, certain):
        text = (text or "").strip()
        if len(text) < 2:
            return
        prev = out.get(text)
        if prev and prev["certain"] and not certain:
            return
        out[text] = {"text": text, "category": category, "tag": tag, "certain": certain}

    def add_name(n, tag):
        n = n.strip()
        if not n:
            return
        parts = _name_parts(n)
        if len(parts) >= 2 or re.search(r"[\-־]", n):
            put(n, "NAME", tag, True)
        for part in parts:
            put(part, "NAME", None, False)
        if len(parts) == 1:
            put(n, "NAME", None, False)

    add_name(card["full_name"], "[שם הלקוח]")
    for a in card["aliases"]:
        add_name(a, "[שם הלקוח]")
    for m in card["family"]:
        add_name(m["name"], _relation_tag(m.get("relation")))
        if m.get("id_number"):
            for v in id_variants(m["id_number"]):
                put(v, "ISRAELI_ID", '[ת"ז בן משפחה]', True)
        for ph in m.get("phones") or []:
            for v in phone_variants(ph):
                put(v, "PHONE", "[טלפון בן משפחה]", True)
    for e in card.get("employers") or []:
        put(e, "EMPLOYER", "[מעסיק הלקוח]", True)
    for o in card.get("other_ids") or []:
        put(o, "ID", "[מזהה הלקוח]", True)
        d = _digits(o)
        if len(d) >= 5 and d != o:
            put(d, "ID", "[מזהה הלקוח]", True)
    for pl in card.get("places") or []:
        put(pl, "PLACE", "[מקום הקשור ללקוח]", True)
    if card["id_number"]:
        for v in id_variants(card["id_number"]):
            put(v, "ISRAELI_ID", '[ת"ז הלקוח]', True)
    if card["birth_date"]:
        for v in date_variants(card["birth_date"]):
            put(v, "DATE", "[תאריך לידה]", True)
    for ph in card["phones"]:
        for v in phone_variants(ph):
            put(v, "PHONE", "[טלפון הלקוח]", True)
    for e in card["emails"]:
        put(e, "EMAIL", '[דוא"ל הלקוח]', True)
    for a in card["addresses"]:
        put(a, "ADDRESS", "[כתובת הלקוח]", True)
        # "הרימון 9, דירה 3, באר שבע, מיקוד 8400000" -> גם "הרימון 9" לבד
        first = a.split(",")[0].strip()
        if first != a and re.search(r"\d", first) and len(first.split()) >= 2:
            put(first, "ADDRESS", "[כתובת הלקוח]", True)
        m = re.search(r"מיקוד\s*(\d{5,7})", a)
        if m:
            put(m.group(1), "ADDRESS", "[כתובת הלקוח]", True)
    for a in card["accounts"]:
        put(a, "ACCOUNT", "[חשבון הלקוח]", True)
        d = _digits(a)
        if len(d) >= 6 and d != a:
            put(d, "ACCOUNT", "[חשבון הלקוח]", True)
    return sorted(out.values(), key=lambda e: -len(e["text"]))


def client_terms(card):
    """תאימות: {"certain": [...], "ambiguous": [...]} — הטקסטים בלבד."""
    ents = card_entries(card)
    return {"certain": [e["text"] for e in ents if e["certain"]],
            "ambiguous": [e["text"] for e in ents if not e["certain"]]}


def engine_payload(card, keep_rules=None):
    """client.json למנוע ההשחרה (נשאר מקומי, בתיקיית המשימה)."""
    return {"entries": card_entries(card), "keep_rules": keep_rules or []}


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


def learn_from_review(store, client_id, boxes, excluded_ids):
    """לומד מההחלטות בחלון האישור. boxes: המלבנים שהוצגו (עם id, status, category, value, ctx).
    - מלבן שהמערכת סימנה והמשתמש ביטל: טלפון/דוא"ל -> רשימה ציבורית; אחר -> כלל "לא להשחיר
      בהקשר הזה" ללקוח.
    - הצעה (טלפון/דוא"ל שלא בכרטיס) שהמשתמש סימן -> נוסף לכרטיס הלקוח.
    מחזיר ספירה של מה שנלמד."""
    excluded = set(excluded_ids or [])
    learned = {"public": 0, "keep": 0, "card": 0}
    card_add = {"phones": [], "emails": []}
    for b in boxes or []:
        if b.get("manual"):
            continue
        cat, val, st = b.get("category", ""), (b.get("value") or "").strip(), b.get("status")
        if not val:
            continue
        if b["id"] in excluded and st != "suggested":
            if cat in ("PHONE", "FAX", "EMAIL", "WEBSITE"):
                store.add_public(val)
                learned["public"] += 1
            elif client_id:
                store.add_keep_rule(client_id, val, b.get("ctx"))
                learned["keep"] += 1
        elif b["id"] not in excluded and st == "suggested" and client_id:
            if cat in ("PHONE", "FAX"):
                card_add["phones"].append(val)
            elif cat == "EMAIL":
                card_add["emails"].append(val)
    if client_id and (card_add["phones"] or card_add["emails"]):
        rec = store.get(client_id)
        if rec:
            card = rec["card"]
            for k, vals in card_add.items():
                for v in vals:
                    if v not in card[k]:
                        card[k].append(v)
                        learned["card"] += 1
            store.save(card, client_id)
    return learned


def add_alias(store, client_id, term):
    """מונח שהמשתמש הוסיף ידנית בסקירה נשמר בכרטיס, כדי שלא יצטרך להוסיף אותו שוב."""
    rec = store.get(client_id) if client_id else None
    term = (term or "").strip()
    if not rec or not term:
        return False
    card = rec["card"]
    if term in card["aliases"] or term == card["full_name"]:
        return False
    card["aliases"].append(term)
    store.save(card, client_id)
    return True


_CATEGORY_FIELD = {
    "NAME": "aliases", "ADDRESS": "addresses", "PHONE": "phones", "FAX": "phones",
    "EMAIL": "emails", "ACCOUNT": "accounts", "IBAN": "accounts", "CREDIT_CARD": "accounts",
    "CAR_PLATE": "accounts", "ISRAELI_ID": "other_ids", "ID": "other_ids",
    "EMPLOYER": "employers", "PLACE": "places",
}


def case_term_field(value, category=""):
    """לאיזה שדה בכרטיס נכנס פרט שסומן בסקירה כ"להשחיר בכל התיק"."""
    field = _CATEGORY_FIELD.get((category or "").upper())
    if field:
        return field
    v = (value or "").strip()
    if "@" in v:
        return "emails"
    # יש בו מספר של 4 ספרות ומעלה (מספר עובד, רישוי, פוליסה) — מזהה; אחרת שם/כינוי
    return "other_ids" if len(_digits(v)) >= 4 else "aliases"


def add_case_term(store, client_id, value, category=""):
    """פרט שהמשתמש סימן בסקירה ובחר "השחר בכל מסמכי התיק": נשמר בשדה המתאים בכרטיס,
    וכך מושחר בכל מסמך של הלקוח מעכשיו. מחזיר את שם השדה, או None אם כבר קיים/אין לקוח."""
    rec = store.get(client_id) if client_id else None
    value = re.sub(r"\s+", " ", (value or "")).strip()
    if not rec or len(value) < 2:
        return None
    card = rec["card"]
    field = case_term_field(value, category)
    if value == card.get("full_name") or value in (card.get(field) or []) or \
            any(e["text"] == value for e in card_entries(card)):
        return None
    card[field] = list(card.get(field) or []) + [value]
    store.save(card, client_id)
    store.add_history(client_id, "סקירה: השחר בכל מסמכי התיק", [{"field": field, "op": "add", "value": value}])
    return field


# ---------- עדכון חלקי של כרטיס (מ-Claude, מכרטיס התיק, ממסמך) ----------
SCALAR_FIELDS = [k for k, t in CARD_FIELDS.items() if t is str]
LIST_FIELDS = [k for k, t in CARD_FIELDS.items() if t is list]


def _norm_val(v):
    if isinstance(v, dict):
        return re.sub(r"\s+", " ", (v.get("name") or "")).strip()
    s = re.sub(r"\s+", " ", str(v)).strip()
    d = _digits(s)
    # טלפון/ת"ז/חשבון: השוואה לפי הספרות בלבד (052-555 == 052555)
    return d if len(d) >= 6 and len(d) >= len(re.sub(r"\W", "", s)) - 2 else s


def merge_card(card, set_fields=None, add=None, remove=None):
    """מחיל שינויים על כרטיס ומחזיר (new_card, changes).
    set_fields: {שדה טקסט: ערך} — מחליף (ערך ריק מוחק).
    add:        {שדה רשימה: [ערכים]} — מוסיף בלי כפילויות. family: [{name, relation, ...}];
                בן משפחה שכבר קיים (לפי שם) מתעדכן בפרטים החדשים.
    remove:     {שדה רשימה: [ערכים]} — מסיר (ב-family לפי שם).
    changes: רשימת {"field", "op", "value"} — מה השתנה בפועל."""
    new = normalize_card(json.loads(json.dumps(card or {})))
    changes = []
    for k, v in (set_fields or {}).items():
        if k not in SCALAR_FIELDS:
            raise ValueError(f"שדה לא מוכר או שאינו שדה טקסט: {k}")
        v = (v or "").strip() if isinstance(v, str) else ""
        if new[k] != v:
            changes.append({"field": k, "op": "set", "value": v, "old": new[k]})
            new[k] = v
    for k, vals in (add or {}).items():
        if k not in LIST_FIELDS:
            raise ValueError(f"שדה לא מוכר או שאינו רשימה: {k}")
        vals = normalize_card({k: _as_list(vals) if not isinstance(vals, list) else vals})[k]
        for v in vals:
            if k == "family":
                cur = next((m for m in new[k] if _norm_val(m) == _norm_val(v)), None)
                if cur is None:
                    new[k].append(v)
                    changes.append({"field": k, "op": "add", "value": v})
                    continue
                for fk in ("relation", "id_number"):
                    if v.get(fk) and cur.get(fk) != v[fk]:
                        cur[fk] = v[fk]
                        changes.append({"field": f"family.{fk}", "op": "set", "value": v[fk],
                                        "member": cur["name"]})
                for ph in v.get("phones") or []:
                    if _norm_val(ph) not in {_norm_val(x) for x in cur["phones"]}:
                        cur["phones"].append(ph)
                        changes.append({"field": "family.phones", "op": "add", "value": ph,
                                        "member": cur["name"]})
            elif _norm_val(v) not in {_norm_val(x) for x in new[k]}:
                new[k].append(v)
                changes.append({"field": k, "op": "add", "value": v})
    for k, vals in (remove or {}).items():
        if k not in LIST_FIELDS:
            raise ValueError(f"שדה לא מוכר או שאינו רשימה: {k}")
        drop = {_norm_val(v) for v in (vals if isinstance(vals, list) else _as_list(vals))}
        keep = []
        for x in new[k]:
            if _norm_val(x) in drop:
                changes.append({"field": k, "op": "remove", "value": x})
            else:
                keep.append(x)
        new[k] = keep
    return normalize_card(new), changes


def card_from_fields(fields):
    """כרטיס מלא מתוך dict חלקי (למשל מה שמודל חילץ ממסמך)."""
    return normalize_card(fields or {})


def update_client(store, client_id, set_fields=None, add=None, remove=None, source=""):
    """עדכון חלקי ושמירה, כולל רישום ביומן השינויים של הלקוח."""
    rec = store.get(client_id)
    if not rec:
        raise KeyError(client_id)
    new, changes = merge_card(rec["card"], set_fields, add, remove)
    if changes:
        if not new["full_name"]:
            raise ValueError("אי אפשר למחוק את שם הלקוח")
        store.save(new, client_id)
        store.add_history(client_id, source, changes)
    return new, changes
