"""simplex memory restore (SIMP-D2-103): reverse a retirement — active again,
expires_at cleared, reason on the row; refused on active, superseded, missing,
or reasonless. Nothing is ever deleted by retire, so this is a flag flip."""
from memory import memory_restore


def test_restore_reactivates_and_clears_expiry(mem_db, capsys):
    eid = mem_db.add_entry("X is broken on Windows", scope="global")["entry"]["id"]
    assert mem_db.retire_entry(eid, "fixed")["success"]
    assert memory_restore.main([str(eid), "--reason", "still broken after all"]) == 0
    assert f"OK restored {eid}: " in capsys.readouterr().out
    row = mem_db.entry_chain(eid)["entry"]
    assert row["is_active"] == 1 and row["expires_at"] is None
    assert "retired" in row["context"] and "restored" in row["context"]
    assert any(e["id"] == eid for e in mem_db.list_entries(project_scope="*")["entries"])


def test_restore_refuses_active_missing_and_reasonless(mem_db, capsys):
    eid = mem_db.add_entry("still true", scope="global")["entry"]["id"]
    assert memory_restore.main([str(eid), "--reason", "x"]) == 1
    assert "already active" in capsys.readouterr().out
    assert memory_restore.main(["9999", "--reason", "x"]) == 1
    mem_db.retire_entry(eid, "gone")
    assert memory_restore.main([str(eid), "--reason", "  "]) == 1
    assert mem_db.entry_chain(eid)["entry"]["is_active"] == 0


def test_restore_refuses_a_superseded_entry(mem_db, capsys):
    old = mem_db.add_entry("the port is 8080", scope="global")["entry"]["id"]
    new = mem_db.supersede_entry(old, content="the port is 9090", scope="global")["entry"]["id"]
    assert memory_restore.main([str(old), "--reason", "x"]) == 1
    assert f"superseded by {new}" in capsys.readouterr().out
    assert mem_db.entry_chain(old)["entry"]["is_active"] == 0


def test_restore_superseded_entry_after_its_successor_is_retired(mem_db, capsys):
    """SIMP-D4-008: the refusal's own exit (retire the successor) now leads to a restore that works."""
    old = mem_db.add_entry("the port is 8080", scope="global")["entry"]["id"]
    new = mem_db.supersede_entry(old, content="the port is 9090", scope="global")["entry"]["id"]
    assert memory_restore.main([str(old), "--reason", "x"]) == 1
    assert f"simplex memory retire {new}" in capsys.readouterr().out
    mem_db.retire_entry(new, "superseded the wrong entry")
    assert memory_restore.main([str(old), "--reason", "wrong supersede undone"]) == 0
    row = mem_db.entry_chain(old)["entry"]
    assert row["is_active"] == 1 and row["superseded_by"] is None and row["expires_at"] is None
    assert f"was superseded by {new}" in row["context"]
