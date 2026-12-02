# פרויקט העיצוב של MarcusRedact

**הכללים המחייבים: [RULES.md](RULES.md).**

המקום שבו מתנהל העיצוב של האפליקציה: ההחלטות, מערכת העיצוב, הסקירות והצילומים. הקוד עצמו נמצא ב-`web/`.

## הצוות
שלושה מומחים מוגדרים בריפו (`.claude/agents/`), וכל סשן של Claude יכול להפעיל אותם:
- `design-pm`: מנהל הפרויקט. מאחד ממצאים לתוכנית, מכריע בסתירות, ושומר על הכללים שאסור לשבור.
- `ux-designer`: חוויית משתמש לכלים משפטיים בעברית: זרימות, ניסוח, נגישות.
- `ui-designer`: עיצוב חזותי ומערכת העיצוב, על בסיס KlearCRM.

## הקבצים
| קובץ | מה יש בו |
|---|---|
| `DESIGN-SYSTEM.md` | מערכת העיצוב: עקרונות, טוקנים, מעטפת, רכיבים, אייקונים, גופנים |
| `tokens/tokens.css` | מקור האמת של הטוקנים. מועתק ל-`web/tokens.css` |
| `tokens/klear-tokens.json` | הטוקנים של מערכת העיצוב KlearCRM של המשרד (הבסיס) |
| `audit/ux-audit.md` | סקירת UX של כל המסכים לפני העיצוב מחדש |
| `PLAN.md` | התוכנית המאוחדת של מנהל הפרויקט: החלטות, היקף, קריטריוני קבלה |
| `screens/before`, `screens/after` | צילומים של 9 מסכים. `after` ו-`responsive` בשבעה גדלים מנייד 12" (1093x535) ועד 30" (2560x1529); `before` בגדלים הישנים. קובצי `*-page-scrollbar.json` מסמנים מסך שבו הדף נגלל או שהפעולה הראשית מחוץ לחלון |
| `screens/compare` | לפני/אחרי זה לצד זה |
| `tools/capture.mjs` | מצלם את כל המסכים ובודק שאין גלילת דף |
| `tools/build_icons.py` | בונה את ה-sprite של אייקוני Tabler בתוך `web/index.html` |

## צילום מחדש
```
pip install -r requirements.txt      # + Tesseract
python -c "from backend import server; server.app.run(port=8765)"
node design/tools/capture.mjs http://127.0.0.1:8765 design/screens/after <pdf> [<pdf> ...]
```
רק מסמכי דמה (`eval/synthetic` או קובץ מסמכי הדמה של הפרויקט). לעולם לא מסמכי לקוח אמיתיים.

## מוקאפים
קנבס המוקאפים של הפרויקט (Claude Design): "MarcusRedact – מוקאפים".
