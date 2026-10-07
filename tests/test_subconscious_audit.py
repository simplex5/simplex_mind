"""subconscious_audit (SIMP-D2-130): the weekly miss audit that replaced
autotune. The model call is always faked — no test spends or needs a login."""
import json
import sqlite3

import pytest

from subconscious import subconscious_audit as audit
from subconscious import subconscious_index

PROMPTS = [
    # uuid, session, text
    ("u1", "s1", "that's not what i asked for, redo the camera please"),
    ("u2", "s1", "there's a bug where the camera clips through the ground"),
    ("u3", "s2", "there's a bug where villagers stop walking after a load"),
    ("u4", "s2", "can you review the docs folder for stale sections please"),
    ("u5", "s3", "add a fishing feature with rods and bait please now"),
    ("u6", "s3", "i finished my review round, comments in the file here"),
    ("u7", "s4", "the review copy is in testing, apply what i wrote please"),
    ("u8", "s4", "please mention the review folder in the readme later on"),
    # never eligible: notification, slash command, short confirmation
    ("n1", "s1", "<task-notification>\n<task-id>abc</task-id>\n<summary>review done</summary>\n</task-notification>"),
    ("n2", "s1", "/clear and then there's a bug somewhere here"),
    ("n3", "s1", "ok do it"),
]

LABELS = {
    "u1": ("correction", "that's not what"),
    "u2": ("bug_report", "there's a bug"),
    "u3": ("bug_report", "there's a bug"),
    "u4": ("review_request", "can you review"),
    "u5": ("none", ""),
    "u6": ("none", ""),
    "u7": ("none", ""),
    "u8": ("none", ""),
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    db = tmp_path / "conv.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE messages (uuid TEXT, session_id TEXT, role TEXT, content TEXT, "
                "timestamp TEXT, kind TEXT)")
    for i, (u, s, t) in enumerate(PROMPTS):
        con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?)",
                    (u, s, "user", t, f"2026-09-2{i % 8}T10:00:00Z", "text"))
    con.commit()
    con.close()
    index = {"model": "t", "built_at": "2000-01-01T00:00:00", "library": "t", "pieces": [
        {"name": "read-the-request", "moment": "correction", "keywords": ["that's not what"],
         "text": "R", "embedding": []},
        {"name": "user-symptom", "moment": "bug_report", "keywords": ["not working"],
         "text": "U", "embedding": []},
        {"name": "risk-triage", "moment": "review_request", "keywords": ["review"],
         "text": "T", "embedding": []},
    ]}
    (tmp_path / "index.json").write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setattr(audit, "DB_PATH", db)
    monkeypatch.setattr(audit, "INDEX_PATH", tmp_path / "index.json")
    monkeypatch.setattr(audit, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(audit, "OVERLAY_PATH", tmp_path / "overlay.json")
    monkeypatch.setattr(audit, "JOURNAL_PATH", tmp_path / "audit.log")
    builds = []
    monkeypatch.setattr(audit.subconscious_index, "build_index", lambda: builds.append(1) or 0)
    sent = []

    def fake_model(prompt, model=None):
        items = json.loads(prompt[len(audit.LABEL_RULES):])
        sent.extend(it["text"] for it in items)
        by_text = {t: u for u, _, t in PROMPTS}
        return {"labels": [{"id": it["id"], "moment": LABELS[by_text[it["text"]]][0],
                            "signal": LABELS[by_text[it["text"]]][1]} for it in items]}
    monkeypatch.setattr(audit, "_call_model", fake_model)

    class Env:
        pass
    e = Env()
    e.tmp, e.sent, e.builds = tmp_path, sent, builds
    e.state = lambda: json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    return e


def test_dry_run_makes_no_model_call_and_writes_nothing(env, monkeypatch, capsys):
    monkeypatch.setattr(audit, "_call_model", lambda *a, **k: pytest.fail("model called in dry run"))
    assert audit.run(dry_run=True) == 0
    assert not (env.tmp / "state.json").exists()
    out = capsys.readouterr().out
    assert "unlabelled: 8" in out and "model calls needed: 1" in out


def test_only_hook_eligible_prompts_reach_the_model_and_labels_are_cached(env):
    assert audit.run() == 0
    assert len(env.sent) == 8  # notification, slash command, short prompt filtered
    assert not any("task-notification" in t for t in env.sent)
    assert audit.run() == 0
    assert len(env.sent) == 8  # second run: everything cached, no new call


def test_metrics_score_the_current_triggers(env):
    audit.run()
    m = env.state()["metrics"]
    assert m["correction"] == {"labelled": 1, "caught": 1, "recall": 1.0,
                               "fires": 1, "correct": 1, "precision": 1.0}
    assert m["bug_report"]["recall"] == 0.0  # "not working" never said
    # "review" fires on u4 (a review request) and u6/u7/u8 (the user's own reviews)
    assert m["review_request"]["fires"] == 4 and m["review_request"]["precision"] == 0.25


def test_proposals_add_missed_signal_and_remove_noisy_keyword(env):
    audit.run()
    pending = {(c["action"], c["moment"], c["phrase"]): c for c in env.state()["pending"]}
    add = pending[("add", "bug_report", "theres a bug")]
    assert add["support"] == 2 and add["sessions"] == 2 and add["precision"] == 1.0
    remove = pending[("remove", "review_request", "review")]
    assert remove["support"] == 4 and remove["precision"] == 0.25
    # a single-session signal never qualifies
    assert not any(k[0] == "add" and k[1] == "correction" for k in pending)


def test_approve_writes_overlay_add_and_default_suppression(env):
    audit.run()
    ids = {(c["action"], c["phrase"]): c["id"] for c in env.state()["pending"]}
    rc = audit.resolve_many([str(ids[("add", "theres a bug")]), str(ids[("remove", "review")])], [])
    assert rc == 0
    overlay = json.loads((env.tmp / "overlay.json").read_text(encoding="utf-8"))
    assert overlay["user-symptom"] == ["theres a bug"]
    assert overlay["risk-triage"] == ["-review"]  # committed default suppressed locally
    assert env.builds == [1]
    st = env.state()
    assert st["pending"] == [] and len(st["applied"]) == 2
    audit.run()  # applied candidates are never re-proposed
    assert all(c["phrase"] not in ("theres a bug", "review") for c in env.state()["pending"])


def test_resolve_validates_before_mutating(env, capsys):
    audit.run()
    cid = env.state()["pending"][0]["id"]
    assert audit.resolve_many([str(cid)], [str(cid)]) == 1
    assert audit.resolve_many(["999"], []) == 1
    assert len(env.state()["pending"]) == 2 and not (env.tmp / "overlay.json").exists()


def test_label_batch_rejects_bad_moment_and_non_verbatim_signal(env, monkeypatch):
    batch = [{"uuid": "a", "session": "s", "ts": "t", "text": "the camera is not working at all today"},
             {"uuid": "b", "session": "s", "ts": "t", "text": "please add fishing to the game now"}]
    monkeypatch.setattr(audit, "_call_model", lambda p, m=None: {"labels": [
        {"id": 0, "moment": "bug_report", "signal": "totally broken"},  # not in the text
        {"id": 1, "moment": "feature", "signal": "add"}]})              # not a moment
    got = audit.label_batch(batch)
    assert got["a"]["moment"] == "bug_report" and got["a"]["signal"] == ""
    assert got["b"]["moment"] == "none" and got["b"]["signal"] == ""


def test_model_failure_keeps_progress_and_records_error(env, monkeypatch):
    monkeypatch.setattr(audit, "BATCH_SIZE", 3)
    real = audit._call_model
    calls = []

    def flaky(prompt, model=None):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("claude exited 1: Not logged in")
        return real(prompt, model)
    monkeypatch.setattr(audit, "_call_model", flaky)
    assert audit.run() == 1
    st = env.state()
    assert len(st["labels"]) == 3  # first batch kept
    assert "Not logged in" in st["last_run_error"]["error"]
    assert audit.run() == 0 and env.state()["last_run_error"] is None


def test_call_cap_limits_unattended_spend(env, monkeypatch):
    monkeypatch.setattr(audit, "BATCH_SIZE", 2)
    audit.run(max_calls=2)
    assert len(env.sent) == 4 and len(env.state()["labels"]) == 4


def test_first_run_sets_review_due_and_review_done_clears_it(env):
    audit.run()
    assert env.state()["review_due"]
    assert audit.review_done() == 0
    audit.run()
    assert env.state()["review_due"] is None  # not re-armed after the decision


def test_overlay_minus_entry_suppresses_a_default():
    piece = {"name": "p", "keywords": ["review", "audit"]}
    assert subconscious_index.merged_keywords(piece, {"p": ["-review", "look over"]}) == ["audit", "look over"]


def test_moments_without_pieces_are_counted_but_never_tuned(env, capsys):
    """SIMP-D2-130 option C: corrections and bug reports moved to always-on
    rules. Their labels still count; nothing is proposed or missed for them."""
    index = json.loads((env.tmp / "index.json").read_text(encoding="utf-8"))
    index["pieces"] = [p for p in index["pieces"] if p["moment"] == "review_request"]
    (env.tmp / "index.json").write_text(json.dumps(index), encoding="utf-8")
    audit.run()
    st = env.state()
    assert all(c["moment"] == "review_request" for c in st["pending"])
    assert st["metrics"]["bug_report"]["labelled"] == 2
    out = capsys.readouterr().out
    assert "always-on rules: correction 1, bug_report 2" in out
    assert "bug_report recall" not in out


def test_pending_for_a_retired_moment_goes_stale(env, capsys):
    audit.run()
    ids = {(c["action"], c["phrase"]): c["id"] for c in env.state()["pending"]}
    index = json.loads((env.tmp / "index.json").read_text(encoding="utf-8"))
    index["pieces"] = [p for p in index["pieces"] if p["moment"] != "bug_report"]
    (env.tmp / "index.json").write_text(json.dumps(index), encoding="utf-8")
    add_id = ids[("add", "theres a bug")]
    # approving a candidate the library moved past is reported, not an error
    assert audit.resolve_many([str(add_id)], []) == 0
    assert f"GONE #{add_id}" in capsys.readouterr().out
    st = env.state()
    assert [c["phrase"] for c in st["pending"]] == ["review"]
    assert not (env.tmp / "overlay.json").exists()


def test_harness_auto_continuation_is_not_an_audit_prompt():
    """eligible() mirrors the hook, which skips these since SIMP-D2-148."""
    assert audit.eligible("please review the docs folder for stale sections")
    assert not audit.eligible("Your claude.ai usage limit has reset. Continue the task you were working "
                              "on when the limit was reached; do not repeat work that is already complete.")
    assert not audit.eligible("You can continue now. Continue the task you were working on when the "
                              "usage limit was reached; do not repeat work that is already complete.")
