"""semantic_search --similar-to and embed_memory --id take a text memory id
or an id from before v7 (SIMP-D1-180). Hermetic: temp memory.db (mem_db), the
embedding backend stubbed."""
import json

from memory import embed_memory, semantic_search


def _with_old_id(db, content, old_id, vec=None):
    eid = db.add_entry(content, scope="global")["entry"]["id"]
    conn = db.get_connection()
    conn.execute("UPDATE memory_entries SET old_id = ? WHERE id = ?", (old_id, eid))
    if vec is not None:
        conn.execute("UPDATE memory_entries SET embedding = ?, embedding_model = 'hand' WHERE id = ?",
                     (embed_memory.embedding_to_bytes(vec), eid))
    conn.commit()
    conn.close()
    return eid


def test_find_similar_takes_a_text_id_or_an_old_id(mem_db, monkeypatch, capsys):
    a = _with_old_id(mem_db, "The bench clamp has soft jaws.", 471, vec=[1.0, 0.0, 0.0])
    b = _with_old_id(mem_db, "The bench vise has soft jaws.", 472, vec=[0.9, 0.1, 0.0])
    by_text = semantic_search.find_similar(a.lower(), threshold=0.5)
    by_old = semantic_search.find_similar("#471", threshold=0.5)
    assert by_text["source_id"] == by_old["source_id"] == a
    assert [e["id"] for e in by_old["similar_entries"]] == [b]
    assert semantic_search.find_similar("999") == {"success": False, "error": "Entry 999 not found"}
    monkeypatch.setattr("sys.argv", ["semantic_search.py", "--similar-to", "471", "--threshold", "0.5"])
    semantic_search.main()
    head, _, body = capsys.readouterr().out.partition("\n")
    assert head == "OK Found 1 results" and json.loads(body)["source_id"] == a


def test_embed_entry_takes_an_old_id_and_reports_the_stored_one(mem_db, monkeypatch):
    monkeypatch.setattr(embed_memory, "generate_embedding", lambda text, client=None: {
        "success": True, "embedding": [0.5, 0.5], "model": "stub", "dimensions": 2, "usage": {"total_tokens": 0}})
    eid = _with_old_id(mem_db, "The bench clamp has soft jaws.", 471)
    r = embed_memory.embed_entry("471")
    assert r["success"] and r["entry_id"] == eid
    assert mem_db.get_entry(eid)["entry"]["embedding_model"] == "stub"
    assert embed_memory.embed_entry(999) == {"success": False, "error": "Memory entry 999 not found"}
