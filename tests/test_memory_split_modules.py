"""Every memory reader and writer on the stores (SIMP-D1-180, piece 3b): each
module outside memory_db works in the split layout (one SQLite file per scope,
memory_db.use_db(<folder>): every store at <folder>/<scope>.db) as it works in
the combined one. Scopes come from conftest's fake_projects ('alpha', prefix
ALPH) plus 'simplex_mind' and 'you'. No embedding model is loaded: the
backend is stubbed. Every path is under tmp_path."""
import contextlib
import io
import json
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from memory import embed_memory, hook_state, memory_db, memory_tree


def _rows(path, sql, params=()):
    con = sqlite3.connect(path)
    try:
        return [tuple(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def _add(content, scope="alpha", importance=7, entry_type="fact", tags=None):
    res = memory_db.add_entry(content, entry_type=entry_type, importance=importance, scope=scope, tags=tags)
    assert res["success"], res
    return res["entry"]["id"]


@pytest.fixture
def split(fake_projects, tmp_path, monkeypatch):
    """The split layout in tmp_path/stores (use_db(folder)), alpha registered;
    the embedding backend and recall's prompt embedding are stubbed off."""
    from memory import memory_recall
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    folder = tmp_path / "stores"
    folder.mkdir()
    with memory_db.use_db(folder):
        assert memory_db.layout() == memory_db.SPLIT
        yield SimpleNamespace(folder=folder, tmp=tmp_path, store=lambda scope: folder / f"{scope}.db",
                              proj=fake_projects["proj_dir"])


@pytest.fixture
def combined(fake_projects, tmp_path, monkeypatch):
    """The combined layout on one temp file, the same stubs as `split`."""
    from memory import memory_recall
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    path = tmp_path / "combined.db"
    sqlite3.connect(path).close()
    with memory_db.use_db(path):
        assert memory_db.layout() == memory_db.COMBINED
        yield SimpleNamespace(path=path, tmp=tmp_path)


def _tree_world():
    """Two scopes, each with a node and a linked memory: node ids collide
    across the two stores (both are id 2, the first node below a root)."""
    a = _add("alpha welds its brackets with the tig torch on the fixture table", scope="alpha")
    y = _add("the user wants each step explained in plain words before it runs", scope="you")
    assert memory_tree.add_node("alpha/welding", description="tig welding of brackets")["success"]
    assert memory_tree.add_node("you/explaining", description="how steps are explained")["success"]
    assert memory_tree.link(a, "alpha/welding")["success"]
    assert memory_tree.link(y, "you/explaining")["success"]
    return a, y


# --- memory_tree --------------------------------------------------------------

def test_tree_nodes_and_links_live_in_their_scopes_store(split, on_branch):
    on_branch("develop")                                       # no project: the session scope is simplex_mind
    a, y = _tree_world()
    assert _rows(split.store("alpha"), "SELECT id, path FROM memory_nodes ORDER BY id") == [
        (1, "alpha"), (2, "alpha/welding")]
    assert _rows(split.store("you"), "SELECT id, path FROM memory_nodes ORDER BY id") == [
        (1, "you"), (2, "you/explaining")]
    assert _rows(split.store("alpha"), "SELECT entry_id, node_id FROM memory_node_links") == [(a, 2)]
    assert memory_tree.links_of(a) == ["alpha/welding"] and memory_tree.links_of(y) == ["you/explaining"]
    assert "weld" in {k["term"] for k in memory_tree.keywords("alpha/welding")["keywords"]}
    assert [r["path"] for r in memory_tree.get_tree()["roots"]] == ["you"]      # simplex_mind has no root yet
    shown = memory_tree.get_tree("alpha", members=True)
    assert shown["nodes"] == 2 and shown["roots"][0]["children"][0]["members"][0]["id"] == a
    assert not split.store("simplex_mind").exists()           # nothing opened a store it did not need


def test_a_link_to_another_scopes_node_is_refused_with_the_scope_rule(split):
    a, y = _tree_world()
    res = memory_tree.link(a, "you/explaining")
    assert res["success"] is False and "a memory links under its own scope's nodes only" in res["error"]
    res = memory_tree.link_many([(a, "you/explaining"), (y, "you/explaining"), ("ALPH-M-T9-999", "alpha/welding")])
    assert res["added"] == 0 and res["existing"] == 1 and res["refused"] == 2
    assert "own scope's nodes only" in res["refusals"][0]["error"]
    assert res["refusals"][1]["error"] == "memory entry ALPH-M-T9-999 not found"
    assert memory_tree.link(a, "beta/nothing")["error"].startswith("unknown scope 'beta'")
    assert memory_tree.check_link("alpha", "alpha/none") == "no active node 'alpha/none'"


def test_link_many_links_into_several_stores_in_one_call(split):
    _tree_world()
    a2 = _add("alpha grinds every tig weld flush before paint", scope="alpha")
    y2 = _add("the user reads each plain step explanation before approving", scope="you")
    res = memory_tree.link_many([(a2, "alpha/welding"), (y2, "you/explaining")], source="backfill")
    assert (res["added"], res["refused"]) == (2, 0)
    assert res["rebuilt"] == ["alpha/welding", "you/explaining"]
    assert len(_rows(split.store("alpha"), "SELECT 1 FROM memory_node_links")) == 2
    assert len(_rows(split.store("you"), "SELECT 1 FROM memory_node_links")) == 2


def test_move_merge_and_unlink_work_inside_one_store(split):
    a, _ = _tree_world()
    assert memory_tree.add_node("alpha/fab", description="fabrication")["success"]
    assert memory_tree.move_node("alpha/welding", "alpha/fab")["new"] == "alpha/fab/welding"
    res = memory_tree.move_node("alpha/fab", "you/explaining")
    assert res["success"] is False and "nodes move within one scope" in res["error"]
    res = memory_tree.merge_node("alpha/fab/welding", "you/explaining")
    assert res["success"] is False and "nodes merge within one scope" in res["error"]
    assert memory_tree.merge_node("alpha/fab/welding", "alpha/fab")["links"] == 1
    assert memory_tree.links_of(a) == ["alpha/fab"]
    assert memory_tree.unlink(a, "alpha/fab")["success"] and memory_tree.links_of(a) == []
    assert memory_tree.keywords("simplex_mind/none")["error"] == "no active node 'simplex_mind/none'"


def test_file_auto_and_the_tree_state_stay_in_the_split_folder(split):
    _tree_world()
    loose = _add("brain digest stays byte stable for a whole session", scope="simplex_mind")
    assert memory_tree.tree_built() and memory_tree.has_nodes("alpha") and not memory_tree.has_nodes("simplex_mind")
    assert memory_tree.file_auto(loose, "brain digest stays byte stable", "simplex_mind") == {
        "path": "simplex_mind/unsorted", "score": None}
    assert _rows(split.store("simplex_mind"), "SELECT path FROM memory_nodes ORDER BY path") == [
        ("simplex_mind",), ("simplex_mind/unsorted",)]
    assert memory_tree.tree_state_path() == split.folder / memory_tree.TREE_STATE_NAME   # F26: inside the copy
    status = memory_tree.tree_status()
    assert (status["exists"], status["active"], status["placed"], status["unsorted"], status["nodes"]) == (
        True, 3, 3, 1, 3)


def test_the_walk_reads_every_store_and_keys_keywords_by_path(split):
    a, y = _tree_world()
    assert memory_tree._root_scopes() == ["alpha", "you"]
    nodes, keywords, links = memory_tree._tree_rows(memory_tree.walk_roots("alpha"))
    assert set(nodes) == {"alpha", "alpha/welding", "you", "you/explaining"}
    assert "weld" in keywords["alpha/welding"] and "weld" not in keywords["you/explaining"]
    assert links == [(a, "alpha/welding"), (y, "you/explaining")]
    walked = memory_tree.walk([["tig", 1.0, "prompt"], ["weld", 1.0, "prompt"], ["bracket", 1.0, "prompt"]],
                              scope="alpha")
    assert walked["lit"][0]["path"] == "alpha/welding" and a in walked["memories"]
    assert memory_tree.term_specificity("alpha")


def test_member_keywords_are_the_same_in_both_layouts(fake_projects, tmp_path, monkeypatch):
    """F24: a project node's idf pool holds the 'you' memories in the split
    layout too, so its member keyword weights equal the combined file's."""
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})

    def build():
        ids = [_add(text, scope=scope) for text, scope in (
            ("alpha welds brackets with the tig torch", "alpha"),
            ("alpha welds frames with the mig torch", "alpha"),
            ("the user wants welds explained before brackets are cut", "you"),
            ("the user wants torch settings written down", "you"),
            ("the brain keeps a byte stable digest", "simplex_mind"))]
        assert memory_tree.add_node("alpha/welding", description="welding")["success"]
        assert memory_tree.link_many([(ids[0], "alpha/welding"), (ids[1], "alpha/welding")])["added"] == 2
        return memory_tree.keywords("alpha/welding")["keywords"]

    one = tmp_path / "one.db"
    sqlite3.connect(one).close()
    with memory_db.use_db(one):
        combined = build()
    folder = tmp_path / "stores"
    folder.mkdir()
    with memory_db.use_db(folder):
        split = build()
        # The alpha store alone (the pool before the fix) gives other weights: the test can tell.
        pred_sql, pred_params = memory_db.scope_predicate("alpha")
        monkeypatch.setattr(memory_tree, "_idf_pool", lambda conn, scope: [r[0] or "" for r in conn.execute(
            f"SELECT content FROM memory_entries WHERE {pred_sql}", pred_params)])
        conn = memory_db.get_connection("alpha")
        try:
            memory_tree.rebuild_keywords(2, conn=conn)
            conn.commit()
        finally:
            conn.close()
        own_store_only = memory_tree.keywords("alpha/welding")["keywords"]
    assert split == combined and own_store_only != combined


def test_rebuild_keywords_without_a_connection_is_refused_in_the_split_layout(split):
    _tree_world()
    res = memory_tree.rebuild_keywords(2)
    assert res["success"] is False and "pass the store's connection" in res["error"]


# --- memory_recall ------------------------------------------------------------

def _recall(monkeypatch, prompt, session_id="s1"):
    from memory import memory_recall
    payload = json.dumps({"session_id": session_id, "prompt": prompt}).encode()
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = memory_recall.main()
    out = buf.getvalue().strip()
    return rc, (json.loads(out) if out else None)


PROMPT = "how does the unity navmesh agent snap behave after enabling it during validate"


def test_recall_injects_from_every_store_and_touches_each_in_its_own(split, monkeypatch, on_branch):
    on_branch("alpha-branch")
    a = _add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition after "
             "enabling the agent.", scope="alpha")
    y = _add("The user wants the unity navmesh agent snap explained before validate changes it.", scope="you")
    rc, out = _recall(monkeypatch, PROMPT)
    assert rc == 0 and out is not None
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert a in ctx and y in ctx
    assert _rows(split.store("alpha"), "SELECT access_count FROM memory_entries WHERE id = ?", (a,)) == [(1,)]
    assert _rows(split.store("you"), "SELECT access_count FROM memory_entries WHERE id = ?", (y,)) == [(1,)]
    assert _rows(split.store("alpha"), "SELECT memory_id FROM memory_access_log") == [(a,)]
    assert sorted(p.name for p in split.folder.iterdir() if p.suffix == ".db") == ["alpha.db", "you.db"]


def test_recall_skips_a_store_it_cannot_open(split, monkeypatch, on_branch):
    on_branch("alpha-branch")
    a = _add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition after "
             "enabling the agent.", scope="alpha")
    split.store("omega").write_bytes(b"not a database at all" * 10)
    rc, out = _recall(monkeypatch, PROMPT)
    assert rc == 0 and out is not None and a in out["hookSpecificOutput"]["additionalContext"]


def test_touch_never_creates_a_file(combined, tmp_path):
    """F22: the access bookkeeping writes only where the memory is; the
    combined file gone (or a store missing) is never created by it."""
    from memory import memory_recall
    a = _add("a fact the hook touches once", scope="alpha")
    memory_recall._touch([a], "s1")
    assert _rows(combined.path, "SELECT access_count FROM memory_entries WHERE id = ?", (a,)) == [(1,)]
    gone = tmp_path / "gone.db"
    memory_db.DB_PATH = gone               # as if the file vanished between the pool and the touch
    try:
        memory_recall._touch([a], "s1")
    finally:
        memory_db.DB_PATH = combined.path
    assert not gone.exists()


def test_explain_reasons_and_stored_ids_read_every_store(split):
    from memory import memory_recall
    a = _add("an alpha fact below the recall floor", scope="alpha", importance=3)
    assert memory_recall._not_candidate_reason(a) == "importance 3 below MIN_IMPORTANCE 6"
    assert memory_recall._not_candidate_reason("YOU-M-T9-404") == "not in memory.db"
    assert memory_recall._stored_ids([a]) == {a: a}


def test_explain_and_the_miss_replay_run_on_the_stores(split, on_branch, monkeypatch, capsys):
    from memory import memory_recall, recall_miss
    on_branch("alpha-branch")
    a = _add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition after "
             "enabling the agent.", scope="alpha")
    low = _add("Unity navmesh agent snap note kept below the recall floor", scope="you", importance=3)
    assert memory_recall.explain(PROMPT) == 0
    assert a in capsys.readouterr().out
    rc, out = _recall(monkeypatch, PROMPT)
    assert rc == 0 and a in out["hookSpecificOutput"]["additionalContext"]
    assert recall_miss.record_miss(low, "s1", 1, "user")["entry_id"] == low
    assert memory_recall.evaluate() == 0
    shown = capsys.readouterr().out
    assert f"MISS  memory {low}" in shown and "not a candidate: importance 3 below MIN_IMPORTANCE 6" in shown


# --- recall_miss, memory_sweep, distiller -------------------------------------

def test_recall_miss_stored_ids_resolve_in_any_store(split):
    from memory import recall_miss
    a = _add("an alpha fact a miss names", scope="alpha")
    y = _add("a rule about the user a miss names", scope="you")
    assert recall_miss.stored_ids([a.lower(), y, "#77"]) == {a.lower(): a, y: y, "#77": "#77"}


def test_sweep_pool_reads_every_store_oldest_first(split):
    from memory import memory_sweep
    first = _add("first alpha event of the sweep", scope="alpha", entry_type="event")
    second = _add("second brain event of the sweep", scope="simplex_mind", entry_type="event")
    con = sqlite3.connect(split.store("simplex_mind"))
    con.execute("UPDATE memory_entries SET created_at = '2020-01-01 00:00:00' WHERE id = ?", (second,))
    con.commit()
    con.close()
    assert [r["id"] for r in memory_sweep.load_pool()] == [second, first]
    order = memory_sweep._rowids()
    assert order[second] < order[first]
    assert memory_sweep._full_content([first, second]) == {first: "first alpha event of the sweep",
                                                           second: "second brain event of the sweep"}
    state = {"pending": [{"id": first, "rule": "stale-event"}, {"id": second, "rule": "stale-event"}],
             "rejected": []}
    memory_db.retire_entry(second, reason="done")
    assert memory_sweep.refresh_pending(state) == 1 and [c["id"] for c in state["pending"]] == [first]
    assert memory_sweep._parse_ids([first.lower(), "x y"], []) == ([first], ["ERROR: not an id: x y"])


def test_distiller_approval_lands_in_the_candidates_scope_store(split, monkeypatch, tmp_path):
    from memory import distiller
    monkeypatch.setattr(distiller, "STATE_PATH", tmp_path / "distiller_state.json")
    monkeypatch.setattr(distiller, "JOURNAL_PATH", tmp_path / "logs" / "distiller.log")
    monkeypatch.setattr(distiller, "session_date", lambda session_id: None)
    content = "alpha cuts every welding bracket from six millimetre steel plate on the shear"
    distiller.save_state({"pending": [{"id": "c1", "content": content,
                                       "type": "fact", "importance": 7, "scope": "alpha", "tags": [],
                                       "session_id": "sess-0001", "branch": "alpha-branch"}],
                          "applied": [], "rejected": []})
    assert distiller.resolve(["c1"], []) == 0
    assert _rows(split.store("alpha"), "SELECT id, content FROM memory_entries") == [("ALPH-M-T9-001", content)]
    assert distiller.dup_hint(content).startswith("ALPH-M-T9-001 (100% overlap)")


# --- search and embeddings ----------------------------------------------------

def test_hybrid_and_semantic_search_read_the_visible_stores(split, monkeypatch):
    from memory import hybrid_search, semantic_search
    a = _add("alpha anneals the bracket steel before bending", scope="alpha", importance=5)
    y = _add("the user wants bracket steel choices explained", scope="you", importance=9)
    _add("the brain bracket steel note seen from simplex_mind only", scope="simplex_mind")
    found = [e["id"] for e in hybrid_search.get_all_entries_for_bm25("alpha")]
    assert found == [y, a]                                 # importance order across the stores
    assert {e["id"] for e in hybrid_search.get_all_entries_for_bm25("*")} == {a, y, "SIMP-M-T9-001"}
    vec = embed_memory.embedding_to_bytes([1.0, 0.0, 0.0])
    for eid in (a, y):
        assert memory_db.store_embedding(eid, vec, "hand")["success"]
    assert [e["id"] for e in semantic_search.get_all_embeddings(project_scope="alpha")] == [y, a]
    monkeypatch.setattr(semantic_search, "get_all_embeddings", lambda **kw: [
        dict(e, embedding=[1.0, 0.0, 0.0]) for e in ({"id": a, "type": "fact", "content": "x"},
                                                     {"id": y, "type": "fact", "content": "y"})])
    similar = semantic_search.find_similar(a, threshold=0.1)
    assert similar["success"] and [r["id"] for r in similar["similar_entries"]] == [y]


def test_embedding_writes_each_vector_in_its_own_store(split, monkeypatch):
    a = _add("an alpha fact to embed", scope="alpha")
    y = _add("a user rule to embed", scope="you")
    monkeypatch.setattr(embed_memory, "generate_embedding", lambda text, client=None: {
        "success": True, "embedding": [0.5, 0.5], "model": "hand", "dimensions": 2, "usage": {"total_tokens": 1}})
    monkeypatch.setattr(embed_memory, "HAS_FASTEMBED", False)
    assert embed_memory.embed_entry(a.lower())["entry_id"] == a
    assert embed_memory.embed_all_pending()["processed"] == 1          # only y was left, one entry at a time
    s = _add("a brain fact embedded by the batched path", scope="simplex_mind")
    monkeypatch.setattr(embed_memory, "HAS_FASTEMBED", True)
    monkeypatch.setattr(embed_memory, "_get_local_model",
                        lambda: SimpleNamespace(embed=lambda texts: [[0.5, 0.5] for _ in texts]))
    done = embed_memory.embed_all_pending()
    assert done["processed"] == 1 and "batch_fallback" not in done
    assert _rows(split.store("simplex_mind"), "SELECT embedding_model FROM memory_entries WHERE id = ?", (s,)) == [
        (embed_memory.LOCAL_EMBEDDING_MODEL,)]
    memory_db.retire_entry(s, reason="kept out of the stats below")
    stats = embed_memory.get_embedding_stats()["stats"]
    assert (stats["total_active_entries"], stats["with_embeddings"], stats["by_model"]) == (2, 2, {"hand": 2})
    assert _rows(split.store("you"), "SELECT embedding_model FROM memory_entries WHERE id = ?", (y,)) == [("hand",)]
    monkeypatch.setattr(embed_memory, "embed_all_pending", lambda batch_size=50, client=None: {
        "success": True, "processed": 0, "failed": 0})
    embed_memory.reindex_all()
    for scope in ("alpha", "you"):
        assert _rows(split.store(scope), "SELECT COUNT(*) FROM memory_entries WHERE embedding IS NOT NULL") == [(0,)]


# --- writers and readers on memory_db -----------------------------------------

def test_memory_write_cli_writes_into_the_scopes_store(split, monkeypatch, capsys):
    from memory import memory_write
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "alpha", "--type", "fact",
                                     "--importance", "6", "--content", "alpha bends its brackets on the brake"])
    memory_write.main()
    assert _rows(split.store("alpha"), "SELECT id FROM memory_entries") == [("ALPH-M-T9-001",)]
    assert memory_write._entry_state("ALPH-M-T9-001") == (True, "alpha")
    assert memory_write._entry_state("ALPH-M-T9-404") is None
    assert memory_write._created_since(["ALPH-M-T9-001"], "2000-01-01 00:00:00") == {"ALPH-M-T9-001"}


def test_memory_read_retire_restore_and_sync_on_the_stores(split, capsys):
    from memory import memory_read, memory_restore, memory_retire, memory_sync
    a = _add("alpha keeps its jigs in bay two", scope="alpha", entry_type="decision", importance=8)
    y = _add("the user prefers short answers", scope="you", entry_type="preference", importance=8)
    assert a in memory_read.describe_entry(a)
    assert {e["id"] for e in memory_read.read_db_entries(project_scope="*")} == {a, y}
    assert memory_retire.main([a, "--reason", "moved to bay three"]) == 0
    assert _rows(split.store("alpha"), "SELECT is_active FROM memory_entries") == [(0,)]
    assert memory_restore.main([a, "--reason", "back in bay two"]) == 0
    assert _rows(split.store("alpha"), "SELECT is_active FROM memory_entries") == [(1,)]
    _add("the brain decided the digest stays byte stable", scope="simplex_mind", entry_type="decision")
    _add("the user works on two machines", scope="you", importance=8)
    block, _ = memory_sync._build_block()     # simplex_mind and 'you' only: MEMORY.md is the brain's
    assert "the brain decided the digest stays byte stable" in block and "the user works on two machines" in block
    assert "alpha keeps its jigs" not in block


# --- session digest and protocol gate -----------------------------------------

def test_digest_shows_recent_decisions_from_every_visible_store(split, on_branch):
    from memory import session_digest
    on_branch("alpha-branch")
    a = _add("alpha decided to weld the frames in house", scope="alpha", entry_type="decision")
    y = _add("the user decided answers stay short", scope="you", entry_type="decision")
    _add("the brain decided something alpha does not see", scope="simplex_mind", entry_type="decision")
    decisions, error = session_digest._get_recent_decisions()
    assert error is None and {d["id"] for d in decisions} == {a, y}


def test_digest_keeps_the_readable_stores_decisions_when_one_store_is_broken(split, on_branch):
    """Review 3b finding 3: an unreadable store loses only its own decisions;
    the section names it on the digest's UNAVAILABLE line."""
    from memory import session_digest
    on_branch("alpha-branch")
    a = _add("alpha decided to weld the frames in house", scope="alpha", entry_type="decision")
    _add("the user decided answers stay short", scope="you", entry_type="decision")
    split.store("you").write_bytes(b"not a database at all" * 10)
    decisions, error = session_digest._get_recent_decisions()
    assert [d["id"] for d in decisions] == [a]
    assert error.startswith(f"memory store(s) unreadable: {split.store('you')} (")
    text = session_digest.generate_digest()
    section = text.split("## Recent Decisions (14d)", 1)[1].split("\n\n", 1)[0]
    assert "alpha decided to weld the frames in house" in section
    assert f"UNAVAILABLE — memory store(s) unreadable: {split.store('you')}" in section


def test_the_gate_reads_the_newest_write_over_every_store(split, monkeypatch):
    from memory import protocol_gate
    monkeypatch.setattr(protocol_gate, "MEMORY_DB", split.tmp / "no-combined.db")
    assert protocol_gate._last_memory_write() == protocol_gate.EPOCH
    _add("alpha tagged fact", scope="alpha", tags=["project:alpha"])
    newest = _add("a newer user rule", scope="you")
    con = sqlite3.connect(split.store("you"))
    con.execute("UPDATE memory_entries SET created_at = '2099-01-01 00:00:00' WHERE id = ?", (newest,))
    con.commit()
    con.close()
    assert protocol_gate._last_memory_write() == "2099-01-01 00:00:00"
    assert protocol_gate._last_memory_write("alpha") < "2099"
    assert protocol_gate._memory_files() == [split.store("you"), split.store("alpha")]
    split.store("omega").write_bytes(b"not a database at all" * 10)       # a broken store is skipped
    assert protocol_gate._last_memory_write() == "2099-01-01 00:00:00"


# --- backfill, tree CLI -------------------------------------------------------

def test_draft_apply_and_maintain_build_the_tree_in_each_store(split, monkeypatch):
    import backup_db
    from memory import memory_tree_backfill as bf
    monkeypatch.setattr(backup_db, "backup_all", lambda dest=None, echo=False: split.tmp / "backups")
    for n in range(3):
        _add(f"alpha welding note {n} about tig brackets", scope="alpha")
        _add(f"user explaining rule {n} about plain steps", scope="you")
    result = bf.maintain()
    assert result["success"] and result["build"] == "built", result
    assert result["placed"] == 6 and result["active"] == 6
    backup = Path(result["backup"])                # on a folder copy: a sibling folder of store copies
    assert backup.parent == split.tmp and backup.name.startswith("stores.pre-apply-")
    assert sorted(p.name for p in backup.iterdir()) == ["alpha.db", "you.db"]
    for scope in ("alpha", "you"):
        paths = [r[0] for r in _rows(split.store(scope), "SELECT path FROM memory_nodes")]
        assert paths and all(p.split("/")[0] == scope for p in paths)
        assert _rows(split.store(scope), "SELECT COUNT(DISTINCT entry_id) FROM memory_node_links") == [(3,)]
    draft = Path(memory_tree.load_tree_state()["build"]["draft"])
    assert draft.parent == split.folder and memory_tree.tree_state_path().parent == split.folder
    again = bf.maintain()
    assert again["build"] == "exists" and again["filed"] == 0


def test_the_addressed_build_runs_on_a_folder_copy(fake_projects, tmp_path, monkeypatch):
    from memory import memory_tree_backfill as bf
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    folder = tmp_path / "copy"
    folder.mkdir()
    with memory_db.use_db(folder):
        _add("an alpha fact with no ticket", scope="alpha")
        _add("a user rule with no ticket", scope="you")
    res = bf.build_addressed(folder)
    assert res["success"], res
    assert res["scopes"] == {"alpha": {"nodes": 1, "memories": 1, "unsorted": 1},
                             "you": {"nodes": 1, "memories": 1, "unsorted": 1}}
    assert _rows(folder / "alpha.db", "SELECT path FROM memory_nodes ORDER BY path") == [("alpha",), ("alpha/unsorted",)]
    assert bf.build_addressed(folder)["success"] is False            # R4: a tree is there now


def test_the_tree_cli_takes_a_folder_copy(fake_projects, tmp_path, monkeypatch, capsys):
    from memory import memory_tree_cli
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    folder = tmp_path / "copy"
    folder.mkdir()
    with memory_db.use_db(folder):
        _tree_world()
    assert memory_tree_cli.main(["show", "alpha", "--db", str(folder)]) == 0
    assert "welding" in capsys.readouterr().out


def test_read_only_union_reads_several_stores_as_one(split):
    a, y = _tree_world()
    con = memory_tree.read_only_union()
    try:
        assert {r[0] for r in con.execute("SELECT id FROM memory_entries")} == {a, y}
        assert con.execute("SELECT COUNT(*) FROM memory_nodes").fetchone()[0] == 4      # ids renumbered
        joined = con.execute("SELECT l.entry_id, n.path FROM memory_node_links l JOIN memory_nodes n "
                             "ON n.id = l.node_id ORDER BY n.path").fetchall()
        assert [tuple(r) for r in joined] == [(a, "alpha/welding"), (y, "you/explaining")]
    finally:
        con.close()


# --- battery and eval: folder copies ------------------------------------------

def test_battery_snapshot_of_the_split_layout_is_a_folder_of_store_copies(fake_projects, tmp_path, monkeypatch,
                                                                         capsys):
    from memory import recall_battery
    mem_dir = tmp_path / "database" / "memory"
    mem_dir.mkdir(parents=True)
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem_dir)
    monkeypatch.setattr(memory_db, "DB_PATH", mem_dir / "memory.db")     # live, no combined file: split
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    a = _add("an alpha fact for the battery", scope="alpha")
    _add("a user rule for the battery", scope="you")
    out = tmp_path / "snap"
    assert recall_battery.cmd_snapshot(out) == 0
    assert sorted(p.name for p in out.iterdir()) == ["alpha.db", "you.db"]
    assert recall_battery.cmd_snapshot(out) == 1                             # never overwrites
    with memory_db.use_db(out):
        recall_battery.bring_copy_to_current()
        assert recall_battery._entry_scope(a) == "alpha"
        cases = [{"checkable": True, "must_show": [a], "ok_to_show": [], "where": "case 1",
                  "created_at": "2099-01-01 00:00:00", "kind": "miss"}]
        problems = []
        recall_battery.check_against_db(cases, problems)
    assert problems == []
    assert (fake_projects["proj_dir"] / "database" / "memory.db").is_file()    # the live store is untouched

    # Review 3b finding 1: `run` finishes on a folder snapshot, its digest one hash over the store files.
    import yaml
    monkeypatch.setattr(memory_recall_module(), "_prompt_embedding", lambda prompt: [1.0, 0.0, 0.0])
    battery = tmp_path / "battery.yaml"
    battery.write_text(yaml.safe_dump({"battery": "split", "cases": [
        {"id": "S1", "kind": "should_show", "prompt": "the alpha fact for the battery run on a folder", "turns": [],
         "tickets": [], "scope": "alpha", "created_at": "2099-01-01 00:00:00", "must_show": [a],
         "ok_to_show": [], "source": {"session": "s", "message": "m"}}]}, sort_keys=False), encoding="utf-8")
    report = tmp_path / "report.md"
    assert recall_battery.main(["run", "--file", str(battery), "--db", str(out), "--tree", "as-built,refiled",
                                "--out", str(report)]) == 0
    text = report.read_text(encoding="utf-8")
    assert f"| snapshot SHA-256 | {recall_battery._sha256(out)} |" in text
    assert recall_battery._sha256(out) == recall_battery._sha256(out) != recall_battery._sha256(out / "alpha.db")

    # Review 3b finding 2: neither --out may land on a live store of the split layout, or on a folder holding one.
    capsys.readouterr()
    brain_store = tmp_path / "database" / "memory.db"                    # simplex_mind's: not written yet
    alpha_store = fake_projects["proj_dir"] / "database" / "memory.db"
    assert recall_battery.cmd_snapshot(brain_store) == 1 and not brain_store.exists()
    assert "is the live memory database" in capsys.readouterr().out
    before = alpha_store.read_bytes()
    for target in (brain_store, alpha_store, fake_projects["proj_dir"] / "database", tmp_path / "database"):
        assert recall_battery.main(["run", "--file", str(battery), "--db", str(out), "--out", str(target)]) == 2
        assert "the report goes to another file" in capsys.readouterr().out
    assert not brain_store.exists() and alpha_store.read_bytes() == before
    # F38: nor inside the --db snapshot folder, where it would overwrite a store copy.
    copy_before = (out / "alpha.db").read_bytes()
    assert recall_battery.main(["run", "--file", str(battery), "--db", str(out), "--out", str(out / "alpha.db")]) == 2
    assert "inside the --db snapshot folder" in capsys.readouterr().out
    assert (out / "alpha.db").read_bytes() == copy_before


def test_battery_out_guards_refuse_the_stores_in_the_combined_layout_too(combined, fake_projects, capsys):
    from memory import recall_battery
    store = fake_projects["proj_dir"] / "database" / "memory.db"
    assert recall_battery.main(["run", "--file", "x.yaml", "--db", str(combined.path), "--out", str(store)]) == 2
    assert recall_battery.cmd_snapshot(store) == 1 and not store.exists()
    assert recall_battery.cmd_snapshot(fake_projects["proj_dir"] / "database") == 1
    out = capsys.readouterr().out
    assert "is the live memory database" in out and "holds the live memory database" in out


def memory_recall_module():
    from memory import memory_recall
    return memory_recall


def test_eval_reads_a_folder_copy_as_one_database(fake_projects, tmp_path, monkeypatch):
    from memory import recall_eval
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    folder = tmp_path / "copy"
    folder.mkdir()
    with memory_db.use_db(folder):
        a, y = _tree_world()
        assert recall_eval.holds_tree() is True
        assert recall_eval._links() == {"alpha/welding": {a}, "you/explaining": {y}}
    assert set(recall_eval.memories([a, y], folder, [])) == {a, y}
    assert recall_eval._copy_memories(folder, [y])[y]["content"].startswith("the user wants")
    assert recall_eval._copy_exists(folder) and not recall_eval._copy_exists(Path(""))
    assert recall_eval._file(folder)["sha256"] == recall_eval._file(folder)["sha256"]


# --- doctor, backup, init, renumber -------------------------------------------

def _brain_stores(root, proj, rows=True):
    """The split stores under a fake brain root (as init and the first writes make them)."""
    for path, scope, prefix in ((root / "database" / "memory.db", "simplex_mind", "SIMP"),
                                (root / "database" / "memory" / "you.db", "you", "USER"),
                                (proj / "database" / "memory.db", "alpha", "ALPH")):
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path)
        memory_db.run_migrations(con, memory_db.MIGRATIONS)
        if rows:
            con.execute("INSERT INTO memory_entries (id, content, content_hash, type, scope) VALUES (?, ?, ?, 'fact', ?)",
                        (f"{prefix}-M-T9-001", f"a {scope} fact", f"h-{scope}", scope))
        con.commit()
        con.close()


def test_doctor_checks_each_store_of_the_split_layout(fake_repo, fake_projects, monkeypatch):
    import doctor
    import project_resolver
    root = fake_repo(projects_yaml=True)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", root)
    (root / "projects.yaml").write_text(fake_projects["yaml"].read_text(encoding="utf-8"), encoding="utf-8")
    assert doctor.check_memory_db(root)[0]["detail"].startswith("the simplex_mind store is missing")
    _brain_stores(root, fake_projects["proj_dir"])
    results = doctor.check_memory_db(root)
    assert [r["name"] for r in results] == ["memory", "memory store you", "memory store simplex_mind",
                                            "memory store alpha"]
    assert results[0]["level"] == doctor.OK and results[0]["detail"].startswith("3 entries in 3 store(s)")
    assert all(r["level"] == doctor.OK and "integrity and foreign keys clean" in r["detail"] for r in results[1:])
    assert all(set(r) == {"name", "level", "detail", "remedy"} for r in results)
    con = sqlite3.connect(fake_projects["proj_dir"] / "database" / "memory.db")
    con.execute("PRAGMA user_version = 99")
    con.close()
    assert doctor.check_memory_db(root)[3]["level"] == doctor.FAIL
    assert "memory store alpha" in [r["name"] for r in doctor.run_checks(root)]
    tree = doctor.check_memory_tree(root)
    assert tree["level"] == doctor.WARN and tree["detail"] == "not built yet"    # 3 memories, no node


def test_doctor_and_the_digest_name_a_combined_file_made_again_after_the_split(fake_repo, fake_projects, monkeypatch):
    """Review minor 6: older code (a brain branch from before the split) recreates database/memory/memory.db
    and writes a row; layout() then reads that file alone. doctor FAILs and the digest says so, while a
    combined file beside only a commit_db project's pulled store (before this computer splits) stays OK."""
    import doctor
    import project_resolver
    from memory import session_digest
    root = fake_repo(projects_yaml=True)
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", root)
    monkeypatch.setattr(session_digest, "PROJECT_ROOT", root)
    yaml_text = fake_projects["yaml"].read_text(encoding="utf-8")
    (root / "projects.yaml").write_text(yaml_text.replace("ticket_prefix: ALPH", "ticket_prefix: ALPH\n    commit_db: true"),
                                        encoding="utf-8")
    old = root / "database" / "memory" / "memory.db"
    con = sqlite3.connect(old)
    memory_db.run_migrations(con, memory_db.MIGRATIONS)
    con.execute("INSERT INTO memory_entries (id, content, content_hash, type, scope) "
                "VALUES ('SIMP-M-T9-001', 'written by older code', 'h-old', 'fact', 'simplex_mind')")
    con.commit()
    con.close()
    _brain_stores(root, fake_projects["proj_dir"], rows=False)
    con = sqlite3.connect(fake_projects["proj_dir"] / "database" / "memory.db")      # pulled from D1
    con.execute("INSERT INTO memory_entries (id, content, content_hash, type, scope) "
                "VALUES ('ALPH-M-D1-001', 'from the other computer', 'h-d1', 'fact', 'alpha')")
    con.commit()
    con.close()
    assert doctor.stray_combined(root) is None
    assert doctor.check_memory_db(root)["level"] == doctor.OK
    assert session_digest._check_memory_layout() == []
    _brain_stores(root, fake_projects["proj_dir"])          # the split ran: simplex_mind and you hold rows
    result = doctor.check_memory_db(root)
    assert result["level"] == doctor.FAIL
    assert result["detail"].startswith(f"1 entries in the combined file: {old} holds memories again although "
                                       f"memory is split (you, simplex_mind store(s) hold memories too")
    assert result["remedy"] == doctor.STRAY_COMBINED_FIX
    [line] = session_digest._check_memory_layout()
    assert line.startswith(f"MEMORY LAYOUT: {old} holds memories again") and "mv database/memory/memory.db" in line


def test_onboarding_counts_memories_in_a_split_store(fake_repo, fake_projects, monkeypatch):
    import doctor
    import project_resolver
    root = fake_repo()
    monkeypatch.setattr(project_resolver, "_REPO_ROOT", root)
    _brain_stores(root, fake_projects["proj_dir"], rows=False)
    assert doctor.classify_onboarding(root) == "fresh_clone"           # empty stores are not evidence
    _brain_stores(root, fake_projects["proj_dir"])
    assert doctor.classify_onboarding(root) == "lost_config"


def test_backup_copies_every_store_under_its_own_name(fake_projects, monkeypatch, tmp_path):
    import backup_db
    root = fake_projects["root"]
    monkeypatch.setattr(backup_db, "REPO_ROOT", root)
    _brain_stores(root, fake_projects["proj_dir"])
    (root / "database" / "memory" / "scopes").mkdir(parents=True)
    sqlite3.connect(root / "database" / "memory" / "scopes" / "omega.db").close()
    target = backup_db.backup_all(tmp_path / "backups")
    names = sorted(p.relative_to(target).as_posix() for p in target.rglob("*.db"))
    assert names == ["alpha-memory.db", "omega.db", "simplex_mind-memory.db", "you.db"]
    assert _rows(target / "alpha-memory.db", "SELECT id FROM memory_entries") == [("ALPH-M-T9-001",)]


def test_init_creates_the_brains_store_beside_a_stray_empty_old_file(fake_projects, tmp_path, monkeypatch, capsys):
    """3a re-review: a 0-byte database/memory/memory.db is not the combined
    layout, so init still creates simplex_mind's store."""
    import init
    root = fake_projects["root"]
    mem_dir = root / "database" / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    (mem_dir / "memory.db").write_bytes(b"")
    monkeypatch.setattr(init, "ROOT", root)
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem_dir)
    monkeypatch.setattr(memory_db, "DB_PATH", mem_dir / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    import conversation.conversation_db as cdb
    monkeypatch.setattr(cdb, "DB_PATH", tmp_path / "conv.db")
    init._init_databases()
    out = capsys.readouterr().out
    assert "  create database/memory.db" in out and "skip   database/memory/memory.db" not in out
    assert (root / "database" / "memory.db").is_file() and (mem_dir / "memory.db").stat().st_size == 0


def test_ticket_renumber_rewrites_every_store(split, monkeypatch, capsys):
    from tickets import ticket_renumber
    a = _add("alpha closed ALPH-12 last week", scope="alpha")
    y = _add("the user asked about ALPH-12 twice", scope="you")
    tickets = split.tmp / "tickets.db"
    con = sqlite3.connect(tickets)
    con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, notes TEXT)")
    con.execute("INSERT INTO tickets VALUES ('ALPH-12', NULL)")
    con.commit()
    con.close()
    monkeypatch.setattr(ticket_renumber, "get_machine_id", lambda: "T9")
    monkeypatch.setattr(ticket_renumber, "build_mapping", lambda machine: {str(tickets): {"ALPH-12": "ALPH-T9-12"}})
    monkeypatch.setattr(ticket_renumber, "_LOGS_DIR", split.tmp / "no-logs")
    assert ticket_renumber.migrate() == 0
    assert _rows(split.store("alpha"), "SELECT content FROM memory_entries WHERE id = ?", (a,)) == [
        ("alpha closed ALPH-T9-12 last week",)]
    assert _rows(split.store("you"), "SELECT content FROM memory_entries WHERE id = ?", (y,)) == [
        ("the user asked about ALPH-T9-12 twice",)]
    out = capsys.readouterr().out
    assert f"Updated {split.store('alpha')} (1 entries)" in out and f"Updated {split.store('you')} (1 entries)" in out


# --- a fresh clone: split from the start (ruling memory #672) ------------------

def test_a_fresh_clone_bootstraps_and_runs_digest_recall_and_writes_in_the_split_layout(tmp_path):
    """bootstrap's own steps on a copy of the tools with no memory database:
    init, init --mark-onboarded, the tree upkeep, then doctor's memory checks
    pass; a memory write, a post-run insight, one session-start digest and
    one recall hook run work, each in its store, and the combined file is
    never made (F22)."""
    import os
    import shutil
    import subprocess
    repo = Path(__file__).resolve().parents[1]
    brain, proj = tmp_path / "brain", tmp_path / "alpha"
    shutil.copytree(repo / "src", brain / "src", ignore=shutil.ignore_patterns("__pycache__"))
    proj.mkdir()
    (brain / "projects.yaml").write_text(
        f"machine: T9\nprojects:\n  alpha:\n    path: {proj.as_posix()}\n    ticket_prefix: ALPH\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_CODE_SESSION_ID", "SIMPLEX_PROJECT", "CLAUDE_ENV_FILE", "CLAUDE_PROJECT_DIR")}
    env.update(HF_HUB_OFFLINE="1", HOME=str(tmp_path / "home"))
    skills = brain / "src" / "utils" / "agent_skills"

    def run(*args, stdin=None):
        res = subprocess.run([sys.executable, str(skills / args[0]), *args[1:]], cwd=str(brain), env=env,
                             input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=300)
        assert res.returncode == 0, res.stdout + res.stderr
        return res.stdout

    def doctor():
        res = subprocess.run([sys.executable, str(skills / "doctor.py"), "--json"], cwd=str(brain), env=env,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return {r["name"]: r for r in json.loads(res.stdout)["results"]}

    assert "  create database/memory.db" in run("init.py")           # bootstrap: init ... mark, upkeep, doctor
    run("init.py", "--mark-onboarded")
    run("memory/memory_tree_cli.py", "maintain")
    results = doctor()
    for name in ("onboarding", "memory", "memory store simplex_mind", "memory tree"):
        assert results[name]["level"] == "ok", results[name]
    assert results["memory"]["detail"] == "0 entries in 1 store(s), last write never"

    run("memory/memory_write.py", "--db-only", "--type", "fact", "--importance", "8", "--scope", "simplex_mind",
        "--content", "the brain keeps its welding jig notes beside the digest for every fresh clone")
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({"summary": {"run_id": "r1", "run_config": {}, "files_delivered": [],
                                               "fix_cycles_per_file": {}}}), encoding="utf-8")
    run("memory/memory_post_run.py", "--metrics-file", str(metrics))
    digest = run("memory/session_digest.py", stdin=json.dumps({"session_id": "fresh-1"}))
    assert "ONBOARDING INCOMPLETE" not in digest and "CONFIG LOST" not in digest
    out = run("memory/memory_recall.py",
              stdin=json.dumps({"session_id": "fresh-1",
                                "prompt": "where does the brain keep its welding jig notes for a fresh clone"}))
    assert "SIMP-M-T9-001" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    rows = _rows(brain / "database" / "memory.db", "SELECT id, type, access_count FROM memory_entries ORDER BY id")
    assert rows == [("SIMP-M-T9-001", "fact", 1), ("SIMP-M-T9-002", "insight", 0)]
    assert not (brain / "database" / "memory" / "memory.db").exists()
    results = doctor()
    assert results["memory"]["level"] == "ok" and results["memory"]["detail"].startswith("2 entries in 1 store(s)")


# --- fix round 1, F35 / F36 ------------------------------------------------------

def test_eval_sample_and_pool_out_refuse_every_live_store(fake_projects, tmp_path, monkeypatch, capsys):
    """F35: neither --out lands on a live store path (written or not yet) or a
    folder holding one, in the split layout and in the combined one."""
    from memory import recall_eval
    mem_dir = tmp_path / "database" / "memory"
    mem_dir.mkdir(parents=True)
    sample = tmp_path / "sample.json"
    sample.write_text(json.dumps({"kind": "recall-eval-sample", "messages": []}), encoding="utf-8")
    brain_store = tmp_path / "database" / "memory.db"                    # simplex_mind's: not written yet
    alpha_store = fake_projects["proj_dir"] / "database" / "memory.db"   # alpha's: not written yet
    targets = (brain_store, alpha_store, fake_projects["proj_dir"] / "database")
    combined = tmp_path / "combined.db"
    sqlite3.connect(combined).close()
    for live in (mem_dir / "memory.db", combined):          # split (no live combined file), then combined
        monkeypatch.setattr(memory_db, "MEMORY_DIR", mem_dir)
        monkeypatch.setattr(memory_db, "DB_PATH", live)
        monkeypatch.setattr(memory_db, "_schema_ready", set())
        for target in targets:
            assert recall_eval.cmd_sample(5, "2000-01-01", 1, target) == 1
            assert recall_eval.cmd_pool(sample, combined, [], False, target) == 1
            out = capsys.readouterr().out
            assert "the live memory database" in out and "goes to another file" in out
    assert not brain_store.exists() and not alpha_store.exists()


def test_memory_read_names_a_store_it_skips(split, on_branch, capsys):
    """F36: get_recent leaves an unreadable store out; memory_read says so on stderr."""
    from memory import memory_read
    on_branch("alpha-branch")
    a = _add("alpha decided to weld the frames in house", scope="alpha", entry_type="decision")
    _add("the user decided answers stay short", scope="you", entry_type="decision")
    split.store("you").write_bytes(b"not a database at all" * 10)
    assert [e["id"] for e in memory_read.read_db_entries()] == [a]
    assert f"WARN memory store {split.store('you')} unreadable, left out:" in capsys.readouterr().err


def _live_split(fake_projects, tmp_path, monkeypatch):
    """memory_db on the live split layout of a temp brain (no combined file)."""
    mem_dir = tmp_path / "database" / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(memory_db, "MEMORY_DIR", mem_dir)
    monkeypatch.setattr(memory_db, "DB_PATH", mem_dir / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return {"brain": tmp_path / "database" / "memory.db",
            "alpha": fake_projects["proj_dir"] / "database" / "memory.db",
            "alpha_dir": fake_projects["proj_dir"] / "database"}


def test_live_store_refusal_covers_the_store_the_path_inside_it_and_a_folder_holding_it(fake_projects, tmp_path,
                                                                                        monkeypatch):
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    refuse = memory_db.live_store_refusal
    assert refuse(live["brain"]).startswith("is the live memory database")
    assert refuse(live["alpha"] / "report.md").startswith("is inside the path of the live memory database")
    assert refuse(live["alpha_dir"]).startswith("is a folder that holds the live memory database")
    assert refuse(live["alpha_dir"], folder=True) == ""                # an existing folder: new names only
    assert refuse(tmp_path / "nowhere" / "database", folder=True) == ""
    assert refuse(tmp_path / "elsewhere" / "report.md") == ""


def test_eval_judge_out_and_report_out_dir_refuse_live_stores(fake_projects, tmp_path, monkeypatch, capsys):
    """Fix round 1 (all output flags): judge --out and report --out-dir refuse
    before any pool is read, so nothing is written at a store's place."""
    from memory import recall_eval
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    missing = tmp_path / "no-pool.json"
    for target in (live["brain"], live["alpha"] / "judged.json", live["alpha_dir"]):
        assert recall_eval.cmd_judge(missing, "sonnet", "medium", 1.0, 0.1, None, target, True) == 1
        assert "the live memory database" in capsys.readouterr().out
    for target in (live["brain"], live["alpha"] / "report"):
        assert recall_eval.cmd_report(missing, [missing], None, target, None, False) == 1
        assert "--out-dir" in capsys.readouterr().out
    assert not live["brain"].exists() and not live["alpha"].exists()


def test_tree_draft_out_refuses_a_live_store(fake_projects, tmp_path, monkeypatch, capsys):
    from memory import memory_tree_cli
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    _add("a brain fact so the draft has something to place", scope="simplex_mind")
    alpha = live["alpha"]
    assert not alpha.exists()
    assert memory_tree_cli.main(["draft", "--out", str(alpha)]) != 0
    assert "is the live memory database" in capsys.readouterr().out
    assert not alpha.exists()


def test_backup_dest_refuses_a_live_store_place(fake_projects, tmp_path, monkeypatch, capsys):
    import backup_db
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    for dest in (live["alpha"], live["alpha"] / "backups"):
        monkeypatch.setattr(sys, "argv", ["backup_db.py", "--dest", str(dest)])
        assert backup_db.main() == 1
        assert "--dest" in capsys.readouterr().err
    assert not live["alpha"].exists()
    monkeypatch.setattr(backup_db, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["backup_db.py", "--dest", str(live["alpha_dir"])])   # an existing folder: fine
    assert backup_db.main() == 0


# --- fix round 2: F31 (a store folder that cannot be entered), F39 ------------------

_NO_CHMOD = not hasattr(os, "geteuid") or os.geteuid() == 0     # root ignores modes; Windows has no POSIX modes


@pytest.fixture
def locked():
    """lock(folder): chmod 000 the folder; every lock is undone at teardown."""
    done = []

    def lock(folder):
        folder.chmod(0)
        done.append(folder)
    yield lock
    for folder in done:
        folder.chmod(0o755)


@pytest.mark.skipif(_NO_CHMOD, reason="needs POSIX permissions and a non-root user")
def test_a_store_folder_that_cannot_be_entered_loses_only_its_own_decisions(fake_projects, tmp_path, monkeypatch,
                                                                            on_branch, locked):
    """F31: is_file() raises PermissionError inside a chmod 000 folder; the
    digest still shows the other stores' decisions and names the locked one."""
    from memory import session_digest
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    on_branch("alpha-branch")
    _add("alpha decided to weld the frames in house", scope="alpha", entry_type="decision")
    y = _add("the user decided answers stay short", scope="you", entry_type="decision")
    locked(live["alpha_dir"])
    assert [s for s, _ in memory_db.stores()] == ["you", "alpha"]          # listed, not a crash
    decisions, error = session_digest._get_recent_decisions()
    assert [d["id"] for d in decisions] == [y]
    assert error.startswith(f"memory store(s) unreadable: {live['alpha']} (")


@pytest.mark.skipif(_NO_CHMOD, reason="needs POSIX permissions and a non-root user")
def test_the_recall_hook_skips_a_store_folder_it_cannot_enter(fake_projects, tmp_path, monkeypatch, on_branch,
                                                              locked):
    from memory import memory_recall
    live = _live_split(fake_projects, tmp_path, monkeypatch)
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    on_branch("alpha-branch")
    _add("Unity NavMeshAgent enable-snap is async: validate re-enables via agent.nextPosition after "
         "enabling the agent.", scope="alpha")
    y = _add("The user wants the unity navmesh agent snap explained before validate changes it.", scope="you")
    locked(live["alpha_dir"])
    rc, out = _recall(monkeypatch, PROMPT)
    assert rc == 0 and out is not None and y in out["hookSpecificOutput"]["additionalContext"]


def test_a_store_open_that_fails_after_connecting_closes_its_connection(split, monkeypatch):
    """F39: _open closes the connection it made when a later step fails."""
    _add("an alpha fact", scope="alpha", entry_type="decision")
    _add("a user rule", scope="you", entry_type="decision")
    made = []
    real = sqlite3.connect

    class Tracked:
        def __init__(self, conn):
            object.__setattr__(self, "_conn", conn)
            object.__setattr__(self, "closed", False)
            made.append(self)

        def __getattr__(self, name):
            return getattr(self._conn, name)

        def __setattr__(self, name, value):
            setattr(self._conn, name, value)

        def close(self):
            object.__setattr__(self, "closed", True)
            self._conn.close()

    def broken(conn, migrations):
        raise sqlite3.DatabaseError("migration failed")
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: Tracked(real(*a, **kw)))
    monkeypatch.setattr(memory_db, "run_migrations", broken)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    result = memory_db.get_recent(entry_type="decision", project_scope="alpha")
    monkeypatch.setattr(sqlite3, "connect", real)
    assert sorted(s["store"] for s in result["skipped"]) == [str(split.store("alpha")), str(split.store("you"))]
    assert made and all(c.closed for c in made)
