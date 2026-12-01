#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
llm_config.py — שכבת קונפיג משותפת לחיבור Gemma המקומי (LM Studio, LAN).

גם local-redact וגם כל שימוש עתידי ב-Gemma קוראים מכאן.

חוק הברזל: הסקריפט מדבר עם Gemma על הרשת הפנימית. הטוקן לעולם לא מקודד כאן —
הוא נלקח ממשתנה הסביבה LMSTUDIO_API_KEY או מקובץ .env מקומי שאינו נכנס ל-git.
"""

import os


# --- ברירות מחדל (ניתנות לעקיפה ע"י משתני סביבה) ---
BASE_URL = os.environ.get("GEMMA_BASE_URL", "http://192.168.10.216:1234/v1")
MODEL = os.environ.get("GEMMA_MODEL", "google/gemma-4-e4b")

# timeout לשנייה לכל בקשה (מודל מקומי — לתת מרווח)
REQUEST_TIMEOUT = int(os.environ.get("GEMMA_TIMEOUT", "120"))

# --- שרת מרוחק (RunPod Serverless וכד') ---
# REDACT_REMOTE=1 => הטקסט יוצא מהמחשב. לפני השליחה הוא עובר חיטוי מקומי
# (sanitize.py: מזהים וודאיים + שמות שהמשתמש הזין מוחלפים בתגיות).
REMOTE = os.environ.get("REDACT_REMOTE", "0") == "1"
# מודל גדול על שרת מרוחק מתעורר לאט (cold start) ומחזיר 429/5xx בזמן עומס — לכן ניסיונות חוזרים.
MAX_RETRIES = int(os.environ.get("REDACT_HTTP_RETRIES", "5" if REMOTE else "1"))
RETRY_BACKOFF = float(os.environ.get("REDACT_HTTP_BACKOFF", "4"))
if REMOTE and "GEMMA_TIMEOUT" not in os.environ:
    REQUEST_TIMEOUT = 300

# --- דגימה ---
# מודל "חשיבה" (DictaLM-3.0-Thinking) נכנס ללולאה אינסופית בבלוק החשיבה עם temperature=0
# (נמדד ב-RunPod: 4096 טוקנים של חזרה על אותו משפט). לכן במצב מרוחק: 0.6 / top_p 0.95 /
# repetition_penalty 1.05 ותקרת max_tokens. במצב מקומי (Gemma) נשאר 0, כמו קודם.
TEMPERATURE = float(os.environ.get("REDACT_TEMPERATURE", "0.6" if REMOTE else "0"))
TOP_P = float(os.environ.get("REDACT_TOP_P", "0.95" if REMOTE else "1"))
REPETITION_PENALTY = float(os.environ.get("REDACT_REPETITION_PENALTY", "1.05" if REMOTE else "0"))
# 4096: בהשוואה של 1.12.26 (9 מסמכים, A100) החשיבה של 24B מיצתה תקרה של 2560 ב-7 מתוך 10 עמודים
# והתשובה נקטעה. עמוד תקין נמדד קודם ב-400 עד 2,400 טוקנים, כלומר 2560 קרוב מדי לגבול.
# המחיר: לולאת חשיבה רצה עכשיו עד 4096 (כ-3 דקות לעמוד ב-A40, עדיין בתוך REQUEST_TIMEOUT של 300).
# ניתן לעקוף ב-REDACT_MAX_TOKENS.
MAX_TOKENS = int(os.environ.get("REDACT_MAX_TOKENS", "4096" if REMOTE else "0"))


def _load_dotenv():
    """טוען .env מקומי אם קיים (תיקיית העבודה או תיקיית הפרויקט), בלי תלות חיצונית.
    לא דורס משתני סביבה שכבר מוגדרים.

    סדר עדיפות (הראשון שנמצא זוכה, ומשתנה סביבה קיים גובר על כולם):
    .env בתיקיית העבודה → עד 4 רמות מעלה → ~/.lmstudio.env (גלובלי, לכל הפרויקטים).
    הקובץ הגלובלי נקרא תמיד מכל תיקיית עבודה — הפתרון האמין ל'כל הפרויקטים'."""
    candidates = []
    cwd = os.getcwd()
    candidates.append(os.path.join(cwd, ".env"))
    # חפש כלפי מעלה עד 4 רמות
    d = cwd
    for _ in range(4):
        d = os.path.dirname(d)
        if not d:
            break
        candidates.append(os.path.join(d, ".env"))
    # קובץ גלובלי קבוע בבית המשתמש — נקרא מכל מקום, לכל הפרויקטים (עדיפות נמוכה מ-.env של הפרויקט)
    candidates.append(os.path.join(os.path.expanduser("~"), ".lmstudio.env"))

    for path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and k not in os.environ:
                        os.environ[k] = v
        except OSError:
            continue


def get_api_key():
    """מחזיר את הטוקן ממשתנה סביבה / .env. LM Studio לרוב מקבל כל טוקן,
    ולכן ברירת המחדל 'lm-studio' תקפה אם לא הוגדר דבר."""
    _load_dotenv()
    return os.environ.get("LMSTUDIO_API_KEY", "lm-studio")
