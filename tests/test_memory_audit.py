"""Memory Audit store, set-importance, and CLI (SIMP-D2-285, Piece 1)."""
import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from memory import hook_state, memory_audit, memory_db, memory_set_importance


def _add(content, scope="simplex_mind", importance=5, entry_type="fact",
         tags=None, context=None, expires_at=None, authored_at=None):
    res = memory_db.add_entry(
        content,
        entry_type=entry_type,
        importance=importance,
        scope=scope,
        tags=tags,
        context=context,
        expires_at=expires_at,
        authored_at=authored_at,
    )
    assert res["success"], res
    return res["entry"]["id"]


@pytest.fixture(params=["combined", "split"])
def mem_layout(request, fake_projects, on_branch, tmp_path, monkeypatch):
    """Run tests identically under both COMBINED and SPLIT layouts."""
    on_branch("develop")
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    if request.param == "combined":
        db_file = tmp_path / "memory.db"
        monkeypatch.setattr(memory_db, "DB_PATH", db_file)
        monkeypatch.setattr(memory_db, "_schema_ready", set())
        assert memory_db.layout() == memory_db.COMBINED
        yield request.param, tmp_path
    else:
        folder = tmp_path / "stores"
        folder.mkdir()
        with memory_db.use_db(folder):
            assert memory_db.layout() == memory_db.SPLIT
            yield request.param, folder


# ── set_importance & simplex memory set-importance ───────────────────────────

def test_set_importance_valid_preserves_content_hash_and_embedding(mem_layout):
    layout_name, _ = mem_layout
    eid = _add("Critical architecture rule", scope="alpha", importance=5, context="initial ctx")

    # Seed an embedding blob directly to verify set_importance preserves it untouched
    conn = memory_db.get_connection("alpha")
    conn.execute(
        "UPDATE memory_entries SET embedding = ?, embedding_model = ? WHERE id = ?",
        (b"\x01\x02\x03\x04", "test-model", eid),
    )
    conn.commit()
    before = dict(conn.execute("SELECT * FROM memory_entries WHERE id = ?", (eid,)).fetchone())
    conn.close()

    res = memory_db.set_importance(eid, 9, reason="pinned during audit")
    assert res["success"] is True
    assert res["old_importance"] == 5
    assert res["importance"] == 9
    assert res["entry"]["importance"] == 9
    assert f"Memory entry {eid} importance updated: 5 -> 9" == res["message"]
    assert "initial ctx; importance 5->9 " in res["entry"]["context"]
    assert res["entry"]["context"].endswith(": pinned during audit")

    conn = memory_db.get_connection("alpha")
    after = dict(conn.execute("SELECT * FROM memory_entries WHERE id = ?", (eid,)).fetchone())
    access = conn.execute(
        "SELECT access_type FROM memory_access_log WHERE memory_id = ? ORDER BY id DESC LIMIT 1",
        (eid,),
    ).fetchone()
    conn.close()

    assert after["content"] == before["content"]
    assert after["content_hash"] == before["content_hash"]
    assert after["embedding"] == b"\x01\x02\x03\x04"
    assert after["embedding_model"] == "test-model"
    assert access[0] == "update"

    # Without reason: context stays unchanged
    res2 = memory_db.set_importance(eid, 1)
    assert res2["success"] is True
    assert res2["old_importance"] == 9
    assert res2["importance"] == 1
    assert res2["entry"]["context"] == after["context"]


@pytest.mark.parametrize("bad_val", [0, 11, -3, True, False, "7", 5.5, None])
def test_set_importance_rejects_invalid_values(mem_layout, bad_val):
    eid = _add("Some entry", scope="simplex_mind", importance=5)
    res = memory_db.set_importance(eid, bad_val)
    assert res["success"] is False
    assert res["error"] == "Importance must be an integer between 1 and 10"


def test_set_importance_rejects_missing_and_inactive(mem_layout):
    res_missing = memory_db.set_importance("SIMP-M-T9-999", 7)
    assert res_missing["success"] is False
    assert "not found" in res_missing["error"]

    eid = _add("Retiring entry", scope="simplex_mind", importance=5)
    ret = memory_db.retire_entry(eid, "no longer holds")
    assert ret["success"] is True
    res_inactive = memory_db.set_importance(eid, 8)
    assert res_inactive["success"] is False
    assert "inactive; restore it before changing importance" in res_inactive["error"]


def test_set_importance_cli(mem_layout, capsys):
    eid = _add("CLI importance test", scope="simplex_mind", importance=4)
    assert memory_set_importance.main([eid, "8", "--reason", "core rule", "--json"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0] == f"OK {eid} importance 4 -> 8: core rule"
    payload = json.loads(lines[-1])
    assert payload["success"] is True and payload["importance"] == 8 and payload["old_importance"] == 4

    # Non-integer
    assert memory_set_importance.main([eid, "abc", "--json"]) == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("ERROR Importance must be an integer between 1 and 10")
    assert json.loads(lines[-1])["success"] is False

    # Out of range
    assert memory_set_importance.main([eid, "11"]) == 1
    assert "ERROR Importance must be an integer between 1 and 10" in capsys.readouterr().out


# ── parse_toggle_command ─────────────────────────────────────────────────────

@pytest.mark.parametrize("prompt,expected", [
    ("memory audit on", (True, "")),
    ("memory audit off", (False, "")),
    ("  memory   audit   on  ", (True, "")),
    ("Memory Audit On", (True, "")),
    ("Memory Audit OFF", (False, "")),
    ("memory audit on: check recall", (True, "check recall")),
    ("memory audit off: stop now", (False, "stop now")),
    ("memory audit on:", (True, "")),
    ("memory audit on: line one\nline two\nline three", (True, "line one\nline two\nline three")),
    ("memory audit on\nfollow-up line", (True, "follow-up line")),
    ("\n\n  memory audit on: after blanks\n", (True, "after blanks")),
    # Rejected cases: ALL CAPS, prose, mid-message
    ("MEMORY AUDIT ON", None),
    ("MEMORY AUDIT OFF", None),
    ("MEMORY AUDIT ON: check recall", None),
    ("memory audit on the tree is broken", None),
    ("memory audit off topic question", None),
    ("memory audit online", None),
    ("hello world\nmemory audit on", None),
    ("", None),
    ("   \n  ", None),
])
def test_parse_toggle_command(prompt, expected):
    assert memory_audit.parse_toggle_command(prompt) == expected


# ── unreviewed_tally & format_footer_line ────────────────────────────────────

def test_unreviewed_tally_zero_and_missing_dbs_never_create_files(tmp_path, on_branch, monkeypatch):
    on_branch("develop")
    missing_mem = tmp_path / "never-created-memory.db"
    missing_hooks = tmp_path / "never-created-hooks.db"
    monkeypatch.setattr(memory_db, "DB_PATH", missing_mem)
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    monkeypatch.setattr(hook_state, "DB_PATH", missing_hooks)

    tally = memory_audit.unreviewed_tally("auto")
    assert tally == {
        "scope": "simplex_mind",
        "scope_active": 0,
        "scope_unreviewed": 0,
        "scope_reviewed": 0,
        "total_active": 0,
        "total_unreviewed": 0,
        "total_reviewed": 0,
    }
    assert memory_audit.format_footer_line(tally) == "memory audit: ON (0/0 simplex_mind, 0/0 total unreviewed)"
    assert memory_audit.format_footer_line(None) == "memory audit: ON (tally unavailable)"
    assert not missing_mem.exists()
    assert not missing_hooks.exists()


def test_unreviewed_tally_active_retired_expired_and_reviewed(mem_layout):
    s1 = _add("Brain active 1", scope="simplex_mind")
    s2 = _add("Brain active 2", scope="simplex_mind")
    s_ret = _add("Brain retired", scope="simplex_mind")
    _add("Brain expired", scope="simplex_mind", expires_at="2000-01-01 00:00:00")
    y1 = _add("You active 1", scope="you")
    a1 = _add("Alpha active 1", scope="alpha")

    assert memory_db.retire_entry(s_ret, "obsolete")["success"]
    assert hook_state.record_audit_review(s1, "keep")
    assert hook_state.record_audit_review(a1, "keep")

    t_brain = memory_audit.unreviewed_tally("auto")
    assert t_brain == {
        "scope": "simplex_mind",
        "scope_active": 2,
        "scope_reviewed": 1,
        "scope_unreviewed": 1,
        "total_active": 4,
        "total_reviewed": 2,
        "total_unreviewed": 2,
    }
    assert memory_audit.format_footer_line(t_brain) == (
        "memory audit: ON (1/2 simplex_mind, 2/4 total unreviewed)"
    )

    t_alpha = memory_audit.unreviewed_tally("alpha")
    assert t_alpha["scope"] == "alpha"
    assert t_alpha["scope_active"] == 1
    assert t_alpha["scope_reviewed"] == 1
    assert t_alpha["scope_unreviewed"] == 0
    assert t_alpha["total_active"] == 4

    # Also mark y1 and s2 reviewed -> 0 unreviewed
    assert hook_state.record_audit_review(y1, "keep")
    assert hook_state.record_audit_review(s2, "keep")
    t_zero = memory_audit.unreviewed_tally("auto")
    assert t_zero["scope_unreviewed"] == 0 and t_zero["total_unreviewed"] == 0


def test_unreviewed_tally_empty_scope_resolves_to_session_scope(mem_layout):
    _add("Brain entry", scope="simplex_mind")
    t_empty = memory_audit.unreviewed_tally("")
    assert t_empty["scope"] == "simplex_mind"
    assert t_empty["scope_active"] == 1
    assert t_empty["scope_unreviewed"] == 1


def test_unreviewed_tally_matches_legacy_old_id(tmp_path, on_branch, monkeypatch):
    on_branch("develop")
    monkeypatch.setattr(memory_db, "DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(memory_db, "_schema_ready", set())
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")

    eid = _add("Legacy entry", scope="simplex_mind")
    conn = memory_db.get_connection("simplex_mind")
    conn.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (eid,))
    conn.commit()
    conn.close()

    assert hook_state.record_audit_review("471", "keep")
    tally = memory_audit.unreviewed_tally("auto")
    assert tally["scope_active"] == 1
    assert tally["scope_reviewed"] == 1
    assert tally["scope_unreviewed"] == 0


# ── next_unreviewed & CLI next ───────────────────────────────────────────────

def _link_node(scope: str, entry_id: str, path: str):
    conn = memory_db.get_connection(scope)
    try:
        conn.execute(
            "INSERT OR IGNORE INTO memory_nodes (path, name, scope, is_active) VALUES (?, ?, ?, 1)",
            (path, path.split("/")[-1], scope),
        )
        nid = conn.execute("SELECT id FROM memory_nodes WHERE path = ?", (path,)).fetchone()[0]
        conn.execute(
            "INSERT OR IGNORE INTO memory_node_links (entry_id, node_id, source) VALUES (?, ?, 'manual')",
            (entry_id, nid),
        )
        conn.commit()
    finally:
        conn.close()


def test_next_unreviewed_scopes_sorts_groups_and_exclusions(mem_layout, capsys):
    e_old = _add("Old brain fact", scope="simplex_mind", importance=3, authored_at="2026-01-01 00:00:00")
    e_mid = _add("Mid brain unsorted", scope="simplex_mind", importance=9, authored_at="2026-06-01 00:00:00")
    e_new = _add("New you preference", scope="you", importance=6, authored_at="2026-12-01 00:00:00")
    e_alpha = _add("Alpha project fact", scope="alpha", importance=10, authored_at="2026-02-01 00:00:00")
    e_rev = _add("Reviewed brain fact", scope="simplex_mind", importance=8, authored_at="2026-03-01 00:00:00")
    e_ret = _add("Retired brain fact", scope="simplex_mind", importance=8, authored_at="2026-04-01 00:00:00")
    _add("Expired brain fact", scope="simplex_mind", expires_at="2000-01-01 00:00:00")

    _link_node("simplex_mind", e_old, "simplex_mind/hooks")
    _link_node("simplex_mind", e_mid, "simplex_mind/unsorted")
    # e_new stays unfiled

    assert hook_state.record_audit_review(e_rev, "keep")
    assert memory_db.retire_entry(e_ret, "done")["success"]

    # Default visible scopes (simplex_mind + you): excludes alpha, reviewed, retired, expired
    res_default = memory_audit.next_unreviewed(limit=10)
    assert [e["id"] for e in res_default["entries"]] == [e_old, e_mid, e_new]
    assert res_default["total_matching_unreviewed"] == 3
    groups_map = {e["id"]: e["groups"] for e in res_default["entries"]}
    assert groups_map[e_old] == ["simplex_mind/hooks"]
    assert groups_map[e_mid] == ["simplex_mind/unsorted"]
    assert groups_map[e_new] == ["unfiled"]

    # --sort newest
    res_newest = memory_audit.next_unreviewed(limit=10, sort="newest")
    assert [e["id"] for e in res_newest["entries"]] == [e_new, e_mid, e_old]

    # --sort importance
    res_imp = memory_audit.next_unreviewed(limit=10, sort="importance")
    assert [e["id"] for e in res_imp["entries"]] == [e_mid, e_new, e_old]

    # --sort unsorted (unfiled + */unsorted come first, then filed)
    res_unsorted = memory_audit.next_unreviewed(limit=10, sort="unsorted")
    assert [e["id"] for e in res_unsorted["entries"]] == [e_mid, e_new, e_old]

    # --scope alpha
    res_alpha = memory_audit.next_unreviewed(limit=10, scope="alpha")
    assert [e["id"] for e in res_alpha["entries"]] == [e_alpha]

    # --all-scopes + limit
    res_all = memory_audit.next_unreviewed(limit=2, all_scopes=True, sort="importance")
    assert [e["id"] for e in res_all["entries"]] == [e_alpha, e_mid]
    assert res_all["count"] == 2 and res_all["total_matching_unreviewed"] == 4

    # CLI next --json & validation
    assert memory_audit.main(["next", "2", "--all-scopes", "--sort", "importance", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [e["id"] for e in payload["entries"]] == [e_alpha, e_mid]

    assert memory_audit.main(["next", "0"]) == 2
    assert "N must be >= 1" in capsys.readouterr().err


# ── CLI on / off / status / tally / review / last ────────────────────────────

def test_cli_toggle_status_tally_and_session_isolation(mem_layout, monkeypatch, capsys):
    _add("Entry one", scope="simplex_mind")
    # Status with no session env var -> clean exit 0
    assert memory_audit.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "session: none (OFF)" in out
    assert "1/1 simplex_mind, 1/1 total unreviewed" in out

    # on without session -> exit 1
    assert memory_audit.main(["on"]) == 1
    assert "ERROR no session" in capsys.readouterr().out

    # Enable for session-A via ANTIGRAVITY_CONVERSATION_ID
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "conv-alpha-123456")
    assert memory_audit.main(["on"]) == 0
    out = capsys.readouterr().out
    assert "OK memory audit ON for session conv-alpha-1" in out
    assert "memory audit: ON (1/1 simplex_mind, 1/1 total unreviewed)" in out

    # Status shows ON for conv-alpha
    assert memory_audit.main(["status", "--json"]) == 0
    st_a = json.loads(capsys.readouterr().out)
    assert st_a["enabled"] is True and st_a["by"] == "cli"

    # New session (after /clear) starts OFF
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "conv-beta-999999")
    assert memory_audit.main(["status", "--json"]) == 0
    st_b = json.loads(capsys.readouterr().out)
    assert st_b["enabled"] is False

    # Turn off session-A explicitly with --session
    assert memory_audit.main(["off", "--session", "conv-alpha-123456"]) == 0
    assert "OK memory audit OFF for session conv-alpha-1" in capsys.readouterr().out
    assert hook_state.is_memory_audit_on("conv-alpha-123456") is False

    # tally --json
    assert memory_audit.main(["tally", "--json"]) == 0
    tally_out = json.loads(capsys.readouterr().out)
    assert tally_out["success"] is True and tally_out["total_unreviewed"] == 1


def test_cli_on_invalid_scope_refuses_without_enabling_session(mem_layout, capsys):
    assert memory_audit.main(["on", "--session", "s1", "--scope", "*"]) == 1
    assert "ERROR" in capsys.readouterr().out
    assert hook_state.is_memory_audit_on("s1") is False


def test_cli_review_atomic_refusal_and_retired_entry(mem_layout, capsys):
    e1 = _add("Active entry", scope="simplex_mind")
    e2 = _add("To be retired", scope="simplex_mind")
    assert memory_db.retire_entry(e2, "old")["success"]

    # Atomic refusal: valid + unknown writes NOTHING
    assert memory_audit.main(["review", e1, "SIMP-M-T9-999", "--action", "keep"]) == 1
    assert "ERROR memory entry not found: SIMP-M-T9-999" in capsys.readouterr().out
    assert hook_state.reviewed_entry_ids() == set()

    # Review works on active AND already-retired entry, even with no session env var
    assert memory_audit.main(["review", e1, e2, "--action", "keep", "--note", "checked", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["success"] is True
    assert payload["reviewed_ids"] == [e1, e2]
    assert payload["session_id"] is None
    assert payload["tally"]["scope_unreviewed"] == 0
    assert hook_state.reviewed_entry_ids() == {e1, e2}


def test_cli_last_hit_zero_recall_and_prefix_resolution(mem_layout, capsys):
    e1 = _add("Recalled entry", scope="simplex_mind")
    assert hook_state.record_audit_review(e1, "keep")

    # Insert two recall_log rows for session sess-abcdef01 (one hit, one zero-recall)
    # and one for sess-abcxyz99 (for ambiguity testing)
    conn = hook_state.get_connection()
    conn.execute(
        "INSERT INTO recall_log (session_id, prompt_excerpt, situation_terms, lit_nodes, injected, scope, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "sess-abcdef01",
            "why did the hook fail?",
            json.dumps([["hook", 1.0, "prompt"]]),
            json.dumps([["simplex_mind/hooks", 0.88]]),
            json.dumps([e1, "SIMP-M-T9-099"]),
            "simplex_mind",
            "2026-12-18 10:00:00",
        ),
    )
    conn.execute(
        "INSERT INTO hook_events (session_id, hook, check_name, outcome, reason, created_at) "
        "VALUES (?, 'memory_recall', 'invocation', 'fired', ?, ?)",
        ("sess-abcdef01", f"{e1} emb b=0.81 | best-rejected: none", "2026-12-18 10:00:01"),
    )
    conn.execute(
        "INSERT INTO recall_log (session_id, prompt_excerpt, situation_terms, lit_nodes, injected, scope, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "sess-abcdef01",
            "check zero recall turn",
            json.dumps([["zero", 1.0, "prompt"]]),
            json.dumps([]),
            json.dumps([]),
            "simplex_mind",
            "2026-12-18 10:05:00",
        ),
    )
    conn.execute(
        "INSERT INTO hook_events (session_id, hook, check_name, outcome, reason, created_at) "
        "VALUES (?, 'memory_recall', 'invocation', 'skipped', ?, ?)",
        ("sess-abcdef01", "no-match (best=0.31 < 0.55)", "2026-12-18 10:05:02"),
    )
    conn.execute(
        "INSERT INTO recall_log (session_id, prompt_excerpt, situation_terms, lit_nodes, injected, scope, created_at) "
        "VALUES (?, ?, '[]', '[]', '[]', 'simplex_mind', '2026-12-18 10:06:00')",
        ("sess-abcxyz99", "other session prompt"),
    )
    conn.commit()
    conn.close()

    # Unique prefix resolves to sess-abcdef01
    assert memory_audit.main(["last", "--session", "sess-abcdef", "--limit", "2", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["session_id"] == "sess-abcdef01"
    assert data["count"] == 2
    newest, older = data["recalls"]
    assert newest["prompt_excerpt"] == "check zero recall turn"
    assert newest["injected"] == []
    assert newest["outcome"] == "skipped"
    assert "no-match" in newest["reason"]

    assert older["prompt_excerpt"] == "why did the hook fail?"
    assert older["outcome"] == "fired"
    assert older["reviewed_map"] == {e1: True, "SIMP-M-T9-099": False}

    # Human-readable output check
    assert memory_audit.main(["last", "--session", "sess-abcdef", "--limit", "2"]) == 0
    txt = capsys.readouterr().out
    assert f"{e1} [reviewed]" in txt
    assert "SIMP-M-T9-099 [unreviewed]" in txt
    assert "no-match" in txt

    # Ambiguous prefix refused with exit 1
    assert memory_audit.main(["last", "--session", "sess-abc"]) == 1
    assert "ambiguous" in capsys.readouterr().out

    # Invalid --limit
    assert memory_audit.main(["last", "--session", "sess-abcdef01", "--limit", "0"]) == 2
    assert "--limit must be >= 1" in capsys.readouterr().err


def test_cli_last_empty_session_fails_instead_of_using_ambient_env(mem_layout, monkeypatch, capsys):
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "sess-ambient-1")
    assert memory_audit.main(["last", "--session", ""]) == 1
    assert "ERROR empty session id" in capsys.readouterr().out


def test_help_exits_0_with_zero_db_access(tmp_path, monkeypatch):
    missing_mem = tmp_path / "help-mem.db"
    missing_hooks = tmp_path / "help-hooks.db"
    monkeypatch.setattr(memory_db, "DB_PATH", missing_mem)
    monkeypatch.setattr(hook_state, "DB_PATH", missing_hooks)

    for argv in (
        ["--help"],
        ["on", "--help"],
        ["off", "--help"],
        ["status", "--help"],
        ["tally", "--help"],
        ["next", "--help"],
        ["review", "--help"],
        ["last", "--help"],
    ):
        with pytest.raises(SystemExit) as exc:
            memory_audit.main(argv)
        assert exc.value.code == 0

    with pytest.raises(SystemExit) as exc:
        memory_set_importance.main(["--help"])
    assert exc.value.code == 0

    assert not missing_mem.exists()
    assert not missing_hooks.exists()


def test_import_weight_guard_no_fastembed_or_memory_tree():
    """Importing memory_audit in script mode (the exact path protocol_gate.py
    uses when invoked as a hook) must NOT pull in fastembed, numpy,
    embed_memory, or memory_tree; and memory_audit.py must not statically
    import any of them."""
    repo_root = Path(__file__).resolve().parents[1]
    mem_dir = repo_root / "src" / "utils" / "agent_skills" / "memory"
    src_path = mem_dir / "memory_audit.py"

    # Static AST guard: memory_audit.py itself imports no heavy modules
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    forbidden = {"fastembed", "numpy", "memory_tree", "embed_memory"}
    found_static = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found_static |= forbidden & set(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found_static |= forbidden & set(node.module.split("."))
            for alias in node.names:
                found_static |= forbidden & {alias.name}
    assert not found_static, f"forbidden static imports in memory_audit.py: {found_static}"

    # Runtime hook-path guard: bare import from memory/ dir loads zero heavy modules
    probe = (
        "import sys; "
        f"sys.path.insert(0, {str(mem_dir)!r}); "
        "import memory_audit; "
        "heavy = [m for m in ('fastembed', 'numpy', 'memory.memory_tree', 'memory_tree', "
        "'memory.embed_memory', 'embed_memory') if m in sys.modules]; "
        "assert not heavy, f'heavy imports loaded: {heavy}'; "
        "print('OK')"
    )
    proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip() == "OK"
