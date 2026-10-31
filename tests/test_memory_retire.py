"""simplex memory retire (SIMP-D2-093): close an entry without a successor,
reason recorded on the row, refusals exit non-zero and write nothing."""
import json

from memory import memory_retire


def test_retire_closes_entry_and_records_reason(mem_db, monkeypatch, capsys):
    eid = mem_db.add_entry("X is broken on Windows", scope="global")["entry"]["id"]
    rc = memory_retire.main([str(eid), "--reason", "fixed by SIMP-D2-093"])
    assert rc == 0
    out = capsys.readouterr().out
    assert f"OK retired {eid}: " in out
    row = mem_db.entry_chain(eid)["entry"]
    assert row["is_active"] == 0 and "fixed by SIMP-D2-093" in row["context"]
    assert all(e["id"] != eid for e in mem_db.list_entries(project_scope="*")["entries"])


def test_retire_missing_or_inactive_exits_1(mem_db, capsys):
    assert memory_retire.main(["9999", "--reason", "gone"]) == 1
    assert "not found" in capsys.readouterr().out
    eid = mem_db.add_entry("once", scope="global")["entry"]["id"]
    assert memory_retire.main([str(eid), "--reason", "first"]) == 0
    assert memory_retire.main([str(eid), "--reason", "again"]) == 1


def test_retire_requires_reason(mem_db, capsys):
    eid = mem_db.add_entry("needs a reason", scope="global")["entry"]["id"]
    assert memory_retire.main([str(eid), "--reason", "  "]) == 1
    assert mem_db.entry_chain(eid)["entry"]["is_active"] == 1


def test_retire_json_output(mem_db, capsys):
    eid = mem_db.add_entry("json me", scope="global")["entry"]["id"]
    assert memory_retire.main([str(eid), "--reason", "r", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["success"] and payload["entry"]["id"] == eid
