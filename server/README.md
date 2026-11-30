# שרת זיהוי מרוחק (RunPod Serverless) — הנחיות פריסה

**סטטוס: לא נפרס.** המסמך הזה מתאר מה להקים. יצירת endpoint ב-RunPod היא פעולת חיוב
ודורשת אישור כפול מפורש (`מאשר חיוב סופית: <שם הפעולה>`) לפי מדיניות המשרד.

## הרעיון
האפליקציה מדברת עם שרת התואם-OpenAI (`/chat/completions`). RunPod מספקת worker מוכן
(vLLM) שחושף בדיוק את הממשק הזה, ולכן **אין צורך בקוד handler משלנו**:

    https://api.runpod.ai/v2/<ENDPOINT_ID>/openai/v1

מזינים את הכתובת הזו, את שם המודל ואת מפתח ה-API בהגדרות האפליקציה (מצב: שרת מרוחק).

## פרמטרים מומלצים ל-endpoint
(שמות משתני הסביבה של ה-worker לאמת מול התיעוד העדכני של RunPod לפני הפריסה.)
- **Secure Cloud בלבד.** לא Community Cloud.
- **אזור:** אירופה בלבד, אחרי שה-DPA המתוקן מגדיר מרכזי נתונים בשם.
- **Active workers = 0**, Max workers = 1 בהתחלה. cold start של מודל גדול הוא דקות; האפליקציה
  מנסה שוב עם backoff (עד 5 ניסיונות).
- **בלי network volume** — לפי ה-SOC 3 הצפנה בו אופציונלית. אם חייבים (למשקלי מודל בלבד), בלי נתוני לקוח.
- **Idle timeout קצר, Job TTL / execution timeout קצרים** כדי לצמצם שמירה של קלט/פלט.
- **מודל:** להתחיל במודל בקוד פתוח עם עברית טובה (למשל Gemma 3 27B או Qwen3), ולבחור לפי
  `eval/eval_detect.py`. מומלץ לבדוק גם ivrit-ai אם יש גרסת instruct מתאימה.

## בדיקת איכות לפני שמכניסים נתונים אמיתיים
    set REDACT_REMOTE=1
    set GEMMA_BASE_URL=https://api.runpod.ai/v2/<ID>/openai/v1
    set GEMMA_MODEL=<model>
    set LMSTUDIO_API_KEY=<key>
    .venv\Scripts\python.exe eval\eval_detect.py

הבדיקה רצה על מסמכים סינתטיים בלבד (`eval/gold_synthetic.json`). המדד החשוב הוא recall.

## מה יוצא מהמחשב
רק טקסט, אחרי חיטוי מקומי (`sanitize.py`): ת"ז תקינה, טלפון, דוא"ל, IBAN, אשראי, לוחית רישוי,
ושמות שהוזנו ידנית בשדה "שמות" — מוחלפים בתגיות. תמונות ו-PDF לא נשלחים לעולם.
שמות שהמשתמש לא הזין וגם לא הוחלפו (למשל בן משפחה) **כן יוצאים כטקסט** — זו הסיבה לבקשת ה-DPA.
