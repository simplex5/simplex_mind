"""memory_sync delimiter hardening (SIMP-D2-044): generated content cannot
open/close an HTML comment, a damaged marker layout refuses to merge, and the
write is atomic (temp file + os.replace)."""
import pytest

from memory import memory_sync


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
