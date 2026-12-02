"""בונה את ה-sprite של אייקוני Tabler בתוך web/index.html (בין סימוני ICON-SPRITE).

שימוש: npm i @tabler/icons  ואז
python design/tools/build_icons.py <path-to-node_modules/@tabler/icons/icons/outline>
רשימת האייקונים: ICONS למטה. אחרי הוספת אייקון ל-UI, הוסף אותו כאן והרץ שוב.
"""
import os
import re
import sys

ICONS = """shield-lock settings x check circle-check user user-plus id-badge-2 folder-open file-upload files
folder file-type-pdf photo eye-off eye arrow-left arrow-right history terminal-2 copy zoom-out zoom-in
arrows-horizontal marquee-2 clock alert-triangle alert-circle info-circle repeat copy-check search lock
shield-check external-link folder-search file-plus trash refresh folder-off radar text-recognition
download key plug building cloud-lock cloud chevron-down loader-2 file-text""".split()

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "..", "web", "index.html")


def build(src):
    out = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">']
    for n in ICONS:
        s = open(os.path.join(src, n + ".svg"), encoding="utf-8").read()
        inner = re.search(r">\s*(.*)</svg>", s, re.S).group(1)
        inner = re.sub(r'<path stroke="none" d="M0 0h24v24H0z" fill="none"\s*/>', "", inner)
        inner = re.sub(r"\s+", " ", inner).strip()
        out.append(f'<symbol id="i-{n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                   f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{inner}</symbol>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    sprite = build(sys.argv[1])
    html = open(INDEX, encoding="utf-8").read()
    html = re.sub(r"(<!-- ICON-SPRITE:[^>]*-->\n).*?(\n<!-- /ICON-SPRITE -->)",
                  lambda m: m.group(1) + sprite + m.group(2), html, flags=re.S)
    open(INDEX, "w", encoding="utf-8").write(html)
    print("icons:", len(ICONS))
