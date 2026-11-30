# דוח השחרה על מסמכי הדמה

נוצר ע"י `eval/eval_quality.py`. כל המסמכים והפרטים בדויים.

### מנוע: names

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision |
|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 44% | 0 | 100% | 27% | 17% | 100% | 16% | 87% |
| סריקה טובה | 39% | 1 | 82% | 27% | 17% | 95% | 16% | 86% |
| סריקה גרועה | 18% | 6 | 35% | 9% | 13% | 61% | 9% | 89% |
| פקס | 11% | 2 | 12% | 14% | 9% | 44% | 0% | 100% |
| כתב יד | 27% | 1 | 94% | 5% | 0% | 40% | 9% | 86% |
| סה"כ | 28% | 10 | 65% | 16% | 11% | 68% | 10% | 88% |

<details><summary>פספוסים (names)</summary>

- 01_nii_appeal / דיגיטלי: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדס שקד` (name, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / פקס: `031258742` (id, pattern) — OCR לא קרא
- 01_nii_appeal / פקס: `הדקל 17, רמת גן` (address, context) — OCR לא קרא
- 01_nii_appeal / פקס: `052-5550147` (phone, pattern) — OCR לא קרא
- 01_nii_appeal / פקס: `alon.shaked@example.com` (email, pattern) — לא זוהה
- 01_nii_appeal / פקס: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / פקס: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / פקס: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / פקס: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / פקס: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / כתב יד: `אלון שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הדקל 17, רמת גן` (address, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הובלות הצפון הדמיונית בע"מ` (employer, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `אורי` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `אלון` (name, ambig) — OCR לא קרא
- 01_nii_appeal / סריקה טובה: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / סריקה טובה: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / סריקה טובה: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה טובה: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / סריקה טובה: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה טובה: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `alon.shaked@example.com` (email, pattern) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / סריקה גרועה: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / סריקה גרועה: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `אלון` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `שד' הנשיא 88 דירה 4, חיפה` (address, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `מאפיית לחם הבית הדמיונית בע"מ` (employer, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `למיכל` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `אברהמי-כץ` (name, ambig) — לא זוהה
- 02_labor_claim / פקס: `מיכל אברהמי-כץ` (name, context) — OCR לא קרא
- … ועוד 184

</details>

### מנוע: regex

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision |
|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 27% | 0 | 100% | 0% | 0% | 100% | 9% | 85% |
| סריקה טובה | 23% | 1 | 82% | 0% | 0% | 95% | 9% | 83% |
| סריקה גרועה | 10% | 3 | 35% | 0% | 0% | 61% | 3% | 90% |
| פקס | 3% | 2 | 12% | 0% | 0% | 44% | 0% | 100% |
| כתב יד | 26% | 1 | 94% | 0% | 0% | 40% | 9% | 85% |
| סה"כ | 18% | 7 | 65% | 0% | 0% | 68% | 6% | 86% |

<details><summary>פספוסים (regex)</summary>

- 01_nii_appeal / דיגיטלי: `אלון שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדס שקד` (name, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / פקס: `אלון שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / פקס: `031258742` (id, pattern) — OCR לא קרא
- 01_nii_appeal / פקס: `הדקל 17, רמת גן` (address, context) — OCR לא קרא
- 01_nii_appeal / פקס: `052-5550147` (phone, pattern) — OCR לא קרא
- 01_nii_appeal / פקס: `alon.shaked@example.com` (email, pattern) — לא זוהה
- 01_nii_appeal / פקס: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / פקס: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / פקס: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / פקס: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / פקס: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / כתב יד: `אלון שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הדקל 17, רמת גן` (address, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הובלות הצפון הדמיונית בע"מ` (employer, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / כתב יד: `אורי` (name, ambig) — OCR לא קרא
- 01_nii_appeal / כתב יד: `אלון` (name, ambig) — OCR לא קרא
- 01_nii_appeal / סריקה טובה: `אלון שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה טובה: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / סריקה טובה: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / סריקה טובה: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה טובה: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / סריקה טובה: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה טובה: `אלון` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `אלון שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `alon.shaked@example.com` (email, pattern) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `שקד` (name, ambig) — OCR לא קרא
- 01_nii_appeal / סריקה גרועה: `הדס שקד` (name, context) — OCR לא קרא
- 01_nii_appeal / סריקה גרועה: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / סריקה גרועה: `אלון` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `מיכל אברהמי-כץ` (name, context) — לא זוהה
- … ועוד 215

</details>
