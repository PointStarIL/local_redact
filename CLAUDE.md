# MarcusRedact (local_redact)

אפליקציית Windows מקומית להשחרת מסמכי לקוחות. עברית, RTL.

## לפני כל שינוי
- כללי פיתוח, גרסאות (0.0.x, רק הספרה האחרונה) ובדיקות: סקיל `develop-marcus-redact` בפלאגאין
  (`plugins/marcus-redact/skills/develop-marcus-redact/SKILL.md`).
- **כל שינוי בממשק (`web/`) כפוף ל-[design/RULES.md](design/RULES.md)**: טוקנים בלבד, יחידות rem,
  התאמה למסכים מ-12" ועד 30", הדף אף פעם לא נגלל, הפעולה הראשית תמיד גלויה, בלי CDN.
  צוות העיצוב: `.claude/agents/design-pm.md`, `ux-designer.md`, `ui-designer.md`.

## אסור
- לשלוח תוכן מסמך, תמונה או PDF החוצה (במצב מרוחק רק טקסט אחרי `sanitize.py`).
- להשחיר פרטי גופים ציבוריים.
- להוסיף מסמכי לקוח אמיתיים לריפו, לבדיקות או לצילומי מסך.
- לעקוף את שער האישור לפני צריבה.
