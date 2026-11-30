# -*- coding: utf-8 -*-
"""בדיקות לגשר ה-stdio שאפליקציית Claude מפעילה (backend/bridge.py)."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIDGE = os.path.join(ROOT, "backend", "bridge.py")


def _talk(lines, tmp_path):
    env = dict(os.environ, APPDATA=str(tmp_path), PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-u", BRIDGE, ROOT], input="\n".join(lines) + "\n",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    return [json.loads(l) for l in p.stdout.splitlines() if l.strip()]


def test_hello_and_errors(tmp_path):
    out = _talk(['{"id":1,"cmd":"hello"}', '{"id":2,"cmd":"nope"}',
                 '{"id":3,"cmd":"job_start","paths":["/no/such.pdf"]}', 'not json'], tmp_path)
    assert out[0]["event"] == "ready"
    by_id = {m.get("id"): m for m in out[1:]}
    assert by_id[1]["ok"] and by_id[1]["result"]["bridge"] == 3
    assert by_id[1]["result"]["appdata"].startswith(str(tmp_path))
    assert not by_id[2]["ok"]
    assert not by_id[3]["ok"] and by_id[3]["kind"] == "FileNotFoundError"
    assert any(m.get("ok") is False and "id" not in m for m in out)  # שורה לא תקינה


def test_bridge_copied_outside_install(tmp_path):
    """האפליקציה מעתיקה את הגשר ל-%APPDATA%\\MarcusRedact\\bridge ומעבירה את תיקיית ההתקנה."""
    dst = tmp_path / "bridge.py"
    dst.write_text(open(BRIDGE, encoding="utf-8").read(), encoding="utf-8")
    env = dict(os.environ, APPDATA=str(tmp_path), PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-u", str(dst), ROOT], input='{"id":1,"cmd":"hello"}\n',
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60, cwd=str(tmp_path))
    res = [json.loads(l) for l in p.stdout.splitlines() if l.strip()][1]
    assert res["ok"] and os.path.samefile(res["result"]["app_dir"], ROOT)


def test_local_client_store(tmp_path):
    """הכרטיסים נשמרים במסד המקומי המוצפן ומוצגים לאפליקציה."""
    out = _talk(['{"id":1,"cmd":"client_save","card":{"full_name":"לקוח בדוי","phones":["050-0000000"]}}',
                 '{"id":2,"cmd":"clients_list"}'], tmp_path)
    by_id = {m.get("id"): m for m in out[1:]}
    cid = by_id[1]["result"]["id"]
    rows = by_id[2]["result"]
    assert [r["id"] for r in rows] == [cid]
    assert rows[0]["card"]["full_name"] == "לקוח בדוי"
    assert (tmp_path / "MarcusRedact" / "clients.db").exists()


def test_settings_roundtrip(tmp_path):
    """הגדרות נשמרות במחשב; מפתח חוזר ממוסך בלבד, ומסכה שחוזרת לא דורסת אותו."""
    out = _talk(['{"id":1,"cmd":"settings_save","config":{"lang":"heb"},"secrets":{"MISTRAL_API_KEY":"secret-1234"}}',
                 '{"id":2,"cmd":"settings_save","secrets":{"MISTRAL_API_KEY":"••••••1234"}}',
                 '{"id":3,"cmd":"settings_get"}'], tmp_path)
    by_id = {m.get("id"): m for m in out[1:]}
    got = by_id[3]["result"]
    assert got["config"]["lang"] == "heb"
    assert got["secrets"]["MISTRAL_API_KEY"].endswith("1234") and "secret" not in got["secrets"]["MISTRAL_API_KEY"]
    env = (tmp_path / "MarcusRedact" / ".env").read_text(encoding="utf-8")
    assert "secret-1234" in env
