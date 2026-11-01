"""simplex memory search --include-retired (SIMP-D1-183): replaced, retired
and expired memories drop out of every search by default and are found on
request, each result saying which it is (memory_db.entry_state). Hermetic:
temp memory.db (mem_db), a fake projects.yaml with the project alpha, the
embedding backend stubbed."""
import json
from datetime import datetime, timezone

import pytest

from memory import embed_memory, hybrid_search, memory_tree, semantic_search
from simplex_cli import cli

TEXT = "The quantum widget calibration runs before the nightly bake"
QUERY = "quantum widget calibration"
MODES = [{}, {"keyword_only": True}, {"semantic_only": True}]

# The result keys each mode printed before this change (piece 2), which the
# default must keep exactly.
KEYS = {
    "hybrid": {"id", "type", "content", "score", "bm25_score", "semantic_score", "importance", "scope"},
    "keyword_only": {"id", "type", "content", "score", "bm25_score", "semantic_score", "scope"},
    "semantic_only": {"id", "type", "content", "score", "bm25_score", "semantic_score", "scope"},
}


@pytest.fixture
def aged(mem_db, fake_projects, on_branch, monkeypatch):
    """The same words five times in alpha: current, retired, superseded and
    expired, plus a retired one in beta; every one with the same vector. The
    session in alpha. The successor shares no word and has no vector."""
    on_branch("alpha-branch")
    monkeypatch.setattr(semantic_search, "generate_embedding", lambda text, client=None: {
        "success": True, "embedding": [1.0, 0.0, 0.0], "model": "stub", "usage": {"total_tokens": 0}})

    def add(name, scope="alpha", **kw):
        eid = mem_db.add_entry(f"{TEXT} ({name})", scope=scope, **kw)["entry"]["id"]
        assert mem_db.store_embedding(eid, embed_memory.embedding_to_bytes([1.0, 0.0, 0.0]), model="stub")["success"]
        return eid

    ids = {"active": add("current"), "retired": add("retired"), "superseded": add("superseded"),
           "expired": add("expired", expires_at="2020-01-01 00:00:00"), "beta": add("beta", scope="beta")}
    assert mem_db.retire_entry(ids["retired"], "the bake moved to mornings")["success"]
    assert mem_db.retire_entry(ids["beta"], "beta dropped it")["success"]
    sup = mem_db.supersede_entry(ids["superseded"], content="Ovens now preheat on their own.")
    assert sup["success"]
    ids["successor"] = sup["entry"]["id"]
    return ids


def _by_id(result):
    return {r["id"]: r for r in result["results"]}


@pytest.mark.parametrize("mode", MODES)
def test_inactive_memories_are_found_only_with_the_flag_each_with_its_state(aged, mode):
    default = _by_id(hybrid_search.hybrid_search(QUERY, **mode))
    assert set(default) == {aged["active"]}

    deeper = _by_id(hybrid_search.hybrid_search(QUERY, include_retired=True, **mode))
    assert set(deeper) == {aged[k] for k in ("active", "retired", "superseded", "expired", "beta")}
    states = {k: deeper[aged[k]]["state"] for k in ("active", "retired", "superseded", "expired", "beta")}
    assert states == {"active": "active", "retired": "retired", "superseded": "superseded",
                      "expired": "expired", "beta": "retired"}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    assert deeper[aged["retired"]]["retired_note"] == f"retired {today}: the bake moved to mornings"
    assert deeper[aged["superseded"]]["superseded_by"] == aged["successor"]
    assert "retired_note" not in deeper[aged["superseded"]]
    for k in ("active", "expired"):
        assert "superseded_by" not in deeper[aged[k]] and "retired_note" not in deeper[aged[k]]


@pytest.mark.parametrize("mode", MODES)
def test_the_default_output_is_unchanged_for_a_query_that_matches_inactive_memories(aged, mode):
    result = hybrid_search.hybrid_search(QUERY, **mode)
    method = result["method"]
    assert [r["id"] for r in result["results"]] == [aged["active"]]
    for r in result["results"]:
        assert set(r) == KEYS[method]          # no 'state' key: nothing parsing it changes
    off = hybrid_search.hybrid_search(QUERY, include_retired=False, **mode)
    assert off == result


def test_semantic_search_carries_the_state_only_with_the_flag(aged):
    plain = semantic_search.semantic_search(QUERY)
    assert [r["id"] for r in plain["results"]] == [aged["active"]] and "state" not in plain["results"][0]
    deeper = _by_id(semantic_search.semantic_search(QUERY, include_retired=True))
    assert deeper[aged["superseded"]]["state"] == "superseded"
    assert deeper[aged["superseded"]]["superseded_by"] == aged["successor"]
    assert deeper[aged["expired"]]["state"] == "expired"


def test_scope_weighting_still_applies_with_the_flag(aged):
    weighted = _by_id(hybrid_search.hybrid_search(QUERY, include_retired=True, keyword_only=True))
    top = weighted[aged["retired"]]["score"]
    assert weighted[aged["active"]]["score"] == top
    assert weighted[aged["beta"]]["score"] / top == pytest.approx(memory_tree.ROOT_OTHER, abs=1e-3)
    ranked = [r["id"] for r in hybrid_search.hybrid_search(QUERY, include_retired=True, keyword_only=True)["results"]]
    assert ranked[-1] == aged["beta"]                     # the other project's memory ranks last
    flat = hybrid_search.hybrid_search(QUERY, include_retired=True, keyword_only=True, project_scope="*")
    assert len(flat["results"]) == 5 and len({r["score"] for r in flat["results"]}) == 1


def test_the_predicate_keeps_its_scope_part_without_the_active_test(mem_db, aged):
    assert mem_db.scope_predicate("alpha", include_inactive=True) == ("scope IN (?, ?)", ["alpha", "you"])
    assert mem_db.scope_predicate("*", include_inactive=True) == ("1 = 1", [])
    sql, params = mem_db.scope_predicate("alpha")
    assert sql.startswith("is_active = 1 AND (expires_at IS NULL") and params == ["alpha", "you"]
    seen = {e["id"] for e in hybrid_search.get_all_entries_for_bm25(project_scope="alpha", include_retired=True)}
    assert aged["retired"] in seen and aged["expired"] in seen and aged["beta"] not in seen
    assert {e["id"] for e in hybrid_search.get_all_entries_for_bm25(project_scope="alpha")} == {
        aged["active"], aged["successor"]}


def test_entry_state_order_and_the_retired_note(mem_db):
    past, future = "2020-01-01 00:00:00", "2999-01-01 00:00:00"
    assert mem_db.entry_state({"superseded_by": "X-M-T9-002", "is_active": 0, "expires_at": past}) == "superseded"
    assert mem_db.entry_state({"is_active": 0, "expires_at": past}) == "retired"
    assert mem_db.entry_state({"is_active": 1, "expires_at": past}) == "expired"
    assert mem_db.entry_state({"is_active": 1, "expires_at": future}) == "active"
    assert mem_db.entry_state({"is_active": 1, "expires_at": None}) == "active"
    assert mem_db.retired_note("seen at standup; retired 2026-10-01: wrong; restored 2026-10-02: right") is None
    assert mem_db.retired_note(
        "retired 2026-10-01: a; restored 2026-10-02: b; retired 2026-10-03: c") == "retired 2026-10-03: c"
    assert mem_db.retired_note("seen at standup") is None and mem_db.retired_note(None) is None
    assert mem_db.state_fields({"is_active": 0, "context": None}) == {"state": "retired", "retired_note": None}


def _cli(monkeypatch, capsys, *extra, query=QUERY):
    monkeypatch.setattr("sys.argv", ["hybrid_search.py", "--query", query, "--keyword-only", *extra])
    hybrid_search.main()
    head, _, body = capsys.readouterr().out.partition("\n")
    return head, json.loads(body)


def test_the_cli_flag_and_the_not_current_count(aged, monkeypatch, capsys):
    head, body = _cli(monkeypatch, capsys)
    assert head == "OK Found 1 results using keyword_only search"
    assert "state" not in body["results"][0]
    head, body = _cli(monkeypatch, capsys, "--include-retired")
    assert head == "OK Found 5 results using keyword_only search (4 not current)"
    assert sum(r["state"] != "active" for r in body["results"]) == 4
    head, body = _cli(monkeypatch, capsys, "--include-retired", query="ovens preheat")
    assert head == "OK Found 1 results using keyword_only search"      # M = 0: no count
    assert body["results"][0]["id"] == aged["successor"] and body["results"][0]["state"] == "active"


def test_simplex_memory_search_passes_the_flag_through(aged, capsys):
    assert cli.main(["memory", "search", "--query", QUERY, "--keyword-only", "--include-retired"]) == 0
    head = capsys.readouterr().out.partition("\n")[0]
    assert head == "OK Found 5 results using keyword_only search (4 not current)"
