"""Protocol gate hook I/O contract (SIMP-D2-022): always exit 0, stdout is
empty or one JSON object, broken checks surface once per session as a
degraded marker, a missing distiller or sweep state is a clean skip."""
import io
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from memory import protocol_gate


@pytest.fixture
def gate_env(tmp_path, monkeypatch, fake_projects, on_branch):
    """Healthy gate environment on temp state: valid empty memory.db, valid
    empty tickets.db for the active project, no distiller or sweep state, temp hooks.db
    (SIMP-D2-038). Returns a runner: run(session_id) -> (exit_code, parsed_stdout|None)."""
    mem_db = tmp_path / "memory.db"
    con = sqlite3.connect(mem_db)
    con.execute("CREATE TABLE memory_entries (created_at TEXT, tags TEXT)")
    con.commit()
    con.close()
    monkeypatch.setattr(protocol_gate, "MEMORY_DB", mem_db)
    monkeypatch.setattr(protocol_gate, "DISTILLER_STATE", tmp_path / "distiller_state.json")
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", tmp_path / "memory_sweep_state.json")
    monkeypatch.setattr(protocol_gate, "FILE_SWEEP_STATE", tmp_path / "file_sweep_state.json")
    # keep the substitution check off this machine's real harness auto-memory dir
    monkeypatch.setattr(protocol_gate, "_REPO_ROOT", tmp_path)

    tickets_db = fake_projects["proj_dir"] / "database" / "tickets.db"
    con = sqlite3.connect(tickets_db)
    con.execute("CREATE TABLE tickets (resolved_at TEXT)")
    con.commit()
    con.close()
    on_branch("alpha-branch")  # active project: alpha -> tickets_db above

    from memory import hook_state
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    def run(session_id="s1", prompt=None, transcript_path=None):
        body = {"session_id": session_id}
        if prompt is not None:
            body["prompt"] = prompt
        if transcript_path is not None:
            body["transcript_path"] = str(transcript_path)
        payload = json.dumps(body).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = protocol_gate.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, mem_db=mem_db, tickets_db=tickets_db, tmp=tmp_path)


def quiet(out) -> bool:
    """A real prompt with nothing to say: no demand, no marker, no mode line,
    nothing degraded; only the standing reading step (SIMP-D1-297)."""
    return out == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                          "additionalContext": protocol_gate.READING_STEP}}

def test_healthy_quiet_prompt(gate_env):
    rc, out = gate_env.run()
    assert rc == 0
    assert quiet(out)  # nothing to demand, nothing degraded


def test_missing_audit_state_is_clean_skip(gate_env):
    # regression: this used to raise FileNotFoundError on every prompt
    rc, out = gate_env.run("skipcheck")
    assert rc == 0
    assert quiet(out)


def test_corrupt_memory_db_degrades_visibly_once(gate_env):
    gate_env.mem_db.write_bytes(b"not a sqlite file")
    rc, out = gate_env.run("deg1")
    assert rc == 0
    assert out is not None
    assert "degraded" in out["systemMessage"]
    assert "memory check failed" in out["systemMessage"]
    assert "doctor" in out["systemMessage"]
    # second prompt, same session: already reported, stays quiet
    rc, out = gate_env.run("deg1")
    assert rc == 0
    assert quiet(out)


def test_cadence_demand_fires(gate_env):
    con = sqlite3.connect(gate_env.tickets_db)
    con.executemany("INSERT INTO tickets (resolved_at) VALUES (?)",
                    [("2099-01-01 00:00:00",)] * 5)
    con.commit()
    con.close()
    rc, out = gate_env.run("cad1")
    assert rc == 0
    assert out["systemMessage"].startswith("[protocol-gate: cadence]")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "CADENCE: 5 tickets" in ctx
    assert "<protocol-gate>" in ctx and "</protocol-gate>" in ctx
    assert "not inferred" not in ctx  # honest preamble (SIMP-D2-022)


def test_stdout_is_single_json_object(gate_env):
    con = sqlite3.connect(gate_env.tickets_db)
    con.executemany("INSERT INTO tickets (resolved_at) VALUES (?)",
                    [("2099-01-01 00:00:00",)] * 5)
    con.commit()
    con.close()
    gate_env.mem_db.write_bytes(b"corrupt")  # demand + degraded in same prompt
    rc, out = gate_env.run("both1")
    assert rc == 0
    # memory.db corrupt -> cadence/substitution skipped, so only degraded marker
    assert "degraded" in out["systemMessage"]


def _insert_memory(db, created_at, tags=None):
    con = sqlite3.connect(db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (?, ?)",
                (created_at, json.dumps(tags) if tags else None))
    con.commit()
    con.close()


def _resolve_tickets(db, n, when):
    con = sqlite3.connect(db)
    con.executemany("INSERT INTO tickets (resolved_at) VALUES (?)", [(when,)] * n)
    con.commit()
    con.close()


def test_cadence_scoped_to_active_project(gate_env):
    # alpha's own last write is old; a NEWER write about another project must
    # not suppress alpha's cadence nag (SIMP-D2-022)
    _insert_memory(gate_env.mem_db, "2098-01-01 00:00:00", ["project:alpha"])
    _insert_memory(gate_env.mem_db, "2099-06-01 00:00:00", ["project:other"])
    _resolve_tickets(gate_env.tickets_db, 5, "2099-01-01 00:00:00")
    rc, out = gate_env.run("scope1")
    assert rc == 0
    assert "[protocol-gate: cadence]" in out["systemMessage"]


def test_cadence_global_fallback_before_first_tagged_write(gate_env):
    # no alpha-tagged entries yet -> global max applies (transition behavior)
    _insert_memory(gate_env.mem_db, "2099-06-01 00:00:00", None)
    _resolve_tickets(gate_env.tickets_db, 5, "2099-01-01 00:00:00")
    rc, out = gate_env.run("scope2")
    assert rc == 0
    assert quiet(out)


def test_state_durable_and_events_logged(gate_env):
    # once-per-session semantics now ride hooks.db (SIMP-D2-038): state row
    # upserted, one invocation event per run with a duration
    rc, out = gate_env.run("evt1")
    assert rc == 0
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    con.row_factory = sqlite3.Row
    events = con.execute(
        "SELECT check_name, outcome, duration_ms FROM hook_events WHERE hook='protocol_gate'"
    ).fetchall()
    state_rows = con.execute(
        "SELECT session_id, state FROM hook_session_state WHERE hook='protocol_gate'"
    ).fetchall()
    con.close()
    invocations = [e for e in events if e["check_name"] == "invocation"]
    assert len(invocations) == 1
    assert invocations[0]["outcome"] == "skipped"  # healthy quiet prompt
    assert invocations[0]["duration_ms"] is not None
    assert len(state_rows) == 1 and state_rows[0]["session_id"] == "evt1"
    assert json.loads(state_rows[0]["state"])["prompts"] == 1


# ── SIMP-D2-061 branch drift / SIMP-D2-062 ref drift ─────────────────────────

def test_branch_drift_fires_every_prompt_while_drifted(gate_env, on_branch):
    rc, out = gate_env.run("bd1")
    assert quiet(out)  # first prompt stamps the starting branch
    on_branch("other-branch")
    rc, out = gate_env.run("bd1")
    # SIMP-D2-160: the marker carries the remedy and the risk, not only the condition
    assert ("[branch-drift: session started on alpha-branch, now on other-branch — start a new session,"
            " or tickets and memory may be filed under the wrong project]") in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "BRANCH DRIFT" in ctx and "alpha-branch" in ctx and "other-branch" in ctx
    rc, out = gate_env.run("bd1")  # still drifted: fires again, no once-guard
    assert "[branch-drift:" in out["systemMessage"]
    on_branch("alpha-branch")
    rc, out = gate_env.run("bd1")  # back home: quiet
    assert quiet(out)


def test_session_start_prefers_the_sessionstart_stamp(gate_env):
    """SIMP-D2-108: protocol_gate adopts the SessionStart stamp instead of
    minting its own on the first prompt."""
    from memory import hook_state
    hook_state.stamp_session_start("ps1", "2026-01-01 00:00:00")
    gate_env.run("ps1")
    assert hook_state.get_state("protocol_gate", "ps1")["session_start"] == "2026-01-01 00:00:00"


def test_ref_drift_demands_reread_once(gate_env, fake_projects):
    import time
    rc, out = gate_env.run("rd1")
    assert quiet(out)
    time.sleep(1.1)  # session_start has second resolution
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("changed\n", encoding="utf-8")
    rc, out = gate_env.run("rd1")
    assert "ref_drift" in out["systemMessage"]
    assert "REF FILE CHANGED" in out["hookSpecificOutput"]["additionalContext"]
    assert "The copy injected at SessionStart is a snapshot" in out["hookSpecificOutput"]["additionalContext"]
    rc, out = gate_env.run("rd1")
    assert quiet(out)  # once per session


def test_ref_drift_in_read_mode_does_not_speak_of_an_injected_copy(gate_env, fake_projects):
    """SIMP-D2-176: a ref file too large to inject was read, not injected."""
    import time
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    _ref_state("rd3", mode="read", path=ref.as_posix(), lines=434, read_at="2026-10-20 10:00:00")
    rc, out = gate_env.run("rd3")
    assert quiet(out)
    time.sleep(1.1)  # session_start has second resolution
    ref.write_text("changed\n", encoding="utf-8")
    rc, out = gate_env.run("rd3")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (f"- REF FILE CHANGED: {ref.as_posix()} was modified after this session started. It was "
            f"too large to inject at SessionStart, so a read of it from before the change is out of "
            f"date — Read the whole file again now and follow the current version for the rest of "
            f"the session.") in ctx
    assert "snapshot" not in ctx and "injected at SessionStart" not in ctx


def test_ref_present_before_session_is_quiet(gate_env, fake_projects):
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    import time
    time.sleep(1.1)
    rc, out = gate_env.run("rd2")
    assert quiet(out)
    rc, out = gate_env.run("rd2")
    assert quiet(out)


# ── SIMP-D2-046 distiller queue ──────────────────────────────────────────────

def test_pending_distiller_candidates_surface_once(gate_env):
    import json as _json
    protocol_gate.DISTILLER_STATE.write_text(_json.dumps({"pending": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
    rc, out = gate_env.run("d1")
    assert "distiller" in out["systemMessage"]
    assert "PENDING MEMORY CANDIDATES: 2" in out["hookSpecificOutput"]["additionalContext"]
    rc, out = gate_env.run("d1")
    assert quiet(out)


# ── SIMP-D2-102 weekly retire sweep queue ────────────────────────────────────

def test_pending_sweep_candidates_surface_once(gate_env, monkeypatch):
    import json as _json
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", gate_env.tmp / "memory_sweep_state.json")
    protocol_gate.SWEEP_STATE.write_text(
        _json.dumps({"pending": [{"id": 180, "rule": "stale-event"}]}), encoding="utf-8")
    rc, out = gate_env.run("sw1")
    assert rc == 0
    assert "sweep" in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "PENDING RETIRE CANDIDATES: 1" in ctx and "nothing is retired until the user approves" in ctx
    # the MANDATORY proposal table (SIMP-D2-109), not a walk-through by rule
    assert "simplex memory sweep --review --json" in ctx and "proposal table" in ctx and "by rule" not in ctx
    rc, out = gate_env.run("sw1")
    assert quiet(out)


def test_missing_sweep_state_is_clean_skip(gate_env, monkeypatch):
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", gate_env.tmp / "absent_sweep_state.json")
    rc, out = gate_env.run("sw2")
    assert rc == 0 and quiet(out)


# ── SIMP-D2-233 weekly file sweep queue ──────────────────────────────────────

FILE_DEMAND = (
    "- PENDING FILE CANDIDATES: 2 files in simplex_mind look unused (weekly file sweep). Render the "
    "MANDATORY file proposal table for the user this session (rule 640: simplex files review --json, then "
    "simplex files resolve <ids> --archive | --keep \"<reason>\" --until <date> | --reject) — nothing leaves "
    "the repo until the user decides; archived files go to simplex_archive outside the repo, never deleted.")


def test_pending_file_candidates_surface_once(gate_env):
    import file_sweep
    protocol_gate.FILE_SWEEP_STATE.write_text(json.dumps({"pending": [
        {"id": "F1", "path": "a.md", "rule": "unreached"}, {"id": "F2", "path": "b.py", "rule": "test-only"}]}),
        encoding="utf-8")
    assert file_sweep.pending_count(protocol_gate.FILE_SWEEP_STATE) == 2        # the same count
    rc, out = gate_env.run("fs1")
    assert rc == 0
    assert "file_sweep" in out["systemMessage"]
    assert FILE_DEMAND in out["hookSpecificOutput"]["additionalContext"].splitlines()
    rc, out = gate_env.run("fs1")
    assert quiet(out)                                                          # once per session
    rc, out = gate_env.run("fs2")
    assert FILE_DEMAND in out["hookSpecificOutput"]["additionalContext"].splitlines()   # a new session


def test_a_file_sweep_state_with_nothing_pending_or_none_is_quiet(gate_env):
    rc, out = gate_env.run("fs3")
    assert rc == 0 and quiet(out)                                              # never ran
    protocol_gate.FILE_SWEEP_STATE.write_text(json.dumps({"last_run": "x", "pending": []}), encoding="utf-8")
    rc, out = gate_env.run("fs4")
    assert rc == 0 and quiet(out)


def test_an_unreadable_file_sweep_state_degrades_visibly(gate_env):
    protocol_gate.FILE_SWEEP_STATE.write_text("{nope", encoding="utf-8")
    rc, out = gate_env.run("fs5")
    assert rc == 0 and "degraded" in out["systemMessage"] and "file_sweep" in out["systemMessage"]



# --- preference / correction detector (SIMP-D2-095, MemPalace adoption E) ---

NEUTRAL = "please run the tests and report the summary line"


def _ctx(out):
    return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")


def test_preference_phrase_demands_a_memory_write(gate_env):
    rc, out = gate_env.run("pref1", prompt="from now on always ask before you push anything")
    assert rc == 0 and out is not None
    assert "preference" in out["systemMessage"]
    assert "PREFERENCE/CORRECTION DETECTED" in _ctx(out)
    assert '"from now on"' in _ctx(out)


def test_spec_language_does_not_fire(gate_env):
    rc, out = gate_env.run("pref2", prompt="the function should never return null and always close the file")
    assert rc == 0 and quiet(out)


def test_unrecorded_preference_is_re_demanded_once(gate_env):
    gate_env.run("pref3", prompt="i'd prefer shorter answers")
    rc, out = gate_env.run("pref3", prompt=NEUTRAL)
    assert "was not recorded" in _ctx(out)
    rc, out = gate_env.run("pref3", prompt=NEUTRAL)
    assert quiet(out)


def test_recorded_preference_is_not_re_demanded(gate_env):
    gate_env.run("pref4", prompt="stop doing that every time")
    con = sqlite3.connect(gate_env.mem_db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (datetime('now', '+1 minute'), NULL)")
    con.commit()
    con.close()
    rc, out = gate_env.run("pref4", prompt=NEUTRAL)
    assert quiet(out)


def test_detector_is_throttled_for_three_prompts(gate_env):
    _, first = gate_env.run("pref5", prompt="from now on write tests first")   # prompt 1: fires
    assert "DETECTED" in _ctx(first)
    gate_env.run("pref5", prompt=NEUTRAL)                                    # prompt 2: re-demand
    _, third = gate_env.run("pref5", prompt="i'd rather you asked first")    # prompt 3: throttled
    assert "DETECTED" not in _ctx(third)
    _, fourth = gate_env.run("pref5", prompt="i'd rather you asked first")   # prompt 4: fires again
    assert "DETECTED" in _ctx(fourth)


def test_preference_outcomes_logged_with_phrase(gate_env):
    gate_env.run("pref6", prompt="please don't add comments to every line")
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='protocol_gate' "
                       "AND check_name='preference'").fetchall()
    con.close()
    assert rows and rows[0][0] == "fired" and "please don't" in rows[0][1]


# --- cadence follow-up evidence (SIMP-D2-095, the H measurement) ---

def _resolve_five(gate_env):
    con = sqlite3.connect(gate_env.tickets_db)
    con.executemany("INSERT INTO tickets (resolved_at) VALUES (?)", [("2099-01-01 00:00:00",)] * 5)
    con.commit()
    con.close()


def _followups(gate_env):
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='protocol_gate' "
                       "AND check_name='cadence_followup'").fetchall()
    con.close()
    return rows


def test_cadence_demand_ignored_for_two_prompts_is_logged(gate_env):
    _resolve_five(gate_env)
    _, out = gate_env.run("cf1")
    assert "[protocol-gate: cadence]" in out["systemMessage"]
    gate_env.run("cf1", prompt=NEUTRAL)
    assert _followups(gate_env) == []          # one prompt of grace
    gate_env.run("cf1", prompt=NEUTRAL)
    rows = _followups(gate_env)
    assert len(rows) == 1 and rows[0][0] == "ignored"
    gate_env.run("cf1", prompt=NEUTRAL)
    assert len(_followups(gate_env)) == 1      # logged once, then cleared


def test_cadence_demand_followed_by_a_write_is_logged_as_written(gate_env):
    _resolve_five(gate_env)
    gate_env.run("cf2")
    con = sqlite3.connect(gate_env.mem_db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (datetime('now', '+1 minute'), NULL)")
    con.commit()
    con.close()
    gate_env.run("cf2", prompt=NEUTRAL)
    rows = _followups(gate_env)
    assert len(rows) == 1 and rows[0][0] == "written"


def test_pasted_or_harness_prompts_do_not_fire(gate_env):
    """Skill bodies, review templates and pasted documents arrive as user
    prompts; they are not the user's words (replay 2026-09-06: most false
    fires came from them)."""
    long_paste = "from now on " + ("lorem ipsum " * 200)
    _, out = gate_env.run("pref7", prompt=long_paste)
    assert quiet(out)
    _, out = gate_env.run("pref7", prompt="[IMPORTANT: The user has invoked the plan skill] going forward do X")
    assert quiet(out)
    _, out = gate_env.run("pref7", prompt="Base directory for this skill: C:/x\n# Guide\nAlways check the console")
    assert quiet(out)


def test_narrative_time_phrases_do_not_fire(gate_env):
    _, out = gate_env.run("pref8", prompt="the building will be more complicated in the future, remember that the map is big")
    assert quiet(out)


# --- notification and harness turns are not the user's (SIMP-D2-148) ---

NOTIFICATION = ("<system-reminder>\n[SYSTEM NOTIFICATION - NOT USER INPUT]\n"
                "This is an automated background-task event, NOT a message from the user.\n\n"
                "<task-notification>\n<task-id>a82dec37367246707</task-id>\n"
                "<summary>Agent \"Verify wave 2\" finished</summary>\n</task-notification>\n</system-reminder>")
USAGE_RESET = ("Your claude.ai usage limit has reset. Continue the task you were working on when the "
               "limit was reached; do not repeat work that is already complete.")


def _invocations(gate_env):
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='protocol_gate' "
                       "AND check_name='invocation' ORDER BY id").fetchall()
    con.close()
    return rows


@pytest.mark.parametrize("prompt, reason", [(NOTIFICATION, "task-notification"),
                                            (USAGE_RESET, "harness-prompt")])
def test_demand_due_on_a_non_user_turn_waits_for_the_next_real_prompt(gate_env, prompt, reason):
    from memory import hook_state
    protocol_gate.DISTILLER_STATE.write_text(json.dumps({"pending": [{"id": "a"}]}), encoding="utf-8")
    rc, out = gate_env.run("nt1", prompt=prompt)
    assert rc == 0 and out is None                                # no demand on the notice, no reading step
    assert hook_state.get_state("protocol_gate", "nt1") is None   # nothing counted, nothing consumed
    assert _invocations(gate_env) == [("skipped", reason)]
    rc, out = gate_env.run("nt1", prompt=NEUTRAL)
    assert "PENDING MEMORY CANDIDATES: 1" in _ctx(out)            # not lost: fires on the real prompt
    rc, out = gate_env.run("nt1", prompt=NEUTRAL)
    assert quiet(out)                                            # and still only once per session


def test_notification_turns_do_not_advance_the_prompt_counter(gate_env):
    from memory import hook_state
    gate_env.run("nt2", prompt=NEUTRAL)
    for _ in range(5):
        gate_env.run("nt2", prompt=NOTIFICATION)
    gate_env.run("nt2", prompt=USAGE_RESET)
    assert hook_state.get_state("protocol_gate", "nt2")["prompts"] == 1


def test_preference_follow_up_is_not_spent_on_a_notification_turn(gate_env):
    gate_env.run("nt3", prompt="i'd prefer shorter answers")
    rc, out = gate_env.run("nt3", prompt=NOTIFICATION)
    assert out is None
    rc, out = gate_env.run("nt3", prompt=NEUTRAL)
    assert "was not recorded" in _ctx(out)


def test_cadence_grace_counts_real_prompts_only(gate_env):
    _resolve_five(gate_env)
    gate_env.run("nt4")
    for _ in range(3):
        gate_env.run("nt4", prompt=NOTIFICATION)
    assert _followups(gate_env) == []          # three notices are not two ignored prompts
    gate_env.run("nt4", prompt=NEUTRAL)
    gate_env.run("nt4", prompt=NEUTRAL)
    assert [r[0] for r in _followups(gate_env)] == ["ignored"]


# --- auto-memory folder follows Claude Code's naming rule (SIMP-D2-148) ---

def test_substitution_check_finds_the_auto_memory_folder_for_a_path_with_a_space(gate_env, monkeypatch):
    """The old rule replaced only : \\ / _ . — a launch path holding any other
    character (a space, a dash-less symbol) pointed at a folder that is not there."""
    import _common
    home = gate_env.tmp / "home"
    repo = gate_env.tmp / "my brain (v2)"
    repo.mkdir()
    automem = home / ".claude" / "projects" / _common.claude_project_folder(repo) / "memory"
    automem.mkdir(parents=True)
    (automem / "MEMORY.md").write_text("- a project fact filed in the wrong system\n", encoding="utf-8")
    monkeypatch.setattr(protocol_gate, "_REPO_ROOT", repo)
    monkeypatch.setattr(protocol_gate.Path, "home", staticmethod(lambda: home))
    con = sqlite3.connect(gate_env.mem_db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (datetime('now', '-3 hours'), NULL)")
    con.commit()
    con.close()
    rc, out = gate_env.run("sub1", prompt=NEUTRAL)
    assert "[protocol-gate: substitution]" in out["systemMessage"]
    assert "MEMORY ROUTING" in _ctx(out)


def test_substitution_check_is_quiet_when_the_folder_name_is_unknowable(gate_env, monkeypatch):
    monkeypatch.setattr(protocol_gate, "claude_project_folder", lambda p: None)   # path past 200 chars
    con = sqlite3.connect(gate_env.mem_db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (datetime('now', '-3 hours'), NULL)")
    con.commit()
    con.close()
    rc, out = gate_env.run("sub2", prompt=NEUTRAL)
    assert rc == 0 and quiet(out)


# ── SIMP-D1-079: delegation — launches against ticket writes ─────────────────

OLD, LATER = "2000-01-01 00:00:00", "2099-01-01 00:00:00"


def _full_tickets(db, rows=()):
    """Build (or replace the fixture's one-column) tickets table with the columns the
    two SIMP-D1-079 checks read; rows are (id, status, created, updated, resolved)."""
    con = sqlite3.connect(db)
    con.execute("DROP TABLE IF EXISTS tickets")
    con.execute("CREATE TABLE tickets (id TEXT, status TEXT, created_at TEXT, updated_at TEXT, "
                "resolved_at TEXT)")
    con.executemany("INSERT INTO tickets VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()
    con.close()


def _set_ticket(db, ticket_id, status, updated, resolved=None):
    con = sqlite3.connect(db)
    con.execute("UPDATE tickets SET status = ?, updated_at = ?, resolved_at = ? WHERE id = ?",
                (status, updated, resolved, ticket_id))
    con.commit()
    con.close()


def _launch(n, session="dg1", agent_type="code-reviewer", ticket="ALPH-T9-001", outcome="launched"):
    from memory import hook_state
    for _ in range(n):
        assert hook_state.log_launch(session, agent_type, outcome, ticket=ticket)


def test_three_launches_after_the_last_ticket_write_demand_the_dispatch_notes(gate_env):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(2)
    _launch(1, agent_type="scribe", ticket=None)
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert out["systemMessage"] == "[protocol-gate: delegation]"
    ctx = _ctx(out)
    assert "DELEGATION: 3 agents were launched" in ctx
    assert "code-reviewer for ALPH-T9-001, code-reviewer for ALPH-T9-001, scribe (no ticket named)" in ctx
    assert "simplex agents --session dg1" in ctx


def test_a_ticket_write_after_the_launches_keeps_the_gate_quiet(gate_env):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, LATER, None)])
    _launch(3)
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert quiet(out)


def test_searches_plans_refusals_and_other_sessions_are_not_dispatches(gate_env):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(2)                                   # two dispatches: under the threshold
    for allowed in protocol_gate._allow_without_file():
        _launch(2, agent_type=allowed, ticket=None)
    _launch(3, agent_type="general-purpose", outcome="refused")
    _launch(3, session="another")
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert quiet(out)
    _launch(1)                                   # the third dispatch
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert "DELEGATION: 3 agents" in _ctx(out)


def test_delegation_demand_repeats_only_after_three_more_prompts(gate_env):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(3)
    fired = [not quiet(gate_env.run("dg1", prompt=NEUTRAL)[1]) for _ in range(5)]
    assert fired == [True, False, False, True, False]


def test_launches_that_name_no_ticket_are_asked_about_once_with_a_way_out(gate_env):
    """Three lookups in a question: session have no work ticket to write on."""
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(3, agent_type="researcher", ticket=None)
    outs = [gate_env.run("dg1", prompt=NEUTRAL)[1] for _ in range(7)]
    assert [not quiet(o) for o in outs] == [True] + [False] * 6
    assert "ignore this line" in _ctx(outs[0])
    _launch(1, agent_type="researcher", ticket=None)        # a further launch raises it once more
    fired = [not quiet(gate_env.run("dg1", prompt=NEUTRAL)[1]) for _ in range(4)]
    assert fired == [True, False, False, False]


def test_delegation_is_silent_on_a_ticket_table_without_the_columns(gate_env):
    _launch(3)                                   # the fixture's table holds resolved_at only
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert rc == 0 and quiet(out)               # skipped, not degraded


def test_delegation_reason_is_logged(gate_env):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(4)
    gate_env.run("dg1", prompt=NEUTRAL)
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    (reason,) = con.execute("SELECT reason FROM hook_events WHERE hook='protocol_gate' "
                            "AND check_name='delegation' AND outcome='fired'").fetchone()
    con.close()
    assert reason == f"4 launches since {OLD}"


# ── SIMP-D1-079: clear due — a completed piece in a large context ────────────

def _assistant(tokens, sidechain=False):
    return {"type": "assistant", "isSidechain": sidechain,
            "message": {"role": "assistant", "usage": {
                "input_tokens": 2, "cache_creation_input_tokens": 98,
                "cache_read_input_tokens": tokens - 100, "output_tokens": 5000}}}


def _transcript(path, *records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def _big(gate_env, tokens=600_000):
    return _transcript(gate_env.tmp / "session.jsonl",
                       {"type": "user", "message": {"role": "user", "content": "go"}},
                       _assistant(tokens), {"type": "last-prompt"})


@pytest.fixture
def clock(gate_env, monkeypatch):
    """The gate's clock and the session start, set by the test: the mark the
    clear-due check keeps is a second-precision stamp, so events are placed
    around it by hand."""
    from memory import hook_state
    now = ["2026-01-01 10:00:00"]
    monkeypatch.setattr(protocol_gate, "_now", lambda: now[0])
    hook_state.stamp_session_start("cd1", "2026-01-01 09:00:00")
    return now


def _evidence(gate_env, when, kind="commit", passed=1, session="cd1"):
    from memory import hook_state
    con = hook_state.get_connection()
    con.execute("INSERT INTO evidence (session_id, kind, tool, passed, scope, created_at) "
                "VALUES (?, ?, 'Bash', ?, 'git commit -m x', ?)", (session, kind, passed, when))
    con.commit()
    con.close()


def test_a_commit_in_a_large_context_demands_the_hand_over_once(gate_env, clock):
    _evidence(gate_env, "2026-01-01 09:30:00")
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert out["systemMessage"] == "[protocol-gate: clear_due]"
    ctx = _ctx(out)
    assert "CLEAR DUE: a piece of work was completed since the last check (1 commit)" in ctx
    assert "about 600,000 tokens (large from 500,000)" in ctx
    assert 'HAND-OVER:' in ctx and "/clear" in ctx and "RESUME line" in ctx
    clock[0] = "2026-01-01 10:05:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert quiet(out)                                    # once per completed piece
    _evidence(gate_env, "2026-01-01 10:06:00")
    _evidence(gate_env, "2026-01-01 10:07:00")
    clock[0] = "2026-01-01 10:10:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert "(2 commits)" in _ctx(out)                     # the next piece raises it again


def test_no_completed_piece_no_demand_however_large_the_context(gate_env, clock):
    _evidence(gate_env, "2026-01-01 09:30:00", kind="test")           # a test run is not a piece
    _evidence(gate_env, "2026-01-01 09:31:00", passed=0)              # a commit that failed
    _evidence(gate_env, "2026-01-01 09:32:00", passed=None)           # a commit nobody saw succeed
    _evidence(gate_env, "2026-01-01 09:33:00", session="another")     # someone else's commit
    _evidence(gate_env, "2026-01-01 08:00:00")                        # before this session started
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env, 900_000))
    assert quiet(out)


def test_a_piece_finished_in_a_small_context_does_not_raise_the_demand_later(gate_env, clock):
    _evidence(gate_env, "2026-01-01 09:30:00")
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env, 60_000))
    assert quiet(out)                                    # below the threshold
    clock[0] = "2026-01-01 10:30:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env, 600_000))
    assert quiet(out)                                    # large now, but mid-piece: nothing new completed


def test_an_unreadable_transcript_is_silent_and_loses_nothing(gate_env, clock):
    _evidence(gate_env, "2026-01-01 09:30:00")
    rc, out = gate_env.run("cd1", prompt=NEUTRAL)                                  # no path in the payload
    assert rc == 0 and quiet(out)
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=gate_env.tmp / "gone.jsonl")
    assert rc == 0 and quiet(out)                                                 # no such file
    empty = _transcript(gate_env.tmp / "empty.jsonl", {"type": "user"})
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=empty)
    assert rc == 0 and quiet(out)                                                 # no response yet
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert "CLEAR DUE" in _ctx(out)                                                # the mark had stayed


def test_a_parked_or_resolved_ticket_is_a_completed_piece_once_per_status(gate_env, clock):
    _full_tickets(gate_env.tickets_db, [
        ("ALPH-T9-001", "in_progress", OLD, "2026-01-01 09:10:00", None),
        ("ALPH-T9-002", "done", OLD, "2026-01-01 08:00:00", "2026-01-01 08:00:00")])   # before the session
    big = _big(gate_env)
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert quiet(out)                                    # in progress: nothing completed
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "pending_user_verification", "2026-01-01 10:01:00")
    clock[0] = "2026-01-01 10:02:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert "(ALPH-T9-001 parked)" in _ctx(out)
    # a note on the parked ticket moves updated_at; that is not a second completion
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "pending_user_verification", "2026-01-01 10:03:00")
    clock[0] = "2026-01-01 10:04:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert quiet(out)
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "done", "2026-01-01 10:05:00", "2026-01-01 10:05:00")
    clock[0] = "2026-01-01 10:06:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert "(ALPH-T9-001 resolved)" in _ctx(out)


def test_the_large_context_threshold_comes_from_config_when_set(gate_env, clock):
    (gate_env.tmp / "database").mkdir(exist_ok=True)
    cfg = gate_env.tmp / "database" / "config.json"
    cfg.write_text(json.dumps({"clear_context_tokens": 800_000}), encoding="utf-8")
    assert protocol_gate.clear_threshold() == 800_000
    _evidence(gate_env, "2026-01-01 09:30:00")
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env, 600_000))
    assert quiet(out)
    for bad in ({"clear_context_tokens": "many"}, {"clear_context_tokens": 0}, {"clear_context_tokens": True}, {}):
        cfg.write_text(json.dumps(bad), encoding="utf-8")
        assert protocol_gate.clear_threshold() == protocol_gate.CLEAR_CONTEXT_TOKENS
    cfg.write_text("{not json", encoding="utf-8")
    assert protocol_gate.clear_threshold() == protocol_gate.CLEAR_CONTEXT_TOKENS


def test_context_is_the_last_main_session_response(tmp_path):
    path = _transcript(tmp_path / "t.jsonl",
                       _assistant(40_000), {"type": "user"}, _assistant(120_000),
                       _assistant(900_000, sidechain=True),                       # a subagent's record
                       {"type": "assistant", "message": {"model": "<synthetic>", "usage": {
                           "input_tokens": 0, "cache_creation_input_tokens": 0,
                           "cache_read_input_tokens": 0, "output_tokens": 0}}},   # an error notice
                       {"type": "attachment", "note": "usage"})
    assert protocol_gate.context_tokens(path) == 120_000    # input + cache_creation + cache_read; output left out
    assert protocol_gate.context_tokens(str(path)) == 120_000


def test_context_reader_widens_its_window_past_a_long_tail(tmp_path, monkeypatch):
    monkeypatch.setattr(protocol_gate, "TRANSCRIPT_TAIL_BYTES", (300, 100_000))
    path = _transcript(tmp_path / "t.jsonl", _assistant(120_000),
                       {"type": "user", "message": {"content": "x" * 5000}})     # a large tool result
    assert protocol_gate.context_tokens(path) == 120_000
    monkeypatch.setattr(protocol_gate, "TRANSCRIPT_TAIL_BYTES", (300, 600))
    assert protocol_gate.context_tokens(path) is None       # beyond both windows: unknown, not guessed


def test_a_cleared_session_starts_its_own_count(gate_env, clock):
    """After /clear the session id is new: the old session's commit and launches are not its own."""
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _evidence(gate_env, "2026-01-01 09:30:00")
    _launch(3, session="cd1")
    rc, out = gate_env.run("fresh", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert quiet(out)


def test_clear_due_names_four_completed_things_and_counts_the_rest(gate_env, clock):
    _full_tickets(gate_env.tickets_db, [
        (f"ALPH-T9-00{i}", "done", OLD, f"2026-01-01 09:1{i}:00", f"2026-01-01 09:1{i}:00") for i in range(1, 7)])
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert ("(ALPH-T9-001 resolved, ALPH-T9-002 resolved, ALPH-T9-003 resolved, ALPH-T9-004 resolved, "
            "+2 more)") in _ctx(out)


# ── SIMP-D1-079, piece 4 review: findings I1, M1, M3 ─────────────────────────

def test_a_note_on_a_ticket_parked_before_the_session_is_not_a_completed_piece(gate_env, clock):
    """The review round: the user's marks are recorded as findings on a ticket parked days
    ago. That moves its updated_at into this session; nothing was completed (finding I1)."""
    _full_tickets(gate_env.tickets_db, [
        ("ALPH-T9-001", "pending_user_verification", OLD, "2025-12-31 12:00:00", None)])
    big = _big(gate_env)
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert quiet(out)                                    # the first look sets the baseline
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "pending_user_verification", "2026-01-01 10:01:00")
    clock[0] = "2026-01-01 10:02:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert quiet(out)                                    # a note, not a parking
    # reopened for the fix, then parked again: that is a piece completed in this session
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "in_progress", "2026-01-01 10:03:00")
    clock[0] = "2026-01-01 10:04:00"
    assert quiet(gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)[1])
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "pending_user_verification", "2026-01-01 10:05:00")
    clock[0] = "2026-01-01 10:06:00"
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=big)
    assert "(ALPH-T9-001 parked)" in _ctx(out)


def test_a_ticket_parked_while_the_transcript_was_unreadable_is_weighed_later(gate_env, clock):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    assert quiet(gate_env.run("cd1", prompt=NEUTRAL)[1])                # baseline: nothing parked
    _set_ticket(gate_env.tickets_db, "ALPH-T9-001", "pending_user_verification", "2026-01-01 10:01:00")
    assert quiet(gate_env.run("cd1", prompt=NEUTRAL)[1])                # parked, but no transcript
    rc, out = gate_env.run("cd1", prompt=NEUTRAL, transcript_path=_big(gate_env))
    assert "(ALPH-T9-001 parked)" in _ctx(out)


def test_a_broken_agent_guard_degrades_the_delegation_check_alone(gate_env, monkeypatch):
    def broken():
        raise SyntaxError("agent_guard.py does not parse")
    monkeypatch.setattr(protocol_gate, "_allow_without_file", broken)
    protocol_gate.DISTILLER_STATE.write_text(json.dumps({"pending": [{"id": "a"}]}), encoding="utf-8")
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert rc == 0
    assert "delegation check failed (SyntaxError)" in out["systemMessage"]
    assert "PENDING MEMORY CANDIDATES: 1" in _ctx(out)    # the other checks still ran


def test_the_allow_list_is_the_agent_guards_own(gate_env):
    import agent_guard
    assert protocol_gate._allow_without_file() == tuple(agent_guard.ALLOW_WITHOUT_FILE)


@pytest.fixture
def temp_brain(gate_env, monkeypatch):
    """The brain's own project entry (prefix SIMP) holds the real repo path, set at import;
    point it at the temp root so no test reads this machine's tickets.db."""
    import project_resolver
    monkeypatch.setitem(project_resolver._SIMPLEX_MIND_ENTRY, "path", str(gate_env.tmp))
    return gate_env.tmp / "database" / "tickets.db"


def test_a_note_on_a_work_ticket_outside_the_routed_db_quiets_delegation(gate_env, temp_brain):
    """Finding M3: a brain ticket worked from a project branch lives in the brain's DB."""
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    brain_db = temp_brain
    brain_db.parent.mkdir(exist_ok=True)
    _full_tickets(brain_db, [("SIMP-T9-001", "in_progress", OLD, OLD, None)])
    _launch(3, ticket="ALPH-T9-001,SIMP-T9-001")
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert "DELEGATION: 3 agents" in _ctx(out)            # neither DB was written after the launches
    _set_ticket(brain_db, "SIMP-T9-001", "in_progress", LATER)
    for _ in range(3):
        rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert quiet(out)                                    # the note in the brain's DB counts


def test_a_named_ticket_whose_db_is_missing_or_unknown_is_left_out(gate_env, temp_brain):
    _full_tickets(gate_env.tickets_db, [("ALPH-T9-001", "in_progress", OLD, OLD, None)])
    _launch(3, ticket="SIMP-T9-001,ZZZZ-T9-004")          # no brain DB in the temp root, no such project
    rc, out = gate_env.run("dg1", prompt=NEUTRAL)
    assert rc == 0 and "DELEGATION: 3 agents" in _ctx(out) and "degraded" not in out["systemMessage"]



# ── SIMP-D1-121 setting drift / branch drift in setting mode ─────────────────

def _register_beta(fake_projects):
    import project_resolver
    beta = fake_projects["root"] / "proj_beta"
    (beta / "database").mkdir(parents=True, exist_ok=True)
    with open(fake_projects["yaml"], "a", encoding="utf-8") as f:
        f.write(f"  beta:\n    path: {beta}\n    ticket_prefix: BETA\n    branch: beta-branch\n")
    project_resolver._projects_cache = None


@pytest.mark.parametrize("start,live", [(None, "beta"), ("alpha", None), ("alpha", "beta")])
def test_setting_drift_fires_every_prompt_for_each_mismatch(gate_env, fake_projects, start, live):
    import project_resolver
    from memory import hook_state
    _register_beta(fake_projects)
    hook_state.stamp_session_start("sd1", "2026-10-19 08:00:00", project=start)
    if live:
        project_resolver.set_active_setting(live)
    for _ in range(2):   # no once-guard: every prompt while drifted
        rc, out = gate_env.run("sd1")
        assert rc == 0
        assert (f"[setting-drift: session started with {start or 'no project'}, setting now "
                f"{live or 'none'} — start a new session (/clear or a fresh session; a resumed session "
                f"keeps its project)]") in out["systemMessage"]
        assert "setting_drift" in out["systemMessage"] and "setting-invalid" not in out["systemMessage"]
        ctx = out["hookSpecificOutput"]["additionalContext"]
        assert "SETTING DRIFT" in ctx and ("Start a new session to pick up the new setting (/clear or a "
                                           "fresh session; a resumed session keeps its project).") in ctx
        assert "Restart Claude Code" not in ctx
        if start:
            assert f"keep routing tickets and memory to this session's project '{start}'" in ctx
        else:
            assert ("This session started with no project and keeps none: its hooks and shell-run brain "
                    "tools do not follow the new setting.") in ctx
            assert "hooks now follow the new setting" not in ctx
    assert hook_state.get_state("protocol_gate", "sd1")["setting_drift"] == [start, live, "setting"]


@pytest.mark.parametrize("project", [None, "alpha"])
def test_setting_drift_quiet_when_the_setting_matches_the_stamp(gate_env, project):
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("sq1", "2026-10-19 08:00:00", project=project)
    if project:
        project_resolver.set_active_setting(project)
    rc, out = gate_env.run("sq1")
    assert quiet(out)


INVALID_MARKER = ("[setting-invalid: gone is not a registered project; sessions ignore it"
                  " — run simplex doctor]")


def test_invalid_setting_without_a_stamp_demands_once_and_is_no_drift(gate_env):
    """R12: a setting naming no registered project is ignored by every session,
    so it is not drift (a restart changes nothing); it is said once per session."""
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("si1", "2026-10-19 08:00:00")
    project_resolver.set_active_setting("gone")
    rc, out = gate_env.run("si1")
    assert INVALID_MARKER in out["systemMessage"] and "setting-drift" not in out["systemMessage"]
    assert "[protocol-gate: setting_invalid]" in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "SETTING INVALID" in ctx and "'gone', which is not a registered project" in ctx
    assert "SETTING DRIFT" not in ctx
    rc, out = gate_env.run("si1")
    assert quiet(out)                                   # once per session
    rc, out = gate_env.run("si2")                        # another session hears it once too
    assert INVALID_MARKER in out["systemMessage"]


def test_stamp_and_invalid_setting_is_drift_to_none_plus_invalid_once(gate_env):
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("si3", "2026-10-19 08:00:00", project="alpha")
    project_resolver.set_active_setting("gone")
    rc, out = gate_env.run("si3")
    drift = ("[setting-drift: session started with alpha, setting now none — start a new session "
             "(/clear or a fresh session; a resumed session keeps its project)]")
    assert drift in out["systemMessage"] and INVALID_MARKER in out["systemMessage"]
    assert hook_state.get_state("protocol_gate", "si3")["setting_drift"] == ["alpha", None, "setting"]
    rc, out = gate_env.run("si3")
    assert drift in out["systemMessage"] and "setting-invalid" not in out["systemMessage"]


def test_branch_drift_in_setting_mode_says_routing_stays_with_the_stamp(gate_env, on_branch):
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("bs1", "2026-10-19 08:00:00", project="alpha")
    project_resolver.set_active_setting("alpha")
    rc, out = gate_env.run("bs1")
    assert quiet(out)
    on_branch("other-branch")
    rc, out = gate_env.run("bs1")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "BRANCH DRIFT" in ctx and "route by the CURRENT" not in ctx
    assert ("Ticket and memory routing stays with this session's project 'alpha', but the brain "
            "code that runs changed with the checkout") in ctx
    assert "Return to 'alpha-branch', or start a new session (/clear or a fresh session;" in ctx
    assert ("[branch-drift: session started on alpha-branch, now on other-branch — start a new session;"
            " tickets and memory stay with this session's project alpha]") in out["systemMessage"]
    assert "filed under the wrong project" not in out["systemMessage"]


def test_branch_drift_wording_unchanged_in_branch_mode(gate_env, on_branch):
    rc, out = gate_env.run("bb1")
    on_branch("other-branch")
    rc, out = gate_env.run("bb1")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (
        "- BRANCH DRIFT: this session started on simplex_mind branch 'alpha-branch' but "
        "the checkout is now on 'other-branch'. Ticket and memory writes route by the CURRENT "
        "branch, while your context (and any subagent definitions loaded at launch) belong "
        "to 'alpha-branch'. Branch switches are session boundaries: return to "
        "'alpha-branch', or start a new session on 'other-branch'. Until then pass explicit "
        "--target/--scope on every write and expect recall to differ.") in ctx
    assert "setting-drift" not in out["systemMessage"]
    assert (" [branch-drift: session started on alpha-branch, now on other-branch — start a new session,"
            " or tickets and memory may be filed under the wrong project]") in out["systemMessage"]


def test_gate_resolves_through_the_session_stamp(gate_env, on_branch, tmp_path):
    """The gate pins its session: with the checkout on an unmapped branch and the
    stamp naming alpha, the ref-drift check still sees alpha's ref file."""
    import os
    from memory import hook_state
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    os.utime(ref, (2_000_000_000, 2_000_000_000))      # modified after the stamp below
    hook_state.stamp_session_start("rs1", "2026-10-19 08:00:00", project="alpha")
    on_branch("develop")                               # no setting, no mapped branch: only the stamp
    rc, out = gate_env.run("rs1")
    assert "REF FILE CHANGED" in out["hookSpecificOutput"]["additionalContext"]


# ── SIMP-D2-176: the ref file too large to inject is read before anything else ─

REF_UNREAD_PATH = "/projects/alpha/CLAUDE.md.ref"


def _ref_state(session_id, **state):
    from memory import hook_state
    hook_state.set_state(hook_state.REF_FILE_HOOK, session_id, state)


def test_an_unread_ref_file_is_demanded_on_every_prompt(gate_env):
    _ref_state("ru1", mode="read", path=REF_UNREAD_PATH, lines=434, read_at=None)
    for _ in range(2):
        rc, out = gate_env.run("ru1", prompt="what is next")
        assert rc == 0
        assert out["systemMessage"].startswith("[protocol-gate: ref_unread]")
        assert f"[ref-file-unread: {REF_UNREAD_PATH}]" in out["systemMessage"]
        assert (f"- REF FILE NOT READ: {REF_UNREAD_PATH} (434 lines) was too large for the "
                f"10,000-character hook limit, so it was not injected at session start. Read the whole "
                f"file now with the Read tool, before anything else, and follow it for the rest of the "
                f"session.") in out["hookSpecificOutput"]["additionalContext"]


def test_a_recorded_read_ends_the_demand(gate_env):
    _ref_state("ru2", mode="read", path=REF_UNREAD_PATH, lines=434, read_at=None)
    rc, out = gate_env.run("ru2", prompt="what is next")
    assert "ref_unread" in out["systemMessage"]
    _ref_state("ru2", mode="read", path=REF_UNREAD_PATH, lines=434, read_at="2026-10-20 10:00:00")
    rc, out = gate_env.run("ru2", prompt="what is next")
    assert quiet(out)


@pytest.mark.parametrize("state", [None, {"mode": "inline"}])
def test_inline_or_no_ref_state_is_quiet(gate_env, state):
    if state is not None:
        _ref_state("ru3", **state)
    rc, out = gate_env.run("ru3", prompt="what is next")
    assert quiet(out)


def test_a_new_session_start_after_a_read_brings_the_demand_back(gate_env, monkeypatch, capsys):
    """A compaction drops the read from context; its SessionStart rewrites the state."""
    from memory import session_digest
    owed = {"mode": "read", "path": REF_UNREAD_PATH, "lines": 434, "read_at": None}
    monkeypatch.setattr(session_digest, "render_hook", lambda: ("digest", "[ref-file: …]", dict(owed)))
    monkeypatch.setattr(session_digest, "_export_session_project", lambda sid: None)

    def session_start(source):
        payload = json.dumps({"session_id": "ru4", "hook_event_name": "SessionStart",
                              "source": source}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload), isatty=lambda: False))
        session_digest.main(["--hook"])
        capsys.readouterr()

    session_start("startup")
    rc, out = gate_env.run("ru4", prompt="what is next")
    assert "ref_unread" in out["systemMessage"]
    _ref_state("ru4", **{**owed, "read_at": "2026-10-20 10:00:00"})     # the Read was recorded
    rc, out = gate_env.run("ru4", prompt="what is next")
    assert quiet(out)
    session_start("compact")
    rc, out = gate_env.run("ru4", prompt="what is next")
    assert f"[ref-file-unread: {REF_UNREAD_PATH}]" in out["systemMessage"]


def test_a_broken_ref_unread_check_degrades_visibly(gate_env, monkeypatch):
    def boom(session_id, state):
        raise RuntimeError("broken")
    monkeypatch.setattr(protocol_gate, "check_ref_unread", boom)
    rc, out = gate_env.run("ru5", prompt="what is next")
    assert rc == 0 and "ref_unread check failed (RuntimeError)" in out["systemMessage"]


def test_ref_unread_uses_budget_label_when_present_and_defaults_when_absent(gate_env):
    """SIMP-D1-348: Antigravity >46,080 B ref files store budget_label so the
    unread demand names the actual limit instead of Claude's 10,000-char cap."""
    _ref_state(
        "ru-agy-label",
        mode="read",
        path=REF_UNREAD_PATH,
        lines=600,
        read_at=None,
        budget_label="46,080-byte Antigravity inline limit",
    )
    rc, out = gate_env.run("ru-agy-label", prompt="what is next")
    assert rc == 0
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "was too large for the 46,080-byte Antigravity inline limit, so it was not injected" in ctx
    assert "10,000-character hook limit" not in ctx

    _ref_state("ru-default-label", mode="read", path=REF_UNREAD_PATH, lines=434, read_at=None)
    rc2, out2 = gate_env.run("ru-default-label", prompt="what is next")
    assert rc2 == 0
    assert "was too large for the 10,000-character hook limit, so it was not injected" in (
        out2["hookSpecificOutput"]["additionalContext"]
    )


# ── SIMP-D2-207: the mode word at the start of the user's message ─────────────

SWITCHES = [("careful", "careful"), ("Careful:", "careful"), ("careful: fix the gate", "careful"),
            ("careful:fix it", "careful"), ("quick :", "quick"), ("talk", "talk"),
            ("quick\nfix the digest line and run the tests", "quick"), ("careful mode", "careful"),
            ("Careful mode: fix it", "careful"), ("debug:", "debug"), ("  talk   ", "talk"),
            ("quick\r\nthe request on the next line", "quick"), ("Debug:", "debug"),
            ("Debug: the login crash", "debug"), ("Talk", "talk")]
HINTS = [("quick question about the digest", "quick"), ("careful with that file", "careful"),
         ("debug the login crash", "debug"), ("talk to me about hooks", "talk"),
         ("quick-fix the gate", "quick"), ("quick.py is broken", "quick"), ("careful do X", "careful"),
         ("careful, that deletes the database", "careful"), ("quick, what branch is this", "quick"),
         ("talk.", "talk"), ("debug mode is broken in Unity", "debug")]
NOTHING = ["debugging the gate", "it crashes in debug mode", "build this in careful mode",
           "please be careful: this is live", "", "/careful: fix it", "/talk", "quickly fix the gate",
           "the next line says\ncareful: fix it",
           # ALL CAPITALS is a pasted log line or a shout, never a command (review of SIMP-D2-207)
           "DEBUG: connection refused at 10.0.0.1", "DEBUG", "TALK", "QUICK:", "CAREFUL mode: fix it",
           "DEBUG mode", "QUICK question", "CAREFUL, that deletes it", "TALK."]


def _mode_row(session_id):
    from memory import hook_state
    return hook_state.get_state(hook_state.MODE_HOOK, session_id)


def _mode_events(gate_env):
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='protocol_gate' "
                       "AND check_name='mode' ORDER BY id").fetchall()
    con.close()
    return rows


@pytest.mark.parametrize("prompt, word", SWITCHES)
def test_a_mode_word_as_a_command_switches_the_mode(gate_env, prompt, word):
    assert protocol_gate.match_mode(prompt) == ("switch", word)
    rc, out = gate_env.run("md1", prompt=prompt)
    assert rc == 0
    assert out["systemMessage"] == f"[mode: {word} - you typed it]"
    assert _ctx(out) == (
        f"<mode> The user's message starts with the mode word \"{word}\": this session's mode is now {word}, "
        f"typed by the user, and stays on until they type another mode word (CLAUDE.md, Modes). The rest "
        f"of the message is the request. </mode>"
        + ("" if word == "talk" else "\n" + protocol_gate.READING_STEP))    # talk typed now: no reading step
    assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    row = _mode_row("md1")
    assert row["mode"] == word and len(row["set_at"]) == 19
    assert _mode_events(gate_env) == [("fired", f"set:{word}")]


@pytest.mark.parametrize("prompt, word", HINTS)
def test_a_mode_word_as_ordinary_speech_only_gets_a_hint(gate_env, prompt, word):
    assert protocol_gate.match_mode(prompt) == ("hint", word)
    rc, out = gate_env.run("md2", prompt=prompt)
    assert rc == 0
    assert out["systemMessage"] == (f"[mode: unchanged - \"{word}\" starts this message but not as a "
                                    f"command; to switch, type \"{word}:\" first]")
    assert _ctx(out) == (f"<mode> The message starts with the word \"{word}\" but not as a mode command "
                         f"(no colon): the session's mode is unchanged. </mode>\n" + protocol_gate.READING_STEP)
    assert _mode_row("md2") is None
    assert _mode_events(gate_env) == [("skipped", f"unchanged:{word}")]


@pytest.mark.parametrize("prompt", NOTHING)
def test_a_mode_word_anywhere_else_does_nothing(gate_env, prompt):
    assert protocol_gate.match_mode(prompt) is None
    rc, out = gate_env.run("md3", prompt=prompt)
    assert rc == 0 and quiet(out)
    assert _mode_row("md3") is None
    assert _mode_events(gate_env) == []


def test_a_prompt_with_no_mode_word_adds_no_event_row_and_no_state(gate_env):
    gate_env.run("md4", prompt=NEUTRAL)
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT check_name, outcome FROM hook_events WHERE hook='protocol_gate'").fetchall()
    con.close()
    assert rows == [("reading", "fired"), ("invocation", "skipped")]   # the reading step is no demand
    assert _mode_row("md4") is None


def test_the_mode_stays_through_later_prompts_and_a_new_word_replaces_it(gate_env):
    gate_env.run("md5", prompt="careful: fix the gate")
    first = _mode_row("md5")
    rc, out = gate_env.run("md5", prompt=NEUTRAL)
    assert quiet(out) and _mode_row("md5") == first
    gate_env.run("md5", prompt="quick question about the digest")       # a hint changes nothing
    assert _mode_row("md5") == first
    gate_env.run("md5", prompt="talk")
    assert _mode_row("md5")["mode"] == "talk"


def test_typing_the_same_mode_again_switches_again(gate_env, monkeypatch):
    stamps = iter(["2026-11-16 10:00:00", "2026-11-16 11:00:00"])
    monkeypatch.setattr(protocol_gate, "_now", lambda: next(stamps))
    gate_env.run("md6", prompt="talk")
    rc, out = gate_env.run("md6", prompt="talk")
    assert out["systemMessage"] == "[mode: talk - you typed it]"
    assert _mode_row("md6") == {"mode": "talk", "set_at": "2026-11-16 11:00:00"}


@pytest.mark.parametrize("prompt, reading", [(NOTIFICATION.replace("<summary>", "<summary>careful: "), False),
                                             (USAGE_RESET + "\ncareful: fix it", False),
                                             ("/careful: fix it", True)])
def test_non_user_turns_and_slash_commands_set_no_mode(gate_env, prompt, reading):
    rc, out = gate_env.run("md7", prompt=prompt)
    # a slash command is a real prompt and gets the reading step; a non-user turn gets nothing
    assert (quiet(out) if reading else out is None) and _mode_row("md7") is None
    assert _mode_events(gate_env) == []


@pytest.mark.parametrize("prompt", [NOTIFICATION, USAGE_RESET])
def test_the_mode_check_never_runs_on_a_non_user_turn(gate_env, monkeypatch, prompt):
    """No notification or harness prompt can start with a mode word, so this
    proves the order instead: the mode check is never reached on one."""
    seen = []
    monkeypatch.setattr(protocol_gate, "match_mode", lambda p: seen.append(p) or ("switch", "talk"))
    rc, out = gate_env.run("md11", prompt=prompt)
    assert rc == 0 and out is None and seen == []
    assert _mode_row("md11") is None and _mode_events(gate_env) == []
    gate_env.run("md11", prompt=NEUTRAL)                       # positive control: a real prompt reaches it
    assert seen == [NEUTRAL] and _mode_row("md11")["mode"] == "talk"


def test_a_mode_switch_and_a_demand_leave_as_one_object_mode_first(gate_env):
    protocol_gate.DISTILLER_STATE.write_text(json.dumps({"pending": [{"id": "a"}]}), encoding="utf-8")
    rc, out = gate_env.run("md8", prompt="careful: fix the gate")
    assert out["systemMessage"] == "[mode: careful - you typed it] [protocol-gate: distiller]"
    mode_line, reading, rest = _ctx(out).split("\n", 2)          # mode line, reading step, demands
    assert mode_line.startswith("<mode> The user's message starts with the mode word \"careful\"")
    assert reading == protocol_gate.READING_STEP
    assert rest.startswith(protocol_gate.PREAMBLE) and rest.endswith("</protocol-gate>")
    assert "PENDING MEMORY CANDIDATES: 1" in rest
    assert _invocations(gate_env) == [("fired", "distiller")]     # the mode is not a demand


def test_a_raising_mode_check_shows_the_degraded_marker_once(gate_env, monkeypatch):
    def boom(prompt):
        raise ValueError("broken")
    monkeypatch.setattr(protocol_gate, "match_mode", boom)
    rc, out = gate_env.run("md9", prompt="careful: fix it")
    assert rc == 0 and out["systemMessage"] == "[protocol-gate degraded: mode check failed (ValueError) — run doctor.py]"
    rc, out = gate_env.run("md9", prompt="careful: fix it")
    assert quiet(out)
    assert _mode_events(gate_env) == [("degraded", "ValueError"), ("degraded", "ValueError")]


def test_a_mode_that_cannot_be_stored_is_not_announced(gate_env, monkeypatch):
    from memory import hook_state
    real = hook_state.set_state
    monkeypatch.setattr(hook_state, "set_state",
                        lambda hook, sid, state: False if hook == hook_state.MODE_HOOK else real(hook, sid, state))
    rc, out = gate_env.run("md10", prompt="talk")
    assert rc == 0 and "you typed it" not in out["systemMessage"]
    assert out["systemMessage"].startswith("[protocol-gate degraded: mode check failed (RuntimeError)")
    assert _ctx(out) == protocol_gate.READING_STEP     # no <mode> line; talk not stored, so the reading step stays


# ── SIMP-D1-297: the reading step on every prompt outside Talk mode ──────────

def _reading_events(gate_env):
    con = sqlite3.connect(gate_env.tmp / "hooks.db")
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='protocol_gate' "
                       "AND check_name='reading' ORDER BY id").fetchall()
    con.close()
    return rows


def test_the_reading_step_text_is_the_users_ruling():
    assert protocol_gate.READING_STEP == (
        '<reading-step> Before the first change this message leads to (a file, a setting, a record the user'
        ' will see, a dispatch): write a note on the ticket you work under with "Reading:" (what you take '
        'the request to mean) and "Other readings:" (every other sensible meaning that would be built '
        'differently, or "none"). Never follow literal wording into a broken or useless result, and never'
        ' offer an option that produces a result that does not make sense. If only one sensible reading '
        'exists, build it and say in one line what you decided. If two or more sensible readings exist, or '
        'a wrong guess would waste a build/review, change a standing rule/hook, or alter a mating spec or '
        'user workflow (reversible in git does not make it cheap; the user\'s mood never decides), ask first'
        ' with clear, working options stating what each builds, leads to, and its explicit Pros and Cons;'
        ' never recommend an option for smaller edit size/effort or when another option closes a gap it'
        ' leaves on the user. Never hand over a result '
        'nobody would want. The reply\'s footer carries the same reading line. A message that asks for no '
        'change needs none of this. </reading-step>')


def test_an_ordinary_prompt_gets_the_reading_step_and_no_marker(gate_env):
    rc, out = gate_env.run("rs1", prompt=NEUTRAL)
    assert rc == 0 and "systemMessage" not in out
    assert out["hookSpecificOutput"] == {"hookEventName": "UserPromptSubmit",
                                         "additionalContext": protocol_gate.READING_STEP}
    assert _reading_events(gate_env) == [("fired", None)]
    assert _invocations(gate_env) == [("skipped", None)]             # not a demand


def test_the_reading_step_comes_before_the_demands_and_leaves_the_marker_alone(gate_env):
    protocol_gate.DISTILLER_STATE.write_text(json.dumps({"pending": [{"id": "a"}]}), encoding="utf-8")
    rc, out = gate_env.run("rs2", prompt=NEUTRAL)
    assert out["systemMessage"] == "[protocol-gate: distiller]"
    reading, rest = _ctx(out).split("\n", 1)
    assert reading == protocol_gate.READING_STEP
    assert rest.startswith(protocol_gate.PREAMBLE) and "PENDING MEMORY CANDIDATES: 1" in rest
    assert _invocations(gate_env) == [("fired", "distiller")]


def test_a_typed_mode_word_comes_first_then_the_reading_step(gate_env):
    rc, out = gate_env.run("rs3", prompt="careful: fix x")
    assert out["systemMessage"] == "[mode: careful - you typed it]"
    mode_line, reading = _ctx(out).split("\n")
    assert mode_line.startswith("<mode> ") and reading == protocol_gate.READING_STEP


def test_talk_mode_has_no_reading_step_until_another_mode_is_typed(gate_env):
    rc, out = gate_env.run("rs4", prompt="talk: what does the gate do")
    assert out["systemMessage"] == "[mode: talk - you typed it]"
    assert "<reading-step>" not in _ctx(out) and _ctx(out).startswith("<mode> ")     # typed in this prompt
    rc, out = gate_env.run("rs4", prompt=NEUTRAL)
    assert out is None                                                # talk stored by an earlier prompt
    rc, out = gate_env.run("rs4", prompt="quick: fix x")
    assert _ctx(out).split("\n")[1] == protocol_gate.READING_STEP
    rc, out = gate_env.run("rs4", prompt=NEUTRAL)
    assert quiet(out)                                                 # back on every prompt
    assert _reading_events(gate_env) == [("skipped", "talk"), ("skipped", "talk"),
                                         ("fired", None), ("fired", None)]


@pytest.mark.parametrize("prompt", [NOTIFICATION, USAGE_RESET])
def test_a_non_user_turn_gets_no_reading_step(gate_env, prompt):
    rc, out = gate_env.run("rs5", prompt=prompt)
    assert rc == 0 and out is None and _reading_events(gate_env) == []


def test_a_raising_reading_check_is_degraded_and_emits_no_block(gate_env, monkeypatch):
    def boom(session_id):
        raise ValueError("broken")
    monkeypatch.setattr(protocol_gate, "check_reading", boom)
    rc, out = gate_env.run("rs6", prompt=NEUTRAL)
    assert rc == 0 and out == {"systemMessage": "[protocol-gate degraded: reading check failed (ValueError)"
                                                " — run doctor.py]"}
    rc, out = gate_env.run("rs6", prompt=NEUTRAL)
    assert out is None                                                # said once per session
    assert _reading_events(gate_env) == [("degraded", "ValueError"), ("degraded", "ValueError")]


# ── SIMP-D2-211: the gate seeds a missing process record ─────────────────────

def _record(pid):
    from memory import hook_state
    return hook_state.read_process_record(pid)


def _digest_stamps(monkeypatch, sid, source):
    """The SessionStart digest's stamp for a new session (its own function)."""
    import project_resolver
    from memory import session_digest
    monkeypatch.setattr(session_digest, "_resolver", project_resolver)
    monkeypatch.setattr(session_digest, "_session_source", "unknown")
    monkeypatch.setattr(session_digest, "_stamp_why", None)
    raw = json.dumps({"session_id": sid, "source": source}).encode()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw), isatty=lambda: False))
    assert session_digest._stamp_session_start_from_stdin() == sid
    return session_digest._stamp_why


def test_a_tab_open_before_records_is_seeded_and_keeps_its_project_after_clear(gate_env, fake_projects,
                                                                               monkeypatch):
    import project_resolver
    from memory import hook_state
    _register_beta(fake_projects)
    hook_state.stamp_session_start("ps-1", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert _record("111") == ("none", {})
    rc, out = gate_env.run("ps-1", prompt="hello there")
    assert rc == 0 and _record("111") == ("ok", {"current": "alpha"})
    assert hook_state.get_state("protocol_gate", "ps-1")["process_seeded"] is True
    project_resolver.set_active_setting("beta")                     # switched in another tab
    assert _digest_stamps(monkeypatch, "ps-2", "clear") == "inherited"
    assert hook_state.get_state(hook_state.SESSION_HOOK, "ps-2")["project"] == "alpha"


def test_the_seed_of_a_no_project_session_is_no_project(gate_env, monkeypatch):
    from memory import hook_state
    hook_state.stamp_session_start("ps-3", "2026-11-16 08:00:00")
    monkeypatch.setenv("CLAUDE_PID", "111")
    gate_env.run("ps-3", prompt="hello there")
    assert _record("111") == ("ok", {"current": ""})


def test_the_seed_never_changes_an_existing_record(gate_env, monkeypatch):
    from memory import hook_state
    hook_state.stamp_session_start("ps-4", "2026-11-16 08:00:00", project="alpha")
    assert hook_state.set_process_pending("111", "")
    monkeypatch.setenv("CLAUDE_PID", "111")
    gate_env.run("ps-4", prompt="hello there")
    assert _record("111") == ("ok", {"pending": ""})


@pytest.mark.parametrize("case", ["no-stamp", "no-pid", "foreign-shell"])
def test_no_seed_without_a_stamp_a_pid_or_from_a_foreign_shell(gate_env, monkeypatch, case):
    import project_resolver
    from memory import hook_state
    if case != "no-stamp":
        hook_state.stamp_session_start("ps-5", "2026-11-16 08:00:00", project="alpha")
        project_resolver.set_active_setting("alpha")               # no setting drift to report
    if case != "no-pid":
        monkeypatch.setenv("CLAUDE_PID", "111")
    if case == "foreign-shell":
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "the-tabs-own-session")
    rc, out = gate_env.run("ps-5", prompt="hello there")
    assert rc == 0 and quiet(out)
    assert _record("111") == ("none", {})


def test_the_seed_runs_once_per_session(gate_env, monkeypatch):
    from memory import hook_state
    hook_state.stamp_session_start("ps-6", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    gate_env.run("ps-6", prompt="hello there")
    conn = hook_state.get_connection()
    conn.execute("DELETE FROM hook_session_state WHERE session_id = 'pid-111'")
    conn.commit()
    conn.close()
    gate_env.run("ps-6", prompt="hello again")
    assert _record("111") == ("none", {})


def test_the_seed_waits_on_a_notification_turn(gate_env, monkeypatch):
    from memory import hook_state
    hook_state.stamp_session_start("ps-7", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    gate_env.run("ps-7", prompt="<task-notification><task-id>x</task-id>")
    assert _record("111") == ("none", {})
    gate_env.run("ps-7", prompt="hello there")
    assert _record("111") == ("ok", {"current": "alpha"})


def test_a_failed_seed_is_degraded_once_never_an_exception(gate_env, monkeypatch):
    import project_resolver
    from memory import hook_state
    project_resolver.set_active_setting("alpha")                   # no setting drift to report
    hook_state.stamp_session_start("ps-8", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    hits = []

    def broken(pid, current):
        hits.append((pid, current))
        return False
    monkeypatch.setattr(hook_state, "seed_process_record", broken)
    rc, out = gate_env.run("ps-8", prompt="hello there")
    assert rc == 0 and hits == [("111", "alpha")]
    assert out["systemMessage"] == ("[protocol-gate degraded: process_seed check failed (RuntimeError)"
                                    " — run doctor.py]")
    rc, out = gate_env.run("ps-8", prompt="hello again")
    assert quiet(out) and len(hits) == 2                         # tried again, said once


# ── SIMP-D2-211 piece 3: the drift check speaks only in the tab that has a switch waiting ─

RECORDS = {
    "none": None,                                        # no row
    "unreadable": "{not json",
    "no-pending": '{"current": "alpha"}',
    "pending-alpha": '{"current": "alpha", "pending": "alpha"}',
    "pending-beta": '{"current": "alpha", "pending": "beta"}',
    "pending-empty": '{"current": "alpha", "pending": ""}',
}


def _put_record(pid, text):
    from memory import hook_state
    conn = hook_state.get_connection()
    try:
        conn.execute("DELETE FROM hook_session_state WHERE session_id = ?", (f"pid-{pid}",))
        if text is not None:
            conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES (?, 'process', ?)",
                         (f"pid-{pid}", text))
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize("setting", [None, "alpha", "beta"])
@pytest.mark.parametrize("stamped", ["alpha", None])
@pytest.mark.parametrize("record", ["no-key"] + list(RECORDS))
def test_drift_over_process_key_record_stamp_and_setting(gate_env, fake_projects, record, stamped, setting):
    """With a key and a readable record only the tab's own waiting switch counts,
    compared with the stamp ("" and no project equal); otherwise the setting, as
    before. The setting never matters while the record is readable."""
    import project_resolver
    _register_beta(fake_projects)
    if setting:
        project_resolver.set_active_setting(setting)
    key = None if record == "no-key" else "111"
    _put_record("111", None if record == "no-key" else RECORDS[record])
    state = {}
    msg = protocol_gate.check_setting_drift(state, stamped, key)
    if record in ("no-key", "none", "unreadable"):
        fires = setting != stamped
        assert bool(msg) == fires
        if fires:
            assert state["setting_drift"] == [stamped, setting, "setting"]
            assert "the active_project setting changed after this session started" in msg
    else:
        pending = {"no-pending": False, "pending-alpha": "alpha", "pending-beta": "beta", "pending-empty": None}[record]
        fires = pending is not False and pending != stamped
        assert bool(msg) == fires, msg
        if fires:
            assert state["setting_drift"] == [stamped, pending, "tab"]
            assert msg.startswith(f"- SETTING DRIFT: this tab has a waiting switch to {pending or 'no project'} ")
            assert "It takes effect at /clear" in msg
            assert (f"tickets, memory and hooks stay with this session's project, "
                    f"{repr(stamped) if stamped else 'no project'},") in msg
            assert "Other open tabs keep their project." in msg
    if not msg:
        assert "setting_drift" not in state


def test_the_tab_marker_names_where_this_tab_moves(gate_env, fake_projects, monkeypatch):
    from memory import hook_state
    _register_beta(fake_projects)
    hook_state.stamp_session_start("tm-1", "2026-11-16 08:00:00", project="alpha")
    import project_resolver
    project_resolver.set_active_setting("beta")                      # set by this tab's own command
    monkeypatch.setenv("CLAUDE_PID", "111")
    rc, out = gate_env.run("tm-1", prompt="hello there")             # seeds {current alpha}: no switch here
    assert quiet(out)
    assert hook_state.set_process_pending("111", "beta")
    for _ in range(2):                                               # every prompt while it waits
        rc, out = gate_env.run("tm-1", prompt="hello again")
        assert rc == 0
        assert out["systemMessage"] == ("[protocol-gate: setting_drift] "
                                        "[setting-drift: this tab moves to beta at /clear]")
        assert "SETTING DRIFT: this tab has a waiting switch to beta" in out["hookSpecificOutput"]["additionalContext"]
    assert hook_state.set_process_pending("111", "")
    rc, out = gate_env.run("tm-1", prompt="hello again")
    assert "[setting-drift: this tab moves to no project at /clear]" in out["systemMessage"]


def test_a_record_holding_only_a_waiting_switch_is_compared_with_the_stamp(gate_env, fake_projects, monkeypatch):
    """A switch written before the gate ever seeded the tab: the seed leaves the
    row alone, and the check compares `pending` with the stamp, never `current`."""
    from memory import hook_state
    _register_beta(fake_projects)
    hook_state.stamp_session_start("po-1", "2026-11-16 08:00:00", project="alpha")
    assert hook_state.set_process_pending("111", "beta")
    monkeypatch.setenv("CLAUDE_PID", "111")
    rc, out = gate_env.run("po-1", prompt="hello there")
    assert "[setting-drift: this tab moves to beta at /clear]" in out["systemMessage"]
    assert hook_state.read_process_record("111") == ("ok", {"pending": "beta"})
    assert hook_state.set_process_pending("111", "alpha")
    rc, out = gate_env.run("po-1", prompt="hello again")
    assert quiet(out)


def test_another_tabs_switch_says_nothing_in_this_tab(gate_env, fake_projects, monkeypatch):
    import project_resolver
    from memory import hook_state
    _register_beta(fake_projects)
    project_resolver.set_active_setting("alpha")
    hook_state.stamp_session_start("ot-1", "2026-11-16 08:00:00", project="alpha")
    hook_state.stamp_session_start("ot-2", "2026-11-16 08:00:00")    # a tab with no project
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert quiet(gate_env.run("ot-1", prompt="hello there")[1])
    monkeypatch.setenv("CLAUDE_PID", "333")
    assert quiet(gate_env.run("ot-2", prompt="hello there")[1])
    project_resolver.set_active_setting("beta")                      # another tab ran project use beta
    assert hook_state.set_process_pending("222", "beta")
    monkeypatch.setenv("CLAUDE_PID", "111")
    assert quiet(gate_env.run("ot-1", prompt="hello again")[1])
    monkeypatch.setenv("CLAUDE_PID", "333")
    assert quiet(gate_env.run("ot-2", prompt="hello again")[1])
    monkeypatch.delenv("CLAUDE_PID")                                 # no key: the setting decides, as before
    rc, out = gate_env.run("ot-1", prompt="hello again")
    assert "[setting-drift: session started with alpha, setting now beta" in out["systemMessage"]


def test_a_session_stamped_after_its_first_prompt_is_seeded_at_the_next(gate_env, monkeypatch):
    """F8: no stamp at the first prompt seeds nothing and is not counted as seeded."""
    import project_resolver
    from memory import hook_state
    project_resolver.set_active_setting("alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    gate_env.run("ls-1", prompt="hello there")
    assert _record("111") == ("none", {})
    assert not hook_state.get_state("protocol_gate", "ls-1").get("process_seeded")
    hook_state.stamp_session_start("ls-1", "2026-11-16 08:00:00", project="alpha")
    gate_env.run("ls-1", prompt="hello again")
    assert _record("111") == ("ok", {"current": "alpha"})
    assert hook_state.get_state("protocol_gate", "ls-1")["process_seeded"] is True


# ── SIMP-D1-260 piece 2: a Hermes session's own project in the gate ───────────

def _hermes(monkeypatch, sid):
    monkeypatch.setenv("HERMES_SESSION_ID", sid)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)


def test_a_switch_row_is_demanded_with_its_own_wording(gate_env):
    _ref_state("hw1", mode="read", path=REF_UNREAD_PATH, lines=12, reason="switch", project="alpha")
    rc, out = gate_env.run("hw1", prompt="what is next")
    assert out["systemMessage"].startswith("[protocol-gate: ref_unread]")
    assert f"[ref-file-unread: {REF_UNREAD_PATH}]" in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (f"- REF FILE NOT READ: this session switched to alpha (`simplex project use`), and {REF_UNREAD_PATH} "
            f"(12 lines) is that project's ref file. Read the whole file now with the Read tool, before anything "
            f"else, and follow it for the rest of the session.") in ctx
    assert "10,000-character" not in ctx


def test_a_hermes_switch_demands_the_new_ref_file_until_it_is_read(gate_env, temp_brain, monkeypatch, capsys):
    """simplex project use inside Hermes -> the next prompt demands the ref file; a whole Read ends it;
    --clear leaves no demand for it."""
    import os
    temp_brain.parent.mkdir(exist_ok=True)              # no project routes to the brain's tickets.db
    con = sqlite3.connect(temp_brain)
    con.execute("CREATE TABLE tickets (resolved_at TEXT)")
    con.commit()
    con.close()
    import evidence_capture
    from project_relay import changeover
    from simplex_cli import cli
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)
    _hermes(monkeypatch, "hs1")
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rule one\nrule two\n", encoding="utf-8")
    os.utime(ref, (1_000_000_000, 1_000_000_000))       # older than the session: no ref drift
    rc, out = gate_env.run("hs1", prompt="what is next")
    assert quiet(out)                                   # no project yet, nothing owed
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    for _ in range(2):
        rc, out = gate_env.run("hs1", prompt="what is next")
        assert f"[ref-file-unread: {ref.as_posix()}]" in out["systemMessage"]
        assert ("this session switched to alpha (`simplex project use`), and "
                f"{ref.as_posix()} (2 lines)") in out["hookSpecificOutput"]["additionalContext"]
    outcomes = []
    assert evidence_capture._ref_read("hs1", {"file_path": str(ref)},
                                      lambda outcome, reason: outcomes.append(outcome) or 0) == 0
    assert outcomes == ["captured"]
    rc, out = gate_env.run("hs1", prompt="what is next")
    assert quiet(out)
    assert cli.main(["project", "use", "alpha"]) == 0     # already on it: nothing owed again
    capsys.readouterr()
    rc, out = gate_env.run("hs1", prompt="what is next")
    assert quiet(out)
    from memory import hook_state
    hook_state.set_state(hook_state.REF_FILE_HOOK, "hs1",
                         {"mode": "read", "path": ref.as_posix(), "lines": 2, "reason": "switch", "project": "alpha"})
    assert cli.main(["project", "use", "--clear"]) == 0   # the owed read of alpha's file goes with alpha
    capsys.readouterr()
    rc, out = gate_env.run("hs1", prompt="what is next")
    assert quiet(out)


@pytest.mark.parametrize("by_env", [True, False])
def test_no_setting_drift_for_a_hermes_session(gate_env, monkeypatch, by_env):
    """The shared setting is not a Hermes session's project; the same state fires for Claude Code."""
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("hd1", "2026-10-19 08:00:00")
    project_resolver.set_active_setting("alpha")
    rc, out = gate_env.run("hd1")
    assert "setting-drift" in out["systemMessage"]       # Claude Code: drift, as before
    hook_state.stamp_session_start("hd2", "2026-10-19 08:00:00")
    if by_env:
        _hermes(monkeypatch, "hd2")
    else:
        assert hook_state.set_hermes_project("hd2", "", "start")   # the row marks the pinned session
    rc, out = gate_env.run("hd2")
    assert "setting" not in (out or {}).get("systemMessage", "")
    assert "setting_drift" not in hook_state.get_state("protocol_gate", "hd2")


@pytest.mark.parametrize("project", ["alpha", ""])
def test_branch_drift_in_a_hermes_session_says_routing_follows_its_own_project(gate_env, temp_brain, monkeypatch,
                                                                               on_branch, project):
    from memory import hook_state
    temp_brain.parent.mkdir(exist_ok=True)              # no project routes to the brain's tickets.db
    con = sqlite3.connect(temp_brain)
    con.execute("CREATE TABLE tickets (resolved_at TEXT)")
    con.commit()
    con.close()
    _hermes(monkeypatch, "hb1")
    hook_state.stamp_session_start("hb1", "2026-10-19 08:00:00", project="alpha")   # stamped with alpha
    assert hook_state.set_hermes_project("hb1", project, "use")                     # switched since
    rc, out = gate_env.run("hb1")
    on_branch("other-branch")
    rc, out = gate_env.run("hb1")
    here = f"'{project}'" if project else "no project"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ("- BRANCH DRIFT: this session started on simplex_mind branch 'alpha-branch' but the checkout is now "
            "on 'other-branch'. This is a Hermes session: ticket and memory routing follows this session's own "
            f"project ({here}), never the branch, so it did not move. The brain code that runs changed with the "
            "checkout, while your context belongs to 'alpha-branch'. Return to 'alpha-branch' unless the switch "
            "was meant.") in ctx
    assert ("[branch-drift: session started on alpha-branch, now on other-branch; the brain code changed with the "
            "checkout; tickets and memory stay with this Hermes session's project "
            f"{project or '(no project)'}]") in out["systemMessage"]
    for claude_code_only in ("/clear", "restart Claude Code", "fresh claude", "route by the CURRENT"):
        assert claude_code_only not in ctx and claude_code_only not in out["systemMessage"]


def _switch_row(session, switched_at, read_at=None):
    _ref_state(session, mode="read", path=(Path("x") / "CLAUDE.md.ref").as_posix(), lines=2, read_at=read_at,
               reason="switch", project="alpha", switched_at=switched_at)


def test_ref_drift_after_a_hermes_switch_compares_with_the_switch_time(gate_env, monkeypatch):
    """The new project's ref file edited before the switch is no drift; edited after it is, with switch
    wording, once per switch; a later switch can drift again."""
    import os
    from memory import hook_state
    _hermes(monkeypatch, "hr1")
    hook_state.stamp_session_start("hr1", "2026-10-19 08:00:00")
    assert hook_state.set_hermes_project("hr1", "alpha", "use")
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    edited = datetime(2026, 10, 19, 9, 0, 0, tzinfo=timezone.utc).timestamp()   # after the session start
    os.utime(ref, (edited, edited))
    _switch_row("hr1", "2026-10-19 10:00:00", read_at="2026-10-19 10:01:00")     # switched after the edit
    rc, out = gate_env.run("hr1")
    assert quiet(out)
    later = datetime(2026, 10, 19, 11, 0, 0, tzinfo=timezone.utc).timestamp()    # edited after the switch
    os.utime(ref, (later, later))
    rc, out = gate_env.run("hr1")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (f"- REF FILE CHANGED: {ref.as_posix()} was modified after this session switched to alpha (`simplex "
            "project use`, 2026-10-19 10:00:00 UTC). A read of it from before the change is out of date: Read the "
            "whole file again now and follow the current version for the rest of the session.") in ctx
    assert "too large to inject" not in ctx and "SessionStart" not in ctx
    rc, out = gate_env.run("hr1")
    assert quiet(out)                                   # once per switch
    _switch_row("hr1", "2026-10-19 10:30:00", read_at="2026-10-19 10:31:00")     # switched again, edit after it
    rc, out = gate_env.run("hr1")
    assert "REF FILE CHANGED" in out["hookSpecificOutput"]["additionalContext"]


def test_ref_drift_without_a_switch_still_compares_with_the_session_start(gate_env):
    """A Claude Code session's rows have no reason: the session start and the old wording, as before."""
    import os
    from memory import hook_state
    hook_state.stamp_session_start("hr2", "2026-10-19 08:00:00", project="alpha")
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    edited = datetime(2026, 10, 19, 9, 0, 0, tzinfo=timezone.utc).timestamp()
    os.utime(ref, (edited, edited))
    rc, out = gate_env.run("hr2")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "was modified after this session started. The copy injected at SessionStart is a snapshot" in ctx


def test_the_gate_never_seeds_a_claude_tab_record_for_a_hermes_session(gate_env, monkeypatch):
    from memory import hook_state
    monkeypatch.setenv("CLAUDE_PID", "4321")
    hook_state.stamp_session_start("hp1", "2026-10-19 08:00:00", project="alpha")
    assert hook_state.set_hermes_project("hp1", "alpha", "start")
    gate_env.run("hp1")
    assert hook_state.read_process_record("4321") == ("none", {})
    hook_state.stamp_session_start("cp1", "2026-10-19 08:00:00", project="alpha")
    gate_env.run("cp1")                                  # a Claude Code session: seeded, as before
    assert hook_state.read_process_record("4321") == ("ok", {"current": "alpha"})


# ── SIMP-D1-341 piece 2: an Antigravity session's own project in the gate ─────

def _agy(monkeypatch, sid):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", sid)
    monkeypatch.delenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", raising=False)
    monkeypatch.delenv("HERMES_SESSION_ID", raising=False)
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)


def test_an_agy_switch_demands_the_new_ref_file_until_it_is_read(gate_env, temp_brain, monkeypatch, capsys):
    """simplex project use inside Antigravity -> the next prompt demands the ref file; a whole Read ends it;
    --clear leaves no demand for it."""
    import os
    temp_brain.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(temp_brain)
    con.execute("CREATE TABLE tickets (resolved_at TEXT)")
    con.commit()
    con.close()
    import evidence_capture
    from project_relay import changeover
    from simplex_cli import cli
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)
    _agy(monkeypatch, "as1")
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rule one\nrule two\n", encoding="utf-8")
    os.utime(ref, (1_000_000_000, 1_000_000_000))
    rc, out = gate_env.run("as1", prompt="what is next")
    assert quiet(out)
    assert cli.main(["project", "use", "alpha"]) == 0
    capsys.readouterr()
    for _ in range(2):
        rc, out = gate_env.run("as1", prompt="what is next")
        assert f"[ref-file-unread: {ref.as_posix()}]" in out["systemMessage"]
        assert ("this session switched to alpha (`simplex project use`), and "
                f"{ref.as_posix()} (2 lines)") in out["hookSpecificOutput"]["additionalContext"]
    outcomes = []
    assert evidence_capture._ref_read("as1", {"file_path": str(ref)},
                                      lambda outcome, reason: outcomes.append(outcome) or 0) == 0
    assert outcomes == ["captured"]
    rc, out = gate_env.run("as1", prompt="what is next")
    assert quiet(out)
    assert cli.main(["project", "use", "alpha"]) == 0     # already on it: nothing owed again
    capsys.readouterr()
    rc, out = gate_env.run("as1", prompt="what is next")
    assert quiet(out)
    from memory import hook_state
    hook_state.set_state(hook_state.REF_FILE_HOOK, "as1",
                         {"mode": "read", "path": ref.as_posix(), "lines": 2, "reason": "switch", "project": "alpha"})
    assert cli.main(["project", "use", "--clear"]) == 0   # the owed read of alpha's file goes with alpha
    capsys.readouterr()
    rc, out = gate_env.run("as1", prompt="what is next")
    assert quiet(out)


@pytest.mark.parametrize("by_env", [True, False])
def test_no_setting_drift_for_an_agy_session(gate_env, monkeypatch, by_env):
    """The shared setting is not an Antigravity session's project; the same state fires for Claude Code."""
    import project_resolver
    from memory import hook_state
    hook_state.stamp_session_start("ad1", "2026-10-19 08:00:00")
    project_resolver.set_active_setting("alpha")
    rc, out = gate_env.run("ad1")
    assert "setting-drift" in out["systemMessage"]
    hook_state.stamp_session_start("ad2", "2026-10-19 08:00:00")
    if by_env:
        _agy(monkeypatch, "ad2")
    else:
        assert hook_state.set_agy_project("ad2", "", "start")
    rc, out = gate_env.run("ad2")
    assert "setting" not in (out or {}).get("systemMessage", "")
    assert "setting_drift" not in hook_state.get_state("protocol_gate", "ad2")


@pytest.mark.parametrize("project", ["alpha", ""])
def test_branch_drift_in_an_agy_session_says_routing_follows_its_own_project(gate_env, temp_brain, monkeypatch,
                                                                             on_branch, project):
    from memory import hook_state
    temp_brain.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(temp_brain)
    con.execute("CREATE TABLE tickets (resolved_at TEXT)")
    con.commit()
    con.close()
    _agy(monkeypatch, "ab1")
    hook_state.stamp_session_start("ab1", "2026-10-19 08:00:00", project="alpha")   # stamped with alpha
    assert hook_state.set_agy_project("ab1", project, "use")                        # switched since
    rc, out = gate_env.run("ab1")
    on_branch("other-branch")
    rc, out = gate_env.run("ab1")
    here = f"'{project}'" if project else "no project"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ("- BRANCH DRIFT: this session started on simplex_mind branch 'alpha-branch' but the checkout is now "
            "on 'other-branch'. This is an Antigravity session: ticket and memory routing follows this session's own "
            f"project ({here}), never the branch, so it did not move. The brain code that runs changed with the "
            "checkout, while your context belongs to 'alpha-branch'. Return to 'alpha-branch' unless the switch "
            "was meant.") in ctx
    assert ("[branch-drift: session started on alpha-branch, now on other-branch; the brain code changed with the "
            "checkout; tickets and memory stay with this Antigravity session's project "
            f"{project or '(no project)'}]") in out["systemMessage"]
    for claude_code_only in ("/clear", "restart Claude Code", "fresh claude", "route by the CURRENT"):
        assert claude_code_only not in ctx and claude_code_only not in out["systemMessage"]


def test_ref_drift_after_an_agy_switch_compares_with_the_switch_time(gate_env, monkeypatch):
    import os
    from memory import hook_state
    _agy(monkeypatch, "ar1")
    hook_state.stamp_session_start("ar1", "2026-10-19 08:00:00")
    assert hook_state.set_agy_project("ar1", "alpha", "use")
    ref = gate_env.tmp / "proj_alpha" / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    edited = datetime(2026, 10, 19, 9, 0, 0, tzinfo=timezone.utc).timestamp()
    os.utime(ref, (edited, edited))
    _switch_row("ar1", "2026-10-19 10:00:00", read_at="2026-10-19 10:01:00")
    rc, out = gate_env.run("ar1")
    assert quiet(out)
    later = datetime(2026, 10, 19, 11, 0, 0, tzinfo=timezone.utc).timestamp()
    os.utime(ref, (later, later))
    rc, out = gate_env.run("ar1")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (f"- REF FILE CHANGED: {ref.as_posix()} was modified after this session switched to alpha (`simplex "
            "project use`, 2026-10-19 10:00:00 UTC). A read of it from before the change is out of date: Read the "
            "whole file again now and follow the current version for the rest of the session.") in ctx
    rc, out = gate_env.run("ar1")
    assert quiet(out)


def test_the_gate_never_seeds_a_claude_tab_record_for_an_agy_session(gate_env, monkeypatch):
    from memory import hook_state
    monkeypatch.setenv("CLAUDE_PID", "4321")
    hook_state.stamp_session_start("ap1", "2026-10-19 08:00:00", project="alpha")
    assert hook_state.set_agy_project("ap1", "alpha", "start")
    gate_env.run("ap1")
    assert hook_state.read_process_record("4321") == ("none", {})


# ── SIMP-D2-285 piece 2: Memory Audit toggle & live status in protocol_gate ──


def _gate_events(hooks_db, session_id):
    con = sqlite3.connect(hooks_db)
    con.row_factory = sqlite3.Row
    try:
        return [
            dict(r)
            for r in con.execute(
                "SELECT check_name, outcome, reason FROM hook_events "
                "WHERE hook = 'protocol_gate' AND session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        ]
    finally:
        con.close()


def test_memory_audit_on_toggles_session_emits_marker_status_and_logs(gate_env, monkeypatch):
    from memory import hook_state, memory_db

    full_mem = gate_env.tmp / "full-memory.db"
    monkeypatch.setattr(memory_db, "DB_PATH", full_mem)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    monkeypatch.setattr(protocol_gate, "MEMORY_DB", full_mem)

    r1 = memory_db.add_entry("Alpha navmesh note one", entry_type="fact", importance=7, scope="alpha")
    assert r1["success"], r1
    eid1 = r1["entry"]["id"] if "entry" in r1 else r1["id"]
    memory_db.add_entry("Alpha navmesh note two", entry_type="fact", importance=7, scope="alpha")
    memory_db.add_entry("Brain note one", entry_type="fact", importance=7, scope="simplex_mind")
    assert hook_state.record_audit_review(eid1, "keep", session_id="ma-on")

    rc, out = gate_env.run("ma-on", prompt="memory audit on")
    assert rc == 0 and out is not None
    assert hook_state.is_memory_audit_on("ma-on") is True
    assert hook_state.get_memory_audit("ma-on").get("by") == "chat"
    assert out["systemMessage"] == "[memory-audit: ON]"

    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-toggle>" in ctx and "Memory Audit is now ON" in ctx
    assert "<memory-audit-status>" in ctx
    assert "memory audit: ON (1/2 alpha, 2/3 total unreviewed)" in ctx
    assert protocol_gate.READING_STEP in ctx
    assert ctx.index("<memory-audit-toggle>") < ctx.index("<memory-audit-status>") < ctx.index("<reading-step>")

    evts = [(e["check_name"], e["outcome"], e["reason"]) for e in _gate_events(gate_env.tmp / "hooks.db", "ma-on")]
    assert ("memory_audit", "fired", "set:on") in evts
    assert ("memory_audit_status", "fired", None) in evts


def test_memory_audit_on_marker_sits_before_protocol_gate_demands(gate_env):
    _resolve_tickets(gate_env.tickets_db, 5, "2099-01-01 00:00:00")
    rc, out = gate_env.run("ma-dem", prompt="memory audit on: check the build")
    assert rc == 0 and out is not None
    assert out["systemMessage"] == "[memory-audit: ON] [protocol-gate: cadence]"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (
        ctx.index("<memory-audit-toggle>")
        < ctx.index("<memory-audit-status>")
        < ctx.index("<reading-step>")
        < ctx.index("<protocol-gate>")
    )


def test_memory_audit_off_toggles_off_and_omits_status(gate_env):
    from memory import hook_state

    assert hook_state.set_memory_audit("ma-off", True, by="chat")
    rc, out = gate_env.run("ma-off", prompt="memory audit off")
    assert rc == 0 and out is not None
    assert hook_state.is_memory_audit_on("ma-off") is False
    assert out["systemMessage"] == "[memory-audit: OFF]"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-toggle>" in ctx and "Memory Audit is now OFF" in ctx
    assert "<memory-audit-status>" not in ctx
    assert ctx.index("<memory-audit-toggle>") < ctx.index("<reading-step>")

    evts = [(e["check_name"], e["outcome"], e["reason"]) for e in _gate_events(gate_env.tmp / "hooks.db", "ma-off")]
    assert ("memory_audit", "fired", "set:off") in evts
    assert not any(c == "memory_audit_status" for c, _, _ in evts)


def test_memory_audit_status_persists_on_subsequent_turns_including_talk_mode(gate_env):
    from memory import hook_state

    rc, _ = gate_env.run("ma-talk", prompt="memory audit on")
    assert rc == 0
    # Regular follow-up turn: status emitted, no toggle marker/block
    rc, out = gate_env.run("ma-talk", prompt="what changed in the recall hook?")
    assert rc == 0 and out is not None
    assert "systemMessage" not in out
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-toggle>" not in ctx
    assert "<memory-audit-status>" in ctx
    assert "<reading-step>" in ctx
    assert ctx.index("<memory-audit-status>") < ctx.index("<reading-step>")

    # Switch to Talk mode while audit is ON: reading suppressed, audit status KEPT
    rc, out = gate_env.run("ma-talk", prompt="talk: explain how the tree walks")
    assert rc == 0 and out is not None
    assert out["systemMessage"] == "[mode: talk - you typed it]"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<mode>" in ctx and "<memory-audit-status>" in ctx
    assert "<reading-step>" not in ctx
    assert ctx.index("<mode>") < ctx.index("<memory-audit-status>")

    # Follow-up turn already in Talk mode: reading suppressed, audit status KEPT, no marker
    assert hook_state.get_state(hook_state.MODE_HOOK, "ma-talk")["mode"] == "talk"
    rc, out = gate_env.run("ma-talk", prompt="and what about unsorted entries?")
    assert rc == 0 and out is not None
    assert "systemMessage" not in out
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-status>" in ctx
    assert "<reading-step>" not in ctx


def test_memory_audit_new_session_starts_off(gate_env):
    gate_env.run("ma-s1", prompt="memory audit on")
    rc, out = gate_env.run("ma-s2", prompt="hello after clear")
    assert rc == 0
    assert quiet(out)


@pytest.mark.parametrize("prompt", [
    "MEMORY AUDIT ON",
    "MEMORY AUDIT OFF",
    "memory audit on the tree is broken",
    "please turn memory audit on for me",
])
def test_memory_audit_ignores_all_caps_and_prose(gate_env, prompt):
    from memory import hook_state

    rc, out = gate_env.run("ma-ign", prompt=prompt)
    assert rc == 0
    assert quiet(out)
    assert hook_state.is_memory_audit_on("ma-ign") is False


def test_memory_audit_write_failure_degrades_visibly_without_on_marker(gate_env, monkeypatch):
    from memory import hook_state

    monkeypatch.setattr(hook_state, "set_memory_audit", lambda *a, **kw: False)
    rc, out = gate_env.run("ma-fail", prompt="memory audit on")
    assert rc == 0 and out is not None
    msg = out["systemMessage"]
    assert "[protocol-gate degraded: memory_audit check failed (RuntimeError) — run doctor.py]" in msg
    assert "[memory-audit: ON]" not in msg
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-toggle>" not in ctx
    assert "<memory-audit-status>" not in ctx

    evts = [(e["check_name"], e["outcome"], e["reason"]) for e in _gate_events(gate_env.tmp / "hooks.db", "ma-fail")]
    assert ("memory_audit", "degraded", "RuntimeError") in evts


def test_memory_audit_tally_failure_fails_open(gate_env, monkeypatch):
    from memory import hook_state, memory_audit

    assert hook_state.set_memory_audit("ma-tf", True, by="chat")
    monkeypatch.setattr(memory_audit, "unreviewed_tally", lambda *a, **kw: (_ for _ in ()).throw(OSError("disk busy")))
    rc, out = gate_env.run("ma-tf", prompt="check status with failing tally")
    assert rc == 0 and out is not None
    assert "systemMessage" not in out
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-audit-status>" in ctx
    assert "memory audit: ON (tally unavailable)" in ctx


def test_protocol_gate_script_mode_does_not_import_heavy_modules():
    """Script-mode import of protocol_gate.py must not load fastembed or memory_tree."""
    import subprocess

    mem_dir = Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills" / "memory"
    code = (
        "import json, sys; "
        f"sys.path.insert(0, {str(mem_dir)!r}); "
        "import protocol_gate; "
        "loaded = [m for m in ('fastembed', 'memory_tree', 'memory.memory_tree', 'numpy') if m in sys.modules]; "
        "print(json.dumps(loaded))"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip()) == []
