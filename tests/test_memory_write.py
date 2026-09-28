"""memory_write auto-tags DB entries with the active project (SIMP-D2-022)."""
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
    assert f"supersedes #{old}" in new["context"]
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
    assert f"superseding #{old}" in out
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
    assert f"#{old}" in r["error"] and "--supersedes" in r["error"] and "--allow-duplicate" in r["error"]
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
