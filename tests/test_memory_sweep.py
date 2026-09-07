"""Weekly memory retire sweep (SIMP-D2-102): deterministic rules propose,
nothing retires without --approve, rejections are remembered per (id, rule),
the cron half records its own failure. Hermetic: temp memory.db (mem_db),
temp state/journal, a dict-backed ticket lookup."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from memory import memory_sweep as sweep


@pytest.fixture
def world(mem_db, tmp_path, monkeypatch):
    monkeypatch.setattr(sweep, "STATE_PATH", tmp_path / "memory_sweep_state.json")
    monkeypatch.setattr(sweep, "JOURNAL_PATH", tmp_path / "logs" / "memory_sweep.log")
    tickets = {}
    monkeypatch.setattr(sweep, "ticket_lookup", lambda tid: tickets.get(tid))
    return type("W", (), {"db": mem_db, "tickets": tickets, "tmp": tmp_path})


def _add(db, content, entry_type="event", **kw):
    kw.setdefault("scope", "global")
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
    assert got[older]["rule"] == "duplicate-of" and f"#{newer}" in got[older]["reason"]
    assert newer not in got


def test_duplicate_in_a_narrower_scope_does_not_hide_a_global_fact(world):
    base = "the statusline script lives outside the repo in the user claude directory and never gets committed"
    older = _add(world.db, base, entry_type="fact", scope="global")
    _add(world.db, base + " (re-verified)", entry_type="fact", scope="alpha")
    assert older not in _mine()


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
    assert f"APPROVE #{a}" in out and f"REJECT #{b}" in out
    row = world.db.entry_chain(a)["entry"]
    assert row["is_active"] == 0 and "closed-ticket:" in row["context"] and "weekly sweep" in row["context"]
    assert world.db.entry_chain(b)["entry"]["is_active"] == 1
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == []
    assert [c["id"] for c in state["rejected"]] == [b]
    assert state["applied"][0]["retire_result"] == "retired"
    assert sweep.STATE_PATH.parent.joinpath("logs", "memory_sweep.log").read_text(encoding="utf-8").count("\n") >= 3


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


def test_approve_all_and_already_inactive_is_skipped_not_fatal(world, capsys):
    a, b = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round",
                  "Merge pending for the gadget batch (ZZ-T9-001), awaiting the review round")
    world.db.retire_entry(a, "by hand between sweep and review")
    assert sweep.main(["--approve", "all"]) == 0
    out = capsys.readouterr().out
    assert f"SKIP #{a}" in out and f"APPROVE #{b}" in out
    state = json.loads(sweep.STATE_PATH.read_text(encoding="utf-8"))
    assert state["pending"] == [] and len(state["applied"]) == 2


def test_review_groups_by_rule(world, capsys):
    (a,) = _queue(world, "Merge pending for the widget batch (ZZ-T9-001), awaiting the review round")
    assert sweep.main(["--review"]) == 0
    out = capsys.readouterr().out
    assert "closed-ticket (1):" in out and f"#{a}" in out and "restore" in out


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
