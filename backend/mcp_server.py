# -*- coding: utf-8 -*-
"""
mcp_server.py — שרת MCP מקומי (stdio) לכרטיסי הלקוח של MarcusRedact.

Claude Desktop מפעיל אותו דרך התוסף (קובץ ה-mcpb), והוא קורא וכותב ישירות במסד
המוצפן שב-%APPDATA%\\MarcusRedact. אין מפתח API ואין רשת: התהליך רץ במחשב, תחת
המשתמש של Windows, וההצפנה נפתחת ב-DPAPI של אותו משתמש בדיוק כמו באפליקציה.

כך אפשר לבקש מ-Claude: "עדכן את כרטיס הלקוח של X מכרטיס התיק / מקלייר / מהמסמך
שצירפתי", ו-Claude קורא לכלים שכאן.

מימוש עצמאי של JSON-RPC 2.0 על stdio (שורה לכל הודעה), בלי תלויות חיצוניות.
"""

import json
import os
import sys
import time
import traceback

from . import clients as C

SERVER_NAME = "marcus-redact-clients"


def _app_version():
    for base in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        try:
            with open(os.path.join(base, "VERSION"), encoding="utf-8") as f:
                v = f.read().strip()
                if v:
                    return v
        except OSError:
            continue
    return "0.0.0"


SERVER_VERSION = _app_version()
DEFAULT_PROTOCOL = "2025-06-18"


def _appdata():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "MarcusRedact")


_STORE = None


def store():
    global _STORE
    if _STORE is None:
        _STORE = C.ClientStore(os.environ.get("MARCUS_REDACT_DATA") or _appdata())
    return _STORE


# ---------------------------------------------------------------- תיאור השדות
FIELD_DOC = (
    "שדות הכרטיס. טקסט: full_name (שם מלא), id_number (ת\"ז/דרכון), birth_date, notes, "
    "folder (תיקיית הלקוח במחשב). רשימות: aliases (כינויים וכתיבים), addresses, phones, "
    "emails, accounts (בנק/אשראי/רכב), employers (מעסיקים), other_ids (דרכון, מספר חבר "
    "בקופה, מספר עובד וכו'), places (מקום שמזהה את הלקוח), case_numbers (מספרי תיק, "
    "לשיוך בלבד ולא מושחרים), family (בני משפחה: [{name, relation, id_number, phones}]). "
    "רק פרטים של הלקוח ובני משפחתו. לא פרטים של גופים ציבוריים, עורכי דין, רופאים או שופטים."
)

_LIST_PROPS = {k: {"type": "array", "items": {"type": "string"}}
               for k in C.LIST_FIELDS if k != "family"}
_LIST_PROPS["family"] = {
    "type": "array",
    "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "relation": {"type": "string", "description": "אשתו, בנו, בתו, אמו..."},
        "id_number": {"type": "string"}, "phones": {"type": "array", "items": {"type": "string"}}},
        "required": ["name"]},
}
_SCALAR_PROPS = {k: {"type": "string"} for k in C.SCALAR_FIELDS}
_CARD_SCHEMA = {"type": "object", "properties": {**_SCALAR_PROPS, **_LIST_PROPS},
                "description": FIELD_DOC}

TOOLS = [
    {
        "name": "list_clients",
        "description": "מחפש כרטיסי לקוח לפי שם, כינוי, ת\"ז, מספר תיק או נתיב תיקייה. "
                       "בלי query מחזיר את כל הלקוחות. השתמש בו כדי למצוא client_id.",
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_client",
        "description": "מחזיר את כרטיס הלקוח המלא ויומן השינויים האחרונים.",
        "inputSchema": {"type": "object", "properties": {"client_id": {"type": "string"}},
                        "required": ["client_id"]},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "create_client",
        "description": "יוצר כרטיס לקוח חדש. אם כבר קיים לקוח עם אותה ת\"ז, שם או תיקייה, "
                       "לא נוצר כפיל: מוחזר הלקוח הקיים, ויש לעדכן אותו עם update_client. "
                       + FIELD_DOC,
        "inputSchema": {"type": "object", "properties": {
            "card": _CARD_SCHEMA,
            "source": {"type": "string", "description": "מאיפה הגיעו הפרטים (קלייר, כרטיס התיק, שם המסמך)"}},
            "required": ["card"]},
    },
    {
        "name": "update_client",
        "description": "מעדכן כרטיס קיים בלי לדרוס את השאר: set מחליף שדות טקסט, add מוסיף "
                       "לרשימות (בלי כפילויות; בן משפחה קיים לפי שם מתעדכן), remove מסיר. "
                       "מחזיר בדיוק מה השתנה. לפני עדכון ממסמך או מקלייר, הצג למשתמש את "
                       "הפרטים שחילצת. " + FIELD_DOC,
        "inputSchema": {"type": "object", "properties": {
            "client_id": {"type": "string"},
            "set": {"type": "object", "properties": _SCALAR_PROPS},
            "add": {"type": "object", "properties": _LIST_PROPS},
            "remove": {"type": "object", "properties": _LIST_PROPS},
            "source": {"type": "string", "description": "מאיפה הגיעו הפרטים"}},
            "required": ["client_id"]},
    },
    {
        "name": "import_case_card",
        "description": "קורא את 'כרטיס התיק.md' מתיקיית הלקוח (או מנתיב של מסמך בתוכה; מחפש גם "
                       "בתת-תיקיית 'ריכוז' ובתיקיות שמעל). בלי apply מחזיר טיוטה והלקוח התואם. "
                       "עם apply=true מוסיף לכרטיס התואם (או יוצר חדש) ומחזיר מה השתנה.",
        "inputSchema": {"type": "object", "properties": {
            "path": {"type": "string"},
            "client_id": {"type": "string", "description": "לקוח לעדכן; אם חסר, מאותר לפי תיקייה/ת\"ז/שם"},
            "apply": {"type": "boolean"}},
            "required": ["path"]},
    },
]


# ---------------------------------------------------------------- מימוש הכלים
def _summary(card):
    keep = {k: v for k, v in card.items() if v}
    return keep


def t_list_clients(args):
    return {"clients": store().search(args.get("query") or "")}


def t_get_client(args):
    rec = store().get(args["client_id"])
    if not rec:
        raise KeyError("הלקוח לא נמצא")
    hist = store().history(args["client_id"], limit=10)
    return {"id": rec["id"], "card": _summary(rec["card"]),
            "documents": len(store().documents(rec["id"])),
            "history": [{"time": time.strftime("%d.%m.%Y %H:%M", time.localtime(h["time"])),
                         "source": h["source"], "changes": h["changes"]} for h in hist]}


def t_create_client(args):
    card = C.card_from_fields(args.get("card"))
    if not card["full_name"]:
        raise ValueError("חסר שם הלקוח (full_name)")
    existing = store().find_match(card)
    if existing:
        return {"created": False, "client_id": existing,
                "message": "כבר קיים לקוח תואם. עדכן אותו עם update_client.",
                "existing": _summary(store().get(existing)["card"])}
    cid = store().save(card)
    store().add_history(cid, args.get("source") or "Claude",
                        [{"field": "*", "op": "create", "value": card["full_name"]}])
    return {"created": True, "client_id": cid, "card": _summary(card)}


def t_update_client(args):
    new, changes = C.update_client(store(), args["client_id"], args.get("set"), args.get("add"),
                                   args.get("remove"), source=args.get("source") or "Claude")
    return {"client_id": args["client_id"], "changed": len(changes), "changes": changes,
            "card": _summary(new)}


def t_import_case_card(args):
    card, src = C.import_from_path(args["path"])
    if not card:
        return {"found": False, "message": "לא נמצא 'כרטיס התיק.md' בנתיב או מעליו."}
    cid = args.get("client_id") or store().find_match(card)
    out = {"found": True, "source": src, "draft": _summary(card), "client_id": cid}
    if not args.get("apply"):
        return out
    if not cid:
        cid = store().save(card)
        store().add_history(cid, "כרטיס התיק", [{"field": "*", "op": "create", "value": card["full_name"]}])
        out.update(client_id=cid, created=True, changes=[])
        return out
    add = {k: card[k] for k in C.LIST_FIELDS if card.get(k)}
    rec = store().get(cid)
    if not rec:
        raise KeyError("הלקוח לא נמצא")
    set_fields = {k: card[k] for k in C.SCALAR_FIELDS if card.get(k) and not rec["card"].get(k)}
    _, changes = C.update_client(store(), cid, set_fields, add, None, source="כרטיס התיק")
    out.update(created=False, changes=changes)
    return out


HANDLERS = {
    "list_clients": t_list_clients,
    "get_client": t_get_client,
    "create_client": t_create_client,
    "update_client": t_update_client,
    "import_case_card": t_import_case_card,
}


# ---------------------------------------------------------------- JSON-RPC
def handle(msg):
    """מחזיר תשובה (dict) או None להודעות notification."""
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if mid is None:
        return None  # notifications/initialized וכו'
    try:
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                      "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                      "instructions": "כרטיסי לקוח של MarcusRedact (מקומי, מוצפן). "
                                      "מצא לקוח עם list_clients, ואז עדכן עם update_client."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            name = params.get("name")
            fn = HANDLERS.get(name)
            if not fn:
                return _err(mid, -32602, f"כלי לא מוכר: {name}")
            try:
                data = fn(params.get("arguments") or {})
                result = {"content": [{"type": "text",
                                       "text": json.dumps(data, ensure_ascii=False, indent=1)}],
                          "structuredContent": data}
            except (KeyError, ValueError) as e:
                msg_txt = e.args[0] if e.args else str(e)
                result = {"content": [{"type": "text", "text": f"שגיאה: {msg_txt}"}], "isError": True}
        elif method in ("resources/list", "prompts/list"):
            result = {method.split("/")[0]: []}
        else:
            return _err(mid, -32601, f"method not found: {method}")
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(file=sys.stderr)
        return _err(mid, -32603, str(e))


def _err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _std_streams():
    """ב-exe ארוז בלי קונסולה sys.stdin/stdout עשויים להיות None גם כשיש pipe;
    פותחים את ה-handles של Windows ישירות."""
    inp, out = sys.stdin, sys.stdout
    if (inp is None or out is None) and os.name == "nt":
        import ctypes
        import msvcrt
        k32 = ctypes.windll.kernel32
        if inp is None:
            inp = os.fdopen(msvcrt.open_osfhandle(k32.GetStdHandle(-10), os.O_RDONLY), "rb", 0)
        if out is None:
            out = os.fdopen(msvcrt.open_osfhandle(k32.GetStdHandle(-11), 0), "wb", 0)
    inb = getattr(inp, "buffer", inp)
    outb = getattr(out, "buffer", out)
    return inb, outb


def serve():
    inb, outb = _std_streams()
    while True:
        line = inb.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except ValueError:
            resp = _err(None, -32700, "parse error")
        else:
            if isinstance(msg, list):
                resp = [r for r in (handle(m) for m in msg) if r]
                resp = resp or None
            else:
                resp = handle(msg)
        if resp is not None:
            outb.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
            outb.flush()


if __name__ == "__main__":
    serve()
