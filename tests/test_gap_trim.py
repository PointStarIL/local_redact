# -*- coding: utf-8 -*-
"""מסגרת לא נמתחת על רווח גדול בשורה (נמען + תאריך באותה שורת OCR)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend", "engine", "redact", "scripts"))
from _common import find_entity_spans, trim_gap_edges, _bbox  # noqa: E402


def w(text, left, width, top=100, height=20):
    return {"text": text, "left": left, "top": top, "width": width, "height": height, "conf": 90, "page": 1}


def test_trim_noise_far_left():
    # "17" ו"ד" (רעש) רחוקים משמאל; "בושם 1 דירה 2" צפופים מימין
    line = [w("17", 340, 20), w("ד", 425, 8), w("2", 760, 10), w("דירה", 775, 40),
            w("1", 820, 10), w("בושם", 835, 45)]
    spans = find_entity_spans("בושם 1 דירה 2", [line])
    assert spans, spans
    li, i, j = spans[0]
    box = _bbox(line[i:j + 1])
    assert box["left"] >= 760, box


def test_trim_keeps_tight_span():
    line = [w("a", 0, 10), w("b", 15, 10), w("c", 30, 10)]
    assert trim_gap_edges(line, 0, 2) == (0, 2)


if __name__ == "__main__":
    test_trim_noise_far_left(); test_trim_keeps_tight_span(); print("OK")
