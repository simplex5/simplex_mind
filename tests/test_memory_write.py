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
    old = write_env.add_entry("X is broken", scope="simplex_mind")["entry"]["id"]
    r = memory_write.write_to_memory("X was fixed on 2026-09-06", entry_type="fact", scope="simplex_mind",
                                     log_to_file=False, supersedes=old)
    assert r["success"], r
    new = r["db_result"]["entry"]
    assert f"supersedes {old}" in new["context"]
    assert write_env.get_entry(old)["entry"]["superseded_by"] == new["id"]
    assert write_env.get_entry(old)["entry"]["is_active"] == 0


def test_write_with_supersedes_refusal_surfaces_error(write_env):
    r = memory_write.write_to_memory("orphan", entry_type="fact", scope="simplex_mind",
                                     log_to_file=False, supersedes=9999)
    assert r["success"] is False
    assert "not found" in r["db_result"]["error"]


def test_write_with_authored_date(write_env):
    r = memory_write.write_to_memory("decided in July", entry_type="decision", scope="simplex_mind",
                                     log_to_file=False, authored_at="2026-07-01")
    assert r["success"], r
    assert r["db_result"]["entry"]["authored_at"] == "2026-07-01 00:00:00"


def test_cli_flags_reach_the_db(write_env, monkeypatch, capsys):
    old = write_env.add_entry("rule v1", scope="simplex_mind")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "simplex_mind",
                                     "--content", "rule v2", "--supersedes", str(old),
                                     "--authored", "2026-08-15"])
    memory_write.main()
    out = capsys.readouterr().out
    assert f"superseding {old}" in out
    chain = write_env.entry_chain(old)
    assert chain["successors"] and chain["successors"][0]["authored_at"] == "2026-08-15 00:00:00"


def test_cli_refusal_prints_the_reason_and_exits_1(write_env, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "simplex_mind",
                                     "--content", "orphan successor", "--supersedes", "9999"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    assert "ERROR Memory entry 9999 not found" in capsys.readouterr().out


def test_refused_supersede_writes_no_daily_log_line(write_env, tmp_path, monkeypatch):
    monkeypatch.setattr(memory_write, "LOGS_DIR", tmp_path / "logs")
    r = memory_write.write_to_memory("orphan successor", entry_type="fact", scope="simplex_mind",
                                     supersedes=9999)
    assert r["success"] is False
    logs = list((tmp_path / "logs").glob("*.md")) if (tmp_path / "logs").exists() else []
    assert not any("orphan successor" in p.read_text(encoding="utf-8") for p in logs)


# --- the scope split (SIMP-D1-180) ---

def test_scope_global_is_refused_with_one_line_naming_both_choices(write_env, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "global",
                                     "--content", "the user wants short replies"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert out == ("ERROR --scope global no longer exists: use --scope you (a rule about how the user works, "
                   "true everywhere) or --scope simplex_mind (brain development)\n")
    assert write_env.list_entries(project_scope="*", active_only=False)["total"] == 0


def test_default_scope_on_develop_is_simplex_mind(write_env, fake_projects, on_branch):
    on_branch("develop")
    r = memory_write.write_to_memory("the brain digest stays byte stable", log_to_file=False)
    assert r["success"], r
    entry = r["db_result"]["entry"]
    assert entry["scope"] == "simplex_mind" and entry["id"].startswith("SIMP-M-T9-")


def test_you_scope_write_gets_a_user_id(write_env, fake_projects, on_branch):
    on_branch("alpha-branch")
    r = memory_write.write_to_memory("the user wants one step at a time", scope="you", log_to_file=False)
    assert r["db_result"]["entry"]["scope"] == "you" and r["db_result"]["entry"]["id"].startswith("USER-M-T9-")


def test_cross_scope_supersedes_keeps_the_pointer_and_memory_read_shows_both(write_env, monkeypatch, capsys):
    """User ruling 2026-10-31 (SIMP-D1-180): across scopes the old row points at its replacement, as
    within one scope; memory_read --id shows the chain from either side."""
    from memory import memory_read
    old = write_env.add_entry("rule v1 about clamps", scope="simplex_mind")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "alpha",
                                     "--content", "rule v2 about clamps", "--supersedes", old])
    memory_write.main()
    out = capsys.readouterr().out
    gone = write_env.get_entry(old)["entry"]
    new_id = gone["superseded_by"]
    assert gone["is_active"] == 0 and new_id and new_id != old
    assert out.startswith(f"OK Memory entry created with ID {new_id}, superseding {old} (scope simplex_mind) "
                          f"by {new_id} (scope alpha)\n")
    assert write_env.get_entry(new_id)["entry"]["scope"] == "alpha"
    assert f"  superseded by {new_id} (authored " in memory_read.describe_entry(old)
    assert f"  supersedes {old} (authored " in memory_read.describe_entry(new_id)


def test_supersedes_without_scope_writes_in_the_predecessors_scope_and_files_there(write_env, fake_projects,
                                                                                   on_branch, monkeypatch, capsys):
    """Review fix 2: no --scope in an alpha session keeps a `you` rule in `you`, filed under you's nodes."""
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    on_branch("alpha-branch")
    memory_tree.add_node("you/habits", description="reply format")
    old = write_env.add_entry("the user wants answers as tables", scope="you")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--content",
                                     "the user wants answers as short tables", "--supersedes", old,
                                     "--path", "you/habits"])
    memory_write.main()
    out = capsys.readouterr().out
    new_id = write_env.get_entry(old)["entry"]["superseded_by"]
    assert write_env.get_entry(new_id)["entry"]["scope"] == "you"
    assert f"superseding {old}\n" in out   # same scope: no scope names in the message
    assert memory_tree.links_of(new_id) == ["you/habits"]


def test_cross_scope_supersede_inherits_no_link_from_the_other_scope(write_env, fake_projects, monkeypatch,
                                                                    capsys):
    """The predecessor's nodes are in its own scope: the successor is filed in its scope instead."""
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    memory_tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    old = write_env.add_entry("the bench clamp jaw is steel", scope="simplex_mind")["entry"]["id"]
    memory_tree.link(old, "simplex_mind/tools")
    r = memory_write.write_to_memory("the alpha bench clamp jaw is now soft", scope="alpha", log_to_file=False,
                                     supersedes=old)
    err = capsys.readouterr().err
    assert r["success"] and "WARN" not in err
    assert memory_tree.links_of(r["db_result"]["entry"]["id"]) == ["alpha/unsorted"]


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


def _write(content, scope="simplex_mind", **kw):
    return memory_write.write_to_memory(content, entry_type="fact", scope=scope, log_to_file=False, **kw)


def test_near_verbatim_same_scope_write_is_refused_with_both_exits(dup_env):
    old = dup_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    r = _write(PUSH + " again")
    assert r["success"] is False
    assert f"near-duplicate of {old}" in r["error"] and "--supersedes" in r["error"] and "--allow-duplicate" in r["error"]
    assert dup_env.list_entries(project_scope="*")["total"] == 1
    assert dup_env.events() and dup_env.events()[-1][0] == "refused"


def test_you_hit_from_project_write_offers_scope_you_exit(dup_env):
    """A 'you' entry is seen from every scope (SIMP-D1-180): the refusal offers replacing it in 'you'."""
    old = dup_env.add_entry(PUSH, scope="you")["entry"]["id"]
    r = _write(PUSH + " again", scope="alpha")
    assert r["success"] is False
    assert f"--supersedes {old} --scope you" in r["error"]


def test_brain_hit_from_project_write_only_warns(dup_env):
    """simplex_mind is a project like any other: its entries are not seen from alpha (SIMP-D1-180)."""
    dup_env.add_entry(PUSH, scope="simplex_mind")
    r = _write(PUSH + " again", scope="alpha")
    assert r["success"] is True and "a scope this write does not see" in r["dup_warning"]


def test_you_write_sees_only_you(dup_env):
    """A 'you' write is scored against 'you' entries only: a project's twin only warns."""
    dup_env.add_entry(PUSH, scope="alpha")
    assert _write(PUSH + " again", scope="you")["success"] is True
    old = dup_env.add_entry(PUSH + " for good", scope="you")["entry"]["id"]
    r = _write(PUSH + " for good again", scope="you")
    assert r["success"] is False and f"--supersedes {old}" in r["error"]


def test_hit_in_another_project_only_warns(dup_env):
    dup_env.add_entry(PUSH, scope="beta")
    r = _write(PUSH + " again", scope="alpha")
    assert r["success"] is True and r["db_result"]["success"]
    assert "beta" in r["dup_warning"]
    assert dup_env.events()[-1][0] == "warned"


def test_mid_coverage_warns_and_writes(dup_env):
    dup_env.add_entry(PUSH, scope="simplex_mind")
    r = _write("the push guard hook denies publishing feature branches to origin")
    assert r["success"] is True and r["db_result"]["success"]
    assert "near-duplicate" in r["dup_warning"]
    assert dup_env.events()[-1][0] == "warned"


def test_allow_duplicate_and_supersedes_bypass_the_refusal(dup_env):
    old = dup_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    r = _write(PUSH + " again", allow_duplicate=True)
    assert r["success"] is True and r["db_result"]["success"]
    r2 = _write(PUSH + " once more", supersedes=old)
    assert r2["success"] is True and r2["db_result"]["success"]


def test_short_entries_are_not_judged_at_all(dup_env):
    """< 6 content tokens: neither band (SIMP-D2-098 — a 4-word entry warned at 100%)."""
    dup_env.add_entry("push guard denies origin pushes", scope="simplex_mind")   # 5 content tokens
    r = _write("push guard denies origin pushes!")   # same 5 tokens, different hash: 100% overlap
    assert r["success"] is True and r["db_result"]["success"]
    assert not r.get("dup_warning")
    assert dup_env.events()[-1][0] == "clean"


def test_clean_write_logs_clean(dup_env):
    dup_env.add_entry(PUSH, scope="simplex_mind")
    r = _write("user prefers big modal windows over skinny ones")
    assert r["success"] is True and not r.get("dup_warning")
    assert dup_env.events()[-1][0] == "clean"


def test_cli_refusal_prints_exits(dup_env, monkeypatch, capsys):
    old = dup_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--db-only", "--scope", "simplex_mind",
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
    old = miss_write_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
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
    old = miss_write_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    r = _write(PUSH + " again")
    assert r["success"] is False
    assert [m["entry_id"] for m in miss_write_env.misses()] == [old]
    assert miss_write_env.misses()[0]["recall_log_id"] is None   # the session has no recall_log row


@pytest.mark.parametrize("shown_by", ["hook-state", "recall-log"])
def test_overlapping_write_of_an_entry_shown_this_session_logs_none(miss_write_env, shown_by):
    from memory import hook_state
    old = miss_write_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    if shown_by == "hook-state":
        hook_state.set_state("memory_recall", "sess-write-1", {"injected": [old]})
    else:
        hook_state.log_recall("sess-write-1", "the push guard prompt", None, [], [old])
    assert _write(OVERLAP)["success"] is True
    assert miss_write_env.misses() == []


def test_supersedes_write_and_no_session_env_log_none(miss_write_env, monkeypatch):
    old = miss_write_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    assert _write(OVERLAP, supersedes=old)["success"] is True
    assert miss_write_env.misses() == []
    other = miss_write_env.add_entry("user prefers big modal windows over skinny narrow ones",
                                     scope="simplex_mind")["entry"]["id"]
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    r = _write("user prefers big modal windows on wide screens")
    assert r["success"] is True and f"near-duplicate of {other}" in r["dup_warning"]   # it overlaps, and still no miss
    assert miss_write_env.misses() == []


def test_other_project_overlap_is_not_a_miss(miss_write_env):
    miss_write_env.add_entry(PUSH, scope="beta")
    assert _write(OVERLAP, scope="alpha")["success"] is True
    assert miss_write_env.misses() == []


def test_detection_error_does_not_change_the_write(miss_write_env, monkeypatch, capsys):
    miss_write_env.add_entry(PUSH, scope="simplex_mind")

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
    old = miss_write_env.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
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
    real = miss_write_env.add_entry(PUSH, scope="you")["entry"]["id"]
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
    tree_env.tree.add_node("simplex_mind/tools", description="clamps and jigs")
    tree_env.tree.add_node("simplex_mind/rules")
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp needs a soft jaw",
          "--path", "simplex_mind/tools", "--path", "simplex_mind/rules")
    out = capsys.readouterr().out
    assert "OK linked under simplex_mind/tools\nOK linked under simplex_mind/rules\n" in out
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["simplex_mind/rules", "simplex_mind/tools"]


def test_bad_path_refuses_and_writes_nothing(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    before = _count(tree_env)
    with pytest.raises(SystemExit) as exc:
        _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp needs a soft jaw",
              "--path", "simplex_mind/tools", "--path", "simplex_mind/nope")
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "ERROR Refused: --path simplex_mind/nope: no active node 'simplex_mind/nope'. Nearest nodes: simplex_mind/tools (" in out
    assert _count(tree_env) == before


def test_path_outside_the_write_scope_is_refused(tree_env):
    tree_env.tree.add_node("simplex_mind/tools")
    before = _count(tree_env)
    r = memory_write.write_to_memory("an alpha fact about clamps", scope="alpha", log_to_file=False,
                                     paths=["simplex_mind/tools"])
    assert r["success"] is False
    assert r["error"] == ("Refused: --path simplex_mind/tools: the memory's scope is alpha, simplex_mind/tools is "
                          "in scope simplex_mind; a memory links under its own scope's nodes only. "
                          "Nearest nodes: none")
    assert _count(tree_env) == before


def test_you_write_cannot_file_under_another_scope(tree_env):
    """No exception for 'you' (the old global could link anywhere): its own nodes only (SIMP-D1-180)."""
    tree_env.tree.add_node("simplex_mind/tools")
    before = _count(tree_env)
    r = memory_write.write_to_memory("the user prefers clamps over vises", scope="you", log_to_file=False,
                                     paths=["simplex_mind/tools"])
    assert r["success"] is False
    assert "the memory's scope is you, simplex_mind/tools is in scope simplex_mind" in r["error"]
    assert _count(tree_env) == before


def test_project_write_files_only_under_its_own_scope_nodes(tree_env, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    tree_env.tree.add_node("alpha/fab", description="bench clamp jaws")
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha", log_to_file=False)
    assert r["success"] and r["tree"]["auto"] == {"path": "alpha/fab", "score": 0.75}
    err = capsys.readouterr().err
    assert "FILED under alpha/fab (auto, 0.75)" in err and "simplex_mind/tools" not in err
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["alpha/fab"]
    refused = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha",
                                           log_to_file=False, paths=["simplex_mind/tools"])
    # the entry just filed lends alpha/fab its member terms (needs, soft): now every term matches
    assert refused["error"].endswith(". Nearest nodes: alpha/fab (1.00)")


def test_project_write_below_the_floor_files_under_its_own_unsorted(tree_env, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")   # 0.75, but global
    tree_env.tree.add_node("alpha/fab", description="bench vise")            # 0.25, below the floor
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="alpha", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "alpha/unsorted", "score": None}
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["alpha/unsorted"]
    assert "simplex_mind/tools" not in capsys.readouterr().err


def test_brain_write_files_under_its_own_nodes_only_on_a_project_branch(tree_env, on_branch, capsys):
    """The old global write could file under the active project's nodes; simplex_mind cannot (SIMP-D1-180)."""
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    tree_env.tree.add_node("alpha/fab", description="bench clamp jaws")
    on_branch("alpha-branch")
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="simplex_mind", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "simplex_mind/tools", "score": 0.75}
    assert "FILED under simplex_mind/tools (auto, 0.75)" in capsys.readouterr().err


def test_below_the_floor_files_under_unsorted_and_reuses_it(tree_env, monkeypatch, capsys):
    """A library write (no agent to name the group, e.g. the dashboard) is still filed by file_auto."""
    tree_env.tree.add_node("simplex_mind/tools", description="bench vise")
    r0 = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="simplex_mind", log_to_file=False)
    err = capsys.readouterr().err   # 1 of 4 terms: 0.25, below the floor
    floor = f"{tree_env.tree.SUGGEST_MIN_SCORE:.2f}"
    assert f"FILED under simplex_mind/unsorted (auto, no group scored {floor} or more)\n" == err
    assert "SUGGEST" not in err
    first = r0["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(first) == ["simplex_mind/unsorted"]
    node_id = _node_id(tree_env, "simplex_mind/unsorted")
    r = memory_write.write_to_memory("anodized hinge pins rattle", scope="simplex_mind", log_to_file=False)
    assert r["tree"]["auto"] == {"path": "simplex_mind/unsorted", "score": None}
    assert tree_env.tree.links_of(r["db_result"]["entry"]["id"]) == ["simplex_mind/unsorted"]
    assert _node_id(tree_env, "simplex_mind/unsorted") == node_id
    conn = tree_env.get_connection()
    try:
        assert conn.execute("SELECT COUNT(*) FROM memory_nodes WHERE path = 'simplex_mind/unsorted'").fetchone()[0] == 1
    finally:
        conn.close()
    refused = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="simplex_mind",
                                           log_to_file=False, paths=["simplex_mind/nope"])
    assert refused["error"] == "Refused: --path simplex_mind/nope: no active node 'simplex_mind/nope'. Nearest nodes: none"


def test_library_write_with_no_path_on_a_built_tree_files_under_the_best_node(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    tree_env.tree.add_node("simplex_mind/rules", description="house rules")
    result = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="simplex_mind",
                                          log_to_file=False)
    err = capsys.readouterr().err
    assert err == "FILED under simplex_mind/tools (auto, 0.75)\n"
    assert result["tree"]["auto"] == {"path": "simplex_mind/tools", "score": 0.75}
    assert "suggest" not in result["tree"]
    new_id = result["db_result"]["entry"]["id"]
    assert [(r["node_id"], r["source"]) for r in _rows_links(tree_env)] == [
        (_node_id(tree_env, "simplex_mind/tools"), "write")]
    assert tree_env.tree.links_of(new_id) == ["simplex_mind/tools"]


def test_failed_auto_filing_on_a_built_tree_suggests_and_links_nothing(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    monkeypatch.setattr(tree_env.tree, "link", lambda *a, **k: {"success": False, "error": "boom"})
    r = memory_write.write_to_memory("the bench clamp needs a soft jaw", scope="simplex_mind", log_to_file=False)
    assert r["success"] and "tree" not in r
    err = capsys.readouterr().err
    assert "WARN auto-filing SIMP-M-T9-" in err and "under simplex_mind/tools failed: boom" in err
    assert "SUGGEST --path simplex_mind/tools (0.75)" in err and "FILED" not in err
    assert _rows_links(tree_env) == []


def test_no_nodes_leaves_the_output_as_before(tree_env, monkeypatch, capsys):
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp needs a soft jaw")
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
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")   # 0.75: would be auto-filed here
    tree_env.tree.add_node("simplex_mind/rules", description="house rules")
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp needs a soft jaw",
          "--path", "simplex_mind/rules")
    out, err = capsys.readouterr()
    assert "OK linked under simplex_mind/rules\n" in out and "FILED" not in err and "SUGGEST" not in err
    result = json.loads(out[out.index("{"):])
    assert result["tree"]["auto"] is None
    assert tree_env.tree.links_of(result["db_result"]["entry"]["id"]) == ["simplex_mind/rules"]


def test_supersede_without_path_inherits_and_does_not_auto_file(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    tree_env.tree.add_node("simplex_mind/rules", description="house rules")
    old = tree_env.add_entry("house rule: the steel jaw stays", scope="simplex_mind")["entry"]["id"]
    tree_env.tree.link(old, "simplex_mind/rules")
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp needs a soft jaw",
          "--supersedes", str(old))
    out, err = capsys.readouterr()
    assert f"OK linked under simplex_mind/rules (from {old})" in out
    assert "FILED" not in err
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["simplex_mind/rules"]


def test_supersede_inherits_the_old_entry_links(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools")
    tree_env.tree.add_node("simplex_mind/rules")
    old = tree_env.add_entry("the bench clamp jaw is steel", scope="simplex_mind")["entry"]["id"]
    tree_env.tree.link(old, "simplex_mind/tools")
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the bench clamp jaw is now soft aluminium",
          "--supersedes", str(old), "--path", "simplex_mind/rules")
    out = capsys.readouterr().out
    assert "OK linked under simplex_mind/rules\n" in out
    assert f"OK linked under simplex_mind/tools (from {old})" in out
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["simplex_mind/rules", "simplex_mind/tools"]


def test_path_with_log_only_or_note_is_refused(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools")
    r = memory_write.write_to_memory("x", scope="simplex_mind", add_to_db=False, log_to_file=False, paths=["simplex_mind/tools"])
    assert r["success"] is False and "--log-only" in r["error"]
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--type", "note", "--content", "x", "--path", "simplex_mind/tools"])
    with pytest.raises(SystemExit):
        memory_write.main()
    assert "--type note is daily-log-only" in capsys.readouterr().out


def test_path_on_an_exact_duplicate_files_the_existing_entry(tree_env, monkeypatch, capsys):
    """F2: a write that resolves to the identical entry on file links that entry."""
    tree_env.tree.add_node("simplex_mind/tools")
    old = tree_env.add_entry("bench clamp soft jaw", scope="simplex_mind")["entry"]["id"]   # < 6 tokens: no dup guard
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "bench clamp soft jaw", "--path", "simplex_mind/tools")
    out = capsys.readouterr().out
    assert f"OK linked existing {old} under simplex_mind/tools" in out
    assert tree_env.tree.links_of(old) == ["simplex_mind/tools"]


@pytest.mark.parametrize("flag", [["--sync", "2026-10-15"], ["--update-memory"]])
def test_path_with_sync_or_update_memory_is_refused(tree_env, monkeypatch, capsys, flag):
    """F3: --sync and --update-memory write no memory.db entry to file."""
    tree_env.tree.add_node("simplex_mind/tools")
    monkeypatch.setattr(memory_write, "append_to_memory_file", lambda *a, **k: pytest.fail("must not run"))
    monkeypatch.setattr(memory_write, "sync_log_to_db", lambda *a, **k: pytest.fail("must not run"))
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--content", "x", *flag, "--path", "simplex_mind/tools"])
    with pytest.raises(SystemExit) as exc:
        memory_write.main()
    assert exc.value.code == 1
    assert f"--path files a memory.db entry; it cannot go with {flag[0]}" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["retired", "other-project"])
def test_path_on_a_retired_or_foreign_identical_entry_links_nothing(tree_env, monkeypatch, capsys, case):
    """F9: the identical entry found is retired, or in another project: nothing is
    filed. Another project's active entry: each path says why, exit 0. A retired one:
    the write is refused (exit 1) with the restore command (SIMP-D4-008)."""
    tree_env.tree.add_node("simplex_mind/tools")
    tree_env.tree.add_node("alpha/fab")
    if case == "retired":
        old = tree_env.add_entry("bench clamp soft jaw", scope="simplex_mind")["entry"]["id"]
        tree_env.retire_entry(old, "stale")
        paths, expect = ["simplex_mind/tools"], "is retired"
    else:
        old = tree_env.add_entry("bench clamp soft jaw", scope="beta")["entry"]["id"]
        paths, expect = ["alpha/fab"], "is in scope beta"
    argv = ["--scope", "simplex_mind" if case == "retired" else "alpha", "--content", "bench clamp soft jaw"]
    for p in paths:
        argv += ["--path", p]
    if case == "retired":
        with pytest.raises(SystemExit) as exc:
            _main(monkeypatch, *argv)
        assert exc.value.code == 1
        out, err = capsys.readouterr()
        assert f'simplex memory restore {old} --reason "..."' in out
        assert "OK" not in out.split()
    else:
        _main(monkeypatch, *argv)   # no SystemExit: the identical fact is on file, active
        out, err = capsys.readouterr()
        assert f"NOT linked under {paths[0]}: identical memory {old} {expect}" in out
        assert f"already on file as {old} (active, scope beta)" in out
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


# --- the writer names the group (SIMP-L3-090) ---

def test_cli_write_with_no_path_is_refused_and_lists_the_groups_without_scores(tree_env, tmp_path, monkeypatch,
                                                                              capsys):
    """Reproduces the report: 'the bench clamp' scored 0.75 against tools and was filed there unasked."""
    monkeypatch.setattr(memory_write, "LOGS_DIR", tmp_path / "logs")
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    tree_env.tree.add_node("simplex_mind/rules", description="house   rules " + "x" * 200)
    tree_env.tree.add_node("simplex_mind/rules/replies", description="reply format")
    tree_env.tree.add_node("simplex_mind/rules-old")
    tree_env.tree.add_node("simplex_mind/unsorted", description="holder", allow_similar=True)
    tree_env.tree.add_node("alpha/fab", description="another scope")
    before = _count(tree_env)
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--scope", "simplex_mind", "--type", "event", "--content",
                                     "the bench clamp needs a soft jaw"])
    with pytest.raises(SystemExit) as e:
        memory_write.main()
    out, err = capsys.readouterr()
    assert e.value.code == 1 and err == ""            # no FILED, no NOTE, no duplicate warning
    lines = out.splitlines()
    assert lines[0] == ("ERROR Refused: no --path. The writer names the memory's group; nothing was written. "
                        "Groups of scope simplex_mind:")
    cut = "house rules " + "x" * (memory_write.GROUP_DESC_CHARS - 15) + "..."
    assert lines[1:5] == [f"  simplex_mind/rules: {cut}", "  simplex_mind/rules/replies: reply format",
                          "  simplex_mind/rules-old", "  simplex_mind/tools: bench clamp jaws"]   # tree order
    assert lines[5] == ("Run the command again with --path <group>. When no group fits: --path "
                        "simplex_mind/unsorted, and tell the user which new group you would propose.")
    assert "0.75" not in out and "alpha/fab" not in out and "  simplex_mind/unsorted" not in out
    assert _count(tree_env) == before and _rows_links(tree_env) == []
    assert not (tmp_path / "logs").exists()            # a refused write leaves no daily-log line


def test_cli_unsorted_exit_works_when_the_scope_has_no_unsorted_node_yet(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("alpha/fab", description="bench clamp jaws")
    _main(monkeypatch, "--scope", "alpha", "--content", "anodized hinge pins rattle", "--path", "alpha/unsorted")
    out, err = capsys.readouterr()
    assert "OK linked under alpha/unsorted\n" in out and err == ""
    new_id = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert tree_env.tree.links_of(new_id) == ["alpha/unsorted"]
    with pytest.raises(SystemExit):   # only the write scope's own holder is made
        _main(monkeypatch, "--scope", "alpha", "--content", "brass shims creep", "--path", "simplex_mind/unsorted")
    assert "no active node 'simplex_mind/unsorted'" in capsys.readouterr().out


def test_cli_write_in_a_scope_with_no_topic_group_needs_no_path(tree_env, monkeypatch, capsys):
    """A tree built for another scope: alpha has no group to choose from, so the write goes to its holder."""
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    _main(monkeypatch, "--scope", "alpha", "--content", "the bench clamp needs a soft jaw")
    out, err = capsys.readouterr()
    assert err.startswith("FILED under alpha/unsorted (auto, ")
    _main(monkeypatch, "--scope", "alpha", "--content", "anodized hinge pins rattle")   # holder only: still none
    assert capsys.readouterr().err.startswith("FILED under alpha/unsorted (auto, ")


def test_cli_supersede_of_an_entry_with_no_link_in_the_scope_needs_a_path(tree_env, monkeypatch, capsys):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    old = tree_env.add_entry("the bench clamp jaw is steel", scope="simplex_mind")["entry"]["id"]
    with pytest.raises(SystemExit):
        _main(monkeypatch, "--content", "the bench clamp jaw is now soft", "--supersedes", old)
    assert "Refused: no --path." in capsys.readouterr().out
    assert tree_env.get_entry(old)["entry"]["is_active"] and tree_env.get_entry(old)["entry"]["superseded_by"] is None
    _main(monkeypatch, "--content", "the bench clamp jaw is now soft", "--supersedes", old,
          "--path", "simplex_mind/tools")
    new_id = tree_env.get_entry(old)["entry"]["superseded_by"]
    assert tree_env.tree.links_of(new_id) == ["simplex_mind/tools"]


def test_path_refusal_fails_open(tree_env, monkeypatch):
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    assert memory_write.path_refusal("simplex_mind").startswith("Refused: no --path.")

    def boom():
        raise RuntimeError("tree unreadable")
    monkeypatch.setattr(tree_env.tree, "tree_built", boom)
    assert memory_write.path_refusal("simplex_mind") is None


def test_cli_notes_an_event_and_a_preference_outside_you(tree_env, monkeypatch, capsys):
    _main(monkeypatch, "--scope", "simplex_mind", "--type", "event", "--content", "shipped the bench clamp jig")
    out, err = capsys.readouterr()
    eid = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert err == ("NOTE type event: it leaves recall after 14 days and is proposed for retirement after 45. "
                   "Something that stays true (a shipped system, where a thing lives) is a fact: write it again, "
                   f"worded as what is true now, with --type fact --supersedes {eid} (the same words again are "
                   "refused)\n")
    _main(monkeypatch, "--scope", "alpha", "--type", "preference", "--content", "the user wants answers as tables")
    out, err = capsys.readouterr()
    pid = json.loads(out[out.index("{"):])["db_result"]["entry"]["id"]
    assert err == ("NOTE scope alpha: a preference about how the user works in every project belongs in scope "
                   f"you: write it again, worded as a rule that holds everywhere, with --supersedes {pid} "
                   "--scope you --path you/<group> (the same words again are refused)\n")
    _main(monkeypatch, "--scope", "you", "--type", "preference", "--content", "the user wants short replies")
    _main(monkeypatch, "--scope", "simplex_mind", "--type", "fact", "--content", "the jig lives in drawer two")
    assert capsys.readouterr().err == ""


def test_supersede_with_the_same_words_is_refused_not_passed_off_as_a_write(tree_env, monkeypatch, capsys):
    """Seen on a copy of L3's memory.db: the retype the NOTE asked for answered success and changed nothing."""
    old = tree_env.add_entry("shipped the bench clamp jig", entry_type="event", scope="simplex_mind")["entry"]["id"]
    with pytest.raises(SystemExit) as e:
        _main(monkeypatch, "--scope", "simplex_mind", "--type", "fact", "--content", "shipped the bench clamp jig",
              "--supersedes", old)
    assert e.value.code == 1
    assert capsys.readouterr().out == (f"ERROR Duplicate content already exists: the new text is word for word "
                                       f"that of {old}; a supersede needs changed wording. Nothing was written\n")
    kept = tree_env.get_entry(old)["entry"]
    assert kept["type"] == "event" and kept["is_active"] and kept["superseded_by"] is None
    _main(monkeypatch, "--scope", "simplex_mind", "--type", "fact", "--content", "the bench clamp jig is in use",
          "--supersedes", old)
    new_id = tree_env.get_entry(old)["entry"]["superseded_by"]
    assert tree_env.get_entry(new_id)["entry"]["type"] == "fact"


def test_supersede_with_a_path_keeps_the_inherited_group_too(tree_env, monkeypatch, capsys):
    """--path adds a group to a superseding write; it does not move it (rule 310 says so)."""
    tree_env.tree.add_node("simplex_mind/tools")
    tree_env.tree.add_node("simplex_mind/rules")
    old = tree_env.add_entry("the bench clamp jaw is steel", scope="simplex_mind")["entry"]["id"]
    tree_env.tree.link(old, "simplex_mind/tools")
    _main(monkeypatch, "--content", "the bench clamp jaw is now soft", "--supersedes", old,
          "--path", "simplex_mind/rules")
    new_id = tree_env.get_entry(old)["entry"]["superseded_by"]
    assert sorted(tree_env.tree.links_of(new_id)) == ["simplex_mind/rules", "simplex_mind/tools"]


def test_cli_notes_a_group_waiting_in_unsorted_and_stays_quiet_on_a_mixed_pile(tree_env, monkeypatch, capsys):
    """A scope with no group files every write to its holder: a count alone would print on every one."""
    tree_env.tree.add_node("simplex_mind/tools", description="bench clamp jaws")
    waiting = []
    monkeypatch.setattr(memory_write, "_waiting_groups", lambda scope: [g for g in waiting if g["scope"] == scope])
    for text in ("anodized hinge pins rattle", "brass shims creep under load",
                 "the lathe chuck key hangs by the door", "the granite plate is covered at night"):
        _main(monkeypatch, "--scope", "simplex_mind", "--content", text, "--path", "simplex_mind/unsorted")
        assert capsys.readouterr().err == ""           # four unlike memories: nothing waits, nothing said
    waiting.append({"scope": "simplex_mind", "memories": ["SIMP-M-T9-001", "SIMP-M-T9-002", "SIMP-M-T9-003"],
                    "terms": ["hinge", "pin", "rattle", "anodized", "shim"]})
    waiting.append({"scope": "alpha", "memories": ["ALPH-M-T9-001"], "terms": ["weld"]})
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "hinge pins rattle less when greased",
          "--path", "simplex_mind/unsorted")
    assert capsys.readouterr().err == (
        "NOTE simplex_mind/unsorted: 1 group(s) of alike memories wait for a name, none is added automatically: "
        "SIMP-M-T9-001 SIMP-M-T9-002 SIMP-M-T9-003 (about: hinge, pin, rattle, anodized). Propose a group name "
        "for each to the user\n")
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the soft jaw is aluminium",
          "--path", "simplex_mind/tools")
    assert capsys.readouterr().err == ""               # a write filed under a group says nothing

    def boom(scope):
        raise RuntimeError("upkeep unreadable")
    monkeypatch.setattr(memory_write, "_waiting_groups", boom)
    _main(monkeypatch, "--scope", "simplex_mind", "--content", "the surface gauge lives in drawer four",
          "--path", "simplex_mind/unsorted")
    assert capsys.readouterr().err == ""               # the note never breaks a write


# --- exact duplicates (SIMP-D4-008) ---

def test_identical_text_of_an_active_entry_says_already_on_file(write_env):
    eid = write_env.add_entry("the port is 8080", scope="simplex_mind")["entry"]["id"]
    r = memory_write.write_to_memory("the port is 8080", entry_type="fact", scope="simplex_mind",
                                     log_to_file=False, allow_duplicate=True)
    assert r["success"], r
    assert r["duplicate_existing"] == eid
    assert f"already on file as {eid}" in r["message"]


def test_identical_text_of_a_retired_entry_is_refused_with_restore(write_env):
    eid = write_env.add_entry("the port is 8080", scope="simplex_mind")["entry"]["id"]
    write_env.retire_entry(eid, "wrong")
    r = memory_write.write_to_memory("the port is 8080", entry_type="fact", scope="simplex_mind",
                                     log_to_file=False, allow_duplicate=True)
    assert r["success"] is False
    assert f"simplex memory restore {eid}" in r["error"]


def test_identical_text_of_a_superseded_entry_names_retire_then_restore(write_env):
    old = write_env.add_entry("the port is 8080", scope="simplex_mind")["entry"]["id"]
    new = write_env.supersede_entry(old, content="the port is 9090", scope="simplex_mind")["entry"]["id"]
    r = memory_write.write_to_memory("the port is 8080", entry_type="fact", scope="simplex_mind",
                                     log_to_file=False, allow_duplicate=True)
    assert r["success"] is False
    assert f"simplex memory retire {new}" in r["error"]
    assert f"simplex memory restore {old}" in r["error"]


def test_ticket_repro_write_supersede_retire_write_again(write_env, monkeypatch, capsys):
    """The ticket's repro: X written with --supersedes A (wrong id), X retired, X written again."""
    a = write_env.add_entry("A: the fact that was wrongly superseded", scope="simplex_mind")["entry"]["id"]
    x = write_env.supersede_entry(a, content="X: the new fact", scope="simplex_mind")["entry"]["id"]
    write_env.retire_entry(x, "superseded the wrong entry")
    notes = []
    monkeypatch.setattr(memory_write, "_append_note", lambda *a, **k: notes.append(a) or {"success": True})
    monkeypatch.setattr("sys.argv", ["memory_write.py", "--content", "X: the new fact", "--type", "fact",
                                     "--importance", "5", "--scope", "simplex_mind", "--allow-duplicate",
                                     "--ticket", "SIMP-D4-008", "--db-only"])
    with pytest.raises(SystemExit) as exit_:
        memory_write.main()
    out = capsys.readouterr().out
    assert exit_.value.code == 1
    assert "Memory written successfully" not in out
    assert f"simplex memory restore {x}" in out
    assert notes == []
