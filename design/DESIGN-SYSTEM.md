# מערכת העיצוב של MarcusRedact

גרסה 1, דצמבר 2026. מקור האמת לטוקנים: `design/tokens/tokens.css`. מקור האמת של המשרד: `design/tokens/klear-tokens.json` (KlearCRM).

## 1. עקרונות

1. **משפחה אחת עם KlearCRM.** אותם טוקנים, אותם שמות ואותם ערכים. מי שעובד בקלייר מזהה מיד את הנייבי, המשטחים החמים, הכחול האינטראקטיבי וצבעי הסטטוס.
2. **הזהות של MarcusRedact היא המגן והסימון.** סרגל עליון בנייבי (`--primary`) עם סמל מגן, וסימוני השחרה בעלי שפה משלהם (טוקני `--mark-*`). זה כל מה שמבדיל את הכלי; השאר הוא KlearCRM.
3. **הפעולה הראשית תמיד גלויה.** המעטפת נעולה לגובה החלון. בתחתית כל מסך יש סרגל פעולות קבוע, ורק אזור התוכן נגלל. אין גלילת עמוד בשום גודל בטווח המחייב, מנייד 12" (1093x535) ועד 30" (2560x1529). ראו `design/RULES.md`.
4. **שקט ומדויק.** משטחים בהירים, מסגרות דקות, צל רק במקום שיש בו שכבה. צבע משמש למצב ולפעולה, לא לקישוט.
5. **לא נשענים על צבע בלבד.** כל מצב סימון נבדל גם בסגנון הקו, וכל סטטוס מלווה באייקון או במילה.
6. **עברית תחילה.** RTL מלא, מאפיינים לוגיים בלבד, מספרים ב-`tabular-nums`, ת"ז, טלפונים ונתיבים בכיוון LTR מבודד (`<bdi dir="ltr">` או `unicode-bidi:isolate`).
7. **הכל מקומי.** גופנים ואייקונים מוטמעים ב-`web/`, בלי CDN, בלי אמוג'י בממשק.

## 2. טוקנים

הקובץ `design/tokens/tokens.css` נטען לפני `styles.css`. אסור לכתוב ב-`styles.css` צבע, ריווח, רדיוס או גודל גופן מספרי; רק `var(--...)`.

### 2.1 טוקנים מ-KlearCRM (העתק מדויק)

| קבוצה | טוקנים | בהיר | כהה |
|---|---|---|---|
| מותג | `--primary` / `--primary-hover` | #121d2e / #1c2c44 | #2a3c5c / #34496d |
| | `--primary-text` | #121d2e | #7a94c2 |
| | `--on-primary` / `--on-primary-2` / `--on-primary-muted` | #fff / #cfd6e0 / #7f8ba0 | #fff / #cfd6e0 / #9da6b6 |
| | `--on-primary-tint` | rgba(255,255,255,.08) | זהה |
| אינטראקציה | `--accent` / `--accent-bg` / `--on-accent` | #185fa5 / #e6f1fb / #fff | #5b9bdb / #16222f / #123151 |
| | `--focus` | = accent | = accent |
| משטחים | `--s0` / `--s1` / `--s2` | #faf9f6 / #f2f1ec / #fff | #191e26 / #14181e / #20272f |
| טקסט | `--text` / `--text-2` / `--muted` | #1f1f1c / #55544f / #6e6d68 | #eef1f5 / #b7bec8 / #8d94a0 |
| מסגרות | `--border` / `--border-strong` | rgba(0,0,0,.08) / .16 | rgba(255,255,255,.08) / .16 |
| סטטוס | `--ok` `--ok-bg` `--ok-border` | #3b6d11 / #eaf3de / rgba(59,109,17,.2) | #7cc653 / #1c2b16 / rgba(124,198,83,.35) |
| | `--warn` ... | #854f0b / #faeeda / rgba(133,79,11,.2) | #e0a842 / #2e2413 / rgba(224,168,66,.35) |
| | `--danger` ... | #a32d2d / #fcebeb / rgba(163,45,45,.2) | #e2685f / #301716 / rgba(226,104,95,.35) |
| | `--info` ... | #185fa5 / #e6f1fb / rgba(24,95,165,.2) | #5b9bdb / #16222f / rgba(91,155,219,.35) |
| | `--nego` ... | #5b4a86 / #eee9f6 / rgba(91,74,134,.2) | #a68fd9 / #211c30 / rgba(166,143,217,.35) |
| | `--on-danger` | #fff | #4e120e |
| סוגי קבצים | `--brand-pdf` / `--brand-image` | #c0392b / #9e104b | #b8532c / #dd6a95 |

שאר הסולמות זהים בשתי הערכות:

- גופן: `--font-sans` (Rubik), `--font-head` (Heebo). גדלים `--fs-h1` 21, `--fs-h2` 18, `--fs-h3` 16, `--fs-lg` 15, `--fs-base` 14, `--fs-sm` 13, `--fs-xs` 12, `--fs-2xs` 11. `--lh` 1.5, `--lh-tight` 1.2. משקלים `--fw-regular` 400 עד `--fw-bold` 700.
- ריווח: `--sp-1` 4, `--sp-2` 8, `--sp-3` 12, `--sp-4` 16, `--sp-5` 22, `--sp-6` 32.
- רדיוס: `--radius` 10 (כרטיסים), `--radius-sm` 7 (תגיות, טבעת מיקוד), `--radius-btn` 9, `--radius-pill` 999.
- צל: `--shadow-sm` (כרטיס במנוחה), `--shadow` (תפריט), `--shadow-md` (ריחוף), `--shadow-md-up` (סרגל פעולות), `--shadow-lg`, `--shadow-xl` (מודאל). בכהה הערכים כהים יותר כמו בקלייר.
- שכבות: `--z-sticky` 10, `--z-scrim` 40, `--z-modal` 50, `--z-toast` 70, `--z-tooltip` 80.
- גדלים: `--topbar-h` 60, `--content-max` 1440, `--icon-sm` 16, `--icon` 18, `--icon-lg` 22, `--focus-ring-w` 2, `--focus-ring-offset` 2, `--disabled-opacity` .5.
- תנועה: `--dur-fast` 120ms, `--dur` 180ms, `--dur-slow` 280ms, `--ease` cubic-bezier(.2,0,0,1). תחת `prefers-reduced-motion` הכל מתבטל.

הערכה הכהה מופעלת פעמיים, כמו בקלייר: `@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){...}}` ו-`:root[data-theme="dark"]{...}`.

### 2.2 טוקנים ייחודיים ל-MarcusRedact

**פריסה:** `--actionbar-h` 64px, `--content-w` 1120px, `--content-narrow` 680px, `--pane-docs-w` clamp(180px,16vw,240px), `--pane-findings-w` clamp(280px,24vw,340px), `--btn-h` 36 / `--btn-h-sm` 28 / `--btn-h-lg` 44, `--scrim`, `--viewer-bg` (= s1), `--page-paper` #fff, `--page-shadow`.

**נקודות מצב על הנייבי:** `--tb-ok` #7cc653 (8.1:1 על primary בהיר, 5.3:1 בכהה), `--tb-bad` #e2685f (5.1:1 / 3.4:1; נקודה בלבד, לצד מילה), `--tb-unknown` #7f8ba0.

**סימוני השחרה.** הסימונים מצוירים על תמונת העמוד, שהיא תמיד נייר לבן, ולכן ערכיהם זהים בבהיר ובכהה. הניגודיות נמדדה מול לבן; הדרישה לרכיב גרפי היא 3:1, וכולם עוברים בהרבה. המילוי שקוף מספיק כדי שהטקסט מתחת יישאר קריא בזמן הסקירה.

| מצב | מחלקה ב-app.js | קו | צבע קו | ניגודיות | מילוי |
|---|---|---|---|---|---|
| ודאי (מהכרטיס או ממה שהוזן) | `.ov.det.st-certain` | רציף 2px | `--mark-certain` #a32d2d | 7.1:1 | rgba(163,45,45,.26) |
| לבדיקה | `.ov.det.st-review` | מקווקו 2px | `--mark-review` #854f0b | 6.7:1 | rgba(224,168,66,.34) |
| הצעה | `.ov.det.st-suggested` | נקודות 2px | `--mark-suggested` #6e6d68 | 5.2:1 | rgba(110,109,104,.12) |
| ידני | `.ov.man` | כפול 3px | `--mark-manual` #5b4a86 | 7.6:1 | rgba(91,74,134,.24) |
| מבוטל (בכל מצב) | `.ov.off` | מקווקו 1px, בלי מילוי | `--mark-off` #6e6d68 | 5.2:1 | פסים אלכסוניים `--mark-off-hatch` |
| ריחוף / נבחר / הבהוב | `.ov:hover`, `.ov.hl`, `.ov.flash` | outline 3px, היסט 1px | `--mark-hl` #185fa5 | 6.5:1 | ללא שינוי |
| גרירה לסימון חדש | `.sel-rect` | מקווקו 2px | `--mark-draw` #185fa5 | 6.5:1 | rgba(24,95,165,.14) |

`.ov.off` גובר על כל מצב: `background:repeating-linear-gradient(135deg,var(--mark-off-hatch) 0 2px,transparent 2px 6px)`. כך מבוטל נראה אחרת מ"לבדיקה" גם בשחור-לבן. בערכה הכהה `--mark-hl` נשאר הכחול הבהיר, כי הוא נמצא על הנייר.

## 3. פריסת המעטפת

```
.app  (height:100vh; overflow:hidden; display:grid; grid-template-rows: var(--topbar-h) minmax(0,1fr))
├─ header.topbar                         60px
└─ main#main                             1fr, min-height:0
   └─ section.view.active               display:grid; grid-template-rows: minmax(0,1fr) var(--actionbar-h); height:100%
      ├─ .view-body                      overflow:auto  (או פריסה פנימית בסקירה)
      └─ footer.actionbar                64px, קבוע, הפעולה הראשית
```

- `html,body{height:100%;overflow:hidden}`. ה-`body` מקבל את המחלקה `.app` (או עוטף `div.app`). אין `position:fixed` לסרגל הפעולות; הוא שורת grid ולכן אף פעם לא מסתיר תוכן.
- `.view` לא פעיל: `display:none`. פעיל: `display:grid`. האנימציה: opacity בלבד, `--dur`.
- `.actionbar`: רקע `--s2`, `border-top:1px solid var(--border)`, `box-shadow:var(--shadow-md-up)`, ריפוד `0 var(--sp-5)`, flex. צד ההתחלה (ימין): סיכום או רמז. צד הסוף (שמאל): כפתורים, הראשי אחרון ובקצה. התוכן מיושר לאותו רוחב מקסימלי של תוכן המסך.
- `body.wide` (נשלט מ-app.js בסקירה) נשאר, ומשמעותו רק "בלי max-width ובלי ריפוד".

**מה נגלל בכל מסך:**

| מסך | `.view-body` | סרגל פעולות |
|---|---|---|
| קליטה | נגלל כולו; רשימת הקבצים הנבחרים נגללת בתוך עצמה (max-height 30vh) | `#run-hint` + `#btn-run` |
| עיבוד | הכרטיס ממורכז; היומן הטכני נגלל בתוכו | סטטוס + `#prog-back` / `#btn-err-back` / `#btn-err-settings` |
| סקירה | לא נגלל; שלוש עמודות, כל אחת נגללת לבד | `.gate-bar` הוא סרגל הפעולות |
| סיום | נגלל כשיש הרבה קבצים | `#btn-new` |
| מודאלים | רק `.modal-body` נגלל | `.modal-actions` קבוע |

**קנה מידה וגדלים** (כלל R2 ב-`design/RULES.md`)

כל הגדלים בטוקנים וב-`styles.css` הם ב-rem. `html{font-size:clamp(14px, min(12.14px + .268vw, 12.57px + .4286vh), 20px)}`
קובע את גודל הבסיס לפי רוחב החלון וגובהו יחד (הקטן מביניהם), כך שכל הממשק גדל ומתכווץ בבת אחת.
גדלי ה-px שמופיעים למטה בטבלאות הטוקנים הם הערך בבסיס 16px.

| מסך | אזור תוכן (CSS px) | בסיס rem | הערות |
|---|---|---|---|
| נייד 12" (1366x768, 125%) | 1093x535 | 15px | הגודל הקטן המחייב; צפיפות קומפקטית; שלבים לא פעילים מציגים מספר בלבד |
| נייד 12" (1920x1080, 150%) | 1280x657 | 15.4px | צפיפות קומפקטית |
| נייד 13" (1366x768) | 1366x697 | 15.5px | צפיפות קומפקטית |
| נייד 14" (1920x1080, 125%) | 1536x795 | 16.2px | |
| מסך 24" (1920x1080) | 1920x1009 | 16.9px | |
| מסך 27" (2560x1440) | 2560x1369 | 18.4px | תוכן מוגבל ל-`--content-w`, סקירה עד `--content-max` |
| מסך 30" (2560x1600) | 2560x1529 | 19px | הגודל הגדול המחייב |

- `@media (max-width:1180px)`: שלבים לא פעילים מציגים מספר בלבד (התווית נשארת ב-`title` וב-`aria-label`). `@media (max-width:1000px)`: `.brand-sub` מוסתר.
- `@media (max-height:740px)`: צפיפות קומפקטית (ריפוד קטן יותר בגוף המסך, dropzone נמוך, כרטיסי צד צפופים).
- `@media (max-width:980px)`: בקליטה עמודת הצד יורדת ל-17.5rem.
- רוחב תוכן מקסימלי: קליטה `--content-w` 70rem, עיבוד וסיום `--content-narrow` 42.5rem, סקירה עד `--content-max` 120rem.

## 4. רכיבים

### 4.1 סרגל עליון `.topbar`
- גובה `--topbar-h`, רקע `--primary`, טקסט `--on-primary`, ריפוד `0 var(--sp-4)`, grid של שלוש עמודות: `auto 1fr auto`.
- **מותג `.brand`:** אייקון `shield-lock` ב-`--icon-lg` בצבע `--on-primary`, כותרת "השחרת מסמכים" ב-Heebo `--fs-h3` `--fw-bold`, מתחתיה `.brand-sub` ב-`--fs-2xs` `--on-primary-muted` עם `.app-version` ב-`--font-mono` LTR.
- **שלבים `.flow`:** `ol` ממורכז, `gap:var(--sp-1)`. כל `li` גלולה בגובה 32, ריפוד `0 var(--sp-3)`, `--fs-sm`, צבע `--on-primary-muted`. `.f-num` עיגול 22px עם מסגרת `--on-primary-tint`. `li.active`: רקע `--on-primary-tint`, טקסט `--on-primary`, `.f-num` רקע `--on-primary` וטקסט `--primary`. `li.done`: טקסט `--on-primary-2`, `.f-num` מציג אייקון `check` במקום הספרה. `li.nav`: `cursor:pointer`, ריחוף רקע `--on-primary-tint`. בין שלבים אפשר קו מפריד 12px ב-`--on-primary-tint`.
- **תג חיבור `.badge`:** גלולה, ריפוד `var(--sp-1) var(--sp-3)`, `--fs-xs` `--fw-semibold`, רקע `--on-primary-tint`, טקסט `--on-primary-2`, `.dot` 8px. `.badge-ok .dot` `--tb-ok`, `.badge-bad .dot` `--tb-bad` וטקסט `--on-primary`, `.badge-unknown .dot` `--tb-unknown` עם פעימה. הסטטוס כתוב תמיד במילים, לא רק בנקודה.
- **`.icon-btn`:** 36x36, רדיוס `--radius-btn`, אייקון `--icon` ב-`--on-primary-2`, ריחוף רקע `--on-primary-tint` וטקסט `--on-primary`. `.icon-btn-danger:hover` רקע `--danger`, אייקון `--on-primary`. בתוך מודאל `.icon-btn` מקבל צבעי משטח: `--muted`, ריחוף `--s1`.

### 4.2 כפתורים `.btn`
- בסיס: `inline-flex`, `gap:var(--sp-2)`, גובה `--btn-h`, ריפוד `0 var(--sp-4)`, רדיוס `--radius-btn`, `--fs-base` `--fw-semibold`, מסגרת 1px, מעבר `--dur-fast`. אייקון `--icon-sm` לפני הטקסט; חץ "המשך" אחרי הטקסט.
- `.btn` (משני): רקע `--s2`, מסגרת `--border-strong`, טקסט `--text`; ריחוף רקע `--s0`.
- `.btn-primary` ו-`.btn-gold` (שם ישן שנשאר כי app.js פולט אותו): רקע `--primary`, טקסט `--on-primary`; ריחוף `--primary-hover`. ניגודיות 16.9:1 בבהיר, 11:1 בכהה.
- `.btn-accent`: רקע `--accent`, טקסט `--on-accent` (6.5:1 / 4.5:1). לפעולות משניות מודגשות, למשל "בחר קבצים" בתוך ה-dropzone.
- `.btn-outline`: רקע שקוף, מסגרת `--border-strong`, טקסט `--text`; ריחוף מסגרת `--accent`, טקסט `--accent`.
- `.btn-ghost`: בלי מסגרת, טקסט `--text-2`; ריחוף רקע `--s1`.
- `.btn-danger`: רקע `--danger`, טקסט `--on-danger`. `.btn-danger-outline`: מסגרת `--danger-border`, טקסט `--danger`, ריחוף רקע `--danger-bg`.
- `.btn-ok`: רקע `--ok-bg`, מסגרת `--ok-border`, טקסט `--ok`. `.btn-ok.is-done`: אייקון `circle-check-filled`, בלי שקיפות.
- גדלים: `.btn-sm` גובה `--btn-h-sm`, ריפוד `0 var(--sp-3)`, `--fs-sm`. `.btn-lg` גובה `--btn-h-lg`, ריפוד `0 var(--sp-5)`, `--fs-lg`. `.btn-block` רוחב מלא.
- `:disabled` שקיפות `--disabled-opacity`. כפתור ראשי מושבת תמיד מלווה ברמז טקסט ליד (`#run-hint`, `title` ב-`#btn-burn`).
- `.link-btn`: בלי רקע, `--accent`, `--fs-xs`, קו תחתון בריחוף. `.mini-btn`: 28x28, רקע `--s2`, מסגרת `--border-strong`, אייקון `--icon-sm`; `.mini-wide` רוחב אוטומטי עם ריפוד `0 var(--sp-2)`.

### 4.3 שדות קלט
- `input[type=text|password]`, `select`, `textarea`: רקע `--s2`, מסגרת `1px solid var(--border-strong)`, רדיוס `--radius-sm`, ריפוד `var(--sp-2) var(--sp-3)`, `--fs-base`, גובה 36 (חוץ מ-textarea). placeholder ב-`--muted`. פוקוס: מסגרת `--accent` וטבעת `--focus`. `textarea` `resize:vertical`.
- `.field`: תווית `--fs-xs` `--fw-medium` `--text-2`, רווח `--sp-1` מעל השדה, `margin-block:var(--sp-3)`. `.field-row` grid של שתי עמודות, `gap:var(--sp-3)`.
- שדות עם `dir="ltr"` מיושרים לימין ויזואלית (`text-align:end` לא נדרש; משאירים `dir`).
- `.chk`: flex, תיבת סימון 16px עם `accent-color:var(--accent)`. `.chk-strong`: רקע `--warn-bg`, מסגרת `--warn-border`, ריפוד `--sp-3`, `--fw-semibold`, לשער הצריבה.
- `.test-row`, `.test-status` (`.ok` ב-`--ok`, `.bad` ב-`--danger`), `.settings-status` `--fs-xs` `--muted`.

### 4.4 כרטיסים
- `.card`, `.side-card`, `.picked`, `.client-bar`, `.progress-card`, `.done-card`: רקע `--s2`, מסגרת `1px solid var(--border)`, רדיוס `--radius`, צל `--shadow-sm`, ריפוד `--sp-4`.
- `.side-h` / `.mc-h`: `--fs-sm` `--fw-semibold` `--text`, עם אייקון `--icon-sm` ב-`--muted`. `.opt` גלולה `--fs-2xs` `--muted` ברקע `--s1`. `.side-sub` `--fs-xs` `--text-2`.
- `.client-bar`: שורה אחת, `gap:var(--sp-3)`, אייקון `user`, `select` ברוחב 280, כפתורים `.btn-outline.btn-sm`. `.client-summary` שורה שנייה ב-`--fs-xs` `--muted`, מספרים LTR מבודדים.

### 4.5 Dropzone ורשימת קבצים
- `.dropzone`: מסגרת `2px dashed var(--border-strong)`, רדיוס `--radius`, רקע `--s0`, ריפוד `var(--sp-6) var(--sp-5)`, ממורכז. `.dz-icon` אייקון `file-upload` 40px ב-`--accent`. `.dz-title` Heebo `--fs-h2`. `.dz-sub` `--fs-sm` `--text-2`, רוחב עד 460. `.dz-buttons`: "בחר קבצים" `.btn-primary`, "בחר תיקייה" `.btn-outline`.
- `.dropzone.drag`: מסגרת `--accent` רציפה, רקע `--accent-bg`.
- `.picked`: כותרת `.picked-head` עם מונה (`tabular-nums`) ו-"נקה הכל". `#picked-list` נגלל, max-height 30vh. `.pf` שורה 32px: אייקון סוג קובץ (`file-type-pdf` ב-`--brand-pdf`, `photo` ב-`--brand-image`), שם `--fw-medium`, `.pf-path` `--font-mono` `--fs-2xs` `--muted` LTR עם ellipsis, `.pf-x` כפתור אייקון `x` 24px, ריחוף `--danger` על `--danger-bg`.

### 4.6 כרטיס מצב `.mode-card`
- `.mode-card.local`: רקע `--ok-bg`, מסגרת `--ok-border`, אייקון `building` ב-`--ok`. `.mode-card.remote`: רקע `--warn-bg`, מסגרת `--warn-border`, אייקון `cloud-lock` ב-`--warn`. טקסט `.side-sub` נשאר `--text-2`. `#mc-change` הוא `.link-btn`.

### 4.7 באנרים והודעות
מבנה אחיד: flex, אייקון `--icon-sm` בצבע הסטטוס בתחילת השורה, ריפוד `var(--sp-2) var(--sp-3)`, רדיוס `--radius-sm`, `--fs-sm`, טקסט `--text`, כותרת מודגשת בצבע הסטטוס.

| מחלקה | משפחה | אייקון |
|---|---|---|
| `.unmapped-warn`, `.error-card`, `.verify-banner.warn`, `.docs-confirm` | danger | `alert-triangle` |
| `.cloud-warn`, `.ocr-warn`, `.resume-banner` | warn | `cloud` / `alert-triangle` / `history` |
| `.info-note` | info | `info-circle` |
| `.verify-banner.ok` | ok | `shield-check` |
| `.update-banner` | info, מרחף | `download` |

- `.update-banner`: `position:fixed`, `inset-block-end:calc(var(--actionbar-h) + var(--sp-3))`, `inset-inline-start:var(--sp-4)`, רקע `--s2`, מסגרת `--info-border`, צל `--shadow-md`, `z-index:var(--z-toast)`. `.ub-cur` `--fs-xs` `--muted`. כך הוא לעולם לא מסתיר את סרגל הפעולות.
- `.chip`: גלולה `--fs-xs`, רקע `--s2`, מסגרת `--danger-border`, `unicode-bidi:plaintext`. `.chip-soft`: מסגרת `--border-strong`.
- `.hint`, `.vb-tip`: `--fs-xs` `--text-2`.

### 4.8 גלולות ותגים
- `.g-pill`: גלולה 28px, `--fs-sm` `--fw-semibold`, warn (`--warn-bg`, `--warn-border`, `--warn`). `.g-pill.ok`: משפחת ok עם אייקון `circle-check`.
- `.st-badge`: גלולה `--fs-2xs` `--fw-bold`, ריפוד `0 var(--sp-2)`, רקע שקוף. משקף את קו הסימון: `.st-certain` מסגרת רציפה `--danger` וטקסט `--danger`; `.st-review` מקווקו `--warn`; `.st-suggested` נקודות `--muted`. (סימון ידני מוצג כ"ודאי" ב-app.js.)
- `.doc-st`: גלולה `--fs-2xs`. `.redacted` ok, `.ocr` warn, `.failed` ו-`.missing` danger, כל אחת עם הטקסט מ-`DOC_ST_HE`.
- `.cnt`: גלולה `--fs-2xs` `--fw-bold`, רקע `--s1`, טקסט `--text-2`, `tabular-nums`.

### 4.9 לשוניות `.tabs`
- שורה עם `border-bottom:1px solid var(--border)`. `.tab`: ריפוד `var(--sp-2) var(--sp-4)`, `--fs-sm` `--fw-semibold` `--text-2`, אייקון `--icon-sm`. `.tab.active`: טקסט `--accent`, קו תחתון 2px `--accent`. `role="tab"` ו-`aria-selected` נשמרים.

### 4.10 מודאלים
- `.modal`: `position:fixed; inset:0`, רקע `--scrim`, `z-index:var(--z-modal)`, ממורכז, ריפוד `--sp-4`.
- `.modal-box`: grid `auto auto minmax(0,1fr) auto` (כותרת, לשוניות אם יש, גוף, פעולות), רקע `--s2`, רדיוס `--radius`, צל `--shadow-xl`, `max-height:calc(100vh - 2 * var(--sp-6))`, `overflow:hidden`. רוחבים: ברירת מחדל `min(520px,94vw)`, `.modal-confirm` 560, `.modal-wide` 680 בגובה `min(620px, 100vh - 64px)`, `.modal-docs` 880 בגובה `min(680px, 100vh - 64px)`.
- `.modal-head`: ריפוד `var(--sp-4) var(--sp-5)`, `h3` Heebo `--fs-h2`, `border-bottom:1px solid var(--border)`.
- `.modal-body`: `overflow-y:auto`, ריפוד `var(--sp-4) var(--sp-5)`. זה האזור היחיד שנגלל.
- `.modal-actions`: ריפוד `var(--sp-3) var(--sp-5)`, רקע `--s0`, `border-top:1px solid var(--border)`, flex עם הכפתור הראשי בקצה. `.settings-status` ו-`.docs-sel` דוחפים לתחילת השורה.
- אישור צריבה: כותרת עם אייקון `alert-triangle` ב-`--warn`, `.sum-table` (כותרות `--fs-xs` `--muted`, שורות 32px, מספרים ממורכזים `tabular-nums`), `.chk-strong`, ו-"צרוב עכשיו" `.btn-primary` עם אייקון `lock`.
- `.radio-cards`: grid שתי עמודות. `.radio-card` מסגרת `1px solid var(--border-strong)`, רדיוס `--radius`, ריפוד `--sp-3`. `.radio-card.sel`: מסגרת 2px `--accent`, רקע `--accent-bg`, ומעגל `circle-check-filled` בפינה. `.rc-title` עם אייקון `building` / `cloud-lock`.
- `.modal-sep`, `.ocr-head` (`--fs-sm` `--fw-semibold`), `.ocr-status` (`.ok` / `.bad`), `.ocr-envpath code` (`--font-mono` LTR), `#cloud-section.dim` (שקיפות `--disabled-opacity`).

### 4.11 הודעות קופצות `.toast`
- `position:fixed`, `inset-block-start:calc(var(--topbar-h) + var(--sp-3))`, ממורכז אופקית, רקע `--s2`, מסגרת `--border`, צל `--shadow-md`, רדיוס `--radius-pill`, ריפוד `var(--sp-2) var(--sp-4)`, `--fs-sm`, `z-index:var(--z-toast)`, max-width 560. `.toast.ok`: אייקון `circle-check` ב-`--ok` ומסגרת `--ok-border`. `.toast.err`: אייקון `alert-circle` ב-`--danger` ומסגרת `--danger-border`. `role="status"` / `aria-live="polite"`.

### 4.12 מסך עיבוד
- `.progress-card` ברוחב `--content-narrow`, ממורכז אנכית בתוך `.view-body`. `.spinner`: אייקון `loader-2` 40px ב-`--accent` מסתובב (או טבעת CSS במסגרת `--border-strong` עם קצה `--accent`).
- `.stages li`: 32px, `--fs-sm` `--muted`; `.s-dot` עיגול 12px במסגרת `--border-strong`. `.active`: טקסט `--text` `--fw-semibold`, נקודה `--accent` פועמת. `.done`: טקסט `--ok`, נקודה מוחלפת באייקון `check`.
- `.tech-log summary` `--fs-xs` `--muted`. `.log`: רקע `--s0`, מסגרת `--border`, `--font-mono` `--fs-xs`, גובה 200, `unicode-bidi:plaintext`. `.l-stage` `--accent` מודגש, `.l-err` `--danger`. `.log-full` מלא בגובה המודאל.

### 4.13 מסך הסקירה (שלוש עמודות)
- `.review-layout`: grid `var(--pane-docs-w) minmax(0,1fr) var(--pane-findings-w)`, `height:100%`, `min-height:0`. ב-RTL רשימת המסמכים בימין והממצאים בשמאל. כל עמודה `min-height:0` ו-`overflow` משלה.
- `.pane-h`: 40px, `--fs-xs` `--fw-bold` `--text-2`, מונה ב-`--muted`, `border-bottom:1px solid var(--border)`, דביק.
- **רשימת מסמכים `.doc-nav`:** רקע `--s0`, `border-inline-end:1px solid var(--border)`. `.doc-item`: כרטיס `--s2`, מסגרת `--border`, רדיוס `--radius-sm`, ריפוד `--sp-2`. `.di-name` `--fs-sm` `--fw-semibold` ellipsis; `.di-meta` `--fs-2xs` `--muted`; `.di-state` `--fs-2xs` עם אייקון `clock` ב-`--warn`, ו-`.doc-item.ok .di-state` עם `circle-check` ב-`--ok`. `.doc-item.cur`: מסגרת `--accent`, רקע `--accent-bg`, פס 3px `--accent` בצד ההתחלה (`box-shadow:inset -3px 0 0` ב-RTL, או `border-inline-start`).
- **צופה `.viewer`:** רקע `--viewer-bg`. `.viewer-bar` 44px, רקע `--s2`, `border-bottom`. `.vb-title` `--fs-sm` `--fw-semibold`. `.vb-tools`: `#btn-log`, ופקדי זום (`zoom-out`, `#zoom-val` `tabular-nums`, `zoom-in`, `arrows-horizontal`). `.vb-hint` עם אייקון `marquee-2`. `#doc-warns` ריפוד `var(--sp-2) var(--sp-4) 0`, הודעות לפי 4.7.
- `.pages`: נגלל, ריפוד `--sp-4`, `gap:var(--sp-4)`. `.page-num` `--fs-2xs` `--muted`. `.page-inner`: רקע `--page-paper`, צל `--page-shadow`, רדיוס 2px. `.draw-layer` `cursor:crosshair`. סימונים לפי 2.2; `.ov` ברדיוס 2px ובמעבר `--dur-fast`.
- **מקרא סימונים:** שורה קטנה בתחתית `.viewer-bar` או ב-`title` של `.vb-hint`: חמש דוגמיות 14x10 בסגנונות הקו, עם המילים ודאי / לבדיקה / הצעה / ידני / מבוטל.
- **ממצאים `.findings`:** רקע `--s0`, `border-inline-start`. `.pane-tools` שני `.link-btn`. `.boxlist` נגלל. `.cat-h`: `--fs-xs` `--fw-bold` `--text-2`, אייקון קטגוריה, `.cat-n` מונה. `.box-item` שורה 32px, ריחוף `--s1`; `.val` `--fs-sm` `unicode-bidi:plaintext`; `.box-item.off .val` `--muted` עם קו חוצה. `.pg` גלולת עמוד `--fs-2xs` `--muted`, ריחוף `--accent`; `.pg.exp` עם `chevron-down`. `.occ` הזחה `--sp-5` וקו `--border-strong` בצד ההתחלה; `.box-item.sub` 28px `--fs-xs`. `.all-docs` ו-`.case-all` `.link-btn` בהזחה של 28px, `.case-all` עם אייקון `repeat`. `.empty` ממורכז `--muted`.
- `.add-term`: `border-top`, ריפוד `--sp-3`, `.add-row` שדה + `.btn-outline.btn-sm`. `#btn-doc-ok` `.btn-ok.btn-block` בתחתית העמודה, תמיד גלוי (העמודה היא grid `auto minmax(0,1fr) auto auto`).

### 4.14 סרגל השער `.gate-bar`
- זה ה-`.actionbar` של מסך הסקירה: לא `fixed`, שורת grid של `.view`. `.gate-summary`: `.g-pill`, "**N** סימונים יושחרו" (`tabular-nums`), ו-`.muted` לבוטלו. `.gate-actions`: `#btn-cancel` `.btn-ghost`, `#btn-burn` `.btn-primary.btn-lg` עם אייקון `lock`. כשמושבת, ה-`title` מוצג גם כרמז `--fs-xs` ליד הכפתור.

### 4.15 מסך סיום
- `.done-card` ברוחב `--content-narrow`. `.done-icon`: עיגול 56px, רקע `--ok-bg`, מסגרת `--ok-border`, אייקון `shield-check` 28px ב-`--ok`. כותרת Heebo `--fs-h1`. `.verify-banner` לפי 4.7.
- `#done-files .df`: שורה 44px, רקע `--s0`, מסגרת `--border`, רדיוס `--radius-sm`. `.df-name` אייקון `file-type-pdf` + שם LTR מבודד עם ellipsis. `.df-act`: "פתח" `.btn-sm.btn-primary` (`external-link`), "הצג בתיקייה" `.btn-sm.btn-outline` (`folder-search`).
- `#btn-new` עובר לסרגל הפעולות, `.btn-primary` עם אייקון `file-plus`.

### 4.16 טבלת מסמכים קיימים
- `.docs-head` דביק בראש `.modal-body`: "בחר הכל" ומונה. `.doc-row`: 52px, `border-bottom:1px solid var(--border)`, ריחוף `--s0`. `.doc-name` `--fw-semibold` ellipsis; `.doc-meta` `--fs-2xs` `--muted` עם `.doc-st` בראשה. `.doc-act` כפתורי `.btn-sm`: "פתח מושחר" `.btn-primary`, "הצג בתיקייה" `.btn-ghost` עם `folder-search` בלבד (ו-`aria-label`).
- `.docs-confirm` משפחת danger, `ul` נגללת עד 120px, `.docs-confirm-act` עם `.btn-ghost` ו-`.btn-danger`. `.docs-empty` ממורכז עם אייקון `folder-off` ב-`--muted`.
- פעולות: `.docs-sel` מונה, `#btn-docs-delete` `.btn-danger-outline` (`trash`), `#btn-docs-rerun` `.btn-primary` (`refresh`).

### 4.17 כיסוי מחלקות שנפלטות מ-app.js
כל מחלקה ברשימה מקבלת סגנון במערכת החדשה; אסור למחוק אף אחת: `hidden`, `active`, `done`, `nav`, `wide`, `drag`, `sel`, `dim`, `off`, `hl`, `flash`, `cur`, `ok`, `is-done`, `badge-ok/-bad/-unknown`, `mode-card local/remote`, `mc-h`, `side-sub`, `link-btn`, `pf`, `pf-path`, `pf-x`, `doc-item`, `di-name/-meta/-state`, `unmapped-warn`, `cloud-warn`, `info-note`, `chip`, `chip-soft`, `muted`, `page-wrap`, `page-num`, `page-inner`, `draw-layer`, `ov det st-certain/st-review/st-suggested`, `ov man`, `ov off`, `sel-rect`, `st-badge st-*`, `empty`, `cat-group`, `cat-h`, `cat-cb`, `cat-n`, `val-group`, `box-item`, `box-item sub`, `g-cb`, `o-cb`, `val`, `cnt`, `pg`, `pg exp`, `all-docs`, `case-all`, `occ`, `g-pill`, `sum-table`, `df`, `df-name`, `df-act`, `verify-banner ok/warn`, `vb-tip`, `update-banner`, `ub-cur`, `toast ok/err`, `ocr-status ok/bad`, `test-status ok/bad`, `l-stage`, `l-err`, `doc-row`, `doc-main`, `doc-name`, `doc-meta`, `doc-st redacted/ocr/failed/missing`, `doc-act`, `docs-empty`, `icon-btn`, `btn btn-sm btn-gold/-outline/-ghost`.

## 5. אייקונים (Tabler, SVG מוטמע)

כל אייקון מוטמע כ-`<svg class="i"><use href="#i-NAME"/></svg>` מתוך sprite אחד בראש `index.html` (או פונקציית `icon(name)` ב-app.js שמחזירה את אותו markup). `stroke-width` 1.75, `stroke="currentColor"`, גודל `--icon` כברירת מחדל. אייקון עם משמעות בלבד מקבל `aria-hidden="true"` ולצידו טקסט או `aria-label`. האמוג'י הקיימים ב-app.js (⚠️ ℹ️ ☁️ 🔁 📄 📁 🗑 ✓ ▾ 🔒) מוחלפים בקריאה ל-`icon()`.

| מקום | אייקון |
|---|---|
| מותג, favicon | `shield-lock` |
| הגדרות / סגירה | `settings` / `x` |
| שלב שהושלם, תוצאה תקינה | `check`, `circle-check` |
| תג חיבור | `plug-connected`, `plug-connected-x`, `loader-2` |
| מצב מקומי / מרוחק | `building` / `cloud-lock` |
| לקוח, לקוח חדש, עריכת כרטיס, מסמכים קיימים | `user`, `user-plus`, `id-badge-2`, `folder-open` |
| dropzone, בחר קבצים, בחר תיקייה | `file-upload`, `files`, `folder` |
| קובץ PDF / תמונה / הסרה | `file-type-pdf`, `photo`, `x` |
| שמות להסתרה / לא להסתיר | `eye-off` / `eye` |
| המשך (ב-RTL החץ שמאלה) / חזרה | `arrow-left` / `arrow-right` |
| חזרה לסקירה פתוחה | `history` |
| שלבי עיבוד: ממתין / פעיל / הושלם / שגיאה | `circle-dashed` / `loader-2` / `circle-check` / `alert-triangle` |
| יומן טכני, העתקה | `terminal-2`, `copy` |
| זום | `zoom-out`, `zoom-in`, `arrows-horizontal` |
| הוספת סימון בגרירה | `marquee-2` |
| מסמך נבדק / ממתין / אזהרה | `circle-check` / `clock` / `alert-triangle` |
| קטגוריות: שם, ת"ז, טלפון, דוא"ל, כתובת, חשבון בנק, תאריך, מספר תיק, רכב, אחר | `user`, `id`, `phone`, `mail`, `map-pin`, `building-bank`, `calendar`, `hash`, `car`, `tag` |
| הרחבת הופעות | `chevron-down` |
| השחר בכל מסמכי התיק / החל בכל המסמכים | `repeat` / `copy-check` |
| הוסף וזהה שוב | `search` |
| סיימתי לבדוק | `circle-check` (ממולא כשהושלם: `circle-check-filled`) |
| צריבה / ביטול | `lock` / `x` |
| אימות הצליח / אזהרה / מידע / ענן | `shield-check` / `alert-triangle` / `info-circle` / `cloud` |
| פתח קובץ / הצג בתיקייה / השחרה נוספת | `external-link` / `folder-search` / `file-plus` |
| מחיקה / השחר מחדש / אין מסמכים | `trash` / `refresh` / `folder-off` |
| לשוניות הגדרות: זיהוי / OCR / עדכונים | `radar` / `text-recognition` / `download` |
| מפתח API, בדיקת חיבור | `key`, `plug` |
| הודעות קופצות | `circle-check`, `alert-circle`, `info-circle` |

## 6. גופנים

- **Rubik** (גוף) ו-**Heebo** (כותרות), שניהם variable, woff2, תת-קבוצות hebrew ו-latin בנפרד עם `unicode-range`. ארבעה קבצים ב-`web/fonts/`:
  `rubik-hebrew-wght-normal.woff2`, `rubik-latin-wght-normal.woff2`, `heebo-hebrew-wght-normal.woff2`, `heebo-latin-wght-normal.woff2`.
- מקור: חבילות `@fontsource-variable/rubik` ו-`@fontsource-variable/heebo` (רישיון OFL; לשמור את `OFL.txt` לצד הקבצים). מורידים פעם אחת בזמן הפיתוח, מכניסים לריפו, ובזמן ריצה אין שום קריאה לרשת.
- טווחי משקל: Rubik 300 עד 900, Heebo 100 עד 900. בפועל משתמשים רק ב-400, 500, 600, 700.
- `font-display:swap`; נפילה ל-`system-ui, "Segoe UI", Arial`. אין צורך באיטליק.
- מונו (יומן, גרסה, נתיבים): `--font-mono` = Cascadia Mono / Consolas, גופני מערכת של Windows, בלי קובץ.
- הגדרות ה-`@font-face` כבר כתובות בראש `design/tokens/tokens.css`; בהעברה ל-`web/` הנתיב `fonts/...` יחסי לקובץ ה-CSS.
