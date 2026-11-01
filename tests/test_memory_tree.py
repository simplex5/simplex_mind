"""Memory tree store (SIMP-L3-031, epic SIMP-L3-028): paths, terms, nodes,
links, keywords, nearest nodes and the `simplex memory tree` CLI. Every test
runs on a temp memory.db with a fake projects.yaml (scopes 'simplex_mind', 'you', 'alpha')
and a stubbed embedding backend — no model is loaded."""
import json

import pytest


@pytest.fixture
def tree(mem_db, fake_projects, monkeypatch):
    from memory import embed_memory, memory_tree
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    memory_tree.db = mem_db
    return memory_tree


def _vector_embedding(monkeypatch):
    """A stub backend: a 3-dim vector of word counts, so cosine is predictable."""
    from memory import embed_memory

    def fake(text, client=None):
        t = text.lower()
        return {"success": True, "model": "stub-model",
                "embedding": [float(t.count("paint")), float(t.count("weld")), 0.1]}
    monkeypatch.setattr(embed_memory, "generate_embedding", fake)


def _rows(db, sql, params=()):
    conn = db.get_connection()
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def _node(db, path):
    rows = _rows(db, "SELECT * FROM memory_nodes WHERE path = ?", (path,))
    return rows[0] if rows else None


def _entry(db, content, scope="alpha"):
    return db.add_entry(content, scope=scope)["entry"]["id"]


# --- terms ------------------------------------------------------------------

@pytest.mark.parametrize("word,term", [
    ("baffles", "baffle"), ("fabricated", "fabricat"), ("fabrication", "fabrication"),
    ("glasses", "glass"), ("boxes", "box"), ("parties", "party"), ("planning", "plann"),
    ("Bracket's", "bracket"), ("glass", "glass"), ("churches", "church"), ("wishes", "wish"),
    ("used", "used"), ("string", "string"), ("welding", "weld"), ("buzzes", "buzz"),
])
def test_normalize_term(word, term):
    from memory import memory_tree
    assert memory_tree.normalize_term(word) == term


def test_terms_of_uses_the_recall_tokenizer_path(tree):
    text = "The baffles were fabricated in the shop's planning ticket 2026 ab needs"
    # stopwords (the, were, in; 'needs' stems to one), BRAIN_NOISE (ticket), digits and short tokens are dropped
    assert tree.terms_of(text) == ["baffle", "fabricat", "shop", "plann"]


# --- paths ------------------------------------------------------------------

def test_valid_paths_parse(tree):
    assert tree.parse_path("alpha/what-is-made/v2") == (["alpha", "what-is-made", "v2"], None)
    assert tree.parse_path("simplex_mind")[1] is None
    assert tree.parse_path("alpha/a/b/c")[1] is None


@pytest.mark.parametrize("path", ["Alpha/x", "alpha/a_b", "alpha//x", "alpha/-a", "alpha/a--b", "alpha/a b", ""])
def test_invalid_slugs_are_refused(tree, path):
    segments, error = tree.parse_path(path)
    assert segments is None and error


def test_unknown_scope_is_refused_naming_the_known_ones(tree):
    _, error = tree.parse_path("beta/x")
    assert "unknown scope 'beta'" in error and "simplex_mind, you, alpha" in error
    assert tree.add_node("beta/x")["success"] is False


def test_depth_four_below_the_root_is_refused(tree):
    for p in ("alpha/a", "alpha/a/b", "alpha/a/b/c"):
        assert tree.add_node(p)["success"], p
    r = tree.add_node("alpha/a/b/c/d")
    assert r["success"] is False and "at most 3" in r["error"]
    assert _node(tree.db, "alpha/a/b/c/d") is None


def test_root_is_created_on_first_use(tree):
    assert _node(tree.db, "alpha") is None
    r = tree.add_node("alpha/fabrication", description="what the shop makes")
    assert r["success"], r
    root = _node(tree.db, "alpha")
    assert (root["scope"], root["parent_path"], root["name"], root["description"]) == ("alpha", None, "alpha", None)
    child = _node(tree.db, "alpha/fabrication")
    assert (child["parent_path"], child["name"], child["scope"]) == ("alpha", "fabrication", "alpha")


def test_missing_parent_is_refused_and_writes_nothing(tree):
    r = tree.add_node("alpha/a/b")
    assert r["success"] is False and "parent node alpha/a does not exist" in r["error"]
    assert _rows(tree.db, "SELECT * FROM memory_nodes") == []


def test_name_defaults_to_the_last_segment(tree):
    tree.add_node("alpha/what-is-made")
    assert _node(tree.db, "alpha/what-is-made")["name"] == "what is made"
    tree.add_node("alpha/paint", name="Paint and finish")
    assert _node(tree.db, "alpha/paint")["name"] == "Paint and finish"


# --- siblings ---------------------------------------------------------------

def test_existing_path_is_refused(tree):
    assert tree.add_node("alpha/paint")["success"]
    r = tree.add_node("alpha/paint")
    assert r["success"] is False and "already exists" in r["error"]


def test_similar_sibling_is_refused_until_allow_similar(tree):
    assert tree.add_node("alpha/fabrication")["success"]
    r = tree.add_node("alpha/fabrications")
    assert r["success"] is False
    assert r["error"] == ('cannot add alpha/fabrications ("fabrications"): too similar to existing sibling '
                          'alpha/fabrication ("fabrication", similarity 0.96); pass --allow-similar to add it anyway')
    assert _node(tree.db, "alpha/fabrications") is None
    assert tree.add_node("alpha/fabrications", allow_similar=True)["success"]


def test_similar_name_is_refused_and_distinct_sibling_is_not(tree):
    assert tree.add_node("alpha/made", name="what is already made")["success"]
    r = tree.add_node("alpha/built", name="what is alredy made")   # a typo of the same name
    assert r["success"] is False and r["similar"] == "alpha/made"
    assert tree.add_node("alpha/paint", name="paint and finish")["success"]
    # the same slug in another parent is not a sibling
    assert tree.add_node("alpha/paint/made")["success"]


def test_threshold_is_the_module_constant(tree, monkeypatch):
    import difflib
    ratio = difflib.SequenceMatcher(None, "paint", "paints").ratio()   # 0.909
    tree.add_node("alpha/paint")
    monkeypatch.setattr(tree, "SIBLING_SIMILARITY", ratio + 0.01)
    assert tree.add_node("alpha/paints")["success"]


# --- embedding --------------------------------------------------------------

def test_unavailable_backend_leaves_the_embedding_null(tree):
    r = tree.add_node("alpha/paint", description="paint booth")
    assert r["embedding"] == "unavailable"
    node = _node(tree.db, "alpha/paint")
    assert node["embedding"] is None and node["embedding_model"] is None


def test_node_embedding_is_stored_with_its_model(tree, monkeypatch):
    _vector_embedding(monkeypatch)
    r = tree.add_node("alpha/paint", description="paint booth")
    assert r["embedding"] == "stub-model"
    node = _node(tree.db, "alpha/paint")
    assert node["embedding_model"] == "stub-model" and len(node["embedding"]) == 3 * 4


# --- move -------------------------------------------------------------------

def test_move_repaths_the_subtree_and_links_follow(tree):
    for p in ("alpha/a", "alpha/a/b", "alpha/x"):
        tree.add_node(p)
    eid = _entry(tree.db, "bracket tolerances for the welded frame")
    assert tree.link(eid, "alpha/a/b")["success"]
    r = tree.move_node("alpha/a", "alpha/x")
    assert r["success"], r
    assert (r["new"], r["repathed"]) == ("alpha/x/a", 2)
    assert _node(tree.db, "alpha/a") is None
    assert _node(tree.db, "alpha/x/a")["parent_path"] == "alpha/x"
    assert _node(tree.db, "alpha/x/a/b")["parent_path"] == "alpha/x/a"
    assert tree.links_of(eid) == ["alpha/x/a/b"]


def test_move_refusals(tree):
    for p in ("alpha/x", "alpha/x/a", "alpha/p", "alpha/p/q", "alpha/s", "alpha/s/t", "simplex_mind/g"):
        assert tree.add_node(p)["success"], p
    cross = tree.move_node("alpha/x", "simplex_mind/g")
    assert cross["success"] is False and "scope alpha" in cross["error"] and "scope simplex_mind" in cross["error"]
    own = tree.move_node("alpha/x", "alpha/x/a")
    assert own["success"] is False and "own subtree" in own["error"]
    deep = tree.move_node("alpha/s", "alpha/p/q")   # alpha/s/t would land 4 levels down
    assert deep["success"] is False and "alpha/s/t" in deep["error"] and "at most 3" in deep["error"]
    root = tree.move_node("alpha", "simplex_mind/g")
    assert root["success"] is False
    assert {n["path"] for n in _rows(tree.db, "SELECT path FROM memory_nodes")} == {
        "alpha", "alpha/x", "alpha/x/a", "alpha/p", "alpha/p/q", "alpha/s", "alpha/s/t", "simplex_mind", "simplex_mind/g"}


# --- merge ------------------------------------------------------------------

def test_merge_moves_links_children_and_miss_keywords(tree):
    for p in ("alpha/src", "alpha/src/kid", "alpha/dst"):
        tree.add_node(p)
    e1 = _entry(tree.db, "anodized bracket tolerances checked twice")
    e2 = _entry(tree.db, "paint booth humidity limit")
    tree.link(e1, "alpha/src")
    tree.link(e2, "alpha/src")
    tree.link(e2, "alpha/dst")
    src_id = _node(tree.db, "alpha/src")["id"]
    conn = tree.db.get_connection()
    conn.execute("INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, 'zebra', 0.9, 'miss')",
                 (src_id,))
    conn.commit()
    conn.close()
    links_before = len(_rows(tree.db, "SELECT * FROM memory_node_links"))
    nodes_before = len(_rows(tree.db, "SELECT * FROM memory_nodes"))

    r = tree.merge_node("alpha/src", "alpha/dst")
    assert r["success"], r
    assert (r["links"], r["children"]) == (1, 1)
    assert "1 link(s), 1 child node(s) moved; alpha/src deactivated" in r["message"]
    assert _node(tree.db, "alpha/src")["is_active"] == 0
    assert _node(tree.db, "alpha/dst/kid")["parent_path"] == "alpha/dst"
    assert tree.links_of(e1) == ["alpha/dst"]
    # nothing deleted: same node rows, same link rows (e2's src link stays on the inactive node)
    assert len(_rows(tree.db, "SELECT * FROM memory_nodes")) == nodes_before
    assert len(_rows(tree.db, "SELECT * FROM memory_node_links")) == links_before
    kws = {k["term"]: k for k in tree.keywords("alpha/dst")["keywords"]}
    assert kws["zebra"]["sources"] == ["miss"] and kws["zebra"]["weight"] == 0.9
    assert "member" in kws["bracket"]["sources"]   # dst rebuilt from e1's content


def test_merge_refusals(tree):
    for p in ("alpha/src", "alpha/src/kid", "simplex_mind/g"):
        tree.add_node(p)
    inside = tree.merge_node("alpha/src", "alpha/src/kid")
    assert inside["success"] is False and "inside" in inside["error"]
    cross = tree.merge_node("alpha/src", "simplex_mind/g")
    assert cross["success"] is False and "scope" in cross["error"]
    assert _node(tree.db, "alpha/src")["is_active"] == 1


def test_merge_checks_depth_for_moved_children(tree):
    for p in ("alpha/src", "alpha/src/kid", "alpha/src/kid/leaf", "alpha/d1", "alpha/d1/d2"):
        tree.add_node(p)
    r = tree.merge_node("alpha/src", "alpha/d1/d2")   # alpha/d1/d2/kid/leaf would be 4 levels down
    assert r["success"] is False and "at most 3" in r["error"]
    assert _node(tree.db, "alpha/src/kid/leaf") is not None


# --- links ------------------------------------------------------------------

def test_link_scope_rule(tree):
    tree.add_node("alpha/fab")
    tree.add_node("simplex_mind/tools")
    project = _entry(tree.db, "alpha entry about brackets", scope="alpha")
    brain = _entry(tree.db, "brain entry about brackets", scope="simplex_mind")
    you = _entry(tree.db, "the user entry about brackets", scope="you")
    tree.add_node("you/habits")
    assert tree.link(project, "alpha/fab")["success"]
    refused = tree.link(project, "simplex_mind/tools")
    assert refused["success"] is False
    assert "scope is alpha" in refused["error"] and "scope simplex_mind" in refused["error"]
    # no scope links anywhere any more (SIMP-D1-180): the old global exception is gone
    for entry, path in ((brain, "alpha/fab"), (you, "alpha/fab"), (you, "simplex_mind/tools")):
        refused = tree.link(entry, path)
        assert refused["success"] is False
        assert refused["error"].endswith("a memory links under its own scope's nodes only")
    assert tree.link(brain, "simplex_mind/tools")["success"]
    assert tree.link(you, "you/habits")["success"]


def test_link_refuses_inactive_and_missing_entries(tree):
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "a retired fact about brackets")
    tree.db.retire_entry(eid, "test")
    r = tree.link(eid, "alpha/fab")
    assert r["success"] is False and "inactive" in r["error"]
    assert tree.link(9999, "alpha/fab")["success"] is False
    assert tree.link(eid, "alpha/nope")["success"] is False


def test_duplicate_link_is_a_noop_success(tree):
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "bracket tolerances")
    assert tree.link(eid, "alpha/fab")["existing"] is False
    again = tree.link(eid, "alpha/fab")
    assert again["success"] is True and again["existing"] is True
    assert len(_rows(tree.db, "SELECT * FROM memory_node_links")) == 1


def test_unlink_last_link_is_allowed(tree):
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "bracket tolerances")
    tree.link(eid, "alpha/fab")
    assert tree.unlink(eid, "alpha/fab")["success"]
    assert tree.links_of(eid) == []
    assert tree.unlink(eid, "alpha/fab")["success"] is False


# --- keywords ---------------------------------------------------------------

def test_rebuild_keeps_miss_and_manual_rows_and_members_come_from_links(tree):
    tree.add_node("alpha/fab", description="welding jigs", name="fabrication shop")
    node_id = _node(tree.db, "alpha/fab")["id"]
    conn = tree.db.get_connection()
    conn.executemany("INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, ?, ?, ?)",
                     [(node_id, "zebra", 0.9, "miss"), (node_id, "yak", 0.5, "manual")])
    conn.commit()
    conn.close()
    _entry(tree.db, "unrelated paint humidity note")   # in the idf pool, not linked
    eid = _entry(tree.db, "anodized bracket tolerances, anodized twice")
    tree.link(eid, "alpha/fab")
    rows = _rows(tree.db, "SELECT term, weight, source FROM node_keywords WHERE node_id = ?", (node_id,))
    by = {(r["term"], r["source"]): r["weight"] for r in rows}
    assert by[("fabrication", "name")] == tree.KW_NAME and by[("shop", "name")] == tree.KW_NAME
    assert by[("weld", "description")] == tree.KW_DESC and by[("jig", "description")] == tree.KW_DESC
    assert by[("anodiz", "member")] == tree.KW_MEMBER_MAX   # tf 2: the most distinctive
    assert 0 < by[("bracket", "member")] < tree.KW_MEMBER_MAX
    assert ("paint", "member") not in by
    assert by[("zebra", "miss")] == 0.9 and by[("yak", "manual")] == 0.5
    tree.unlink(eid, "alpha/fab")
    after = {(r["term"], r["source"]) for r in
             _rows(tree.db, "SELECT term, source FROM node_keywords WHERE node_id = ?", (node_id,))}
    assert not any(src == "member" for _, src in after)
    assert {("zebra", "miss"), ("yak", "manual")} <= after


def test_member_terms_are_capped(tree, monkeypatch):
    monkeypatch.setattr(tree, "MEMBER_TERMS", 3)
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances flange gusset rivet spacing")
    tree.link(eid, "alpha/fab")
    rows = _rows(tree.db, "SELECT term FROM node_keywords WHERE source = 'member'")
    assert len(rows) == 3


def test_keywords_take_max_weight_per_term(tree):
    tree.add_node("alpha/fab", name="bracket")
    node_id = _node(tree.db, "alpha/fab")["id"]
    conn = tree.db.get_connection()
    conn.execute("INSERT INTO node_keywords (node_id, term, weight, source) VALUES (?, 'bracket', 0.3, 'miss')",
                 (node_id,))
    conn.commit()
    conn.close()
    (kw,) = [k for k in tree.keywords("alpha/fab")["keywords"] if k["term"] == "bracket"]
    assert kw["weight"] == 1.0 and kw["sources"] == ["miss", "name"]


# --- reading ----------------------------------------------------------------

def test_nearest_nodes_empty_without_nodes(tree, monkeypatch):
    def boom(text, client=None):
        raise AssertionError("the text must not be embedded when there are no nodes")
    from memory import embed_memory
    monkeypatch.setattr(embed_memory, "generate_embedding", boom)
    assert tree.nearest_nodes("bracket tolerances", "alpha") == []


def test_nearest_nodes_by_keyword_share(tree):
    tree.add_node("alpha/fab", description="bracket tolerances and welding jigs")
    tree.add_node("alpha/jig", description="bracket tolerances for the jig")
    tree.add_node("alpha/paint", description="paint booth humidity")
    near = tree.nearest_nodes("bracket tolerances for the frame jig", "alpha")
    assert near == [("alpha/fab", 0.75), ("alpha/jig", 0.75)]
    assert tree.nearest_nodes("bracket tolerances for the frame", "alpha") == [
        ("alpha/fab", 0.667), ("alpha/jig", 0.667)]


def test_nearest_nodes_of_a_project_memory_leave_out_brain_nodes(tree):
    # a project memory may not link under a simplex_mind node (R8), so none is suggested
    tree.add_node("alpha/fab", description="bracket tolerances")
    tree.add_node("simplex_mind/tools", description="bracket tolerances")
    assert tree.nearest_nodes("bracket tolerances", "alpha") == [("alpha/fab", 1.0)]


def test_nearest_nodes_of_a_brain_memory_stay_in_its_scope_on_a_project_branch(tree, on_branch):
    """The old global memory got the active project's nodes too; simplex_mind and you do not (SIMP-D1-180)."""
    tree.add_node("alpha/fab", description="bracket tolerances")
    tree.add_node("simplex_mind/tools", description="bracket tolerances")
    on_branch("alpha-branch")
    assert tree.nearest_nodes("bracket tolerances", "simplex_mind") == [("simplex_mind/tools", 1.0)]
    assert tree.nearest_nodes("bracket tolerances", "you") == []
    on_branch("develop")
    assert tree.nearest_nodes("bracket tolerances", "simplex_mind") == [("simplex_mind/tools", 1.0)]


def test_nearest_nodes_below_the_floor_are_left_out(tree):
    tree.add_node("alpha/fab", description="bracket clamps")
    tree.add_node("alpha/weld", description="bracket tolerances frame")
    # alpha/fab shares 1 of 3 terms (0.33), below SUGGEST_MIN_SCORE; alpha/weld 2 of 3 (0.67)
    assert tree.SUGGEST_MIN_SCORE == 0.6
    assert tree.nearest_nodes("bracket tolerances jig", "alpha") == [("alpha/weld", 0.667)]
    assert tree.nearest_nodes("bracket humidity booth", "alpha") == []


def test_nearest_nodes_by_cosine_when_embeddings_exist(tree, monkeypatch):
    _vector_embedding(monkeypatch)
    tree.add_node("alpha/paint", description="paint shop")
    tree.add_node("alpha/weld", description="weld shop")
    near = tree.nearest_nodes("weld weld", "alpha")
    assert near[0][0] == "alpha/weld" and near[0][1] > 0.9


def test_get_tree_defaults_to_current_scope_and_you(tree, on_branch):
    on_branch("alpha-branch")
    tree.add_node("alpha/fab")
    tree.add_node("simplex_mind/tools")
    tree.add_node("you/habits")
    result = tree.get_tree()
    assert [r["path"] for r in result["roots"]] == ["alpha", "you"]
    assert result["roots"][0]["children"][0]["path"] == "alpha/fab"
    on_branch("develop")
    assert [r["path"] for r in tree.get_tree()["roots"]] == ["simplex_mind", "you"]


# --- CLI --------------------------------------------------------------------

def _cli(capsys, *argv):
    from memory import memory_tree_cli
    rc = memory_tree_cli.main(list(argv))
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_cli_show_empty_scope(tree, capsys):
    rc, out, _ = _cli(capsys, "show", "alpha")
    assert rc == 0
    assert out.splitlines() == ["(no nodes yet)", "0 node(s), 0 memory link(s)"]


def test_cli_add_link_show_members(tree, capsys):
    rc, out, _ = _cli(capsys, "add", "alpha/what-is-made", "--desc", "brackets and jigs already built")
    assert rc == 0
    assert out.strip() == 'OK node alpha/what-is-made added ("what is made", 5 keywords, embedding unavailable)'
    eid = _entry(tree.db, "The bracket jig for the frame is already welded and painted, see drawing rev C")
    rc, out, _ = _cli(capsys, "link", str(eid), "alpha/what-is-made")
    assert out.strip() == f"OK memory {eid} linked under alpha/what-is-made"
    rc, out, _ = _cli(capsys, "link", str(eid), "alpha/what-is-made")
    assert out.strip() == f"OK memory {eid} already under alpha/what-is-made"
    k = len(tree.keywords("alpha/what-is-made")["keywords"])
    rc, out, _ = _cli(capsys, "show", "alpha", "--members")
    assert out.splitlines() == [
        'alpha  "alpha"  0 memories  1 keywords',
        f'  alpha/what-is-made  "what is made"  1 memories  {k} keywords',
        f"      {eid} [fact, importance 5] The bracket jig for the frame is already welded and painted, see drawi",
        "2 node(s), 1 memory link(s)",
    ]
    rc, out, _ = _cli(capsys, "unlink", str(eid), "alpha/what-is-made")
    assert out.strip() == f"OK memory {eid} unlinked from alpha/what-is-made"


def test_cli_link_and_unlink_take_an_id_from_before_v7(tree, capsys):
    """An old integer id (its #N form too) still names the memory; the output
    shows the stored text id (SIMP-D1-180)."""
    tree.add_node("alpha/what-is-made", description="brackets and jigs already built")
    eid = _entry(tree.db, "The bracket jig for the frame is already welded and painted, see drawing rev C")
    con = tree.db.get_connection()
    con.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (eid,))
    con.commit()
    con.close()
    rc, out, _ = _cli(capsys, "link", "471", "alpha/what-is-made")
    assert rc == 0 and out.strip() == f"OK memory {eid} linked under alpha/what-is-made"
    assert tree.links_of(471) == ["alpha/what-is-made"]
    rc, out, _ = _cli(capsys, "unlink", "#471", "alpha/what-is-made")
    assert rc == 0 and out.strip() == f"OK memory {eid} unlinked from alpha/what-is-made"
    rc, out, _ = _cli(capsys, "link", "472", "alpha/what-is-made")
    assert rc == 1 and out.strip() == "ERROR memory entry 472 not found"


def test_cli_move_merge_keywords(tree, capsys):
    for p in ("alpha/a", "alpha/a/b", "alpha/x", "alpha/y"):
        tree.add_node(p)
    rc, out, _ = _cli(capsys, "move", "alpha/a", "alpha/x")
    assert out.strip() == "OK node alpha/a moved to alpha/x/a (2 node(s) re-pathed)"
    rc, out, _ = _cli(capsys, "merge", "alpha/x", "alpha/y")
    assert out.strip() == ("OK node alpha/x merged into alpha/y (0 link(s), 1 child node(s) moved; "
                           "alpha/x deactivated)")
    tree.add_node("alpha/fab", name="bracket shop", description="bracket jigs")
    rc, out, _ = _cli(capsys, "keywords", "alpha/fab")
    assert out.splitlines() == ["bracket  1.00  description,name", "shop  1.00  name", "jig  0.70  description"]


def test_cli_errors_exit_1(tree, capsys):
    rc, out, _ = _cli(capsys, "add", "beta/x")
    assert rc == 1 and out.startswith("ERROR unknown scope 'beta'")
    rc, out, _ = _cli(capsys, "link", "9999", "alpha/nope")
    assert rc == 1 and out.startswith("ERROR ")
    rc, out, _ = _cli(capsys, "move", "alpha/nope", "alpha", "--json")
    assert rc == 1 and json.loads(out) == {"success": False, "error": "no active node 'alpha/nope'"}


def test_cli_json_gives_the_dict(tree, capsys):
    rc, out, _ = _cli(capsys, "add", "alpha/fab", "--json")
    data = json.loads(out)
    assert rc == 0 and data["success"] and data["node"]["path"] == "alpha/fab"
    rc, out, _ = _cli(capsys, "show", "alpha", "--json")
    data = json.loads(out)
    assert (data["nodes"], data["links"]) == (2, 0)


def test_cli_inactive_nodes_are_not_shown(tree, capsys):
    tree.add_node("alpha/src")
    tree.add_node("alpha/dst")
    tree.merge_node("alpha/src", "alpha/dst")
    rc, out, _ = _cli(capsys, "show", "alpha")
    assert "alpha/src" not in out and out.splitlines()[-1] == "2 node(s), 0 memory link(s)"


def test_cli_without_subcommand_exits_2(tree, capsys):
    rc, _, err = _cli(capsys)
    assert rc == 2 and "subcommand is required" in err


# --- fix round 1 ---

def _member_terms_of(db, path):
    return {r["term"] for r in _rows(
        db, "SELECT k.term FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
            "WHERE n.path = ? AND k.source = 'member'", (path,))}


def test_retire_and_restore_rebuild_the_node_keywords(tree):
    """F1: a retired memory's terms leave its nodes; a restore brings them back."""
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances")
    tree.link(eid, "alpha/fab")
    assert "anodiz" in _member_terms_of(tree.db, "alpha/fab")
    assert tree.db.retire_entry(eid, "stale")["success"]
    assert _member_terms_of(tree.db, "alpha/fab") == set()
    assert tree.db.restore_entry(eid, "still true")["success"]
    assert "anodiz" in _member_terms_of(tree.db, "alpha/fab")


def test_supersede_drops_the_old_entry_terms(tree):
    tree.add_node("alpha/fab")
    old = _entry(tree.db, "anodized bracket tolerances")
    tree.link(old, "alpha/fab")
    r = tree.db.supersede_entry(old, content="painted gusset spacing", scope="alpha")
    assert r["success"], r
    assert _member_terms_of(tree.db, "alpha/fab") == set()   # the successor is not linked by memory_db


def test_content_edit_replaces_the_terms(tree):
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances")
    tree.link(eid, "alpha/fab")
    assert tree.db.update_entry(eid, content="painted gusset spacing")["success"]
    terms = _member_terms_of(tree.db, "alpha/fab")
    assert {"paint", "gusset", "spac"} <= terms and "anodiz" not in terms


def test_rebuild_failure_leaves_retire_result_unchanged(tree, monkeypatch):
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances")
    tree.link(eid, "alpha/fab")

    def boom(entry_id):
        raise RuntimeError("tree broken")
    monkeypatch.setattr(tree, "rebuild_for_entry", boom)
    r = tree.db.retire_entry(eid, "stale")
    assert r["success"] is True and r["message"] == f"Memory entry {eid} retired: stale"
    assert r["entry"]["is_active"] == 0


def test_entry_without_links_is_a_noop(tree):
    eid = _entry(tree.db, "anodized bracket tolerances")
    assert tree.rebuild_for_entry(eid) == {"success": True, "nodes": []}
    assert tree.db.retire_entry(eid, "stale")["success"]


def test_registered_project_name_with_capitals_and_underscores_is_a_scope(tree, fake_projects, monkeypatch):
    """F4: the scope segment is the project name as registered; child segments keep the slug rule."""
    import project_resolver
    with open(fake_projects["yaml"], "a", encoding="utf-8") as f:
        f.write(f"  Proj_Beta_Two:\n    path: {fake_projects['root'] / 'beta'}\n    ref_file: X\n"
                f"    ticket_prefix: BETA\n    branch: beta-branch\n")
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert tree.add_node("Proj_Beta_Two/what-is-made")["success"]
    assert _node(tree.db, "Proj_Beta_Two")["scope"] == "Proj_Beta_Two"
    assert tree.parse_path("Proj_Beta_Two/Bad_Child")[0] is None
    assert tree.parse_path("Proj_Gamma/x")[1].startswith("unknown scope 'Proj_Gamma'")
    eid = _entry(tree.db, "beta entry about brackets", scope="Proj_Beta_Two")
    assert tree.link(eid, "Proj_Beta_Two/what-is-made")["success"]


# --- fix round 2 ---

def test_soft_delete_rebuilds_the_node_keywords(tree):
    """F5: delete_entry's soft path drops the entry's terms like a retire does."""
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances")
    tree.link(eid, "alpha/fab")
    assert tree.db.delete_entry(eid)["success"]
    assert _member_terms_of(tree.db, "alpha/fab") == set()


def test_hard_delete_removes_links_and_keeps_fk_clean(tree):
    """F6: the links go in the entry's own transaction, then the nodes rebuild."""
    tree.add_node("alpha/fab")
    tree.add_node("alpha/paint")
    eid = _entry(tree.db, "anodized bracket tolerances")
    keep = _entry(tree.db, "paint booth humidity")
    for p in ("alpha/fab", "alpha/paint"):
        tree.link(eid, p)
    tree.link(keep, "alpha/paint")
    assert tree.db.delete_entry(eid, soft_delete=False)["success"]
    assert _rows(tree.db, "SELECT entry_id FROM memory_node_links ORDER BY entry_id") == [{"entry_id": keep}]
    assert _member_terms_of(tree.db, "alpha/fab") == set()
    assert "anodiz" not in _member_terms_of(tree.db, "alpha/paint")
    assert "humidity" in _member_terms_of(tree.db, "alpha/paint")
    assert _rows(tree.db, "PRAGMA foreign_key_check") == []


def test_update_is_active_rebuilds(tree):
    """F7: deactivating through update_entry drops the terms; reactivating brings them back."""
    tree.add_node("alpha/fab")
    eid = _entry(tree.db, "anodized bracket tolerances")
    tree.link(eid, "alpha/fab")
    assert tree.db.update_entry(eid, is_active=0)["success"]
    assert _member_terms_of(tree.db, "alpha/fab") == set()
    assert tree.db.update_entry(eid, is_active=1)["success"]
    assert "anodiz" in _member_terms_of(tree.db, "alpha/fab")


def test_scope_change_that_breaks_the_scope_rule_is_refused(tree):
    """F7: an entry may only sit under its own scope's nodes (no global exception since SIMP-D1-180)."""
    tree.add_node("alpha/fab")
    tree.add_node("simplex_mind/tools")
    project = _entry(tree.db, "anodized bracket tolerances", scope="alpha")
    tree.link(project, "alpha/fab")
    r = tree.db.update_entry(project, scope="beta", importance=9)
    assert r["success"] is False and "alpha/fab" in r["error"]
    row = _rows(tree.db, "SELECT scope, importance FROM memory_entries WHERE id = ?", (project,))[0]
    assert row == {"scope": "alpha", "importance": 5}   # nothing changed
    shared = _entry(tree.db, "brain bench clamp jaws", scope="simplex_mind")
    tree.link(shared, "simplex_mind/tools")
    refused = tree.db.update_entry(shared, scope="alpha")
    assert refused["success"] is False and "simplex_mind/tools" in refused["error"]
    for wider in ("you", "global"):   # no widening exception (SIMP-D1-180); 'global' is stored as simplex_mind
        refused = tree.db.update_entry(project, scope=wider)
        assert refused["success"] is False and "alpha/fab" in refused["error"]
    assert tree.db.update_entry(project, scope="alpha")["success"]    # the same scope: its nodes still hold it


def test_scope_change_of_an_unlinked_entry_is_allowed(tree):
    eid = _entry(tree.db, "anodized bracket tolerances", scope="alpha")
    assert tree.db.update_entry(eid, scope="beta")["success"]


# --- automatic filing (SIMP-D1-147) -----------------------------------------

def _links(db, entry_id):
    return _rows(db, "SELECT n.path, l.source FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
                     "WHERE l.entry_id = ? ORDER BY n.path", (entry_id,))


def test_file_auto_links_under_the_best_node_with_source_write(tree):
    tree.add_node("alpha/fab", description="bracket tolerances and welding jigs")
    tree.add_node("alpha/paint", description="paint booth humidity")
    eid = _entry(tree.db, "bracket tolerances for the frame jig")
    assert tree.file_auto(eid, "bracket tolerances for the frame jig", "alpha") == {
        "path": "alpha/fab", "score": 0.75}
    assert _links(tree.db, eid) == [{"path": "alpha/fab", "source": "write"}]


def test_file_auto_below_the_floor_adds_and_reuses_the_unsorted_node(tree):
    tree.add_node("alpha/paint", description="paint booth humidity")
    assert _node(tree.db, "alpha/unsorted") is None
    first = _entry(tree.db, "bracket tolerances for the frame jig")
    assert tree.file_auto(first, "bracket tolerances for the frame jig", "alpha") == {
        "path": "alpha/unsorted", "score": None}
    node = _node(tree.db, "alpha/unsorted")
    assert node["is_active"] == 1 and node["parent_path"] == "alpha"
    assert node["description"] == tree.UNSORTED_DESCRIPTION
    second = _entry(tree.db, "anodized hinge pins")
    assert tree.file_auto(second, "anodized hinge pins", "alpha") == {"path": "alpha/unsorted", "score": None}
    assert _node(tree.db, "alpha/unsorted")["id"] == node["id"]
    assert len(_rows(tree.db, "SELECT id FROM memory_nodes WHERE path = 'alpha/unsorted'")) == 1
    assert _links(tree.db, first) == _links(tree.db, second) == [{"path": "alpha/unsorted", "source": "write"}]


def test_file_auto_on_an_empty_tree_links_nothing(tree):
    eid = _entry(tree.db, "bracket tolerances")
    assert tree.file_auto(eid, "bracket tolerances", "alpha") is None
    conn = tree.db.get_connection()
    try:
        tree._ensure_root(conn, "alpha")    # a scope root alone is not a built tree
        conn.commit()
    finally:
        conn.close()
    assert tree.file_auto(eid, "bracket tolerances", "alpha") is None
    assert _links(tree.db, eid) == []
    assert _node(tree.db, "alpha/unsorted") is None


def test_file_auto_of_a_project_memory_uses_only_its_own_scope(tree):
    # simplex_mind/tools would score 1.0, but an alpha memory may not link under it (R8)
    tree.add_node("simplex_mind/tools", description="bracket tolerances")
    tree.add_node("alpha/paint", description="paint booth humidity")
    eid = _entry(tree.db, "bracket tolerances")
    assert tree.file_auto(eid, "bracket tolerances", "alpha") == {"path": "alpha/unsorted", "score": None}
    assert _links(tree.db, eid) == [{"path": "alpha/unsorted", "source": "write"}]


def test_file_auto_files_a_scope_with_no_node_on_a_built_tree(tree):
    """SIMP-D1-147: built is machine-wide; a project with no node yet (registered
    after the first build) gets its root and <scope>/unsorted."""
    tree.add_node("simplex_mind/tools", description="bracket tolerances")
    assert _node(tree.db, "alpha") is None
    eid = _entry(tree.db, "bracket tolerances")
    assert tree.file_auto(eid, "bracket tolerances", "alpha") == {"path": "alpha/unsorted", "score": None}
    assert _node(tree.db, "alpha")["parent_path"] is None
    assert _node(tree.db, "alpha/unsorted")["description"] == tree.UNSORTED_DESCRIPTION
    assert _links(tree.db, eid) == [{"path": "alpha/unsorted", "source": "write"}]


def test_file_auto_of_an_unregistered_scope_files_nothing_quietly(tree, capsys):
    tree.add_node("simplex_mind/tools", description="bracket tolerances")
    eid = _entry(tree.db, "bracket tolerances", scope="beta")
    assert tree.file_auto(eid, "bracket tolerances", "beta") is None
    assert capsys.readouterr().err == ""
    assert _links(tree.db, eid) == [] and _node(tree.db, "beta") is None


@pytest.mark.parametrize("case", ["missing-entry", "retired-entry", "link-raises", "unsorted-merged"])
def test_file_auto_returns_none_and_never_raises_when_filing_fails(tree, monkeypatch, capsys, case):
    tree.add_node("alpha/fab", description="bracket tolerances")
    eid = _entry(tree.db, "bracket tolerances")
    text = "bracket tolerances"
    if case == "missing-entry":
        eid = 9999
    elif case == "retired-entry":
        tree.db.retire_entry(eid, "stale")
    elif case == "link-raises":
        def boom(*a, **k):
            raise RuntimeError("disk gone")
        monkeypatch.setattr(tree, "link", boom)
    else:
        tree.add_node("alpha/unsorted")
        assert tree.merge_node("alpha/unsorted", "alpha/fab")["success"]
        text = "anodized hinge pins"
    assert tree.file_auto(eid, text, "alpha") is None
    assert f"WARN auto-filing {eid}" in capsys.readouterr().err
    if case != "missing-entry":
        assert _links(tree.db, eid) == []


def test_file_auto_never_links_under_a_scope_root(tree):
    # the root's keyword is the scope name: "alpha" scores 1.0 on root 'alpha', ranked first
    tree.add_node("alpha/paint", description="paint booth humidity")
    first = _entry(tree.db, "alpha alpha")
    assert tree.nearest_nodes("alpha", "alpha")[0] == ("alpha", 1.0)   # nearest_nodes itself unchanged
    assert tree.file_auto(first, "alpha", "alpha") == {"path": "alpha/unsorted", "score": None}
    tree.add_node("alpha/fab", description="alpha brackets")
    assert tree.nearest_nodes("alpha", "alpha")[:2] == [("alpha", 1.0), ("alpha/fab", 1.0)]
    second = _entry(tree.db, "alpha alpha alpha")
    assert tree.file_auto(second, "alpha", "alpha") == {"path": "alpha/fab", "score": 1.0}
    assert _links(tree.db, first) == [{"path": "alpha/unsorted", "source": "write"}]
    assert _links(tree.db, second) == [{"path": "alpha/fab", "source": "write"}]


def test_file_auto_of_a_brain_memory_on_a_project_branch_skips_its_root_and_the_project(tree, on_branch):
    # the old global memory ranked the active project's nodes too; simplex_mind ranks its own (SIMP-D1-180)
    tree.add_node("simplex_mind/tools", description="alpha brain")
    tree.add_node("alpha/fab", description="alpha brain")
    on_branch("alpha-branch")
    eid = _entry(tree.db, "alpha brain notes", scope="simplex_mind")
    tree.link(_entry(tree.db, "alpha brain root member", scope="simplex_mind"), "simplex_mind")
    assert [p for p, _ in tree.nearest_nodes("alpha brain", "simplex_mind")] == ["simplex_mind", "simplex_mind/tools"]
    assert tree.file_auto(eid, "alpha brain", "simplex_mind") == {"path": "simplex_mind/tools", "score": 1.0}
