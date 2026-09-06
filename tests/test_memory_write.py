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
