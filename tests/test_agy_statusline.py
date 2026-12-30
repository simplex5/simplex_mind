"""Tests for scripts/agy_statusline.sh (SIMP-L3-088): Antigravity CLI statusline port."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "agy_statusline.sh"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _bash(*, is_windows: bool | None = None):
    """Git Bash on Windows (bin/bash.exe or usr/bin/bash.exe beside git —
    `bash` on PATH can be the WSL launcher, which cannot read a Windows
    checkout); plain `bash` elsewhere."""
    if is_windows is None:
        is_windows = os.name == "nt"
    if not is_windows:
        return shutil.which("bash")
    given = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if given and Path(given).is_file():
        return given
    git = shutil.which("git")
    if git:
        for root in Path(git).resolve().parents[1:3]:
            for rel in (("bin", "bash.exe"), ("usr", "bin", "bash.exe")):
                beside = root.joinpath(*rel)
                if beside.is_file():
                    return str(beside)
    return None


def _run_statusline(tmp_path: Path, payload: dict, workspace: Path | None = None) -> str:
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    env = os.environ.copy()
    state_dir = tmp_path / "state"
    cache_dir = tmp_path / "cache"
    state_dir.mkdir(exist_ok=True)
    cache_dir.mkdir(exist_ok=True)
    env["AGY_STATUSLINE_STATE_DIR"] = str(state_dir)
    env["XDG_CACHE_HOME"] = str(cache_dir)
    proc = subprocess.run(
        [bash, str(SCRIPT)],
        input=json.dumps(payload),
        cwd=workspace or tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    return ANSI_RE.sub("", proc.stdout)


def test_agy_statusline_has_bash_shebang_and_lf_endings():
    data = SCRIPT.read_bytes()
    assert data.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in data


def test_agy_statusline_parses_as_bash():
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    proc = subprocess.run([bash, "-n", "scripts/agy_statusline.sh"], cwd=ROOT,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_agy_statusline_never_evaluates_cache_text(tmp_path):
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
        encoding="utf-8", newline="\n",
    )
    proc = subprocess.run([bash, "probe.sh"], cwd=tmp_path, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "47,12,5,5,5,5,5,9"
    assert not (tmp_path / "PWNED").exists()


def test_agy_statusline_renders_full_payload_with_project_and_tickets(tmp_path):
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    other = tmp_path / "other"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (other / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n"
        f"  demo:\n    path: {proj}\n    prefix: DEMO\n"
        f"  other:\n    path: {other}\n    prefix: OTHR\n",
        encoding="utf-8",
    )
    # config.json names a different project — Antigravity statusline must ignore it.
    (ws / "database" / "config.json").write_text(
        json.dumps({"active_project": "other"}),
        encoding="utf-8",
    )
    _seed_hooks_db(ws, [
        ("conv-123", "agy_project", json.dumps({"project": "demo", "by": "use", "at": "2026-12-28 00:00:00"})),
    ])
    conn = sqlite3.connect(proj / "database" / "tickets.db")
    conn.execute("CREATE TABLE tickets (status TEXT, priority TEXT, ticket_type TEXT)")
    conn.executemany(
        "INSERT INTO tickets (status, priority, ticket_type) VALUES (?, ?, ?)",
        [
            ("open", "high", "bug"),
            ("in_progress", "medium", "feature"),
            ("merged", "low", "task"),
            ("open", "low", "consideration"),
            ("done", "medium", "feature"),
            ("pending_user_verification", "high", "bug"),
        ],
    )
    conn.commit()
    conn.close()

    out = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-123",
        "model": {"id": "Gemini 4 Hydrogen (High)", "display_name": "Gemini 4 Hydrogen (High)", "effort": "high"},
        "workspace": {"current_dir": str(ws)},
        "version": "1.5.25",
        "context_window": {
            "total_input_tokens": 50000,
            "total_output_tokens": 2000,
            "context_window_size": 1000000,
            "used_percentage": 12.4,
            "current_usage": {
                "input_tokens": 30000,
                "output_tokens": 500,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 10000,
            },
        },
        "quota": {
            "gemini-weekly": {
                "remaining_fraction": 0.87,
                "reset_in_seconds": 172800,
            },
        },
        "agent_state": "working",
        "cycle_mode": "plan",
        "sandbox": {"enabled": True},
        "task_count": 2,
        "artifact_count": 1,
        "subagents": [{"name": "research", "role": "code", "status": "running"}],
        "cost": {"total_usd": 0.42},
    }, workspace=ws)

    assert "MODEL  Gemini 4 Hydrogen (High)" in out
    assert "(high) (high)" not in out
    assert "VERSION 1.5.25" in out
    assert "CONTEXT 40.0k / 1.0M (12%)" in out
    assert "PROJECT demo (session) · plan · SBX · working" in out
    assert "1 sub 2 task 1 art" in out
    assert "IN  30.0k   OUT  500" in out
    assert "CACHE  10.0k   SESSION $0.42" in out
    assert "GEMINI WEEK " in out
    assert "13%" in out
    assert "RESETS  2d 0h" in out
    assert "TICKETS  demo  3 active" in out
    assert "1 consideration" in out
    assert "DONE" in out
    assert "AWAITING YOU" in out


def test_agy_statusline_labels_multiple_quota_pools_and_aligns_bars(tmp_path):
    out = _run_statusline(tmp_path, {
        "cwd": str(tmp_path),
        "conversation_id": "conv-pools",
        "model": {"id": "Gemini 4 Neon (High)", "display_name": "Gemini 4 Neon (High)", "effort": "high"},
        "workspace": {"current_dir": str(tmp_path)},
        "version": "1.5.30",
        "context_window": {
            "context_window_size": 1000000,
            "used_percentage": 5,
            "current_usage": {"input_tokens": 1000, "output_tokens": 100},
        },
        "quota": {
            "3p-5h": {"remaining_fraction": 1},
            "3p-weekly": {"remaining_fraction": 1},
            "gemini-5h": {"remaining_fraction": 0.98, "reset_in_seconds": 14834},
            "gemini-weekly": {"remaining_fraction": 0.99, "reset_in_seconds": 601634},
        },
        "agent_state": "working",
    })
    lines = {
        prefix: line
        for line in out.splitlines()
        for prefix in ("3RD-PARTY BLOCK", "3RD-PARTY WEEK", "GEMINI BLOCK", "GEMINI WEEK")
        if line.startswith(prefix)
    }
    assert set(lines) == {"3RD-PARTY BLOCK", "3RD-PARTY WEEK", "GEMINI BLOCK", "GEMINI WEEK"}
    # Progress bars and RESETS columns align vertically across all four rows
    bar_cols = {line.index("░") for line in lines.values()}
    reset_cols = {line.index("RESETS") for line in lines.values()}
    assert len(bar_cols) == 1
    assert len(reset_cols) == 1
    assert "RESETS  ?" in lines["3RD-PARTY BLOCK"]
    assert "RESETS  ?" in lines["3RD-PARTY WEEK"]
    assert "RESETS  4:07" in lines["GEMINI BLOCK"]
    assert "RESETS  6d 23h" in lines["GEMINI WEEK"]


def test_agy_statusline_handles_null_model_and_zero_context(tmp_path):
    out = _run_statusline(tmp_path, {
        "cwd": str(tmp_path),
        "conversation_id": "conv-0",
        "model": None,
        "workspace": {"current_dir": str(tmp_path)},
        "version": "1.5.25",
        "context_window": {
            "context_window_size": 0,
            "used_percentage": 0,
            "current_usage": None,
        },
        "agent_state": "idle",
    })
    assert "MODEL  Antigravity" in out
    assert "CONTEXT 0 / ? (0%)" in out
    assert "PROJECT none (brain)" in out
    assert "SESSION $0.00" in out


def test_agy_statusline_writes_session_state_inside_cache_dir(tmp_path):
    """SIMP-D1-321: session state JSON lands in per-user CACHE_DIR, not STATE_DIR (/tmp)."""
    _run_statusline(tmp_path, {
        "cwd": str(tmp_path),
        "conversation_id": "conv-state",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(tmp_path)},
    })
    assert (tmp_path / "cache" / "agy_session_state.json").is_file()
    assert not (tmp_path / "state" / "agy_session_state.json").exists()


def _seed_hooks_db(ws: Path, rows: list[tuple[str, str, str]], *, wal: bool = False) -> Path:
    db = ws / "database" / "hooks.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    if wal:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS hook_session_state ("
        "session_id TEXT NOT NULL, hook TEXT NOT NULL, state TEXT NOT NULL, "
        "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (session_id, hook))"
    )
    conn.executemany(
        "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    return db


def _seed_tickets_db(root: Path, rows: list[tuple[str, str, str]]) -> Path:
    db = root / "database" / "tickets.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE IF NOT EXISTS tickets (status TEXT, priority TEXT, ticket_type TEXT)")
    conn.executemany(
        "INSERT INTO tickets (status, priority, ticket_type) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    return db


def test_agy_statusline_two_tabs_keep_per_session_project(tmp_path):
    """SIMP-D1-341: two open Antigravity tabs show their own session project, never config.json."""
    ws = tmp_path / "brain"
    proj_a = tmp_path / "alpha"
    proj_b = tmp_path / "beta"
    (ws / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n"
        f"  alpha:\n    path: {proj_a}\n    prefix: ALPH\n"
        f"  beta:\n    path: {proj_b}\n    prefix: BETA\n",
        encoding="utf-8",
    )
    (ws / "database" / "config.json").write_text(
        json.dumps({"active_project": "beta"}),
        encoding="utf-8",
    )
    _seed_tickets_db(proj_a, [("open", "high", "bug")])
    _seed_tickets_db(proj_b, [("open", "medium", "feature"), ("open", "low", "task")])
    _seed_hooks_db(ws, [
        ("conv-tab-1", "session", json.dumps({"project": "alpha", "session_start": "2026-12-27 00:00:00"})),
        ("conv-tab-2", "agy_project", json.dumps({"project": "beta", "by": "use", "at": "2026-12-27 00:01:00"})),
    ])

    out_tab1 = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-tab-1",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    out_tab2 = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-tab-2",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)

    assert "PROJECT alpha (session)" in out_tab1
    assert "TICKETS  alpha  1 active" in out_tab1
    assert "PROJECT beta (session)" in out_tab2
    assert "TICKETS  beta  2 active" in out_tab2


def test_agy_statusline_brand_new_or_empty_session_ignores_config_and_branch(tmp_path):
    """Option B2: no hooks.db row or empty agy_project -> PROJECT none (brain), never config.json or git branch."""
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "demo-branch"], cwd=ws, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init"],
        cwd=ws, check=True, capture_output=True,
    )
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    branch: demo-branch\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    (ws / "database" / "config.json").write_text(
        json.dumps({"active_project": "demo"}),
        encoding="utf-8",
    )
    _seed_tickets_db(ws, [("open", "critical", "bug")])
    _seed_tickets_db(proj, [("open", "low", "task"), ("open", "low", "task")])

    # 1. No hooks.db at all
    out_no_db = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-fresh-1",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT none (brain)" in out_no_db
    assert "BRANCH demo-branch" in out_no_db
    assert "TICKETS  brain  1 active" in out_no_db
    assert not (ws / "database" / "hooks.db").exists()

    # 2. hooks.db exists with no row for this session, and another row with {"project": ""}
    _seed_hooks_db(ws, [
        ("conv-empty", "agy_project", json.dumps({"project": "", "by": "start", "at": "2026-12-28 00:00:00"})),
        # Also verify an empty agy_project suppresses an older session stamp
        ("conv-empty", "session", json.dumps({"project": "demo", "session_start": "2026-12-27 00:00:00"})),
    ])
    out_missing = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-missing-row",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    out_empty = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-empty",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT none (brain)" in out_missing
    assert "TICKETS  brain  1 active" in out_missing
    assert "PROJECT none (brain)" in out_empty
    assert "TICKETS  brain  1 active" in out_empty


def test_agy_statusline_inherits_session_stamp_when_no_agy_project_row(tmp_path):
    """Pre-existing tab with only a SessionStart stamp shows PROJECT <name> (session)."""
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    _seed_hooks_db(ws, [
        ("conv-stamped", "session", json.dumps({"project": "demo", "session_start": "2026-12-27 00:00:00"})),
    ])

    out = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "session_id": "conv-stamped",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT demo (session)" in out


def test_agy_statusline_follows_parent_chains_and_fails_open_on_loops_or_sixth_hop(tmp_path):
    """Delegated subagent follows parent agy_project or stamp up to 5 hops; loop or 6th hop -> none (brain)."""
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    rows = [
        # Direct follow to parent agy_project
        ("parent-rec", "agy_project", json.dumps({"project": "demo", "by": "use", "at": "2026-12-28 00:00:00"})),
        ("child-rec", "agy_project", json.dumps({"follow": "parent-rec", "by": "child", "at": "2026-12-28 00:00:01"})),
        # Follow to parent with only a SessionStart stamp
        ("parent-stamp", "session", json.dumps({"project": "demo", "session_start": "2026-12-27 00:00:00"})),
        ("child-stamp", "agy_project", json.dumps({"follow": "parent-stamp", "by": "child", "at": "2026-12-28 00:00:01"})),
        # 5-hop chain (allowed): h0 -> h1 -> h2 -> h3 -> h4 -> h5 (project=demo)
        ("h5", "agy_project", json.dumps({"project": "demo", "by": "use", "at": "2026-12-28 00:00:00"})),
        ("h4", "agy_project", json.dumps({"follow": "h5", "by": "child", "at": "2026-12-28 00:00:01"})),
        ("h3", "agy_project", json.dumps({"follow": "h4", "by": "child", "at": "2026-12-28 00:00:01"})),
        ("h2", "agy_project", json.dumps({"follow": "h3", "by": "child", "at": "2026-12-28 00:00:01"})),
        ("h1", "agy_project", json.dumps({"follow": "h2", "by": "child", "at": "2026-12-28 00:00:01"})),
        ("h0", "agy_project", json.dumps({"follow": "h1", "by": "child", "at": "2026-12-28 00:00:01"})),
        # 6th hop (refused): h-too-deep -> h0
        ("h-too-deep", "agy_project", json.dumps({"follow": "h0", "by": "child", "at": "2026-12-28 00:00:01"})),
        # Cycle: loop-a <-> loop-b
        ("loop-a", "agy_project", json.dumps({"follow": "loop-b", "by": "child", "at": "2026-12-28 00:00:01"})),
        ("loop-b", "agy_project", json.dumps({"follow": "loop-a", "by": "child", "at": "2026-12-28 00:00:01"})),
    ]
    _seed_hooks_db(ws, rows)

    def render(cid: str) -> str:
        return _run_statusline(tmp_path, {
            "cwd": str(ws),
            "conversation_id": cid,
            "model": {"display_name": "Gemini"},
            "workspace": {"current_dir": str(ws)},
        }, workspace=ws)

    assert "PROJECT demo (session)" in render("child-rec")
    assert "PROJECT demo (session)" in render("child-stamp")
    assert "PROJECT demo (session)" in render("h0")
    assert "PROJECT none (brain)" in render("h-too-deep")
    assert "PROJECT none (brain)" in render("loop-a")


@pytest.mark.parametrize("wal", [False, True])
def test_agy_statusline_live_switch_invalidates_cache_immediately(tmp_path, wal):
    """Updating agy_project in hooks.db (rollback or WAL) refreshes statusline on the very next render."""
    ws = tmp_path / "brain"
    proj_a = tmp_path / "alpha"
    proj_b = tmp_path / "beta"
    (ws / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n"
        f"  alpha:\n    path: {proj_a}\n    prefix: ALPH\n"
        f"  beta:\n    path: {proj_b}\n    prefix: BETA\n",
        encoding="utf-8",
    )
    _seed_tickets_db(proj_a, [("open", "high", "bug")])
    _seed_tickets_db(proj_b, [("open", "medium", "feature"), ("open", "low", "task")])
    db = _seed_hooks_db(ws, [
        ("conv-live", "agy_project", json.dumps({"project": "alpha", "by": "use", "at": "2026-12-28 00:00:00"})),
    ], wal=wal)

    payload = {
        "cwd": str(ws),
        "conversation_id": "conv-live",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }
    out1 = _run_statusline(tmp_path, payload, workspace=ws)
    assert "PROJECT alpha (session)" in out1
    assert "TICKETS  alpha  1 active" in out1

    # Switch to beta immediately without waiting 2s (hold a reader open in WAL mode so writes land in -wal)
    reader = sqlite3.connect(db) if wal else None
    if reader is not None:
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM hook_session_state").fetchone()
    try:
        conn = sqlite3.connect(db)
        conn.execute(
            "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
            ("conv-live", "agy_project", json.dumps({"project": "beta", "by": "use", "at": "2026-12-28 00:00:01"})),
        )
        conn.commit()
        conn.close()

        out2 = _run_statusline(tmp_path, payload, workspace=ws)
        assert "PROJECT beta (session)" in out2
        assert "TICKETS  beta  2 active" in out2

        # Clear to no project immediately
        conn = sqlite3.connect(db)
        conn.execute(
            "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
            ("conv-live", "agy_project", json.dumps({"project": "", "by": "clear", "at": "2026-12-28 00:00:02"})),
        )
        conn.commit()
        conn.close()

        out3 = _run_statusline(tmp_path, payload, workspace=ws)
        assert "PROJECT none (brain)" in out3
    finally:
        if reader is not None:
            reader.close()


def test_agy_statusline_fails_open_on_unregistered_corrupt_json_and_bad_db(tmp_path):
    """Unregistered project, corrupt/ambiguous JSON, or non-SQLite hooks.db -> PROJECT none (brain)."""
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    _seed_hooks_db(ws, [
        ("conv-unreg", "agy_project", json.dumps({"project": "ghost", "by": "use", "at": "2026-12-28 00:00:00"})),
        ("conv-corrupt", "agy_project", "{not-json"),
        ("conv-both", "agy_project", json.dumps({"project": "demo", "follow": "other"})),
        ("conv-bad-slug", "agy_project", json.dumps({"project": "$(touch PWNED)", "by": "use"})),
    ])

    for cid in ("conv-unreg", "conv-corrupt", "conv-both", "conv-bad-slug"):
        out = _run_statusline(tmp_path, {
            "cwd": str(ws),
            "conversation_id": cid,
            "model": {"display_name": "Gemini"},
            "workspace": {"current_dir": str(ws)},
        }, workspace=ws)
        assert "PROJECT none (brain)" in out
    assert not (ws / "PWNED").exists()
    assert not (tmp_path / "PWNED").exists()

    # Non-SQLite hooks.db
    (ws / "database" / "hooks.db").write_text("definitely not sqlite", encoding="utf-8")
    out_bad_db = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-bad-db",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT none (brain)" in out_bad_db


def test_agy_statusline_sanitizes_session_id_identically_to_hook_state(tmp_path):
    """Non-alphanumeric chars in conversation_id map to '_' and truncate to 64 chars like hook_state._clean_session."""
    ws = tmp_path / "brain"
    proj = tmp_path / "demo"
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    _seed_hooks_db(ws, [
        ("conv_with_chars", "agy_project", json.dumps({"project": "demo", "by": "use", "at": "2026-12-28 00:00:00"})),
    ])

    out = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv.with:chars",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT demo (session)" in out


def test_bash_finds_git_bash_for_mingw64_and_cmd_layouts(tmp_path, monkeypatch):
    """SIMP-D2-314: Windows git on PATH can live under <Git>/mingw64/bin/git.exe
    as well as <Git>/cmd/git.exe; _bash() must find <Git>/bin/bash.exe for both."""
    git_root = tmp_path / "Git"
    bash_exe = git_root / "bin" / "bash.exe"
    bash_exe.parent.mkdir(parents=True)
    bash_exe.write_text("", encoding="utf-8")

    monkeypatch.delenv("CLAUDE_CODE_GIT_BASH_PATH", raising=False)

    for rel in (("cmd", "git.exe"), ("mingw64", "bin", "git.exe")):
        git_exe = git_root.joinpath(*rel)
        git_exe.parent.mkdir(parents=True, exist_ok=True)
        git_exe.write_text("", encoding="utf-8")
        monkeypatch.setattr(shutil, "which", lambda name, g=str(git_exe): g if name == "git" else None)
        assert _bash(is_windows=True) == str(bash_exe)


def _install_stub_hook_state(ws: Path, tab_key: str) -> None:
    """Place a deterministic `hook_state.py` inside `ws` so statusline's
    `agy_tab_key()` fallback works identically across Linux, macOS, and Windows."""
    hs = ws / "src" / "utils" / "agent_skills" / "memory" / "hook_state.py"
    hs.parent.mkdir(parents=True, exist_ok=True)
    hs.write_text(
        f"def agy_tab_key():\n    return {tab_key!r}\n",
        encoding="utf-8",
    )


def test_agy_statusline_falls_back_to_agy_tab_after_clear_and_with_empty_session_id(tmp_path):
    """SIMP-D1-348: when a brand-new cleared conversation has no agy_project/session row
    yet — or conversation_id is empty — statusline resolves via agy_tab -> last_root,
    never collides on a shared `-default` cache file, and respects explicit project=''."""
    ws = tmp_path / "brain"
    proj_a = tmp_path / "alpha"
    proj_b = tmp_path / "beta"
    (ws / "database").mkdir(parents=True)
    (proj_a / "database").mkdir(parents=True)
    (proj_b / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n"
        f"  alpha:\n    path: {proj_a}\n    prefix: ALPH\n"
        f"  beta:\n    path: {proj_b}\n    prefix: BETA\n",
        encoding="utf-8",
    )
    _install_stub_hook_state(ws, "agy-555-777")
    db = _seed_hooks_db(ws, [
        ("conv-old", "agy_project", json.dumps({"project": "alpha", "by": "use", "at": "2026-12-30 00:00:00"})),
        ("agy-555-777", "agy_tab", json.dumps({"last_root": "conv-old", "updated_at": "2026-12-30 00:00:00"})),
        ("conv-cleared", "agy_project", json.dumps({"project": "", "by": "clear", "at": "2026-12-30 00:00:01"})),
    ])

    # 1. Brand-new cleared conversation id with no row yet -> falls back to agy_tab -> alpha
    out_new = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-brand-new",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT alpha (session)" in out_new

    # 2. Explicit empty agy_project on current session does NOT fall back to agy_tab
    out_cleared = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "conv-cleared",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT none (brain)" in out_cleared

    # 3. Empty conversation_id resolves via agy_tab and NEVER writes `...-default` cache
    out_empty_1 = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "conversation_id": "",
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT alpha (session)" in out_empty_1
    assert not (tmp_path / "cache" / "agy-statusline-session-project-default").exists()

    # 4. Second tab / updated agy_tab with empty conversation_id sees beta immediately (no -default collision)
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
        ("conv-b", "agy_project", json.dumps({"project": "beta", "by": "use", "at": "2026-12-30 00:00:02"})),
    )
    conn.execute(
        "INSERT OR REPLACE INTO hook_session_state (session_id, hook, state) VALUES (?, ?, ?)",
        ("agy-555-777", "agy_tab", json.dumps({"last_root": "conv-b", "updated_at": "2026-12-30 00:00:02"})),
    )
    conn.commit()
    conn.close()

    out_empty_2 = _run_statusline(tmp_path, {
        "cwd": str(ws),
        "model": {"display_name": "Gemini"},
        "workspace": {"current_dir": str(ws)},
    }, workspace=ws)
    assert "PROJECT beta (session)" in out_empty_2
    assert not (tmp_path / "cache" / "agy-statusline-session-project-default").exists()
