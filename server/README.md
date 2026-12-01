# שרת זיהוי מרוחק (RunPod Serverless) — הנחיות פריסה

**סטטוס: לא נפרס.** המסמך הזה מתאר מה להקים. יצירת endpoint ב-RunPod היא פעולת חיוב
ודורשת אישור כפול מפורש (`מאשר חיוב סופית: <שם הפעולה>`) לפי מדיניות המשרד.

## הרעיון
האפליקציה מדברת עם שרת התואם-OpenAI (`/chat/completions`). RunPod מספקת worker רשמי
([runpod-workers/worker-vllm](https://github.com/runpod-workers/worker-vllm), ב-Hub בשם "vLLM")
שחושף בדיוק את הממשק הזה, ולכן **אין צורך בקוד handler משלנו**:

    https://api.runpod.ai/v2/<ENDPOINT_ID>/openai/v1

מזינים את הכתובת הזו, את שם המודל ואת מפתח ה-API של RunPod בהגדרות האפליקציה (מצב: שרת מרוחק).

## המודל הנבחר

| | מודל (Hugging Face) | למה | GPU מינימלי | מחיר Serverless לשעת worker פעיל* |
|---|---|---|---|---|
| **ראשי** | `dicta-il/DictaLM-3.0-24B-Thinking-FP8` | מודל ישראלי (דיקטה) שאומן בהמשך על כ-100B טוקנים בעברית מעל Mistral-Small-3.1-24B. מודל "חשיבה": מנתח את ההקשר לפני שהוא עונה. רישיון Apache-2.0 | 48GB (A40 / L40S / RTX 6000 Ada) | A40: ‎$1.22, L40S/6000 Ada: ‎$1.89 |
| גיבוי 1 (מהיר וזול) | `dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-FP8` | אותה משפחה, 12B, בלי שלב חשיבה (מהיר יותר, פחות עמוק). רישיון NVIDIA Open Model License | 24GB (RTX 4090 / L4) | RTX 4090: ‎$1.34, L4: ‎$0.75 |
| גיבוי 2 (רב-לשוני) | `google/gemma-3-27b-it` | אותה משפחה כמו ה-Gemma המקומי; חלש יותר בעברית לפי הדוח של דיקטה | 80GB (A100) | ‎$2.99 |

\* מחירי Flex Serverless ב-Secure Cloud כפי שהחזיר ה-API של RunPod ב-30.11.2026. החיוב לפי שנייה,
רק כשה-worker רץ (כולל cold start ו-idle timeout). עם Active workers = 0 אין חיוב כשאין עבודה.

**זמינות באירופה (באותו תאריך):** A40 זמין ב-`EU-SE-1` (שוודיה); RTX 4090 ב-`EU-RO-1`.
L40S ו-RTX 6000 Ada לא הופיעו במרכזי נתונים באירופה. לכן ההמלצה: **A40 ב-EU-SE-1**.
A40 (Ampere) לא מריץ FP8 בחומרה; vLLM מריץ את המשקלים ב-FP8 ואת החישוב ב-16 ביט (Marlin),
כך שזה עובד, רק קצת לאט יותר מ-L40S.

מקורות: [Dicta-LM 3.0, arXiv 2602.02104](https://arxiv.org/abs/2602.02104) ·
[אוסף המודלים ב-Hugging Face](https://huggingface.co/collections/dicta-il/dictalm-30-collection) ·
[כרטיס המודל 24B-Thinking](https://huggingface.co/dicta-il/DictaLM-3.0-24B-Thinking).

## משתני סביבה ל-endpoint (worker-vllm, אומתו מול ה-README של ה-worker ב-Hub, גרסה v2.32.1)

ראשי — `dicta-il/DictaLM-3.0-24B-Thinking-FP8`:

    MODEL_NAME=dicta-il/DictaLM-3.0-24B-Thinking-FP8
    MAX_MODEL_LEN=32768
    REASONING_PARSER=deepseek_r1
    GPU_MEMORY_UTILIZATION=0.90
    MAX_NUM_SEQS=8

- `REASONING_PARSER=deepseek_r1` הוא מה שכרטיס המודל ממליץ (`--reasoning_parser deepseek_r1`): בלוק החשיבה
  יוצא מ-`content`, ושם נשאר רק ה-JSON. גם אם זה לא מוגדר, האפליקציה מסירה `<think>...</think>` בעצמה.
- `QUANTIZATION` לא צריך: משקלי FP8 מזוהים אוטומטית מתוך המודל.
- `MAX_MODEL_LEN=32768`: מעבר הפרופיל שולח את כל המסמך בבת אחת. המודל תומך עד כ-65K; מסמכים ארוכים מאוד
  ידרשו להעלות את הערך (ויותר זיכרון).
- כל דגל אחר של `vllm serve` מועבר כמשתנה סביבה באותיות גדולות (למשל `ENABLE_PREFIX_CACHING=true`).

גיבוי 1 — `dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-FP8`:

    MODEL_NAME=dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-FP8
    MAX_MODEL_LEN=32768
    TRUST_REMOTE_CODE=true
    GPU_MEMORY_UTILIZATION=0.90

(ארכיטקטורת Hybrid-SSM; כרטיס המודל דורש `--trust-remote-code`. אין שלב חשיבה, לכן בלי `REASONING_PARSER`.)

בשדה "שם מודל" באפליקציה רושמים את ערך `MODEL_NAME` (או את `OPENAI_SERVED_MODEL_NAME_OVERRIDE` אם הוגדר).

## פרמטרים ל-endpoint עצמו
- **Secure Cloud בלבד.** לא Community Cloud.
- **אזור:** אירופה בלבד, אחרי שה-DPA המתוקן מגדיר מרכזי נתונים בשם.
- **Active workers = 0**, Max workers = 1 בהתחלה. cold start של מודל 24B (הורדת כ-25GB משקלים) הוא דקות;
  האפליקציה מנסה שוב עם backoff (עד 5 ניסיונות, timeout של 300 שניות לבקשה).
- **בלי network volume** — לפי ה-SOC 3 הצפנה בו אופציונלית. אם חייבים (למשקלי מודל בלבד), בלי נתוני לקוח.
- **Idle timeout קצר, Job TTL / execution timeout קצרים** כדי לצמצם שמירה של קלט/פלט.

## בדיקת איכות לפני שמכניסים נתונים אמיתיים
    set REDACT_REMOTE=1
    set GEMMA_BASE_URL=https://api.runpod.ai/v2/<ID>/openai/v1
    set GEMMA_MODEL=dicta-il/DictaLM-3.0-24B-Thinking-FP8
    set LMSTUDIO_API_KEY=<key>
    .venv\Scripts\python.exe eval\eval_detect.py

הבדיקה רצה על מסמכים סינתטיים בלבד (`eval/gold_synthetic.json`). המדד החשוב הוא recall.
כדאי להריץ אותה על שני המודלים (ראשי וגיבוי 1) ולבחור לפי התוצאה ולפי הזמן לעמוד.

## תוצאות בדיקה שנמדדו (30.11.2026, A40 ב-EU-SE-1, מסמכי דמה בלבד)
- **דגימה:** מודל חשיבה ב-temperature 0 נכנס ללולאה ומגיע לתקרת הטוקנים בלי תשובה.
  לכן במצב מרוחק ברירת המחדל היא `temperature=0.6, top_p=0.95, repetition_penalty=1.05, max_tokens=4096`
  (משתני `REDACT_TEMPERATURE`, `REDACT_TOP_P`, `REDACT_REPETITION_PENALTY`, `REDACT_MAX_TOKENS`). מקומית נשאר 0.
  4096 (מ-1.12.26; קודם 2560): בהשוואה על 9 מסמכים 2560 קטע את החשיבה ב-7 מתוך 10 עמודים. המחיר הוא שלולאה רצה עד התקרה (כ-3 דקות לעמוד ב-A40). תשובה שנקטעה בתקרה נרשמת ביומן כאזהרה.
- **השוואה 12B מול 24B (1.12.26, A100, 9 מסמכי דמה, llm+card, max_tokens 2560):** 24B recall 63%, השחרת-יתר 0%, precision 100%, 1.3 תיבות לבדיקה, כ-62 שניות למסמך;
  12B recall 59%, השחרת-יתר 10%, precision 79%, 1.9 תיבות, כ-14 שניות למסמך (4 מתוך 10 עמודים נתקעו בלולאת רווחים). נשארים עם 24B.
- **זמנים:** cold start כ-2.5 דקות (FlashBoot); קריאה לעמוד 25-110 שניות, בעיקר שלב החשיבה (400-2,400 טוקנים).
- **איכות (7 מסמכים דיגיטליים, llm+names):** recall 76% מול 44% ב-names ו-27% ב-regex;
  שמות דו-משמעיים 61% מול 17%; השחרת-יתר 19% מול 9%. כל 34 הישויות עם context נמצאו במופע הנכון (0 נפילות).
- **טעויות שנצפו:** "עם שחר" (זריחה) ו"גפן ישנה" (צמח) סומנו כשמות; שם הלקוח שהוסתר ל-`[שם-1]` לא מקושר
  לשם הפרטי שלו בהמשך (למשל "שקד" לבד). אזהרת tokenizer של Mistral (`fix_mistral_regex`) מופיעה ביומן ואינה חוסמת.

## מה יוצא מהמחשב
רק טקסט, אחרי חיטוי מקומי (`sanitize.py`): ת"ז תקינה, טלפון, דוא"ל, IBAN, אשראי, לוחית רישוי,
ושמות שהוזנו ידנית בשדה "שמות" — מוחלפים בתגיות. תמונות ו-PDF לא נשלחים לעולם.
שמות שהמשתמש לא הזין וגם לא הוחלפו (למשל בן משפחה) **כן יוצאים כטקסט** — זו הסיבה לבקשת ה-DPA.
