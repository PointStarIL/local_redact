# -*- coding: utf-8 -*-
"""בונה את MarcusRedact.mcpb (zip עם manifest.json בשורש) מתוך התיקייה הזו.
הרצה: python mcpb/build.py  ->  dist/MarcusRedact.mcpb"""
import json
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def build(out_dir=None):
    out_dir = out_dir or os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
        app_ver = f.read().strip()
    man = json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))
    man["version"] = app_ver  # גרסת התוסף = גרסת האפליקציה (קובץ VERSION), מקור אחד
    # Claude Desktop מציג את שדה הגרסה רק במסך ההתקנה. השם נשאר נקי (בקשת חיים),
    # והגרסה מופיעה בתיאור הארוך, שמוצג בדף הפרטים של התוסף.
    man["long_description"] = f"{man['long_description']}\n\nגרסה {app_ver}"
    out = os.path.join(out_dir, "MarcusRedact.mcpb")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(man, ensure_ascii=False, indent=2))
        z.write(os.path.join(HERE, "server", "index.js"), "server/index.js")
        if os.path.isfile(os.path.join(ROOT, "icon.png")):
            z.write(os.path.join(ROOT, "icon.png"), "icon.png")
    print(f"{out}  (v{app_ver})")
    return out


if __name__ == "__main__":
    build()
