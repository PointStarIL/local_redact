# דוח השחרה על מסמכי הדמה

נוצר ע"י `eval/eval_quality.py`. כל המסמכים והפרטים בדויים.

### מנוע: card

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision | לבדיקה |
|---|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 67% | 7 | 91% | 58% | 55% | 100% | 25% | 78% | 4.3 |
| סה"כ | 67% | 7 | 91% | 58% | 55% | 100% | 25% | 78% | 4.3 |

<details><summary>פספוסים (card)</summary>

- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — כוסה חלקית
- 01_nii_appeal / דיגיטלי: `הדס שקד` (name, context) — כוסה חלקית
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `מאפיית לחם הבית הדמיונית בע"מ` (employer, context) — לא זוהה
- 03_affidavit / דיגיטלי: `ליאת` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `גפן` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `וים` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי טל` (name, context) — כוסה חלקית
- 03_affidavit / דיגיטלי: `שחרי` (name, ambig) — כוסה חלקית
- 03_affidavit / דיגיטלי: `רועי` (name, ambig) — לא זוהה
- 04_hearing_en / דיגיטלי: `C4K7P2M91` (passport, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `נובה-בייט מערכות הדמיונית בע"מ` (employer, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `Mr. Rosenfeld` (name, ambig) — כוסה חלקית
- 05_medical / דיגיטלי: `7720146` (member_id, context) — לא זוהה
- 05_medical / דיגיטלי: `לאורית` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `במוסך עוזיאל ובניו` (employer, context) — כוסה חלקית
- 06_power_of_attorney / דיגיטלי: `עידו שמש` (name, context) — כוסה חלקית
- 06_power_of_attorney / דיגיטלי: `10-912-34567890` (account, context) — לא זוהה
- 07_protocol / דיגיטלי: `סימה` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `אביב` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `שמחה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `נועה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `054-5557716` (phone, pattern) — לא זוהה
- 08_nii_committee / דיגיטלי: `ים` (name, ambig) — לא זוהה
- 09_employer_letter / דיגיטלי: `050-5559921` (phone, pattern) — לא זוהה

</details>

### מנוע: names

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision | לבדיקה |
|---|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 45% | 0 | 100% | 29% | 16% | 100% | 12% | 85% | 3.2 |
| סה"כ | 45% | 0 | 100% | 29% | 16% | 100% | 12% | 85% | 3.2 |

<details><summary>פספוסים (names)</summary>

- 01_nii_appeal / דיגיטלי: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדס שקד` (name, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אלון` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `שד' הנשיא 88 דירה 4, חיפה` (address, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `מאפיית לחם הבית הדמיונית בע"מ` (employer, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `למיכל` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `אברהמי-כץ` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `ליאת` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `גפן` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `וים` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `ברחוב השקמה 5, כפר סבא` (address, context) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי טל` (name, context) — לא זוהה
- 03_affidavit / דיגיטלי: `שחרי` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `שחר` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי` (name, ambig) — לא זוהה
- 04_hearing_en / דיגיטלי: `C4K7P2M91` (passport, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `נובה-בייט מערכות הדמיונית בע"מ` (employer, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `Mr. Rosenfeld` (name, ambig) — לא זוהה
- 04_hearing_en / דיגיטלי: `דניאל` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `7720146` (member_id, context) — לא זוהה
- 05_medical / דיגיטלי: `מושב בית עזרא, משק 23` (address, context) — לא זוהה
- 05_medical / דיגיטלי: `לאורית` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `במוסך עוזיאל ובניו` (employer, context) — לא זוהה
- 05_medical / דיגיטלי: `ברק` (name, ambig) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `מרחוב הרימון 9, באר שבע` (address, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `עידו שמש` (name, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `10-912-34567890` (account, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `רונית` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `אורן` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `ברחוב העצמאות 40 דירה 12, אשדוד` (address, context) — לא זוהה
- 07_protocol / דיגיטלי: `סימה` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `אביב` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `רחוב הגפן 12, נתניה` (address, context) — לא זוהה
- 08_nii_committee / דיגיטלי: `שמחה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `נועה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `כהן` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `אור` (name, ambig) — לא זוהה
- … ועוד 3

</details>

### מנוע: regex

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision | לבדיקה |
|---|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 29% | 0 | 100% | 0% | 0% | 100% | 12% | 79% | 3.2 |
| סה"כ | 29% | 0 | 100% | 0% | 0% | 100% | 12% | 79% | 3.2 |

<details><summary>פספוסים (regex)</summary>

- 01_nii_appeal / דיגיטלי: `אלון שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדקל 17, רמת גן` (address, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `הדס שקד` (name, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אלון` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `מיכל אברהמי-כץ` (name, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `שד' הנשיא 88 דירה 4, חיפה` (address, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `מאפיית לחם הבית הדמיונית בע"מ` (employer, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `למיכל` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `אברהמי-כץ` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `שחר טל` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `ליאת` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `גפן` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `וים` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `ברחוב השקמה 5, כפר סבא` (address, context) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי טל` (name, context) — לא זוהה
- 03_affidavit / דיגיטלי: `שחרי` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `שחר` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `שחר טל` (name, context) — לא זוהה
- 03_affidavit / דיגיטלי: `שחר טל` (name, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `דניאל רוזנפלד` (name, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `Daniel Rosenfeld` (name, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `C4K7P2M91` (passport, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `נובה-בייט מערכות הדמיונית בע"מ` (employer, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `Mr. Rosenfeld` (name, ambig) — לא זוהה
- 04_hearing_en / דיגיטלי: `דניאל` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `ברק עוזיאל` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `7720146` (member_id, context) — לא זוהה
- 05_medical / דיגיטלי: `מושב בית עזרא, משק 23` (address, context) — לא זוהה
- 05_medical / דיגיטלי: `לאורית` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `במוסך עוזיאל ובניו` (employer, context) — לא זוהה
- 05_medical / דיגיטלי: `ברק` (name, ambig) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `רונית שמש` (name, ambig) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `מרחוב הרימון 9, באר שבע` (address, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `עידו שמש` (name, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `10-912-34567890` (account, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `רונית` (name, ambig) — לא זוהה
- … ועוד 15

</details>


### מנוע: llm-remote+card

| איכות | recall | חלקי | pattern | context | ambig | OCR קרא נכון | השחרת-יתר | precision | לבדיקה |
|---|---|---|---|---|---|---|---|---|---|
| דיגיטלי | 69% | 0 | 91% | 75% | 48% | 100% | 6% | 89% | 1.8 |
| סה"כ | 69% | 0 | 91% | 75% | 48% | 100% | 6% | 89% | 1.8 |

<details><summary>פספוסים (llm-remote+card)</summary>

- 01_nii_appeal / דיגיטלי: `הובלות הצפון הדמיונית בע"מ` (employer, context) — לא זוהה
- 01_nii_appeal / דיגיטלי: `שקד` (name, ambig) — לא זוהה
- 01_nii_appeal / דיגיטלי: `אורי` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `מאפיית לחם הבית הדמיונית בע"מ` (employer, context) — לא זוהה
- 02_labor_claim / דיגיטלי: `למיכל` (name, ambig) — לא זוהה
- 02_labor_claim / דיגיטלי: `אברהמי-כץ` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `וים` (name, ambig) — לא זוהה
- 03_affidavit / דיגיטלי: `רועי` (name, ambig) — לא זוהה
- 04_hearing_en / דיגיטלי: `נובה-בייט מערכות הדמיונית בע"מ` (employer, context) — לא זוהה
- 04_hearing_en / דיגיטלי: `Mr. Rosenfeld` (name, ambig) — לא זוהה
- 05_medical / דיגיטלי: `במוסך עוזיאל ובניו` (employer, context) — לא זוהה
- 05_medical / דיגיטלי: `ברק` (name, ambig) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `עידו שמש` (name, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `10-912-34567890` (account, context) — לא זוהה
- 06_power_of_attorney / דיגיטלי: `רונית` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `אורן` (name, ambig) — לא זוהה
- 07_protocol / דיגיטלי: `אביב` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `שמחה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `נועה` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `054-5557716` (phone, pattern) — לא זוהה
- 08_nii_committee / דיגיטלי: `כהן` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `אור` (name, ambig) — לא זוהה
- 08_nii_committee / דיגיטלי: `ים` (name, ambig) — לא זוהה
- 09_employer_letter / דיגיטלי: `050-5559921` (phone, pattern) — לא זוהה

</details>
