"""hybrid_search and semantic_search over every scope, ranked current
project > you > other projects (SIMP-D1-180): each result's score is
multiplied by memory_db.scope_weight before ranking; --all-projects ranks
every scope unweighted. Hermetic: temp memory.db (mem_db), a fake
projects.yaml with the project alpha, the embedding backend stubbed."""
import json

import pytest

from memory import embed_memory, hybrid_search, memory_tree, semantic_search

TEXT = "The quantum widget calibration runs before the nightly bake."
QUERY = "quantum widget calibration"


@pytest.fixture
def scoped(mem_db, fake_projects, on_branch, monkeypatch):
    """The same words in alpha, you, beta and simplex_mind, each with the same vector; the
    session in alpha."""
    on_branch("alpha-branch")
    monkeypatch.setattr(semantic_search, "generate_embedding", lambda text, client=None: {
        "success": True, "embedding": [1.0, 0.0, 0.0], "model": "stub", "usage": {"total_tokens": 0}})
    ids = {}
    for scope in ("beta", "simplex_mind", "you", "alpha"):   # the current project's written last
        eid = mem_db.add_entry(f"{TEXT} ({scope})", scope=scope)["entry"]["id"]
        assert mem_db.store_embedding(eid, embed_memory.embedding_to_bytes([1.0, 0.0, 0.0]), model="stub")["success"]
        ids[scope] = eid
    return ids


def _ranked(result):
    return [(r["scope"], r["score"]) for r in result["results"]]


@pytest.mark.parametrize("mode", [{}, {"keyword_only": True}, {"semantic_only": True}])
def test_the_current_projects_hit_ranks_above_an_equal_hit_and_the_others_still_show(scoped, mode):
    ranked = _ranked(hybrid_search.hybrid_search(QUERY, **mode))
    scopes = [scope for scope, _ in ranked]
    assert scopes[:2] == ["alpha", "you"] and set(scopes[2:]) == {"beta", "simplex_mind"}   # both other
    top = ranked[0][1]
    weights = {scope: score / top for scope, score in ranked}
    assert weights["you"] == pytest.approx(memory_tree.ROOT_YOU, abs=1e-3)
    assert weights["beta"] == pytest.approx(memory_tree.ROOT_OTHER, abs=1e-3)
    assert weights["simplex_mind"] == pytest.approx(memory_tree.ROOT_OTHER, abs=1e-3)


def test_all_projects_ranks_every_scope_unweighted(scoped):
    ranked = _ranked(hybrid_search.hybrid_search(QUERY, project_scope="*"))
    assert len(ranked) == 4 and len({score for _, score in ranked}) == 1


def test_a_named_scope_ranks_from_that_scope(scoped):
    ranked = _ranked(hybrid_search.hybrid_search(QUERY, project_scope="simplex_mind", keyword_only=True))
    assert ranked[0][0] == "simplex_mind" and ranked[1][0] == "you"


def test_semantic_search_ranks_by_the_weighted_similarity_and_keeps_the_raw_one(scoped, monkeypatch, capsys):
    result = semantic_search.semantic_search(QUERY)
    rows = [(r["scope"], r["similarity"], r["score"]) for r in result["results"]]
    assert [scope for scope, _, _ in rows][:2] == ["alpha", "you"] and len(rows) == 4
    assert {sim for _, sim, _ in rows} == {1.0}                      # the threshold reads this one
    assert dict((scope, score) for scope, _, score in rows) == {
        "alpha": 1.0, "you": memory_tree.ROOT_YOU, "beta": memory_tree.ROOT_OTHER,
        "simplex_mind": memory_tree.ROOT_OTHER}
    monkeypatch.setattr("sys.argv", ["semantic_search.py", "--query", QUERY, "--all-projects"])
    semantic_search.main()
    body = json.loads(capsys.readouterr().out.partition("\n")[2])
    assert {r["score"] for r in body["results"]} == {1.0}


def test_hybrid_cli_searches_every_scope_by_default(scoped, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["hybrid_search.py", "--query", QUERY, "--keyword-only"])
    hybrid_search.main()
    head, _, body = capsys.readouterr().out.partition("\n")
    assert head == "OK Found 4 results using keyword_only search"
    assert json.loads(body)["results"][0]["id"] == scoped["alpha"]


def test_naming_a_project_in_the_query_lifts_its_hits(scoped, mem_db):
    from memory import memory_tree as tree
    assert tree.add_node("simplex_mind/tools")["success"]   # simplex_mind has a root: it can be named
    ranked = dict(_ranked(hybrid_search.hybrid_search(QUERY + " in simplex mind", keyword_only=True)))
    assert ranked["simplex_mind"] == pytest.approx(ranked["alpha"], rel=0.05)
    assert ranked["alpha"] > ranked["you"] > ranked["beta"]
    sem = {r["scope"]: r["score"] for r in semantic_search.semantic_search(QUERY + " in simplex mind")["results"]}
    assert sem["simplex_mind"] == sem["alpha"] == 1.0 and sem["beta"] == memory_tree.ROOT_OTHER
