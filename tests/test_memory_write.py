"""memory_write auto-tags DB entries with the active project (SIMP-D2-022)."""
import json
from memory import memory_write


def test_active_project_tag_appended(fake_projects, on_branch):
    on_branch("alpha-branch")
    assert memory_write._with_project_tag(["x"]) == ["x", "project:alpha"]


def test_tag_not_duplicated(fake_projects, on_branch):
    on_branch("alpha-branch")
    assert memory_write._with_project_tag(["project:alpha"]) == ["project:alpha"]


def test_no_active_project_leaves_tags_alone(fake_projects, on_branch):
    on_branch("master")
    assert memory_write._with_project_tag(["x"]) == ["x"]
    assert memory_write._with_project_tag(None) is None


# --- --supersedes / --authored (SIMP-D2-093) ---

import pytest  # noqa: E402


@pytest.fixture
def write_env(mem_db, monkeypatch):
    """memory_db on temp, embedding stubbed, no daily-log file writes."""
    from memory import embed_memory
    monkeypatch.setattr(embed_memory, "embed_entry", lambda eid: {"success": True, "stub": True})
    return mem_db


def test_write_with_supersedes_closes_the_old_entry(write_env):
    old = write_env.add_entry("X is broken", scope="global")["entry"]["id"]
    r = memory_write.write_to_memory("X was fixed on 2026-09-06", entry_type="fact", scope="global",
                                     log_to_file=False, supersedes=old)
    assert r["success"], r
    new = r["db_result"]["entry"]
    assert f"supersedes {old}" in new["context"]
    assert write_env.get_entry(old)["entry"]["superseded_by"] == new["id"]
    assert write_env.get_entry(old)["entry"]["is_active"] == 0


def test_write_with_supersedes_refusal_surfaces_error(write_env):
    r = memory_write.write_to_memory("orphan", entry_type="fact", scope="global",
                                     log_to_file=False, supersedes=9999)
    assert r["success"] is False
    assert "not found" in r["db_result"]["error"]


def test_write_with_authored_date(write_env):
    r = memory_write.write_to_memory("decided in July", entry_type="decision", scope="global",
                                     log_to_file=False, authored_at="2026-07-01")
    assert r["success"], r
    assert r["db_result"]["entry"]["authored_at"] == "2026-07-01 00:00:00"


def test_cli_flags_reach_the_db(write_env, monkeypatch, capsys):
    old = write_env.add_entry("rule v1", scope="global")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "global",
                                     "--content", "rule v2", "--supersedes", str(old),
                                     "--authored", "2026-08-15"])
    memory_write.main()
    out = capsys.readouterr().out
    assert f"superseding {old}" in out
    chain = write_env.entry_chain(old)
    assert chain["successors"] and chain["successors"][0]["authored_at"] == "2026-08-15 00:00:00"


def test_cli_refusal_prints_the_reason_and_exits_1(write_env, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "global",
                                     "--content", "orphan successor", "--supersedes", "9999"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    assert "ERROR Memory entry 9999 not found" in capsys.readouterr().out


def test_refused_supersede_writes_no_daily_log_line(write_env, tmp_path, monkeypatch):
    monkeypatch.setattr(memory_write, "LOGS_DIR", tmp_path / "logs")
    r = memory_write.write_to_memory("orphan successor", entry_type="fact", scope="global",
                                     supersedes=9999)
    assert r["success"] is False
    logs = list((tmp_path / "logs").glob("*.md")) if (tmp_path / "logs").exists() else []
    assert not any("orphan successor" in p.read_text(encoding="utf-8") for p in logs)


# --- near-duplicate guard (SIMP-D2-094) ---

PUSH = "the push guard hook denies publishing project branches from the brain repo"


@pytest.fixture
def dup_env(write_env, tmp_path, monkeypatch):
    from memory import hook_state
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    def events():
        import sqlite3
        con = sqlite3.connect(tmp_path / "hooks.db")
        rows = con.execute("SELECT outcome, reason FROM hook_events WHERE hook='memory_write' "
                           "AND check_name='dup'").fetchall()
        con.close()
        return rows
    write_env.events = events
    return write_env


def _write(content, scope="global", **kw):
    return memory_write.write_to_memory(content, entry_type="fact", scope=scope, log_to_file=False, **kw)


def test_near_verbatim_same_scope_write_is_refused_with_both_exits(dup_env):
    old = dup_env.add_entry(PUSH, scope="global")["entry"]["id"]
    r = _write(PUSH + " again")
    assert r["success"] is False
    assert f"near-duplicate of {old}" in r["error"] and "--supersedes" in r["error"] and "--allow-duplicate" in r["error"]
    assert dup_env.list_entries(project_scope="*")["total"] == 1
    assert dup_env.events() and dup_env.events()[-1][0] == "refused"


def test_global_hit_from_project_write_offers_scope_global_exit(dup_env):
    old = dup_env.add_entry(PUSH, scope="global")["entry"]["id"]
    r = _write(PUSH + " again", scope="alpha")
    assert r["success"] is False
    assert f"--supersedes {old} --scope global" in r["error"]


def test_hit_in_another_project_only_warns(dup_env):
    dup_env.add_entry(PUSH, scope="beta")
    r = _write(PUSH + " again", scope="alpha")
    assert r["success"] is True and r["db_result"]["success"]
    assert "beta" in r["dup_warning"]
    assert dup_env.events()[-1][0] == "warned"


def test_mid_coverage_warns_and_writes(dup_env):
    dup_env.add_entry(PUSH, scope="global")
    r = _write("the push guard hook denies publishing feature branches to origin")
    assert r["success"] is True and r["db_result"]["success"]
    assert "near-duplicate" in r["dup_warning"]
    assert dup_env.events()[-1][0] == "warned"


def test_allow_duplicate_and_supersedes_bypass_the_refusal(dup_env):
    old = dup_env.add_entry(PUSH, scope="global")["entry"]["id"]
    r = _write(PUSH + " again", allow_duplicate=True)
    assert r["success"] is True and r["db_result"]["success"]
    r2 = _write(PUSH + " once more", supersedes=old)
    assert r2["success"] is True and r2["db_result"]["success"]


def test_short_entries_are_not_judged_at_all(dup_env):
    """< 6 content tokens: neither band (SIMP-D2-098 — a 4-word entry warned at 100%)."""
    dup_env.add_entry("push guard denies origin pushes", scope="global")   # 5 content tokens
    r = _write("push guard denies origin pushes!")   # same 5 tokens, different hash: 100% overlap
    assert r["success"] is True and r["db_result"]["success"]
    assert not r.get("dup_warning")
    assert dup_env.events()[-1][0] == "clean"


def test_clean_write_logs_clean(dup_env):
    dup_env.add_entry(PUSH, scope="global")
    r = _write("user prefers big modal windows over skinny ones")
    assert r["success"] is True and not r.get("dup_warning")
    assert dup_env.events()[-1][0] == "clean"


def test_cli_refusal_prints_exits(dup_env, monkeypatch, capsys):
    old = dup_env.add_entry(PUSH, scope="global")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "global",
                                     "--content", PUSH + " again"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert f"--supersedes {old}" in out and "--allow-duplicate" in out


# --- recall misses from overlapping writes (SIMP-L3-030) ---

OVERLAP = "the push guard hook denies publishing feature branches to origin"


@pytest.fixture
def miss_write_env(dup_env, monkeypatch):
    from memory import recall_miss
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-write-1")

    def misses():
        from memory import hook_state
        con = hook_state.get_connection()
        rows = [dict(r) for r in con.execute("SELECT * FROM recall_misses ORDER BY id")]
        con.close()
        return rows
    dup_env.misses = misses
    dup_env.recall_miss = recall_miss
    return dup_env


def test_overlapping_write_not_shown_this_session_logs_one_miss(miss_write_env, capsys):
    from memory import hook_state
    old = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    log_id = hook_state.log_recall("sess-write-1", "an unrelated prompt", None, [], [])
    r = _write(OVERLAP)
    assert r["success"] is True and r["db_result"]["success"]
    misses = miss_write_env.misses()
    assert [(m["entry_id"], m["session_id"], m["detected_by"], m["recall_log_id"]) for m in misses] == \
        [(old, "sess-write-1", "overlap-write", log_id)]
    err = capsys.readouterr().err
    assert (f"NOTE recall miss logged: memory {old} was already on file but not shown this session "
            "(simplex memory miss --list)") in err
    _write(OVERLAP + " today")   # the same miss again is not a new row, and no second NOTE for it
    assert [m["entry_id"] for m in miss_write_env.misses()].count(old) == 1
    assert f"memory {old} was" not in capsys.readouterr().err


def test_refused_write_still_logs_the_miss(miss_write_env):
    old = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    r = _write(PUSH + " again")
    assert r["success"] is False
    assert [m["entry_id"] for m in miss_write_env.misses()] == [old]
    assert miss_write_env.misses()[0]["recall_log_id"] is None   # the session has no recall_log row


@pytest.mark.parametrize("shown_by", ["hook-state", "recall-log"])
def test_overlapping_write_of_an_entry_shown_this_session_logs_none(miss_write_env, shown_by):
    from memory import hook_state
    old = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    if shown_by == "hook-state":
        hook_state.set_state("memory_recall", "sess-write-1", {"injected": [old]})
    else:
        hook_state.log_recall("sess-write-1", "the push guard prompt", None, [], [old])
    assert _write(OVERLAP)["success"] is True
    assert miss_write_env.misses() == []


def test_supersedes_write_and_no_session_env_log_none(miss_write_env, monkeypatch):
    old = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    assert _write(OVERLAP, supersedes=old)["success"] is True
    assert miss_write_env.misses() == []
    other = miss_write_env.add_entry("user prefers big modal windows over skinny narrow ones",
                                     scope="global")["entry"]["id"]
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    r = _write("user prefers big modal windows on wide screens")
    assert r["success"] is True and f"near-duplicate of {other}" in r["dup_warning"]   # it overlaps, and still no miss
    assert miss_write_env.misses() == []


def test_other_project_overlap_is_not_a_miss(miss_write_env):
    miss_write_env.add_entry(PUSH, scope="beta")
    assert _write(OVERLAP, scope="alpha")["success"] is True
    assert miss_write_env.misses() == []


def test_detection_error_does_not_change_the_write(miss_write_env, monkeypatch, capsys):
    miss_write_env.add_entry(PUSH, scope="global")

    def boom(*a, **kw):
        raise RuntimeError("recall_misses is broken")
    monkeypatch.setattr(miss_write_env.recall_miss, "record_miss", boom)
    r = _write(OVERLAP)
    assert r["success"] is True and r["db_result"]["success"]
    assert "near-duplicate" in r["dup_warning"]
    assert "NOTE recall miss" not in capsys.readouterr().err


def test_entry_filed_this_session_is_not_a_miss(miss_write_env):
    """Ruling 1: an entry created at or after the session's start stamp had no
    prompt to be shown at; the same entry created before the stamp is a miss."""
    from memory import hook_state
    old = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    hook_state.stamp_session_start("sess-write-1", when="2000-01-01 00:00:00")
    assert _write(OVERLAP)["success"] is True
    assert miss_write_env.misses() == []
    con = miss_write_env.get_connection()
    con.execute("UPDATE memory_entries SET created_at = '1999-12-31 23:00:00' WHERE id = ?", (old,))
    con.commit()
    con.close()
    _write(OVERLAP + " today")   # refused as a twin of the first write; detection still runs
    assert [m["entry_id"] for m in miss_write_env.misses()] == [old]   # the first write's entry is this session's


def test_other_project_matches_do_not_push_a_real_miss_out(miss_write_env):
    """Fix round 1 (F1): visibility is filtered before the cap of 3. Three
    other-project entries with the same coverage and lower ids used to fill
    all three places."""
    for i in range(3):
        miss_write_env.add_entry(f"{PUSH} beta copy {i}", scope="beta")
    real = miss_write_env.add_entry(PUSH, scope="global")["entry"]["id"]
    assert _write(OVERLAP, scope="alpha")["success"] is True
    assert [m["entry_id"] for m in miss_write_env.misses()] == [real]


def test_session_env_is_cleared_for_every_test():
    """Fix round 1 (F3): conftest clears CLAUDE_CODE_SESSION_ID, so a run inside
    a Claude session takes the same memory_write path as CI."""
    import os
    assert "CLAUDE_CODE_SESSION_ID" not in os.environ


# --- --path: filing under the memory tree (SIMP-L3-031) ---

@pytest.fixture
def tree_env(write_env, fake_projects, monkeypatch):
    """write_env plus a fake projects.yaml (scopes global, alpha) and a stubbed
    node-embedding backend (nodes get none, so nothing embeds a write's text)."""
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    write_env.tree = memory_tree
    return write_env


def _main(monkeypatch, *argv):
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", *argv])
    memory_write.main()


def _count(env):
    return env.list_entries(project_scope="*", active_only=False)["total"]


def test_path_links_the_new_entry_and_prints_ok(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="clamps and jigs")
    tree_env.tree.add_node("global/rules")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw",
          "--path", "global/tools", "--path", "global/rules")
    out = capsys.readouterr().out
    assert "OK linked under global/tools\nOK linked under global/rules\n" in out
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["global/rules", "global/tools"]


def test_bad_path_refuses_and_writes_nothing(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    before = _count(tree_env)
    with pytest.raises(SystemExit) as exc:
        _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw",
              "--path", "global/tools", "--path", "global/nope")
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "ERROR Refused: --path global/nope: no active node 'global/nope'. Nearest nodes: global/tools (" in out
    assert _count(tree_env) == before


def test_path_outside_the_write_scope_is_refused(tree_env):
    tree_env.tree.add_node("global/tools")
    before = _count(tree_env)
    r = memory_write.write_to_memory("an alpha fact about clamps", scope="alpha", log_to_file=False,
                                     paths=["global/tools"])
    assert r["success"] is False
    assert r["error"] == ("Refused: --path global/tools: the memory's scope is alpha, global/tools is in "
                          "scope global; a memory links under its own scope's nodes, or anywhere when "
                          "global. Nearest nodes: none")
    assert _count(tree_env) == before


def test_project_write_files_only_under_its_own_scope_nodes(tree_env, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    tree_env.tree.add_node("alpha/fab", description="bench clamp jaws")
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha", log_to_file=False)
    assert r["success"] and r["tree"]["auto"] == {"path": "alpha/fab", "score": 0.75}
    err = capsys.readouterr().err
    assert "FILED under alpha/fab (auto, 0.75)" in err and "global/tools" not in err
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["alpha/fab"]
    refused = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha",
                                           log_to_file=False, paths=["global/tools"])
    # the entry just filed lends alpha/fab its member terms (needs, soft): now every term matches
    assert refused["error"].endswith(". Nearest nodes: alpha/fab (1.00)")


def test_project_write_below_the_floor_files_under_its_own_unsorted(tree_env, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")   # 0.75, but global
    tree_env.tree.add_node("alpha/fab", description="bench vise")            # 0.25, below the floor
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "alpha/unsorted", "score": None}
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["alpha/unsorted"]
    assert "global/tools" not in capsys.readouterr().err


def test_global_write_files_under_global_and_the_active_project_nodes(tree_env, on_branch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    tree_env.tree.add_node("alpha/fab", description="bench clamp jaws")
    on_branch("alpha-branch")
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="global", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "alpha/fab", "score": 0.75}   # tie: path order, as nearest_nodes
    assert "FILED under alpha/fab (auto, 0.75)" in capsys.readouterr().err


def test_below_the_floor_files_under_unsorted_and_reuses_it(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench vise")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw")
    out, err = capsys.readouterr()   # 1 of 4 terms: 0.25, below the floor
    floor = f"{tree_env.tree.SUGGEST_MIN_SCORE:.2f}"
    assert f"FILED under global/unsorted (auto, no group scored {floor} or more)\n" == err
    assert "SUGGEST" not in err
    first = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(first) == ["global/unsorted"]
    node_id = _node_id(tree_env, "global/unsorted")
    r = memory_write.write_to_memory("anodized hinge pins rattle", scope="global", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "global/unsorted", "score": None}
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["global/unsorted"]
    assert _node_id(tree_env, "global/unsorted") == node_id
    conn = tree_env.get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM memory_nodes WHERE path = 'global/unsorted'").fetchone()[0] == 1
    finally:
        conn.close()
    refused = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="global",
                                           log_to_file=False, paths=["global/nope"])
    assert refused["error"] == "Refused: --path global/nope: no active node 'global/nope'. Nearest nodes: none"


def test_no_path_on_a_built_tree_files_under_the_best_node(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    tree_env.tree.add_node("global/rules", description="house rules")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw")
    out, err = capsys.readouterr()
    assert err == "FILED under global/tools (auto, 0.75)\n"
    result = json.loads(out[out.index("{"):])
    assert result["tree"]["auto"] == {"path": "global/tools", "score": 0.75}
    assert "suggest" not in result["tree"]
    new_id = result["db_result"]["entry"]["id"]
    assert [(r["node_id"], r["source"]) for r in _rows_links(tree_env)] == [
        (_node_id(tree_env, "global/tools"), "write")]
    assert tree_env.tree.links_of(new_id) == ["global/tools"]


def test_failed_auto_filing_on_a_built_tree_suggests_and_links_nothing(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    monkeypatch.setattr(tree_env.tree, "link", lambda *a, **k: {"success": False, "error": "boom"})
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="global", log_to_file=False)
    assert r["success"] and "tree" not in r
    err = capsys.readouterr().err
    assert "WARN auto-filing SIMP-M-T9-" in err and "under global/tools failed: boom" in err
    assert "SUGGEST --path global/tools (0.75)" in err and "FILED" not in err
    assert _rows_links(tree_env) == []


def test_no_nodes_leaves_the_output_as_before(tree_env, monkeypatch, capsys):
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw")
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[0].startswith("OK Memory entry created with ID ")
    assert set(json.loads(out[out.index("{"):])) == {"success", "log_result", "db_result", "message",
                                                    "embed_result"}
    assert _rows_links(tree_env) == []
    conn = tree_env.get_connection()
    try:   # an empty tree stays empty: no unsorted node, no root
        assert conn.execute("SELECT COUNT(*) FROM memory_nodes").fetchone()[0] == 0
    finally:
        conn.close()


def test_path_wins_over_auto_filing(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")   # 0.75: would be auto-filed here
    tree_env.tree.add_node("global/rules", description="house rules")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw",
          "--path", "global/rules")
    out, err = capsys.readouterr()
    assert "OK linked under global/rules\n" in out and "FILED" not in err and "SUGGEST" not in err
    result = json.loads(out[out.index("{"):])
    assert result["tree"]["auto"] is None
    assert tree_env.tree.links_of(result["db_result"]["entry"]["id"]) == ["global/rules"]


def test_supersede_without_path_inherits_and_does_not_auto_file(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools", description="bench clamp jaws")
    tree_env.tree.add_node("global/rules", description="house rules")
    old = tree_env.add_entry("house rule: the steel jaw stays", scope="global")["entry"]["id"]
    tree_env.tree.link(old, "global/rules")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp needs a soft jaw",
          "--supersedes", str(old))
    out, err = capsys.readouterr()
    assert f"OK linked under global/rules (from {old})" in out
    assert "FILED" not in err
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["global/rules"]


def test_supersede_inherits_the_old_entry_links(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools")
    tree_env.tree.add_node("global/rules")
    old = tree_env.add_entry("the bench clamp jaw is steel", scope="global")["entry"]["id"]
    tree_env.tree.link(old, "global/tools")
    _main(monkeypatch, "--scope", "global", "--content", "the bench clamp jaw is now soft aluminium",
          "--supersedes", str(old), "--path", "global/rules")
    out = capsys.readouterr().out
    assert "OK linked under global/rules\n" in out
    assert f"OK linked under global/tools (from {old})" in out
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["global/rules", "global/tools"]


def test_path_with_log_only_or_note_is_refused(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("global/tools")
    r = memory_write.write_to_memory("x", scope="global", add_to_db=False, log_to_file=False, paths=["global/tools"])
    assert r["success"] is False and "--log-only" in r["error"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--type", "note", "--content", "x", "--path", "global/tools"])
    with pytest.raises(SystemExit):
        memory_write.main()
    assert "--type note is daily-log-only" in capsys.readouterr().out


def test_path_on_an_exact_duplicate_files_the_existing_entry(tree_env, monkeypatch, capsys):
    """F2: a write that resolves to the identical entry on file links that entry."""
    tree_env.tree.add_node("global/tools")
    old = tree_env.add_entry("bench clamp soft jaw", scope="global")["entry"]["id"]   # < 6 tokens: no dup guard
    _main(monkeypatch, "--scope", "global", "--content", "bench clamp soft jaw", "--path", "global/tools")
    out = capsys.readouterr().out
    assert f"OK linked existing {old} under global/tools" in out
    assert tree_env.tree.links_of(old) == ["global/tools"]


@pytest.mark.parametrize("flag", [["--sync", "2026-10-15"], ["--update-memory"]])
def test_path_with_sync_or_update_memory_is_refused(tree_env, monkeypatch, capsys, flag):
    """F3: --sync and --update-memory write no memory.db entry to file."""
    tree_env.tree.add_node("global/tools")
    monkeypatch.setattr(memory_write, "append_to_memory_file", lambda *a, **k: pytest.fail("must not run"))
    monkeypatch.setattr(memory_write, "sync_log_to_db", lambda *a, **k: pytest.fail("must not run"))
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--content", "x", *flag, "--path", "global/tools"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    assert f"--path files a memory.db entry; it cannot go with {flag[0]}" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["retired", "other-project"])
def test_path_on_a_retired_or_foreign_identical_entry_links_nothing(tree_env, monkeypatch, capsys, case):
    """F9: the identical entry found is retired, or in another project: nothing is
    filed, each path says why, and the exit code is as before (0)."""
    tree_env.tree.add_node("global/tools")
    tree_env.tree.add_node("alpha/fab")
    if case == "retired":
        old = tree_env.add_entry("bench clamp soft jaw", scope="global")["entry"]["id"]
        tree_env.retire_entry(old, "stale")
        paths, expect = ["global/tools"], "is retired"
    else:
        old = tree_env.add_entry("bench clamp soft jaw", scope="beta")["entry"]["id"]
        paths, expect = ["alpha/fab"], "is in scope beta"
    argv = ["--scope", "global" if case == "retired" else "alpha", "--content", "bench clamp soft jaw"]
    for p in paths:
        argv += ["--path", p]
    _main(monkeypatch, *argv)   # no SystemExit: exit code unchanged
    out, err = capsys.readouterr()
    assert f"NOT linked under {paths[0]}: identical memory {old} {expect}" in out
    restore = f'restore it with: simplex memory restore {old} --reason "..."'
    assert (restore in out) == (case == "retired")
    assert "WARN link of existing" not in err
    assert _rows_links(tree_env) == []


def _node_id(env, path):
    conn = env.get_connection()
    try:
        return conn.execute("SELECT id FROM memory_nodes WHERE path = ?", (path,)).fetchone()[0]
    finally:
        conn.close()


def _rows_links(env):
    conn = env.get_connection()
    try:
        return conn.execute("SELECT * FROM memory_node_links").fetchall()
    finally:
        conn.close()
