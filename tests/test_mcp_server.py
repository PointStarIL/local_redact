# -*- coding: utf-8 -*-
r"""שרת ה-MCP של כרטיסי הלקוח: כלים, עדכון חלקי בלי דריסה, יומן שינויים, ייבוא מכרטיס התיק,
והפעלה מקצה לקצה דרך תוסף ה-mcpb (node) כשהוא זמין.

הרצה:  .venv\Scripts\python.exe tests\test_mcp_server.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP

from backend import clients as cl  # noqa: E402
from backend import mcp_server as ms  # noqa: E402


def call(name, args, mid=[0]):
    mid[0] += 1
    r = ms.handle({"jsonrpc": "2.0", "id": mid[0], "method": "tools/call",
                   "params": {"name": name, "arguments": args}})
    res = r["result"]
    assert not res.get("isError"), res
    return res["structuredContent"]


def test_protocol():
    r = ms.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18"}})
    assert r["result"]["serverInfo"]["name"] == "marcus-redact-clients"
    assert ms.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = [t["name"] for t in ms.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert set(names) == {"list_clients", "get_client", "create_client", "update_client", "import_case_card"}
    bad = ms.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                     "params": {"name": "get_client", "arguments": {"client_id": "nope"}}})
    assert bad["result"]["isError"]


def test_create_update_history():
    r = call("create_client", {"card": {"full_name": "אור כהן", "id_number": "246813570",
                                        "phones": ["052-5553904"]}, "source": "קלייר"})
    assert r["created"]
    cid = r["client_id"]
    # כפיל לפי ת"ז -> לא נוצר לקוח שני
    again = call("create_client", {"card": {"full_name": "אור  כהן", "id_number": "246813570"}})
    assert not again["created"] and again["client_id"] == cid

    u = call("update_client", {
        "client_id": cid, "source": "סיכום ועדה.pdf",
        "add": {"phones": ["0525553904", "054-5557716"],          # הראשון כפול (אותן ספרות)
                "family": [{"name": "שמחה כהן", "relation": "אשתו"},
                           {"name": "נועה", "relation": "בתו", "phones": ["054-5557716"]}],
                "employers": ["מפעלי הדמה בע\"מ"], "other_ids": ["7720146"]},
        "set": {"birth_date": "3.4.1979"}})
    fields = [(c["field"], c["op"]) for c in u["changes"]]
    assert ("phones", "add") in fields and fields.count(("phones", "add")) == 1, fields
    assert ("birth_date", "set") in fields
    card = u["card"]
    assert card["phones"] == ["052-5553904", "054-5557716"]
    assert {m["name"] for m in card["family"]} == {"שמחה כהן", "נועה"}

    # בן משפחה קיים מתעדכן לפי שם, לא נוסף שוב
    u2 = call("update_client", {"client_id": cid, "add": {"family": [{"name": "נועה", "id_number": "123456782"}]}})
    assert [c["field"] for c in u2["changes"]] == ["family.id_number"]
    assert len(u2["card"]["family"]) == 2

    # הסרה
    u3 = call("update_client", {"client_id": cid, "remove": {"other_ids": ["7720146"]}})
    assert "other_ids" not in u3["card"]

    g = call("get_client", {"client_id": cid})
    assert len(g["history"]) >= 3 and g["history"][-1]["source"] == "קלייר"

    # שדות חדשים נכנסים להשחרה: טלפון הבת, ת"ז הבת, מעסיק
    ents = {e["text"]: e for e in cl.card_entries(cl.ClientStore(os.path.join(TMP, "MarcusRedact")).get(cid)["card"])}
    assert ents["054-5557716"]["certain"]
    assert ents["123456782"]["tag"] == '[ת"ז בן משפחה]'
    assert ents['מפעלי הדמה בע"מ']["tag"] == "[מעסיק הלקוח]"

    # לא ניתן למחוק את השם, ושדה לא מוכר נדחה
    r = ms.handle({"jsonrpc": "2.0", "id": 99, "method": "tools/call", "params": {
        "name": "update_client", "arguments": {"client_id": cid, "set": {"full_name": ""}}}})
    assert r["result"]["isError"]
    r = ms.handle({"jsonrpc": "2.0", "id": 98, "method": "tools/call", "params": {
        "name": "update_client", "arguments": {"client_id": cid, "add": {"shoe_size": ["44"]}}}})
    assert r["result"]["isError"]

    found = call("list_clients", {"query": "246813570"})
    assert [c["id"] for c in found["clients"]] == [cid]


def test_import_case_card():
    folder = os.path.join(TMP, "לקוחות", "דנה לוי")
    os.makedirs(os.path.join(folder, "00_ריכוז"))
    with open(os.path.join(folder, "00_ריכוז", "כרטיס התיק.md"), "w", encoding="utf-8") as f:
        f.write("# דנה לוי - 1234\n\n## פרטי התיק\n- הלקוחה: דנה לוי, ת.ז. 012345678\n"
                "- טלפון: 050-1112233\n- כתובת: הזית 3, חולון\n- מספר תיק: 11111-01-25 (ב\"ל)\n")
    draft = call("import_case_card", {"path": folder})
    assert draft["found"] and draft["client_id"] is None
    assert draft["draft"]["full_name"] == "דנה לוי"
    made = call("import_case_card", {"path": folder, "apply": True})
    assert made["created"]
    cid = made["client_id"]
    call("update_client", {"client_id": cid, "add": {"phones": ["03-9998877"]}})
    # ייבוא חוזר: מוצא את אותו לקוח לפי התיקייה ולא דורס את מה שנוסף ידנית
    again = call("import_case_card", {"path": os.path.join(folder, "00_ריכוז"), "apply": True})
    assert again["client_id"] == cid and not again["created"] and again["changes"] == []
    assert "03-9998877" in call("get_client", {"client_id": cid})["card"]["phones"]


def test_node_extension():
    node = shutil.which("node")
    if not node:
        print("  (node לא מותקן, דילוג על בדיקת התוסף)")
        return
    env = dict(os.environ)
    ext = os.path.join(ROOT, "mcpb", "server", "index.js")
    reqs = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]) + "\n"
    # בלי קובץ הפעלה: שרת חלופי שמסביר מה לעשות
    lp = os.path.join(TMP, "MarcusRedact", "mcp_launch.json")
    if os.path.exists(lp):
        os.remove(lp)
    out = subprocess.run([node, ext], input=reqs, capture_output=True, text=True, env=env, timeout=30).stdout
    assert '"status"' in out, out
    # עם קובץ הפעלה: מפעיל את שרת הפייתון
    from backend import core
    core.APPDATA = os.path.join(TMP, "MarcusRedact")
    core.MCP_LAUNCHER = lp
    core.write_mcp_launcher(python=sys.executable)
    out = subprocess.run([node, ext], input=reqs, capture_output=True, text=True, env=env, timeout=60).stdout
    assert "update_client" in out, out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("כל הבדיקות עברו")
