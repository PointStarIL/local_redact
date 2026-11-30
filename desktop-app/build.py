# -*- coding: utf-8 -*-
"""בונה את דף האפליקציה: מטמיע את backend/bridge.py בתוך app.template.html."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

with open(os.path.join(ROOT, "backend", "bridge.py"), encoding="utf-8") as f:
    src = f.read()
with open(os.path.join(HERE, "app.template.html"), encoding="utf-8") as f:
    page = f.read()
blob = json.dumps(src, ensure_ascii=False).replace("<", "\\u003c")
out = page.replace("__BRIDGE_SOURCE__", blob)
# פרסום כ-Artifact: הפלטפורמה עוטפת את התוכן ב-doctype/html/head/body משלה,
# לכן מוציאים את התוכן בלבד ומגדירים עברית ו-RTL בסקריפט קצר בהתחלה.
head = out.split("<head>", 1)[1].split("</head>", 1)[0]
body = out.split("<body>", 1)[1].rsplit("</body>", 1)[0]
out = ('<script>document.documentElement.lang="he";document.documentElement.dir="rtl";</script>\n'
       + head.strip() + "\n" + body.strip() + "\n")
os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
dst = os.path.join(HERE, "dist", "marcus-redact-app.html")
with open(dst, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)
print(dst, len(out))
