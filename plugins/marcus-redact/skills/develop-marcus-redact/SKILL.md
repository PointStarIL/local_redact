---
name: develop-marcus-redact
description: כללי פיתוח בריפו PointStarIL/local_redact (MarcusRedact): מפת קוד, גרסאות v0.0.x, ריליס אוטומטי, בדיקות, בניית mcpb, עדכון הפלאגאין והמרקטפלייס, וכללי PR. הפעל לפני כל שינוי קוד, גרסה, תוסף או סקיל בריפו הזה.
---

# פיתוח ב-local_redact

## מפת קוד
```
app.py                    משגר: Flask ברקע + pywebview; "--mcp" = שרת MCP; "--engine-exec" = מפרש מנוע ב-exe
backend/core.py           תצורה, .env, mcp_launch.json, תזמור המנוע (run_pipeline / refine / burn)
backend/server.py         Flask API: /api/job, /api/refine (case_wide), /api/burn, /api/job/rerun, /api/clients...
backend/clients.py        כרטיסי לקוח מוצפנים, card_entries (גזירת מונחים), merge_card, add_case_term, learn_from_review
backend/documents.py      מסמכים קיימים: list_documents, prepare_rerun (hard links), delete_documents
backend/mcp_server.py     כלי ה-MCP (TOOLS + HANDLERS). JSON-RPC על stdio בלי תלויות
backend/bridge.py         גשר stdio לאפליקציית ה-Artifact (desktop-app/), BRIDGE_VERSION
backend/updater.py        עדכון מ-GitHub Releases (git pull --ff-only, או DocRedact-Setup.exe שקט בהתקנת exe)
backend/engine/ocr/       OCR מקומי (Tesseract), Mistral כגיבוי
backend/engine/redact/    detect_entities, sanitize (חיטוי לפני מרוחק), map_boxes (certain/review/suggested), burn, verify
web/                      הממשק (index.html, app.js, styles.css)
mcpb/                     תוסף Claude Desktop: manifest.json, server/index.js (Node), build.py
plugins/marcus-redact/    הפלאגאין: plugin.json, .mcp.json, mcp/launch.cmd, skills/
.claude-plugin/marketplace.json   המרקטפלייס (מצביע ל-./plugins/marcus-redact)
install.py, install.bat, setup-new-pc.*, set_secrets.bat   התקנה (עותק git, במשרד)
MarcusRedact.spec, installer/DocRedact.iss, tools/frozen_smoke.py   מתקין exe לחברים (נבנה ב-CI)
tests/                    pytest
```

## גרסאות (כלל של המשתמש)
- בפיתוח: `0.0.x`. כל עדכון מעלה **רק את הספרה האחרונה**. minor/major רק במעבר לפרודקשן, ורק באישורו.
- העלאה אחת לכל PR (לא לכל commit). אם שני PRs פתוחים תופסים אותו מספר, זה שממוזג שני מעלה שוב.
- **אחרי שינוי `VERSION` מריצים `python tools/sync_version.py`**: הוא מעדכן את `version` ב-
  `plugins/marcus-redact/.claude-plugin/plugin.json` וב-`.claude-plugin/marketplace.json`.
  הבדיקה `tests/test_plugin.py` נכשלת אם הם לא תואמים. בלי העלאת גרסה בפלאגאין, משתמשים לא מקבלים
  את העדכון (המטמון של Claude לפי גרסה).
- הגרסה מוצגת באפליקציה (`/api/version`). בתוסף ה-mcpb הגרסה **לא** בשם התצוגה, רק ב-`version`
  ובסוף `long_description` (`mcpb/build.py` עושה את זה מ-`VERSION`).

## ריליס
`.github/workflows/release.yml` רץ בכל דחיפה ל-main: אם אין תגית `v<VERSION>` הוא יוצר תגית וריליס
עם הערות אוטומטיות, ומצרף את `MarcusRedact.mcpb` שנבנה מ-`mcpb/build.py`, ואת `DocRedact-Setup.exe`
שנבנה ב-job של Windows (PyInstaller + Tesseract + Inno Setup), עם בדיקת עשן, התקנה שקטה ועדכון מקצה לקצה
(`tools/frozen_smoke.py`, `tools/update_smoke.py`). אין כתובת שרת LM Studio ברירת מחדל: בלי שרת, `engine_choice` מריץ regex.
אם בניית Windows נכשלת הריליס יוצא בלי המתקין. ספרייה חדשה שסקריפט מנוע מייבא נאספת אוטומטית
ב-`MarcusRedact.spec` (`engine_imports`); ספרייה חדשה ב-`backend/` נאספת מהניתוח הרגיל. כלומר: מעלים VERSION ב-PR,
ממזגים, וזהו. סשן ענן של Claude לא יכול ליצור ריליס ידנית (403).

## בדיקות
`python -m pytest tests -q`. בדיקות שתלויות ב-Flask/Tesseract/Windows עשויות להיכשל בסביבה בלי
התלויות; הרץ קבצים ספציפיים (`tests/test_mcp_server.py`, `tests/test_plugin.py`, `tests/test_clients.py`).
אל תוסיף מסמכי לקוח אמיתיים לבדיקות; יש מסמכי דמה ו-`eval/synthetic`.

## שינוי בכלי ה-MCP
1. `backend/mcp_server.py`: TOOLS + HANDLERS.
2. `mcpb/manifest.json`: רשימת `tools`.
3. סקיל `client-card` בפלאגאין: טבלת הכלים. `tests/test_plugin.py` בודק שכל כלי שמוזכר בסקיל קיים.

## שינוי בממשק
קודם כול `design/RULES.md` (או הסקיל `design-rules`): טוקנים בלבד, יחידות rem, התאמה למסכים מ-12" ועד 30",
בלי גלילת עמוד, וצילומים עם `design/tools/capture.mjs` לפני PR.
עדכן את הסקילים `redaction-review` / `existing-documents` כך שהשמות בהם יתאימו בדיוק לטקסט בממשק,
ואת `README.md`. הסקילים הם מה שהסוכנים קוראים; טקסט ישן בהם גורם לטעויות.

## כללים
- פרטיות: שום שינוי לא שולח תוכן מסמך, תמונות או PDF החוצה. במצב מרוחק רק טקסט אחרי `sanitize.py`.
- לא משחירים גופים ציבוריים (`public_allowlist.txt`).
- סודות רק ב-`%APPDATA%\MarcusRedact\.env`. `.gitignore` חוסם `.env`, `*.key`, `jobs/`, `*.redacted.pdf`.
- קבצי `.bat`/`.cmd` עם CRLF, טקסט קונסולה ב-ASCII/אנגלית (עברית לא מוצגת נכון בקונסולה).
- `README.md` בעברית ומתעדכן עם כל פיצ'ר.
