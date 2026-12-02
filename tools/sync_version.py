# -*- coding: utf-8 -*-
"""מסנכרן את גרסת הפלאגאין והמרקטפלייס לקובץ VERSION (מקור אחד לגרסה).
הרצה אחרי כל העלאת VERSION:  python tools/sync_version.py
Claude מעדכן פלאגאין רק כשהגרסה בו משתנה, ולכן חובה שהיא תעלה יחד עם האפליקציה."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "marcus-redact", ".claude-plugin", "plugin.json")
MARKET = os.path.join(ROOT, ".claude-plugin", "marketplace.json")


def app_version():
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def sync(check=False):
    v = app_version()
    plugin, market = _load(PLUGIN), _load(MARKET)
    stale = []
    if plugin.get("version") != v:
        stale.append(PLUGIN)
        plugin["version"] = v
    if market.get("metadata", {}).get("version") != v:
        stale.append(MARKET + " (metadata)")
        market.setdefault("metadata", {})["version"] = v
    for p in market.get("plugins", []):
        if p.get("name") == plugin["name"] and p.get("version") != v:
            stale.append(MARKET + f" ({p['name']})")
            p["version"] = v
    if check:
        return stale
    if stale:
        _save(PLUGIN, plugin)
        _save(MARKET, market)
    print(f"v{v}: " + ("עודכן: " + ", ".join(stale) if stale else "כבר מסונכרן"))
    return stale


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = sync(check=True)
        if bad:
            print("לא מסונכרן עם VERSION: " + ", ".join(bad) + ". הרץ python tools/sync_version.py")
            sys.exit(1)
        print("מסונכרן")
    else:
        sync()
