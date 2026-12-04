# -*- coding: utf-8 -*-
r"""מסד לקוחות משותף: שני "מחשבים" (שתי תיקיות APPDATA) על אותה תיקייה משותפת."""
import os
import shutil
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend import clients as cl  # noqa: E402
from backend import shared_store as sh  # noqa: E402

PASS = "office-pass-123"
CARD = {"full_name": "אלון שקד", "id_number": "031258742", "phones": ["052-5550147"],
        "addresses": ["הדקל 17, רמת גן"]}


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setattr(sh, "PULL_EVERY", 0.0)
    base = tempfile.mkdtemp()
    share = os.path.join(base, "nas")
    os.makedirs(share)
    pcs = [os.path.join(base, f"pc{i}") for i in (1, 2)]
    sh.reset_cache()
    yield share, pcs
    sh.reset_cache()
    shutil.rmtree(base, ignore_errors=True)


def _open(appdata, share, pw=PASS):
    sh.connect(appdata, share, pw)
    return sh.open_store(appdata)


def _all_bytes(folder):
    out = b""
    for dp, _dn, fns in os.walk(folder):
        for fn in fns:
            out += open(os.path.join(dp, fn), "rb").read()
    return out


def test_create_join_and_wrong_password(env):
    share, (pc1, pc2) = env
    with pytest.raises(sh.SharedError):
        sh.connect(pc1, share, "short")
    a = _open(pc1, share)
    assert sh.read_office(share)["format"] == 1
    with pytest.raises(sh.SharedError, match="שגויה"):
        sh.connect(pc2, share, "wrong-password")
    b = _open(pc2, share)
    assert a.status()["online"] and b.status()["mode"] == "shared"


def test_card_visible_on_other_pc_and_encrypted(env):
    share, (pc1, pc2) = env
    a, b = _open(pc1, share), _open(pc2, share)
    cid = a.save(CARD)
    rec = b.get(cid)
    assert rec["card"]["full_name"] == "אלון שקד"
    assert b.search("031258742")[0]["id"] == cid
    assert b.find_match({"full_name": "x", "id_number": "031258742"}) == cid
    raw = _all_bytes(share) + _all_bytes(os.path.join(pc1, sh.CACHE_NAME))
    for secret in ["אלון".encode(), b"031258742", "הדקל".encode(), b"0525550147"]:
        assert secret not in raw


def test_field_merge_between_pcs(env):
    share, (pc1, pc2) = env
    a, b = _open(pc1, share), _open(pc2, share)
    cid = a.save(CARD)
    b.get(cid)
    ca, cb = dict(a.get(cid)["card"]), dict(b.get(cid)["card"])
    ca["emails"] = ["alon@example.com"]
    cb["phones"] = ["03-5551234"]
    # b עורך בלי לראות את השינוי של a (כאילו בו-זמנית)
    a.save(ca, cid)
    time.sleep(0.01)
    b.save(cb, cid)
    for st in (a, b):
        card = st.get(cid)["card"]
        assert card["emails"] == ["alon@example.com"]
        assert card["phones"] == ["03-5551234"]


def test_offline_then_sync(env):
    share, (pc1, pc2) = env
    a, b = _open(pc1, share), _open(pc2, share)
    moved = share + "-off"
    os.rename(share, moved)                 # ה-NAS לא זמין
    cid = a.save(CARD)
    assert a.get(cid)["card"]["full_name"] == "אלון שקד"
    st = a.status()
    assert st["online"] is False and st["pending"] == 1
    os.rename(moved, share)
    assert a.sync()["pending"] == 0
    assert b.get(cid) is not None


def test_documents_rules_history_public_delete(env):
    share, (pc1, pc2) = env
    a, b = _open(pc1, share), _open(pc2, share)
    cid = a.save(CARD)
    a.add_documents(cid, [r"\\nas\clients\a.pdf", r"\\nas\clients\b.pdf"], "job1")
    rows = b.document_rows(cid)
    assert len(rows) == 2 and all(isinstance(r["rowid"], int) for r in rows)
    b.remove_document_rows(cid, [rows[0]["rowid"]])
    assert len(a.documents(cid)) == 1
    assert a.list()[0]["documents"] == 1
    a.add_keep_rule(cid, "גלעד", ["phone"])
    a.add_keep_rule(cid, "גלעד", ["phone"])
    assert b.keep_rules(cid) == [{"value": "גלעד", "ctx": ["phone"]}]
    a.add_history(cid, "בדיקה", [{"field": "phones", "op": "add", "value": "1"}])
    assert b.history(cid)[0]["source"] == "בדיקה"
    a.add_public("*6050")
    assert "*6050" in b.public_values()
    b.remove_public("*6050")
    assert "*6050" not in a.public_values()
    assert b.delete(cid)
    assert a.get(cid) is None and a.list() == []
    # אחרי מחיקה לא נשאר תוכן בקובץ (גם לא מוצפן): רק סימן מחיקה
    rec = a._read_file(os.path.join(share, sh.SUBDIR, "clients", cid + ".mrc"), "clients", cid)
    assert rec["card"] == {} and rec["documents"] == []


def test_migrate_local_cards(env):
    share, (pc1, pc2) = env
    local = cl.ClientStore(pc1)
    cid = local.save(CARD)
    local.add_documents(cid, ["C:\\x.pdf"], "j")
    local.add_keep_rule(cid, "גלעד", [])
    local.add_public("*2700")
    b = _open(pc2, share)
    b_id = b.save({"full_name": "אלון שקד", "emails": ["a@b.c"]})
    a = _open(pc1, share)
    res = sh.migrate(local, a)
    assert res == {"created": 0, "merged": 1, "public": 1}
    card = b.get(b_id)["card"]
    assert card["id_number"] == "031258742" and card["emails"] == ["a@b.c"]
    assert len(b.documents(b_id)) == 1 and b.keep_rules(b_id)
    assert sh.migrate(local, a)["merged"] == 1          # הרצה חוזרת לא משכפלת
    assert len(b.documents(b_id)) == 1


def test_rekey(env):
    share, (pc1, pc2) = env
    a, b = _open(pc1, share), _open(pc2, share)
    cid = a.save(CARD)
    a.add_public("*6050")
    with pytest.raises(sh.SharedError):
        a.rekey("bad-password", "new-office-pass")
    a.rekey(PASS, "new-office-pass")
    b.sync()
    assert "הוחלפה" in b.status()["error"]
    with pytest.raises(sh.SharedError):
        sh.connect(pc2, share, PASS)
    b2 = _open(pc2, share, "new-office-pass")
    assert b2.get(cid)["card"]["full_name"] == "אלון שקד"
    assert "*6050" in b2.public_values()
    a2 = sh.get_store(pc1)
    assert a2.get(cid) is not None


def test_get_store_switches_modes(env):
    share, (pc1, _pc2) = env
    assert sh.get_store(pc1).shared is False
    sh.connect(pc1, share, PASS)
    assert sh.get_store(pc1).shared is True
    sh.disconnect(pc1)
    assert sh.get_store(pc1).shared is False
    assert sh.status(pc1) == {"mode": "local"}


def test_stale_lock_is_broken(env, monkeypatch):
    share, (pc1, _pc2) = env
    a = _open(pc1, share)
    cid = a.save(CARD)
    lock = os.path.join(share, sh.SUBDIR, "clients", cid + ".mrc.lock")
    open(lock, "w").close()
    old = time.time() - 60
    os.utime(lock, (old, old))
    card = dict(a.get(cid)["card"], notes="x")
    a.save(card, cid)
    assert a.status()["pending"] == 0 and not os.path.exists(lock)


def test_server_routes(env, monkeypatch):
    share, (pc1, _pc2) = env
    from backend import core, server
    monkeypatch.setattr(core, "APPDATA", pc1)
    monkeypatch.setattr(server, "_STORE", None)
    local = cl.ClientStore(pc1)
    local.save(CARD)
    c = server.app.test_client()
    assert c.get("/api/shared").get_json()["mode"] == "local"
    assert c.post("/api/shared/probe", json={"path": share}).get_json() == {
        "ok": True, "exists": False, "path": share}
    r = c.post("/api/shared/connect", json={"path": share, "passphrase": "x"})
    assert r.status_code == 400 and "8" in r.get_json()["error"]
    r = c.post("/api/shared/connect", json={"path": share, "passphrase": PASS}).get_json()
    assert r["ok"] and r["created"] and r["migrated"]["created"] == 1
    assert c.get("/api/clients").get_json()["clients"][0]["full_name"] == "אלון שקד"
    st = c.get("/api/shared").get_json()
    assert st["mode"] == "shared" and st["online"] and st["clients"] == 1
    assert c.post("/api/shared/disconnect").get_json()["ok"]
    assert c.get("/api/shared").get_json()["mode"] == "local"


def test_unpushed_cache_is_recovered_after_restart(env):
    share, (pc1, pc2) = env
    a = _open(pc1, share)
    moved = share + "-off"
    os.rename(share, moved)
    cid = a.save(CARD)
    os.remove(os.path.join(a.cache, "pending.json"))     # למשל תהליך אחר דרס את הקובץ
    os.rename(moved, share)
    sh.reset_cache()
    a2 = sh.get_store(pc1)                                 # הפעלה מחדש
    assert a2.status()["pending"] == 0
    assert _open(pc2, share).get(cid) is not None


def test_join_by_picking_the_db_folder_itself(env):
    """מי שמצטרף בוחר לרוב את MarcusRedact-clients עצמה. זה מסד קיים, לא מסד חדש בתוכו."""
    share, (pc1, pc2) = env
    _open(pc1, share).save(CARD)
    inner = os.path.join(share, sh.SUBDIR)
    assert sh.resolve_root(inner) == share
    assert sh.resolve_root(inner + os.sep) == share
    assert sh.resolve_root(share) == share
    res = sh.connect(pc2, inner, PASS)
    assert res["created"] is False
    assert not os.path.exists(os.path.join(inner, sh.SUBDIR))
    assert sh.load_config(pc2)["path"] == share
    assert sh.open_store(pc2).list()[0]["full_name"] == "אלון שקד"


def test_probe_resolves_db_folder(env, monkeypatch):
    share, (pc1, _pc2) = env
    from backend import core, server
    monkeypatch.setattr(core, "APPDATA", pc1)
    sh.connect(pc1, share, PASS)
    c = server.app.test_client()
    r = c.post("/api/shared/probe", json={"path": os.path.join(share, sh.SUBDIR)}).get_json()
    assert r == {"ok": True, "exists": True, "path": share}
