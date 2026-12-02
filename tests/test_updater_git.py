# -*- coding: utf-8 -*-
"""עדכון git כשה-remote של העותק אינו זמין: נופל ל-GitHub (כאן: ריפו מקומי שמדמה אותו)."""
import os
import shutil
import subprocess

import pytest

from backend import updater

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git לא מותקן")


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _commit(repo, name, text):
    with open(os.path.join(repo, name), "w", encoding="utf-8") as f:
        f.write(text)
    _git(repo, "add", name)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name)


def test_falls_back_to_github_when_origin_unreachable(tmp_path, monkeypatch):
    upstream = str(tmp_path / "upstream")
    os.makedirs(upstream)
    _git(upstream, "init", "-q", "-b", "main")
    _commit(upstream, "VERSION", "0.0.1")

    clone = str(tmp_path / "clone")
    _git(str(tmp_path), "clone", "-q", upstream, clone)
    # origin מצביע למראה שאינה קיימת עוד
    _git(clone, "remote", "set-url", "origin", str(tmp_path / "gone"))
    _commit(upstream, "VERSION", "0.0.2")

    monkeypatch.setattr(updater, "git_root", lambda: clone)
    monkeypatch.setattr(updater, "github_git_url", lambda: upstream)
    monkeypatch.setattr(updater, "_read_version_file", lambda: "0.0.2")

    ok, msg = updater.update_via_git()
    assert ok, msg
    with open(os.path.join(clone, "VERSION"), encoding="utf-8") as f:
        assert f.read() == "0.0.2"


def test_local_changes_still_block(tmp_path, monkeypatch):
    repo = str(tmp_path / "r")
    os.makedirs(repo)
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, "a.txt", "1")
    with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as f:
        f.write("2")
    monkeypatch.setattr(updater, "git_root", lambda: repo)
    ok, msg = updater.update_via_git()
    assert not ok and "שינויים מקומיים" in msg
