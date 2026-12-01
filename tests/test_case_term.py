# -*- coding: utf-8 -*-
"""'השחר בכל מסמכי התיק': פרט שסומן בסקירה נשמר בשדה הנכון בכרטיס ומושחר בכל מסמך."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP

from backend import clients as cl  # noqa: E402


def test_field_choice():
    f = cl.case_term_field
    assert f("דוד כהן", "NAME") == "aliases"
    assert f("052-1234567", "PHONE") == "phones"
    assert f("רחוב הגפן 3, חולון", "ADDRESS") == "addresses"
    assert f("a@b.co", "") == "emails"
    assert f("עובד 778812", "") == "other_ids"
    assert f("12-345-67", "") == "other_ids"
    assert f("משה הנגר", "") == "aliases"
    assert f("12-345-67", "MANUAL") == "other_ids"


def test_add_case_term():
    st = cl.ClientStore(os.path.join(TMP, "s"))
    cid = st.save({"full_name": "תמי אביטל", "phones": ["050-1111111"]})
    assert cl.add_case_term(st, cid, "  פוליסה   4471-22 ", "") == "other_ids"
    card = st.get(cid)["card"]
    assert card["other_ids"] == ["פוליסה 4471-22"]
    assert any(e["text"] == "פוליסה 4471-22" for e in cl.card_entries(card))
    assert cl.add_case_term(st, cid, "פוליסה 4471-22", "") is None       # כבר קיים
    assert cl.add_case_term(st, cid, "תמי אביטל", "NAME") is None         # השם עצמו
    assert cl.add_case_term(st, cid, "050-1111111", "PHONE") is None      # כבר בכרטיס
    assert cl.add_case_term(st, cid, "יוסי", "NAME") == "aliases"
    assert cl.add_case_term(st, cid, "x", "") is None
    assert cl.add_case_term(st, None, "יוסי", "NAME") is None
    hist = st.history(cid)
    assert hist and hist[0]["changes"][0]["value"] == "יוסי"


def test_refine_route():
    from backend import server, core
    st = cl.ClientStore(os.path.join(TMP, "r"))
    server._STORE = st
    cid = st.save({"full_name": "תמי אביטל"})
    job = core.new_job("1700000000777")
    job.client_id = cid
    calls = []
    orig = core.refine
    core.refine = lambda *a, **k: calls.append(k)
    try:
        r = server.app.test_client().post("/api/refine", json={
            "job_id": job.id, "names": "", "added_term": "054-7654321",
            "case_wide": True, "category": "PHONE"}).get_json()
    finally:
        core.refine = orig
    assert r["saved_field"] == "phones" and r["has_client"]
    assert st.get(cid)["card"]["phones"] == ["054-7654321"]
    assert any(e["text"] == "054-7654321" for e in calls[0]["client_payload"]["entries"])
