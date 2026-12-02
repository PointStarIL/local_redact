# -*- coding: utf-8 -*-
"""הכפתור "פתח את קובץ הסודות": יוצר את ה-.env מהתבנית אם חסר ופותח אותו בעורך מקומי."""
import os

from backend import core


def _isolate(monkeypatch, tmp_path):
    d = tmp_path / "MarcusRedact"
    monkeypatch.setattr(core, "APPDATA", str(d))
    monkeypatch.setattr(core, "ENV_PATH", str(d / ".env"))
    calls = []
    monkeypatch.setattr(core.subprocess, "Popen", lambda args, *a, **k: calls.append(args))
    return d, calls


def test_open_creates_from_template_and_opens(monkeypatch, tmp_path):
    d, calls = _isolate(monkeypatch, tmp_path)
    r = core.open_env_file()
    assert r["created"] is True and r["ok"] is True
    text = (d / ".env").read_text(encoding="utf-8")
    for k, _ in core.KNOWN_ENV_KEYS:
        assert f"# {k}=" in text            # שורות ריקות למילוי
    assert len(calls) == 1 and calls[0][-1] == str(d / ".env")
    if os.name == "nt":
        assert calls[0][0].lower().endswith("notepad.exe")


def test_open_keeps_existing_values(monkeypatch, tmp_path):
    d, calls = _isolate(monkeypatch, tmp_path)
    core.write_env_vars({"REMOTE_LLM_API_KEY": "secret-1234"})
    r = core.open_env_file()
    assert r["created"] is False
    assert core.read_env_file()["REMOTE_LLM_API_KEY"] == "secret-1234"


def test_env_status_is_masked(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    core.write_env_vars({"MISTRAL_API_KEY": "abcdefgh9876"})
    s = core.env_status()
    assert s["exists"] is True
    assert s["keys"]["MISTRAL_API_KEY"].endswith("9876")
    assert "abcdefgh" not in s["keys"]["MISTRAL_API_KEY"]
    assert s["keys"]["REMOTE_LLM_API_KEY"] == ""
