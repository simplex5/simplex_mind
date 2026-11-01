"""The addressed memory tree (SIMP-D1-161): `simplex memory tree address --db
COPY` builds a tree whose nodes are the address a memory came from (scope /
subject / ticket) on a copy of memory.db, for the recall benchmark. Rulings
(memory #517): a parent's member terms aggregate its subtree (R1); a ticket is
looked up where its prefix routes and a ticket not found still gets a node
(R2); the path sits under the memory's own scope (R3); a copy that already
holds a tree is refused (R4). Every test runs on a temp memory.db ("live")
and its copy, a fake projects.yaml (scopes 'simplex_mind', 'you', 'alpha'), fixture ticket
DBs and a stubbed embedding backend: no model is loaded."""
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def addr(mem_db, fake_projects, monkeypatch, tmp_path):
    """Fixture ticket DBs (title, subject, epic) for 'alpha' (ALPH) and the
    brain (SIMP), routed by monkeypatching project_resolver; embeddings
    stubbed; backups made to fail the test if anything calls them."""
    import backup_db
    import project_resolver
    from memory import embed_memory, memory_tree, memory_tree_backfill
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    dbs = {"alpha": tmp_path / "alpha-tickets.db", "simplex_mind": tmp_path / "brain-tickets.db"}
    for path in dbs.values():
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, subject TEXT, epic TEXT)")
        conn.commit()
        conn.close()
    monkeypatch.setattr(project_resolver, "get_ticket_db_path", lambda target=None: dbs[target])

    def no_backup(*args, **kwargs):
        raise AssertionError("the addressed build takes no backup")
    monkeypatch.setattr(backup_db, "backup_all", no_backup)
    return {"db": mem_db, "tree": memory_tree, "bf": memory_tree_backfill, "dbs": dbs, "tmp": tmp_path}


def _ticket(addr, project, ticket_id, title, subject=None, epic=None):
    conn = sqlite3.connect(addr["dbs"][project])
    conn.execute("INSERT INTO tickets (id, title, subject, epic) VALUES (?, ?, ?, ?)",
                 (ticket_id, title, subject, epic))
    conn.commit()
    conn.close()


def _mem(addr, content, scope="alpha", tags=None):
    return addr["db"].add_entry(content, entry_type="fact", importance=6, scope=scope, tags=tags)["entry"]["id"]


def _copy(addr, name="copy.db") -> Path:
    import backup_db
    copy = addr["tmp"] / "snap" / name
    backup_db.backup_one(Path(addr["db"].DB_PATH), copy)
    return copy


def _build(addr):
    copy = _copy(addr)
    result = addr["bf"].build_addressed(copy)
    assert result["success"], result
    return copy, result


def _q(path, sql, params=()):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql, params)]
    finally:
        conn.close()


def _nodes(path):
    return {r["path"]: r for r in _q(path, "SELECT path, parent_path, name, description FROM memory_nodes "
                                           "WHERE is_active = 1")}


def _links(path, entry_id):
    return sorted(r["path"] for r in _q(
        path, "SELECT n.path FROM memory_node_links l JOIN memory_nodes n ON n.id = l.node_id "
              "WHERE l.entry_id = ?", (entry_id,)))


def _member_terms(path, node_path):
    return {r["term"] for r in _q(
        path, "SELECT k.term FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
              "WHERE n.path = ? AND k.source = 'member'", (node_path,))}


# --- addresses --------------------------------------------------------------

def test_a_ticket_with_a_subject_sits_under_its_subject(addr):
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls when the mob turns", subject="Mob Combat")
    m = _mem(addr, "the chase stalls at the corner", tags=["ALPH-T9-001"])
    copy, result = _build(addr)
    nodes = _nodes(copy)
    assert _links(copy, m) == ["alpha/mob-combat/alph-t9-001"]
    leaf = nodes["alpha/mob-combat/alph-t9-001"]
    assert (leaf["name"], leaf["description"], leaf["parent_path"]) == (
        "ALPH-T9-001", "Chase stalls when the mob turns", "alpha/mob-combat")
    assert (nodes["alpha/mob-combat"]["name"], nodes["alpha/mob-combat"]["description"]) == ("mob-combat", None)
    assert (result["nodes"], result["ticketed"], result["unsorted"]) == (2, 1, 0)


def test_a_ticket_with_an_epic_only_sits_under_its_epic_and_the_epic_is_one_node(addr):
    _ticket(addr, "alpha", "ALPH-T9-009", "Fabrication epic")
    _ticket(addr, "alpha", "ALPH-T9-002", "Baffle bends", epic="ALPH-T9-009")
    child = _mem(addr, "baffle bends in the press brake", tags=["ALPH-T9-002"])
    epic = _mem(addr, "the fabrication plan in full", tags=["ALPH-T9-009"])
    copy, result = _build(addr)
    nodes = _nodes(copy)
    assert _links(copy, child) == ["alpha/alph-t9-009/alph-t9-002"]
    # The epic ticket's own memory lands on the node its children hang under.
    assert _links(copy, epic) == ["alpha/alph-t9-009"]
    top = nodes["alpha/alph-t9-009"]
    assert (top["name"], top["description"], top["parent_path"]) == ("ALPH-T9-009", "Fabrication epic", "alpha")
    assert nodes["alpha/alph-t9-009/alph-t9-002"]["description"] == "Baffle bends"
    assert result["nodes"] == 2


def test_a_ticket_with_neither_sits_at_level_one(addr):
    _ticket(addr, "alpha", "ALPH-T9-003", "Paint booth airflow")
    m = _mem(addr, "booth airflow reads low", tags=["ALPH-T9-003", "project:alpha"])
    copy, _ = _build(addr)
    assert _links(copy, m) == ["alpha/alph-t9-003"]
    node = _nodes(copy)["alpha/alph-t9-003"]
    assert (node["name"], node["description"], node["parent_path"]) == ("ALPH-T9-003", "Paint booth airflow", "alpha")


def test_a_ticket_not_found_still_gets_a_node_and_is_reported(addr):
    missing = _mem(addr, "a ticket that was never minted", tags=["ALPH-T9-099"])
    unknown = _mem(addr, "a prefix nobody registered", tags=["ZZZ-T9-001"])
    copy, result = _build(addr)
    nodes = _nodes(copy)
    assert _links(copy, missing) == ["alpha/alph-t9-099"]
    assert _links(copy, unknown) == ["alpha/zzz-t9-001"]
    assert (nodes["alpha/alph-t9-099"]["name"], nodes["alpha/alph-t9-099"]["description"]) == ("ALPH-T9-099", None)
    assert result["not_found"] == ["ALPH-T9-099", "ZZZ-T9-001"]


def test_a_memory_with_two_tickets_links_under_both(addr):
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    _ticket(addr, "alpha", "ALPH-T9-003", "Paint booth")
    m = _mem(addr, "the chase and the booth share a timer", tags=["ALPH-T9-001", "ALPH-T9-003", "ALPH-T9-001"])
    copy, result = _build(addr)
    assert _links(copy, m) == ["alpha/alph-t9-003", "alpha/mob-combat/alph-t9-001"]
    sources = {r["source"] for r in _q(copy, "SELECT source FROM memory_node_links WHERE entry_id = ?", (m,))}
    assert sources == {"backfill"}
    assert (result["ticketed"], result["links"]) == (1, 2)


def test_a_memory_with_no_ticket_goes_to_unsorted(addr):
    from memory import memory_tree
    m = _mem(addr, "a stray thought with no ticket", tags=["project:alpha"])
    g = _mem(addr, "a global thought", scope="simplex_mind")
    copy, result = _build(addr)
    assert _links(copy, m) == ["alpha/unsorted"]
    assert _links(copy, g) == ["simplex_mind/unsorted"]
    assert _nodes(copy)["alpha/unsorted"]["description"] == memory_tree.UNSORTED_DESCRIPTION
    assert (result["ticketed"], result["unsorted"]) == (0, 2)
    assert result["scopes"] == {"alpha": {"nodes": 1, "memories": 1, "unsorted": 1},
                                "simplex_mind": {"nodes": 1, "memories": 1, "unsorted": 1}}


def test_ticket_routes_by_its_prefix_and_the_path_by_the_memory_scope(addr):
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    _ticket(addr, "simplex_mind", "SIMP-T9-010", "Tree design", subject="memory-tree")
    g = _mem(addr, "a global note about the chase", scope="simplex_mind", tags=["ALPH-T9-001"])
    a = _mem(addr, "an alpha note about the brain tree", tags=["SIMP-T9-010"])
    copy, result = _build(addr)
    assert _links(copy, g) == ["simplex_mind/mob-combat/alph-t9-001"]
    assert _links(copy, a) == ["alpha/memory-tree/simp-t9-010"]
    assert result["not_found"] == []


def test_a_memory_of_an_unregistered_scope_is_listed_unplaced(addr):
    kept = _mem(addr, "an alpha memory")
    stray = _mem(addr, "a memory of an unregistered scope", scope="beta")
    copy, result = _build(addr)
    assert result["unplaced"] == [{"id": stray, "reason": "scope 'beta' is not a registered scope"}]
    assert _links(copy, kept) == ["alpha/unsorted"]
    assert _links(copy, stray) == []


def test_parents_aggregate_their_subtree_member_terms(addr):
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    _ticket(addr, "alpha", "ALPH-T9-004", "Mob pathing", subject="mob-combat")
    _mem(addr, "zebra quokka chase", tags=["ALPH-T9-001"])
    _mem(addr, "narwhal pathing grid", tags=["ALPH-T9-004"])
    copy, _ = _build(addr)
    parent = _member_terms(copy, "alpha/mob-combat")
    assert {"zebra", "quokka", "narwhal"} <= parent
    assert "narwhal" not in _member_terms(copy, "alpha/mob-combat/alph-t9-001")


def test_a_subject_slugged_unsorted_gets_its_own_node(addr):
    """F2: a ticket subject 'Unsorted' never merges into <scope>/unsorted, the
    node the walk never lights."""
    _ticket(addr, "alpha", "ALPH-T9-005", "Odd subject", subject="Unsorted")
    m = _mem(addr, "a memory of a ticket whose subject is unsorted", tags=["ALPH-T9-005"])
    loose = _mem(addr, "a memory with no ticket")
    copy, result = _build(addr)
    assert _links(copy, m) == ["alpha/unsorted-subject/alph-t9-005"]
    assert _links(copy, loose) == ["alpha/unsorted"]
    assert _nodes(copy)["alpha/unsorted-subject"]["name"] == "unsorted-subject"
    assert (result["ticketed"], result["unsorted"]) == (1, 1)


def test_an_epic_with_its_own_subject_gives_two_nodes_as_built(addr):
    """F3: the epic's own memory sits under the epic's subject; a child with the
    epic and no subject of its own hangs under <scope>/<epic>, a second node
    for the same epic (as built: the child's address reads the epic field, not
    the epic's subject)."""
    _ticket(addr, "alpha", "ALPH-T9-009", "Fabrication epic", subject="Fabrication")
    _ticket(addr, "alpha", "ALPH-T9-002", "Baffle bends", epic="ALPH-T9-009")
    epic = _mem(addr, "the fabrication plan in full", tags=["ALPH-T9-009"])
    child = _mem(addr, "baffle bends in the press brake", tags=["ALPH-T9-002"])
    copy, result = _build(addr)
    nodes = _nodes(copy)
    assert _links(copy, epic) == ["alpha/fabrication/alph-t9-009"]
    assert _links(copy, child) == ["alpha/alph-t9-009/alph-t9-002"]
    assert (nodes["alpha/fabrication/alph-t9-009"]["name"], nodes["alpha/alph-t9-009"]["name"]) == (
        "ALPH-T9-009", "ALPH-T9-009")
    assert nodes["alpha/alph-t9-009"]["description"] == nodes["alpha/fabrication/alph-t9-009"]["description"] == (
        "Fabrication epic")
    assert result["nodes"] == 4      # alpha/fabrication, its epic leaf, alpha/alph-t9-009, the child leaf


@pytest.mark.parametrize("epic_first", [True, False])
def test_the_first_memory_to_name_a_node_sets_its_name_and_description(addr, epic_first):
    """F3: when two tickets would set one node (the epic leaf and a child naming
    its epic in another case), the memory with the lower id, its tags in order,
    sets the name and description; the other's are dropped."""
    _ticket(addr, "alpha", "ALPH-T9-009", "Fabrication epic")
    _ticket(addr, "alpha", "ALPH-T9-002", "Baffle bends", epic="alph-t9-009")   # same slug, other case
    first, second = (("ALPH-T9-009", "the fabrication plan"), ("ALPH-T9-002", "baffle bends"))[::1 if epic_first else -1]
    _mem(addr, first[1], tags=[first[0]])
    _mem(addr, second[1], tags=[second[0]])
    copy, _ = _build(addr)
    node = _nodes(copy)["alpha/alph-t9-009"]
    if epic_first:
        assert (node["name"], node["description"]) == ("ALPH-T9-009", "Fabrication epic")
    else:
        # the child's epic field as written there; that lower-case id finds no ticket, so no description
        assert (node["name"], node["description"]) == ("alph-t9-009", None)
    assert "alpha/alph-t9-009/alph-t9-002" in _nodes(copy)


def test_a_failed_node_add_says_the_copy_is_half_built(addr, monkeypatch):
    """F1: a node add that fails partway leaves a half-built copy; the error says
    so and to start again from a fresh copy, and a re-run on it is refused with
    the same advice."""
    from memory import memory_tree
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    _mem(addr, "the chase stalls", tags=["ALPH-T9-001"])
    real = memory_tree.add_node
    calls = []

    def flaky(path, **kwargs):
        calls.append(path)
        if len(calls) == 2:
            return {"success": False, "error": "disk said no"}
        return real(path, **kwargs)
    monkeypatch.setattr(memory_tree, "add_node", flaky)
    copy = _copy(addr)
    result = addr["bf"].build_addressed(copy)
    assert not result["success"]
    assert result["error"] == (f"node alpha/mob-combat/alph-t9-001: disk said no (stopped after 1 node(s)); {copy} "
                               f"is now half-built and will be refused: start again from a fresh copy of memory.db")
    monkeypatch.setattr(memory_tree, "add_node", real)
    again = addr["bf"].build_addressed(copy)
    assert not again["success"] and again["error"].endswith("start again from a fresh copy of memory.db)")


# --- refusals ---------------------------------------------------------------

def test_refuses_the_live_database(addr):
    live = Path(addr["db"].DB_PATH)
    _mem(addr, "a memory so the file exists")
    result = addr["bf"].build_addressed(live)
    assert not result["success"]
    assert "live memory database" in result["error"]
    assert _q(live, "SELECT COUNT(*) AS n FROM memory_nodes")[0]["n"] == 0


def test_refuses_a_copy_that_already_holds_a_tree(addr):
    _ticket(addr, "alpha", "ALPH-T9-003", "Paint booth")
    _mem(addr, "booth airflow", tags=["ALPH-T9-003"])
    copy, _ = _build(addr)
    before = _q(copy, "SELECT COUNT(*) AS n FROM memory_nodes")[0]["n"]
    again = addr["bf"].build_addressed(copy)
    assert not again["success"]
    assert str(copy) in again["error"] and "start from a copy with no tree" in again["error"]
    assert _q(copy, "SELECT COUNT(*) AS n FROM memory_nodes")[0]["n"] == before


# --- descendants (R1) -------------------------------------------------------

def test_rebuild_keywords_descendants_is_opt_in(addr):
    tree = addr["tree"]
    db = addr["db"]
    m = _mem(addr, "zebra quokka narwhal")
    assert tree.add_node("alpha/parent", description="the parent")["success"]
    assert tree.add_node("alpha/parent/child", description="the child")["success"]
    assert tree.link(m, "alpha/parent/child")["success"]

    def members(path):
        conn = db.get_connection()
        try:
            return {r[0] for r in conn.execute(
                "SELECT k.term FROM node_keywords k JOIN memory_nodes n ON n.id = k.node_id "
                "WHERE n.path = ? AND k.source = 'member'", (path,))}
        finally:
            conn.close()

    conn = db.get_connection()
    parent_id = conn.execute("SELECT id FROM memory_nodes WHERE path = 'alpha/parent'").fetchone()[0]
    conn.close()
    assert tree.rebuild_keywords(parent_id)["success"]           # the default: the node's own links only
    assert members("alpha/parent") == set()
    assert tree.rebuild_keywords(parent_id, descendants=True)["success"]
    assert {"zebra", "quokka", "narwhal"} <= members("alpha/parent")
    assert tree.rebuild_keywords(parent_id, descendants=False)["success"]
    assert members("alpha/parent") == set()


# --- the copy works for the benchmark ----------------------------------------

def test_the_copy_holds_a_tree_recall_can_walk(addr):
    from memory import memory_db, memory_tree, recall_eval
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    m = _mem(addr, "zebra quokka chase stalls", tags=["ALPH-T9-001"])
    copy, _ = _build(addr)
    with memory_db.use_db(copy):
        assert recall_eval.holds_tree()
        walked = memory_tree.walk([["zebra", 1.0, "prompt"], ["quokka", 1.0, "prompt"]], scope="alpha",
                                  roots=[("alpha", 1.0)])
    assert m in walked["memories"]
    assert walked["memories"][m]["node"] == "alpha/mob-combat/alph-t9-001"


# --- CLI --------------------------------------------------------------------

def test_cli_prints_the_summary(addr, capsys):
    from memory import memory_tree_cli
    _ticket(addr, "alpha", "ALPH-T9-001", "Chase stalls", subject="mob-combat")
    _mem(addr, "the chase stalls", tags=["ALPH-T9-001"])
    _mem(addr, "never minted", tags=["ALPH-T9-099"])
    _mem(addr, "no ticket here")
    _mem(addr, "a global thought", scope="simplex_mind")
    copy = _copy(addr)
    assert memory_tree_cli.main(["address", "--db", str(copy)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"OK addressed tree built on {copy}: 5 nodes, 2 memories under a ticket node, 2 under unsorted",
        "  alpha: 4 nodes, 3 memories (1 unsorted)",
        "  simplex_mind: 1 nodes, 1 memories (1 unsorted)",
        "WARN 1 ticket ids not found: ALPH-T9-099",
    ]


def test_cli_refuses_the_live_database_with_exit_1(addr, capsys):
    from memory import memory_tree_cli
    _mem(addr, "a memory so the file exists")
    assert memory_tree_cli.main(["address", "--db", str(addr["db"].DB_PATH)]) == 1
    assert capsys.readouterr().out.startswith("ERROR ")


def test_cli_json_prints_the_result_dict(addr, capsys):
    import json
    from memory import memory_tree_cli
    _ticket(addr, "alpha", "ALPH-T9-003", "Paint booth")
    m = _mem(addr, "booth airflow", tags=["ALPH-T9-003"])
    copy = _copy(addr)
    assert memory_tree_cli.main(["address", "--db", str(copy), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["success"] and result["path"] == str(copy)
    assert (result["nodes"], result["ticketed"], result["unsorted"], result["not_found"]) == (1, 1, 0, [])
    assert _links(copy, m) == ["alpha/alph-t9-003"]
