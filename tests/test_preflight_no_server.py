# -*- coding: utf-8 -*-
r"""מחשב בלי שרת מודל (התקנת DocRedact אצל חבר): preflight לא קורס על כתובת '/models'.

הבאג: gemma_base_url ריק => list_models() בנה את הכתובת '/models' ו-urllib זרק
ValueError: unknown url type, שקפץ כחלון שגיאה בהפעלת האפליקציה."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SCRIPTS = os.path.join(ROOT, "backend", "engine", "redact", "scripts")

from backend import core  # noqa: E402


def _no_subprocess(monkeypatch):
    monkeypatch.setattr(core.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("engine preflight ran")))


def test_core_preflight_without_server_is_ok_and_skips_engine(monkeypatch):
    _no_subprocess(monkeypatch)
    for light in (True, False):
        ok, info = core.preflight({"detect_mode": "local", "gemma_base_url": ""}, light=light)
        assert ok is True
        assert info.get("none") is True
        assert "כרטיס הלקוח" in info["message"]


def test_core_preflight_whitespace_url_counts_as_empty(monkeypatch):
    _no_subprocess(monkeypatch)
    ok, info = core.preflight({"detect_mode": "local", "gemma_base_url": "   "})
    assert ok is True and info.get("none") is True


def test_default_config_has_no_server_and_engine_is_regex():
    assert (core.DEFAULT_CONFIG.get("gemma_base_url") or "") == ""
    assert core.engine_choice(dict(core.DEFAULT_CONFIG)) == "regex"


def _run_engine(code, base_url):
    env = dict(os.environ, GEMMA_BASE_URL=base_url, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, env=env,
                          capture_output=True, text=True, encoding="utf-8")


def test_list_models_empty_url_returns_error_not_exception():
    code = ("import json, _common\n"
            "ok, info = _common.list_models()\n"
            "print(json.dumps({'ok': ok, 'info': info}, ensure_ascii=False))\n")
    p = _run_engine(code, "")
    assert p.returncode == 0, p.stderr
    assert "unknown url type" not in p.stderr
    assert '"ok": false' in p.stdout and '"none": true' in p.stdout


def test_list_models_url_without_scheme_returns_error():
    code = ("import json, _common\n"
            "ok, info = _common.list_models()\n"
            "print(json.dumps({'ok': ok, 'info': info}, ensure_ascii=False))\n")
    p = _run_engine(code, "192.168.1.5:1234/v1")
    assert p.returncode == 0, p.stderr
    assert '"ok": false' in p.stdout and "http://" in p.stdout


def test_preflight_script_empty_url_exits_cleanly():
    p = _run_engine("import runpy; runpy.run_path('preflight_gemma.py', run_name='__main__')", "")
    assert p.returncode == 1
    assert "Traceback" not in p.stderr, p.stderr
    assert "[דילוג]" in p.stdout
