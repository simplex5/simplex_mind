"""memory_sync delimiter hardening (SIMP-D2-044): generated content cannot
open/close an HTML comment, a damaged marker layout refuses to merge, and the
write is atomic (temp file + os.replace)."""
import json
import textwrap

import pytest

from memory import memory_sync


@pytest.fixture(autouse=True)
def _guard_root(tmp_path, monkeypatch):
    """The commit-guard filter reads projects.yaml and database/config.json at
    memory_sync._REPO_ROOT: point it at an empty temp root, never the live files.
    Its own folder, so a fake_projects projects.yaml in tmp_path is not read."""
    root = tmp_path / "sync-root"
    (root / "database").mkdir(parents=True)
    monkeypatch.setattr(memory_sync, "_REPO_ROOT", root)
    return root


def test_generated_content_cannot_carry_markers():
    evil = {"content": f"note {memory_sync.BLOCK_END} rest", "created_at": "2026-09-05", "importance": 7}
    line = memory_sync._format_entry(evil)
    assert memory_sync.BLOCK_END not in line
    assert "<!- -" in line
    assert memory_sync.BLOCK_BEGIN not in memory_sync._format_decision(
        {"content": memory_sync.BLOCK_BEGIN, "created_at": "2026-09-05"})


def test_merge_replaces_single_block_and_keeps_curated_text():
    existing = ("# Memory\n\ncurated top\n\n" + memory_sync.BLOCK_BEGIN + "\nold\n"
                + memory_sync.BLOCK_END + "\n\ncurated bottom\n")
    block = memory_sync.BLOCK_BEGIN + "\nnew\n" + memory_sync.BLOCK_END
    merged = memory_sync.merge_block_into_file(existing, block)
    assert "curated top" in merged and "curated bottom" in merged
    assert "new" in merged and "\nold\n" not in merged
    assert merged.count(memory_sync.BLOCK_BEGIN) == 1 and merged.count(memory_sync.BLOCK_END) == 1


def test_merge_appends_when_no_block_yet():
    merged = memory_sync.merge_block_into_file("# Memory\n", memory_sync.BLOCK_BEGIN + "\nx\n" + memory_sync.BLOCK_END)
    assert merged.startswith("# Memory\n") and merged.rstrip().endswith(memory_sync.BLOCK_END)


@pytest.mark.parametrize("layout", [
    "{b}\n1\n{e}\n{b}\n2\n{e}\n",   # two blocks
    "{b}\nno end\n",                # begin only
    "{e}\nstray end\n{b}\n",        # end before begin
    "{b}\n{e}\n{e}\n",              # duplicate end
])
def test_damaged_marker_layout_refuses(layout):
    existing = layout.format(b=memory_sync.BLOCK_BEGIN, e=memory_sync.BLOCK_END)
    with pytest.raises(ValueError):
        memory_sync.merge_block_into_file(existing, memory_sync.BLOCK_BEGIN + "\nx\n" + memory_sync.BLOCK_END)


def test_sync_reports_error_and_writes_nothing_on_damage(tmp_path, monkeypatch):
    target = tmp_path / "MEMORY.md"
    damaged = memory_sync.BLOCK_BEGIN + "\n1\n" + memory_sync.BLOCK_END + "\n" + memory_sync.BLOCK_BEGIN + "\n"
    target.write_text(damaged, encoding="utf-8")
    monkeypatch.setattr(memory_sync, "MEMORY_FILE", target)
    monkeypatch.setattr(memory_sync, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(memory_sync, "list_entries", lambda **kw: {"success": True, "entries": []})
    result = memory_sync.sync()
    assert result["success"] is False and "markers" in result["error"]
    assert target.read_text(encoding="utf-8") == damaged


def test_sync_writes_atomically(tmp_path, monkeypatch):
    target = tmp_path / "MEMORY.md"
    target.write_text("# Memory\n\ncurated\n", encoding="utf-8")
    monkeypatch.setattr(memory_sync, "MEMORY_FILE", target)
    monkeypatch.setattr(memory_sync, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(memory_sync, "list_entries",
                        lambda **kw: {"success": True, "entries": [
                            {"content": "fact one", "importance": 8, "created_at": "2026-09-05"}]}
                        if kw.get("entry_type") == "fact" else {"success": True, "entries": []})
    result = memory_sync.sync()
    assert result["success"]
    text = target.read_text(encoding="utf-8")
    assert "curated" in text and "fact one" in text
    assert not list(tmp_path.glob(".MEMORY.md.*.tmp"))  # temp file replaced, not left behind


@pytest.mark.parametrize("entry_type,importance", [
    ("decision", 7), ("fact", 8), ("insight", 7), ("event", 8),
])
def test_block_carries_brain_and_you_entries_only_while_a_project_is_active(
        mem_db, fake_projects, on_branch, entry_type, importance):
    """SIMP-D1-120: the tracked MEMORY.md never takes a project-scoped entry,
    whichever project is active; it is the brain's: simplex_mind plus you (SIMP-D1-180)."""
    on_branch("alpha-branch")
    mem_db.add_entry(f"alpha-only {entry_type} text", entry_type=entry_type,
                     importance=importance, scope="alpha")
    mem_db.add_entry(f"framework {entry_type} text", entry_type=entry_type,
                     importance=importance, scope="simplex_mind")
    mem_db.add_entry(f"about the user {entry_type} text", entry_type=entry_type,
                     importance=importance, scope="you")
    block = memory_sync.generate_auto_block()
    assert f"framework {entry_type} text" in block and f"about the user {entry_type} text" in block
    assert "alpha-only" not in block


def _entries_by_type(**by_type):
    return lambda **kw: {"success": True, "entries": by_type.get(kw.get("entry_type"), [])}


def test_entries_the_commit_guard_would_refuse_are_skipped_and_counted(
        _guard_root, tmp_path, monkeypatch, capsys):
    """Ruling R9 (memory #464): an entry naming a registered project or holding
    a private name never reaches MEMORY.md; the count is printed, never the terms."""
    (_guard_root / "projects.yaml").write_text(textwrap.dedent("""\
        projects:
          orchard:
            path: ~/work/grove
            ticket_prefix: ORCH
            branch: orchard-dev
    """), encoding="utf-8")
    (_guard_root / "database" / "config.json").write_text(
        json.dumps({"private_names": ["Zebulon"]}), encoding="utf-8")
    target = tmp_path / "MEMORY.md"
    target.write_text("# Memory\n", encoding="utf-8")
    monkeypatch.setattr(memory_sync, "MEMORY_FILE", target)
    monkeypatch.setattr(memory_sync, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(memory_sync, "list_entries", _entries_by_type(
        decision=[{"content": "the orchard site ships weekly", "created_at": "2026-10-01"},
                  {"content": "framework rule stays", "created_at": "2026-10-01"}],
        fact=[{"content": "Zebulon prefers short answers", "importance": 8},
              {"content": "ticket ORCH-D1-004 is the pilot", "importance": 8}],
        event=[{"content": "moved ~/work/grove/assets", "created_at": "2026-10-02"}],
    ))
    block = memory_sync.generate_auto_block()
    assert "framework rule stays" in block
    for gone in ("orchard", "Zebulon", "ORCH-", "grove"):
        assert gone not in block
    assert "*No high-importance facts recorded.*" in block and "### Events" not in block

    result = memory_sync.sync()
    out = capsys.readouterr().out
    assert result["success"] and result["skipped"] == 4
    assert "skipped 4 entries that name a registered project or a private name" in out
    assert "Zebulon" not in out and "orchard" not in out
    written = target.read_text(encoding="utf-8")
    assert "framework rule stays" in written and "Zebulon" not in written


def test_sync_refuses_when_a_guard_file_cannot_be_parsed(_guard_root, tmp_path, monkeypatch):
    (_guard_root / "database" / "config.json").write_text("{not json", encoding="utf-8")
    target = tmp_path / "MEMORY.md"
    target.write_text("# Memory\n", encoding="utf-8")
    monkeypatch.setattr(memory_sync, "MEMORY_FILE", target)
    monkeypatch.setattr(memory_sync, "list_entries", _entries_by_type())
    result = memory_sync.sync()
    assert result["success"] is False and "database/config.json cannot be parsed" in result["error"]
    assert target.read_text(encoding="utf-8") == "# Memory\n"
