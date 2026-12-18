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


def _bash():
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
    (ws / "database").mkdir(parents=True)
    (proj / "database").mkdir(parents=True)
    (ws / "projects.yaml").write_text(
        f"projects:\n  demo:\n    path: {proj}\n    prefix: DEMO\n",
        encoding="utf-8",
    )
    (ws / "database" / "config.json").write_text(
        json.dumps({"active_project": "demo"}),
        encoding="utf-8",
    )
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
    assert "PROJECT demo (setting) · plan · SBX · working" in out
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
