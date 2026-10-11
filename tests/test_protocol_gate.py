"""Protocol gate hook I/O contract (SIMP-D2-022): always exit 0, stdout is
empty or one JSON object, broken checks surface once per session as a
degraded marker, missing subconscious-audit state is a clean skip."""
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from memory import protocol_gate


@pytest.fixture
def gate_env(tmp_path, monkeypatch, fake_projects, on_branch):
    """Healthy gate environment on temp state: valid empty memory.db, valid
    empty tickets.db for the active project, no subconscious-audit file, temp hooks.db
    (SIMP-D2-038). Returns a runner: run(session_id) -> (exit_code, parsed_stdout|None)."""
    mem_db = tmp_path / "memory.db"
    con = sqlite3.connect(mem_db)
    con.execute("CREATE TABLE memory_entries (created_at TEXT, tags TEXT)")
    con.commit()
    con.close()
    monkeypatch.setattr(protocol_gate, "MEMORY_DB", mem_db)
    monkeypatch.setattr(protocol_gate, "AUDIT_STATE", tmp_path / "audit_state.json")
    monkeypatch.setattr(protocol_gate, "DISTILLER_STATE", tmp_path / "distiller_state.json")
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", tmp_path / "memory_sweep_state.json")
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

    def run(session_id="s1", prompt=None):
        body = {"session_id": session_id}
        if prompt is not None:
            body["prompt"] = prompt
        payload = json.dumps(body).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = protocol_gate.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(run=run, mem_db=mem_db, tickets_db=tickets_db, tmp=tmp_path)


def test_healthy_quiet_prompt(gate_env):
    rc, out = gate_env.run()
    assert rc == 0
    assert out is None  # nothing to demand, nothing degraded


def test_missing_audit_state_is_clean_skip(gate_env):
    # regression: this used to raise FileNotFoundError on every prompt
    rc, out = gate_env.run("skipcheck")
    assert rc == 0
    assert out is None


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
    assert out is None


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
    assert out is None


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


def test_subconscious_audit_pending_surfaces_once(gate_env):
    (gate_env.tmp / "audit_state.json").write_text(
        json.dumps({"pending": [{"id": 1, "action": "add", "moment": "correction", "phrase": "x"}]}),
        encoding="utf-8")
    rc, out = gate_env.run("auto1")
    assert rc == 0
    assert "[protocol-gate: subconscious_audit]" in out["systemMessage"]
    assert "1 subconscious trigger candidates" in out["hookSpecificOutput"]["additionalContext"]
    rc, out = gate_env.run("auto1")  # once per session
    assert out is None


# ── SIMP-D2-061 branch drift / SIMP-D2-062 ref drift ─────────────────────────

def test_branch_drift_fires_every_prompt_while_drifted(gate_env, on_branch):
    rc, out = gate_env.run("bd1")
    assert out is None  # first prompt stamps the starting branch
    on_branch("other-branch")
    rc, out = gate_env.run("bd1")
    # SIMP-D2-160: the marker carries the remedy and the risk, not only the condition
    assert ("[branch-drift: session started on alpha-branch, now on other-branch — restart Claude Code,"
            " or tickets and memory may be filed under the wrong project]") in out["systemMessage"]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "BRANCH DRIFT" in ctx and "alpha-branch" in ctx and "other-branch" in ctx
    rc, out = gate_env.run("bd1")  # still drifted: fires again, no once-guard
    assert "[branch-drift:" in out["systemMessage"]
    on_branch("alpha-branch")
    rc, out = gate_env.run("bd1")  # back home: quiet
    assert out is None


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
    assert out is None
    time.sleep(1.1)  # session_start has second resolution
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("changed\n", encoding="utf-8")
    rc, out = gate_env.run("rd1")
    assert "ref_drift" in out["systemMessage"]
    assert "REF FILE CHANGED" in out["hookSpecificOutput"]["additionalContext"]
    rc, out = gate_env.run("rd1")
    assert out is None  # once per session


def test_ref_present_before_session_is_quiet(gate_env, fake_projects):
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("rules\n", encoding="utf-8")
    import time
    time.sleep(1.1)
    rc, out = gate_env.run("rd2")
    assert out is None
    rc, out = gate_env.run("rd2")
    assert out is None


# ── SIMP-D2-046 distiller queue ──────────────────────────────────────────────

def test_pending_distiller_candidates_surface_once(gate_env):
    import json as _json
    protocol_gate.DISTILLER_STATE.write_text(_json.dumps({"pending": [{"id": "a"}, {"id": "b"}]}), encoding="utf-8")
    rc, out = gate_env.run("d1")
    assert "distiller" in out["systemMessage"]
    assert "PENDING MEMORY CANDIDATES: 2" in out["hookSpecificOutput"]["additionalContext"]
    rc, out = gate_env.run("d1")
    assert out is None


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
    assert out is None


def test_missing_sweep_state_is_clean_skip(gate_env, monkeypatch):
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", gate_env.tmp / "absent_sweep_state.json")
    rc, out = gate_env.run("sw2")
    assert rc == 0 and out is None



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
    assert rc == 0 and out is None


def test_unrecorded_preference_is_re_demanded_once(gate_env):
    gate_env.run("pref3", prompt="i'd prefer shorter answers")
    rc, out = gate_env.run("pref3", prompt=NEUTRAL)
    assert "was not recorded" in _ctx(out)
    rc, out = gate_env.run("pref3", prompt=NEUTRAL)
    assert out is None


def test_recorded_preference_is_not_re_demanded(gate_env):
    gate_env.run("pref4", prompt="stop doing that every time")
    con = sqlite3.connect(gate_env.mem_db)
    con.execute("INSERT INTO memory_entries (created_at, tags) VALUES (datetime('now', '+1 minute'), NULL)")
    con.commit()
    con.close()
    rc, out = gate_env.run("pref4", prompt=NEUTRAL)
    assert out is None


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
    assert out is None
    _, out = gate_env.run("pref7", prompt="[IMPORTANT: The user has invoked the plan skill] going forward do X")
    assert out is None
    _, out = gate_env.run("pref7", prompt="Base directory for this skill: C:/x\n# Guide\nAlways check the console")
    assert out is None


def test_narrative_time_phrases_do_not_fire(gate_env):
    _, out = gate_env.run("pref8", prompt="the building will be more complicated in the future, remember that the map is big")
    assert out is None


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
    assert rc == 0 and out is None                                # no demand on the notice
    assert hook_state.get_state("protocol_gate", "nt1") is None   # nothing counted, nothing consumed
    assert _invocations(gate_env) == [("skipped", reason)]
    rc, out = gate_env.run("nt1", prompt=NEUTRAL)
    assert "PENDING MEMORY CANDIDATES: 1" in _ctx(out)            # not lost: fires on the real prompt
    rc, out = gate_env.run("nt1", prompt=NEUTRAL)
    assert out is None                                            # and still only once per session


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
    assert rc == 0 and out is None
