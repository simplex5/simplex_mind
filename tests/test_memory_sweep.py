"""Weekly memory retire sweep (SIMP-D2-102): deterministic rules propose,
nothing retires without --approve, rejections are remembered per (id, rule),
the cron half records its own failure. Hermetic: temp memory.db (mem_db),
temp state/journal, a dict-backed ticket lookup."""
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from memory import memory_sweep as sweep


@pytest.fixture
def world(mem_db, tmp_path, monkeypatch):
    monkeypatch.setattr(sweep, "STATE_PATH", tmp_path / "memory_sweep_state.json")
    monkeypatch.setattr(sweep, "JOURNAL_PATH", tmp_path / "logs" / "memory_sweep.log")
    tickets = {}
    monkeypatch.setattr(sweep, "ticket_lookup", lambda tid: tickets.get(tid))
    # Every run() calls the real memory tree upkeep (SIMP-D1-147): sealed off
    # whatever TREE_BUILD_READY says. The build switch is pinned off, a backup
    # is recorded instead of copying the live databases, no embedding model
    # loads; the upkeep's draft and state file sit beside the temp memory.db.
    import backup_db
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(memory_tree, "TREE_BUILD_READY", False)
    backups = []
    monkeypatch.setattr(backup_db, "backup_all", lambda dest=None, echo=False: backups.append("backup")
                        or tmp_path / "backups" / "stamp")
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    # Every real run() also chains the file sweep (SIMP-D2-233): pointed at the
    # temp folder and stubbed, so no test scans this checkout or writes its state.
    import file_sweep
    monkeypatch.setattr(sweep, "FILE_SWEEP_ROOT", tmp_path)
    file_runs, real_file_run = [], file_sweep.run
    monkeypatch.setattr(file_sweep, "run", lambda repo_root=None: file_runs.append(repo_root) or {
        "ok": True, "summary": "scanned: 0 candidate(s), 0 queued, 0 dropped, 0 pending", "error": None})
    return type("W", (), {"db": mem_db, "tickets": tickets, "tmp": tmp_path, "backups": backups,
                          "file_runs": file_runs, "real_file_run": real_file_run})


def _add(db, content, entry_type="event", **kw):
    kw.setdefault("scope", "simplex_mind")
    res = db.add_entry(content, entry_type=entry_type, **kw)
    assert res.get("success"), res
    return res["entry"]["id"]


def _mine(state=None, now=None):
    queued, _ = sweep.mine_candidates(state or {"pending": [], "rejected": []}, now=now)
    return {c["id"]: c for c in queued}


# ── rule: closed-ticket ─────────────────────────────────────────────────────

def test_closed_ticket_fires_only_when_pending_and_every_ticket_closed(world):
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    world.tickets["ZZ-T9-002"] = ("open", "2026-08-01")
    hit = _add(world.db, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    open_ticket = _add(world.db, "Merge pending for the gadget batch (ZZ-T9-002), awaiting the review round")
    no_wording = _add(world.db, "SHIPPED the widget batch on 2026-08-01 (ZZ-T9-001), verified in review")
    unresolvable = _add(world.db, "Merge pending for the sprocket batch (QQ-T9-009), awaiting the review round")
    tagged = _add(world.db, "Deploy is still pending until the user confirms the checklist",
                  tags=["ZZ-T9-001"])
    got = _mine()
    assert got[hit]["rule"] == "closed-ticket"
    assert "ZZ-T9-001 (done 2026-08-01)" in got[hit]["reason"]
    assert got[tagged]["rule"] == "closed-ticket"          # id from the tags JSON
    assert open_ticket not in got and no_wording not in got and unresolvable not in got


def test_closed_ticket_ignores_insights_and_matches_whole_words(world):
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    insight = _add(world.db, "LESSON: pushes that get classifier-blocked need a pending review (ZZ-T9-001)",
                   entry_type="insight")
    underscore = _add(world.db, "Rule: pending_user_verification is the parking status for ZZ-T9-001 fixes",
                      entry_type="decision")
    task = _add(world.db, "Write the follow-up for ZZ-T9-001", entry_type="task")
    got = _mine()
    assert insight not in got and underscore not in got
    assert got[task]["rule"] == "closed-ticket"           # tasks read as pending by type


# ── rule: stale-event ───────────────────────────────────────────────────────

def test_stale_event_by_age_and_importance(world):
    old = _add(world.db, "Merged the batch and pushed on the day", importance=7)
    milestone = _add(world.db, "Merged the milestone batch and pushed on the day", importance=9)
    pref = _add(world.db, "User prefers terse replies in review rounds", entry_type="preference")
    fact = _add(world.db, "The repo commits as simplex5 everywhere", entry_type="fact")
    later = datetime.now(timezone.utc) + timedelta(days=sweep.STALE_EVENT_DAYS + 1)
    got = _mine(now=later)
    assert got[old]["rule"] == "stale-event" and "days old" in got[old]["reason"]
    assert milestone not in got and pref not in got and fact not in got
    just_under = datetime.now(timezone.utc) + timedelta(days=sweep.STALE_EVENT_DAYS - 1)
    assert old not in _mine(now=just_under)


# ── rule: duplicate-of ──────────────────────────────────────────────────────

def test_duplicate_proposes_the_older_visible_twin(world):
    base = "the statusline script lives outside the repo in the user claude directory and never gets committed"
    older = _add(world.db, base, entry_type="fact")
    newer = _add(world.db, base + " (re-verified)", entry_type="fact")
    got = _mine()
    assert got[older]["rule"] == "duplicate-of" and f"{newer}" in got[older]["reason"]
    assert newer not in got


def test_duplicate_in_a_narrower_scope_does_not_hide_a_brain_fact(world):
    base = "the statusline script lives outside the repo in the user claude directory and never gets committed"
    older = _add(world.db, base, entry_type="fact", scope="simplex_mind")
    _add(world.db, base + " (re-verified)", entry_type="fact", scope="alpha")
    assert older not in _mine()


def test_duplicate_rule_compares_within_the_scope_plus_you(world):
    """SIMP-D1-180: a newer twin in 'you' covers a project's entry (you is seen from every scope);
    a newer twin in simplex_mind, another project now, does not."""
    base = "the user reads a table of ids before any prose summary and replies by id"
    by_you = _add(world.db, base, entry_type="fact", scope="alpha")
    _add(world.db, base + " (re-verified)", entry_type="fact", scope="you")
    other = "the release checklist cadence is weekly on fridays and the calendar follows it"
    by_brain = _add(world.db, other, entry_type="fact", scope="alpha")
    _add(world.db, other + " (re-verified)", entry_type="fact", scope="simplex_mind")
    got = _mine()
    assert got[by_you]["rule"] == "duplicate-of" and by_brain not in got


# ── queue mechanics ─────────────────────────────────────────────────────────

def test_rejected_pair_and_pending_ids_are_not_requeued(world):
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    a = _add(world.db, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    b = _add(world.db, "Deploy of the gadget service is not yet signed off (ZZ-T9-001)")
    state = {"pending": [{"id": b, "rule": "closed-ticket"}],
             "rejected": [{"id": a, "rule": "closed-ticket"}]}
    assert _mine(state) == {}
    # rejection is per (id, rule): another rule may still propose the same entry
    later = datetime.now(timezone.utc) + timedelta(days=sweep.STALE_EVENT_DAYS + 1)
    assert _mine(state, now=later)[a]["rule"] == "stale-event"


def test_run_queues_and_refresh_drops_entries_retired_by_hand(world, capsys):
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    a = _add(world.db, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    assert sweep.run(dry_run=True) == 0
    assert not sweep.STATE_PATH.exists()                   # dry run writes nothing
    assert sweep.run() == 0
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert [c["id"] for c in state["pending"]] == [a] and state["last_run"]
    assert "1 queued for review" in state["last_run_summary"]
    world.db.retire_entry(a, "by hand")
    assert sweep.run() == 0
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == []
    assert "DROPPED 1" in capsys.readouterr().out


def test_queue_is_capped(world, monkeypatch):
    monkeypatch.setattr(sweep, "MAX_PENDING", 2)
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    for i in range(4):
        _add(world.db, f"Merge pending for batch {i} (ZZ-T9-001), awaiting the review round")
    assert len(_mine()) == 2


# ── resolve ─────────────────────────────────────────────────────────────────

def _queue(world, *contents):
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    ids = [_add(world.db, c) for c in contents]
    assert sweep.run() == 0
    return ids


def test_approve_retires_with_rule_in_reason_and_reject_is_remembered(world, capsys):
    a, b = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                  "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    assert sweep.main(["--approve", str(a), "--reject", str(b)]) == 0
    out = capsys.readouterr().out
    assert f"APPROVE {a}" in out and f"REJECT {b}" in out
    row = world.db.entry_chain(a)["entry"]
    assert row["is_active"] == 0 and "closed-ticket:" in row["context"] and "weekly sweep" in row["context"]
    assert world.db.entry_chain(b)["entry"]["is_active"] == 1
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == []
    assert [c["id"] for c in state["rejected"]] == [b]
    assert state["applied"][0]["retire_result"] == "retired"
    assert sweep.STATE_PATH.parent.joinpath("logs", "memory_sweep.log").read_text(encoding="utf-8").count("\n") >= 3


def _set_old_id(db, eid, old_id):
    con = db.get_connection()
    con.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old_id, eid))
    con.commit()
    con.close()


def test_approve_and_reject_take_a_text_id_or_an_old_integer_id(world, capsys):
    """SIMP-D1-180: a text id in any case, an id from before v7 (471, #471)."""
    a, b, c = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                     "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round",
                     "Merge pending for the sprocket batch (ZZ-T9-001), awaiting the review round")
    _set_old_id(world.db, b, 471)
    _set_old_id(world.db, c, 472)
    assert sweep.main(["--approve", f"#{a.lower()}", "#471", "--reject", "472"]) == 0   # F5: #<text id> too
    out = capsys.readouterr().out
    assert f"APPROVE {a} " in out and f"APPROVE {b} " in out and f"REJECT {c} " in out
    assert not world.db.entry_chain(b)["entry"]["is_active"] and world.db.entry_chain(c)["entry"]["is_active"]
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and [x["id"] for x in state["rejected"]] == [c]
    assert [x["id"] for x in state["applied"]] == [a, b]


def test_a_queue_written_before_v7_is_read_by_its_old_ids(world, capsys):
    """The state file of a sweep run before v7 holds integer ids, pending and
    rejected: they resolve to the stored text ids, a rejection still holds,
    and an old id that no longer resolves leaves the queue as GONE."""
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    a = _add(world.db, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    b = _add(world.db, "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    _set_old_id(world.db, a, 12)
    _set_old_id(world.db, b, 13)
    queued = dict(rule="closed-ticket", reason="cites ZZ-T9-001 (done 2026-08-01); reads as pending",
                  snippet="Merge pending", type="event", importance=5, authored="2026-10-01", scope="simplex_mind")
    sweep.save_state({"pending": [dict(queued, id=12), dict(queued, id=99)],
                      "rejected": [dict(queued, id=13)], "applied": []})
    assert sweep.run() == 0
    out = capsys.readouterr().out
    assert "DROPPED 1 pending candidate(s) already inactive" in out     # 99 resolves to no row
    assert "QUEUE" not in out                                # b's rejection holds, a is already pending
    assert sweep.main(["--approve", "all"]) == 0
    out = capsys.readouterr().out
    assert f"APPROVE {a} " in out and "ERROR" not in out
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and [x["id"] for x in state["applied"]] == [a]
    assert [x["id"] for x in state["rejected"]] == [b]


def test_bad_ids_leave_state_and_db_untouched(world, capsys):
    (a,) = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    before = sweep.STATE_PATH.read_text(encoding="utf-8")
    assert sweep.main(["--approve", str(a), "--reject", str(a)]) == 1
    assert sweep.main(["--approve", "9999"]) == 1
    assert sweep.main(["--approve", "abc"]) == 1
    out = capsys.readouterr().out
    assert "named in both" in out and "not in pending queue" in out and "not an id" in out
    assert sweep.STATE_PATH.read_text(encoding="utf-8") == before
    assert world.db.entry_chain(a)["entry"]["is_active"] == 1


def test_approve_all_reports_hand_retired_id_as_gone_not_fatal(world, capsys):
    """SIMP-D2-106: an id retired by hand between the weekly run and the
    review is dropped from the queue and reported GONE — the batch continues,
    and only the live id lands in applied."""
    a, b = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                  "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    world.db.retire_entry(a, "by hand between sweep and review")
    assert sweep.main(["--approve", "all"]) == 0
    out = capsys.readouterr().out
    assert f"GONE {a}" in out and f"APPROVE {b}" in out and "SKIP" not in out
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and [c["id"] for c in state["applied"]] == [b]


def test_race_between_refresh_and_retire_is_skipped_not_fatal(world, capsys, monkeypatch):
    """The SKIP path stays for the window after refresh: retire_entry refuses
    an inactive row and the batch continues."""
    a, b = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                  "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    real = sweep.memory_db.retire_entry

    def racy(entry_id, reason):
        if entry_id == a:
            real(a, "someone else, mid-batch")
        return real(entry_id, reason)
    monkeypatch.setattr(sweep.memory_db, "retire_entry", racy)
    assert sweep.main(["--approve", "all"]) == 0
    out = capsys.readouterr().out
    assert f"SKIP {a}" in out and f"APPROVE {b}" in out
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and len(state["applied"]) == 2


def test_review_drops_superseded_id_and_saves_state(world, capsys):
    """SIMP-D2-106: the live defect — memory_write --supersedes closed #272
    but --review kept listing it because refresh_pending ran only in run().
    review() now drops it AND persists, so the digest / protocol gate (which
    read the state file directly) stop counting the ghost."""
    a, b = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                  "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    res = world.db.supersede_entry(a, content="Widget batch merged 2026-09-01 (ZZ-T9-001)",
                                   entry_type="event", scope="simplex_mind")
    assert res.get("success"), res
    capsys.readouterr()                                      # discard the queueing run's output
    assert sweep.main(["--review"]) == 0
    out = capsys.readouterr().out
    assert "DROPPED 1 pending candidate(s) already inactive" in out
    assert f"| {b} " in out and f"| {a} " not in out      # SIMP-D2-109: flat table rows
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert [c["id"] for c in state["pending"]] == [b]
    assert sweep.main(["--review"]) == 0
    assert "DROPPED" not in capsys.readouterr().out          # only printed when something moved


def test_reject_of_gone_id_is_not_an_error(world, capsys):
    (a,) = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    world.db.retire_entry(a, "by hand")
    assert sweep.main(["--reject", str(a)]) == 0
    out = capsys.readouterr().out
    assert f"GONE {a}" in out and "ERROR" not in out
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and state["rejected"] == []
    assert sweep.main(["--approve", "9999"]) == 1            # never-queued ids are still errors
    assert "not in pending queue: 9999" in capsys.readouterr().out


def test_review_prints_flat_table(world, capsys):
    """SIMP-D2-109: one flat table, no per-rule headings, footer kept."""
    (a,) = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    capsys.readouterr()
    assert sweep.main(["--review"]) == 0
    out = capsys.readouterr().out
    assert "| id " in out and "| type " in out and "| date " in out and "| rule " in out
    assert "closed-ticket (1):" not in out
    assert f"| {a} " in out and "| closed-ticket |" in out and "restore" in out


def test_review_json_carries_full_content_and_default_rec(world, capsys):
    """SIMP-D2-109: --json hands the session the FULL content (the summary
    column is written from it, never truncated) plus a deterministic default
    rec/why — a decision caught by closed-ticket defaults to keep."""
    long = "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round. " * 4
    world.tickets["ZZ-T9-001"] = ("done", "2026-08-01")
    ev = _add(world.db, long, "event")
    dec = _add(world.db, "DECISION: widget batch merges pending ZZ-T9-001 review, rule kept", "decision")
    assert sweep.main([]) == 0
    capsys.readouterr()
    assert sweep.main(["--review", "--json"]) == 0
    out = capsys.readouterr().out
    assert "Resolve with" not in out
    data = json.loads(out)
    by_id = {c["id"]: c for c in data["pending"]}
    assert by_id[ev]["content"].startswith(long[:150])
    assert len(by_id[ev]["content"]) > len(by_id[ev]["snippet"])
    assert by_id[ev]["default_rec"] == "retire" and by_id[ev]["default_why"]
    assert by_id[dec]["default_rec"] == "keep"
    assert "content_missing" not in by_id[ev]
    with pytest.raises(SystemExit):                          # argparse: --json needs --review
        sweep.main(["--json"])


# ── cron failure is recorded, not silent ────────────────────────────────────

def test_run_on_empty_db_and_failed_run_records_error(world, monkeypatch, capsys):
    assert sweep.main([]) == 0
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and state["last_run"] and state["last_run_error"] is None

    def boom():
        raise RuntimeError("pool exploded")
    monkeypatch.setattr(sweep, "load_pool", boom)
    assert sweep.main([]) == 1
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert "pool exploded" in state["last_run_error"]["error"]


# ── the memory tree upkeep rides the weekly run (SIMP-D1-147, R2) ───────────

def _fake_maintain(monkeypatch, result=None, raises=None):
    from memory import memory_tree_backfill
    calls = []

    def fake(dry_run=False):
        calls.append(dry_run)
        if raises:
            raise raises
        return result or {"success": True, "errors": [], "summary": "filed 2; grew 0 node(s), moved 0 from unsorted"}
    monkeypatch.setattr(memory_tree_backfill, "maintain", fake)
    return calls


def _tree_state():
    from memory import memory_tree_backfill
    path = memory_tree_backfill.tree_state_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def test_run_calls_the_tree_upkeep_and_journals_it(world, monkeypatch, capsys):
    calls = _fake_maintain(monkeypatch)
    stale = _add(world.db, "old event", authored_at="2020-01-01")
    assert sweep.run() == 0
    out = capsys.readouterr().out
    assert calls == [False]
    assert "TREE filed 2; grew 0 node(s), moved 0 from unsorted" in out.splitlines()
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert [c["id"] for c in state["pending"]] == [stale]
    assert "tree_maintain" not in state            # maintain records itself (fix round 1)
    assert "TREE filed 2" in sweep.JOURNAL_PATH.read_text(encoding="utf-8")


def test_an_approval_during_the_upkeep_is_not_overwritten(world, monkeypatch, capsys):
    """Review minor 4: the sweep no longer saves its state after the upkeep, so
    a --approve/--reject made while the upkeep runs survives."""
    from memory import memory_tree_backfill
    stale = _add(world.db, "old event", authored_at="2020-01-01")

    def reject_meanwhile(dry_run=False):
        assert sweep.resolve_many([], [str(stale)]) == 0
        return {"success": True, "errors": [], "summary": "filed 0"}
    monkeypatch.setattr(memory_tree_backfill, "maintain", reject_meanwhile)
    assert sweep.run() == 0
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and [c["id"] for c in state["rejected"]] == [stale]


def test_dry_run_passes_through_and_records_nothing(world, monkeypatch, capsys):
    calls = _fake_maintain(monkeypatch, {"success": True, "errors": [], "summary": "would file 1 (dry run, nothing written)"})
    assert sweep.run(dry_run=True) == 0
    assert calls == [True]
    assert world.file_runs == []                       # the file sweep always writes: never on a dry run
    lines = capsys.readouterr().out.splitlines()
    assert lines[-2:] == ["TREE would file 1 (dry run, nothing written)", "DRY RUN — nothing written."]
    assert not sweep.STATE_PATH.exists() and not sweep.JOURNAL_PATH.exists()


@pytest.mark.parametrize("how", ["raises", "fails"])
def test_a_failed_upkeep_keeps_the_sweeps_exit_code_and_candidates(world, monkeypatch, capsys, how):
    if how == "raises":
        _fake_maintain(monkeypatch, raises=RuntimeError("tree exploded"))
        expected = "TREE upkeep failed: RuntimeError: tree exploded"
    else:
        _fake_maintain(monkeypatch, {"success": False, "errors": ["grow: disk full", "file: locked"],
                                     "summary": "filed 0; 2 error(s): grow: disk full ..."})
        expected = "TREE filed 0; 2 error(s): grow: disk full ..."
    stale = _add(world.db, "old event", authored_at="2020-01-01")
    assert sweep.main([]) == 0
    assert expected in capsys.readouterr().out.splitlines()
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert [c["id"] for c in state["pending"]] == [stale]
    assert state["last_run_error"] is None


def test_the_real_upkeep_waits_on_an_unbuilt_tree_and_records_itself(world, capsys):
    _add(world.db, "a fact", entry_type="fact")
    assert sweep.run() == 0
    assert "TREE not built: 1 active memories; the first build is switched off" in capsys.readouterr().out
    upkeep = _tree_state()["tree_maintain"]
    assert upkeep["error"] is None and upkeep["summary"].startswith("not built: 1 active memories")
    assert datetime.fromisoformat(upkeep["at"].replace("Z", "+00:00")).tzinfo is not None


def test_a_build_through_the_sweep_stays_in_the_temp_folder(world, monkeypatch, capsys):
    """Review I3: with the build switch on, a sweep run builds beside the temp
    memory.db and backs up through the stub; nothing reaches database/."""
    from conftest import REPO_ROOT
    from memory import memory_tree
    monkeypatch.setattr(memory_tree, "TREE_BUILD_READY", True)
    live = sorted((REPO_ROOT / "database" / "memory").glob("memory_tree_draft-*.yaml"))
    _add(world.db, "a fact about bench clamps", entry_type="fact")
    assert sweep.run() == 0
    assert "TREE built " in capsys.readouterr().out
    assert world.backups == ["backup"]
    build = _tree_state()["build"]
    assert build["status"] == "complete" and Path(build["draft"]).parent == world.tmp
    assert sorted((REPO_ROOT / "database" / "memory").glob("memory_tree_draft-*.yaml")) == live


# ── the file sweep rides the weekly run (SIMP-D2-233) ───────────────────────

def test_run_chains_the_file_sweep_after_the_tree_upkeep_and_journals_it(world, monkeypatch, capsys):
    _fake_maintain(monkeypatch)
    assert sweep.main([]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert world.file_runs == [world.tmp]
    assert lines[-2:] == ["TREE filed 2; grew 0 node(s), moved 0 from unsorted",
                          "FILES scanned: 0 candidate(s), 0 queued, 0 dropped, 0 pending"]
    assert "FILES scanned: 0 candidate(s)" in sweep.JOURNAL_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize("how", ["fails", "raises", "import"])
def test_a_failed_file_sweep_never_stops_the_memory_sweep(world, monkeypatch, capsys, how):
    import sys
    import file_sweep
    _fake_maintain(monkeypatch)
    if how == "fails":
        monkeypatch.setattr(file_sweep, "run", lambda repo_root=None: {
            "ok": False, "summary": None, "error": {"at": "x", "error": "RuntimeError: git ls-files failed"}})
        expected = "FILES file sweep failed: RuntimeError: git ls-files failed"
    elif how == "raises":
        def boom(repo_root=None):
            raise OSError("disk gone")
        monkeypatch.setattr(file_sweep, "run", boom)
        expected = "FILES file sweep failed: OSError: disk gone"
    else:                                           # a broken module: nothing in it can record the error
        monkeypatch.setitem(sys.modules, "file_sweep", None)
        expected = "FILES file sweep failed: ModuleNotFoundError: "
    stale = _add(world.db, "old event", authored_at="2020-01-01")
    assert sweep.main([]) == 0
    assert [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("FILES")][0].startswith(expected)
    assert expected in sweep.JOURNAL_PATH.read_text(encoding="utf-8")          # the trace an import error leaves
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert [c["id"] for c in state["pending"]] == [stale] and state["last_run_error"] is None


def test_the_real_file_sweep_records_its_own_failure_in_its_state(world, monkeypatch, capsys):
    """The chained call is the real file_sweep.run: with a broken keep file it
    fails before any git call, records last_run_error in that folder's state
    file, and the memory sweep still exits 0."""
    import file_sweep
    monkeypatch.setattr(file_sweep, "run", world.real_file_run)
    _fake_maintain(monkeypatch)
    root = world.tmp / "brain"
    (root / "database").mkdir(parents=True)
    (root / "database" / "file_keep.json").write_text("{broken", encoding="utf-8")
    monkeypatch.setattr(sweep, "FILE_SWEEP_ROOT", root)
    assert sweep.main([]) == 0
    line = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("FILES ")]
    assert len(line) == 1 and line[0].startswith("FILES file sweep failed: JSONDecodeError: ")
    state = json.loads((root / "database" / "file_sweep_state.json").read_text(encoding="utf-8"))
    assert state["last_run_error"]["error"].startswith("JSONDecodeError: ")
