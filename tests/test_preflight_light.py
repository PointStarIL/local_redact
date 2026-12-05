# -*- coding: utf-8 -*-
r"""פתיחת האפליקציה לא מעירה את שרת RunPod: בדיקה קלה = /health בלבד, בלי /openai/v1/models."""
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend import core  # noqa: E402

RP = {"detect_mode": "remote", "remote_base_url": "https://api.runpod.ai/v2/6r3h0qpkyq6cnx/openai/v1",
      "remote_model": "m"}


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fake(monkeypatch, workers, calls):
    import urllib.request

    def urlopen(req, timeout=None):
        calls.append(req.full_url)
        return _Resp(json.dumps({"jobs": {"inQueue": 0}, "workers": workers}).encode())
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(core, "read_env_file", lambda: {"REMOTE_LLM_API_KEY": "k"})
    monkeypatch.setattr(core.subprocess, "run",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("full preflight ran")))


def test_endpoint_id():
    assert core.runpod_endpoint_id(RP["remote_base_url"]) == "6r3h0qpkyq6cnx"
    assert core.runpod_endpoint_id("https://api.runpod.ai/v2/abc123") == "abc123"
    assert core.runpod_endpoint_id("https://example.com/v1") is None


def test_light_asleep_uses_health_only(monkeypatch):
    calls = []
    _fake(monkeypatch, {"idle": 0, "ready": 0, "running": 0, "initializing": 0}, calls)
    ok, info = core.preflight(dict(RP), light=True)
    assert ok and info["light"] and info["awake"] is False
    assert calls == ["https://api.runpod.ai/v2/6r3h0qpkyq6cnx/health"]


def test_light_awake(monkeypatch):
    calls = []
    _fake(monkeypatch, {"idle": 1, "ready": 1, "running": 0}, calls)
    ok, info = core.preflight(dict(RP), light=True)
    assert ok and info["awake"] is True


def test_server_route_passes_light(monkeypatch):
    calls = []
    _fake(monkeypatch, {"idle": 0}, calls)
    monkeypatch.setattr(core, "load_config", lambda: dict(RP))
    from backend import server
    r = server.app.test_client().post("/api/preflight", json={"light": True}).get_json()
    assert r["ok"] and r["info"]["light"] and calls[0].endswith("/health")


def test_ui_never_wakes_remote():
    """כל קריאה ל-/api/preflight מהממשק שולחת light: הכפתורים לא מדליקים את מכונת RunPod."""
    import re
    src = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    calls = re.findall(r'api\("/api/preflight",\s*(\{[^}]*)', src)
    assert calls, "no preflight calls found"
    for c in calls:
        assert "light: true" in c, c
