#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sanitize.py — חיטוי מקומי של טקסט לפני שליחה לשרת זיהוי מרוחק.

רץ רק כש-REDACT_REMOTE=1. מה שהוא מחליף בתגיות:
  1. מזהים וודאיים (ת"ז עם ספרת ביקורת תקינה, טלפון, דוא"ל, IBAN, אשראי, לוחית רישוי)
  2. שמות/מונחים שהמשתמש הזין ידנית (names.txt) — כולל צורות עם אותיות שימוש (ה/ל/מ/ב/כ/ש/ו)

הערכים עצמם אינם נשלחים. ההשחרה בפועל על המסמך נעשית מקומית (regex + names ב-map_boxes),
כך שהחלפה בתגית אינה פוגעת בכיסוי — היא רק מצמצמת את מה שיוצא מהמחשב.

הערה משפטית: טקסט שעבר חיטוי עדיין עשוי להיחשב מידע אישי אם אפשר לזהות אדם מההקשר.
החיטוי מצמצם חשיפה; אינו הופך את הטקסט לאנונימי.
"""

import re

from map_boxes import (
    PHONE_RE, EMAIL_RE, IBAN_RE, CREDIT_RE, PLATE_RE, ID_CANDIDATE_RE,
    israeli_id_valid,
)

TAG_RE = re.compile(r"\[(?:[א-תA-Z\"׳״ ]+)(?:-\d+)?\]")

# אותיות שימוש שיכולות להידבק לתחילת מילה בעברית
_PREFIX = "[והלמבכש]{0,3}"


def has_tag(text):
    """True אם הטקסט הוא תגית חיטוי (או מכיל אחת). ישות כזו אינה ערך אמיתי."""
    return bool(TAG_RE.search(text or ""))


class Sanitizer:
    def __init__(self, names=None):
        self._names = []
        seen = set()
        for n in names or []:
            n = (n or "").strip()
            if len(n) >= 2 and n not in seen:
                seen.add(n)
                self._names.append(n)
        # ארוך קודם, כדי ש"דוד כהן לוי" לא יפוצל ל"דוד כהן" + שארית
        self._names.sort(key=len, reverse=True)
        self._name_res = [
            (re.compile(r"(?<!\w)(?P<p>" + _PREFIX + r")" +
                        re.escape(n).replace(r"\ ", r"\s+") + r"(?!\w)"), i + 1)
            for i, n in enumerate(self._names)
        ]
        self.stats = {}

    def _bump(self, key):
        self.stats[key] = self.stats.get(key, 0) + 1

    def sanitize(self, text):
        if not text:
            return text

        # שמות שהוזנו — לפני המזהים כדי שלא נפגע במספרים שבתוך שם
        for rx, idx in self._name_res:
            def _sub(m, idx=idx):
                self._bump("name")
                return f"{m.group('p')}[שם-{idx}]"
            text = rx.sub(_sub, text)

        def sub_with(rx, tag, key, validator=None):
            nonlocal text

            def _f(m):
                if validator and not validator(m.group(0)):
                    return m.group(0)
                self._bump(key)
                return tag
            text = rx.sub(_f, text)

        sub_with(EMAIL_RE, "[דוא\"ל]", "email")
        sub_with(IBAN_RE, "[חשבון]", "account")
        sub_with(CREDIT_RE, "[אשראי]", "account")
        sub_with(PHONE_RE, "[טלפון]", "phone")
        sub_with(PLATE_RE, "[רכב]", "plate")
        sub_with(ID_CANDIDATE_RE, "[ת\"ז]", "id", validator=israeli_id_valid)
        return text
