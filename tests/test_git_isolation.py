"""Git calls made by the suite must never start an fsmonitor daemon (SIMP-D2-129).

With core.fsmonitor=true in a system or global gitconfig (Git for Windows ships
it on some installs), every temp repo a test creates starts a detached
`git fsmonitor--daemon` that outlives its deleted directory. 1,406 of them
(~5.3 GB) had accumulated on D2 by 2026-09-25."""
import subprocess

import pytest


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def test_suite_git_sees_fsmonitor_disabled(tmp_path):
    """Deterministic on every platform: the effective config git sees inside
    the suite says fsmonitor is off, whatever the machine's gitconfig says."""
    _git(tmp_path, "init", "-q")
    got = _git(tmp_path, "config", "--get", "core.fsmonitor").stdout.strip()
    assert got == "false"


def test_temp_repo_status_starts_no_fsmonitor_daemon(tmp_path):
    """The real symptom: `git status` in a temp repo leaves no daemon watching it."""
    _git(tmp_path, "init", "-q")
    probe = _git(tmp_path, "fsmonitor--daemon", "status")
    if "not supported" in (probe.stdout + probe.stderr).lower():
        pytest.skip("this git build has no builtin fsmonitor daemon")
    try:
        _git(tmp_path, "status")
        status = _git(tmp_path, "fsmonitor--daemon", "status")
        assert "is watching" not in status.stdout, status.stdout
    finally:
        _git(tmp_path, "fsmonitor--daemon", "stop")  # never leak one from this test
