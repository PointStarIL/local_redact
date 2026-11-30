# MarcusRedact כאפליקציית Claude (אב-טיפוס)

ממשק חדש שמותקן מתוך Claude למחשב (Install as app). המנוע נשאר מקומי.

- `app.template.html`: הממשק (Artifact עם היכולות desktop, db, user).
- `build.py`: מטמיע את `backend/bridge.py` בדף ומפיק את `dist/marcus-redact-app.html` לפרסום.
- `backend/bridge.py`: גשר stdio. האפליקציה קוראת את `%APPDATA%\MarcusRedact\mcp_launch.json`
  (נכתב על ידי MarcusRedact 0.0.2 ומעלה), מעתיקה את הגשר ל-`%APPDATA%\MarcusRedact\bridge\`
  ומפעילה אותו עם הפייתון של ההתקנה: `python -u bridge.py <תיקיית ההתקנה>`.
  הפרוטוקול: שורת JSON לכל בקשה, תשובה ואירוע התקדמות.

פרטיות: הדף לא משתמש ביכולת `sample`, ולכן שום תוכן מסמך לא נשלח ל-Claude.
באב-טיפוס כרטיסי הלקוח נשמרים באחסון ה-Artifact (באישור המשתמש), תחת `data/users/<id>`, שהוא פרטי למשתמש.
בגרסה הסופית הם יחזרו למסד המוצפן המקומי (`backend/clients.py`).
