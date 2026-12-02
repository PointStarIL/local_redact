# -*- coding: utf-8 -*-
"""בדיקות לפלאגאין ולמרקטפלייס: מבנה, גרסה מסונכרנת עם VERSION, וסקילים שתואמים לקוד."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PLUGIN_DIR = os.path.join(ROOT, "plugins", "marcus-redact")
SKILLS = os.path.join(PLUGIN_DIR, "skills")


def _json(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return json.load(f)


def _version():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def _skills():
    out = {}
    for name in sorted(os.listdir(SKILLS)):
        p = os.path.join(SKILLS, name, "SKILL.md")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                out[name] = f.read()
    return out


def _frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "חסר frontmatter"
    fm = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        fm[k.strip()] = v.strip()
    return fm


def test_marketplace_points_to_plugin():
    m = _json(ROOT, ".claude-plugin", "marketplace.json")
    assert m["name"] and m["owner"]["name"]
    entry = next(p for p in m["plugins"] if p["name"] == "marcus-redact")
    assert entry["source"] == "./plugins/marcus-redact"
    assert os.path.isfile(os.path.join(ROOT, entry["source"], ".claude-plugin", "plugin.json"))


def test_versions_match_VERSION():
    v = _version()
    m = _json(ROOT, ".claude-plugin", "marketplace.json")
    assert _json(PLUGIN_DIR, ".claude-plugin", "plugin.json")["version"] == v
    assert m["metadata"]["version"] == v
    assert all(p["version"] == v for p in m["plugins"]), "הרץ python tools/sync_version.py"


def test_mcp_config_uses_launcher():
    cfg = _json(PLUGIN_DIR, ".mcp.json")["mcpServers"]["marcus-redact-clients"]
    assert any("${CLAUDE_PLUGIN_ROOT}" in a and a.endswith("launch.cmd") for a in cfg["args"])
    with open(os.path.join(PLUGIN_DIR, "mcp", "launch.cmd"), "rb") as f:
        raw = f.read()
    raw.decode("ascii")                                   # cmd.exe: ASCII בלבד
    assert b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"), "launch.cmd חייב CRLF"
    assert b"mcp_launch.json" in raw and b"<NUL" in raw


def test_skills_frontmatter():
    skills = _skills()
    assert {"marcus-redact-app", "client-card", "redaction-review", "existing-documents",
            "install-and-update", "develop-marcus-redact"} <= set(skills)
    for name, text in skills.items():
        fm = _frontmatter(text)
        assert fm.get("name") == name
        assert 20 < len(fm.get("description", "")) < 1024
        assert "—" not in text, f"{name}: בלי מקף ארוך"


def test_skill_tools_exist_in_server():
    from backend import mcp_server
    real = {t["name"] for t in mcp_server.TOOLS}
    man = {t["name"] for t in _json(ROOT, "mcpb", "manifest.json")["tools"]}
    assert real == man
    text = _skills()["client-card"]
    mentioned = set(re.findall(r"`([a-z_]+_(?:client|clients|card))`", text))
    assert mentioned and mentioned <= real, mentioned - real
    assert real <= mentioned, f"כלים שלא מתועדים בסקיל: {real - mentioned}"


def test_skill_card_fields_exist():
    from backend import clients
    text = _skills()["client-card"]
    for field in clients.CARD_FIELDS:
        assert f"`{field}`" in text, f"השדה {field} לא מתועד בסקיל client-card"
