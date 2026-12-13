# -*- coding: utf-8 -*-
r"""חזרה למסך הסקירה אחרי צריבה, בלי OCR ובלי זיהוי חוזרים (core.reopen_review).

הרצה:  .venv\Scripts\python.exe -m pytest tests\test_reopen_review.py
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP          # לפני import של core

from backend import core, documents as dm  # noqa: E402

PLAN = {"key": "", "engine": "regex", "unmapped": ["משה"], "pages": {"1": [
    {"left": 10, "top": 10, "width": 50, "height": 12, "category": "NAME", "value": "דנה", "status": "certain"},
    {"left": 80, "top": 10, "width": 40, "height": 12, "category": "PHONE", "value": "050", "status": "review"},
    {"left": 10, "top": 40, "width": 30, "height": 12, "category": "DATE", "value": "1.1", "status": "suggested"},
]}}


def _job(job_id, fn="מסמך.pdf"):
    job = core.new_job(job_id)
    key = dm._doc_key(fn)
    kd = os.path.join(job.out, key)
    os.makedirs(os.path.join(kd, "pages"))
    with open(os.path.join(kd, "pages", "page_0001.png"), "wb") as f:
        f.write(b"\x89PNG" + b"0" * 100)
    with open(os.path.join(kd, "words.tsv"), "w", encoding="utf-8") as f:
        f.write("page\tleft\ttop\twidth\theight\tconf\ttext\n1\t10\t10\t50\t12\t90\tדנה\n")
    plan = dict(PLAN, key=key)
    with open(os.path.join(kd, "redaction_plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False)
    dm._write_manifest(job.out, {"root": job.input, "documents": [
        {"key": key, "filename": fn, "rel_path": fn, "pages": 1, "ocr": {"method": "tesseract"}}]})
    with open(os.path.join(job.dir, "names.txt"), "w", encoding="utf-8") as f:
        f.write("דנה\n")
    return job, key


def _plan(job, key):
    with open(os.path.join(job.out, key, "redaction_plan.json"), encoding="utf-8") as f:
        return json.load(f)


def test_reopen_after_burn_restores_review_state():
    job, key = _job("2000000000001")
    job.client_id = "c1"
    job.docs = core._collect_preview(job)
    manual = core.add_manual_box(job, key, 1, 10, 60, 20, 10, "ידני")
    excluded = [f"D:{key}:1:1", f"D:{key}:1:2"]       # ביטול טלפון; ההצעה נשארת לא מסומנת
    core._finalize_plan(job, excluded)

    final = _plan(job, key)
    assert "unmapped" not in final
    assert [b["category"] for b in final["pages"]["1"]] == ["NAME", "MANUAL"]

    # האפליקציה הופעלה מחדש: המשימה נטענת מהדיסק
    core.JOBS.pop(job.id)
    again = core.load_job(job.id)
    assert again is not None and again.client_id == "c1"
    res = core.reopen_review(again)

    assert _plan(again, key)["unmapped"] == ["משה"]           # תוכנית הסקירה חזרה
    boxes = res["docs"][0]["boxes"]
    assert [b["category"] for b in boxes] == ["NAME", "PHONE", "DATE", "MANUAL"]  # בלי כפילות
    assert manual["id"] in {b["id"] for b in boxes}
    assert sorted(res["excluded"]) == sorted(excluded)
    assert res["names"] == "דנה"
    assert again.status == "preview_ready"

    # צריבה חוזרת מאותה נקודה נותנת את אותה תוכנית סופית
    core._finalize_plan(again, res["excluded"])
    assert _plan(again, key) == final


def test_reopen_legacy_burn_without_review_plan():
    """צריבה מגרסה קודמת: אין review_plan.json. הידניים לא מוכפלים, השאר מסומן כוודאי."""
    job, key = _job("2000000000002")
    core.add_manual_box(job, key, 1, 10, 60, 20, 10, "ידני")
    core._finalize_plan(job, [])
    os.remove(core._review_plan_path(job, key))
    os.remove(core._review_state_path(job))

    res = core.reopen_review(job)
    boxes = res["docs"][0]["boxes"]
    assert [b["category"] for b in boxes] == ["NAME", "PHONE", "DATE", "MANUAL"]
    assert {b.get("status") for b in boxes if not b["manual"]} == {"certain"}
    assert res["excluded"] == []


def test_reopen_refused_while_busy_and_listed():
    job, key = _job("2000000000003")
    job.status = "burning"
    try:
        core.reopen_review(job)
        assert False, "should refuse"
    except RuntimeError:
        pass
    assert core.can_reopen(job.out, key)
    assert core.load_job("../etc") is None
    assert core.load_job("9999999999999") is None
