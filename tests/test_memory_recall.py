"""memory_recall UserPromptSubmit hook (SIMP-D2-072): inject matching
memory.db entries once per session, scoped to the active project + global,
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

    def run(prompt, session_id="s1"):
        payload = json.dumps({"session_id": session_id, "prompt": prompt}).encode()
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

    return SimpleNamespace(add=add, run=run, events=events, mem_db=mem_db)


PROMPT = "how does the unity navmesh agent snap behave after enabling it during validate"


def test_matching_entry_is_injected_with_marker_and_access_tracking(recall_env):
    eid = recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via "
                         "agent.nextPosition, not transform, after enabling the agent.")
    recall_env.add("Blender MCP PyPI name collision installs the wrong project.")
    rc, out = recall_env.run(PROMPT)
    assert rc == 0 and out is not None
    assert out["systemMessage"] == f"[memory-recall: #{eid}]"
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "<memory-recall>" in ctx and f"#{eid} [fact, importance 7, scope alpha" in ctx
    assert "Blender" not in ctx
    e = recall_env.mem_db.get_connection().execute(
        "SELECT access_count, last_accessed FROM memory_entries WHERE id = ?", (eid,)).fetchone()
    assert e[0] == 1 and e[1] is not None
    assert ("fired", f"#{eid}") in recall_env.events()


def test_injected_once_per_session_then_silent(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition.")
    rc, out = recall_env.run(PROMPT, "once")
    assert out is not None
    rc, out = recall_env.run(PROMPT, "once")
    assert out is None
    assert ("skipped", "no-match") in recall_env.events()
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


def test_low_importance_and_other_project_entries_are_excluded(recall_env):
    recall_env.add("Unity NavMeshAgent enable-snap is async during validate (low).", importance=4)
    recall_env.add("Unity NavMeshAgent enable-snap is async during validate (beta).", scope="beta")
    rc, out = recall_env.run(PROMPT)
    assert out is None
    gid = recall_env.add("Unity NavMeshAgent enable-snap is async during validate (global).", scope="global")
    rc, out = recall_env.run(PROMPT, "g")
    assert out["systemMessage"] == f"[memory-recall: #{gid}]"


def test_at_most_two_entries_and_long_content_capped(recall_env):
    ids = [recall_env.add(f"Unity NavMeshAgent enable-snap async validate variant {i} " + "x" * 2000)
           for i in range(4)]
    rc, out = recall_env.run(PROMPT)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    shown = [i for i in ids if f"#{i} [" in ctx]
    assert len(shown) == memory_recall.MAX_ENTRIES
    assert "..." in ctx and len(ctx) < 2 * memory_recall.ENTRY_CHARS + 800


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
    assert out is not None and f"#{eid}" in out["systemMessage"]


def test_broken_memory_db_degrades_visibly_once(recall_env, monkeypatch):
    monkeypatch.setattr(memory_recall, "candidates", lambda injected: (_ for _ in ()).throw(RuntimeError("db gone")))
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
    assert out is not None and f"#{eid}" in out["systemMessage"]
