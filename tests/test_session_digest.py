"""Digest failure paths: broken subsystems must render as UNAVAILABLE, never
as healthy emptiness (SIMP-D2-022); lost-config seam prints repair line
(SIMP-D2-021)."""
import pytest

from memory import session_digest


def _raise(*args, **kwargs):
    raise RuntimeError("db exploded")


@pytest.fixture(autouse=True)
def isolated_digest(fake_repo, monkeypatch):
    """Every test starts from healthy stubs on a temp root (never the real
    DBs), then breaks exactly the piece under test."""
    root = fake_repo(config={"onboarding_complete": True})
    monkeypatch.setattr(session_digest, "PROJECT_ROOT", root)
    monkeypatch.setattr(session_digest, "_ticket_list",
                        lambda **kw: {"success": True, "tickets": []})
    monkeypatch.setattr(session_digest, "_get_active", None)
    monkeypatch.setattr(session_digest, "list_entries",
                        lambda **kw: {"success": True, "entries": []})
    monkeypatch.setattr(session_digest, "get_recent",
                        lambda **kw: {"success": True, "entries": []})
    monkeypatch.setattr(session_digest, "SWEEP_STATE", root / "database" / "memory" / "memory_sweep_state.json")
    monkeypatch.setattr(session_digest, "DISTILLER_STATE", root / "database" / "memory" / "distiller_state.json")
    # ingest staleness reads the machine's real ~/.claude/projects unless stubbed (SIMP-D2-147)
    from conversation import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "ingest_health", lambda db, **kw: dict(FRESH_INGEST))
    return root


FRESH_INGEST = {"db": True, "ingested": True, "dirs": [], "unresolved": False, "stale": []}


def test_broken_ticket_list_renders_unavailable(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _raise)
    out = session_digest.generate_digest()
    assert "Open: UNAVAILABLE" in out
    assert "db exploded" in out
    assert "Open: 0" not in out


def test_failed_ticket_query_renders_unavailable(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list",
                        lambda **kw: {"success": False, "error": "no such table: tickets"})
    out = session_digest.generate_digest()
    assert "Open: UNAVAILABLE" in out
    assert "no such table" in out


def test_missing_ticket_tooling_renders_unavailable(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", None)
    out = session_digest.generate_digest()
    assert "Open: UNAVAILABLE" in out
    assert "import failed" in out


def test_healthy_zero_tickets_render_as_zero():
    out = session_digest.generate_digest()
    assert "Open: 0" in out
    assert "UNAVAILABLE" not in out.split("## Tickets")[1].split("##")[0]


def test_failed_memory_query_renders_unavailable(monkeypatch):
    monkeypatch.setattr(session_digest, "get_recent",
                        lambda **kw: {"success": False, "error": "memory.db locked"})
    out = session_digest.generate_digest()
    assert "## Recent Decisions" in out
    assert "UNAVAILABLE — memory.db locked" in out


def test_healthy_empty_decisions_stay_silent():
    # emptiness is quiet; only *errors* are loud
    out = session_digest.generate_digest()
    assert "## Recent Decisions" not in out


def test_lost_config_prints_repair_line(isolated_digest, monkeypatch):
    (isolated_digest / "database" / "config.json").unlink()
    (isolated_digest / "projects.yaml").write_text("machine: T9\nprojects: {}\n", encoding="utf-8")
    out = session_digest.generate_digest()
    assert "CONFIG LOST" in out
    assert "--mark-onboarded" in out
    assert "do NOT re-run onboarding" in out


def test_fresh_clone_prints_onboarding_line(isolated_digest):
    (isolated_digest / "database" / "config.json").unlink()
    (isolated_digest / "database" / "memory" / "memory.db").touch()  # hook-created, empty
    out = session_digest.generate_digest()
    assert "ONBOARDING INCOMPLETE" in out
    assert "SETUP.md" in out
    assert "initialize" in out
    assert "CONFIG LOST" not in out


# ── SIMP-D2-058 / SIMP-D2-071 ───────────────────────────────────────────────

def test_open_count_uses_uncapped_total_not_row_count(monkeypatch):
    rows = [{"id": f"X-{i}", "priority": "low"} for i in range(50)]
    monkeypatch.setattr(session_digest, "_ticket_list",
                        lambda **kw: {"success": True,
                                      "tickets": rows if kw.get("status") == "open" else [],
                                      "total": 193 if kw.get("status") == "open" else 0})
    out = session_digest.generate_digest()
    assert "Open: 193" in out


def test_recent_decisions_newest_first_capped_and_untruncated_to_800(monkeypatch):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    entries = []
    for i in range(8):
        entries.append({"content": f"decision {i} " + "x" * 700,
                        "created_at": (now - timedelta(days=i)).strftime("%Y-%m-%d %H:%M:%S"),
                        "importance": 9 - i})
    entries.reverse()  # oldest first, to prove the digest re-sorts
    monkeypatch.setattr(session_digest, "get_recent",
                        lambda **kw: {"success": True, "entries": entries})
    out = session_digest.generate_digest()
    section = out.split("## Recent Decisions")[1].split("##")[0]
    shown = [ln for ln in section.splitlines() if ln.startswith("- [")]
    assert len(shown) == session_digest.DIGEST_DECISIONS
    assert "decision 0 " in shown[0] and "decision 4 " in shown[-1]
    assert "decision 5 " not in section
    assert len(shown[0]) > 600  # not cut at 150 anymore


# ── SIMP-D2-062: project ref-file injection ──────────────────────────────────

def _activate(monkeypatch, fake_projects, on_branch, branch="alpha-branch"):
    import project_resolver
    on_branch(branch)
    monkeypatch.setattr(session_digest, "_get_active", project_resolver.get_active_project)
    monkeypatch.setattr(session_digest, "_get_current_branch", lambda: branch)


def test_ref_section_injects_verbatim_content_with_marker(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch)
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("# Alpha rules\nline two\nline three\n", encoding="utf-8")
    section, marker = session_digest.ref_section()
    assert marker == f"[ref-file: {ref.as_posix()} injected — 3 lines]"
    assert marker in section
    assert "# Alpha rules\nline two\nline three" in section
    assert f'<project-ref-file path="{ref.as_posix()}">' in section


def test_ref_section_missing_file_is_loud(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch)
    section, marker = session_digest.ref_section()
    assert "REF FILE MISSING" in section and "CLAUDE.md.ref" in section
    assert marker.startswith("[ref-file MISSING:")


def test_ref_section_no_active_project(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch, branch="develop")
    section, marker = session_digest.ref_section()
    assert "No active project on branch `develop`" in section
    assert marker == "[ref-file: none — branch develop, no active project]"


def test_render_caps_body_but_never_the_ref_section(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch)
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    ref.write_text("\n".join(f"ref line {i}" for i in range(250)), encoding="utf-8")
    monkeypatch.setattr(session_digest, "generate_digest",
                        lambda: "\n".join(f"body {i}" for i in range(300)))
    text, marker = session_digest.render()
    assert "body 199" in text and "body 200" not in text
    assert "*[truncated — digest exceeded 200 lines]*" in text
    assert "ref line 249" in text  # ref content survives past the cap
    assert marker.endswith("injected — 250 lines]")


def test_main_hook_mode_emits_envelope_plain_mode_does_not(monkeypatch, fake_projects,
                                                            on_branch, capsys):
    import json
    _activate(monkeypatch, fake_projects, on_branch)
    (fake_projects["proj_dir"] / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    session_digest.main(["--hook"])
    out = json.loads(capsys.readouterr().out)
    last = out["systemMessage"].splitlines()[-1]     # the greeting above it (SIMP-D1-217)
    assert last.startswith("[ref-file: ") and last.endswith("injected — 1 lines]")
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "<project-ref-file" in out["hookSpecificOutput"]["additionalContext"]
    session_digest.main([])
    plain = capsys.readouterr().out
    assert plain.startswith("# Session Digest") and "<project-ref-file" in plain


def test_hook_mode_stamps_session_start_from_stdin(monkeypatch, fake_projects, on_branch,
                                                    capsys, tmp_path):
    """SIMP-D2-108: SessionStart is the one hook guaranteed to run before any
    work, so --hook stamps the session's authoritative session_start from the
    harness payload; a resume keeps the first stamp; a tty or empty stdin
    stamps nothing and never blocks; plain mode never reads stdin."""
    import io
    import json
    import sys
    from types import SimpleNamespace
    from memory import hook_state
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    _activate(monkeypatch, fake_projects, on_branch)
    (fake_projects["proj_dir"] / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    payload = json.dumps({"session_id": "abc-123", "hook_event_name": "SessionStart"}).encode()

    def feed(raw, tty=False):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw), isatty=lambda: tty))

    feed(payload)
    session_digest.main(["--hook"])
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    start = hook_state.get_session_start("abc-123")
    assert start and len(start) == 19
    feed(payload)                                   # resume: same id, first stamp kept
    session_digest.main(["--hook"])
    capsys.readouterr()
    assert hook_state.get_session_start("abc-123") == start
    feed(b"", tty=True)                             # manual run in a terminal
    session_digest.main(["--hook"])
    capsys.readouterr()
    feed(b"not json")                               # malformed payload: fail-open
    session_digest.main(["--hook"])
    capsys.readouterr()
    feed(json.dumps({"session_id": "plain-1"}).encode())
    session_digest.main([])                         # plain mode never reads stdin
    capsys.readouterr()
    assert hook_state.get_session_start("plain-1") is None
    assert hook_state.get_session_start("not_json") is None


# ── SIMP-D2-046: distiller queue in the digest ────────────────────────────────

def test_pending_memory_candidates_section(isolated_digest, monkeypatch):
    import json as _json
    state = isolated_digest / "database" / "memory" / "distiller_state.json"
    monkeypatch.setattr(session_digest, "DISTILLER_STATE", state)
    assert "Memory Candidates" not in session_digest.generate_digest()  # never ran: silent
    state.write_text(_json.dumps({"pending": [{"id": "x"}]}), encoding="utf-8")
    out = session_digest.generate_digest()
    assert "## Memory Candidates" in out and "PENDING MEMORY CANDIDATES: 1" in out
    state.write_text("{not json", encoding="utf-8")
    assert "PENDING MEMORY CANDIDATES: UNAVAILABLE" in session_digest.generate_digest()


def test_recent_decisions_use_authored_date_not_filing_date(monkeypatch):
    """A distiller approval of an old session is filed today but decided
    weeks ago — the digest must date and filter it by authored_at (SIMP-D2-093)."""
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    fresh = now.strftime('%Y-%m-%d %H:%M:%S')
    old = (now - timedelta(days=40)).strftime('%Y-%m-%d %H:%M:%S')
    monkeypatch.setattr(session_digest, "get_recent", lambda **kw: {"success": True, "entries": [
        {"id": 1, "type": "decision", "content": "approved today, decided 40 days ago",
         "created_at": fresh, "authored_at": old, "importance": 8},
        {"id": 2, "type": "decision", "content": "filed 40 days ago but backdated? no - decided now",
         "created_at": old, "authored_at": fresh, "importance": 8},
    ]})
    out = session_digest.generate_digest()
    assert "decided 40 days ago" not in out
    assert "decided now" in out
    assert f"[{fresh[:10]}] filed 40 days ago" in out


def test_recent_low_importance_decision_survives_a_deep_pool(monkeypatch, mem_db):
    """SIMP-D2-097 (round 07 C3): with more than 20 higher-importance decisions
    on file, a decision authored today at importance 3 vanished from the digest
    because the top-20-by-importance cut ran before the 14-day window."""
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) - timedelta(days=40)).strftime('%Y-%m-%d %H:%M:%S')
    for i in range(25):
        mem_db.add_entry(f"big old decision number {i}", entry_type="decision", importance=9,
                         scope="global", authored_at=old)
    mem_db.add_entry("checklist 093: decided today", entry_type="decision", importance=3, scope="global")
    # use the real memory_db (the autouse fixture stubs it out)
    monkeypatch.setattr(session_digest, "list_entries", mem_db.list_entries)
    if hasattr(session_digest, "get_recent"):
        monkeypatch.setattr(session_digest, "get_recent", mem_db.get_recent)
    out = session_digest.generate_digest()
    assert "checklist 093: decided today" in out
    assert "big old decision" not in out


# ── SIMP-D2-102 weekly retire sweep ──────────────────────────────────────────

def test_the_file_sweep_lines_join_the_sweep_section(isolated_digest):
    """SIMP-D2-233: a failed run and a pending queue each get a line, with or
    without a memory sweep state; a clean run, an empty queue or no state, none."""
    import json
    out = session_digest.generate_digest()
    assert "FILE SWEEP" not in out and "PENDING FILE" not in out and "Memory Sweep" not in out   # never ran
    state = isolated_digest / "database" / "file_sweep_state.json"
    state.write_text(json.dumps({"last_run": "2026-11-29T04:30:00+00:00", "last_run_error": None,
                                 "last_run_summary": "scanned: 0 candidate(s)", "pending": []}), encoding="utf-8")
    out = session_digest.generate_digest()
    assert "FILE SWEEP" not in out and "PENDING FILE" not in out and "Memory Sweep" not in out   # clean run
    state.write_text(json.dumps({"last_run": "2026-11-29T04:30:00+00:00", "pending": [{"id": "F1"}, {"id": "F2"}],
                                 "last_run_error": {"at": "2026-11-30", "error": "OSError: disk gone"}}),
                     encoding="utf-8")
    lines = session_digest.generate_digest().splitlines()
    i = lines.index("## Memory Sweep")
    assert lines[i + 1:i + 3] == ["FILE SWEEP FAILED: OSError: disk gone — simplex doctor",
                                  "PENDING FILE CANDIDATES: 2 — render the MANDATORY file proposal table (rule 640)"]
    state.write_text("{nope", encoding="utf-8")
    assert "PENDING FILE CANDIDATES: UNAVAILABLE — JSONDecodeError" in session_digest.generate_digest()
    state.write_text("[]", encoding="utf-8")
    assert "PENDING FILE CANDIDATES: UNAVAILABLE — ValueError: not a JSON object" in session_digest.generate_digest()


def test_sweep_section_only_once_the_job_ran(monkeypatch, tmp_path):
    import json
    state = tmp_path / "memory_sweep_state.json"
    monkeypatch.setattr(session_digest, "SWEEP_STATE", state)
    assert "Memory Sweep" not in session_digest.generate_digest()          # never ran: silent
    state.write_text(json.dumps({"last_run": "2026-09-13T04:30:00+00:00", "last_run_summary": "scanned 3: 0 queued",
                                 "pending": [], "last_run_error": None}), encoding="utf-8")
    out = session_digest.generate_digest()
    assert "Memory sweep last run: 2026-09-13" in out and "PENDING RETIRE" not in out
    state.write_text(json.dumps({"last_run": "2026-09-13T04:30:00+00:00", "pending": [{"id": 1}, {"id": 2}],
                                 "last_run_error": {"at": "2026-09-13", "error": "boom"}}), encoding="utf-8")
    out = session_digest.generate_digest()
    assert "PENDING RETIRE CANDIDATES: 2" in out and "MEMORY SWEEP CRON FAILED [2026-09-13]: boom" in out
    # the MANDATORY proposal table (SIMP-D2-109), not a walk-through by rule
    assert "simplex memory sweep --review --json" in out and "proposal table" in out and "by rule" not in out
    state.write_text("{not json", encoding="utf-8")
    assert "PENDING RETIRE CANDIDATES: UNAVAILABLE" in session_digest.generate_digest()


# ── SIMP-D2-147: ingest staleness line ───────────────────────────────────────

def _ingest_reports(monkeypatch, **report):
    from conversation import conversation_ingest
    seen = []
    monkeypatch.setattr(conversation_ingest, "ingest_health",
                        lambda db, **kw: seen.append(db) or {**FRESH_INGEST, **report})
    return seen


def test_fresh_ingest_prints_nothing(isolated_digest, monkeypatch):
    seen = _ingest_reports(monkeypatch)
    out = session_digest.generate_digest()
    assert "INGEST" not in out and "## Environment" not in out
    assert seen == [isolated_digest / "database" / "conversation_history.db"]   # this checkout's DB


def test_stale_ingest_prints_one_line_naming_the_directory(monkeypatch):
    from pathlib import Path
    worst = Path("/home/sam/.claude/projects/-home-sam-brain")
    _ingest_reports(monkeypatch, stale=[
        {"dir": worst, "file": "s1.jsonl", "behind_seconds": 13 * 3600},
        {"dir": Path("/home/sam/.claude/projects/-home-sam-game"), "file": "s2.jsonl", "behind_seconds": 1200}])
    out = session_digest.generate_digest()
    lines = [ln for ln in out.splitlines() if ln.startswith("INGEST")]
    assert lines == [f"INGEST STALE: conversation history is 13 h behind the transcripts in {worst.as_posix()} "
                     f"(+1 more) — recent sessions are missing from history search; run doctor.py"]
    assert "## Environment" in out


def test_unresolved_brain_directory_prints_only_on_a_machine_that_has_ingested(monkeypatch):
    _ingest_reports(monkeypatch, unresolved=True)
    out = session_digest.generate_digest()
    assert "INGEST NOT FINDING THIS REPO" in out and "folder discovery" in out
    _ingest_reports(monkeypatch, unresolved=True, ingested=False, db=False)   # first-ever session: nothing to lose yet
    assert "INGEST" not in session_digest.generate_digest()


def test_ingest_check_failure_never_breaks_the_digest(monkeypatch):
    from conversation import conversation_ingest
    monkeypatch.setattr(conversation_ingest, "ingest_health", _raise)
    out = session_digest.generate_digest()
    assert out.startswith("# Session Digest") and "INGEST" not in out


# ── SIMP-D2-135: the awaiting list must say when it is cut ──────────────────

def _pending(n_rows, total):
    rows = [{"id": f"X-{i}", "title": f"t{i}", "priority": "low"} for i in range(n_rows)]
    return lambda **kw: {"success": True,
                         "tickets": rows if kw.get("status") == "pending_user_verification" else [],
                         "total": total if kw.get("status") == "pending_user_verification" else 0}


def test_awaiting_list_names_the_rows_it_does_not_show(monkeypatch):
    """animal-town had 116 awaiting tickets; the digest showed 50 and said nothing."""
    monkeypatch.setattr(session_digest, "_ticket_list", _pending(50, 116))
    out = session_digest.generate_digest()
    # the ticket list, not checklist audit: 46 of animal-town's 116 had no checklist to audit
    assert "  …and 66 more — run `simplex ticket list --status pending_user_verification --limit 0`" in out


def test_awaiting_list_that_fits_gets_no_more_line(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _pending(7, 7))
    out = session_digest.generate_digest()
    assert "AWAITING YOUR CONFIRMATION" in out and "more — run" not in out


# ── SIMP-D2-155: open bugs by subject, open findings ────────────────────────

def _bugs(subjects, findings_summary=None):
    rows = [{"id": f"X-{i}", "title": f"t{i}", "priority": "low", "subject": s}
            for i, s in enumerate(subjects)]

    def fake(**kw):
        if kw.get("status") != "open":
            return {"success": True, "tickets": [], "total": 0}
        return {"success": True, "tickets": rows, "total": len(rows),
                "findings_summary": findings_summary or {}}
    return fake


def test_open_bugs_by_subject_line_names_top_groups_and_the_ungrouped(monkeypatch):
    subjects = (["mob-combat"] * 4 + ["ui"] * 3 + ["build"] * 3 + ["audio"] * 2 + ["save"] * 2
                + ["nav"] + ["zoning"] + [None] * 6)
    monkeypatch.setattr(session_digest, "_ticket_list", _bugs(subjects))
    out = session_digest.generate_digest()
    # most bugs first, slug breaks ties, groups past the fifth are summed, ungrouped last
    assert ("Open bugs by subject: mob-combat 4 · build 3 · ui 3 · audio 2 · save 2 · "
            "+2 more groups (2) · ungrouped 6") in out.splitlines()


def test_bug_subject_query_is_uncapped_open_bugs(monkeypatch):
    seen = []

    def fake(**kw):
        seen.append(kw)
        return {"success": True, "tickets": [], "total": 0}
    monkeypatch.setattr(session_digest, "_ticket_list", fake)
    out = session_digest.generate_digest()
    assert {"status": "open", "ticket_type": "bug", "limit": 0, "target": None} in seen
    assert "Open bugs by subject" not in out and "Open findings" not in out  # nothing to say


def test_open_findings_line_and_the_closed_looking_callout(monkeypatch):
    summary = {"open": 6, "tickets": 3,
               "top": [{"id": "X-9", "status": "in_progress", "open": 3},
                       {"id": "X-4", "status": "pending_user_verification", "open": 2},
                       {"id": "X-7", "status": "open", "open": 1}],
               "closed_looking": [{"id": "X-4", "status": "pending_user_verification", "open": 2}]}
    monkeypatch.setattr(session_digest, "_ticket_list", _bugs([], summary))
    lines = session_digest.generate_digest().splitlines()
    assert "Open findings: 6 on 3 ticket(s) — X-9 (3), X-4 (2), X-7 (1)" in lines
    assert "  !! behind a closed-looking status: X-4 (pending_user_verification)" in lines


def test_digest_block_from_a_real_ticket_db(monkeypatch, fake_projects):
    """End to end against list_tickets itself, not a stub of its result."""
    from tickets import ticket_db
    monkeypatch.setattr(session_digest, "_ticket_list", ticket_db.list_tickets)
    monkeypatch.setattr(session_digest, "_get_active", lambda: {"name": "alpha"})
    a = ticket_db.create_ticket("bug", "Chase stalls", target="alpha", origin="agent_found",
                                subject="mob-combat")["id"]
    ticket_db.create_ticket("bug", "No group", target="alpha", origin="agent_found")
    ticket_db.create_ticket("feature", "Not a bug", target="alpha", subject="mob-combat")
    folded = ticket_db.create_ticket("bug", "Folded", target="alpha", origin="agent_found",
                                     subject="mob-combat")["id"]
    ticket_db.add_finding(a, "also on slopes")
    ticket_db.merge_ticket(folded, a)
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 3" in lines                                   # the merged ticket is not open
    assert "Open bugs by subject: mob-combat 1 · ungrouped 1" in lines
    assert f"Open findings: 2 on 1 ticket(s) — {a} (2)" in lines
    assert not any(line.startswith("Considerations") for line in lines)   # none: no line


# ── SIMP-D2-157: considerations are counted apart from the open queue ───────

def _typed(rows):
    """A list_tickets stand-in that honours status and ticket_type."""
    def fake(**kw):
        if kw.get("status") != "open":
            return {"success": True, "tickets": [], "total": 0}
        hit = [r for r in rows if kw.get("ticket_type") in (None, r["ticket_type"])]
        return {"success": True, "tickets": hit, "total": len(hit)}
    return fake


def test_considerations_line_counts_per_subject_largest_first(monkeypatch):
    rows = ([{"id": f"C-{i}", "title": f"c{i}", "priority": "low", "ticket_type": "consideration",
              "subject": s}
             for i, s in enumerate(["placeholder-scene"] * 2 + ["placeholder-mobs"] * 4
                                   + ["placeholder-audio"] * 2)]
            + [{"id": f"B-{i}", "title": f"b{i}", "priority": "low", "ticket_type": "bug",
                "subject": None} for i in range(3)])
    monkeypatch.setattr(session_digest, "_ticket_list", _typed(rows))
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 3" in lines                          # 11 open rows, 8 of them considerations
    # largest first, slug breaks the tie
    assert ("Considerations: 8 (placeholder-mobs 4 · placeholder-audio 2 · placeholder-scene 2)"
            in lines)
    assert lines.index("Open: 3") < lines.index("Open bugs by subject: ungrouped 3") < lines.index(
        "Considerations: 8 (placeholder-mobs 4 · placeholder-audio 2 · placeholder-scene 2)")


def test_consideration_query_is_uncapped_open_considerations(monkeypatch):
    seen = []

    def fake(**kw):
        seen.append(kw)
        return {"success": True, "tickets": [], "total": 0}
    monkeypatch.setattr(session_digest, "_ticket_list", fake)
    out = session_digest.generate_digest()
    assert {"status": "open", "ticket_type": "consideration", "limit": 0, "target": None} in seen
    assert "Open: 0" in out.splitlines() and "Considerations" not in out   # nothing to say


def test_considerations_from_a_real_ticket_db(monkeypatch, fake_projects):
    """End to end: left out of Open and of the HIGH rows, counted on their own line."""
    from tickets import ticket_db
    monkeypatch.setattr(session_digest, "_ticket_list", ticket_db.list_tickets)
    monkeypatch.setattr(session_digest, "_get_active", lambda: {"name": "alpha"})
    bug = ticket_db.create_ticket("bug", "Real bug", target="alpha", origin="agent_found",
                                  priority="high")["id"]
    ticket_db.create_ticket("task", "A task", target="alpha")
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 2" in lines and not any(line.startswith("Considerations") for line in lines)

    for i in range(4):
        ticket_db.create_ticket("consideration", f"Mob thing {i}", target="alpha",
                                subject="placeholder-mobs", priority="high" if i == 0 else "medium")
    for i in range(2):
        ticket_db.create_ticket("consideration", f"Scene thing {i}", target="alpha",
                                subject="placeholder-scene")
    closed = ticket_db.create_ticket("consideration", "Went away with the real model",
                                     target="alpha", subject="placeholder-mobs")["id"]
    assert ticket_db.update_ticket(closed, status="wont_fix")["success"] is True
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 2" in lines                                   # 8 open rows, 6 considerations
    assert "Considerations: 6 (placeholder-mobs 4 · placeholder-scene 2)" in lines
    assert [line for line in lines if line.startswith("  HIGH:")] == [f"  HIGH: {bug} — Real bug"]
    # a consideration re-typed to bug joins the queue again
    back = ticket_db.list_tickets(target="alpha", ticket_type="consideration",
                                  subject="placeholder-scene")["tickets"][0]["id"]
    assert ticket_db.update_ticket(back, ticket_type="bug")["success"] is True
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 3" in lines
    assert "Considerations: 5 (placeholder-mobs 4 · placeholder-scene 1)" in lines


# ── SIMP-D1-079: the RESUME line — where a cleared session picks the work up ─

def _stamp(days_ago=0.0):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def _noted(by_status):
    """A _ticket_list stub: {status: [(id, title, notes)]}; any filtered query is empty."""
    def fake(**kw):
        rows = [] if kw.get("ticket_type") else by_status.get(kw.get("status"), [])
        return {"success": True, "total": len(rows),
                "tickets": [{"id": i, "title": t, "priority": "low", "notes": n} for i, t, n in rows]}
    return fake


def test_resume_line_shows_the_newest_hand_over_under_the_branch_line(monkeypatch):
    newest = _stamp(0.5)
    notes = (f"[{_stamp(2)}] HAND-OVER: piece 1 done. Next: piece 2.\n\n"
             f"[{_stamp(1)}] Review dispatched to code-reviewer.\n\n"
             f"[{newest}] HAND-OVER: piece 2 done and committed.\n"
             f"Next: piece 3,   the guard.\n\n"
             f"[{_stamp(0.1)}] Memory entry (decision): a ruling.")
    monkeypatch.setattr(session_digest, "_ticket_list",
                        _noted({"in_progress": [("X-7", "The protocol", notes)]}))
    lines = session_digest.generate_digest().splitlines()
    assert lines[1].startswith("Branch: ")
    # the whole note up to the next one, on one line; the later plain notes are not part of it
    # the time it was written is on the line: an old hand-over must not read as today's
    assert lines[2] == (f"RESUME: X-7 (The protocol), noted {newest[:16]} UTC: "
                        "piece 2 done and committed. Next: piece 3, the guard.")
    assert lines[3] == ""


def test_resume_line_takes_the_newest_note_across_open_and_in_progress_tickets(monkeypatch):
    fresh = _stamp(1)
    monkeypatch.setattr(session_digest, "_ticket_list", _noted({
        "in_progress": [("X-1", "Older work", f"[{_stamp(3)}] HAND-OVER: stale")],
        "open": [("X-2", "No hand-over", f"[{_stamp(0)}] a plain note"),
                 ("X-3", "Newer work", f"[{fresh}] HAND-OVER: fresh")]}))
    out = session_digest.generate_digest()
    assert f"RESUME: X-3 (Newer work), noted {fresh[:16]} UTC: fresh" in out.splitlines()
    assert out.count("RESUME:") == 1


def test_resume_line_reads_a_parked_ticket_too(monkeypatch):
    """The gate's clear-due demand also follows a ticket being parked; the note written on
    that ticket must be the one shown, not an older one from a ticket still in progress."""
    parked = _stamp(0.2)
    monkeypatch.setattr(session_digest, "_ticket_list", _noted({
        "in_progress": [("X-1", "Other work", f"[{_stamp(2)}] HAND-OVER: older, elsewhere")],
        "pending_user_verification": [("X-2", "The piece", f"[{parked}] HAND-OVER: parked. Next: X-3.")]}))
    lines = session_digest.generate_digest().splitlines()
    assert f"RESUME: X-2 (The piece), noted {parked[:16]} UTC: parked. Next: X-3." in lines
    assert sum(x.startswith("RESUME:") for x in lines) == 1


def test_resume_line_reads_a_blocked_ticket_too(monkeypatch):
    """A blocked ticket still carries work; its hand-over is not hidden behind an older one."""
    blocked = _stamp(0.2)
    monkeypatch.setattr(session_digest, "_ticket_list", _noted({
        "in_progress": [("X-1", "Other work", f"[{_stamp(2)}] HAND-OVER: older, elsewhere")],
        "blocked": [("X-2", "The piece", f"[{blocked}] HAND-OVER: waits on a decision.")]}))
    lines = session_digest.generate_digest().splitlines()
    assert f"RESUME: X-2 (The piece), noted {blocked[:16]} UTC: waits on a decision." in lines
    assert sum(x.startswith("RESUME:") for x in lines) == 1


def test_resume_line_cuts_a_long_note_at_300_characters(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _noted({
        "in_progress": [("X-1", "T", f"[{_stamp(0)}] HAND-OVER: " + "word " * 200)]}))
    line = next(x for x in session_digest.generate_digest().splitlines() if x.startswith("RESUME:"))
    note = line.split(" UTC: ", 1)[1]
    assert note.endswith("…") and len(note) <= 301 and note.startswith("word word")


def test_no_resume_line_without_a_recent_hand_over(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _noted({
        "in_progress": [("X-1", "Old", f"[{_stamp(8)}] HAND-OVER: a week and a day ago"),
                        ("X-2", "Plain", f"[{_stamp(0)}] the words HAND-OVER: inside a note do not count"),
                        ("X-3", "None", None)],
        # a closed ticket's hand-over is finished work
        "done": [("X-4", "Closed", f"[{_stamp(0)}] HAND-OVER: all done")]}))
    out = session_digest.generate_digest()
    assert "RESUME" not in out
    assert out.splitlines()[1].startswith("Branch: ") and out.splitlines()[2] == ""


def test_resume_line_failure_never_breaks_the_digest(monkeypatch):
    def fake(**kw):
        if kw.get("limit") == 0 and not kw.get("ticket_type"):
            raise RuntimeError("db exploded")
        return {"success": True, "tickets": [], "total": 0}
    monkeypatch.setattr(session_digest, "_ticket_list", fake)
    out = session_digest.generate_digest()
    assert "RESUME" not in out and "Open: 0" in out.splitlines()


def test_resume_line_from_a_real_ticket_db(monkeypatch, fake_projects):
    """The note as append_note writes it is the note the digest reads back."""
    from tickets import ticket_db
    monkeypatch.setattr(session_digest, "_ticket_list", ticket_db.list_tickets)
    monkeypatch.setattr(session_digest, "_get_active", lambda: {"name": "alpha"})
    a = ticket_db.create_ticket("task", "Rebuild the gate", target="alpha")["id"]
    ticket_db.create_ticket("task", "Untouched", target="alpha")
    assert "RESUME" not in session_digest.generate_digest()          # false before the note exists
    ticket_db.append_note(a, "HAND-OVER: piece 1 done. Next: piece 2.")
    ticket_db.append_note(a, "Review dispatched: agent abc123.")
    ticket_db.update_ticket(a, status="in_progress")
    lines = session_digest.generate_digest().splitlines()
    resume = [x for x in lines if x.startswith("RESUME:")]
    assert len(resume) == 1 and resume[0].startswith(f"RESUME: {a} (Rebuild the gate), noted 20")
    assert resume[0].endswith(" UTC: piece 1 done. Next: piece 2.")
    ticket_db.update_ticket(a, status="done")
    assert "RESUME" not in session_digest.generate_digest()          # closed: nothing to resume


# ── SIMP-D1-121: the active_project setting at session start ─────────────────

import io as _io  # noqa: E402
import json as _json  # noqa: E402
import sys as _sys  # noqa: E402
from types import SimpleNamespace as _NS  # noqa: E402

PROJECT_LINE = "Project: `{}` (this session's project; its tickets and memory go to it)"


@pytest.fixture
def setting_env(monkeypatch, fake_projects, on_branch, isolated_digest, tmp_path, capsys):
    """alpha (branch alpha-branch, the checkout) and beta registered; the
    digest resolves through the real resolver; a brain systems.md with one
    system; an env file path for the SessionStart export."""
    import project_resolver
    beta = tmp_path / "proj_beta"
    beta.mkdir()
    with open(fake_projects["yaml"], "a", encoding="utf-8") as f:
        f.write(f"  beta:\n    path: {beta}\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: BETA\n"
                f"    branch: beta-branch\n")
    for proj in (fake_projects["proj_dir"], beta):
        (proj / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    on_branch("alpha-branch")
    monkeypatch.setattr(session_digest, "_get_active", project_resolver.get_active_project)
    monkeypatch.setattr(session_digest, "_resolver", project_resolver)
    monkeypatch.setattr(session_digest, "_get_current_branch", lambda: "alpha-branch")
    systems = isolated_digest / "database" / "memory" / "systems.md"
    systems.write_text("# Systems\n\n## Active Systems\n\n### Brain Tool\nDoes brain things.\n",
                       encoding="utf-8")
    monkeypatch.setattr(session_digest, "SYSTEMS_FILE", systems)
    env_file = tmp_path / "session-env" / "sessionstart-hook-1.sh"
    env_file.parent.mkdir()
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env_file))

    def hook(sid):
        raw = _json.dumps({"session_id": sid, "hook_event_name": "SessionStart"}).encode()
        monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
        capsys.readouterr()
        session_digest.main(["--hook"])
        return _json.loads(capsys.readouterr().out)

    return _NS(resolver=project_resolver, beta=beta, alpha=fake_projects["proj_dir"],
               env_file=env_file, hook=hook, yaml=fake_projects["yaml"])


def _stamp_state(sid):
    from memory import hook_state
    return hook_state.get_state(hook_state.SESSION_HOOK, sid)


def _resolver_rows():
    from memory import hook_state
    conn = hook_state.get_connection()
    try:
        return conn.execute("SELECT COUNT(*) FROM hook_events WHERE hook = 'project_resolver'").fetchone()[0]
    finally:
        conn.close()


def test_hook_in_setting_mode_stamps_exports_and_names_the_project(setting_env):
    setting_env.resolver.set_active_setting("beta")
    out = setting_env.hook("sd-1")
    assert _stamp_state("sd-1")["project"] == "beta"
    assert setting_env.env_file.read_bytes() == b"export SIMPLEX_PROJECT=beta\n"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "Branch: `alpha-branch`\n" + PROJECT_LINE.format("beta") + "\n" in ctx
    assert (setting_env.beta / "CLAUDE.md.ref").as_posix() in out["systemMessage"].splitlines()[-1]   # the stamped project's ref
    assert ("## Active Systems\n- **Brain Tool**: Does brain things.\n\n### beta (simplex-systems.md)\n"
            "- (no simplex-systems.md in beta)\n") in ctx
    assert setting_env.resolver.active_source() == "session"


def test_resumed_session_exports_and_shows_its_stamped_project(setting_env):
    setting_env.resolver.set_active_setting("beta")
    setting_env.hook("sd-2")
    setting_env.env_file.unlink()
    setting_env.resolver.set_active_setting("alpha")      # changed after the session started
    out = setting_env.hook("sd-2")                        # resume / compact: same session id
    assert _stamp_state("sd-2")["project"] == "beta"
    assert setting_env.env_file.read_bytes() == b"export SIMPLEX_PROJECT=beta\n"
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("before,after", [
    (b"A=1", b"A=1\nexport SIMPLEX_PROJECT=beta\n"),
    (b"A=1\n", b"A=1\nexport SIMPLEX_PROJECT=beta\n"),
    (b"", b"export SIMPLEX_PROJECT=beta\n"),
])
def test_export_appends_one_line_to_an_existing_env_file(setting_env, before, after):
    setting_env.env_file.write_bytes(before)
    setting_env.resolver.set_active_setting("beta")
    setting_env.hook("sd-3")
    assert setting_env.env_file.read_bytes() == after


def test_export_failure_is_logged_and_never_reaches_the_digest(setting_env, monkeypatch):
    from memory import hook_state
    setting_env.resolver.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(setting_env.env_file.parent))   # a folder: open fails
    out = setting_env.hook("sd-4")
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]
    conn = hook_state.get_connection()
    rows = conn.execute("SELECT outcome, reason FROM hook_events WHERE hook = 'session_digest' "
                        "AND check_name = 'env_export' AND session_id = 'sd-4'").fetchall()
    conn.close()
    assert len(rows) == 1 and rows[0]["outcome"] == "degraded" and rows[0]["reason"]


def test_an_unregistered_setting_stamps_and_exports_nothing(setting_env, capsys):
    setting_env.resolver.set_active_setting("nope")
    out = setting_env.hook("sd-5")
    assert "project" not in _stamp_state("sd-5")
    assert not setting_env.env_file.exists()
    assert "Project: `" not in out["hookSpecificOutput"]["additionalContext"]


def test_branch_mode_is_inert(setting_env, monkeypatch):
    """No setting: the --hook output equals the output with this piece's code
    paths switched off (_resolver None), and nothing new is written."""
    out = setting_env.hook("sd-6")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "Project: `" not in ctx and "simplex-systems.md" not in ctx and "\n### " not in ctx
    assert not setting_env.env_file.exists()
    assert _stamp_state("sd-6") == {"session_start": _stamp_state("sd-6")["session_start"]}
    assert _resolver_rows() == 0
    monkeypatch.setattr(session_digest, "_resolver", None)
    setting_env.resolver.use_session(None)
    off = setting_env.hook("sd-7")
    assert off["systemMessage"] == out["systemMessage"]
    assert out["systemMessage"].splitlines()[-1].startswith("[ref-file: ")
    body = lambda o: o["hookSpecificOutput"]["additionalContext"].split("\n", 1)[1]  # noqa: E731 (minus the clock)
    assert body(off) == body(out)


def test_plain_digest_shows_the_project_from_the_setting_and_from_the_env(setting_env, monkeypatch):
    setting_env.resolver.set_active_setting("beta")
    digest = session_digest.generate_digest()
    assert PROJECT_LINE.format("beta") in digest and "### beta (simplex-systems.md)" in digest
    setting_env.resolver.set_active_setting(None)
    monkeypatch.setenv("SIMPLEX_PROJECT", "beta")          # a shell inside a setting-mode session (R9)
    assert setting_env.resolver.active_source() == "env"
    digest = session_digest.generate_digest()
    assert PROJECT_LINE.format("beta") in digest and "### beta (simplex-systems.md)" in digest
    monkeypatch.delenv("SIMPLEX_PROJECT")
    digest = session_digest.generate_digest()              # branch mode
    assert "Project: `" not in digest and "simplex-systems.md" not in digest


def test_project_systems_file_is_parsed_whole_and_lists_bare_headings(setting_env):
    setting_env.resolver.set_active_setting("beta")
    (setting_env.beta / "simplex-systems.md").write_text(
        "# Beta systems\n\n## Gameplay\n\n### Combat\n**Owner:** x\nSwords and shields.\n\n"
        "### Inventory\n\n## Tools\n\n#### Level Editor\nBuilds levels.\n### Trailing\n", encoding="utf-8")
    lines = session_digest._project_systems_block(setting_env.resolver.get_active_project())
    assert lines == ["### beta (simplex-systems.md)", "- **Combat**: Swords and shields.",
                     "- **Inventory**", "- **Level Editor**: Builds levels.", "- **Trailing**"]


def test_project_systems_file_with_an_active_section_reads_only_it(setting_env):
    setting_env.resolver.set_active_setting("beta")
    (setting_env.beta / "simplex-systems.md").write_text(
        "### Before\nnot read\n## Active Systems\n### Live\nRuns.\n### Bare\n## Retired\n### Old\nGone.\n",
        encoding="utf-8")
    lines = session_digest._project_systems_block(setting_env.resolver.get_active_project())
    assert lines == ["### beta (simplex-systems.md)", "- **Live**: Runs.", "- **Bare**"]


def _with_manifest(setting_env, manifest):
    with open(setting_env.yaml, "a", encoding="utf-8") as f:
        f.write(f"    manifest: {manifest}\n")      # appended to beta, the last entry
    setting_env.resolver._projects_cache = None
    setting_env.resolver.set_active_setting("beta")
    return setting_env.resolver.get_active_project()


def test_project_systems_file_sits_beside_the_manifest(setting_env):
    (setting_env.beta / "simplex").mkdir()
    (setting_env.beta / "simplex" / "project.yaml").write_text("version: 1\n", encoding="utf-8")
    (setting_env.beta / "simplex" / "simplex-systems.md").write_text("### Beside\nThe manifest.\n",
                                                                     encoding="utf-8")
    (setting_env.beta / "simplex-systems.md").write_text("### Root\nNot this one.\n", encoding="utf-8")
    project = _with_manifest(setting_env, "simplex/project.yaml")
    assert session_digest._project_systems_block(project) == [
        "### beta (simplex-systems.md)", "- **Beside**: The manifest."]


def test_project_systems_file_follows_the_systems_key(setting_env):
    """Spec 3.10: `systems:` is relative to the manifest's folder; the heading
    names the file it read."""
    (setting_env.beta / "simplex").mkdir()
    (setting_env.beta / "simplex" / "project.yaml").write_text("version: 1\nsystems: ../docs/our-systems.md\n",
                                                               encoding="utf-8")
    (setting_env.beta / "docs").mkdir()
    (setting_env.beta / "docs" / "our-systems.md").write_text("### Keyed\nFrom the key.\n", encoding="utf-8")
    (setting_env.beta / "simplex" / "simplex-systems.md").write_text("### Default\nNot this one.\n",
                                                                     encoding="utf-8")
    project = _with_manifest(setting_env, "simplex/project.yaml")
    assert session_digest._project_systems_block(project) == [
        "### beta (our-systems.md)", "- **Keyed**: From the key."]
    (setting_env.beta / "docs" / "our-systems.md").unlink()
    assert session_digest._project_systems_block(project) == [
        "### beta (our-systems.md)", "- (no our-systems.md in beta)"]


def test_project_systems_manifest_error_is_one_line(setting_env):
    (setting_env.beta / "simplex.yaml").write_text("version: 1\nsystems: ../../leak.md\n", encoding="utf-8")
    setting_env.resolver.set_active_setting("beta")
    lines = session_digest._project_systems_block(setting_env.resolver.get_active_project())
    assert lines == ["### beta (simplex-systems.md)",
                     "- (manifest error: systems: ../../leak.md is outside the project folder)"]


def test_project_systems_file_outside_the_project_is_refused(setting_env):
    outside = setting_env.beta.parent / "elsewhere"
    outside.mkdir()
    (outside / "project.yaml").write_text("version: 1\n", encoding="utf-8")
    (outside / "simplex-systems.md").write_text("### Leak\nShould not show.\n", encoding="utf-8")
    project = _with_manifest(setting_env, "../elsewhere/project.yaml")
    assert session_digest._project_systems_block(project) == [
        "### beta (simplex-systems.md)",
        "- (manifest error: manifest ../elsewhere/project.yaml is outside the project folder)"]


# ── SIMP-D2-179: the generation record check under the Project line ──────────

def _generate_beta(setting_env):
    """beta gets a manifest with one role and is generated through the real generator."""
    from project_relay import generator
    (setting_env.beta / "roles").mkdir()
    (setting_env.beta / "roles" / "helper.md").write_text("---\nname: helper\ndescription: Helps.\n---\nHelp.\n",
                                                          encoding="utf-8")
    (setting_env.beta / "simplex.yaml").write_text("version: 1\nroles: [roles/helper.md]\n", encoding="utf-8")
    setting_env.resolver._projects_cache = None
    generator.use(setting_env.resolver.get_project("beta"), lambda: None)
    return generator.BRAIN_ROOT / ".claude" / "agents" / "beta--helper.md"


def test_generated_files_differ_line_sits_under_the_project_line(setting_env):
    agent = _generate_beta(setting_env)
    setting_env.resolver.set_active_setting("beta")
    assert "GENERATED FILES DIFFER" not in session_digest.generate_digest()     # the record matches
    agent.write_text("edited by hand\n", encoding="utf-8")
    ctx = setting_env.hook("sd-gen-1")["hookSpecificOutput"]["additionalContext"]
    assert (PROJECT_LINE.format("beta") + "\nGENERATED FILES DIFFER: .claude/agents/beta--helper.md was changed "
            "since it was generated; run simplex project use beta again — run simplex project use beta, then "
            "start a new session\n") in ctx
    agent.unlink()
    (setting_env.beta / "simplex.yaml").write_text("version: 1\nroles: []\n", encoding="utf-8")
    digest = session_digest.generate_digest()
    assert ("GENERATED FILES DIFFER: manifest or its files changed since simplex project use beta; run it "
            "again (+1 more) — run simplex project use beta") in digest


def test_generated_files_differ_line_never_in_branch_mode(setting_env):
    agent = _generate_beta(setting_env)
    agent.write_text("edited by hand\n", encoding="utf-8")
    ctx = setting_env.hook("sd-gen-2")["hookSpecificOutput"]["additionalContext"]
    assert "GENERATED FILES DIFFER" not in ctx and "Project: `" not in ctx


def test_no_record_is_no_line_only_for_a_project_with_no_manifest(setting_env):
    """F9: a setting from before plan step C8 on a project with no manifest has
    nothing to generate, so a missing record is no difference; with a manifest it is."""
    setting_env.resolver.set_active_setting("beta")
    digest = session_digest.generate_digest()
    assert PROJECT_LINE.format("beta") in digest and "GENERATED FILES DIFFER" not in digest
    (setting_env.beta / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")
    assert ("GENERATED FILES DIFFER: the generation record names no project, not beta; run simplex project "
            "use beta") in session_digest.generate_digest()


def test_no_line_for_a_project_with_no_manifest_beside_a_generated_one(setting_env):
    """C12a review I1: beta generated beside alpha, which has no manifest: alpha's
    sessions open with no GENERATED FILES DIFFER line; with a manifest they do."""
    _generate_beta(setting_env)
    setting_env.resolver.set_active_setting("alpha")
    digest = session_digest.generate_digest()
    assert PROJECT_LINE.format("alpha") in digest and "GENERATED FILES DIFFER" not in digest
    (setting_env.alpha / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")
    assert ("GENERATED FILES DIFFER: the generation record names beta, not alpha; run simplex project "
            "use alpha") in session_digest.generate_digest()


def _generate_alpha(setting_env):
    """alpha gets a manifest with one role and is generated beside beta."""
    from project_relay import generator
    (setting_env.alpha / "roles").mkdir()
    (setting_env.alpha / "roles" / "builder.md").write_text(
        "---\nname: builder\ndescription: Builds.\n---\nBuild.\n", encoding="utf-8")
    (setting_env.alpha / "simplex.yaml").write_text("version: 1\nroles: [roles/builder.md]\n", encoding="utf-8")
    setting_env.resolver._projects_cache = None
    generator.use(setting_env.resolver.get_project("alpha"), lambda: None)
    return generator.BRAIN_ROOT / ".claude" / "agents" / "alpha--builder.md"


def test_another_generated_projects_difference_is_no_line_in_this_session(setting_env):
    """C12a design item 1: alpha and beta side by side, beta's file edited by hand:
    an alpha session opens with no GENERATED FILES DIFFER line; a beta session does."""
    _generate_alpha(setting_env)
    _generate_beta(setting_env).write_text("edited by hand\n", encoding="utf-8")
    setting_env.resolver.set_active_setting("alpha")
    ctx = setting_env.hook("sd-gen-3")["hookSpecificOutput"]["additionalContext"]
    assert PROJECT_LINE.format("alpha") in ctx and "GENERATED FILES DIFFER" not in ctx
    setting_env.resolver.set_active_setting("beta")
    ctx = setting_env.hook("sd-gen-4")["hookSpecificOutput"]["additionalContext"]
    assert ("GENERATED FILES DIFFER: .claude/agents/beta--helper.md was changed since it was generated; "
            "run simplex project use beta again — run simplex project use beta") in ctx


def test_a_project_not_generated_gets_its_own_line_only(setting_env):
    """alpha has a manifest and is not generated, beta differs twice: alpha's line
    says alpha is not generated and counts none of beta's differences."""
    agent = _generate_beta(setting_env)
    agent.unlink()
    (setting_env.beta / "simplex.yaml").write_text("version: 1\nroles: []\n", encoding="utf-8")
    from project_relay import generator
    assert len(generator.check("alpha")) == 3                  # the names line, then beta's two
    (setting_env.alpha / "simplex.yaml").write_text("version: 1\n", encoding="utf-8")
    setting_env.resolver.set_active_setting("alpha")
    digest = session_digest.generate_digest()
    assert ("GENERATED FILES DIFFER: the generation record names beta, not alpha; run simplex project use "
            "alpha — run simplex project use alpha, then start a new session\n") in digest


def test_a_failing_generation_check_is_no_line(setting_env, monkeypatch):
    from project_relay import generator
    setting_env.resolver.set_active_setting("beta")
    monkeypatch.setattr(generator, "check", _raise)
    digest = session_digest.generate_digest()
    assert PROJECT_LINE.format("beta") in digest and "GENERATED FILES DIFFER" not in digest


def _old_brain_parser(content):
    """The brain's systems.md parser as it was before SIMP-D1-121, verbatim."""
    lines = content.split('\n')
    summaries = []
    in_active = False
    current_name = None
    for line in lines:
        if line.strip() == '## Active Systems':
            in_active = True
            continue
        if line.startswith('## ') and in_active:
            break
        if not in_active:
            continue
        if line.startswith('### ') or line.startswith('#### '):
            current_name = line.lstrip('#').strip()
        elif current_name and line.strip() and not line.strip().startswith('*'):
            first_line = line.strip()
            if first_line.startswith('- **Purpose:**'):
                first_line = first_line.replace('- **Purpose:** ', '')
            if len(first_line) > 120:
                first_line = first_line[:117] + '...'
            summaries.append(f"- **{current_name}**: {first_line}")
            current_name = None
    return summaries


def test_brain_systems_output_is_unchanged():
    sample = ("# Systems\n### Outside\nnot read\n## Active Systems\n\n### One\n*italic skipped*\nFirst line.\n"
              "### Bare\n### Purpose\n- **Purpose:** Legacy bullet.\n#### Long\n" + "x" * 150 + "\n"
              "##### Deep\nline under five hashes\n# Top\n### After\n\n## Retired\n### Gone\nno.\n")
    assert session_digest._systems_summaries(sample) == _old_brain_parser(sample)
    assert _old_brain_parser(sample)    # the sample exercises the parser


# ── SIMP-D2-176: the hook text fits Claude Code's 10,000-character limit ─────

REF_SENTINEL = "ANIMAL-SIZED-RULE"


def _big_ref(proj_dir, lines=434):
    """A ref file of about 36,000 characters, every line marked so a leak shows."""
    ref = proj_dir / "CLAUDE.md.ref"
    ref.write_text("\n".join(f"{REF_SENTINEL} {i:03d} " + "r" * 60 for i in range(lines)) + "\n",
                   encoding="utf-8")
    assert len(ref.read_text(encoding="utf-8")) > 34_000
    return ref


def _awaiting_rows(n_rows, total, chars=200):
    rows = [{"id": f"X-{i}", "title": f"t{i} " + "w" * (chars - 20), "priority": "low"}
            for i in range(n_rows)]
    return lambda **kw: {"success": True,
                         "tickets": rows if kw.get("status") == "pending_user_verification" else [],
                         "total": total if kw.get("status") == "pending_user_verification" else 0}


def _decisions(n=5, chars=780):
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    return lambda **kw: {"success": True, "entries": [
        {"content": f"decision {i} " + "d" * chars,
         "created_at": (now - timedelta(days=i)).strftime("%Y-%m-%d %H:%M:%S")} for i in range(n)]}


@pytest.fixture
def animal_sized(monkeypatch, fake_projects, on_branch, isolated_digest):
    """An animal-town-sized session: a 36,000-character ref file, 50 awaiting
    rows of ~200 characters (116 in the DB), 5 long decisions, 40 systems,
    5 commits, a pending memory sweep and a stale ingest."""
    _activate(monkeypatch, fake_projects, on_branch)
    ref = _big_ref(fake_projects["proj_dir"])
    monkeypatch.setattr(session_digest, "_ticket_list", _awaiting_rows(50, 116))
    monkeypatch.setattr(session_digest, "get_recent", _decisions())
    systems = isolated_digest / "database" / "memory" / "systems.md"
    systems.write_text("## Active Systems\n" + "".join(
        f"### System {i}\nDoes thing {i} " + "s" * 100 + ".\n" for i in range(40)), encoding="utf-8")
    monkeypatch.setattr(session_digest, "SYSTEMS_FILE", systems)
    monkeypatch.setattr(session_digest, "_get_recent_git",
                        lambda count=5: ([f"abc{i:04d} commit {i} " + "c" * 180 for i in range(5)], None))
    (isolated_digest / "database" / "memory" / "memory_sweep_state.json").write_text(_json.dumps(
        {"last_run": "2026-10-18T04:30:00+00:00", "last_run_summary": "scanned 9: 2 queued",
         "pending": [{"id": 1}, {"id": 2}]}), encoding="utf-8")
    _ingest_reports(monkeypatch, stale=[{"dir": isolated_digest, "file": "s.jsonl", "behind_seconds": 7200}])
    return ref


def _hook_run(monkeypatch, capsys, sid="d176", source="startup"):
    raw = _json.dumps({"session_id": sid, "hook_event_name": "SessionStart", "source": source}).encode()
    monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
    capsys.readouterr()
    session_digest.main(["--hook"])
    return _json.loads(capsys.readouterr().out)


def _awaiting_kept(lines):
    return sum(1 for ln in lines if ln.startswith("  X-"))


def test_hook_text_is_measured_in_utf16_units():
    assert session_digest.hook_text_len("abc") == 3
    assert session_digest.hook_text_len("é—") == 2     # BMP: one unit each
    assert session_digest.hook_text_len("a\U0001F600b") == 4     # an emoji is a surrogate pair


def test_animal_sized_hook_fits_with_the_read_directive_near_the_top(animal_sized, monkeypatch, capsys):
    from memory import hook_state
    out = _hook_run(monkeypatch, capsys)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    shown = animal_sized.as_posix()
    assert session_digest.hook_text_len(ctx) <= session_digest.HOOK_TEXT_BUDGET
    directive = (f"[ref-file: {shown} — 434 lines, not injected: too large for the "
                 f"10,000-character hook limit] Read the whole file now with the Read tool, before "
                 f"anything else, and follow it for the rest of the session; these are the active "
                 f"project's standing instructions. The protocol gate repeats this demand on every "
                 f"prompt until the read is recorded.")
    assert directive in ctx and ctx.index(directive) + len(directive) < 2000
    assert ctx.index(directive) < ctx.index("## Tickets")
    assert REF_SENTINEL not in ctx and "<project-ref-file" not in ctx and "## Project Ref File" not in ctx
    assert out["systemMessage"].splitlines()[-1] == \
        f"[ref-file: {shown} — 434 lines, too large to inject: the agent must Read it]"
    # what must survive the shrinking
    assert "## Memory Sweep" in ctx and "PENDING RETIRE CANDIDATES: 2" in ctx
    assert "## Environment" in ctx and "INGEST STALE" in ctx
    assert "AWAITING YOUR CONFIRMATION" in ctx
    lines = ctx.rstrip("\n").splitlines()
    assert lines[-1] == session_digest.SHORTENED_LINE
    kept = _awaiting_kept(lines)
    assert kept < 50
    assert (f"  …and {116 - kept} more — run `simplex ticket list --status pending_user_verification "
            f"--limit 0`") in lines
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "d176") == {
        "mode": "read", "path": shown, "lines": 434, "read_at": None}


FILE_PENDING_LINE = "PENDING FILE CANDIDATES: 2 — render the MANDATORY file proposal table (rule 640)"


def _file_sweep_state(root, **state):
    (root / "database" / "file_sweep_state.json").write_text(_json.dumps(state), encoding="utf-8")


def test_the_file_sweep_lines_survive_the_hook_shortening(animal_sized, isolated_digest, monkeypatch, capsys):
    """SIMP-D2-233: on a digest long enough to be shortened, the file sweep's
    lines stay: awaiting rows, decisions, systems and commits give way first."""
    _file_sweep_state(isolated_digest, last_run="2026-11-29T04:30:00+00:00", pending=[{"id": "F1"}, {"id": "F2"}],
                      last_run_error={"at": "2026-11-29", "error": "RuntimeError: git ls-files failed"})
    ctx = _hook_run(monkeypatch, capsys)["hookSpecificOutput"]["additionalContext"]
    lines = ctx.rstrip("\n").splitlines()
    assert lines[-1] == session_digest.SHORTENED_LINE
    assert FILE_PENDING_LINE in lines
    assert "FILE SWEEP FAILED: RuntimeError: git ls-files failed — simplex doctor" in lines
    assert lines.index("## Memory Sweep") < lines.index(FILE_PENDING_LINE) < lines.index("## Environment")


def test_plain_mode_on_the_animal_sized_fixture_is_the_whole_digest(animal_sized, capsys):
    session_digest.main([])
    plain = capsys.readouterr().out
    assert f"{REF_SENTINEL} 433 " in plain and "<project-ref-file" in plain
    assert _awaiting_kept(plain.splitlines()) == 50
    assert "not injected" not in plain and session_digest.SHORTENED_LINE not in plain


def test_a_ref_file_that_fits_leaves_the_hook_output_as_it_was(monkeypatch, fake_projects, on_branch, capsys):
    from memory import hook_state
    _activate(monkeypatch, fake_projects, on_branch)
    (fake_projects["proj_dir"] / "CLAUDE.md.ref").write_text("# Alpha rules\nline two\n", encoding="utf-8")
    text, marker = session_digest.render()
    out = _hook_run(monkeypatch, capsys, sid="d176-small")
    body = lambda s: s.split("\n", 1)[1]  # noqa: E731 (minus the clock)
    assert body(out["hookSpecificOutput"]["additionalContext"]) == body(text)
    assert out["systemMessage"].splitlines()[-1] == marker and marker.endswith("injected — 2 lines]")
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "d176-small") == {"mode": "inline"}


def test_a_large_ref_with_a_small_digest_is_read_mode_without_shortening(monkeypatch, fake_projects,
                                                                         on_branch):
    _activate(monkeypatch, fake_projects, on_branch)
    ref = _big_ref(fake_projects["proj_dir"])
    text, marker, state = session_digest.render_hook()
    assert state == {"mode": "read", "path": ref.as_posix(), "lines": 434, "read_at": None}
    assert REF_SENTINEL not in text and "## Project Ref File" not in text
    assert session_digest.SHORTENED_LINE not in text
    assert "## Tickets\nOpen: 0" in text


def test_the_awaiting_rows_give_way_first(monkeypatch, fake_projects, on_branch):
    """When cutting awaiting rows is enough, the decisions are untouched and the
    more-line counts against the DB total, not against the rows fetched."""
    _activate(monkeypatch, fake_projects, on_branch)
    _big_ref(fake_projects["proj_dir"])
    monkeypatch.setattr(session_digest, "_ticket_list", _awaiting_rows(50, 116))
    monkeypatch.setattr(session_digest, "get_recent", _decisions(chars=300))
    text, _, _ = session_digest.render_hook()
    lines = text.rstrip("\n").splitlines()
    kept = _awaiting_kept(lines)
    assert 0 < kept < 50
    assert f"  …and {116 - kept} more — run `simplex ticket list --status pending_user_verification --limit 0`" in lines
    assert all(f"decision {i} " in text for i in range(5))
    assert lines[-1] == session_digest.SHORTENED_LINE
    # as many rows as fit: one more (~200 characters) would have broken the budget
    assert session_digest.HOOK_TEXT_BUDGET - 200 < session_digest.hook_text_len(text) \
        <= session_digest.HOOK_TEXT_BUDGET


def test_decisions_give_way_from_the_oldest_end(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch)
    _big_ref(fake_projects["proj_dir"])
    monkeypatch.setattr(session_digest, "_ticket_list", _awaiting_rows(50, 50))
    monkeypatch.setattr(session_digest, "get_recent", _decisions(n=5, chars=2000))   # cut to 800 each
    many = [f"abc{i:04d} " + "c" * 1000 for i in range(5)]
    monkeypatch.setattr(session_digest, "_get_recent_git", lambda count=5: (many, None))
    text, _, _ = session_digest.render_hook()
    assert _awaiting_kept(text.splitlines()) == 0 and "  …and 50 more" in text   # every row gone first
    assert "decision 0 " in text and "decision 4 " not in text                  # newest kept
    assert "abc0000" in text                                                    # commits not reached
    assert session_digest.hook_text_len(text) <= session_digest.HOOK_TEXT_BUDGET


def test_last_resort_cuts_whole_lines_and_keeps_the_directive(monkeypatch, fake_projects, on_branch):
    """In-progress rows are not shrunk by steps 1-4; whole lines go from the end."""
    _activate(monkeypatch, fake_projects, on_branch)
    _big_ref(fake_projects["proj_dir"])
    rows = [{"id": f"P-{i}", "title": "busy " + "\U0001F600" * 100, "priority": "low"} for i in range(60)]
    monkeypatch.setattr(session_digest, "_ticket_list",
                        lambda **kw: {"success": True, "total": len(rows),
                                      "tickets": rows if kw.get("status") == "in_progress" else []})
    text, _, state = session_digest.render_hook()
    assert session_digest.hook_text_len(text) <= session_digest.HOOK_TEXT_BUDGET
    assert len(text) < session_digest.HOOK_TEXT_BUDGET - 4000     # each emoji counted as 2 units
    assert "not injected: too large" in text and state["mode"] == "read"
    assert text.rstrip("\n").splitlines()[-1] == session_digest.SHORTENED_LINE
    assert "  P-0 — busy" in text and "  P-59 — busy" not in text


def test_an_oversized_digest_without_a_project_keeps_its_ref_line(monkeypatch, fake_projects, on_branch):
    _activate(monkeypatch, fake_projects, on_branch, branch="develop")
    monkeypatch.setattr(session_digest, "_ticket_list", _awaiting_rows(50, 50, chars=400))
    text, marker, state = session_digest.render_hook()
    assert state == {"mode": "inline"} and marker == "[ref-file: none — branch develop, no active project]"
    assert "No active project on branch `develop`" in text
    assert session_digest.hook_text_len(text) <= session_digest.HOOK_TEXT_BUDGET
    assert text.rstrip("\n").splitlines()[-1] == session_digest.SHORTENED_LINE


def test_every_session_start_rewrites_the_ref_state(animal_sized, monkeypatch, capsys):
    """A compaction drops the earlier read from context, so the read is owed again."""
    from memory import hook_state
    _hook_run(monkeypatch, capsys, sid="d176-c")
    state = hook_state.get_state(hook_state.REF_FILE_HOOK, "d176-c")
    state["read_at"] = "2026-10-20 10:00:00"
    hook_state.set_state(hook_state.REF_FILE_HOOK, "d176-c", state)
    _hook_run(monkeypatch, capsys, sid="d176-c", source="compact")
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "d176-c")["read_at"] is None


def test_a_failed_ref_state_write_is_logged_and_the_digest_unchanged(animal_sized, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setattr(hook_state, "set_state", lambda *a, **kw: False)
    out = _hook_run(monkeypatch, capsys, sid="d176-f")
    assert "not injected: too large" in out["hookSpecificOutput"]["additionalContext"]
    conn = hook_state.get_connection()
    rows = conn.execute("SELECT outcome FROM hook_events WHERE hook = 'session_digest' "
                        "AND check_name = 'ref_state' AND session_id = 'd176-f'").fetchall()
    conn.close()
    assert [r["outcome"] for r in rows] == ["degraded"]


# ── SIMP-L3-010: the venv check reads requirements-dev.txt too ───────────────

def _venv(root, installed, req="", dev=None):
    """A temp repo venv holding `installed` ({name: version}) and the two requirement files."""
    site = root / "venv" / "lib" / "python3.12" / "site-packages"
    site.mkdir(parents=True, exist_ok=True)
    for name, version in installed.items():
        info = site / f"{name.replace('-', '_')}-{version}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n",
                                       encoding="utf-8")
    (root / "requirements.txt").write_text(req, encoding="utf-8")
    if dev is not None:
        (root / "requirements-dev.txt").write_text(dev, encoding="utf-8")


def _fix():
    return session_digest.venv_install_command()


def test_a_missing_dev_tool_is_reported_with_its_file_and_the_install_command(isolated_digest):
    _venv(isolated_digest, {"PyYAML": "6.0.3", "pytest": "8.3.0"},
          req="PyYAML==6.0.3\n", dev="# Dev/test tooling\npytest>=8\n\nruff>=0.5\n")
    assert session_digest._check_venv_drift() == [
        f"DEP MISSING in venv: ruff (requirements-dev.txt); run {_fix()}"]
    assert "-r requirements.txt -r requirements-dev.txt -e ." in _fix()


def test_an_installed_dev_tool_is_not_reported_even_below_its_minimum(isolated_digest):
    """`>=` is checked for presence only: no version parsing (SIMP-L3-010)."""
    _venv(isolated_digest, {"ruff": "0.1.0", "pytest-xdist": "3.6.1"}, dev="ruff>=0.5\npytest_xdist>=3\n")
    assert session_digest._check_venv_drift() == []


def test_a_pin_mismatch_still_names_the_file_it_came_from(isolated_digest):
    _venv(isolated_digest, {"PyYAML": "6.0.1", "ruff": "0.5.0"},
          req="PyYAML==6.0.3\n", dev="ruff==0.6.0\n")
    assert session_digest._check_venv_drift() == [
        "DEP DRIFT: pyyaml installed 6.0.1, requirements.txt pins 6.0.3",
        "DEP DRIFT: ruff installed 0.5.0, requirements-dev.txt pins 0.6.0"]


def test_a_bare_name_and_extras_are_checked_for_presence(isolated_digest):
    _venv(isolated_digest, {"fastembed": "0.8.0"}, req="fastembed\nuvicorn[standard]>=0.30\n")
    assert session_digest._check_venv_drift() == [
        f"DEP MISSING in venv: uvicorn (requirements.txt); run {_fix()}"]


@pytest.mark.parametrize("os_name,python", [("nt", "venv/Scripts/python.exe"), ("posix", "venv/bin/python")])
def test_the_install_command_names_the_venv_python_of_the_os(monkeypatch, os_name, python):
    from types import SimpleNamespace
    monkeypatch.setattr(session_digest, "os", SimpleNamespace(name=os_name))   # not the real os.name: pathlib reads it
    assert session_digest.venv_install_command() == (
        f"{python} -m pip install -r requirements.txt -r requirements-dev.txt -e .")
    assert "\\" not in session_digest.venv_install_command()   # Git Bash drops unquoted backslashes


def test_an_environment_marker_is_not_read_as_a_pin(isolated_digest):
    """`; sys_platform == "win32"` once made `"win32"` the wanted version (review of SIMP-L3-010)."""
    _venv(isolated_digest, {"colorama": "0.4.6"},
          dev='colorama>=0.4; sys_platform == "win32"\nwatchdog ; python_version >= "3.9"\n')
    assert session_digest._check_venv_drift() == [
        f"DEP MISSING in venv: watchdog (requirements-dev.txt); run {_fix()}"]


# ── SIMP-D1-208: the FAST line — fast builds never checked ──────────────────

def test_fast_line_from_a_real_ticket_db(monkeypatch, fake_projects):
    """Present only while a ticket that still carries work has the mark."""
    from tickets import ticket_db
    monkeypatch.setattr(session_digest, "_ticket_list", ticket_db.list_tickets)
    monkeypatch.setattr(session_digest, "_get_active", lambda: {"name": "alpha"})
    ticket_db.create_ticket("task", "Plain", target="alpha")
    lines = session_digest.generate_digest().splitlines()
    assert not any(line.startswith("FAST") for line in lines)              # N = 0: no line

    ids = {s: ticket_db.create_ticket("feature", f"Fast {s}", target="alpha",
                                      fast="3f9c2ab")["id"]
           for s in ("open", "in_progress", "blocked", "pending_user_verification", "wont_fix")}
    for status, tid in ids.items():
        if status != "open":
            assert ticket_db.update_ticket(tid, status=status)["success"] is True
    lines = session_digest.generate_digest().splitlines()
    want = [ids[s] for s in ("open", "in_progress", "blocked", "pending_user_verification")]
    line = f"FAST (unchecked): 4 — {', '.join(want)}"
    assert line in lines                                     # a dropped (wont_fix) build is not
    assert lines.index("## Tickets") < lines.index(line) < lines.index("In progress:")

    for tid in want:
        assert ticket_db.update_ticket(tid, fast_base="none")["success"] is True
    assert not any(x.startswith("FAST") for x in session_digest.generate_digest().splitlines())


def test_fast_line_names_five_and_counts_the_rest(monkeypatch):
    rows = [{"id": f"F-{i}", "title": "t", "priority": "low", "status": "open",
             "fast_base": "3f9c2ab"} for i in range(7)]

    def fake(**kw):
        if kw.get("fast"):
            return {"success": True, "tickets": rows, "total": len(rows)}
        return {"success": True, "tickets": [], "total": 0}
    monkeypatch.setattr(session_digest, "_ticket_list", fake)
    lines = session_digest.generate_digest().splitlines()
    assert "FAST (unchecked): 7 — F-0, F-1, F-2, F-3, F-4, +2 more" in lines


def test_fast_line_failure_never_breaks_the_ticket_section(monkeypatch):
    def fake(**kw):
        if kw.get("fast"):
            raise RuntimeError("db exploded")
        return {"success": True, "tickets": [], "total": 0}
    monkeypatch.setattr(session_digest, "_ticket_list", fake)
    lines = session_digest.generate_digest().splitlines()
    assert "Open: 0" in lines and not any(x.startswith("FAST") for x in lines)


# ── SIMP-D1-217: the session-start greeting, latest tickets with a brief ─────

def _latest_stub(by_status, fail=None):
    """A _ticket_list stub: {status: [ticket dict]}; `fail` names a status whose query fails."""
    def fake(**kw):
        if kw.get("status") == fail:
            return {"success": False, "error": "no such table: tickets"}
        rows = [] if kw.get("ticket_type") else by_status.get(kw.get("status"), [])
        return {"success": True, "total": len(rows), "tickets": rows}
    return fake


def _t(tid, updated, title="T", notes=None, description=None, ticket_type="task"):
    return {"id": tid, "title": title, "priority": "low", "updated_at": updated, "notes": notes,
            "description": description, "ticket_type": ticket_type}


def _rows(section):
    return [ln for ln in section.splitlines() if ln.startswith("  ") and ". " in ln[:6]]


def test_latest_tickets_are_the_five_newest_across_the_four_statuses(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-01 10:00:00"), _t("X-2", "2026-11-07 10:00:00"),
                 _t("X-9", "2026-11-09 10:00:00", ticket_type="consideration")],
        "in_progress": [_t("X-3", "2026-11-08 10:00:00")],
        "blocked": [_t("X-4", "2026-11-05 10:00:00"), _t("X-5", "2026-11-06 10:00:00")],
        "pending_user_verification": [_t("X-6", "2026-11-04 10:00:00")],
        "done": [_t("X-7", "2026-11-09 11:00:00")],
        "merged": [_t("X-8", "2026-11-09 12:00:00")]}))
    latest = session_digest._get_latest_tickets()
    assert latest["error"] is None and latest["waiting"] == 1
    assert [t["id"] for t in latest["tickets"]] == ["X-3", "X-2", "X-5", "X-4", "X-6"]
    lines = session_digest._latest_lines(latest, "simplex_mind")
    assert lines[0] == "Latest tickets (simplex_mind):"
    assert lines[1:6] == ["  1. X-3 · in progress · T", "  2. X-2 · open · T", "  3. X-5 · blocked · T",
                          "  4. X-4 · blocked · T", "  5. X-6 · waiting on you · T"]


def test_latest_ties_go_to_the_higher_id_and_the_title_is_cut_at_70(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-01 10:00:00", title="word " * 30),
                 _t("X-2", "2026-11-01 10:00:00")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert lines[1] == "  1. X-2 · open · T"
    title = lines[2].split(" · open · ", 1)[1]
    assert title.endswith("…") and len(title) <= 70 and title.startswith("word word")


def test_latest_brief_is_the_newest_note_with_hand_over_kept_and_cut_at_110(monkeypatch):
    notes = (f"[{_stamp(2)}] An old note.\n\n"
             f"[{_stamp(1)}] HAND-OVER: piece 1 done.\nNext:   piece 2.")
    long_notes = f"[{_stamp(1)}] " + "word " * 60
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-03 10:00:00", notes=notes),
                 _t("X-2", "2026-11-02 10:00:00", notes=long_notes),
                 _t("X-3", "2026-11-01 10:00:00", description="\nFirst line here.\nSecond line.")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert lines[2] == "     HAND-OVER: piece 1 done. Next: piece 2."
    brief = lines[4].strip()
    assert brief.endswith("…") and len(brief) <= 110 and brief.startswith("word word")
    assert lines[6] == "     First line here."


def test_latest_row_without_notes_or_description_has_no_brief_line(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-02 10:00:00"), _t("X-2", "2026-11-01 10:00:00", description="D")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert lines == ["Latest tickets (p):", "  1. X-1 · open · T", "  2. X-2 · open · T", "     D"]


def test_waiting_line_only_when_tickets_wait_on_the_user(monkeypatch):
    parked = [_t(f"X-{i}", "2026-11-01 10:00:00") for i in range(12)]
    monkeypatch.setattr(session_digest, "_ticket_list",
                        _latest_stub({"pending_user_verification": parked}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert len(_rows("\n".join(lines))) == 5
    assert lines[-1] == ("Waiting on you: 12 to confirm — "
                         "simplex ticket list --status pending_user_verification")
    monkeypatch.setattr(session_digest, "_ticket_list",
                        _latest_stub({"open": [_t("X-1", "2026-11-01 10:00:00")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert not any(ln.startswith("Waiting on you") for ln in lines)


def test_no_active_tickets_is_none_open_and_a_broken_list_is_one_error_line(monkeypatch):
    assert session_digest._latest_lines(session_digest._get_latest_tickets(), "p") == \
        ["Latest tickets (p): none open."]
    monkeypatch.setattr(session_digest, "_ticket_list",
                        _latest_stub({"open": [_t("X-1", "2026-11-01 10:00:00")]}, fail="blocked"))
    latest = session_digest._get_latest_tickets()
    assert latest["tickets"] == [] and latest["error"]
    assert session_digest._latest_lines(latest, "p") == [
        "Latest tickets (p): unavailable — no such table: tickets (run simplex doctor)"]
    monkeypatch.setattr(session_digest, "_ticket_list", _raise)
    latest = session_digest._get_latest_tickets()
    assert latest["tickets"] == [] and "db exploded" in latest["error"]
    out = session_digest.generate_digest()
    assert "## Latest tickets (simplex_mind)\nunavailable — RuntimeError: db exploded (run simplex doctor)\n" in out


def test_digest_has_latest_tickets_before_tickets_without_the_resume_line(monkeypatch):
    noted = f"[{_stamp(0.1)}] HAND-OVER: piece 1 done."
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "in_progress": [_t("X-3", "2026-11-08 10:00:00", notes=noted)],
        "pending_user_verification": [_t("X-6", "2026-11-04 10:00:00")]}))
    out = session_digest.generate_digest()
    assert out.index("## Latest tickets (simplex_mind)") < out.index("## Tickets")
    section = out.split("## Latest tickets (simplex_mind)\n", 1)[1].split("\n\n", 1)[0]
    assert section.splitlines() == [
        "  1. X-3 · in progress · T", "     HAND-OVER: piece 1 done.",
        "  2. X-6 · waiting on you · T",
        "Waiting on you: 1 to confirm — simplex ticket list --status pending_user_verification"]
    assert out.count("RESUME:") == 1 and "RESUME:" not in section
    assert "## Latest tickets (simplex_mind)\nnone open.\n" in _empty_digest(monkeypatch)


def _empty_digest(monkeypatch):
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({}))
    return session_digest.generate_digest()


def test_latest_tickets_name_the_active_project(monkeypatch, fake_projects):
    from tickets import ticket_db
    monkeypatch.setattr(session_digest, "_ticket_list", ticket_db.list_tickets)
    monkeypatch.setattr(session_digest, "_get_active", lambda: {"name": "alpha"})
    a = ticket_db.create_ticket("task", "Rebuild the gate", target="alpha", description="Why it is.")["id"]
    ticket_db.append_note(a, "Review dispatched.")
    out = session_digest.generate_digest()
    section = out.split("## Latest tickets (alpha)\n", 1)[1].split("\n\n", 1)[0]
    assert section.splitlines() == [f"  1. {a} · open · Rebuild the gate", "     Review dispatched."]


def test_hook_greeting_leads_the_system_message_and_the_marker_is_last(monkeypatch, fake_projects,
                                                                       on_branch, capsys):
    _activate(monkeypatch, fake_projects, on_branch)
    (fake_projects["proj_dir"] / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    fresh = _stamp(0.1)
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "in_progress": [_t("X-3", "2026-11-08 10:00:00", notes=f"[{fresh}] HAND-OVER: " + "w " * 200)],
        "pending_user_verification": [_t("X-6", "2026-11-04 10:00:00")]}))
    calls = []
    real = session_digest._get_latest_tickets
    monkeypatch.setattr(session_digest, "_get_latest_tickets", lambda: calls.append(1) or real())
    out = _hook_run(monkeypatch, capsys, sid="d217")
    _, marker = session_digest.ref_section()
    lines = out["systemMessage"].splitlines()
    assert lines[0] == "Latest tickets (alpha):" and lines[1] == "  1. X-3 · in progress · T"
    assert lines[4] == "Waiting on you: 1 to confirm — simplex ticket list --status pending_user_verification"
    assert lines[5].startswith("RESUME: X-3 (T)") and lines[5].endswith("…") and len(lines[5]) <= 200
    assert lines[-1] == marker and len(lines) == 7
    assert calls == [1]                                     # one ticket read per hook run
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "## Latest tickets (alpha)" in ctx and session_digest.hook_text_len(ctx) <= session_digest.HOOK_TEXT_BUDGET


def test_greeting_cap_drops_rows_then_the_resume_line_and_keeps_the_marker(monkeypatch):
    long = "x" * 600
    data = {"latest": {"tickets": [{"id": f"X-{i}", "status": "open", "title": "T", "brief": long}
                                   for i in range(5)], "waiting": 0, "error": None},
            "latest_label": "p", "resume": "RESUME: X-0 (T), noted 2026-11-09 10:00 UTC: " + "r" * 300}
    marker = "[ref-file: none — branch develop, no active project]"
    text = session_digest._greeting(data, marker)
    lines = text.splitlines()
    assert len(text) <= session_digest.GREETING_MAX_CHARS and lines[-1] == marker
    assert len(_rows(text)) == 2 and lines[-2].startswith("RESUME:")      # rows go first, from the end
    assert lines[1].startswith("  1. X-0 ") and lines[3].startswith("  2. X-1 ")
    data["latest"]["tickets"] = [dict(t, brief="y" * 1990) for t in data["latest"]["tickets"]]
    text = session_digest._greeting(data, marker)
    assert len(text) <= session_digest.GREETING_MAX_CHARS and text.splitlines()[-1] == marker
    assert len(_rows(text)) == 0 and text.splitlines()[-2].startswith("RESUME:")
    big = "[ref-file: " + "m" * 1800 + "]"                                  # no room left for the resume
    data["latest"]["tickets"] = [dict(t, brief="") for t in data["latest"]["tickets"]]
    text = session_digest._greeting(data, big)
    assert len(text) <= session_digest.GREETING_MAX_CHARS and text.splitlines()[-1] == big
    assert "RESUME:" not in text and len(_rows(text)) == 5                 # rows back once it is cut
    huge = "[ref-file: " + "m" * 2100 + "]"
    assert session_digest._greeting(data, huge) == huge                   # the marker always stays


def test_a_failing_greeting_leaves_the_marker(monkeypatch, fake_projects, on_branch, capsys):
    _activate(monkeypatch, fake_projects, on_branch)
    (fake_projects["proj_dir"] / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    monkeypatch.setattr(session_digest, "_greeting", _raise)
    out = _hook_run(monkeypatch, capsys, sid="d217-f")
    assert out["systemMessage"] == session_digest.ref_section()[1]


def test_latest_brief_skips_notes_a_tool_wrote_by_itself(monkeypatch):
    notes = (f"[{_stamp(3)}] An old human note.\n\n"
             f"[{_stamp(2)}] Dispatched implementer-m (agent abc), scratch .work/X-1/.\n\n"
             f"[{_stamp(1)}] Memory entry (decision): a ruling.\n\n"
             f"[{_stamp(0.5)}] Fast build: unchecked since 5cf7407\n\n"
             f"[{_stamp(0.4)}] MERGED IN X-9 as finding F2 [open] — \"t\".")
    only_auto = (f"[{_stamp(2)}] Re-typed bug -> task\n\n"
                 f"[{_stamp(1)}] UN-MERGED X-4 (was finding F1, now open)")
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-03 10:00:00", notes=notes),
                 _t("X-2", "2026-11-02 10:00:00", notes=only_auto, description="What it is.")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert lines[2] == "     Dispatched implementer-m (agent abc), scratch .work/X-1/."   # people write those
    assert lines[4] == "     What it is."


def test_latest_brief_without_the_prefix_list_skips_nothing(monkeypatch):
    monkeypatch.setattr(session_digest, "AUTO_NOTE_PREFIXES", ())     # the import failed
    monkeypatch.setattr(session_digest, "_ticket_list", _latest_stub({
        "open": [_t("X-1", "2026-11-03 10:00:00", notes=f"[{_stamp(1)}] Memory entry (event): x")]}))
    lines = session_digest._latest_lines(session_digest._get_latest_tickets(), "p")
    assert lines[2] == "     Memory entry (event): x"


def test_every_note_the_ticket_tools_write_by_themselves_has_a_listed_prefix(fake_projects):
    """The prefix list is the writers' own text: a new automatic note must join it."""
    from pathlib import Path
    from tickets import ticket_db
    prefixes = ticket_db.AUTO_NOTE_PREFIXES
    assert session_digest.AUTO_NOTE_PREFIXES == prefixes
    fast = ticket_db.create_ticket("feature", "Fast idea", target="alpha", fast="5cf7407")["id"]
    assert ticket_db.update_ticket(fast, target="alpha", fast_base="none")["success"] is True
    bug = ticket_db.create_ticket("bug", "Reported", target="alpha", origin="user_report")["id"]
    assert ticket_db.update_ticket(bug, target="alpha", ticket_type="task",
                                   user_confirmed="yes make it a task")["success"] is True
    closed = ticket_db.create_ticket("bug", "Closed", target="alpha", origin="user_report")["id"]
    assert ticket_db.update_ticket(closed, target="alpha", status="done",
                                   user_confirmed="it works")["success"] is True
    parent = ticket_db.create_ticket("task", "Parent", target="alpha")["id"]
    child = ticket_db.create_ticket("task", "Child", target="alpha")["id"]
    assert ticket_db.merge_ticket(child, parent, target="alpha")["success"] is True
    assert ticket_db.unmerge_ticket(child, target="alpha")["success"] is True
    written = []
    for tid in (fast, bug, closed, parent, child):
        written += [text for _, text in session_digest._NOTE_RE.findall(
            ticket_db.get_ticket(tid, target="alpha")["ticket"]["notes"] or "")]
    assert len(written) >= 9
    assert [w for w in written if not w.startswith(prefixes)] == []
    for start in ("Fast build", "Fast mark cleared", "Re-typed", "RE-TYPE CONFIRMED", "CLOSURE CONFIRMED",
                  "MERGED into", "MERGED IN", "UN-MERGED"):
        assert any(w.startswith(start) for w in written), start
    # memory_write.py's --ticket notes (they need a memory store to run, so their text is read)
    source = (Path(session_digest.__file__).parent / "memory_write.py").read_text(encoding="utf-8")
    assert 'f"Memory entry ({args.type})"' in source and "Memory entry (" in prefixes
    assert 'f"Memory already on file as {dup}"' in source and "Memory already on file as " in prefixes


def test_greeting_with_every_row_dropped_points_at_the_digest():
    data = {"latest": {"tickets": [{"id": "X-1", "status": "open", "title": "T", "brief": "b" * 100}],
                       "waiting": 0, "error": None}, "latest_label": "p", "resume": ""}
    marker = "[ref-file: " + "m" * 1880 + "]"
    lines = session_digest._greeting(data, marker).splitlines()
    assert lines == ["Latest tickets (p): see the digest.", marker]


# ── SIMP-D2-211: one trace row per SessionStart (source, CLAUDE_PID, the stamp) ─

def _trace_rows(sid):
    from memory import hook_state
    conn = hook_state.get_connection()
    try:
        return [(r["outcome"], r["reason"]) for r in conn.execute(
            "SELECT outcome, reason FROM hook_events WHERE hook = 'session_digest' "
            "AND check_name = 'session_start' AND session_id = ? ORDER BY id", (sid,))]
    finally:
        conn.close()


def test_trace_row_records_the_source_the_pid_and_a_new_stamp(setting_env, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_PID", "4321")
    _hook_run(monkeypatch, capsys, sid="tr-1", source="clear")
    # piece 2: a clear with a process key and no record of the process yet takes the setting
    assert _trace_rows("tr-1") == [("recorded", "source=clear pid=4321 project=none why=no-record")]


def test_trace_row_names_the_project_the_setting_stamped(setting_env, monkeypatch, capsys):
    setting_env.resolver.set_active_setting("beta")
    _hook_run(monkeypatch, capsys, sid="tr-2", source="startup")
    assert _stamp_state("tr-2")["project"] == "beta"
    assert _trace_rows("tr-2") == [("recorded", "source=startup pid=missing project=beta why=setting")]


def test_trace_row_says_missing_when_claude_pid_is_not_set(setting_env, monkeypatch, capsys):
    # No delenv here: conftest drops the CLAUDE_PID Claude Code sets, so a run inside a
    # session gives what CI gives.
    _hook_run(monkeypatch, capsys, sid="tr-3", source="startup")
    assert _trace_rows("tr-3") == [("recorded", "source=startup pid=missing project=none why=setting")]


def test_trace_row_says_unknown_for_a_payload_without_a_source(setting_env):
    setting_env.hook("tr-4")                     # its payload carries no source key
    assert _trace_rows("tr-4") == [("recorded", "source=unknown pid=missing project=none why=setting")]


@pytest.mark.parametrize("source", ["Clear; DROP", "c" * 21])
def test_trace_row_says_unknown_for_a_source_that_is_not_a_plain_word(setting_env, monkeypatch, capsys,
                                                                       source):
    _hook_run(monkeypatch, capsys, sid="tr-5", source=source)
    assert _trace_rows("tr-5") == [("recorded", "source=unknown pid=missing project=none why=setting")]


def test_a_second_session_start_with_the_same_id_keeps_the_first_stamp(setting_env, monkeypatch, capsys):
    setting_env.resolver.set_active_setting("beta")
    _hook_run(monkeypatch, capsys, sid="tr-6", source="startup")
    setting_env.resolver.set_active_setting("alpha")     # changed after the session started
    _hook_run(monkeypatch, capsys, sid="tr-6", source="compact")
    assert _trace_rows("tr-6") == [
        ("recorded", "source=startup pid=missing project=beta why=setting"),
        ("recorded", "source=compact pid=missing project=beta why=kept")]


def test_the_trace_never_changes_the_printed_hook_output(setting_env, monkeypatch, capsys):
    from memory import hook_state

    class _Frozen(session_digest.datetime):          # the title's clock, so whole outputs compare
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 16, 9, 0, tzinfo=tz)

    monkeypatch.setattr(session_digest, "datetime", _Frozen)
    monkeypatch.setenv("CLAUDE_PID", "4321")
    with_pid = _hook_run(monkeypatch, capsys, sid="tr-7a", source="clear")
    monkeypatch.delenv("CLAUDE_PID")
    without_pid = _hook_run(monkeypatch, capsys, sid="tr-7b", source="clear")
    real, hits = hook_state.log_event, []

    def broken(hook, session_id=None, check_name=None, *args, **kwargs):
        if check_name == "session_start":
            hits.append(session_id)
            raise RuntimeError("hooks.db is gone")
        return real(hook, session_id, check_name, *args, **kwargs)

    monkeypatch.setattr(hook_state, "log_event", broken)
    no_row = _hook_run(monkeypatch, capsys, sid="tr-7c", source="clear")
    assert hits == ["tr-7c"]
    assert _trace_rows("tr-7a") and _trace_rows("tr-7b") and _trace_rows("tr-7c") == []
    assert with_pid == without_pid == no_row


# ── SIMP-D2-211 piece 2: a tab (one Claude Code process) keeps its project across /clear ─

def _tab_run(setting_env, monkeypatch, capsys, pid, sid, source):
    """One SessionStart in the tab whose Claude Code process id is `pid`: the
    printed JSON, the export written (b"" when none) and the trace row's why."""
    monkeypatch.setenv("CLAUDE_PID", pid)
    if setting_env.env_file.exists():
        setting_env.env_file.unlink()
    out = _hook_run(monkeypatch, capsys, sid=sid, source=source)
    export = setting_env.env_file.read_bytes() if setting_env.env_file.exists() else b""
    reason = _trace_rows(sid)[-1][1]
    return out, export, reason.rsplit("why=", 1)[1]


def _ctx_of(out):
    return out["hookSpecificOutput"]["additionalContext"]


def _ref_marker(out):
    """The ref-file marker: always the last line of the hook's systemMessage (SIMP-D1-217)."""
    return out["systemMessage"].splitlines()[-1]


def test_two_tabs_each_keep_their_project_across_clear(setting_env, monkeypatch, capsys):
    """The reported failure: a switch made for tab B moved tab A at A's next
    /clear. Tab A (pid 111) and tab B (pid 222) start on alpha; the setting
    becomes beta and B's record gets a waiting switch to beta. A clears: still
    alpha. B clears: beta, and the waiting switch is gone."""
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    _tab_run(setting_env, monkeypatch, capsys, "111", "tab-a1", "startup")
    _tab_run(setting_env, monkeypatch, capsys, "222", "tab-b1", "startup")
    setting_env.resolver.set_active_setting("beta")
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "tab-a2", "clear")
    assert _stamp_state("tab-a2")["project"] == "alpha"
    assert PROJECT_LINE.format("alpha") in _ctx_of(out)
    assert export == b"export SIMPLEX_PROJECT=alpha\n"
    assert why == "inherited"
    assert _ref_marker(out) == f"[ref-file: {(setting_env.alpha / 'CLAUDE.md.ref').as_posix()} injected — 1 lines]"
    assert hook_state.set_process_pending("222", "beta")
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "222", "tab-b2", "clear")
    assert _stamp_state("tab-b2")["project"] == "beta"
    assert PROJECT_LINE.format("beta") in _ctx_of(out)
    assert export == b"export SIMPLEX_PROJECT=beta\n"
    assert why == "pending"
    assert _ref_marker(out) == f"[ref-file: {(setting_env.beta / 'CLAUDE.md.ref').as_posix()} injected — 1 lines]"
    assert hook_state.read_process_record("222") == ("ok", {"current": "beta"})
    assert hook_state.read_process_record("111") == ("ok", {"current": "alpha"})


def _process_rows():
    from memory import hook_state
    conn = hook_state.get_connection()
    try:
        return [r["session_id"] for r in conn.execute(
            "SELECT session_id FROM hook_session_state WHERE hook = 'process'")]
    finally:
        conn.close()


def test_a_tab_with_no_project_stays_without_one_after_clear(setting_env, monkeypatch, capsys):
    """No setting at startup; the setting becomes beta elsewhere; the clear
    stamps no project, shows no Project line, exports nothing, and the
    resolver pinned to the new session answers the branch, not beta."""
    from memory import hook_state
    _tab_run(setting_env, monkeypatch, capsys, "111", "np-1", "startup")
    setting_env.resolver.set_active_setting("beta")
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "np-2", "clear")
    assert "project" not in _stamp_state("np-2")
    assert "Project: `" not in _ctx_of(out)
    assert (setting_env.beta / "CLAUDE.md.ref").as_posix() not in out["systemMessage"]
    assert export == b""
    assert why == "inherited"
    assert hook_state.read_process_record("111") == ("ok", {"current": ""})
    setting_env.resolver.use_session("np-2")
    assert (setting_env.resolver.get_active_project()["name"], setting_env.resolver.active_source()) == (
        "alpha", "branch")


def test_a_compaction_keeps_the_waiting_switch_for_the_next_clear(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    _tab_run(setting_env, monkeypatch, capsys, "111", "cp-1", "startup")
    setting_env.resolver.set_active_setting("beta")
    assert hook_state.set_process_pending("111", "beta")
    out, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "cp-1", "compact")    # same session
    assert why == "kept" and PROJECT_LINE.format("alpha") in _ctx_of(out)
    assert hook_state.read_process_record("111") == ("ok", {"current": "alpha", "pending": "beta"})
    out, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "cp-2", "compact")    # a new session id
    assert why == "inherited" and _stamp_state("cp-2")["project"] == "alpha"
    assert hook_state.read_process_record("111") == ("ok", {"current": "alpha", "pending": "beta"})
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "cp-3", "clear")
    assert why == "pending" and _stamp_state("cp-3")["project"] == "beta"
    assert export == b"export SIMPLEX_PROJECT=beta\n"
    assert hook_state.read_process_record("111") == ("ok", {"current": "beta"})


def test_a_waiting_switch_to_no_project_is_taken_by_clear(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    _tab_run(setting_env, monkeypatch, capsys, "111", "nx-1", "startup")
    assert hook_state.set_process_pending("111", "")
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "nx-2", "clear")
    assert why == "pending" and "project" not in _stamp_state("nx-2")
    assert "Project: `" not in _ctx_of(out) and export == b""
    assert hook_state.read_process_record("111") == ("ok", {"current": ""})


def test_a_fresh_process_takes_the_setting_whatever_an_old_record_says(setting_env, monkeypatch, capsys):
    from memory import hook_state
    gamma = setting_env.alpha.parent / "proj_gamma"
    gamma.mkdir()
    (gamma / "CLAUDE.md.ref").write_text("rules\n", encoding="utf-8")
    with open(setting_env.yaml, "a", encoding="utf-8") as f:
        f.write(f"  gamma:\n    path: {gamma}\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: GAMM\n")
    setting_env.resolver._projects_cache = None
    assert hook_state.set_process_current("111", "alpha", keep_pending=False)
    assert hook_state.set_process_pending("111", "beta")         # a dead process's record, same pid
    setting_env.resolver.set_active_setting("gamma")
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "fr-1", "startup")
    assert why == "setting" and _stamp_state("fr-1")["project"] == "gamma"
    assert PROJECT_LINE.format("gamma") in _ctx_of(out) and export == b"export SIMPLEX_PROJECT=gamma\n"
    assert hook_state.read_process_record("111") == ("ok", {"current": "gamma"})


def test_a_resumed_session_records_the_project_it_keeps(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    _tab_run(setting_env, monkeypatch, capsys, "333", "rs-1", "startup")
    setting_env.resolver.set_active_setting("beta")
    assert hook_state.set_process_current("111", "beta", keep_pending=False)
    assert hook_state.set_process_pending("111", "beta")          # an earlier process on pid 111
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "rs-1", "resume")
    assert why == "kept" and PROJECT_LINE.format("alpha") in _ctx_of(out)
    assert export == b"export SIMPLEX_PROJECT=alpha\n"
    assert hook_state.read_process_record("111") == ("ok", {"current": "alpha"})


def test_without_claude_pid_everything_is_as_before(setting_env, monkeypatch, capsys):
    setting_env.resolver.set_active_setting("beta")
    _hook_run(monkeypatch, capsys, sid="nk-1", source="clear")
    _hook_run(monkeypatch, capsys, sid="nk-2", source="startup")
    assert _stamp_state("nk-1")["project"] == _stamp_state("nk-2")["project"] == "beta"
    assert _trace_rows("nk-1") == [("recorded", "source=clear pid=missing project=beta why=no-process-key")]
    assert _trace_rows("nk-2") == [("recorded", "source=startup pid=missing project=beta why=setting")]
    assert _process_rows() == []


@pytest.mark.parametrize("own,uses_record", [("other", False), ("s9", True)])
def test_a_foreign_shell_never_reads_or_writes_the_tabs_record(setting_env, monkeypatch, capsys, own,
                                                               uses_record):
    """An agent running the hook by hand from tab 111's shell inherits the
    tab's CLAUDE_PID and its real CLAUDE_CODE_SESSION_ID; its made-up payload
    session s9 must not use the tab's record. A real hook (the variable equal
    to the payload's session) does."""
    from memory import hook_state
    assert hook_state.set_process_current("111", "alpha", keep_pending=False)
    setting_env.resolver.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", own)
    _, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "s9", "clear")
    if uses_record:
        assert why == "inherited" and _stamp_state("s9")["project"] == "alpha"
    else:
        assert why == "no-process-key" and _stamp_state("s9")["project"] == "beta"
        assert hook_state.read_process_record("111") == ("ok", {"current": "alpha"})   # untouched


def test_an_unregistered_or_unreadable_record_takes_the_setting(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("beta")
    assert hook_state.set_process_current("111", "gone", keep_pending=False)
    _, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "ur-1", "clear")
    assert why == "unregistered" and _stamp_state("ur-1")["project"] == "beta"
    conn = hook_state.get_connection()
    conn.execute("UPDATE hook_session_state SET state = '{not json' WHERE session_id = 'pid-111'")
    conn.commit()
    conn.close()
    _, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "ur-2", "clear")
    assert why == "record-unreadable" and _stamp_state("ur-2")["project"] == "beta"
    assert hook_state.read_process_record("111") == ("ok", {"current": "beta"})   # rewritten from the stamp


def test_a_pick_that_cannot_be_confirmed_as_registered_says_unregistered(setting_env, monkeypatch, capsys):
    """F10: when checking the record's pick raises (an unreadable projects.yaml),
    the choice falls back and the trace word says what decided: unregistered,
    not inherited."""
    setting_env.resolver.set_active_setting("beta")
    _tab_run(setting_env, monkeypatch, capsys, "111", "uc-1", "startup")

    def unreadable(name):
        raise OSError("projects.yaml cannot be read")
    monkeypatch.setattr(setting_env.resolver, "is_valid_project_name", unreadable)
    _, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "uc-2", "clear")
    assert why == "unregistered"
    assert "project" not in _stamp_state("uc-2")


def test_a_failed_stamp_read_back_writes_nothing_to_the_record(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("beta")
    real, hits = hook_state.set_state, []

    def no_stamp(hook, session_id, state):
        if hook == hook_state.SESSION_HOOK:
            hits.append(session_id)
            return False                     # the stamp write failed: nothing to read back
        return real(hook, session_id, state)
    monkeypatch.setattr(hook_state, "set_state", no_stamp)
    _tab_run(setting_env, monkeypatch, capsys, "111", "fs-1", "clear")
    assert hits == ["fs-1"] and _stamp_state("fs-1") is None
    assert hook_state.read_process_record("111") == ("none", {})


def test_the_record_never_changes_the_printed_hook_output(setting_env, monkeypatch, capsys):
    from memory import hook_state

    class _Frozen(session_digest.datetime):          # the title's clock, so whole outputs compare
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 16, 9, 0, tzinfo=tz)

    monkeypatch.setattr(session_digest, "datetime", _Frozen)
    setting_env.resolver.set_active_setting("beta")
    monkeypatch.setenv("CLAUDE_PID", "111")
    working = _hook_run(monkeypatch, capsys, sid="bw-1", source="startup")
    assert hook_state.read_process_record("111") == ("ok", {"current": "beta"})
    hits = []

    def broken(*args, **kwargs):
        hits.append(args)
        raise RuntimeError("hooks.db is gone")
    monkeypatch.setattr(hook_state, "set_process_current", broken)
    failing = _hook_run(monkeypatch, capsys, sid="bw-2", source="startup")
    assert len(hits) == 1
    assert working == failing
    conn = hook_state.get_connection()
    rows = conn.execute("SELECT outcome FROM hook_events WHERE hook = 'session_digest' "
                        "AND check_name = 'process_record' AND session_id = 'bw-2'").fetchall()
    conn.close()
    assert [r["outcome"] for r in rows] == ["degraded"]


# ── SIMP-D2-211 piece 3: the switch typed inside a tab, end to end ───────────

def _gate(monkeypatch, tmp_path, capsys, pid, sid):
    """One protocol-gate prompt in the tab whose Claude Code process id is
    `pid`, on temp state (an empty memory.db, empty tickets.db for both
    projects): its printed JSON, or {} when it printed nothing."""
    import sqlite3
    from memory import protocol_gate
    mem_db = tmp_path / "gate-memory.db"
    if not mem_db.exists():
        con = sqlite3.connect(mem_db)
        con.execute("CREATE TABLE memory_entries (created_at TEXT, tags TEXT)")
        con.commit()
        con.close()
    for proj in (tmp_path / "proj_alpha", tmp_path / "proj_beta"):
        db = proj / "database" / "tickets.db"
        if not db.exists():
            db.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE tickets (resolved_at TEXT)")
            con.commit()
            con.close()
    monkeypatch.setattr(protocol_gate, "MEMORY_DB", mem_db)
    monkeypatch.setattr(protocol_gate, "DISTILLER_STATE", tmp_path / "gate-distiller.json")
    monkeypatch.setattr(protocol_gate, "SWEEP_STATE", tmp_path / "gate-sweep.json")
    monkeypatch.setattr(protocol_gate, "FILE_SWEEP_STATE", tmp_path / "gate-file-sweep.json")
    monkeypatch.setattr(protocol_gate, "_REPO_ROOT", tmp_path)
    monkeypatch.setenv("CLAUDE_PID", pid)
    raw = _json.dumps({"session_id": sid, "prompt": "hello there"}).encode()
    monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
    capsys.readouterr()
    assert protocol_gate.main() == 0
    out = capsys.readouterr().out.strip()
    return _json.loads(out) if out else {}


def test_the_reporters_scenario_a_switch_typed_in_one_tab_moves_only_that_tab(setting_env, monkeypatch,
                                                                             capsys, tmp_path):
    """The reported failure, end to end through the real entry points: tabs A
    (pid 111) and B (pid 222) start on alpha; `simplex project use beta` is run
    inside B. B's /clear starts on beta; A's /clear stays on alpha; A never
    hears a drift marker, and B is told it moves at /clear."""
    from project_relay import changeover
    from simplex_cli import cli
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)   # reads the real brain's branches
    setting_env.resolver.set_active_setting("alpha")
    _tab_run(setting_env, monkeypatch, capsys, "111", "rp-a1", "startup")
    _tab_run(setting_env, monkeypatch, capsys, "222", "rp-b1", "startup")
    assert "setting-drift" not in _gate(monkeypatch, tmp_path, capsys, "111", "rp-a1").get("systemMessage", "")
    monkeypatch.setenv("CLAUDE_PID", "222")                    # typed in tab B: ! simplex project use beta
    assert cli._project_use(["beta"]) == 0
    assert ("OK this session's tab: beta after /clear; other open sessions keep their project; new sessions "
            "start on beta") in capsys.readouterr().out
    assert "setting-drift" not in _gate(monkeypatch, tmp_path, capsys, "111", "rp-a1").get("systemMessage", "")
    assert "[setting-drift: this tab moves to beta at /clear]" in _gate(
        monkeypatch, tmp_path, capsys, "222", "rp-b1")["systemMessage"]
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "222", "rp-b2", "clear")
    assert PROJECT_LINE.format("beta") in _ctx_of(out) and why == "pending"
    assert export == b"export SIMPLEX_PROJECT=beta\n"
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "rp-a2", "clear")
    assert PROJECT_LINE.format("alpha") in _ctx_of(out) and why == "inherited"
    assert export == b"export SIMPLEX_PROJECT=alpha\n"
    assert "setting-drift" not in _gate(monkeypatch, tmp_path, capsys, "111", "rp-a2").get("systemMessage", "")
    assert "setting-drift" not in _gate(monkeypatch, tmp_path, capsys, "222", "rp-b2").get("systemMessage", "")


def test_a_switch_typed_in_a_tab_with_no_record_waits_for_clear_through_a_compaction(setting_env, monkeypatch,
                                                                                      capsys):
    """F14: a tab open before records existed, whose first act is `! simplex project
    use beta` (a `!` command fires no prompt hook, so the gate has not seeded it).
    The command seeds the record from the session's stamp first, so a compaction
    with a new session id keeps alpha and only the /clear takes beta."""
    from memory import hook_state
    from project_relay import changeover
    from simplex_cli import cli
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)
    setting_env.resolver.set_active_setting("alpha")
    hook_state.stamp_session_start("ns-1", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "ns-1")
    assert cli._project_use(["beta"]) == 0
    assert hook_state.read_process_record("111") == ("ok", {"current": "alpha", "pending": "beta"})
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")          # a real hook gets its own session's id, or none
    out, _, why = _tab_run(setting_env, monkeypatch, capsys, "111", "ns-2", "compact")
    assert why == "inherited" and _stamp_state("ns-2")["project"] == "alpha"
    out, export, why = _tab_run(setting_env, monkeypatch, capsys, "111", "ns-3", "clear")
    assert why == "pending" and _stamp_state("ns-3")["project"] == "beta"
    assert export == b"export SIMPLEX_PROJECT=beta\n"


@pytest.mark.parametrize("own", [None, "no-stamp-session"])
def test_a_switch_typed_where_no_stamp_is_known_holds_only_the_switch(setting_env, monkeypatch, capsys, own):
    from memory import hook_state
    from project_relay import changeover
    from simplex_cli import cli
    monkeypatch.setattr(changeover, "refusal", lambda project, repo=None: None)
    hook_state.stamp_session_start("other", "2026-11-16 08:00:00", project="alpha")
    monkeypatch.setenv("CLAUDE_PID", "111")
    if own:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", own)
    assert cli._project_use(["beta"]) == 0
    assert hook_state.read_process_record("111") == ("ok", {"pending": "beta"})


# ── SIMP-D1-260: a Hermes session's stamp comes from its own record ──────────

def _hermes_hook(monkeypatch, capsys, sid, body=None):
    raw = _json.dumps(body or {"session_id": sid, "hook_event_name": "SessionStart", "source": "startup"}).encode()
    monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
    capsys.readouterr()
    session_digest.main(["--hook"])
    return _json.loads(capsys.readouterr().out)


def test_a_new_hermes_session_starts_with_no_project_and_gets_a_record(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-1")
    setting_env.resolver.set_active_setting("beta")          # never read for a Hermes session
    out = _hermes_hook(monkeypatch, capsys, "h-1")
    assert "project" not in _stamp_state("h-1")
    assert hook_state.read_hermes_record("h-1")[1]["project"] == ""
    assert hook_state.read_hermes_record("h-1")[1]["by"] == "start"
    assert _trace_rows("h-1") == [("recorded", "source=startup pid=missing project=none why=hermes-start")]
    assert PROJECT_LINE.format("beta") not in out["hookSpecificOutput"]["additionalContext"]


def test_a_hermes_session_with_a_record_stamps_its_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-2")
    setting_env.resolver.set_active_setting("alpha")
    hook_state.set_hermes_project("h-2", "beta", "inherit")   # piece 3's adapter writes it first
    out = _hermes_hook(monkeypatch, capsys, "h-2")
    assert _stamp_state("h-2")["project"] == "beta"
    assert hook_state.read_hermes_record("h-2")[1]["by"] == "inherit"      # left as it was
    assert _trace_rows("h-2") == [("recorded", "source=startup pid=missing project=beta why=hermes-record")]
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]


def test_a_hermes_child_keeps_its_follow_row_and_stamps_the_parents_project(setting_env, monkeypatch, capsys):
    """No HERMES_SESSION_ID: the child's row marks it Hermes; a child whose parent
    has no record keeps its follow row and stamps no project."""
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    hook_state.set_hermes_project("parent", "beta", "use")
    hook_state.set_hermes_follow("child", "parent")
    _hermes_hook(monkeypatch, capsys, "child")
    assert _stamp_state("child")["project"] == "beta"
    hook_state.set_hermes_follow("orphan", "nobody")
    _hermes_hook(monkeypatch, capsys, "orphan")
    assert "project" not in _stamp_state("orphan")
    assert hook_state.read_hermes_record("orphan")[1]["follow"] == "nobody"
    assert _trace_rows("orphan") == [("recorded", "source=startup pid=missing project=none why=hermes-record")]


def test_the_hermes_payload_shape_marks_a_hermes_session(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("beta")
    body = {"session_id": "h-3", "hook_event_name": "on_session_start", "tool_name": None, "tool_input": None,
            "cwd": "/x", "profile": "default", "extra": {"kanban_task_id": None}}
    _hermes_hook(monkeypatch, capsys, "h-3", body)
    assert "project" not in _stamp_state("h-3")
    assert hook_state.read_hermes_record("h-3")[1]["project"] == ""
    assert _trace_rows("h-3")[-1][1].endswith("why=hermes-start")


def test_an_unreadable_hermes_record_is_left_and_stamps_no_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-4")
    setting_env.resolver.set_active_setting("beta")
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('h-4', 'hermes_project', '[1]')")
    conn.commit()
    conn.close()
    _hermes_hook(monkeypatch, capsys, "h-4")
    assert "project" not in _stamp_state("h-4")
    assert hook_state.get_state("hermes_project", "h-4") == [1]
    assert _trace_rows("h-4")[-1][1].endswith("why=hermes-record-unreadable")


def test_a_claude_code_session_from_a_hermes_terminal_keeps_todays_stamp(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-5")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    setting_env.resolver.set_active_setting("beta")
    _hermes_hook(monkeypatch, capsys, "cc-5")
    assert _stamp_state("cc-5")["project"] == "beta"
    assert hook_state.read_hermes_record("cc-5") == ("none", {})
    assert _trace_rows("cc-5")[-1][1].endswith("why=setting")


@pytest.mark.parametrize("stamped", ["beta", None])
def test_a_resumed_hermes_session_inherits_its_stamps_project(setting_env, monkeypatch, capsys, stamped):
    """Ruling SIMP-M-D1-298: a session stamped before its record existed keeps
    its stamp, and its new record inherits the stamp's project ("" for a stamp
    naming none), by inherit; the resolver then answers with it."""
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-6")
    setting_env.resolver.set_active_setting("alpha")          # never read for a Hermes session
    hook_state.stamp_session_start("h-6", "2026-11-17 08:00:00", project=stamped)
    out = _hermes_hook(monkeypatch, capsys, "h-6")
    assert _stamp_state("h-6").get("project") == stamped
    record = hook_state.read_hermes_record("h-6")[1]
    assert (record["project"], record["by"]) == (stamped or "", "inherit")
    assert _trace_rows("h-6") == [("recorded", f"source=startup pid=missing project={stamped or 'none'} "
                                               f"why=hermes-inherit")]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (PROJECT_LINE.format("beta") in ctx) is (stamped == "beta")
    assert PROJECT_LINE.format("alpha") not in ctx


def test_a_resumed_hermes_session_with_a_record_keeps_it(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-7")
    hook_state.stamp_session_start("h-7", "2026-11-17 08:00:00", project="beta")
    hook_state.set_hermes_project("h-7", "", "clear")         # switched off after the stamp
    _hermes_hook(monkeypatch, capsys, "h-7")
    assert hook_state.read_hermes_record("h-7")[1]["by"] == "clear"
    assert _trace_rows("h-7")[-1][1].endswith("why=kept")


@pytest.mark.parametrize("stamped", [True, False])
def test_a_failed_hermes_record_write_is_traced_as_such(setting_env, monkeypatch, capsys, stamped):
    """Review M1: a record write that fails is never traced as written."""
    from memory import hook_state
    monkeypatch.setenv("HERMES_SESSION_ID", "h-8")
    if stamped:
        hook_state.stamp_session_start("h-8", "2026-11-17 08:00:00", project="beta")
    monkeypatch.setattr(hook_state, "set_hermes_project", lambda *a, **k: False)
    _hermes_hook(monkeypatch, capsys, "h-8")
    assert hook_state.read_hermes_record("h-8") == ("none", {})
    assert _trace_rows("h-8")[-1][1].endswith("why=hermes-record-write-failed")


# ── SIMP-D1-341: an Antigravity session's stamp comes from its own record ────


def test_a_new_agy_session_starts_with_no_project_and_gets_a_record(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-1")
    setting_env.resolver.set_active_setting("beta")          # never read for an Antigravity session
    out = _hermes_hook(monkeypatch, capsys, "a-1")
    assert "project" not in _stamp_state("a-1")
    assert hook_state.read_agy_record("a-1")[1]["project"] == ""
    assert hook_state.read_agy_record("a-1")[1]["by"] == "start"
    assert _trace_rows("a-1") == [("recorded", "source=startup pid=missing project=none why=agy-start agy_anchor=missing")]
    assert PROJECT_LINE.format("beta") not in out["hookSpecificOutput"]["additionalContext"]


def test_an_agy_session_with_a_record_stamps_its_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-2")
    setting_env.resolver.set_active_setting("alpha")
    hook_state.set_agy_project("a-2", "beta", "inherit")
    out = _hermes_hook(monkeypatch, capsys, "a-2")
    assert _stamp_state("a-2")["project"] == "beta"
    assert hook_state.read_agy_record("a-2")[1]["by"] == "inherit"
    assert _trace_rows("a-2") == [("recorded", "source=startup pid=missing project=beta why=agy-record agy_anchor=missing")]
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]


def test_an_agy_subagent_writes_follow_row_and_stamps_parents_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    hook_state.set_agy_project("a-parent", "beta", "use")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-child")
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "a-parent")
    out = _hermes_hook(monkeypatch, capsys, "a-child")
    assert _stamp_state("a-child")["project"] == "beta"
    status, rec = hook_state.read_agy_record("a-child")
    assert status == "ok" and rec["follow"] == "a-parent" and rec["by"] == "child"
    assert _trace_rows("a-child") == [("recorded", "source=startup pid=missing project=beta why=agy-record agy_anchor=subagent")]
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]


def test_an_agy_child_keeps_its_follow_row_and_stamps_the_parents_project(setting_env, monkeypatch, capsys):
    """No ANTIGRAVITY_CONVERSATION_ID: the child's row marks it Antigravity; an orphan child
    whose parent has no record keeps its follow row and stamps no project."""
    from memory import hook_state
    setting_env.resolver.set_active_setting("alpha")
    hook_state.set_agy_project("parent-a", "beta", "use")
    hook_state.set_agy_follow("child-a", "parent-a")
    _hermes_hook(monkeypatch, capsys, "child-a")
    assert _stamp_state("child-a")["project"] == "beta"
    hook_state.set_agy_follow("orphan-a", "nobody-a")
    _hermes_hook(monkeypatch, capsys, "orphan-a")
    assert "project" not in _stamp_state("orphan-a")
    assert hook_state.read_agy_record("orphan-a")[1]["follow"] == "nobody-a"
    assert _trace_rows("orphan-a") == [("recorded", "source=startup pid=missing project=none why=agy-record agy_anchor=subagent")]


def test_an_unreadable_agy_record_is_left_and_stamps_no_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-4")
    setting_env.resolver.set_active_setting("beta")
    hook_state.set_state("other", "x", {})
    conn = hook_state.get_connection()
    conn.execute("INSERT INTO hook_session_state (session_id, hook, state) VALUES ('a-4', 'agy_project', '[1]')")
    conn.commit()
    conn.close()
    _hermes_hook(monkeypatch, capsys, "a-4")
    assert "project" not in _stamp_state("a-4")
    assert hook_state.get_state("agy_project", "a-4") == [1]
    assert _trace_rows("a-4")[-1][1].endswith("why=agy-record-unreadable agy_anchor=missing")


def test_claude_code_and_hermes_precedence_over_agy_session_start(setting_env, monkeypatch, capsys):
    from memory import hook_state
    setting_env.resolver.set_active_setting("beta")

    # Claude Code from an Antigravity terminal keeps setting stamp
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-5")
    monkeypatch.setenv("CLAUDE_PID", "4321")
    _hermes_hook(monkeypatch, capsys, "cc-a5")
    assert _stamp_state("cc-a5")["project"] == "beta"
    assert hook_state.read_agy_record("cc-a5") == ("none", {})
    assert _trace_rows("cc-a5")[-1][1].endswith("why=setting")

    # Hermes from an Antigravity terminal runs the Hermes path, never agy_project
    monkeypatch.delenv("CLAUDE_PID", raising=False)
    monkeypatch.setenv("HERMES_SESSION_ID", "h-a5")
    _hermes_hook(monkeypatch, capsys, "h-a5")
    assert "project" not in _stamp_state("h-a5")
    assert hook_state.read_hermes_record("h-a5")[1]["by"] == "start"
    assert hook_state.read_agy_record("h-a5") == ("none", {})
    assert _trace_rows("h-a5")[-1][1].endswith("why=hermes-start")


@pytest.mark.parametrize("stamped", ["beta", None])
def test_a_resumed_agy_session_inherits_its_stamps_project(setting_env, monkeypatch, capsys, stamped):
    """Option B2 (SIMP-M-D1-425): a pre-existing Antigravity tab stamped before
    agy_project rows existed keeps its stamp and writes an inherit record."""
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-6")
    setting_env.resolver.set_active_setting("alpha")          # never read for an Antigravity session
    hook_state.stamp_session_start("a-6", "2026-11-17 08:00:00", project=stamped)
    out = _hermes_hook(monkeypatch, capsys, "a-6")
    assert _stamp_state("a-6").get("project") == stamped
    record = hook_state.read_agy_record("a-6")[1]
    assert (record["project"], record["by"]) == (stamped or "", "inherit")
    assert _trace_rows("a-6") == [("recorded", f"source=startup pid=missing project={stamped or 'none'} "
                                               f"why=agy-inherit agy_anchor=missing")]
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert (PROJECT_LINE.format("beta") in ctx) is (stamped == "beta")
    assert PROJECT_LINE.format("alpha") not in ctx


def test_a_resumed_agy_session_with_a_record_keeps_it(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-7")
    hook_state.stamp_session_start("a-7", "2026-11-17 08:00:00", project="beta")
    hook_state.set_agy_project("a-7", "", "clear")
    _hermes_hook(monkeypatch, capsys, "a-7")
    assert hook_state.read_agy_record("a-7")[1]["by"] == "clear"
    assert _trace_rows("a-7")[-1][1].endswith("why=kept agy_anchor=missing")


@pytest.mark.parametrize("stamped", [True, False])
def test_a_failed_agy_record_write_is_traced_as_such(setting_env, monkeypatch, capsys, stamped):
    from memory import hook_state
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "a-8")
    if stamped:
        hook_state.stamp_session_start("a-8", "2026-11-17 08:00:00", project="beta")
    monkeypatch.setattr(hook_state, "set_agy_project", lambda *a, **k: False)
    _hermes_hook(monkeypatch, capsys, "a-8")
    assert hook_state.read_agy_record("a-8") == ("none", {})
    assert _trace_rows("a-8")[-1][1].endswith("why=agy-record-write-failed agy_anchor=missing")


# ── SIMP-D1-348: Antigravity tab pointer inheritance & anchor tracing ───────


def test_agy_clear_inherits_registered_project_via_agy_tab(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: (100, "999"))
    setting_env.resolver.set_active_setting("alpha")  # never read for Antigravity

    # Fresh tab starts on no project and records agy_tab -> conv-1
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "conv-1")
    _hermes_hook(monkeypatch, capsys, "conv-1")
    assert "project" not in _stamp_state("conv-1")
    assert hook_state.read_agy_tab("agy-100-999") == ("ok", "conv-1")
    assert _trace_rows("conv-1") == [
        ("recorded", "source=startup pid=missing project=none why=agy-start agy_anchor=agy-100-999")
    ]

    # User switches tab to beta via simplex project use beta
    hook_state.set_agy_project("conv-1", "beta", "use")

    # /clear mints conv-2 in the same agy process -> inherits beta via agy_tab
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "conv-2")
    out = _hermes_hook(monkeypatch, capsys, "conv-2")
    assert _stamp_state("conv-2")["project"] == "beta"
    status, rec = hook_state.read_agy_record("conv-2")
    assert status == "ok" and rec["project"] == "beta" and rec["by"] == "tab"
    assert hook_state.read_agy_tab("agy-100-999") == ("ok", "conv-2")
    assert _trace_rows("conv-2") == [
        ("recorded", "source=startup pid=missing project=beta why=agy-tab agy_anchor=agy-100-999")
    ]
    assert PROJECT_LINE.format("beta") in out["hookSpecificOutput"]["additionalContext"]


def test_agy_clear_after_clear_and_unregistered_project_degrade_to_no_project(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: (101, "888"))

    # Prior root explicitly cleared to ""
    hook_state.set_agy_project("prev-clear", "", "clear")
    hook_state.set_agy_tab("agy-101-888", "prev-clear")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "after-clear")
    _hermes_hook(monkeypatch, capsys, "after-clear")
    assert "project" not in _stamp_state("after-clear")
    assert hook_state.read_agy_record("after-clear")[1]["project"] == ""
    assert hook_state.read_agy_record("after-clear")[1]["by"] == "tab"
    assert hook_state.read_agy_tab("agy-101-888") == ("ok", "after-clear")
    assert _trace_rows("after-clear") == [
        ("recorded", "source=startup pid=missing project=none why=agy-tab agy_anchor=agy-101-888")
    ]

    # Prior root holds an unregistered project name -> degrades to ""
    hook_state.set_agy_project("prev-ghost", "ghost", "use")
    hook_state.set_agy_tab("agy-101-888", "prev-ghost")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "after-ghost")
    _hermes_hook(monkeypatch, capsys, "after-ghost")
    assert "project" not in _stamp_state("after-ghost")
    assert hook_state.read_agy_record("after-ghost")[1]["project"] == ""
    assert hook_state.read_agy_record("after-ghost")[1]["by"] == "tab"
    assert hook_state.read_agy_tab("agy-101-888") == ("ok", "after-ghost")


def test_agy_existing_record_syncs_tab_and_subagent_and_suppressed_do_not_touch_tab(setting_env, monkeypatch, capsys):
    from memory import hook_state
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: (102, "777"))

    # Existing root record syncs agy_tab
    hook_state.set_agy_project("root-existing", "beta", "use")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "root-existing")
    _hermes_hook(monkeypatch, capsys, "root-existing")
    assert hook_state.read_agy_tab("agy-102-777") == ("ok", "root-existing")
    assert _trace_rows("root-existing") == [
        ("recorded", "source=startup pid=missing project=beta why=agy-record agy_anchor=agy-102-777")
    ]

    # Subagent never overwrites agy_tab and traces agy_anchor=subagent
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "sub-1")
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "root-existing")
    _hermes_hook(monkeypatch, capsys, "sub-1")
    assert hook_state.read_agy_tab("agy-102-777") == ("ok", "root-existing")
    assert _trace_rows("sub-1") == [
        ("recorded", "source=startup pid=missing project=beta why=agy-record agy_anchor=subagent")
    ]

    # Suppressed hand-run neither inherits nor overwrites agy_tab and traces agy_anchor=suppressed
    monkeypatch.delenv("ANTIGRAVITY_ROOT_CONVERSATION_ID")
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "hand-run-1")
    monkeypatch.setenv("SIMPLEX_AGY_NO_TAB", "1")
    _hermes_hook(monkeypatch, capsys, "hand-run-1")
    assert "project" not in _stamp_state("hand-run-1")
    assert hook_state.read_agy_tab("agy-102-777") == ("ok", "root-existing")
    assert _trace_rows("hand-run-1") == [
        ("recorded", "source=startup pid=missing project=none why=agy-start agy_anchor=suppressed")
    ]

    # Claude Code and Hermes rows never include agy_anchor=
    monkeypatch.delenv("SIMPLEX_AGY_NO_TAB")
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID")
    _hermes_hook(monkeypatch, capsys, "cc-plain")
    assert "agy_anchor=" not in _trace_rows("cc-plain")[-1][1]
    monkeypatch.setenv("HERMES_SESSION_ID", "h-plain")
    _hermes_hook(monkeypatch, capsys, "h-plain")
    assert "agy_anchor=" not in _trace_rows("h-plain")[-1][1]


def test_hook_cli_help_is_cli_agnostic(capsys):
    with pytest.raises(SystemExit) as exc:
        session_digest.main(["--help"])
    assert exc.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "within the hook-text limit" in out
    assert "Claude Code" not in out


# ── SIMP-D1-326: SessionStart incremental file_index.db refresh ──────────────

def _write_minimal_consistency_yaml(root):
    import yaml

    (root / "docs").mkdir(exist_ok=True)
    cfg = {
        "version": 1,
        "roles": [
            {"name": "docs", "audience": "internal", "patterns": ["docs/**"]},
            {"name": "other", "audience": "internal", "patterns": ["**"]},
        ],
        "rules": [],
        "chains": [],
        "critical_terms": [
            {"tag": "claude", "pattern": "claude", "ignore_case": True, "match_path": True},
        ],
    }
    (root / "docs" / "repo_consistency.yaml").write_text(
        yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8"
    )


def test_session_start_hook_refreshes_file_index_db(isolated_digest, monkeypatch, capsys):
    _write_minimal_consistency_yaml(isolated_digest)
    db_path = isolated_digest / "database" / "file_index.db"
    assert not db_path.exists()

    raw = _json.dumps({"session_id": "s-idx-1", "hook_event_name": "SessionStart", "source": "startup"}).encode()
    monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
    capsys.readouterr()
    session_digest.main(["--hook"])
    envelope = _json.loads(capsys.readouterr().out)
    assert envelope["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert db_path.is_file()


def test_plain_digest_does_not_call_file_index_sync(isolated_digest, monkeypatch, capsys):
    import file_index

    _write_minimal_consistency_yaml(isolated_digest)
    called = []
    monkeypatch.setattr(file_index, "sync_index", lambda *a, **k: called.append((a, k)))
    capsys.readouterr()
    session_digest.main([])
    out = capsys.readouterr().out
    assert "# Session Digest" in out
    assert called == []


def test_session_start_hook_file_index_failure_fails_open_and_logs_degraded(isolated_digest, monkeypatch, capsys):
    import sqlite3
    import file_index
    from memory import hook_state

    _write_minimal_consistency_yaml(isolated_digest)

    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(file_index, "sync_index", boom)
    raw = _json.dumps({"session_id": "s-idx-fail", "hook_event_name": "SessionStart", "source": "startup"}).encode()
    monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
    capsys.readouterr()
    session_digest.main(["--hook"])
    envelope = _json.loads(capsys.readouterr().out)
    assert envelope["hookSpecificOutput"]["hookEventName"] == "SessionStart"

    con = sqlite3.connect(hook_state.DB_PATH)
    try:
        rows = con.execute(
            "SELECT outcome, reason FROM hook_events "
            "WHERE hook = 'session_digest' AND session_id = 's-idx-fail' AND check_name = 'file_index'"
        ).fetchall()
    finally:
        con.close()
    assert len(rows) == 1
    assert rows[0][0] == "degraded"
    assert "RuntimeError: boom" in rows[0][1]


# ── SIMP-D1-348 Piece 2: root-only split refContext (<= 46,080 UTF-8 B) ───────

def test_utf8_byte_len_measures_utf8_bytes():
    assert session_digest.utf8_byte_len("abc") == 3
    assert session_digest.utf8_byte_len("—") == 3          # 1 UTF-16 unit, 3 UTF-8 bytes
    assert session_digest.utf8_byte_len("\U0001F600") == 4  # 2 UTF-16 units, 4 UTF-8 bytes
    assert session_digest.AGY_REF_INLINE_MAX_BYTES == 46_080


def test_split_ref_case_a_inlines_ref_separately_and_never_drops_on_digest_shrink(animal_sized):
    """A 36 KB ref file (over 9,500 chars, under 46,080 UTF-8 B) is emitted in
    ref_context while an oversized digest shrinks independently within HOOK_TEXT_BUDGET."""
    ref_ctx, digest_text, marker, state = session_digest.render_hook_split_ref()
    assert state == {"mode": "inline"}
    assert marker.endswith("injected — 434 lines]")
    assert ref_ctx.startswith("## Project Ref File\n")
    assert f"{REF_SENTINEL} 000 " in ref_ctx and f"{REF_SENTINEL} 433 " in ref_ctx
    assert session_digest.utf8_byte_len(ref_ctx) <= session_digest.AGY_REF_INLINE_MAX_BYTES
    # Ref is not duplicated in digest_text, and digest body shrank independently.
    assert REF_SENTINEL not in digest_text and "## Project Ref File" not in digest_text
    assert session_digest.hook_text_len(digest_text) <= session_digest.HOOK_TEXT_BUDGET
    assert digest_text.rstrip("\n").splitlines()[-1] == session_digest.SHORTENED_LINE


def test_split_ref_case_b_multibyte_utf8_boundary_falls_back_to_read_mode(
    monkeypatch, fake_projects, on_branch
):
    """A ref file under 46,080 chars/UTF-16 units but over 46,080 UTF-8 bytes
    (em-dashes are 3 UTF-8 bytes each) triggers Case B read mode with budget_label."""
    _activate(monkeypatch, fake_projects, on_branch)
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    # 16,000 em-dashes = 16,000 chars / UTF-16 units, 48,000 UTF-8 bytes (> 46,080).
    content = ("—" * 80 + "\n") * 200
    ref.write_text(content, encoding="utf-8")
    assert len(content) < session_digest.AGY_REF_INLINE_MAX_BYTES
    assert session_digest.hook_text_len(content) < session_digest.AGY_REF_INLINE_MAX_BYTES
    assert session_digest.utf8_byte_len(content) > session_digest.AGY_REF_INLINE_MAX_BYTES

    ref_ctx, digest_text, marker, state = session_digest.render_hook_split_ref()
    expected_label = "46,080-byte Antigravity inline limit"
    assert ref_ctx == ""
    assert state == {
        "mode": "read",
        "path": ref.as_posix(),
        "lines": 200,
        "read_at": None,
        "budget_label": expected_label,
    }
    assert marker == f"[ref-file: {ref.as_posix()} — 200 lines, too large to inject: the agent must Read it]"
    assert f"not injected: too large for the {expected_label}" in digest_text
    assert "## Project Ref File" not in digest_text
    assert session_digest.hook_text_len(digest_text) <= session_digest.HOOK_TEXT_BUDGET


def test_split_ref_case_c_no_project_and_missing_ref(monkeypatch, fake_projects, on_branch):
    """No active project and missing ref file both return empty ref_context and
    keep the status section inside digest_text with mode='inline'."""
    _activate(monkeypatch, fake_projects, on_branch, branch="develop")
    ref_ctx, digest_text, marker, state = session_digest.render_hook_split_ref()
    assert ref_ctx == ""
    assert state == {"mode": "inline"}
    assert marker == "[ref-file: none — branch develop, no active project]"
    assert "No active project on branch `develop`" in digest_text

    # Missing ref file on active project
    _activate(monkeypatch, fake_projects, on_branch)
    ref = fake_projects["proj_dir"] / "CLAUDE.md.ref"
    if ref.exists():
        ref.unlink()
    ref_ctx, digest_text, marker, state = session_digest.render_hook_split_ref()
    assert ref_ctx == ""
    assert state == {"mode": "inline"}
    assert marker.startswith("[ref-file MISSING:")
    assert "REF FILE MISSING:" in digest_text


def test_main_agy_inline_ref_flag_and_default_hook_unchanged(
    animal_sized, monkeypatch, fake_projects, capsys
):
    """main(['--hook', '--agy-inline-ref']) emits hookSpecificOutput.refContext
    only in Case A, omits it in Case B/C, and main(['--hook']) stays unchanged
    even when ANTIGRAVITY_CONVERSATION_ID is set in env."""
    from memory import hook_state

    def run_main(sid, argv):
        raw = _json.dumps({"session_id": sid, "hook_event_name": "SessionStart", "source": "startup"}).encode()
        monkeypatch.setattr(_sys, "stdin", _NS(buffer=_io.BytesIO(raw), isatty=lambda: False))
        capsys.readouterr()
        session_digest.main(argv)
        return _json.loads(capsys.readouterr().out)

    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-split-a")
    hook_state.set_agy_project("agy-split-a", "alpha", "use")

    # Case A with --agy-inline-ref: refContext present, mode=inline
    out_a = run_main("agy-split-a", ["--hook", "--agy-inline-ref"])
    hso_a = out_a["hookSpecificOutput"]
    assert "refContext" in hso_a
    assert f"{REF_SENTINEL} 000 " in hso_a["refContext"]
    assert REF_SENTINEL not in hso_a["additionalContext"]
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-split-a") == {"mode": "inline"}

    # Without --agy-inline-ref (even with ANTIGRAVITY_CONVERSATION_ID set):
    # existing 10,000-character Claude Code behavior is unchanged.
    out_default = run_main("agy-split-a", ["--hook"])
    hso_default = out_default["hookSpecificOutput"]
    assert "refContext" not in hso_default
    assert "10,000-character hook limit" in hso_default["additionalContext"]
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-split-a") == {
        "mode": "read",
        "path": animal_sized.as_posix(),
        "lines": 434,
        "read_at": None,
    }

    # Case B with --agy-inline-ref (> 46,080 UTF-8 B): refContext omitted, budget_label stored
    animal_sized.write_text(("—" * 80 + "\n") * 200, encoding="utf-8")
    out_b = run_main("agy-split-a", ["--hook", "--agy-inline-ref"])
    hso_b = out_b["hookSpecificOutput"]
    assert "refContext" not in hso_b
    assert "46,080-byte Antigravity inline limit" in hso_b["additionalContext"]
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-split-a")["budget_label"] == (
        "46,080-byte Antigravity inline limit"
    )

    # Case C with --agy-inline-ref (no project): refContext omitted, mode=inline
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-split-c")
    hook_state.set_agy_project("agy-split-c", "", "start")
    out_c = run_main("agy-split-c", ["--hook", "--agy-inline-ref"])
    assert "refContext" not in out_c["hookSpecificOutput"]
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-split-c") == {"mode": "inline"}
