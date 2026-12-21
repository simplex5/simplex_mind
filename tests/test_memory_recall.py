"""memory_recall UserPromptSubmit hook (SIMP-D2-072): inject matching
memory.db entries once per session, every scope ranked current > you > other,
importance-floored, keyword-only when no embedder, access-tracked, fail-open."""
import contextlib
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

from memory import hook_state, memory_recall


@pytest.fixture
def recall_env(tmp_path, monkeypatch, mem_db, fake_projects, on_branch):
    """Temp memory.db + hooks.db, active project alpha, embedding disabled
    (keyword-only) unless a test opts in."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    on_branch("alpha-branch")

    def add(content, importance=7, scope="alpha", entry_type="fact"):
        r = mem_db.add_entry(content, entry_type=entry_type, importance=importance, scope=scope)
        assert r["success"], r
        return r["entry"]["id"] if "entry" in r else r["id"]

    def run(prompt, session_id="s1", **extra):
        payload = json.dumps({"session_id": session_id, "prompt": prompt, **extra}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = memory_recall.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def events():
        con = sqlite3.connect(tmp_path / "hooks.db")
        rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='memory_recall'").fetchall()
        con.close()
        return rows

    def recall_log():
        con = sqlite3.connect(tmp_path / "hooks.db")
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute("SELECT * FROM recall_log ORDER BY id")]
        except sqlite3.OperationalError:
            return []
        finally:
            con.close()

    return SimpleNamespace(add=add, run=run, events=events, recall_log=recall_log, mem_db=mem_db,
                           hooks_db=tmp_path / "hooks.db")


PROMPT = "how does the unity navmesh agent snap behave after enabling it during validate"


def test_matching_entry_is_injected_with_marker_and_access_tracking(recall_env):
    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via "
                         "agent.nextPosition, not transform, after enabling the agent.")
    recall_env.add("Blender MCP PyPI name collision installs the wrong project.")
    rc, out = recall_env.run(PROMPT)
    assert rc == 0 and out is not None
    assert out["systemMessage"] == f"[memory-recall: {eid} unfiled]"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-recall>" in ctx and f"{eid} [fact, importance 7, scope alpha" in ctx
    assert "Blender" not in ctx
    e = recall_env.mem_db.get_connection().execute(
        "SELECT access_count, last_accessed FROM memory_entries WHERE id = ?", (eid,)).fetchone()
    assert e[0] == 1 and e[1] is not None
    assert any(o == "fired" and r.startswith(f"{eid} kw ") for o, r in recall_env.events())


def test_injected_once_per_session_then_silent(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    rc, out = recall_env.run(PROMPT, "once")
    assert out is not None
    rc, out = recall_env.run(PROMPT, "once")
    assert out is None
    assert any(o == "skipped" and r.startswith("no-match") for o, r in recall_env.events())
    rc, out = recall_env.run(PROMPT, "another-session")  # fresh session re-arms
    assert out is not None


def test_unrelated_prompt_injects_nothing(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    rc, out = recall_env.run("please summarize the quarterly budget spreadsheet totals for finance")
    assert rc == 0 and out is None


def test_short_and_slash_prompts_are_skipped(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    assert recall_env.run("unity navmesh snap")[1] is None
    assert recall_env.run("/plan unity navmesh agent snap validate enabling")[1] is None
    assert ("skipped", "short-or-command-prompt") in recall_env.events()


def test_low_importance_entries_are_excluded_and_every_scope_ranks_by_priority(recall_env):
    """The pool spans every scope (SIMP-D1-180): another project's memory is shown when nothing nearer
    matches, and behind 'you' and the current project's on an equal match (current > you > other)."""
    recall_env.add("Unity NavMeshAgent enable-snap is async during validate (low).", importance=4)
    rc, out = recall_env.run(PROMPT)
    assert out is None
    beta = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (beta).", scope="beta")
    rc, out = recall_env.run(PROMPT, "b")
    assert out["systemMessage"] == f"[memory-recall: {beta} unfiled]"
    you = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (user).", scope="you")
    alpha = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (alpha).")
    rc, out = recall_env.run(PROMPT, "g")
    assert out["systemMessage"] == f"[memory-recall: {alpha} unfiled, {you} unfiled, {beta} unfiled]"


def test_long_entries_are_capped_and_stop_at_max_chars(recall_env):
    """SIMP-L3-033: up to MAX_ENTRIES entries and about MAX_CHARS characters in all;
    adding stops at the first entry that would pass MAX_CHARS."""
    ids = [recall_env.add(f"Unity NavMeshAgent enable-snap async validate variant {i} " + "x" * 2000)
           for i in range(4)]
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    # In the order the context shows them, which is rank order. The entries tie, and a tie goes to
    # the later authored_at (seconds), so on a slow runner entry 4 can lead (CI, SIMP-L3-033 F8).
    shown = sorted((i for i in ids if f"{i} [" in ctx), key=lambda i: ctx.index(f"{i} ["))
    assert len(shown) == 2          # each entry is ~1,550 characters: a third would pass 4,000
    assert "..." in ctx and len(ctx) - len(memory_recall.PREAMBLE) < memory_recall.MAX_CHARS + 50
    assert out["systemMessage"] == "[memory-recall: " + ", ".join(f"{i} unfiled" for i in shown) + "]"


def test_at_most_max_entries_short_entries(recall_env):
    ids = [recall_env.add(f"Unity NavMeshAgent enable-snap async validate variant {i}") for i in range(6)]
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert memory_recall.MAX_ENTRIES == 4
    assert len([i for i in ids if f"{i} [" in ctx]) == memory_recall.MAX_ENTRIES


def test_semantic_rescue_when_keywords_miss(recall_env, monkeypatch):
    """With an embedder, a paraphrase with no shared tokens still recalls via cosine."""
    from memory.embed_memory import embedding_to_bytes
    eid = recall_env.add("Cache invalidation policy: purge on deploy, never on read.")
    con = recall_env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET embedding = ? WHERE id = ?",
                (embedding_to_bytes([1.0, 0.0, 0.0]), eid))
    con.commit()
    con.close()
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [0.95, 0.05, 0.0])
    rc, out = recall_env.run("when should stale entries get dropped from the store during releases")
    assert out is not None and f"{eid}" in out["systemMessage"]


def test_broken_memory_db_degrades_visibly_once(recall_env, monkeypatch):
    monkeypatch.setattr(memory_recall, "candidates", lambda injected, scope="auto": (_ for _ in ()).throw(RuntimeError("db gone")))
    rc, out = recall_env.run(PROMPT, "d")
    assert rc == 0 and "[memory-recall degraded" in out["systemMessage"]
    rc, out = recall_env.run(PROMPT, "d")
    assert rc == 0 and out is None
    assert ("degraded", "RuntimeError") in recall_env.events()


# ── precision floor (SIMP-D2-077) ───────────────────────────────────────────

def test_stopword_only_overlap_injects_nothing(recall_env):
    """Normalizing by the best pool score used to make the top entry always
    'strong'; 'show the differences in a table' injected a sqlite lesson on
    the strength of 'in', 'not', 'table', 'the'."""
    recall_env.add("Python sqlite3 auto-commits DDL outside a transaction; the rebuild "
                   "left rows stranded in the old table and not in the new one.")
    rc, out = recall_env.run("show all the differences in a table not some table with a paragraph")
    assert out is None


def test_single_rare_token_is_not_enough(recall_env):
    recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    rc, out = recall_env.run("please tell me a joke about a navmesh and nothing else")
    assert out is None  # one content token in common ('navmesh') is below MIN_HITS


def test_real_overlap_still_fires(recall_env):
    eid = recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    rc, out = recall_env.run("why do agents re-snap after enable when the navmesh bake changes the walkable layer")
    assert out is not None and f"{eid}" in out["systemMessage"]


# ── noise vocabulary, cosine floor, observability, explain (SIMP-D2-092) ─────

def _unit(c):
    """A unit vector whose cosine against [1, 0, 0] is exactly c."""
    return [c, (1 - c * c) ** 0.5, 0.0]


def _set_embedding(recall_env, eid, vec):
    from memory.embed_memory import embedding_to_bytes
    con = recall_env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET embedding = ? WHERE id = ?", (embedding_to_bytes(vec), eid))
    con.commit()
    con.close()


def test_brain_noise_words_never_count_as_hits(recall_env):
    """'ticket', 'work', 'context', 'evidence' appear in almost every brain entry;
    on 2026-09-06 they alone satisfied the floor (#196, #83)."""
    recall_env.add("Side project: the user keeps ticket evidence in context and does the work "
                   "on a separate branch of the project each session.")
    rc, out = recall_env.run("make this a ticket with all the evidence from this conversation, "
                             "clear the context before we work on it")
    assert out is None


def test_pool_frequency_noise_removes_tokens_common_to_the_pool(recall_env):
    """A token in >= 20% of a pool of >= 20 entries carries no signal for that pool;
    below 20 entries only the static list applies."""
    target = "The campfire will snap to the build grid when placed near water."
    prompt = "how does the campfire snap in the game"
    eid = recall_env.add(target)
    for i in range(4):
        recall_env.add(f"Campfire lore note {i}: the village elder tells a story at dusk.")
    rc, out = recall_env.run(prompt, "small-pool")
    assert out is not None and f"{eid}" in out["systemMessage"]  # 5 entries: 'campfire' still counts
    for i in range(4, 24):
        recall_env.add(f"Campfire lore note {i}: the village elder tells a story at dusk.")
    rc, out = recall_env.run(prompt, "big-pool")
    assert out is None  # 25 entries: 'campfire' is pool noise, 'snap' alone is one hit


def test_digits_and_short_tokens_are_not_signal(recall_env):
    recall_env.add("SIMP-D2-092 work: the recall ticket about short prompts; note 092 twice: 092.")
    rc, out = recall_env.run("lets work on ticket 092", "digits")
    assert out is None
    assert any(r.startswith("no-match") and "signal=0" in r for _, r in recall_env.events())


def test_cosine_below_floor_is_not_admitted_without_shared_tokens(recall_env, monkeypatch):
    eid = recall_env.add("Cache invalidation policy: purge on deploy, never on read.")
    _set_embedding(recall_env, eid, [1.0, 0.0, 0.0])
    prompt = "when should stale entries get dropped from the store during releases"
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda p: _unit(0.65))
    assert recall_env.run(prompt, "low")[1] is None
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda p: _unit(0.72))
    rc, out = recall_env.run(prompt, "high")
    assert out is not None and f"{eid}" in out["systemMessage"]
    assert any(r.startswith(f"{eid} emb ") for _, r in recall_env.events())


def test_embedding_skipped_below_min_signal_tokens(recall_env, monkeypatch):
    recall_env.add("Cache invalidation policy: purge on deploy, never on read.")

    def boom(prompt):
        raise AssertionError("embedding must not run for a 3-signal-token prompt")
    monkeypatch.setattr(memory_recall, "_prompt_embedding", boom)
    rc, out = recall_env.run("what about the campfire snap rule", "short")
    assert rc == 0 and out is None
    reasons = [r for _, r in recall_env.events()]
    assert any(r.startswith("no-match") and "emb=skipped(signal=3)" in r for r in reasons), reasons


def test_rank_reports_path_and_scores_per_candidate():
    from memory.embed_memory import embedding_to_bytes
    entries = [
        {"id": 1, "content": "The navmesh bake uses the walkable layer only; agents re-snap after enable.",
         "importance": 7, "embedding": None},
        {"id": 2, "content": "Cache invalidation policy: purge on deploy, never on read.",
         "importance": 7, "embedding": embedding_to_bytes([1.0, 0.0, 0.0])},
        {"id": 3, "content": "Blender MCP PyPI name collision installs the wrong project.",
         "importance": 9, "embedding": embedding_to_bytes([0.0, 1.0, 0.0])},
    ]
    ranked = memory_recall.rank("why do agents re-snap after enable when the navmesh bake changes",
                                entries, embed=lambda p: _unit(0.75))
    by_id = {r["entry"]["id"]: r for r in ranked}
    assert set(by_id) == {1, 2, 3}
    assert by_id[1]["admitted"] and by_id[1]["path"] == "kw"
    assert by_id[1]["bm25"] == 1.0 and by_id[1]["cov"] > 0.5
    assert {"navmesh", "bake", "snap", "enable"} <= set(by_id[1]["shared"])
    assert by_id[2]["admitted"] and by_id[2]["path"] == "emb" and abs(by_id[2]["cos"] - 0.75) < 1e-6
    assert not by_id[3]["admitted"] and by_id[3]["path"] == "none" and by_id[3]["shared"] == []
    assert memory_recall.select("why do agents re-snap after enable when the navmesh bake changes",
                                entries, embed=lambda p: _unit(0.75))[0][0]["id"] == 1


def test_fired_reason_names_path_and_scores(recall_env):
    eid = recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    recall_env.run("why do agents re-snap after enable when the navmesh bake changes the walkable layer")
    reasons = [r for o, r in recall_env.events() if o == "fired"]
    assert len(reasons) == 1 and reasons[0].startswith(f"{eid} kw b=1.00 cov="), reasons


def test_no_match_reason_names_the_best_rejected_candidate(recall_env):
    eid = recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    recall_env.run("please tell me a joke about a navmesh and nothing else")
    reasons = [r for o, r in recall_env.events() if o == "skipped"]
    assert reasons and reasons[0].startswith(f"no-match best={eid} "), reasons
    assert "cov=" in reasons[0] and "signal=" in reasons[0]


def test_explain_mode_prints_verdicts_and_writes_nothing(recall_env, monkeypatch, capsys):
    eid = recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    other = recall_env.add("Blender MCP PyPI name collision installs the wrong project.")
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain",
                                      "why do agents re-snap after enable when the navmesh bake changes"])
    assert memory_recall.main() == 0
    out = capsys.readouterr().out
    assert "signal tokens:" in out and "ADMITTED" in out and "REJECTED" in out
    assert f"{eid}" in out.split("REJECTED")[0] and f"{other}" in out.split("REJECTED")[1]
    assert "emb=" in out  # says whether the embedding ran (keyword-only here)
    try:
        assert recall_env.events() == []  # no hook_events row...
    except sqlite3.OperationalError:
        pass  # ...or hooks.db was never even created — explain touched nothing
    con = recall_env.mem_db.get_connection()
    assert con.execute("SELECT access_count FROM memory_entries WHERE id = ?", (eid,)).fetchone()[0] == 0
    con.close()


# --- supersede annotation + authored_at (SIMP-D2-093) ---

def test_superseding_entry_is_annotated_and_dated_by_authorship(recall_env):
    r = recall_env.mem_db.add_entry(
        "unity navmesh agent snap after enabling during validate is async",
        importance=8, scope="alpha", context="supersedes #5", authored_at="2020-01-01")
    assert r["success"], r
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "supersedes #5" in ctx
    assert "recorded 2020-01-01" in ctx


def _set_old_id(recall_env, eid, old_id):
    """Give a row the integer id it would have carried before v7."""
    con = recall_env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old_id, eid))
    con.commit()
    con.close()


def test_both_supersedes_markers_name_the_stored_text_id(recall_env):
    """The v7 marker 'supersedes <TEXT-ID>' and a row's older 'supersedes #N'
    both show the earlier entry's text id; an old N that no longer resolves
    stays #N (SIMP-D1-180)."""
    first = recall_env.add("The navmesh bake once used every layer for the agents.")
    second = recall_env.add("The navmesh bake once used the default layer for the agents.")
    _set_old_id(recall_env, second, 5)
    newer = recall_env.mem_db.add_entry(
        "unity navmesh agent snap after enabling during validate is async",
        importance=8, scope="alpha", context=f"supersedes {first}; supersedes #5; supersedes #6")
    assert newer["success"], newer
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert f"(supersedes {first}, {second}, #6 — the earlier entry is retired)" in ctx


def test_a_session_begun_before_v7_does_not_get_an_entry_twice(recall_env):
    """The hook's injected state of a session that spans the migration holds
    the old integer id: it still counts as shown (SIMP-D1-180)."""
    eid = recall_env.add("unity navmesh agent snap after enabling during validate is async")
    _set_old_id(recall_env, eid, 471)
    hook_state.set_state("memory_recall", "s1", {"injected": [471]})
    rc, out = recall_env.run(PROMPT)
    assert rc == 0 and out is None
    rc, out = recall_env.run(PROMPT, session_id="s2")
    assert out["systemMessage"] == f"[memory-recall: {eid} unfiled]"


def test_equal_scores_rank_the_newer_authored_entry_first(recall_env):
    older = recall_env.mem_db.add_entry(
        "unity navmesh agent snap enabling validate behaviour old",
        importance=7, scope="alpha", authored_at="2020-01-01")["entry"]["id"]
    newer = recall_env.mem_db.add_entry(
        "unity navmesh agent snap enabling validate behaviour new",
        importance=7, scope="alpha")["entry"]["id"]
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.index(f"{newer} ") < ctx.index(f"{older} ")


def test_recall_survives_a_pre_v4_memory_db(recall_env):
    """The hook opens memory.db read-only and never migrates it; a DB that
    has not been touched by a writer since v4 shipped must still recall
    (SIMP-D2-093 — the live hook broke on 'no such column: authored_at')."""
    # Build the DB with migrations 1-3 only (no get_connection(), which would
    # apply v4) and insert a row the hook should recall.
    con = sqlite3.connect(recall_env.mem_db.DB_PATH)
    con.row_factory = sqlite3.Row
    recall_env.mem_db._migration_1_base_schema(con)
    recall_env.mem_db._migration_3_scope_provenance(con)
    con.execute("PRAGMA user_version = 3")
    con.execute("INSERT INTO memory_entries (type, content, content_hash, importance, scope) "
                "VALUES ('fact', 'unity navmesh agent snap after enabling during validate is async', 'h1', 8, 'alpha')")
    con.commit()
    cols = {r[1] for r in con.execute("PRAGMA table_info(memory_entries)").fetchall()}
    con.close()
    assert "authored_at" not in cols
    rc, out = recall_env.run(PROMPT)
    assert rc == 0 and out is not None
    assert out["systemMessage"] == "[memory-recall: 1 unfiled]"   # an id from before v7, shown as stored
    assert "degraded" not in out["systemMessage"]


def test_task_notification_is_skipped_and_logged(recall_env):
    """A finished subagent report arrives as a user-turn message wrapped in the
    harness envelope; it must not spend the once-per-session budget (SIMP-D2-020)."""
    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    note = "<task-notification>\n<task-id>afb8fbefe43bd56cb</task-id>\n<summary>Agent Verify wave 2 finished</summary>\n<result>Verified the unity navmesh agent snap during validate; evidence, assumption, risk, trade-off, rebase git history confirmed.</result>\n</task-notification>"
    assert recall_env.run(note)[1] is None
    assert ("skipped", "task-notification") in recall_env.events()
    rc, out = recall_env.run(PROMPT)
    assert out is not None and f"{eid}" in out["systemMessage"]


# --- SIMP-D2-133: stale progress notes and harness-sent prompts ---

def test_old_event_entries_are_not_recalled(recall_env):
    """Session-progress events match almost any prompt (29% of injections, mostly
    noise); past EVENT_MAX_AGE_DAYS they are history, not context."""
    old = recall_env.mem_db.add_entry(
        "unity navmesh agent snap after enabling during validate is async",
        entry_type="event", importance=8, scope="alpha", authored_at="2020-01-01")["entry"]["id"]
    rc, out = recall_env.run(PROMPT)
    assert out is None
    assert not any(f"{old}" in (r or "") for o, r in recall_env.events() if o == "fired")


def test_recent_event_entries_are_still_recalled(recall_env):
    """A fresh checkpoint is exactly what a 'continue' prompt needs."""
    eid = recall_env.add("unity navmesh agent snap after enabling during validate is async",
                         entry_type="event")
    rc, out = recall_env.run(PROMPT)
    assert out is not None and f"{eid}" in out["systemMessage"]


def test_old_non_event_entries_are_unaffected_by_the_event_age_limit(recall_env):
    eid = recall_env.mem_db.add_entry(
        "unity navmesh agent snap after enabling during validate is async",
        entry_type="decision", importance=8, scope="alpha", authored_at="2020-01-01")["entry"]["id"]
    rc, out = recall_env.run(PROMPT)
    assert out is not None and f"{eid}" in out["systemMessage"]


def test_usage_limit_resume_notice_is_skipped_and_logged(recall_env):
    """The harness submits this after a usage-limit reset; it is not the user's
    words (2026-09-23 it injected an unrelated memory)."""
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    notice = ("Your claude.ai usage limit has reset. Continue the task you were working on when "
              "the limit was reached; do not repeat work that is already complete. unity navmesh agent snap validate")
    assert recall_env.run(notice)[1] is None
    assert ("skipped", "harness-prompt") in recall_env.events()


@pytest.mark.parametrize("opening", [
    "Your claude.ai usage is available again before the usage-limit reset.",
    "You can continue now.",
])
def test_the_other_auto_continuation_wordings_are_skipped_too(recall_env, opening):
    """SIMP-D2-148: Claude Code 2.1.291 has three resume wordings, not one."""
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    notice = (opening + " Continue the task you were working on when the usage limit was reached; "
              "do not repeat work that is already complete. unity navmesh agent snap validate")
    assert recall_env.run(notice)[1] is None
    assert ("skipped", "harness-prompt") in recall_env.events()


# --- recall measurement (SIMP-L3-030) ---

def test_fired_and_no_match_prompts_each_write_one_recall_log_row(recall_env):
    eid = recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    fired = "why do agents re-snap after enable when the navmesh bake changes the walkable layer"
    rc, out = recall_env.run(fired, "log", transcript_path="/tmp/t/log.jsonl")
    assert out is not None
    rc, out = recall_env.run("please summarize the quarterly budget spreadsheet totals for finance", "log")
    assert out is None
    rows = recall_env.recall_log()
    assert len(rows) == 2
    assert rows[0]["session_id"] == "log" and rows[0]["prompt_excerpt"] == fired
    assert rows[0]["transcript_path"] == "/tmp/t/log.jsonl"
    assert json.loads(rows[0]["injected"]) == [eid]
    terms = json.loads(rows[0]["situation_terms"])     # weighted form since SIMP-L3-033
    assert {"navmesh", "bake", "walkable"} <= {t[0] for t in terms}
    assert all(w == 1.0 and src == "prompt" for _, w, src in terms)
    assert json.loads(rows[0]["lit_nodes"]) == []      # no memory tree in this DB
    assert json.loads(rows[1]["injected"]) == [] and rows[1]["transcript_path"] is None
    assert {"quarterly", "budget", "spreadsheet"} <= {t[0] for t in json.loads(rows[1]["situation_terms"])}


def test_recall_log_prompt_is_cut_to_2000_characters(recall_env):
    recall_env.add("The navmesh bake uses the walkable layer only; agents re-snap after enable.")
    recall_env.run("why do agents re-snap after the navmesh bake " + "x" * 3000, "long")
    assert len(recall_env.recall_log()[0]["prompt_excerpt"]) == 2000


def test_skipped_exits_write_no_recall_log_row(recall_env, monkeypatch):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    recall_env.run("unity navmesh snap")
    recall_env.run("<task-notification>\n<task-id>abc</task-id>\n<summary>unity navmesh agent snap "
                   "validate</summary>\n</task-notification>")
    recall_env.run("You can continue now. Continue the task you were working on, unity navmesh agent snap")
    monkeypatch.setattr(memory_recall, "candidates", lambda injected, scope="auto": (_ for _ in ()).throw(RuntimeError("x")))
    recall_env.run(PROMPT, "degraded")
    outcomes = [o for o, _ in recall_env.events()]
    assert outcomes.count("skipped") == 3 and "degraded" in outcomes
    assert recall_env.recall_log() == []


def test_failing_recall_log_write_leaves_the_hook_output_identical(recall_env, monkeypatch):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    rc_ok, out_ok = recall_env.run(PROMPT, "first")

    def boom(*a, **kw):
        raise RuntimeError("recall_log is broken")
    monkeypatch.setattr(hook_state, "log_recall", boom)
    rc_bad, out_bad = recall_env.run(PROMPT, "second")
    assert rc_bad == rc_ok == 0
    assert out_bad == out_ok and out_ok is not None
    assert len(recall_env.recall_log()) == 1   # only the first run's row


NAV = "The navmesh bake uses the walkable layer only; agents re-snap after enable."
NAV_PROMPT = "why do agents re-snap after enable when the navmesh bake changes the walkable layer"


def _seed_miss(recall_env, entry_id, prompt, session="sess-eval", injected=(), log=True):
    from memory import recall_miss
    log_id = hook_state.log_recall(session, prompt, None, [], list(injected), "alpha") if log else None
    return recall_miss.record_miss(entry_id, session, log_id, "manual"), log_id


def _eval(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", "--eval"])
    assert memory_recall.main() == 0
    return capsys.readouterr().out


def test_eval_with_no_log_prints_zero_cases(recall_env, monkeypatch, capsys):
    out = _eval(monkeypatch, capsys)
    assert out.splitlines() == ["MISSES: 0 case(s)", "NOISE: 0 recent prompt(s) replayed"]


def test_eval_hit_miss_not_a_candidate_and_skip(recall_env, monkeypatch, capsys):
    hit = recall_env.add(NAV)
    other = recall_env.add("Blender MCP PyPI name collision installs the wrong project.")
    low = recall_env.add("The navmesh bake low importance note about agents and walkable layers.", importance=4)
    _seed_miss(recall_env, hit, NAV_PROMPT, "sess-aaaa1111")
    _, miss_log = _seed_miss(recall_env, other, NAV_PROMPT, "sess-bbbb2222")
    _seed_miss(recall_env, low, NAV_PROMPT, "sess-cccc3333")
    _seed_miss(recall_env, hit, NAV_PROMPT, "sess-dddd4444", log=False)
    out = _eval(monkeypatch, capsys)
    lines = out.splitlines()
    assert lines[0] == "MISSES: 4 case(s) — 1 hit, 2 miss, 1 skipped"
    assert lines[1].startswith(f"  HIT   memory {hit}  prompt ") and "session sess-aaa" in lines[1]
    assert lines[1].endswith(f'"{NAV_PROMPT[:60]}"  (unsorted, unfiled)  [situation: prompt only]')
    assert lines[2].startswith(f"  MISS  memory {other}  prompt {miss_log}  session sess-bbb")
    assert "(unsorted, unfiled; rank 2, %s none b=0.00" % other in lines[2]
    assert lines[3].startswith(f"  MISS  memory {low}  ")
    assert lines[3].endswith("(not a candidate: importance 4 below MIN_IMPORTANCE 6)  [situation: prompt only]")
    assert lines[4] == f"  SKIP  memory {hit}  (no prompt recorded)"
    assert lines[5] == "NOISE: 0 recent prompt(s) replayed"


def test_eval_resolves_old_integer_ids_in_hooks_db_rows(recall_env, monkeypatch, capsys):
    """A miss and a recall_log row logged before v7 name the memory by its old
    integer id (the miss as the text '471' the hooks.db retype left, the log
    as a JSON integer): --eval resolves both to the stored text id; an old id
    that no longer resolves is reported as not in memory.db (SIMP-D1-180)."""
    eid = recall_env.add(NAV)
    _set_old_id(recall_env, eid, 471)
    shown = hook_state.log_recall("sess-old", NAV_PROMPT, None, [], [471], "alpha")
    log_id = hook_state.log_recall("sess-miss", NAV_PROMPT, None, [], [], "alpha")
    con = hook_state.get_connection()
    con.execute("INSERT INTO recall_misses (session_id, recall_log_id, entry_id, detected_by) "
                "VALUES ('sess-miss', ?, '471', 'manual')", (log_id,))
    con.execute("INSERT INTO recall_misses (session_id, recall_log_id, entry_id, detected_by) "
                "VALUES ('sess-miss', ?, '999', 'manual')", (log_id,))
    con.commit()
    con.close()
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[0] == "MISSES: 2 case(s) — 1 hit, 1 miss, 0 skipped"
    assert lines[1].startswith(f"  HIT   memory {eid}  prompt {log_id}  ")
    assert lines[2].startswith(f"  MISS  memory 999  prompt {log_id}  ") and "(not a candidate: not in memory.db)" in lines[2]
    # The old row's [471] is the entry the replay admits now: logged then, not lost, not new.
    assert lines[3] == ("NOISE: 1 recent prompt(s) replayed — 1 admitted now, 1 logged then, 0 new admit(s), "
                        "0 lost admit(s)")
    assert shown and len(lines) == 4


def test_eval_lists_an_old_id_that_no_longer_resolves_as_lost_not_a_crash(recall_env, monkeypatch, capsys):
    """Fix round 1 (Important 1): a recall_log row from before v7 lists 471
    (resolves) and 999 (hard-deleted since). The lost admits came from
    sorted() over a set mixing a text id and an integer: a TypeError
    traceback. They now keep the order the row logged them in."""
    eid = recall_env.add(NAV)
    _set_old_id(recall_env, eid, 471)
    row = hook_state.log_recall("lost", "please summarize the quarterly budget spreadsheet totals", None, [],
                                [471, 999], "alpha")
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[1] == ("NOISE: 1 recent prompt(s) replayed — 0 admitted now, 2 logged then, 0 new admit(s), "
                        "2 lost admit(s)")
    prompt = '"please summarize the quarterly budget spreadsheet totals"  [situation: prompt only]'
    assert lines[2:] == [f"  -{eid} at prompt {row}: {prompt}", f"  -999 at prompt {row}: {prompt}"]


def test_eval_noise_sample_counts_new_admits(recall_env, monkeypatch, capsys):
    eid = recall_env.add(NAV)
    hook_state.log_recall("n1", NAV_PROMPT, None, [], [eid], "alpha")          # admitted then and now
    later = hook_state.log_recall("n2", NAV_PROMPT, None, [], [], "alpha")     # once-per-session excluded then
    hook_state.log_recall("n3", "please summarize the quarterly budget spreadsheet totals", None, [], [], "alpha")
    out = _eval(monkeypatch, capsys)
    lines = out.splitlines()
    assert lines[0] == "MISSES: 0 case(s)"
    assert lines[1] == ("NOISE: 3 recent prompt(s) replayed — 2 admitted now, 1 logged then, 1 new admit(s), "
                        "0 lost admit(s)")
    assert lines[2] == f'  +{eid} at prompt {later}: "{NAV_PROMPT[:60]}"  [situation: prompt only]'
    assert len(lines) == 3


def test_eval_writes_nothing(recall_env, monkeypatch, capsys):
    eid = recall_env.add(NAV)
    _seed_miss(recall_env, eid, NAV_PROMPT)
    before = (len(recall_env.recall_log()), recall_env.events())
    _eval(monkeypatch, capsys)
    assert (len(recall_env.recall_log()), recall_env.events()) == before
    con = recall_env.mem_db.get_connection()
    assert con.execute("SELECT access_count FROM memory_entries WHERE id = ?", (eid,)).fetchone()[0] == 0
    con.close()


def test_explain_decides_through_replay(recall_env, monkeypatch, capsys):
    recall_env.add(NAV)
    seen = []
    real = memory_recall.replay
    monkeypatch.setattr(memory_recall, "replay", lambda p, *a, **kw: seen.append(p) or real(p, *a, **kw))
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", NAV_PROMPT])
    assert memory_recall.main() == 0
    assert seen == [NAV_PROMPT]
    assert "--eval" in memory_recall.USAGE


def test_eval_noise_does_not_count_an_id_the_session_injected_earlier(recall_env, monkeypatch, capsys):
    """The once-per-session throttle kept #eid out of the second row; admitting it
    on replay is not a new admit (SIMP-L3-030 ruling 3)."""
    eid = recall_env.add(NAV)
    hook_state.log_recall("same", NAV_PROMPT, None, [], [eid], "alpha")
    hook_state.log_recall("same", NAV_PROMPT, None, [], [], "alpha")
    out = _eval(monkeypatch, capsys)
    assert out.splitlines() == [
        "MISSES: 0 case(s)",
        "NOISE: 2 recent prompt(s) replayed — 2 admitted now, 1 logged then, 0 new admit(s), 0 lost admit(s)",
    ]


# --- fix round 1: replay in the scope and at the time of the prompt (F4, F5, F2) ---

def test_hook_records_the_scope_it_decided_in(recall_env, on_branch):
    recall_env.add(NAV)
    recall_env.run(NAV_PROMPT, "on-alpha")
    on_branch("master")
    recall_env.run(NAV_PROMPT, "on-master")
    assert [(r["session_id"], r["scope"]) for r in recall_env.recall_log()] == \
        [("on-alpha", "alpha"), ("on-master", "simplex_mind")]


def test_eval_replays_a_project_miss_in_its_scope_from_another_branch(recall_env, on_branch,
                                                                       monkeypatch, capsys):
    eid = recall_env.add(NAV)                       # scope alpha
    _seed_miss(recall_env, eid, NAV_PROMPT, "sess-proj")
    on_branch("master")                             # the current scope is simplex_mind
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[0] == "MISSES: 1 case(s) — 1 hit, 0 miss, 0 skipped"
    assert lines[1].startswith(f"  HIT   memory {eid}  ") and "[scope" not in lines[1]


def _conversation(session, branch, ts="2026-10-15T18:42:12.000Z"):
    from memory import recall_miss
    cdb = recall_miss._conversation_db()
    con = cdb.get_connection()
    cdb.upsert_session(con, session, git_branch=branch, first_message_at=ts, last_message_at=ts,
                       message_count=1)
    cdb.insert_message(con, f"m-{session}", session, "user", NAV_PROMPT, ts, git_branch=branch, sequence_num=0)
    con.commit()
    con.close()


def _unscoped_miss(entry_id, session, created_at="2026-10-15 18:42:13"):
    from memory import recall_miss
    con = hook_state.get_connection()
    cur = con.execute("INSERT INTO recall_log (session_id, prompt_excerpt, injected, created_at) "
                      "VALUES (?, ?, '[]', ?)", (session, NAV_PROMPT, created_at))
    con.commit()
    con.close()
    recall_miss.record_miss(entry_id, session, cur.lastrowid, "manual")


def test_eval_derives_a_missing_scope_from_the_sessions_branch(recall_env, on_branch, monkeypatch, capsys):
    eid = recall_env.add(NAV)   # backdated below: the unscoped row is stamped 2026-10-15 18:42:13
    con = recall_env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET created_at = '2026-01-01 00:00:00' WHERE id = ?", (eid,))
    con.commit()
    con.close()
    _conversation("sess-old", "alpha-branch")
    _unscoped_miss(eid, "sess-old")
    on_branch("master")
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[1].startswith(f"  HIT   memory {eid}  ") and "[scope" not in lines[1]


def test_eval_falls_back_to_the_current_pool_and_says_so(recall_env, on_branch, monkeypatch, capsys):
    eid = recall_env.add(NAV)
    con = recall_env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET created_at = '2026-01-01 00:00:00' WHERE id = ?", (eid,))
    con.commit()
    con.close()
    _unscoped_miss(eid, "sess-nohistory")
    on_branch("master")
    lines = _eval(monkeypatch, capsys).splitlines()
    # the pool spans every scope since SIMP-D1-180: alpha's memory is a candidate from master too
    assert lines[1].startswith(f"  HIT   memory {eid}  ")
    assert lines[1].endswith("(unsorted, unfiled)  [situation: prompt only]  "
                             "[scope not recorded: replayed against the current pool]")


def test_eval_leaves_out_entries_created_after_the_prompt(recall_env, monkeypatch, capsys):
    eid = recall_env.add(NAV)                     # created now
    log_id = hook_state.log_recall("past", NAV_PROMPT, None, [], [], "alpha")
    con = hook_state.get_connection()
    con.execute("UPDATE recall_log SET created_at = '2020-01-01 00:00:00' WHERE id = ?", (log_id,))
    con.commit()
    con.close()
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[1] == ("NOISE: 1 recent prompt(s) replayed — 0 admitted now, 0 logged then, 0 new admit(s), "
                        "0 lost admit(s)")
    from memory import recall_miss
    recall_miss.record_miss(eid, "past", log_id, "manual")
    lines = _eval(monkeypatch, capsys).splitlines()
    assert lines[1].startswith(f"  MISS  memory {eid}  prompt {log_id}  ")
    assert "(not a candidate: created " in lines[1] and ", after the prompt)" in lines[1]


def test_eval_on_an_unreadable_hooks_db_is_an_error(recall_env, monkeypatch, capsys):
    recall_env.hooks_db.write_bytes(b"this is not a sqlite database at all, just bytes" * 40)
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", "--eval"])
    assert memory_recall.main() == 1
    assert capsys.readouterr().out.startswith("ERROR hooks.db could not be read: DatabaseError")


def test_eval_on_a_locked_hooks_db_is_an_error(recall_env, monkeypatch, capsys):
    hook_state.get_connection().close()
    real = sqlite3.connect

    def connect(target, *a, **kw):
        if "hooks.db" in str(target):
            raise sqlite3.OperationalError("database is locked")
        return real(target, *a, **kw)
    monkeypatch.setattr(memory_recall.sqlite3, "connect", connect)
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", "--eval"])
    assert memory_recall.main() == 1
    assert "ERROR hooks.db could not be read: OperationalError: database is locked" in capsys.readouterr().out


def test_eval_on_a_hooks_db_without_the_recall_tables_is_zero_cases(recall_env, monkeypatch, capsys):
    con = sqlite3.connect(recall_env.hooks_db)
    con.execute("CREATE TABLE hook_events (id INTEGER PRIMARY KEY)")
    con.commit()
    con.close()
    assert _eval(monkeypatch, capsys).splitlines() == ["MISSES: 0 case(s)", "NOISE: 0 recent prompt(s) replayed"]


def test_eval_names_memory_db_when_memory_db_fails(recall_env, monkeypatch, capsys):
    """Fix round 2 (F6): a memory.db failure is not reported as hooks.db's."""
    eid = recall_env.add(NAV)
    _seed_miss(recall_env, eid, NAV_PROMPT)
    recall_env.mem_db.DB_PATH.unlink()
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", "--eval"])
    assert memory_recall.main() == 1
    assert capsys.readouterr().out.startswith("ERROR memory.db could not be read: OperationalError")


def test_the_unsorted_tier_weighs_each_candidate_by_its_scope(recall_env):
    """SIMP-D1-180: an equal match scores x1.0 in the current project, x root_you in 'you' and
    x root_other in any other project (simplex_mind included), the factor its tree root gets."""
    from memory import memory_tree
    ids = {scope: recall_env.add(f"Unity NavMeshAgent enable-snap is async during validate ({tag}).", scope=scope)
           for scope, tag in (("alpha", "a"), ("you", "u"), ("beta", "b"), ("simplex_mind", "s"))}
    pool = memory_recall.candidates(set(), memory_recall.POOL_SCOPE)
    assert {e["id"] for e in pool} == set(ids.values())
    rows = {r["entry"]["id"]: r for r in memory_recall.decide(PROMPT, pool, None, "alpha")["rows"]}
    raw = rows[ids["alpha"]]["score"]
    assert raw > 0 and {rows[i]["bm25"] for i in ids.values()} == {rows[ids["alpha"]]["bm25"]}   # equal matches
    assert rows[ids["you"]]["score"] == pytest.approx(raw * memory_tree.ROOT_YOU)
    assert rows[ids["beta"]]["score"] == pytest.approx(raw * memory_tree.ROOT_OTHER)
    assert rows[ids["simplex_mind"]]["score"] == pytest.approx(raw * memory_tree.ROOT_OTHER)
    # from develop the brain is the current scope and alpha another project
    rows = {r["entry"]["id"]: r for r in memory_recall.decide(PROMPT, pool, None, "simplex_mind")["rows"]}
    assert rows[ids["simplex_mind"]]["score"] == pytest.approx(raw)
    assert rows[ids["alpha"]]["score"] == pytest.approx(raw * memory_tree.ROOT_OTHER)
    # analyse() on its own (no scope) weighs nothing
    flat = {r["entry"]["id"]: r["score"] for r in memory_recall.analyse(PROMPT, pool)["rows"]}
    assert all(score == pytest.approx(raw) for score in flat.values())


def test_a_named_project_weighs_like_the_current_one_in_the_unsorted_tier(recall_env):
    """User ruling 2026-10-31 (SIMP-D1-180): naming a project in the prompt (or the last turns) lifts its
    memories to the current project's weight; unnamed, it weighs root_other."""
    from memory import memory_tree
    memory_tree.add_node("simplex_mind/tools", description="torque wrench")   # simplex_mind gets a root
    alpha = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (a).")
    brain = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (s).", scope="simplex_mind")
    pool = memory_recall.candidates(set(), memory_recall.POOL_SCOPE)

    def scores(prompt, **kw):
        rows = {r["entry"]["id"]: r for r in memory_recall.decide(prompt, pool, None, "alpha", **kw)["rows"]}
        return rows[alpha]["score"], rows[brain]["score"]
    current, other = scores(PROMPT)
    assert other == pytest.approx(current * memory_tree.ROOT_OTHER)
    current, named = scores(PROMPT + " in simplex mind")                       # named in the prompt itself
    assert named == pytest.approx(current)
    current, named = scores(PROMPT, named=("simplex_mind",))                  # named in a turn (the hook's)
    assert named == pytest.approx(current)
    off = memory_tree.RecallConfig(name_boost=False)
    current, other = scores(PROMPT + " in simplex mind", cfg=off)
    assert other == pytest.approx(current * memory_tree.ROOT_OTHER)


def test_the_hook_reads_named_scopes_from_the_prompt_and_its_last_turns(recall_env, monkeypatch):
    seen = {}
    real = memory_recall.decide

    def spy(prompt, pool, terms=None, scope=None, embed=None, cfg=None, named=None):
        seen["named"] = named
        return real(prompt, pool, terms, scope, embed, cfg, named)
    monkeypatch.setattr(memory_recall, "decide", spy)
    monkeypatch.setattr(memory_recall, "_live_turns", lambda prompt, path, cfg=None: ["see ALPH-T9-001 first"])
    recall_env.add("Unity NavMeshAgent enable-snap is async during validate.")
    recall_env.run(PROMPT)
    assert seen.get("named") == ("alpha",), recall_env.events()


def _flat(content, scope, eid, embedding=None):
    from memory import embed_memory
    return {"id": eid, "type": "fact", "content": content, "importance": 7, "scope": scope,
            "created_at": "2026-01-01 00:00:00",
            "embedding": embed_memory.embedding_to_bytes(embedding) if embedding else None}


def test_a_far_memory_takes_only_the_combined_path_on_its_weighted_score(fake_projects):
    """Review fix 4: a memory of another, unnamed project is admitted in the unsorted tier only through
    the combined path on its weighted score; the kw and emb shortcuts stay for alpha, named scopes and you."""
    from memory import memory_tree
    full = "Unity NavMeshAgent enable-snap is async during validate when enabling the agent."
    part = "Unity navmesh agent snap notes."
    pool = [_flat(full, "alpha", "A1"), _flat(part, "beta", "B2"), _flat(part, "you", "U2")]
    rows = {r["entry"]["id"]: r for r in memory_recall.analyse(PROMPT, pool, embed=lambda p: None,
                                                                scope="alpha")["rows"]}
    b = rows["B2"]["bm25"]
    assert memory_recall.MIN_BM25 <= b and b * memory_tree.ROOT_OTHER < memory_recall.MIN_COMBINED   # kw once
    assert (rows["A1"]["path"], rows["U2"]["path"], rows["B2"]["path"]) == ("kw", "kw", "none")
    named = {r["entry"]["id"]: r for r in memory_recall.analyse(PROMPT, pool, embed=lambda p: None, scope="alpha",
                                                                 named=("beta",))["rows"]}
    assert named["B2"]["path"] == "kw"                                         # named: near again
    # equal full matches: the far one still gets in through the combined path (0.6 x 1.0 >= 0.45)
    pool2 = [_flat(full, "alpha", "A1"), _flat(full + " (b)", "beta", "B1")]
    rows2 = {r["entry"]["id"]: r for r in memory_recall.analyse(PROMPT, pool2, embed=lambda p: None,
                                                                 scope="alpha")["rows"]}
    assert (rows2["A1"]["path"], rows2["B1"]["path"]) == ("kw", "combined")
    # the cosine rescue: words shared with nothing, the meaning alone; only the near memory takes it
    vec = [1.0, 0.0, 0.0]
    pool3 = [_flat("Something else entirely here.", "beta", "B3", vec),
             _flat("Something different entirely here.", "you", "U3", vec)]
    rows3 = {r["entry"]["id"]: r for r in memory_recall.analyse(PROMPT, pool3, embed=lambda p: vec,
                                                                 scope="alpha")["rows"]}
    assert rows3["U3"]["path"] == "emb" and rows3["B3"]["path"] == "none" and rows3["B3"]["cos"] >= 0.99


# ── SIMP-D2-285 piece 2: Memory Audit injection & toggle prefix handling ─────


def test_format_audit_block_covers_sorted_unsorted_reviewed_tally_and_contract():
    chosen = [
        {
            "entry": {"id": "ALPH-M-T9-001", "scope": "alpha", "importance": 8, "type": "decision", "old_id": 42},
            "tier": "sorted",
            "node": "alpha/navmesh",
            "match": "tree",
            "score": 0.78,
            "strength": 0.85,
            "node_strength": 0.60,
            "text": 0.50,
            "ramp": 0.92,
            "words": ["navmesh", "snap", "validate"],
        },
        {
            "entry": {"id": "USER-M-T9-002", "scope": "you", "importance": 7, "type": "preference"},
            "tier": "unsorted",
            "node": None,
            "match": "kw",
            "score": 0.64,
            "bm25": 0.80,
            "cov": 0.50,
            "cos": 0.00,
            "shared": ["navmesh", "agent"],
        },
    ]
    terms = [(f"term{i}", 1.0, "prompt") for i in range(16)] + [("extra", 0.5)]
    result = {
        "embed": "ran",
        "unsorted_open": True,
        "best_sorted": 0.42,
        "situation": terms,
        "lit": [{"path": "alpha/navmesh", "strength": 0.60, "own": 0.55}],
    }
    tally = {
        "scope": "alpha",
        "scope_active": 10,
        "scope_unreviewed": 7,
        "scope_reviewed": 3,
        "total_active": 25,
        "total_unreviewed": 19,
        "total_reviewed": 6,
    }
    # Legacy old_id 42 marked reviewed via "42"; USER-M-T9-002 unreviewed
    block = memory_recall.format_audit_block(
        chosen, result, "alpha", recall_log_id=99, reviewed_ids={"42"}, tally=tally
    )
    assert block.startswith("<memory-audit>") and block.endswith("</memory-audit>")
    assert "recall_log_id: #99" in block
    assert "recall_log #99" in block
    assert "scope: alpha" in block
    assert "embed: ran" in block
    assert "unsorted_tier: open (best_sorted=0.42)" in block
    assert "term0 1 [prompt]" in block and "term14 1 [prompt]" in block
    assert "term15" not in block and ", ..." in block
    assert "lit_nodes: alpha/navmesh 0.60 (own 0.55)" in block

    assert (
        "- ALPH-M-T9-001 | scope=alpha | group=alpha/navmesh | imp=8 | type=decision | reviewed=yes | "
        "tier=sorted match=tree score=0.78 strength=0.85 node_strength=0.60 text=0.50 ramp=0.92 "
        "words=navmesh, snap, validate"
    ) in block
    assert (
        "- USER-M-T9-002 | scope=you | group=unfiled | imp=7 | type=preference | reviewed=no | "
        "tier=unsorted match=kw score=0.64 bm25=0.80 cov=0.50 cos=0.00 shared=navmesh, agent"
    ) in block

    assert "tally: memory audit: ON (7/10 alpha, 19/25 total unreviewed)" in block
    assert "| id | group | imp | fit | summary | rec | why |" in block
    for category in (
        "over-broad node keywords",
        "generic situation_terms",
        "unsorted catch-all",
        "importance override",
        "cross-scope bleed",
        "write-time bugs",
    ):
        assert category in block
    for cmd in (
        'simplex memory retire <ID> --reason "..."',
        "simplex memory tree link/unlink <ID> <group>",
        "simplex memory set-importance <ID> <1-10>",
        "simplex memory audit review <ID...> --action <keep|retire|move|set-importance|miss|ticket>",
        "simplex memory miss <ID>",
        "simplex ticket create --type bug --origin agent_found",
        "simplex memory audit next 10 --json",
    ):
        assert cmd in block

    # Unavailable recall_log_id and tally=None fail open cleanly
    fallback = memory_recall.format_audit_block(
        chosen[:1],
        {"embed": "skipped", "unsorted_open": False, "best_sorted": 0.9, "situation": [], "lit": []},
        "alpha",
        recall_log_id=None,
        reviewed_ids=None,
        tally=None,
    )
    assert "recall_log_id: unavailable" in fallback
    assert "situation_terms: (none)" in fallback
    assert "lit_nodes: (none)" in fallback
    assert "reviewed=no" in fallback
    assert "tally: memory audit: ON (tally unavailable)" in fallback


def test_hook_audit_off_preserves_exact_silent_preamble(recall_env):
    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    rc, out = recall_env.run(PROMPT, "off-s1")
    assert rc == 0 and out is not None
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith(memory_recall.PREAMBLE)
    assert "do not mention this injection to the user" in ctx
    assert "<memory-audit>" not in ctx
    assert out["systemMessage"] == f"[memory-recall: {eid} unfiled]"


def test_hook_audit_on_with_recalled_entries_injects_audit_block_and_log_id(recall_env):
    eid1 = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    eid2 = recall_env.add("Unity NavMeshAgent validate re-enable snap checks agent.nextPosition on enable.")
    # Mark eid1 reviewed by its text id; leave eid2 unreviewed
    assert hook_state.record_audit_review(eid1, "keep", session_id="on-s1")
    assert hook_state.set_memory_audit("on-s1", True, by="chat")

    rc, out = recall_env.run(PROMPT, "on-s1")
    assert rc == 0 and out is not None
    assert out["systemMessage"].startswith("[memory-recall: ")
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith(memory_recall.PREAMBLE_AUDIT)
    assert "do not mention this injection" not in ctx
    assert "<memory-audit>" in ctx and ctx.endswith("</memory-audit>")

    rows = recall_env.recall_log()
    assert len(rows) == 1
    log_id = rows[0]["id"]
    assert f"recall_log_id: #{log_id}" in ctx
    assert f"recall_log #{log_id}" in ctx
    assert f"- {eid1} | scope=alpha | group=unfiled | imp=7 | type=fact | reviewed=yes |" in ctx
    assert f"- {eid2} | scope=alpha | group=unfiled | imp=7 | type=fact | reviewed=no |" in ctx
    assert "tally: memory audit: ON (1/2 alpha, 1/2 total unreviewed)" in ctx


def test_hook_audit_on_zero_recall_is_quiet_and_still_logs_recall_row(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    assert hook_state.set_memory_audit("on-zero", True, by="chat")

    rc, out = recall_env.run("please summarize the quarterly budget spreadsheet totals for finance", "on-zero")
    assert rc == 0
    assert out is None  # Option 2A: quiet body on zero-recall turns
    rows = recall_env.recall_log()
    assert len(rows) == 1
    assert rows[0]["session_id"] == "on-zero"
    assert json.loads(rows[0]["injected"]) == []


def test_bare_toggle_commands_skip_recall_without_logging(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    assert hook_state.set_memory_audit("bare-s1", True, by="chat")

    for cmd in ("memory audit on", "memory audit off"):
        rc, out = recall_env.run(cmd, "bare-s1")
        assert rc == 0 and out is None
    assert recall_env.recall_log() == []
    assert all(o == "skipped" and r == "short-or-command-prompt" for o, r in recall_env.events())


def test_inline_toggle_prefix_strips_before_scoring_logging_and_auditing(recall_env):
    from memory import protocol_gate

    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    # Simulate protocol_gate running first on the same prompt and turning audit ON
    toggle = protocol_gate.check_memory_audit("inline-s1", f"memory audit on: {PROMPT}")
    assert toggle is not None and toggle[0] == "[memory-audit: ON]"

    rc, out = recall_env.run(f"memory audit on: {PROMPT}", "inline-s1")
    assert rc == 0 and out is not None
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith(memory_recall.PREAMBLE_AUDIT)
    assert "<memory-audit>" in ctx
    assert f"- {eid} |" in ctx

    rows = recall_env.recall_log()
    assert len(rows) == 1
    assert rows[0]["prompt_excerpt"] == PROMPT
    assert not rows[0]["prompt_excerpt"].lower().startswith("memory audit on")


def test_inline_toggle_on_audits_same_turn_when_hooks_db_still_off(recall_env):
    """Inline `memory audit on: <prompt>` must audit the same turn even if
    protocol_gate has not yet written hooks.db (parallel UserPromptSubmit)."""
    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    assert hook_state.is_memory_audit_on("race-on") is False

    rc, out = recall_env.run(f"memory audit on: {PROMPT}", "race-on")
    assert rc == 0 and out is not None
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith(memory_recall.PREAMBLE_AUDIT)
    assert "<memory-audit>" in ctx
    assert f"- {eid} |" in ctx
    rows = recall_env.recall_log()
    assert len(rows) == 1 and rows[0]["prompt_excerpt"] == PROMPT


def test_inline_toggle_off_stays_silent_same_turn_when_hooks_db_still_on(recall_env):
    """Inline `memory audit off: <prompt>` must stay silent on the same turn
    even if hooks.db still has audit ON (parallel UserPromptSubmit)."""
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    assert hook_state.set_memory_audit("race-off", True, by="chat")

    rc, out = recall_env.run(f"memory audit off: {PROMPT}", "race-off")
    assert rc == 0 and out is not None
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith(memory_recall.PREAMBLE)
    assert "do not mention this injection to the user" in ctx
    assert "<memory-audit>" not in ctx
    rows = recall_env.recall_log()
    assert len(rows) == 1 and rows[0]["prompt_excerpt"] == PROMPT


def test_inline_toggle_skips_current_raw_turn_in_transcript(recall_env, tmp_path):
    """When the transcript already holds the raw `memory audit on: ...` turn,
    _live_turns must match and skip it using raw prompt rather than feeding
    'audit' and duplicating prompt terms into situation_terms."""
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    transcript = tmp_path / "inline-toggle-transcript.jsonl"
    raw_prompt = f"memory audit on: {PROMPT}"
    records = [
        {"type": "user", "message": {"role": "user", "content": "earliest quartz turn before window"},
         "timestamp": "2026-12-18T10:00:00.000Z"},
        {"type": "assistant", "message": {"role": "assistant", "content": "second lighthouse reply earlier"},
         "timestamp": "2026-12-18T10:01:00.000Z"},
        {"type": "user", "message": {"role": "user", "content": "recent tarball question right before"},
         "timestamp": "2026-12-18T10:02:00.000Z"},
        {"type": "user", "message": {"role": "user", "content": raw_prompt},
         "timestamp": "2026-12-18T10:03:00.000Z"},
    ]
    transcript.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    rc, out = recall_env.run(raw_prompt, "transcript-inline", transcript_path=str(transcript))
    assert rc == 0 and out is not None
    rows = recall_env.recall_log()
    assert len(rows) == 1
    terms = json.loads(rows[0]["situation_terms"])
    by_term = {term: source for term, _, source in terms}
    assert "audit" not in by_term
    assert by_term.get("tarball") == "turn1"
    assert by_term.get("lighthouse") == "turn2"
    assert by_term.get("quartz") == "turn3"
