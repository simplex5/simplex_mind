"""scripts/statusline.sh (SIMP-D2-143): the repo carries the reference copy of the
Claude Code statusline. It is installed by copying, so the checks here are the ones a
copy can break: it parses as bash, starts with a bash shebang, and holds no CR bytes
(Git Bash drops a CRLF script on its first line). Never executed — a run writes
claude_session_state.json into the real temp dir and calls the usage endpoint."""
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "statusline.sh"


def _bash():
    """Git Bash on Windows (bin/bash.exe beside git — `bash` on PATH can be the WSL
    launcher, which cannot read a Windows checkout); plain `bash` elsewhere."""
    if os.name != "nt":
        return shutil.which("bash")
    given = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if given and Path(given).is_file():
        return given
    git = shutil.which("git")
    if git:
        beside = Path(git).resolve().parent.parent / "bin" / "bash.exe"
        if beside.is_file():
            return str(beside)
    return None


def test_statusline_has_bash_shebang_and_lf_endings():
    data = SCRIPT.read_bytes()
    assert data.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in data


def test_statusline_keeps_the_token_out_of_argv():
    """SIMP-D2-144: the Authorization header reaches curl on stdin (-H @-); as an
    argument it would sit in the process list for the length of the request."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert '-H "Authorization' not in text
    assert "printf 'Authorization: Bearer %s\\n' \"$TOKEN\" | curl" in text
    assert "-H @-" in text


def test_statusline_never_evaluates_cache_text(tmp_path):
    """SIMP-D2-144: (( )) evaluates its operands as expressions, so a cache field like
    T[$(cmd)] ran cmd. num() must hand back a plain integer or the default, and the
    ticket loop must skip any row whose count is not one."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert '[[ "$col3" =~ ^[0-9]+$ ]] || continue' in text
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    start = text.index("num() {")
    func = text[start:text.index("\n}\n", start) + 3]
    probe = tmp_path / "probe.sh"
    probe.write_text(
        "set -euo pipefail\n" + func +
        "T=5\n"
        "for v in 42 007 '' abc 'T[$(touch PWNED)]' -5 3.7; do\n"
        "    printf '%s,' \"$(( T + $(num \"$v\") ))\"\n"
        "done\n"
        "printf '%s' \"$(num abc 9)\"\n",
        encoding="utf-8", newline="\n")
    proc = subprocess.run([bash, "probe.sh"], cwd=tmp_path, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "47,12,5,5,5,5,5,9"
    assert not (tmp_path / "PWNED").exists()


def test_statusline_parses_as_bash():
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    proc = subprocess.run([bash, "-n", "scripts/statusline.sh"], cwd=ROOT,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def _ticket_query():
    """The ticket summary query, lifted from the script as written."""
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index('QUERY="') + len('QUERY="')
    return text[start:text.index('"\n', start)]


def test_statusline_query_counts_considerations_apart_from_active(tmp_path):
    """SIMP-D2-157: an open consideration waits on placeholder content, so it is left
    out of the 'active' counts and reported on a 'consider' row of its own; a done or
    awaiting one keeps its type on the per-type rows."""
    db = sqlite3.connect(tmp_path / "tickets.db")
    db.execute("CREATE TABLE tickets (id TEXT, ticket_type TEXT, status TEXT, priority TEXT)")
    db.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?)", [
        ("T-1", "bug", "open", "high"),
        ("T-2", "task", "in_progress", "low"),
        ("T-3", "consideration", "open", "high"),
        ("T-4", "consideration", "open", "low"),
        ("T-5", "consideration", "done", "low"),
        ("T-6", "consideration", "merged", "low"),
        ("T-7", "feature", "pending_user_verification", "medium"),
    ])
    rows = set(db.execute(_ticket_query()).fetchall())
    db.close()
    assert rows == {
        ("active", "high", 1), ("active", "low", 1), ("active", "medium", 1),
        ("consider", "open", 2),
        ("done", "consideration", 1),
        ("awaiting", "feature", 1),
    }


def test_statusline_query_runs_on_a_db_with_no_considerations(tmp_path):
    """The live copy is installed by hand and also reads ticket DBs that predate the
    type: the 'consider' row is then a plain zero."""
    db = sqlite3.connect(tmp_path / "tickets.db")
    db.execute("CREATE TABLE tickets (id TEXT, ticket_type TEXT, status TEXT, priority TEXT)")
    db.execute("INSERT INTO tickets VALUES ('T-1', 'bug', 'open', 'high')")
    rows = set(db.execute(_ticket_query()).fetchall())
    db.close()
    assert rows == {("active", "high", 1), ("consider", "open", 0)}


def test_statusline_parses_the_consideration_rows(tmp_path):
    """The parse loop and the per-type breakdown, run on their own: 'consider' feeds
    T_CONS and stays out of the active total, and 'cons' joins the DONE row only
    because a consideration is done."""
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    text = SCRIPT.read_text(encoding="utf-8")
    block = text[text.index("# Parse counts by priority"):text.index("# ── Build bars")]
    probe = tmp_path / "probe.sh"
    probe.write_text(
        "set -euo pipefail\n"
        "DIM=; RESET=; WHT=\n"
        "TICKET_DATA=$'active|high|2\\nactive|low|3\\nconsider|open|4\\n"
        "done|bug|5\\ndone|consideration|1\\nawaiting|feature|2\\n'\n"
        + block +
        "printf '%s|%s|%s' \"$T_TOTAL\" \"$T_CONS\" \"$(type_breakdown D)\"\n",
        encoding="utf-8", newline="\n")
    proc = subprocess.run([bash, "probe.sh"], cwd=tmp_path, capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "5|4|feat 0 · bug 5 · impr 0 · task 0 · docs 0 · cons 1"


def _resolve_active(tmp_path, branch, config=None):
    """The active-project block, run on its own (SIMP-D1-121): a temp brain folder as
    CWD, git stubbed to report `branch`. Returns 'name|path'."""
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    brain = tmp_path / "brain"
    (brain / "database").mkdir(parents=True, exist_ok=True)
    (brain / "projects.yaml").write_text(
        "machine: T9\nprojects:\n"
        "  alpha:\n    path: /work/alpha\n    ticket_prefix: ALPH\n    branch: alpha-branch\n"
        "  beta:\n    path: /work/beta\n    ticket_prefix: BETA\n    branch: beta-branch\n",
        encoding="utf-8", newline="\n")
    config_json = brain / "database" / "config.json"
    if config is None:
        config_json.unlink(missing_ok=True)
    else:
        config_json.write_text(config, encoding="utf-8", newline="\n")
    text = SCRIPT.read_text(encoding="utf-8")
    block = text[text.index("# Active project resolution"):text.index("# Git info")]
    probe = tmp_path / "probe.sh"
    probe.write_text(
        "set -euo pipefail\n"
        f"git() {{ printf '%s\\n' '{branch}'; }}\n"
        f"CWD='{brain.as_posix()}'\nPROJECT=brain\n"
        + block +
        "printf '%s|%s' \"$ACTIVE_PROJECT_NAME\" \"$ACTIVE_PROJECT_PATH\"\n",
        encoding="utf-8", newline="\n")
    proc = subprocess.run([bash, "probe.sh"], cwd=tmp_path, capture_output=True,
                          text=True, encoding="utf-8")
    assert proc.returncode == 0, proc.stderr
    return proc.stdout, brain.as_posix()


def test_statusline_setting_wins_over_the_branch(tmp_path):
    out, _ = _resolve_active(tmp_path, "alpha-branch",
                             '{\n  "onboarding_complete": true,\n  "active_project": "beta"\n}\n')
    assert out == "beta|/work/beta"


def test_statusline_unregistered_setting_falls_back_to_the_branch(tmp_path):
    for setting in ("nope", "simplex_mind", "bad name"):
        out, _ = _resolve_active(tmp_path, "alpha-branch", '{"active_project": "%s"}' % setting)
        assert out == "alpha|/work/alpha", setting


def test_statusline_without_a_setting_reads_the_branch_as_before(tmp_path):
    for config in (None, '{"onboarding_complete": true}'):
        out, _ = _resolve_active(tmp_path, "beta-branch", config)
        assert out == "beta|/work/beta"
        out, brain = _resolve_active(tmp_path, "develop", config)
        assert out == f"brain|{brain}"
