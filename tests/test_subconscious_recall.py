"""subconscious_recall guards (SIMP-D2-034): cosine must refuse
mismatched-dimension vectors — zip() silently truncates, so an index built
with a different embedding model scored meaningless dot products with no
error, forever. semantic_search.py already guarded this; the hook didn't."""
import contextlib
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from memory import hook_state
from subconscious import subconscious_recall as recall
from subconscious.subconscious_recall import cosine


def test_cosine_mismatched_lengths_returns_zero():
    assert cosine([1.0, 0.0, 0.0], [1.0, 0.0]) == 0.0
    assert cosine([], [1.0]) == 0.0


def test_cosine_matched_lengths_normal_math():
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [0.0, 0.0]) == 0.0  # zero-norm guard unchanged


# ── hook behaviour: cooldown re-arm + embedding gate (SIMP-D2-074) ──────────
@pytest.fixture
def recall_env(tmp_path, monkeypatch):
    index = {"model": "test", "built_at": "2000-01-01T00:00:00", "library": "t", "pieces": [
        {"name": "alpha", "file": "a", "summary": "", "keywords": ["rebase", "git history"],
         "source": "", "text": "ALPHA TEXT", "embedding": [1.0, 0.0, 0.0]},
        {"name": "beta", "file": "b", "summary": "", "keywords": ["rebase"],
         "source": "", "text": "BETA TEXT", "embedding": [0.0, 1.0, 0.0]},
        {"name": "gamma", "file": "c", "summary": "", "keywords": ["unrelatedword"],
         "source": "", "text": "GAMMA TEXT", "embedding": [0.0, 0.0, 1.0]},
    ]}
    (tmp_path / "index.json").write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setattr(recall, "INDEX_PATH", tmp_path / "index.json")
    monkeypatch.setattr(recall, "PIECES_DIR", tmp_path / "nopieces")
    monkeypatch.setattr(recall, "KEYWORD_OVERLAY", tmp_path / "nooverlay.json")
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    def run(prompt, session="s"):
        payload = json.dumps({"session_id": session, "prompt": prompt}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            recall.main()
        out = buf.getvalue().strip()
        return json.loads(out) if out else None

    def reasons():
        con = sqlite3.connect(hook_state.DB_PATH)
        try:
            return [r[0] for r in con.execute(
                "SELECT reason FROM hook_events WHERE hook='subconscious_recall' ORDER BY rowid")]
        finally:
            con.close()

    return SimpleNamespace(run=run, reasons=reasons,
                           state=lambda s="s": hook_state.get_state("subconscious_recall", s))


def test_keyword_hits_fire_both_and_log_matched_keywords(recall_env):
    out = recall_env.run("please rebase this branch onto the latest git history first")
    assert out["systemMessage"] == "[subconscious: alpha, beta]"
    assert recall_env.state()["fired"] == {"alpha": 1, "beta": 1}
    # SIMP-D2-130: the fire reason names the keywords that matched, per piece
    assert recall_env.reasons()[-1] == "alpha[rebase|git history],beta[rebase]"


def test_no_keyword_match_is_a_skip(recall_env):
    out = recall_env.run("this prompt matches nothing by keyword at all really")
    assert out is None
    assert recall_env.reasons()[-1] == "no-match"


def test_keywords_match_whole_words_only():
    """SIMP-D2-130: prefix matching fired "diff" on "different" and "review" on
    "reviewer" — a measured week of random fires."""
    from subconscious.subconscious_recall import matched_keywords, normalize
    assert matched_keywords(normalize("working on a different branch"), ["diff"]) == []
    assert matched_keywords(normalize("make the reviewer agent opus"), ["review"]) == []
    assert matched_keywords(normalize("can you review the docs"), ["review"]) == ["review"]
    assert matched_keywords(normalize("a checklist item"), ["check"]) == []
    # phrases need boundaries too, and punctuation/case/hyphens normalize away
    assert matched_keywords(normalize("There's a bug where it crashes"), ["there's a bug"]) == ["there's a bug"]
    assert matched_keywords(normalize("theres a bugfix"), ["there's a bug"]) == []
    assert matched_keywords(normalize("please re-review it"), ["re-review", "review"]) == ["re-review", "review"]


def test_piece_stays_silent_during_cooldown_then_rearms(recall_env, monkeypatch):
    recall_env.run("please rebase this branch onto the latest git history first")
    out = recall_env.run("please rebase this branch onto the latest git history again")
    assert out is None  # alpha/beta cooling; gamma's keyword is absent
    st = recall_env.state()
    assert st["prompts"] == 2 and "alpha" in st["fired"]
    monkeypatch.setattr(recall, "COOLDOWN_PROMPTS", 3)
    recall_env.run("filler prompt with enough words to count as eligible")
    out = recall_env.run("please rebase this branch onto the latest git history once more")
    assert out is not None and "alpha" in out["systemMessage"]


def test_all_cooling_is_logged_not_exhausted(recall_env, monkeypatch):
    monkeypatch.setattr(recall, "MAX_PIECES", 3)
    recall_env.run("rebase the git history and also unrelatedword please")
    recall_env.run("rebase the git history and also unrelatedword please")
    con = sqlite3.connect(hook_state.DB_PATH)
    reasons = [r[0] for r in con.execute("SELECT reason FROM hook_events WHERE hook='subconscious_recall'")]
    assert "all-pieces-cooling" in reasons and "all-pieces-injected" not in reasons


def test_legacy_list_state_migrates_as_fired(recall_env):
    hook_state.set_state("subconscious_recall", "old", ["alpha", "__dim_mismatch_warned__"])
    out = recall_env.run("please rebase this branch onto the latest git history first", session="old")
    assert out["systemMessage"] == "[subconscious: beta]"  # alpha cooling from prompt 0
    st = recall_env.state("old")
    assert st["fired"]["alpha"] == 0 and st["flags"] == ["__dim_mismatch_warned__"]


def test_task_notification_is_skipped_and_does_not_consume_cooldown(recall_env):
    """SIMP-D2-020: a subagent report matching the reasoning-craft vocabulary must
    not fire a piece nor count as an eligible prompt."""
    note = "<task-notification>\n<task-id>afb8fbefe43bd56cb</task-id>\n<summary>Agent Verify wave 2 finished</summary>\n<result>Verified the unity navmesh agent snap during validate; evidence, assumption, risk, trade-off, rebase git history confirmed.</result>\n</task-notification>"
    assert recall_env.run(note) is None
    assert recall_env.state() is None
    con = sqlite3.connect(hook_state.DB_PATH)
    rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='subconscious_recall'").fetchall()
    con.close()
    assert ("skipped", "task-notification") in rows
    assert recall_env.run("please rebase this onto the git history cleanly now") is not None


@pytest.mark.parametrize("opening", [
    "Your claude.ai usage limit has reset.",
    "Your claude.ai usage is available again before the usage-limit reset.",
    "You can continue now.",
])
def test_harness_auto_continuation_is_skipped_like_memory_recall_skips_it(recall_env, opening):
    """SIMP-D2-148: the harness's own resume text must not fire a piece nor count
    as an eligible prompt, whatever task vocabulary it drags along."""
    notice = (opening + " Continue the task you were working on when the usage limit was reached; "
              "do not repeat work that is already complete. rebase git history")
    assert recall_env.run(notice) is None
    assert recall_env.state() is None
    assert recall_env.reasons() == ["harness-prompt"]
    assert recall_env.run("please rebase this onto the git history cleanly now") is not None
