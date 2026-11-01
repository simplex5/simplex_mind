import pytest


@pytest.fixture(params=["combined", "split"])
def mem_db(request, tmp_path, monkeypatch):
    """memory_db on a temp file (combined layout), or on a temp folder with
    one store per scope (split layout, SIMP-D1-180): every public function
    must behave the same in both."""
    from memory import memory_db
    path = tmp_path / "memory.db"
    if request.param == "split":
        path = tmp_path / "stores"
        path.mkdir()
    monkeypatch.setattr(memory_db, "DB_PATH", path)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return memory_db


@pytest.fixture
def one_file_db(tmp_path, monkeypatch):
    """memory_db on one temp file: for checks of the file itself (schema,
    migrations) and of modules not yet on the stores."""
    from memory import memory_db
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    return memory_db


def _entry_conn(mem_db, eid):
    """A connection to the store holding entry `eid`."""
    return mem_db.get_connection(mem_db.locate_entry(eid)["scope"])


def test_add_and_get_entry(mem_db):
    r = mem_db.add_entry("The sky is blue", entry_type="fact", importance=7)
    assert r["success"]
    got = mem_db.get_entry(r["entry"]["id"])
    assert got["success"]
    assert got["entry"]["content"] == "The sky is blue"
    assert got["entry"]["importance"] == 7


def test_duplicate_content_not_duplicated(mem_db):
    first = mem_db.add_entry("same thing twice")
    second = mem_db.add_entry("same thing twice")
    # Content-hash dedup: second call must not create a distinct new entry
    assert first["success"]
    assert not (second.get("success") and second["entry"]["id"] != first["entry"]["id"])


def test_invalid_type_rejected(mem_db):
    r = mem_db.add_entry("x", entry_type="vibe")
    assert r["success"] is False


def test_update_entry(mem_db):
    eid = mem_db.add_entry("original", entry_type="fact")["entry"]["id"]
    r = mem_db.update_entry(eid, content="edited")
    assert r["success"]
    assert mem_db.get_entry(eid)["entry"]["content"] == "edited"


def test_soft_delete_hides_from_list(mem_db):
    eid = mem_db.add_entry("to be deleted")["entry"]["id"]
    assert mem_db.delete_entry(eid)["success"]
    listed = mem_db.list_entries()
    assert all(e["id"] != eid for e in listed.get("entries", []))


def test_list_filters_by_type(mem_db):
    mem_db.add_entry("a preference", entry_type="preference")
    mem_db.add_entry("a fact", entry_type="fact")
    r = mem_db.list_entries(entry_type="preference")
    assert r["success"]
    assert {e["type"] for e in r["entries"]} == {"preference"}


def test_search_underscore_matches_literally(mem_db):
    # '_' is a LIKE any-one-char wildcard; unescaped, snake_case queries
    # match imposters (SIMP-D2-034)
    mem_db.add_entry("using memory_write for notes", entry_type="fact")
    mem_db.add_entry("using memoryXwrite imposter", entry_type="fact")
    r = mem_db.search_entries("memory_write")
    contents = [e["content"] for e in r["entries"]]
    assert any("memory_write" in c for c in contents)
    assert all("memoryXwrite" not in c for c in contents)


def test_search_percent_matches_literally(mem_db):
    # '%' is a LIKE any-run wildcard; unescaped, it matched everything
    mem_db.add_entry("progress at 100% done", entry_type="fact")
    mem_db.add_entry("unrelated entry about cats", entry_type="fact")
    r = mem_db.search_entries("100%")
    contents = [e["content"] for e in r["entries"]]
    assert contents and all("100%" in c for c in contents)


def _set_fake_embedding(mem_db, eid):
    conn = _entry_conn(mem_db, eid)
    conn.execute(
        "UPDATE memory_entries SET embedding = ?, embedding_model = ? WHERE id = ?",
        (b"\x00\x01\x02", "test-model", eid))
    conn.commit()
    conn.close()


def _raw_embedding(mem_db, eid):
    conn = _entry_conn(mem_db, eid)
    row = conn.execute(
        "SELECT embedding, embedding_model FROM memory_entries WHERE id = ?",
        (eid,)).fetchone()
    conn.close()
    return row["embedding"], row["embedding_model"]


def test_content_update_clears_stale_embedding(mem_db):
    # The stored vector describes the old text — a content edit must clear it
    # so semantic search can't rank new content by the old meaning (SIMP-D2-034)
    eid = mem_db.add_entry("old content", entry_type="fact")["entry"]["id"]
    _set_fake_embedding(mem_db, eid)
    assert mem_db.update_entry(eid, content="new content")["success"]
    embedding, model = _raw_embedding(mem_db, eid)
    assert embedding is None
    assert model is None


def test_non_content_update_keeps_embedding(mem_db):
    eid = mem_db.add_entry("stable content", entry_type="fact")["entry"]["id"]
    _set_fake_embedding(mem_db, eid)
    assert mem_db.update_entry(eid, importance=9)["success"]
    embedding, model = _raw_embedding(mem_db, eid)
    assert embedding is not None
    assert model == "test-model"


# --- project-scoped recall + centralized expiry (SIMP-D2-037) ---

def test_scope_isolation_in_search(mem_db, fake_projects, on_branch):
    """scope_predicate (SIMP-D1-180): a scope sees itself plus 'you'; 'you' sees 'you'; 'global' (an old
    caller) reads as 'simplex_mind'; 'auto' is the session's scope; '*' sees every scope."""
    mem_db.add_entry("alpha secret plans", scope="alpha")
    mem_db.add_entry("beta secret plans", scope="beta")
    mem_db.add_entry("brain secret plans", scope="simplex_mind")
    mem_db.add_entry("user secret plans", scope="you")

    def seen(scope):
        return {e["content"].split()[0] for e in mem_db.search_entries("secret plans", project_scope=scope)["entries"]}
    assert seen("alpha") == {"alpha", "user"}
    assert seen("simplex_mind") == {"brain", "user"}
    assert seen("global") == {"brain", "user"}
    assert seen("you") == {"user"}
    assert seen("*") == {"alpha", "beta", "brain", "user"}
    on_branch("alpha-branch")
    assert seen("auto") == {"alpha", "user"}
    on_branch("develop")
    assert seen("auto") == {"brain", "user"}


def test_scope_isolation_in_list_and_recent(mem_db):
    mem_db.add_entry("alpha fact", scope="alpha")
    mem_db.add_entry("user fact", scope="you")
    mem_db.add_entry("brain fact", scope="simplex_mind")
    listed = mem_db.list_entries(project_scope="beta")
    assert {e["content"] for e in listed["entries"]} == {"user fact"}
    recent = mem_db.get_recent(hours=24, project_scope="beta")
    assert {e["content"] for e in recent["entries"]} == {"user fact"}


def test_scope_weight_current_you_other(one_file_db, fake_projects, on_branch):
    from memory import memory_tree
    assert one_file_db.scope_weight("alpha", "alpha") == 1.0
    assert one_file_db.scope_weight("you", "alpha") == memory_tree.ROOT_YOU == 0.7
    assert one_file_db.scope_weight("simplex_mind", "alpha") == memory_tree.ROOT_OTHER == 0.6
    assert one_file_db.scope_weight("beta", "simplex_mind") == 0.6
    assert one_file_db.scope_weight("simplex_mind", "global") == 1.0          # 'global' reads as simplex_mind
    assert one_file_db.scope_weight("beta", "*") == 1.0                       # every scope unweighted
    cfg = memory_tree.RecallConfig(root_you=0.5, root_other=0.2)
    assert (one_file_db.scope_weight("you", "alpha", cfg), one_file_db.scope_weight("beta", "alpha", cfg)) == (0.5, 0.2)
    on_branch("alpha-branch")
    assert one_file_db.scope_weight("alpha", "auto") == 1.0 and one_file_db.scope_weight("simplex_mind", None) == 0.6


def test_scope_weight_of_a_named_scope_is_full_while_name_boost_is_on(one_file_db):
    """User ruling 2026-10-31 (SIMP-D1-180): a project the user names counts as the current one."""
    from memory import memory_tree
    assert one_file_db.scope_weight("beta", "alpha", named=("beta",)) == 1.0
    assert one_file_db.scope_weight("gamma", "alpha", named=("beta",)) == memory_tree.ROOT_OTHER
    assert one_file_db.scope_weight("you", "alpha", named=("you",)) == memory_tree.ROOT_YOU   # you is never named
    off = memory_tree.RecallConfig(name_boost=False)
    assert one_file_db.scope_weight("beta", "alpha", off, named=("beta",)) == memory_tree.ROOT_OTHER
    assert one_file_db.scope_weight("beta", "*", off, named=()) == 1.0


def test_expired_entry_invisible_everywhere(mem_db):
    # expiry was honored by list but ignored by search — the shared predicate
    # must make every read path agree
    mem_db.add_entry("stale entry", expires_at="2000-01-01 00:00:00", scope="simplex_mind")
    mem_db.add_entry("fresh entry", scope="simplex_mind")
    searched = {e["content"] for e in mem_db.search_entries("entry", project_scope="*")["entries"]}
    listed = {e["content"] for e in mem_db.list_entries(project_scope="*")["entries"]}
    assert "stale entry" not in searched and "fresh entry" in searched
    assert "stale entry" not in listed and "fresh entry" in listed


def test_add_entry_auto_scope_resolves_active_project(mem_db, fake_projects, on_branch):
    on_branch("alpha-branch")
    r = mem_db.add_entry("written during alpha session")
    assert r["entry"]["scope"] == "alpha"
    on_branch("develop")
    r2 = mem_db.add_entry("written on brain branch")
    assert r2["entry"]["scope"] == "simplex_mind"


def test_a_global_write_is_stored_as_migration_8_sorts_it(mem_db):
    """An old caller (a distiller candidate queued before the split) still passing 'global'."""
    you = mem_db.add_entry("the user wants tables", scope="global", tags=["kind:you"])["entry"]
    brain = mem_db.add_entry("the digest stays byte stable", scope="global")["entry"]
    assert (you["scope"], you["id"][:4]) == ("you", "USER")
    assert (brain["scope"], brain["id"][:4]) == ("simplex_mind", "SIMP")


def test_migration_backfills_scope_from_tags(tmp_path, monkeypatch):
    """A legacy (pre-v3) DB gets scope backfilled from its project:<name> tags."""
    import json as _json
    import sqlite3
    from memory import memory_db

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    memory_db._migration_1_base_schema(conn)
    conn.execute(
        "INSERT INTO memory_entries (type, content, content_hash, tags) VALUES ('fact', 'tagged entry', 'h1', ?)",
        (_json.dumps(["project:alpha", "SIMP-D2-001"]),))
    conn.execute(
        "INSERT INTO memory_entries (type, content, content_hash) VALUES ('fact', 'untagged entry', 'h2')")
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()

    monkeypatch.setattr(memory_db, "DB_PATH", db_path)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    conn = memory_db.get_connection()
    rows = {r["content"]: r["scope"]
            for r in conn.execute("SELECT content, scope FROM memory_entries")}
    conn.close()
    assert rows == {"tagged entry": "alpha", "untagged entry": "simplex_mind"}   # global, then v8


def test_bm25_corpus_respects_scope(one_file_db):
    from memory import hybrid_search as hs
    one_file_db.add_entry("quantum widget alpha", scope="alpha")
    one_file_db.add_entry("quantum widget beta", scope="beta")
    one_file_db.add_entry("quantum widget you", scope="you")
    contents = {e["content"] for e in hs.get_all_entries_for_bm25(project_scope="alpha")}
    assert contents == {"quantum widget alpha", "quantum widget you"}


# --- frozen migration SQL (SIMP-D2-040) ---

def test_shipped_migrations_are_frozen_literals(one_file_db):
    """Shipped migration DDL must never be built from mutable constants —
    editing VALID_TYPES once silently rewrote migration 1 and forced
    migration 2 to exist. Pin the source AND the produced schema."""
    import inspect
    for fn in (one_file_db._migration_1_base_schema, one_file_db._migrate_type_constraint):
        src = inspect.getsource(fn)
        assert "join(VALID_TYPES)" not in src   # the exact interpolation that shipped
        assert "f'''" not in src and 'f"""' not in src  # no f-string DDL at all


def test_fresh_schema_type_check_is_byte_pinned(one_file_db):
    conn = one_file_db.get_connection()
    (sql,) = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='memory_entries'").fetchone()
    conn.close()
    assert ("CHECK(type IN ('fact', 'preference', 'event', 'insight', "
            "'task', 'relationship', 'decision'))") in sql


# --- access-log FK repair (SIMP-D1-064) ---

def _legacy_v1_db(db_path):
    """A pre-'decision' v1 database with access-log rows, as old machines have it."""
    import sqlite3
    conn = sqlite3.connect(db_path)
    conn.execute('''
        CREATE TABLE memory_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK(type IN ('fact', 'preference', 'event', 'insight', 'task', 'relationship')),
            content TEXT NOT NULL,
            content_hash TEXT UNIQUE,
            source TEXT DEFAULT 'session' CHECK(source IN ('user', 'inferred', 'session', 'external', 'system')),
            confidence REAL DEFAULT 1.0,
            importance INTEGER DEFAULT 5 CHECK(importance BETWEEN 1 AND 10),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_accessed DATETIME,
            access_count INTEGER DEFAULT 0,
            embedding BLOB,
            embedding_model TEXT,
            tags TEXT,
            context TEXT,
            expires_at DATETIME,
            is_active INTEGER DEFAULT 1
        )
    ''')
    conn.execute('''
        CREATE TABLE memory_access_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memory_id INTEGER,
            access_type TEXT CHECK(access_type IN ('read', 'search', 'update', 'reference')),
            query TEXT,
            accessed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            session_id TEXT,
            FOREIGN KEY (memory_id) REFERENCES memory_entries(id)
        )
    ''')
    conn.execute("INSERT INTO memory_entries (type, content, content_hash) VALUES ('fact', 'old fact', 'h1')")
    conn.executemany(
        "INSERT INTO memory_access_log (memory_id, access_type, query, session_id) VALUES (1, ?, ?, 's1')",
        [("read", None), ("search", "old")])
    conn.execute("PRAGMA user_version = 1")
    conn.commit()
    conn.close()


def _access_log_state(conn):
    (sql,) = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='memory_access_log'").fetchone()
    rows = conn.execute(
        "SELECT id, memory_id, access_type, query, session_id FROM memory_access_log ORDER BY id").fetchall()
    return sql, [tuple(r) for r in rows], conn.execute("PRAGMA foreign_key_check").fetchall()


def test_legacy_db_access_log_fk_survives_migrations(tmp_path, monkeypatch):
    """Migration 2's RENAME repoints the access-log FK at memory_entries_old
    (SQLite >= 3.26), then drops that table; migration 5 must repair it with
    every row preserved."""
    from memory import memory_db
    db_path = tmp_path / "legacy.db"
    _legacy_v1_db(db_path)
    monkeypatch.setattr(memory_db, "DB_PATH", db_path)
    monkeypatch.setattr(memory_db, "_schema_ready", False)
    conn = memory_db.get_connection()
    sql, rows, fk_violations = _access_log_state(conn)
    conn.close()
    eid = memory_db.resolve_id(1)   # v7 gave the old row a text id; the log follows it
    assert eid == "SIMP-M-T9-001"
    assert "memory_entries_old" not in sql
    assert "REFERENCES memory_entries(id)" in sql
    assert rows == [(1, eid, "read", None, "s1"), (2, eid, "search", "old", "s1")]
    assert fk_violations == []


def test_access_log_repair_is_noop_on_healthy_db(one_file_db):
    conn = one_file_db.get_connection()
    before = _access_log_state(conn)
    one_file_db._migration_5_repair_access_log_fk(conn)
    after = _access_log_state(conn)
    conn.close()
    assert before == after
    assert after[2] == []


# --- supersede / retire / authored_at (SIMP-D2-093, MemPalace adoption B+F) ---

def _raw(mem_db, eid):
    conn = _entry_conn(mem_db, eid)
    row = conn.execute("SELECT * FROM memory_entries WHERE id = ?", (eid,)).fetchone()
    conn.close()
    return dict(row)


def test_migration_4_adds_columns_and_backfills_authored_at(one_file_db):
    conn = one_file_db.get_connection()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(memory_entries)").fetchall()}
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    conn.close()
    assert {"superseded_by", "authored_at"} <= cols
    assert version >= 4
    eid = one_file_db.add_entry("dated by filing", scope="simplex_mind")["entry"]["id"]
    row = _raw(one_file_db, eid)
    assert row["authored_at"] == row["created_at"]


def test_add_entry_accepts_explicit_authored_at(mem_db):
    r = mem_db.add_entry("decided long ago", scope="simplex_mind", authored_at="2026-01-05 00:00:00")
    assert r["success"], r
    assert _raw(mem_db, r["entry"]["id"])["authored_at"] == "2026-01-05 00:00:00"
    bad = mem_db.add_entry("bad date", scope="simplex_mind", authored_at="yesterday")
    assert bad["success"] is False


def test_supersede_closes_old_and_links_new(mem_db):
    old = mem_db.add_entry("X is broken", scope="simplex_mind")["entry"]["id"]
    r = mem_db.supersede_entry(old, content="X was fixed on 2026-09-06", entry_type="fact", scope="simplex_mind")
    assert r["success"], r
    new = r["entry"]["id"]
    assert f"supersedes {old}" in (r["entry"]["context"] or "")
    old_row = _raw(mem_db, old)
    assert old_row["is_active"] == 0
    assert old_row["expires_at"] is not None
    assert old_row["superseded_by"] == new
    listed = {e["id"] for e in mem_db.list_entries(project_scope="*")["entries"]}
    assert new in listed and old not in listed


def test_supersede_refuses_missing_and_already_superseded(mem_db):
    assert mem_db.supersede_entry(9999, content="x", scope="simplex_mind")["success"] is False
    old = mem_db.add_entry("first version", scope="simplex_mind")["entry"]["id"]
    assert mem_db.supersede_entry(old, content="second version", scope="simplex_mind")["success"]
    again = mem_db.supersede_entry(old, content="third version", scope="simplex_mind")
    assert again["success"] is False
    assert "already superseded" in again["error"]
    # nothing was written by the refused call
    assert mem_db.list_entries(project_scope="*")["total"] == 1


def test_supersede_scope_rules(mem_db):
    """Within a scope and across scopes alike (SIMP-D1-180, user ruling 2026-10-31): the new entry in
    its own scope, the old one closed with the superseded_by pointer to it."""
    for old_scope, new_scope in (("alpha", "alpha"), ("alpha", "you"), ("you", "alpha"), ("beta", "alpha")):
        old = mem_db.add_entry(f"{old_scope} rule to replace by {new_scope}", scope=old_scope,
                               context="seen once")["entry"]["id"]
        r = mem_db.supersede_entry(old, content=f"{new_scope} replacement of {old_scope}", scope=new_scope)
        new_id = r["entry"]["id"]
        assert r["success"] and r["superseded"] == old and "retired" not in r
        assert r["message"] == (f"Memory entry created with ID {new_id}, superseding {old}"
                                + ("" if old_scope == new_scope else
                                   f" (scope {old_scope}) by {new_id} (scope {new_scope})"))
        assert r["entry"]["scope"] == new_scope and r["entry"]["context"] == f"supersedes {old}"
        row = _raw(mem_db, old)
        assert (row["is_active"], row["superseded_by"], row["context"]) == (0, new_id, "seen once")
        assert row["expires_at"] is not None
        chain = mem_db.entry_chain(old)
        assert [e["id"] for e in chain["successors"]] == [new_id]
        assert mem_db.restore_entry(old, "check")["success"] is False   # superseded: the successor is the truth


def test_retire_entry_closes_with_reason(mem_db):
    eid = mem_db.add_entry("env-dependent failure", scope="simplex_mind", context="seen once")["entry"]["id"]
    r = mem_db.retire_entry(eid, reason="fixed by SIMP-D2-093")
    assert r["success"], r
    row = _raw(mem_db, eid)
    assert row["is_active"] == 0 and row["expires_at"] is not None
    assert row["context"].startswith("seen once")
    assert "retired 20" in row["context"] and "fixed by SIMP-D2-093" in row["context"]
    assert mem_db.retire_entry(eid, reason="twice")["success"] is False
    assert mem_db.retire_entry(9999, reason="none")["success"] is False


def test_entry_chain_walks_both_directions(mem_db):
    a = mem_db.add_entry("v1", scope="simplex_mind")["entry"]["id"]
    b = mem_db.supersede_entry(a, content="v2", scope="simplex_mind")["entry"]["id"]
    c = mem_db.supersede_entry(b, content="v3", scope="simplex_mind")["entry"]["id"]
    chain = mem_db.entry_chain(b)
    assert chain["success"]
    assert [e["id"] for e in chain["predecessors"]] == [a]
    assert [e["id"] for e in chain["successors"]] == [c]
    assert mem_db.entry_chain(9999)["success"] is False


def test_get_recent_uses_authored_at(mem_db):
    mem_db.add_entry("old decision approved today", scope="simplex_mind", authored_at="2020-01-01 00:00:00")
    mem_db.add_entry("fresh decision", scope="simplex_mind")
    recent = {e["content"] for e in mem_db.get_recent(hours=24, project_scope="*")["entries"]}
    assert recent == {"fresh decision"}


def test_describe_chain_text(one_file_db):
    from memory import memory_read
    a = one_file_db.add_entry("v1 rule", scope="simplex_mind")["entry"]["id"]
    b = one_file_db.supersede_entry(a, content="v2 rule", scope="simplex_mind")["entry"]["id"]
    text = memory_read.describe_entry(b)
    assert text.startswith(f"{b} [") and "v2 rule" in text
    assert f"supersedes {a} (authored" in text and "v1 rule" in text
    assert "not found" in memory_read.describe_entry(9999)
    # F68: the label says what search's state says: superseded, retired or active
    assert ", superseded]\nv1 rule" in memory_read.describe_entry(a) and ", active]\nv2 rule" in text
    assert one_file_db.retire_entry(b, "stale")["success"]
    assert ", retired]\nv2 rule" in memory_read.describe_entry(b)


# --- near-duplicate detection (SIMP-D2-094, MemPalace check_duplicate adopted) ---

PUSH = "the push guard hook denies publishing project branches from the brain repo"


def test_find_similar_entries_reports_coverage_scope_and_snippet(mem_db):
    old = mem_db.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    mem_db.add_entry("user prefers big modal windows", scope="alpha")
    hits = mem_db.find_similar_entries(PUSH + " again")
    assert hits and hits[0]["id"] == old
    assert hits[0]["coverage"] >= 0.85
    assert hits[0]["scope"] == "simplex_mind"
    assert hits[0]["snippet"].startswith("the push guard hook")
    assert mem_db.find_similar_entries("user prefers something else entirely today") == []


def test_find_similar_entries_skips_inactive_and_short_candidates(mem_db):
    old = mem_db.add_entry(PUSH, scope="simplex_mind")["entry"]["id"]
    assert mem_db.retire_entry(old, "gone")["success"]
    assert mem_db.find_similar_entries(PUSH) == []
    mem_db.add_entry("push guard", scope="simplex_mind")
    assert mem_db.find_similar_entries("push guard") == []   # under DUP_MIN_TOKENS


def test_find_similar_entries_needs_six_content_tokens(mem_db):
    """SIMP-D2-098 (round 07 C2): four words that all happen to occur in a
    longer entry scored 100% — too few tokens to mean anything."""
    mem_db.add_entry("checklist 093: decided in July, filed today", scope="simplex_mind")
    assert mem_db.find_similar_entries("checklist 093: decided today") == []          # 4 tokens
    assert mem_db.find_similar_entries("checklist 093: decided filed today ok") == []  # 5 tokens
    mem_db.add_entry(PUSH, scope="simplex_mind")
    assert mem_db.find_similar_entries(PUSH + " again")                                # 11 tokens


def test_find_similar_entries_snippet_ends_on_a_word_boundary(mem_db):
    """SIMP-D2-101 (round 08): the hit was shown as '...from the b' — cut mid-word at 80."""
    mem_db.add_entry(PUSH + " and never lets a project branch reach origin", scope="simplex_mind")
    hit = mem_db.find_similar_entries(PUSH + " again")[0]
    assert len(hit["snippet"]) <= 100
    assert not hit["snippet"].endswith("the b")
    assert hit["snippet"].endswith("…") or hit["snippet"] == PUSH + " and never lets a project branch reach origin"
    assert hit["snippet"].rstrip("…").split(" ")[-1] in (PUSH + " and never lets a project branch reach origin").split(" ")


def test_supersede_without_a_scope_keeps_the_predecessors_scope(mem_db, fake_projects, on_branch):
    """Review fix 2: in an alpha session a `you` rule replaced with no scope given stays a `you` rule
    (before the fix the successor took the session's scope, alpha, and every other scope lost it)."""
    on_branch("alpha-branch")
    old = mem_db.add_entry("the user wants answers as tables", scope="you")["entry"]["id"]
    r = mem_db.supersede_entry(old, content="the user wants answers as short tables")
    assert r["entry"]["scope"] == "you" and r["entry"]["id"].startswith("USER-")
    assert r["message"] == f"Memory entry created with ID {r['entry']['id']}, superseding {old}"


# --- memory tree, migration v6 (SIMP-L3-031): no memory may be lost ---

def _v5_db(db_path):
    """A database at user_version 5 with active, retired and superseded entries
    and access-log rows, built by the shipped migrations 1-5."""
    import sqlite3
    from _common import run_migrations
    from memory import memory_db
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    assert run_migrations(conn, memory_db.MIGRATIONS[:5]) == 5
    conn.executemany(
        "INSERT INTO memory_entries (type, content, content_hash, source, importance, tags, context, scope, "
        "provenance, embedding, embedding_model, authored_at) VALUES (?, ?, ?, 'user', ?, ?, ?, ?, 'agent', ?, ?, ?)",
        [("fact", "active global fact", "h1", 7, '["x"]', None, "global", b"\x00\x01", "m", "2026-01-01 00:00:00"),
         ("decision", "project decision", "h2", 8, '["project:alpha"]', "ctx", "alpha", None, None, None),
         ("fact", "superseded fact", "h3", 5, None, None, "global", None, None, None),
         ("fact", "successor fact", "h4", 5, None, "supersedes #3", "global", None, None, None),
         ("event", "retired event", "h5", 4, None, "retired 2026-02-01: stale", "alpha", None, None, None)])
    conn.execute("UPDATE memory_entries SET is_active = 0, superseded_by = 4, expires_at = '2026-02-01 00:00:00' "
                 "WHERE id = 3")
    conn.execute("UPDATE memory_entries SET is_active = 0, expires_at = '2026-02-01 00:00:00' WHERE id = 5")
    conn.execute("INSERT INTO memory_access_log (memory_id, access_type) VALUES (1, 'read')")
    conn.commit()
    conn.close()


def _entries_snapshot(conn):
    cols = [r[1] for r in conn.execute("PRAGMA table_info(memory_entries)")]
    rows = [tuple(r) for r in conn.execute("SELECT * FROM memory_entries ORDER BY id")]
    return cols, rows


def test_migration_6_keeps_every_entry(tmp_path, monkeypatch):
    import sqlite3
    from memory import memory_db
    db_path = tmp_path / "v5.db"
    _v5_db(db_path)
    conn = sqlite3.connect(db_path)
    before = _entries_snapshot(conn)
    conn.close()
    assert len(before[1]) == 5

    from _common import run_migrations
    conn = sqlite3.connect(db_path)   # migrations 1-6 only: v7 rebuilds memory_entries (test_memory_ids)
    conn.row_factory = sqlite3.Row
    try:
        assert run_migrations(conn, memory_db.MIGRATIONS[:6]) == 6
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6
        after = _entries_snapshot(conn)
        assert after == before   # column list, ids, content_hash and every value per row
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"memory_nodes", "node_keywords", "memory_node_links"} <= tables
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
        assert {"idx_memory_nodes_scope_parent", "idx_node_keywords_term", "idx_memory_node_links_node"} <= indexes
        schema = sorted(tuple(r) for r in conn.execute("SELECT type, name, sql FROM sqlite_master"))
        memory_db._migration_6_memory_tree(conn)   # a second run is a no-op
        assert sorted(tuple(r) for r in conn.execute("SELECT type, name, sql FROM sqlite_master")) == schema
        assert _entries_snapshot(conn) == before
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()


def test_migration_6_is_frozen_literal_sql(one_file_db):
    import inspect
    src = inspect.getsource(one_file_db._migration_6_memory_tree)
    assert "f'''" not in src and 'f"""' not in src and "format(" not in src
    body = src.split('"""')[2]   # the code after the docstring
    for verb in ("ALTER", "UPDATE", "DELETE", "DROP", "INSERT"):   # it only adds tables and indexes
        assert verb not in body, verb
