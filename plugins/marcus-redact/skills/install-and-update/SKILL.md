---
name: install-and-update
description: התקנה של MarcusRedact במחשב חדש (setup-new-pc.bat), התקנה חוזרת (install.bat), סודות ב-.env (set_secrets.bat), עדכון גרסה מתוך האפליקציה, התקנת תוסף MarcusRedact.mcpb ב-Claude Desktop והפלאגאין ב-Claude Code, ופתרון תקלות. הפעל כשהמשתמש שואל איך להתקין, לעדכן, לחבר את Claude, או כשמשהו לא עובד.
---

# התקנה, עדכונים, חיבור ל-Claude ותקלות

## מחשב חדש ונקי
1. מורידים רק את `setup-new-pc.bat` מהריפו (לחיצה על הקובץ ← Download raw file) ולוחצים עליו
   פעמיים. "Windows protected your PC" ← More info ← Run anyway.
2. הסקריפט (`setup-new-pc.ps1`) מתקין מה שחסר: Python 3.12, Git, Tesseract OCR + עברית; מוריד את
   התוכנה ל-`%USERPROFILE%\MarcusRedact` כ**עותק git** של `main` (זה מה שמאפשר עדכון אוטומטי);
   ומריץ את `install.py`.
3. אפשרויות: `-InstallDir D:\MarcusRedact`, `-SkipPrereqs`. בטוח להריץ שוב.

## חברים / משתמשים מחוץ למשרד: `DocRedact-Setup.exe`
בגרסה לחברים השם הוא DocRedact (לא MarcusRedact). קיצורי הדרך: "השחרת מסמכים" ו"איך פותחים חשבון RunPod"
(מדריך מקומי, `{app}\docs\runpod-guide.html`, מקור ב-`installer/runpod-guide.html`).
מתקין אחד, בלי Python, Git או הרשאת מנהל. קישור קבוע לגרסה האחרונה:
`https://github.com/PointStarIL/local_redact/releases/latest/download/DocRedact-Setup.exe`
- לחיצה כפולה. "Windows protected your PC" ← More info ← Run anyway (הקובץ לא חתום).
- מותקן ל-`%LOCALAPPDATA%\Programs\DocRedact` עם Tesseract + עברית בתוך `tesseract\`.
- לא כולל סודות או הגדרות משרד. המשתמש מזין מפתחות משלו בהגדרות (⚙️); בלי שרת זיהוי הזיהוי בכללים ומהכרטיס.
- OCR (Tesseract + עברית) תמיד מותקן בתוך תיקיית התוכנה; לא צריך הרשאת מנהל.
- עדכון מתוך האפליקציה: מוריד `DocRedact-Setup.exe` מהריליס, סוגר את התוכנה, מריץ אותו בשקט ופותח מחדש (כדקה).
- נבנה אוטומטית בריליס (`release.yml`: `MarcusRedact.spec` + `installer/DocRedact.iss` + בדיקת עשן).
  אם בריליס חסר `DocRedact-Setup.exe`, בניית Windows נכשלה: לבדוק בלשונית Actions.

## מחשב שכבר יש בו את התיקייה: `install.bat`
מאתר Python 3.10 עד 3.13, יוצר `.venv`, מתקין `requirements.txt`, בודק Tesseract ו-`heb.traineddata`,
שואל איפה ירוץ הזיהוי, שואל סודות, מרענן את `run.bat`, מציע קיצור דרך ומריץ preflight.
דגלים: `--skip-config` (רק תלויות), `--skip-deps` (רק הגדרות), `--no-input`, `--secrets`.
- **זיהוי:** בפועל עובדים עם **שרת מרוחק (RunPod)**; אין יותר שרת Gemma/LM Studio מקומי במשרד.
  אם המתקין שואל על LM Studio, בוחרים שרת מרוחק. ב-RunPod מספיק מזהה ה-Endpoint.
  הכתובת היא `https://api.runpod.ai/v2/<ENDPOINT_ID>/openai/v1`.
- השימוש ב-RunPod אושר במלואו על ידי המשתמש (1.12.2026, לפי ייעוץ משפטי שקיבל). אל תפתח את זה מחדש.

## סודות
רק ב-`%APPDATA%\MarcusRedact\.env` (מחוץ לתיקיית הקוד, לעולם לא בגיט). מפתחות: `REMOTE_LLM_API_KEY`
(RunPod), `MISTRAL_API_KEY` (אופציונלי), `GITHUB_TOKEN` (רק לריפו פרטי), `LMSTUDIO_API_KEY` (ישן).
להזנה: `set_secrets.bat` בתיקיית התוכנה, או מסך ההגדרות (⚙️). לעריכה ידנית: בהגדרות, הכפתור
**"פתח את קובץ הסודות"** בתחתית החלון פותח את ה-`.env` מיד בפנקס רשימות (ויוצר אותו אם חסר); המשתמש
מדביק את המפתח שם בעצמו ושומר (Ctrl+S). כשחוזרים לאפליקציה השדות בהגדרות מתעדכנים מהקובץ. **לעולם אל תבקש מהמשתמש להדביק
מפתח בשיחה** ואל תכתוב מפתח לקובץ בריפו.

## הרצה
`run.bat` או קיצור הדרך (בלי קונסולה; שגיאות ב-`%APPDATA%\MarcusRedact\app.log`).
לדיבוג: `.venv\Scripts\python.exe app.py` מתוך תיקיית ההתקנה. לא להריץ עם `pythonw` מה-PATH.

## עדכון גרסה
- הגרסה מוצגת בכותרת האפליקציה: `v0.0.x · <commit>`.
- האפליקציה בודקת `releases/latest` ב-GitHub (ניתן לכיבוי בהגדרות ← עדכונים) ומציגה באנר "עדכן".
- בעותק git: `git fetch` + `git pull --ff-only`, ואם `requirements.txt` השתנה גם התקנת ספריות.
  **מסרב לעדכן אם יש שינויים מקומיים**; במקרה כזה לא למחוק אותם בלי לשאול את המשתמש.
- ב-exe ארוז (`DocRedact-Setup.exe`): הורדת המתקין מהריליס והרצה שקטה אחרי סגירה (בלי UAC).
- ידנית: בתיקיית ההתקנה `git pull`, ואז `install.bat --skip-config` אם נוספו ספריות.

## חיבור Claude לכרטיסי הלקוח
יש שתי דרכים, ושתיהן מפעילות את אותו שרת מקומי (`app.py --mcp`) על אותו מסד מוצפן. אין מפתח API.
התנאי לשתיהן: האפליקציה הופעלה במחשב לפחות פעם אחת (כך נכתב `%APPDATA%\MarcusRedact\mcp_launch.json`).
1. **Claude Desktop (שיחות רגילות): התוסף `MarcusRedact.mcpb`.** מורידים מהריליס האחרון
   (`https://github.com/PointStarIL/local_redact/releases/latest/download/MarcusRedact.mcpb`) או בונים
   `python mcpb\build.py` (נוצר `dist\MarcusRedact.mcpb`). לחיצה כפולה, או Settings ← Extensions ←
   Install. הגרסה מופיעה בסוף התיאור של התוסף, לא בשם.
2. **Claude Code / Cowork: הפלאגאין `marcus-redact`** מהמרקטפלייס שבריפו. הוא כולל את הסקילים האלה
   ושרת MCP בשם `marcus-redact-clients` שמופעל דרך `mcp\launch.cmd` (cmd + PowerShell, בלי Node).
   - Claude Code: `/plugin marketplace add PointStarIL/local_redact` ואז
     `/plugin install marcus-redact@marcus-redact`. עדכון אוטומטי: `/plugin` ← Marketplaces ←
     marcus-redact ← Enable auto-update (כבוי כברירת מחדל במרקטפלייס שאינו רשמי).
   - Claude Desktop / Cowork: Customize ← Plugins ← Add ← Add marketplace ← `PointStarIL/local_redact`.

## תקלות
| תסמין | סיבה ופתרון |
|---|---|
| הכלי מחזיר "לא נמצאה אפליקציית MarcusRedact" / שרת MCP לא עולה | חסר `mcp_launch.json`. לפתוח את MarcusRedact פעם אחת (או `install.bat`), ואז להפעיל מחדש את Claude |
| אחרי העברת תיקיית ההתקנה הכלים נכשלים | המצביע ישן. לפתוח את האפליקציה מהמיקום החדש פעם אחת |
| "DPAPI נכשל" | המסד נפתח רק אצל אותו משתמש Windows שיצר אותו. לא מעתיקים `clients.key` למשתמש אחר |
| "סיסמת המשרד הוחלפה במחשב אחר" | מישהו החליף את סיסמת המשרד. הגדרות ← מסד לקוחות: להזין את הסיסמה החדשה ולהתחבר שוב |
| "התיקייה המשותפת לא זמינה" | ה-NAS כבוי או הכונן לא ממופה. עובדים מהעותק המקומי, והשינויים יסתנכרנו כשהתיקייה תחזור |
| "מפתח המשרד לא נמצא במחשב הזה" | `office.key` נמחק. הגדרות ← מסד לקוחות: להתחבר שוב עם סיסמת המשרד |
| החלון לא נפתח | להריץ `.venv\Scripts\python.exe app.py` כדי לראות שגיאה, ולבדוק `app.log` |
| "שלב ה-OCR נכשל" | Tesseract או `heb.traineddata` חסרים: `install.bat --skip-config` מדווח מה חסר |
| "שלב הזיהוי/המיפוי נכשל" במצב מרוחק | מפתח RunPod חסר/שגוי (`set_secrets.bat`), או cold start ארוך: לנסות שוב. "בדוק חיבור" בהגדרות |
| העדכון מסרב | יש שינויים מקומיים בעותק ה-git. לשאול את המשתמש לפני `git stash` או מחיקה |
