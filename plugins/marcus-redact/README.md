# הפלאגאין marcus-redact

פלאגאין של Claude ל-MarcusRedact. הוא כולל:

1. **חיבור לכרטיסי הלקוח** (שרת MCP בשם `marcus-redact-clients`): אותו שרת מקומי שתוסף
   `MarcusRedact.mcpb` מפעיל (`app.py --mcp`), על אותו מסד מוצפן ב-DPAPI. בלי מפתח API, בלי טוקן,
   בלי Node: `mcp/launch.cmd` קורא את `%APPDATA%\MarcusRedact\mcp_launch.json` ומפעיל את הפייתון של ההתקנה.
2. **סקילים** שמסבירים לסוכן בדיוק איך האפליקציה בנויה ואיך עובדים איתה:

| סקיל | על מה |
|---|---|
| `marcus-redact-app` | מפת האפליקציה והקווים האדומים. נקודת הכניסה |
| `client-card` | כלי ה-MCP, שדות הכרטיס, ייבוא מכרטיס התיק, מקלייר וממסמך |
| `redaction-review` | עיבוד, סקירה (ודאי / לבדיקה / הצעות), "השחר בכל מסמכי התיק", צריבה |
| `existing-documents` | מסמכים קיימים: השחרה מחדש עם OCR שמור, מחיקה |
| `install-and-update` | התקנה, סודות, עדכונים, חיבור Claude, תקלות |
| `develop-marcus-redact` | כללי פיתוח בריפו: גרסאות, ריליס, בדיקות |

## התקנה
דרישה: MarcusRedact מותקנת במחשב (Windows) והופעלה פעם אחת.

- **Claude Code:** `/plugin marketplace add PointStarIL/local_redact` ואז
  `/plugin install marcus-redact@marcus-redact`.
- **Claude Desktop / Cowork:** Customize ← Plugins ← Add ← Add marketplace ← `PointStarIL/local_redact`,
  ואז להתקין את `marcus-redact`.

עדכון אוטומטי: במרקטפלייס שאינו רשמי הוא כבוי כברירת מחדל. ב-Claude Code: `/plugin` ← Marketplaces ←
`marcus-redact` ← Enable auto-update. בלי זה: `claude plugin update marcus-redact@marcus-redact`.

## גרסה
גרסת הפלאגאין = קובץ `VERSION` של האפליקציה. אחרי העלאת VERSION: `python tools/sync_version.py`.
`tests/test_plugin.py` נכשל אם הגרסאות לא תואמות, אם כלי MCP לא מתועד בסקיל, או אם שדה כרטיס חסר בו.
