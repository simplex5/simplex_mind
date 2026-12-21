"""Memory recall over the memory tree (SIMP-L3-033 piece 4a, epic SIMP-L3-028): the
situation (prompt, last turns, tickets in play), the activation walk, the sorted and
unsorted tiers, paths and ticket ids in the injection, recall_log's weighted situation
terms and lit nodes, and the replay. Every test runs on temp memory.db / hooks.db /
conversation_history.db with a fake projects.yaml (scopes 'simplex_mind', 'you', 'alpha') and a
stubbed embedding backend — no model is loaded."""
import contextlib
import dataclasses
import io
import json
import sqlite3
import sys
import time
from types import SimpleNamespace

import pytest

from memory import hook_state, memory_recall, memory_tree

PROMPT = "did you happen to look into this during yesterday's review session together"
BAFFLE_TURN = ("The internal baffle plates are already fabricated; the hole positions, corner angle "
               "mounts and fasteners are fixed by the vendor.")
BAFFLE_MEMORY = "Plates are made, so their mount points can never shift; reshape printed parts around them."
NAV_PROMPT = "why do agents re-snap after enable when the navmesh bake changes the walkable layer"
NAV = "The navmesh bake uses the walkable layer only; agents re-snap after enable."
# The live setting until SIMP-D1-172 (the battery's frozen V4, recall_battery._ROUND4): one term
# capped at 0.5, floors 0.9. Literals, so a later change of the live constants leaves it alone.
OLD_LIVE = memory_tree.RecallConfig(
    w_prompt=1.0, w_turns=(0.6, 0.4, 0.25), w_ticket=0.5, terms_per_source=8,
    root_project=1.0, root_you=0.7, root_other=0.6, name_boost=True, inherit=0.3, trickle=0.05, own_full=0.8,
    term_max=0.5,
    w_meaning=0.5, cos_base=0.6, text_base=0.7, imp_step=0.05, show_floor=0.9, unsorted_gate=0.9,
    max_entries=4, max_chars=4000, max_per_node=2, min_bm25=0.35, strong_bm25=0.6, min_hits=2,
    min_coverage=0.34, strong_coverage=0.4, min_embed_tokens=4, noise_df_share=0.2,
    noise_df_min_pool=20, min_cosine=0.7, min_combined=0.45,
    own_match="capped", text_mode="situation", unsorted_pool="whole", admit_needs_prompt=False,
    node_min_terms=1, min_text=0.0, restore_power=0.0)
# The live setting from SIMP-D1-172 to SIMP-D1-173 (the battery's V3 at floor 0.55): one matched term
# lights a node fully, and a memory under a fully lit node is admitted on its path alone.
V3_AT_055 = dataclasses.replace(OLD_LIVE, term_max=1.0, show_floor=0.55, unsorted_gate=0.55)


@pytest.fixture
def env(tmp_path, monkeypatch, mem_db, fake_projects, on_branch):
    from memory import embed_memory
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    on_branch("alpha-branch")
    tickets_db = fake_projects["proj_dir"] / "database" / "tickets.db"

    def add(content, importance=7, scope="alpha", tags=None, path=None):
        r = mem_db.add_entry(content, importance=importance, scope=scope, tags=tags)
        assert r["success"], r
        eid = r["entry"]["id"]
        if path:
            assert memory_tree.link(eid, path)["success"]
        return eid

    def node(path, description=None, name=None):
        r = memory_tree.add_node(path, description=description, name=name, allow_similar=True)
        assert r["success"], r

    def ticket(ticket_id, title, subject=None, status="open", updated_at="2026-10-15 12:00:00"):
        con = sqlite3.connect(tickets_db)
        con.execute("CREATE TABLE IF NOT EXISTS tickets (id TEXT PRIMARY KEY, title TEXT, subject TEXT, "
                    "status TEXT, created_at TEXT, updated_at TEXT)")
        con.execute("INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)",
                    (ticket_id, title, subject, status, "2026-01-01 00:00:00", updated_at))
        con.commit()
        con.close()

    def run(prompt, session_id="s1", **extra):
        payload = json.dumps({"session_id": session_id, "prompt": prompt, **extra}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = memory_recall.main()
        out = buf.getvalue().strip()
        assert rc == 0
        return json.loads(out) if out else None

    def recall_log():
        con = sqlite3.connect(tmp_path / "hooks.db")
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute("SELECT * FROM recall_log ORDER BY id")]
        finally:
            con.close()

    return SimpleNamespace(add=add, node=node, ticket=ticket, run=run, recall_log=recall_log,
                           mem_db=mem_db, tmp=tmp_path)


def _baffle_tree(env, importance=9, tags=None, name="internal baffles"):
    env.node("alpha/internal-baffles", name=name,
             description="baffle plates already fabricated by the vendor: hole positions, corner angle "
                         "mounts and fasteners fixed")
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    env.node("alpha/wiring", description="wire harness routing and connector pinouts")
    return env.add(BAFFLE_MEMORY, importance=importance, tags=tags, path="alpha/internal-baffles")


def _record(kind, text_or_content, ts, uuid, session="S1", **extra):
    content = text_or_content
    return json.dumps({"type": kind, "uuid": uuid, "parentUuid": None, "sessionId": session,
                       "timestamp": ts, "gitBranch": "alpha-branch",
                       "message": {"role": kind, "content": content}, **extra})


def _transcript(path, *records):
    path.write_text("\n".join(records) + "\n", encoding="utf-8")
    return path


def _ctx(out):
    return out["hookSpecificOutput"]["additionalContext"]


def _shown(out):
    """The ids on the marker line '[memory-recall: ALPH-M-T9-012 topic, ALPH-M-T9-009 topic]', in order."""
    return [part.split()[0] for part in out["systemMessage"][len("[memory-recall: "):-1].split(", ")]


# --- the walk -----------------------------------------------------------------

def test_a_situation_matching_nothing_lights_only_the_inherit_flow_and_shows_no_sorted_memory(env):
    _baffle_tree(env, importance=10)
    env.node("alpha/paint-shop/primer", description="primer coats and sanding grit")
    env.add("Primer needs two coats before the topcoat.", importance=10, path="alpha/paint-shop/primer")
    env.add("The wiring harness uses crimped connectors only.", importance=10, path="alpha/wiring")
    terms = memory_tree.situation("please summarize the quarterly budget spreadsheet totals for finance")
    walked = memory_tree.walk(terms, None, "alpha")
    assert walked["matched"] == {}
    for n in walked["lit"]:
        depth = n["path"].count("/")
        assert n["own"] == 0
        assert n["strength"] == pytest.approx(memory_tree.ROOT_PROJECT * memory_tree.INHERIT ** depth)
    result = memory_recall.decide("please summarize the quarterly budget spreadsheet totals for finance",
                                  memory_recall.candidates(set(), "alpha"), terms, "alpha")
    assert not [r for r in result["rows"] if r["tier"] == "sorted" and r["admitted"]]
    # the bound holds for any memory: an unmatched level-1 node, every prompt word in the memory, importance 10
    assert memory_tree.SHOW_FLOOR > (memory_tree.ROOT_PROJECT * memory_tree.INHERIT * 1.0
                                     * memory_tree.importance_factor(10))


def test_inherit_flow_reaches_an_unmatched_child_but_stays_below_the_show_floor(env):
    _baffle_tree(env)
    env.node("alpha/internal-baffles/storage", description="crate shelving in the warehouse")
    child = env.add("Crates sit on the second shelf.", importance=10, path="alpha/internal-baffles/storage")
    terms = memory_tree.situation(BAFFLE_TURN)
    walked = memory_tree.walk(terms, None, "alpha")
    lit = {n["path"]: n for n in walked["lit"]}
    parent = lit["alpha/internal-baffles"]["strength"]
    assert parent == pytest.approx(1.0)
    assert lit["alpha/internal-baffles/storage"]["own"] == 0
    assert lit["alpha/internal-baffles/storage"]["strength"] == pytest.approx(parent * memory_tree.INHERIT)
    result = memory_recall.decide(BAFFLE_TURN, memory_recall.candidates(set(), "alpha"), terms, "alpha")
    row = next(r for r in result["rows"] if r["entry"]["id"] == child)
    assert row["match"] == "tree" and row["strength"] == pytest.approx(parent * memory_tree.INHERIT)
    assert row["score"] < memory_tree.SHOW_FLOOR and not row["admitted"]


def test_unsorted_nodes_are_never_lit_and_roots_hold_no_sorted_memory(env):
    env.node("alpha/unsorted", description="baffle plates already fabricated hole positions")
    _baffle_tree(env)
    walked = memory_tree.walk(memory_tree.situation(BAFFLE_TURN), None, "alpha")
    assert "alpha/unsorted" not in {n["path"] for n in walked["lit"]}
    assert not memory_tree.is_unsorted("alpha/internal-baffles") and memory_tree.is_unsorted("alpha/unsorted")
    assert not memory_tree.is_unsorted("alpha/internal-baffles/unsorted")


def test_walk_roots_current_then_you_then_every_other_root(env, on_branch):
    """SIMP-D1-180: the current scope at root_project, 'you' at root_you, then every other scope with
    an active root node at root_other, by name; with no project the current scope is simplex_mind."""
    you, other = memory_tree.ROOT_YOU, memory_tree.ROOT_OTHER
    assert (you, other) == (0.7, 0.6)
    assert memory_tree.walk_roots("alpha") == [("alpha", 1.0), ("you", you)]   # no other root yet
    env.node("simplex_mind/tools", description="torque wrench calibration")
    env.node("alpha/fab", description="bracket jigs")
    env.node("you/habits", description="reply format")
    assert memory_tree.walk_roots("alpha") == [("alpha", 1.0), ("you", you), ("simplex_mind", other)]
    for none in (None, "auto", "*", "simplex_mind", "global"):   # 'global' reads as simplex_mind
        assert memory_tree.walk_roots(none) == [("simplex_mind", 1.0), ("you", you), ("alpha", other)], none
    assert memory_tree.walk_roots("you") == [("you", 1.0), ("alpha", other), ("simplex_mind", other)]
    cfg = memory_tree.RecallConfig(root_you=0.5, root_other=0.25)
    assert memory_tree.walk_roots("alpha", cfg) == [("alpha", 1.0), ("you", 0.5), ("simplex_mind", 0.25)]
    walked = memory_tree.walk(memory_tree.situation("nothing in common here at all"), None, "alpha")
    lit = {n["path"]: n["strength"] for n in walked["lit"]}
    assert lit["alpha/fab"] == pytest.approx(memory_tree.INHERIT)
    assert lit["you/habits"] == pytest.approx(you * memory_tree.INHERIT)
    assert lit["simplex_mind/tools"] == pytest.approx(other * memory_tree.INHERIT)


def test_walk_roots_walks_a_named_scope_at_full_strength_while_name_boost_is_on(env):
    """User ruling 2026-10-31: a scope the user names walks beside the current one."""
    env.node("simplex_mind/tools", description="torque wrench calibration")
    env.node("you/habits", description="reply format")
    other = memory_tree.ROOT_OTHER
    assert memory_tree.walk_roots("alpha", named=("simplex_mind",)) == [
        ("alpha", 1.0), ("simplex_mind", 1.0), ("you", memory_tree.ROOT_YOU)]
    assert memory_tree.walk_roots("alpha", named=("alpha", "you")) == [   # current and you: unchanged
        ("alpha", 1.0), ("you", memory_tree.ROOT_YOU), ("simplex_mind", other)]
    off = memory_tree.RecallConfig(name_boost=False)
    assert memory_tree.walk_roots("alpha", off, named=("simplex_mind",)) == [
        ("alpha", 1.0), ("you", memory_tree.ROOT_YOU), ("simplex_mind", other)]


def test_named_scopes_reads_names_and_ticket_ids(env):
    """A scope with a root, named as a whole word in any letter case ('_' and '-' also match a space),
    and the project of a ticket id; never 'you', never a name inside another word."""
    env.node("simplex_mind/tools", description="torque wrench calibration")
    env.node("alpha/fab", description="bracket jigs")
    env.node("you/habits", description="reply format")
    named = memory_tree.named_scopes
    assert named(["what did Alpha decide about the jigs"]) == ("alpha",)
    assert named(["the alphabet soup", "an alpha_numeric id"]) == ()            # inside another word
    assert named(["how does simplex mind file it"]) == ("simplex_mind",)
    assert named(["", "turn two mentions Simplex-Mind"]) == ("simplex_mind",)    # a turn counts too
    assert named(["can you look at ALPH-T9-001 please"]) == ("alpha",)          # through the ticket prefix
    assert named(["SIMP-T9-004 and ZZZ-T9-001"]) == ("simplex_mind",)            # unregistered prefix: none
    assert named(["you and you again, alpha"]) == ("alpha",)                     # 'you' is never named
    assert named([]) == () and named(["   "]) == ()


def test_a_name_shorter_than_four_characters_is_named_only_through_its_ticket_ids(env, monkeypatch):
    """Review fix 3: 'r1' is ordinary text ("ruling R1"); RONE-T9-001 still names it."""
    import project_resolver
    yml = project_resolver._PROJECTS_YAML
    yml.write_text(yml.read_text(encoding="utf-8") + "  r1:\n    path: /tmp/r1\n    ticket_prefix: RONE\n",
                   encoding="utf-8")
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    env.node("r1/notes", description="r one notes")
    env.node("alpha/fab", description="bracket jigs")
    assert memory_tree.named_scopes(["per ruling R1 and r1 again, see alpha"]) == ("alpha",)
    assert memory_tree.named_scopes(["see RONE-T9-001"]) == ("r1",)
    assert memory_tree.NAME_MIN_CHARS == 4 and memory_tree._nameable("deal") and not memory_tree._nameable("r_1")


def test_a_setting_that_still_says_root_global_sets_root_you():
    old = memory_tree.RecallConfig(root_global=0.6)
    assert (old.root_you, old.root_other) == (0.6, memory_tree.ROOT_OTHER)
    assert dataclasses.replace(old, root_other=0.3).root_you == 0.6
    assert "root_global" not in {f.name for f in dataclasses.fields(memory_tree.RecallConfig)}


# --- the hook: sorted tier, situation, rendering --------------------------------

def test_a_memory_reached_only_through_the_turns_is_shown(env):
    eid = _baffle_tree(env, tags=["ALPH-T9-067", "project:alpha", "ALPH-T9-070"])
    assert not set(memory_tree.terms_of(PROMPT)) & set(memory_tree.terms_of(BAFFLE_MEMORY))
    assert env.run(PROMPT, "no-transcript") is None           # the prompt alone shares nothing with it
    path = _transcript(env.tmp / "t.jsonl",
                       _record("user", "what about the baffles", "2026-10-15T18:00:00Z", "u1"),
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    out = env.run(PROMPT, "with-transcript", transcript_path=str(path))
    assert out["systemMessage"] == f"[memory-recall: {eid} internal baffles]"   # id + topic (SIMP-D1-175)
    ctx = _ctx(out)
    assert ctx.startswith(memory_recall.PREAMBLE) and "where it sits in the memory tree" in ctx
    assert (f"{eid} [fact, importance 9, scope alpha, recorded " in ctx
            and "\npath: alpha > internal baffles  (ALPH-T9-067, ALPH-T9-070)\n" + BAFFLE_MEMORY in ctx)
    reasons = [r for (r,) in sqlite3.connect(env.tmp / "hooks.db").execute(
        "SELECT reason FROM hook_events WHERE hook = 'memory_recall' AND outcome = 'fired'")]
    assert reasons[0].startswith(f"{eid} tree s=") and "@alpha/internal-baffles tier=sorted" in reasons[0]


def test_recall_log_stores_weighted_situation_terms_and_lit_nodes(env):
    _baffle_tree(env)
    path = _transcript(env.tmp / "t.jsonl",
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    env.run(PROMPT, "log", transcript_path=str(path))
    row = env.recall_log()[0]
    terms = json.loads(row["situation_terms"])
    assert ["review", 1.0, "prompt"] in terms and ["corner", 0.6, "turn1"] in terms
    assert len([t for t in terms if t[2] == "turn1"]) == memory_tree.TERMS_PER_SOURCE   # R22: 13 found, 8 kept
    lit = json.loads(row["lit_nodes"])
    assert lit[0] == ["alpha/internal-baffles", 1.0]
    assert all(isinstance(p, str) and isinstance(s, float) for p, s in lit) and len(lit) <= 10


def test_a_ticket_touched_this_session_is_in_play(env):
    eid = _baffle_tree(env)
    env.ticket("ALPH-T9-001", BAFFLE_TURN, subject="internal-baffles", status="in_progress",
               updated_at="2026-10-15 12:00:00")
    assert env.run(PROMPT, "touched") is None                 # no ticket gate stamp: nothing in play
    hook_state.set_state("ticket_gate", "touched2", {"session_start": "2026-10-15 11:00:00"})
    out = env.run(PROMPT, "touched2")
    assert out["systemMessage"] == f"[memory-recall: {eid} internal baffles]"
    terms = json.loads(env.recall_log()[-1]["situation_terms"])
    assert ["baffle", 0.5, "ticket:ALPH-T9-001"] in terms


def test_a_ticket_named_in_the_prompt_is_in_play(env):
    eid = _baffle_tree(env)
    env.ticket("ALPH-T9-002", BAFFLE_TURN, subject="internal-baffles")
    out = env.run(PROMPT + " under ALPH-T9-002", "named")
    assert out["systemMessage"] == f"[memory-recall: {eid} internal baffles]"
    assert memory_tree.ticket_ids_in("see **ALPH-T9-002:** and SIMP-L3-033/piece, not UTF-8") == [
        "ALPH-T9-002", "SIMP-L3-033"]
    assert memory_tree.ticket_facts(["ALPH-T9-002", "ALPH-T9-404", "NOPE-X1-001"]) == [
        {"id": "ALPH-T9-002", "title": BAFFLE_TURN, "subject": "internal-baffles"}]


# --- the unsorted tier --------------------------------------------------------

@pytest.mark.parametrize("filed", [True, False], ids=["unsorted-node", "unfiled"])
def test_the_unsorted_tier_opens_only_when_no_sorted_memory_matches_strongly(env, filed):
    env.node("alpha/unsorted", description="Memories not yet sorted into a context.")
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    nav = env.add(NAV, path="alpha/unsorted" if filed else None)
    out = env.run(NAV_PROMPT, "open")
    assert out["systemMessage"] == f"[memory-recall: {nav} {'unsorted' if filed else 'unfiled'}]"
    label = "alpha > unsorted" if filed else "unfiled"
    assert f"\npath: {label}\n{NAV}" in _ctx(out)

    env.node("alpha/navigation", description="navmesh bake walkable layer agent snap enable")
    strong = env.add("Navigation: agents snap to the navmesh after the bake.", importance=8,
                     path="alpha/navigation")
    out = env.run(NAV_PROMPT, "closed")
    assert out["systemMessage"] == f"[memory-recall: {strong} navigation]"
    result = memory_recall.replay(NAV_PROMPT, scope="alpha")
    assert result["best_sorted"] >= memory_tree.UNSORTED_GATE and not result["unsorted_open"]
    row = next(r for r in result["rows"] if r["entry"]["id"] == nav)
    assert row["tier"] == "unsorted" and row["match"] == "gated" and not row["admitted"]


def test_sorted_memories_are_not_in_the_flat_match(env, monkeypatch):
    """R18: the unsorted tier takes only unsorted and unfiled rows; R25: the flat match
    is scored over the whole pool, the population its floors were calibrated on."""
    env.node("alpha/unsorted", description="Memories not yet sorted into a context.")
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    sorted_id = env.add("Primer dries in two hours in the paint booth.", path="alpha/paint-shop")
    unsorted_id = env.add(NAV, path="alpha/unsorted")
    unfiled_id = env.add("The walkable layer is baked nightly.")
    seen, cfgs = [], []
    real = memory_recall.analyse
    monkeypatch.setattr(memory_recall, "analyse",
                        lambda prompt, entries, embed=None, **kw: seen.append([e["id"] for e in entries])
                        or cfgs.append(kw.get("cfg")) or real(prompt, entries, embed, **kw))
    result = memory_recall.replay(NAV_PROMPT, scope="alpha")
    assert seen == [[sorted_id, unsorted_id, unfiled_id]]
    assert cfgs == [memory_tree.LIVE]   # decide hands its resolved config to the flat match, also by default
    row = next(r for r in result["rows"] if r["entry"]["id"] == sorted_id)
    assert row["tier"] == "sorted" and row["bm25"] == 0.0


def test_sorted_entries_are_capped_per_node_then_at_max_entries(env):
    """Memory #226: at most MAX_PER_NODE memories per node, then MAX_ENTRIES in all."""
    _baffle_tree(env)
    description = ("baffle plates already fabricated by the vendor: hole positions, corner angle "
                   "mounts and fasteners fixed")
    env.node("alpha/baffle-mounts", description=description)
    env.node("alpha/baffle-holes", description=description)
    by_node = {path: [env.add(f"Note {i} on {path}: {BAFFLE_TURN}", importance=10, path=path) for i in range(3)]
               for path in ("alpha/internal-baffles", "alpha/baffle-mounts", "alpha/baffle-holes")}
    path = _transcript(env.tmp / "t.jsonl",
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    out = env.run(PROMPT, "cap", transcript_path=str(path))
    shown = _shown(out)
    assert memory_recall.MAX_PER_NODE == 2 and len(shown) == memory_recall.MAX_ENTRIES
    for ids in by_node.values():
        assert len(set(shown) & set(ids)) <= memory_recall.MAX_PER_NODE
    result = memory_recall.replay(PROMPT, scope="alpha")      # prompt alone: nothing lit, nothing capped
    assert not any(r.get("capped") for r in result["rows"])


def test_one_node_alone_gives_at_most_max_per_node(env):
    _baffle_tree(env)
    ids = [env.add(f"Baffle note {i}: {BAFFLE_TURN}", importance=10, path="alpha/internal-baffles")
           for i in range(6)]
    path = _transcript(env.tmp / "t.jsonl",
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    out = env.run(PROMPT, "node", transcript_path=str(path))
    shown = _shown(out)
    assert len(shown) == memory_recall.MAX_PER_NODE and set(shown) <= set(ids)


# --- the marker line (SIMP-D1-175) ----------------------------------------------

def test_the_marker_names_two_sorted_memories_by_their_node_in_the_order_injected(env):
    _baffle_tree(env)
    ids = [env.add(f"Baffle note {i}: {BAFFLE_TURN}", importance=10, path="alpha/internal-baffles")
           for i in range(2)]
    path = _transcript(env.tmp / "t.jsonl",
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    out = env.run(PROMPT, "two", transcript_path=str(path))
    ctx = _ctx(out)
    shown = sorted((i for i in ids if f"{i} [" in ctx), key=lambda i: ctx.index(f"{i} ["))
    assert len(shown) == 2
    assert out["systemMessage"] == f"[memory-recall: {shown[0]} internal baffles, {shown[1]} internal baffles]"
    assert ctx.count("\npath: alpha > internal baffles\n") == 2   # the line and the injection agree


def test_the_marker_cuts_a_topic_over_40_characters(env):
    long_name = "internal baffles of the starboard hull, bulkhead row four"   # added words: none in the turn
    assert len(long_name) > memory_recall.MARKER_TOPIC_CHARS == 40
    eid = _baffle_tree(env, name=long_name)
    path = _transcript(env.tmp / "t.jsonl",
                       _record("assistant", [{"type": "text", "text": BAFFLE_TURN}], "2026-10-15T18:00:05Z", "a1"))
    out = env.run(PROMPT, "long", transcript_path=str(path))
    assert out["systemMessage"] == f"[memory-recall: {eid} {long_name[:39]}…]"
    assert f"\npath: alpha > {long_name}\n" in _ctx(out)          # the injection keeps the whole name


def test_marker_takes_the_last_segment_of_the_label_and_keeps_unfiled():
    def row(eid, label):
        return {"entry": {"id": eid}, "label": label}
    forty, forty_one = "a" * 40, "b" * 41
    assert memory_recall._marker([row(530, "global > memory tree"), row(88, "unfiled"),
                                  row(7, "alpha > unsorted"), row(3, "alpha > cad > internal baffles")]) == (
        "[memory-recall: 530 memory tree, 88 unfiled, 7 unsorted, 3 internal baffles]")
    assert memory_recall._marker([row(1, f"global > {forty}"), row(2, f"global > {forty_one}")]) == (
        f"[memory-recall: 1 {forty}, 2 {'b' * 39}…]")


def test_the_path_leads_a_strongly_lit_node_with_weak_words_beats_a_weak_node_with_strong_words(env):
    """Memory #226: the path's strength leads, the memory's own words only adjust it (weak words:
    above MIN_TEXT, SIMP-D1-173, far below the strong ones)."""
    _baffle_tree(env)
    weak_words = env.add("Plates are made; reshape parts around the corner mounts.", importance=7,
                         path="alpha/internal-baffles")
    env.node("alpha/paint-shop/primer", description="primer coats and sanding grit")
    strong_words = env.add(BAFFLE_TURN, importance=7, path="alpha/paint-shop/primer")   # under a weakly lit parent
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    rows = {r["entry"]["id"]: r for r in memory_recall.decide(
        PROMPT, memory_recall.candidates(set(), "alpha"), terms, "alpha")["rows"]}
    assert rows[weak_words]["strength"] > rows[strong_words]["strength"]
    assert rows[strong_words]["text"] > rows[weak_words]["text"] >= memory_tree.MIN_TEXT
    assert rows[weak_words]["score"] > rows[strong_words]["score"]


# --- turns and the replay situation ---------------------------------------------

def _rich_transcript(env, session="S1"):
    return _transcript(
        env.tmp / f"{session}.jsonl",
        _record("user", "earlier the walkable layer of the navmesh came up", "2026-10-15T18:00:00Z", "u1",
                session=session),
        _record("assistant", [{"type": "text", "text": "I checked the plates."},
                              {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}],
                "2026-10-15T18:00:01Z", "a1", session=session),
        _record("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "toolresultword output"}],
                "2026-10-15T18:00:02Z", "u2", session=session),
        _record("assistant", [{"type": "text", "text": "sidechainword from a subagent"}],
                "2026-10-15T18:00:03Z", "a2", session=session, isSidechain=True),
        _record("user", "<local-command-stdout>harnessword</local-command-stdout>", "2026-10-15T18:00:04Z",
                "u3", session=session),
        _record("user", "<task-notification>\n<task-id>x</task-id>\n<summary>notificationword</summary>",
                "2026-10-15T18:00:05Z", "u4", session=session),
        _record("assistant", [{"type": "text", "text": "Corner angle mounts are fixed, see ALPH-T9-001."}],
                "2026-10-15T18:00:06Z", "a3", session=session),
        _record("user", PROMPT, "2026-10-15T18:00:07Z", "u5", session=session),
        _record("assistant", [{"type": "text", "text": "laterword after the prompt"}],
                "2026-10-15T18:00:09Z", "a4", session=session),
    )


def test_tool_results_sidechain_harness_rows_and_the_prompt_itself_are_not_turns(env):
    path = _rich_transcript(env)
    turns = memory_tree.transcript_turns_before(path, "2026-10-15 18:00:08", PROMPT)
    assert turns == ["Corner angle mounts are fixed, see ALPH-T9-001.", "I checked the plates.",
                     "earlier the walkable layer of the navmesh came up"]
    live = memory_tree.live_turns(path, "a new prompt")
    assert live[0] == "laterword after the prompt" and live[1] == PROMPT


def test_the_situation_from_the_transcript_and_from_conversation_history_is_the_same(env):
    env.ticket("ALPH-T9-001", "Corner angle bend radius", subject="corner-angles")
    path = _rich_transcript(env, session="sess-parity")
    ingest, cdb = memory_tree._conversation_modules()
    con = cdb.get_connection()
    ingest.ingest_file(con, str(path))
    con.commit()
    con.close()
    created_at = "2026-10-15 18:00:08"   # the prompt's record is 18:00:07.000Z, the hook logged a second later
    from_file = memory_recall.replay_situation(PROMPT, "sess-parity", created_at, str(path))
    from_history = memory_recall.replay_situation(PROMPT, "sess-parity", created_at, None)
    assert from_file[1] == "transcript" and from_history[1] == "history"
    assert from_file[0] == from_history[0]
    terms = {t[0]: (t[1], t[2]) for t in from_file[0]}
    assert terms["corner"] == (0.6, "turn1") and terms["plate"] == (0.4, "turn2")
    assert terms["walkable"] == (0.25, "turn3") and terms["bend"] == (0.5, "ticket:ALPH-T9-001")
    for word in ("toolresultword", "sidechainword", "harnessword", "notificationword", "laterword"):
        assert word not in terms


def test_replay_falls_back_to_stored_weighted_terms_then_the_prompt_alone(env):
    stored = [["baffle", 0.6, "turn1"], ["review", 1.0, "prompt"]]
    assert memory_recall.replay_situation(PROMPT, "gone", "2026-10-15 18:00:00", "/no/such.jsonl",
                                          stored) == (stored, "stored")
    terms, source = memory_recall.replay_situation(PROMPT, "gone", "2026-10-15 18:00:00", None,
                                                   ["review", "session"])   # the old plain-string form
    assert source == memory_recall.SITUATION_PROMPT_ONLY
    assert terms == memory_tree.situation(PROMPT)


def _eval(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", "--eval"])
    assert memory_recall.main() == 0
    return capsys.readouterr().out.splitlines()


def test_eval_replays_old_plain_rows_and_stored_weighted_rows(env, monkeypatch, capsys):
    from memory import recall_miss
    eid = _baffle_tree(env)
    old = hook_state.log_recall("old", PROMPT, None, ["review", "session"], [], "alpha")
    new = hook_state.log_recall("new", PROMPT, None, memory_tree.situation(PROMPT, [BAFFLE_TURN]), [], "alpha")
    recall_miss.record_miss(eid, "old", old, "manual")
    recall_miss.record_miss(eid, "new", new, "manual")
    lines = _eval(monkeypatch, capsys)
    assert lines[0] == "MISSES: 2 case(s) — 1 hit, 1 miss, 0 skipped"
    assert lines[1].startswith(f"  MISS  memory {eid}  prompt {old}  ")
    assert "(sorted, alpha > internal baffles; rank 1, " in lines[1] and "; below SHOW_FLOOR" in lines[1]
    assert lines[1].endswith("[situation: prompt only]")
    assert lines[2].startswith(f"  HIT   memory {eid}  prompt {new}  ")
    assert lines[2].endswith("(sorted, alpha > internal baffles)")


def test_eval_counts_lost_admits(env, monkeypatch, capsys):
    other = env.add("Blender MCP PyPI name collision installs the wrong project.")
    row = hook_state.log_recall("lost", "please summarize the quarterly budget spreadsheet totals", None, [],
                                [other], "alpha")
    lines = _eval(monkeypatch, capsys)
    assert lines[1] == ("NOISE: 1 recent prompt(s) replayed — 0 admitted now, 1 logged then, 0 new admit(s), "
                        "1 lost admit(s)")
    assert lines[2] == f'  -{other} at prompt {row}: "please summarize the quarterly budget spreadsheet totals"' \
                       "  [situation: prompt only]"


def test_explain_prints_lit_nodes_tiers_and_paths(env, monkeypatch, capsys):
    eid = _baffle_tree(env)
    monkeypatch.setattr(sys, "argv", ["memory_recall.py", "--explain", BAFFLE_TURN])
    assert memory_recall.main() == 0
    out = capsys.readouterr().out
    assert "[situation: prompt only]" in out
    assert "lit nodes: alpha/internal-baffles 1.00 (own " in out
    assert f"{eid} tree s=" in out.split("REJECTED")[0] and "path: alpha > internal baffles" in out
    assert "unsorted tier: closed" in out


# --- suggestions ----------------------------------------------------------------

def test_nearest_nodes_never_suggest_an_unsorted_node(env):
    env.node("alpha/unsorted", description="bracket tolerances")
    env.node("alpha/fab", description="bracket tolerances")
    assert memory_tree.nearest_nodes("bracket tolerances", "alpha") == [("alpha/fab", 1.0)]


# --- latency --------------------------------------------------------------------

def test_walk_and_selection_over_300_memories_and_40_nodes_take_under_300_ms(env, monkeypatch):
    from memory import embed_memory

    def vector(text):
        v = [0.0] * 16
        for word in text.lower().split():
            v[sum(map(ord, word)) % 16] += 1.0
        return v
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": True, "model": "stub", "embedding": vector(text)})
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: vector(prompt))
    topics = ["baffle", "panel", "wing", "rudder", "servo", "battery", "camera", "radio", "frame", "motor"]
    paths = []
    for i, topic in enumerate(topics):
        env.node(f"alpha/{topic}", description=f"{topic} design and {topic} fabrication notes")
        paths.append(f"alpha/{topic}")
        for j, sub in enumerate(("mounts", "wiring", "tests")):
            env.node(f"alpha/{topic}/{sub}", description=f"{topic} {sub} details {i}-{j}")
            paths.append(f"alpha/{topic}/{sub}")
    pairs = []
    con = env.mem_db.get_connection()
    for k in range(300):
        topic = topics[k % 10]
        r = env.mem_db._insert_entry(con, f"Memory {k} about the {topic} with detail word{k} and note{k % 7}.",
                                     importance=6 + k % 5, scope="alpha", commit=False)
        con.execute("UPDATE memory_entries SET embedding = ? WHERE id = ?",
                    (embed_memory.embedding_to_bytes(vector(f"{topic} word{k}")), r["entry"]["id"]))
        if k % 10 != 9:                                            # every tenth memory unfiled
            pairs.append((r["entry"]["id"], paths[k % len(paths)]))
    con.commit()
    con.close()
    assert memory_tree.link_many(pairs)["added"] == 270
    pool = memory_recall.candidates(set(), "alpha")
    assert len(pool) == 300
    prompt = "how are the baffle mounts wired to the frame and did the motor tests pass"
    terms = memory_tree.situation(prompt, [BAFFLE_TURN, "The servo wiring tests passed on the frame.",
                                           "Check the battery camera radio mounts."])
    memory_recall.decide(prompt, pool, terms, "alpha")            # warm-up: imports, first connection
    t0 = time.perf_counter()
    result = memory_recall.decide(prompt, pool, terms, "alpha")
    elapsed = time.perf_counter() - t0
    assert result["lit"] and len(result["rows"]) == 300
    assert {r["tier"] for r in result["rows"]} == {"sorted", "unsorted"}
    assert elapsed < 0.3, f"walk + selection took {elapsed:.3f} s"


def test_transcript_tail_records_widen_without_repeating_a_record(tmp_path):
    path = _transcript(tmp_path / "t.jsonl", *[
        _record("user", f"prompt {i} " + "x" * 200, f"2026-10-15T18:00:0{i}Z", f"u{i}") for i in range(6)
    ], _record("assistant", [{"type": "text", "text": "side"}], "2026-10-15T18:00:07Z", "s1", isSidechain=True))
    uuids = [r["uuid"] for r in hook_state.transcript_tail_records(path, windows=(300, 900, 100_000))]
    assert uuids == ["u5", "u4", "u3", "u2", "u1", "u0"]                  # newest first, each once, no sidechain
    lines = path.read_bytes().splitlines(keepends=True)
    two = len(lines[-1]) + len(lines[-2])
    assert [r["uuid"] for r in hook_state.transcript_tail_records(path, windows=(two,))] == ["u5"]
    assert list(hook_state.transcript_tail_records(path, windows=(two - 1,))) == []     # u5 cut: left out
    assert list(hook_state.transcript_tail_records(tmp_path / "missing.jsonl")) == []
    assert list(hook_state.transcript_tail_records(None)) == []


# --- the scoring rework (R22-R26, memory #225) ------------------------------------

def test_a_turn_gives_only_its_most_specific_terms_and_the_prompt_all(env):
    """R22: ranked by occurrences x specificity over node keywords; terms no node
    carries rank last; the prompt keeps every term."""
    spec = {"baffle": 3.0, "corner": 2.0, "angle": 2.0, "mount": 1.0}
    turn = "baffle baffle corner angle mount " + " ".join(f"filler{i}word" for i in range(20))
    prompt = " ".join(f"prompt{i}word" for i in range(12))
    terms = memory_tree.situation(prompt, [turn], (), spec)
    turn1 = [t[0] for t in terms if t[2] == "turn1"]
    assert len(turn1) == memory_tree.TERMS_PER_SOURCE
    assert {"baffle", "corner", "angle", "mount"} <= set(turn1)
    assert len([t for t in terms if t[2] == "prompt"]) == 12


def test_a_nodes_own_match_saturates(env):
    """R23: many weak matches never add up past 1 (R27 caps each term, so the narrow node's two
    terms give exactly 1 - (1 - TERM_MAX)^2; eight turn terms may outweigh them)."""
    assert memory_tree._saturate([0.1] * 30) < 1.0
    assert memory_tree._saturate([2.0, 0.5]) == 1.0
    assert memory_tree._saturate([]) == 0.0
    env.node("alpha/broad", description=" ".join(f"word{i}" for i in range(20)))
    env.node("alpha/narrow", name="baffle", description="baffle plates")
    turns = [" ".join(f"word{i}" for i in range(20)), "", ""]
    walked = memory_tree.walk(memory_tree.situation("baffle plates please", turns), None, "alpha", cfg=V3_AT_055)
    own = {n["path"]: n["own"] for n in walked["lit"]}
    assert all(0.0 <= v <= 1.0 for v in own.values())
    assert own["alpha/broad"] < 1.0
    assert own["alpha/narrow"] == pytest.approx(1 - (1 - 1.0) ** 2)
    live = memory_tree.walk(memory_tree.situation("baffle plates please", turns), None, "alpha")
    assert {n["path"]: n["own"] for n in live["lit"]}["alpha/narrow"] == pytest.approx(2 / 3, abs=1e-4)  # 2 of 3 terms
    capped = memory_tree.walk(memory_tree.situation("baffle plates please", turns), None, "alpha", cfg=OLD_LIVE)
    assert {n["path"]: n["own"] for n in capped["lit"]}["alpha/narrow"] == pytest.approx(1 - (1 - 0.5) ** 2)


def test_within_one_lit_node_a_memorys_own_words_decide(env):
    """R24, now under memory #226: inside one lit node the memory carrying the situation's words
    scores above a wordless one, and importance 10 alone does not lift the wordless one to the floor."""
    _baffle_tree(env)
    carries = env.add("The baffle holes and corner angle mounts are fixed; the plates are fabricated.",
                      importance=7, path="alpha/internal-baffles")
    silent = env.add("Order SL986355 was invoiced in USD on the third.", importance=10,
                     path="alpha/internal-baffles")
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    result = memory_recall.decide(PROMPT, memory_recall.candidates(set(), "alpha"), terms, "alpha")
    by_id = {r["entry"]["id"]: r for r in result["rows"]}
    assert by_id[carries]["strength"] == by_id[silent]["strength"]
    assert by_id[carries]["text"] > 0.5 and by_id[silent]["text"] == 0.0
    assert {"baffle", "hole", "corner"} <= set(by_id[carries]["words"])
    assert by_id[carries]["admitted"] and not by_id[silent]["admitted"]   # importance 10 does not carry it


def test_the_flat_match_is_calibrated_on_the_whole_pool(env):
    """R25, the live case of 2026-10-15: an unfiled memory sharing only 'fix' and 'first'
    looked strong scored alone; over the whole pool those words are pool noise. The unsorted
    tier opens here under the old floors (OLD_LIVE) and again under the live V6, where no
    paint note clears MIN_TEXT; under V3 at 0.55 the paint notes' node is reached and the
    tier stays shut. The unfiled memory is not shown under any of them."""
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    paint = [env.add(f"Paint note {i}: fix the primer first, then the coat {i}.", path="alpha/paint-shop")
             for i in range(24)]
    unfiled = env.add("Windows ingest: fix the path first before the scan runs.")
    prompt = "ok fix the scoring first then review"
    alone = memory_recall.analyse(prompt, [e for e in memory_recall.candidates(set(), "alpha")
                                           if e["id"] == unfiled])
    assert alone["rows"][0]["admitted"]                     # what the 4a build did
    result = memory_recall.replay(prompt, scope="alpha", cfg=OLD_LIVE)
    assert result["unsorted_open"]
    row = next(r for r in result["rows"] if r["entry"]["id"] == unfiled)
    assert row["tier"] == "unsorted" and not row["admitted"]
    # V3 at floor 0.55 (live from SIMP-D1-172, F3): the pool-noise words 'fix' and 'first' light the
    # paint node fully (own 1 - 0.4^2 = 0.84, strength 1.0), and two paint notes (MAX_PER_NODE) are
    # admitted on the path alone: text 0, score 0.7 x imp(7) = 0.735.
    v3 = memory_recall.replay(prompt, scope="alpha", cfg=V3_AT_055)
    assert not v3["unsorted_open"]
    assert not next(r for r in v3["rows"] if r["entry"]["id"] == unfiled)["admitted"]
    shown = [r for r in v3["rows"] if r["admitted"]]
    assert len(shown) == 2 and {r["entry"]["id"] for r in shown} <= set(paint)
    assert all(r["tier"] == "sorted" and r["node"] == "alpha/paint-shop" and r["text"] == 0.0
               and r["score"] == pytest.approx(0.735) for r in shown)
    assert v3["lit"][0]["path"] == "alpha/paint-shop" and v3["lit"][0]["own"] == pytest.approx(0.84)
    # Live since SIMP-D1-173 (V6), changed on purpose: two matched terms light the node two thirds of
    # the way (own 0.84 x 2/3 = 0.56) and a paint note's text 0 ramps its score to 0 (x min(1, text /
    # MIN_TEXT)); no sorted memory is admitted, so the unsorted tier opens (the gate equals the floor)
    # and finds nothing: the hook injects nothing.
    live = memory_recall.replay(prompt, scope="alpha")
    assert live["lit"][0]["path"] == "alpha/paint-shop" and live["lit"][0]["own"] == pytest.approx(0.56)
    assert all(r["score"] == 0.0 and not r["admitted"] for r in live["rows"] if r["entry"]["id"] in paint)
    assert live["unsorted_open"]
    assert not next(r for r in live["rows"] if r["entry"]["id"] == unfiled)["admitted"]
    assert not [r for r in live["rows"] if r["admitted"]]
    assert env.run(prompt, "fix") is None


def test_eval_counts_a_new_admit_once_per_session(env, monkeypatch, capsys):
    """R26: admitted on two prompts of one session by the replay, new only on the first."""
    eid = env.add(NAV)
    hook_state.log_recall("one", NAV_PROMPT, None, [], [], "alpha")
    hook_state.log_recall("one", NAV_PROMPT + " again", None, [], [], "alpha")
    lines = _eval(monkeypatch, capsys)
    assert lines[1] == ("NOISE: 2 recent prompt(s) replayed — 2 admitted now, 0 logged then, 1 new admit(s), "
                        "0 lost admit(s)")
    assert lines[2].startswith(f"  +{eid} at prompt 1: ")


def test_one_name_word_lights_a_node_below_a_two_term_match(env):
    """R27: one matched term gives at most term_max, so under a cap of 0.5 (OLD_LIVE) 'review'
    alone does not light a node named for it fully (rework 2: it lit evil-plans-review and
    admitted #44 on a task prompt). V3 (live from SIMP-D1-172) lifts the cap: one name word
    lights the node as fully as two. Live since SIMP-D1-173 (V6), a node's keyword match counts
    in full only from three matched terms: one word lights it a third, two words two thirds."""
    env.node("alpha/review", name="review", description="quarterly checklist cadence")
    env.node("alpha/archive-gate", name="archive gate", description="retired memories threshold")
    terms = memory_tree.situation("ok the archive gate then review")
    lit = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha", cfg=OLD_LIVE)["lit"]}
    assert lit["alpha/review"]["own"] == pytest.approx(0.5)
    assert lit["alpha/archive-gate"]["own"] == pytest.approx(1 - (1 - 0.5) ** 2)
    assert lit["alpha/review"]["strength"] < lit["alpha/archive-gate"]["strength"]
    v3 = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha", cfg=V3_AT_055)["lit"]}
    assert v3["alpha/review"]["own"] == pytest.approx(1.0)
    assert v3["alpha/review"]["strength"] == v3["alpha/archive-gate"]["strength"]
    live = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha")["lit"]}
    assert live["alpha/review"]["own"] == pytest.approx(1 / 3, abs=1e-4)
    assert live["alpha/archive-gate"]["own"] == pytest.approx(2 / 3, abs=1e-4)
    assert live["alpha/review"]["strength"] < live["alpha/archive-gate"]["strength"]


# --- SIMP-D1-173: one generic word no longer lights a node, words gate path-only admission ---------

CLEAR_PROMPT = "the report still does not list a clear winner for the comparison"


def test_a_node_lit_by_one_word_no_longer_admits_a_memory_with_few_of_the_situations_words(env):
    """Cause (d): one matched term lit a node fully under V3 at 0.55, so a memory there carrying only
    that word ('clear', in another sense) was admitted. Under the live V6 the word lights the node a
    third of the way, and a memory whose own words carry little of the situation stays below the
    floor: here 0.2 at importance 7, as prompts 1 and 2's off-topic memories carried 0.08-0.19; it
    wins back only 0.2^1.5 of the rest. 'Little of the situation' needs the pool to carry the
    situation's other words, here a memory of another topic under its own node, as a real pool does
    (text counts only the terms some pool memory carries). The protection ends at a share of about
    0.31 at importance 7 (0.36 at 6, 0.16 at 10), and when the pool carries no other of the
    situation's words: the known limit, pinned in the next test (ruling memory #554)."""
    env.node("alpha/context-clear", name="context clear", description="the clear demand at large contexts")
    target = env.add("The clear demand fires at 500,000 tokens.", path="alpha/context-clear")
    env.node("alpha/recall-report", name="recall report", description="comparison pages and their verdicts")
    env.add("The comparison report names a winner in its list.", path="alpha/recall-report")
    terms = memory_tree.situation(CLEAR_PROMPT)
    pool = memory_recall.candidates(set(), "alpha")
    lit = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha")["lit"]}
    assert lit["alpha/context-clear"]["own"] == pytest.approx(1 / 3, abs=1e-4)    # lit by 'clear' alone
    v3 = {r["entry"]["id"]: r for r in memory_recall.decide(CLEAR_PROMPT, pool, terms, "alpha",
                                                            cfg=V3_AT_055)["rows"]}
    assert v3[target]["strength"] == pytest.approx(1.0) and v3[target]["words"] == ["clear"]
    assert v3[target]["admitted"]
    live = {r["entry"]["id"]: r for r in memory_recall.decide(CLEAR_PROMPT, pool, terms, "alpha")["rows"]}
    assert live[target]["text"] == v3[target]["text"] == pytest.approx(0.2)   # the same own words, a dimmer path
    assert live[target]["strength"] < 0.7 and not live[target]["admitted"]


@pytest.mark.parametrize("importance", [9, 10])
def test_known_limit_a_memory_carrying_only_the_lighting_word_is_admitted_when_the_pool_has_no_other(env,
                                                                                                    importance):
    """The known limit of ruling memory #554 (SIMP-D1-173, accepted; the scoring stays): text counts
    only the situation terms some pool memory carries, so when the one word that lit a node is the
    only such term, a memory carrying just that word has text 1.0, wins back its node's full lighting
    and is admitted under the live V6, as under V3 at 0.55. Off-topic or not, nothing in its score
    tells the word's sense."""
    env.node("alpha/context-clear", name="context clear", description="the clear demand at large contexts")
    target = env.add("The clear demand fires at 500,000 tokens.", importance=importance, path="alpha/context-clear")
    terms = memory_tree.situation(CLEAR_PROMPT)
    pool = memory_recall.candidates(set(), "alpha")
    lit = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha")["lit"]}
    assert lit["alpha/context-clear"]["own"] == pytest.approx(1 / 3, abs=1e-4)
    live = next(r for r in memory_recall.decide(CLEAR_PROMPT, pool, terms, "alpha")["rows"]
                if r["entry"]["id"] == target)
    assert live["words"] == ["clear"] and live["text"] == pytest.approx(1.0)
    assert live["strength"] == pytest.approx(1.0) and live["admitted"]
    assert next(r for r in memory_recall.decide(CLEAR_PROMPT, pool, terms, "alpha", cfg=V3_AT_055)["rows"]
                if r["entry"]["id"] == target)["admitted"]


def test_a_memory_whose_own_words_carry_nothing_is_not_admitted_on_its_path_alone(env):
    """Cause (c): under V3 at 0.55 a memory under a fully lit node scored TEXT_BASE x imp on its path
    alone, above the floor; under the live V6 its score is x min(1, text / MIN_TEXT), a ramp and not
    a cutoff (memory #360, ruling #548), so with no own words it falls below the floor. Its neighbour
    carrying the words is admitted under both."""
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    silent = env.add("Order SL986355 was invoiced in USD on the third.", path="alpha/paint-shop")
    carries = env.add("Primer drying times rise with booth humidity.", path="alpha/paint-shop")
    prompt = "paint booth humidity and primer drying times"
    terms = memory_tree.situation(prompt)
    pool = memory_recall.candidates(set(), "alpha")
    v3 = {r["entry"]["id"]: r for r in memory_recall.decide(prompt, pool, terms, "alpha", cfg=V3_AT_055)["rows"]}
    assert v3[silent]["text"] == 0.0 and v3[silent]["score"] == pytest.approx(0.7 * 1.05) and v3[silent]["admitted"]
    live = {r["entry"]["id"]: r for r in memory_recall.decide(prompt, pool, terms, "alpha")["rows"]}
    assert live[silent]["strength"] == pytest.approx(1.0)              # the node is fully lit: five terms
    assert live[silent]["score"] < memory_tree.SHOW_FLOOR and not live[silent]["admitted"]
    assert "n=1.00 lit=1.00 t=0.00 ramp=0.00 @alpha/paint-shop" in memory_recall._verdict(live[silent])
    assert v3[carries]["admitted"] and live[carries]["admitted"]
    assert not memory_recall.decide(prompt, pool, terms, "alpha")["unsorted_open"]   # a sorted memory is admitted
    # The ramp is continuous: at min_text twice the memory's own share its score is exactly halved.
    text = live[carries]["text"]
    assert text > 0
    flat = memory_tree.walk(terms, None, "alpha", entries=pool,
                            cfg=dataclasses.replace(memory_tree.LIVE, min_text=0.0))["memories"][carries]["score"]
    ramped = memory_tree.walk(terms, None, "alpha", entries=pool,
                              cfg=dataclasses.replace(memory_tree.LIVE, min_text=2 * text))["memories"][carries]["score"]
    assert ramped == pytest.approx(flat / 2) and flat > 0


def test_a_memory_carrying_a_specific_word_is_still_admitted_under_a_node_that_word_alone_lights(env):
    """Not a stoplist: a node lit by one word reaches a third of the way, and a memory whose own words
    carry the situation is still admitted there under the live V6, as under V3."""
    env.node("alpha/navigation", name="navmesh", description="bake schedule and walkable layer")
    nav = env.add(NAV, path="alpha/navigation")
    prompt = "what did we settle about the navmesh"
    terms = memory_tree.situation(prompt)
    pool = memory_recall.candidates(set(), "alpha")
    live = {r["entry"]["id"]: r for r in memory_recall.decide(prompt, pool, terms, "alpha")["rows"]}
    lit = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha")["lit"]}
    assert lit["alpha/navigation"]["own"] == pytest.approx(1 / 3, abs=1e-4)
    assert live[nav]["text"] == pytest.approx(1.0) and live[nav]["admitted"]
    v3 = {r["entry"]["id"]: r for r in memory_recall.decide(prompt, pool, terms, "alpha", cfg=V3_AT_055)["rows"]}
    assert v3[nav]["admitted"]


def test_on_a_project_branch_a_you_memory_matching_one_specific_word_is_still_admitted(env):
    """F3 (SIMP-D1-173 review): under the you root (0.7, the global root's until SIMP-D1-180) a node
    one word lights reaches 0.7 x (0.3 + 0.7 x (1/3) / 0.8) = 0.414, so without the restore a you memory scored at most
    0.414 x 1.0 x imp(10) = 0.497 < 0.55 however well its words matched. Its own words win back
    the node's full lighting (text^RESTORE_POWER), so it is admitted under V6 as under V3."""
    env.node("you/navigation", name="navmesh", description="bake schedule and walkable layer")
    nav = env.add(NAV, importance=10, scope="you", path="you/navigation")
    prompt = "what did we settle about the navmesh"
    terms = memory_tree.situation(prompt)
    pool = memory_recall.candidates(set(), "alpha")
    assert nav in {e["id"] for e in pool}

    def row(cfg=None):
        return next(r for r in memory_recall.decide(prompt, pool, terms, "alpha", cfg=cfg)["rows"]
                    if r["entry"]["id"] == nav)
    v3, live = row(V3_AT_055), row()
    no_restore = row(dataclasses.replace(memory_tree.LIVE, restore_power=0.0))
    assert v3["strength"] == pytest.approx(0.7) and v3["admitted"]
    assert no_restore["strength"] == pytest.approx(0.7 * (0.3 + 0.7 * (1 / 3) / 0.8), abs=1e-3)
    assert no_restore["score"] < memory_tree.SHOW_FLOOR and not no_restore["admitted"]
    assert live["text"] == pytest.approx(1.0)
    assert live["strength"] == pytest.approx(0.7) and live["score"] == pytest.approx(0.84) and live["admitted"]
    lit = {n["path"]: n for n in memory_tree.walk(terms, None, "alpha")["lit"]}
    assert lit["you/navigation"]["strength"] == pytest.approx(0.414, abs=1e-3)   # the node stays dim
    # explain's verdict says what the memory got: its strength 0.70 and its node's 0.41 (F9)
    assert "n=0.70 lit=0.41 t=1.00 ramp=1.00 @you/navigation" in memory_recall._verdict(live)


@pytest.mark.parametrize("importance", [6, 7])
def test_a_local_memory_matching_one_specific_word_with_half_the_words_is_still_admitted(env, importance):
    """F3: a node one specific word lights reaches strength 0.59 under V6; a memory there carrying half
    the situation's word weight (text 0.5) regains 0.5^1.5 of the rest and clears the floor at
    importance 6 and 7, as under V3. Without the restore it scored 0.59 x 0.85 x imp < 0.55."""
    env.node("alpha/navigation", name="navmesh", description="bake schedule and walkable layer")
    nav = env.add(NAV, importance=importance, path="alpha/navigation")
    env.add("The invoice currency is USD.")                          # carries the prompt's other word
    prompt = "what did we settle about the navmesh invoice"
    terms = memory_tree.situation(prompt)
    pool = memory_recall.candidates(set(), "alpha")

    def row(cfg=None):
        return next(r for r in memory_recall.decide(prompt, pool, terms, "alpha", cfg=cfg)["rows"]
                    if r["entry"]["id"] == nav)
    live = row()
    no_restore = row(dataclasses.replace(memory_tree.LIVE, restore_power=0.0))
    assert live["text"] == pytest.approx(0.5)
    assert no_restore["strength"] == pytest.approx(0.3 + 0.7 * (1 / 3) / 0.8, abs=1e-3)
    assert not no_restore["admitted"]
    assert live["strength"] == pytest.approx(no_restore["strength"] + 0.5 ** 1.5 * (1.0 - no_restore["strength"]),
                                             abs=1e-3)
    assert live["admitted"] and row(V3_AT_055)["admitted"]


# --- RecallConfig: every scoring choice as one value (SIMP-D1-098) ------------------

def _admitted(result):
    return [r["entry"]["id"] for r in result["rows"] if r["admitted"]]


def _mixed_pool(env):
    """A sorted node reached through the turns, an unsorted node and an unfiled memory."""
    eid = _baffle_tree(env)
    env.node("alpha/unsorted", description="Memories not yet sorted into a context.")
    env.add("Primer dries in two hours in the paint booth.", path="alpha/paint-shop")
    env.add(NAV, path="alpha/unsorted")
    env.add("The walkable layer is baked nightly.")
    return eid


def test_live_is_todays_constants_and_none_decides_as_live(env):
    for name in memory_tree._TREE_FIELDS:
        assert getattr(memory_tree.LIVE, name) == getattr(memory_tree, name.upper())
    for name in memory_tree._RECALL_FIELDS:
        assert getattr(memory_tree.LIVE, name) == getattr(memory_recall, name.upper())
    assert (memory_tree.LIVE.own_match, memory_tree.LIVE.text_mode, memory_tree.LIVE.unsorted_pool,
            memory_tree.LIVE.admit_needs_prompt) == ("capped", "situation", "whole", False)
    assert memory_tree.resolve_config() is memory_tree.LIVE
    eid = _mixed_pool(env)
    pool = memory_recall.candidates(set(), "alpha")
    for prompt, turns in ((PROMPT, [BAFFLE_TURN]), (NAV_PROMPT, []), (PROMPT, [])):
        terms = memory_tree.situation(prompt, turns)
        assert memory_tree.situation(prompt, turns, cfg=memory_tree.LIVE) == terms
        live = memory_recall.decide(prompt, pool, terms, "alpha", cfg=memory_tree.LIVE)
        assert memory_recall.decide(prompt, pool, terms, "alpha") == live
        assert memory_recall.decide(prompt, pool, terms, "alpha", cfg=None) == live
    assert _admitted(memory_recall.decide(PROMPT, pool, memory_tree.situation(PROMPT, [BAFFLE_TURN]),
                                          "alpha")) == [eid]


def test_the_default_path_honours_a_patched_constant(env, monkeypatch):
    eid = _baffle_tree(env)
    pool = memory_recall.candidates(set(), "alpha")
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    assert _admitted(memory_recall.decide(PROMPT, pool, terms, "alpha")) == [eid]
    monkeypatch.setattr(memory_tree, "SHOW_FLOOR", 5.0)
    monkeypatch.setattr(memory_recall, "MAX_ENTRIES", 1)
    assert memory_tree.resolve_config().show_floor == 5.0 and memory_tree.resolve_config().max_entries == 1
    assert memory_tree.LIVE.show_floor == 0.55                    # LIVE itself is never changed
    assert _admitted(memory_recall.decide(PROMPT, pool, terms, "alpha")) == []
    assert _admitted(memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=memory_tree.LIVE)) == [eid]


def test_an_unknown_switch_value_is_refused():
    with pytest.raises(ValueError, match="own_match"):
        memory_tree.RecallConfig(own_match="summed")
    with pytest.raises(ValueError, match="unsorted_pool"):
        dataclasses.replace(memory_tree.LIVE, unsorted_pool="sub")
    with pytest.raises(ValueError, match="node_min_terms"):   # the walk divides by it
        dataclasses.replace(memory_tree.LIVE, node_min_terms=0)
    with pytest.raises(ValueError, match="restore_power"):
        dataclasses.replace(memory_tree.LIVE, restore_power=-1.0)


def test_own_match_sum_lets_three_weak_terms_light_a_node_beyond_term_max(env):
    """Round 1's formula: three turn-3 terms at 0.25 x 1.0 x KW_DESC each; capped and saturated
    they stay under a term_max of 0.5 (OLD_LIVE), summed they pass it."""
    env.node("alpha/narrow", description="rudder servo linkage")
    env.node("alpha/other", description="paint booth humidity")
    terms = memory_tree.situation("ok then", ["", "", "rudder servo linkage"])
    part = memory_tree.W_TURNS[2] * 1.0 * memory_tree.KW_DESC
    capped = {n["path"]: n["own"] for n in memory_tree.walk(terms, None, "alpha", cfg=OLD_LIVE)["lit"]}
    summed = {n["path"]: n["own"] for n in memory_tree.walk(
        terms, None, "alpha", cfg=dataclasses.replace(OLD_LIVE, own_match="sum"))["lit"]}
    assert capped["alpha/narrow"] == pytest.approx(1 - (1 - part) ** 3, abs=1e-4)
    assert capped["alpha/narrow"] < OLD_LIVE.term_max
    assert summed["alpha/narrow"] == pytest.approx(3 * part, abs=1e-4)
    assert summed["alpha/narrow"] > OLD_LIVE.term_max
    assert summed["alpha/other"] == capped["alpha/other"] == 0


def test_text_mode_prompt_ignores_a_turn_only_term(env):
    eid = _baffle_tree(env)
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    live = memory_tree.walk(terms, None, "alpha")["memories"][eid]
    prompt_only = memory_tree.walk(terms, None, "alpha",
                                   cfg=memory_tree.RecallConfig(text_mode="prompt"))["memories"][eid]
    assert "plate" in live["words"] and live["text"] > 0          # 'plate' comes from the turn only
    assert prompt_only["words"] == [] and prompt_only["text"] == 0.0
    assert prompt_only["strength"] == live["strength"] and prompt_only["score"] < live["score"]


def test_unsorted_pool_subpool_scores_the_flat_match_over_the_sub_pool(env, monkeypatch):
    """Round 1: analyse() over the unsorted and unfiled memories alone; R25's live case comes back.
    The unsorted tier opens on this prompt under the old floors (OLD_LIVE), not at 0.55."""
    env.node("alpha/paint-shop", description="paint booth humidity and primer drying times")
    for i in range(24):
        env.add(f"Paint note {i}: fix the primer first, then the coat {i}.", path="alpha/paint-shop")
    unfiled = env.add("Windows ingest: fix the path first before the scan runs.")
    prompt = "ok fix the scoring first then review"
    pool = memory_recall.candidates(set(), "alpha")
    seen = []
    real = memory_recall.analyse
    monkeypatch.setattr(memory_recall, "analyse",
                        lambda prompt, entries, embed=None, **kw: seen.append([e["id"] for e in entries])
                        or real(prompt, entries, embed, **kw))
    whole = memory_recall.decide(prompt, pool, None, "alpha", cfg=OLD_LIVE)
    sub = memory_recall.decide(prompt, pool, None, "alpha",
                               cfg=dataclasses.replace(OLD_LIVE, unsorted_pool="subpool"))
    assert len(seen[0]) == 25 and seen[1] == [unfiled]
    assert unfiled not in _admitted(whole) and _admitted(sub) == [unfiled]


def test_admit_needs_prompt_refuses_a_turn_only_sorted_match_and_keeps_a_prompt_word_one(env):
    _baffle_tree(env)
    turn_only = env.add("The hole positions and corner plates are fixed.", importance=9,
                        path="alpha/internal-baffles")
    assert not set(memory_tree.terms_of(PROMPT)) & set(memory_tree.terms_of("The hole positions and corner plates"))
    with_prompt = env.add("The baffle review found the plates fabricated and the corner angle mounts fixed.",
                          importance=9, path="alpha/internal-baffles")
    pool = memory_recall.candidates(set(), "alpha")
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    assert sorted(_admitted(memory_recall.decide(PROMPT, pool, terms, "alpha"))) == [turn_only, with_prompt]
    result = memory_recall.decide(PROMPT, pool, terms, "alpha",
                                  cfg=memory_tree.RecallConfig(admit_needs_prompt=True))
    assert _admitted(result) == [with_prompt]
    row = next(r for r in result["rows"] if r["entry"]["id"] == turn_only)
    assert row["capped"] == "prompt" and not row["admitted"] and row["score"] >= memory_tree.SHOW_FLOOR
    assert "review" in next(r for r in result["rows"] if r["entry"]["id"] == with_prompt)["words"]


def test_admit_needs_prompt_keeps_a_turn_only_match_whose_meaning_the_prompt_shares(env, monkeypatch):
    from memory import embed_memory
    turn_only = _baffle_tree(env)
    con = env.mem_db.get_connection()
    con.execute("UPDATE memory_entries SET embedding = ? WHERE id = ?",
                (embed_memory.embedding_to_bytes([1.0, 0.0, 0.0]), turn_only))
    con.commit()
    con.close()
    pool = memory_recall.candidates(set(), "alpha")
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    cfg = memory_tree.RecallConfig(admit_needs_prompt=True)
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [0.0, 1.0, 0.0])
    refused = memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=cfg)
    assert _admitted(refused) == []
    assert next(r for r in refused["rows"] if r["entry"]["id"] == turn_only)["capped"] == "prompt"
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [1.0, 0.05, 0.0])
    assert _admitted(memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=cfg)) == [turn_only]


def test_max_per_node_none_lifts_the_per_node_cap(env):
    _baffle_tree(env)
    for i in range(6):
        env.add(f"Baffle note {i}: {BAFFLE_TURN}", importance=10, path="alpha/internal-baffles")
    pool = memory_recall.candidates(set(), "alpha")
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    assert len(_admitted(memory_recall.decide(PROMPT, pool, terms, "alpha"))) == memory_recall.MAX_PER_NODE
    lifted = memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=memory_tree.RecallConfig(max_per_node=None))
    assert len(_admitted(lifted)) == memory_recall.MAX_ENTRIES
    assert not any(r.get("capped") for r in lifted["rows"])


def test_terms_per_source_none_lets_a_turn_give_all_its_terms(env):
    found = set(memory_tree.terms_of(BAFFLE_TURN))
    assert len(found) > memory_tree.TERMS_PER_SOURCE
    capped = memory_tree.situation(PROMPT, [BAFFLE_TURN])
    every = memory_tree.situation(PROMPT, [BAFFLE_TURN], cfg=memory_tree.RecallConfig(terms_per_source=None))
    assert len([t for t in capped if t[2] == "turn1"]) == memory_tree.TERMS_PER_SOURCE
    assert {t[0] for t in every if t[2] == "turn1"} == found - set(memory_tree.terms_of(PROMPT))


def test_two_configs_in_one_process_do_not_leak_into_each_other(env):
    _mixed_pool(env)
    for i in range(4):
        env.add(f"Baffle note {i}: {BAFFLE_TURN}", importance=10, path="alpha/internal-baffles")
    pool = memory_recall.candidates(set(), "alpha")
    a = memory_tree.LIVE
    b = memory_tree.RecallConfig(own_match="sum", own_full=3.0, text_base=0.2, show_floor=0.1, max_per_node=None,
                                 text_mode="prompt", unsorted_pool="subpool", terms_per_source=None)

    def run(cfg):
        terms = memory_tree.situation(PROMPT, [BAFFLE_TURN], cfg=cfg)
        return terms, memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=cfg)

    first, second, third = run(a), run(b), run(a)
    assert first == third
    assert second[0] != first[0] and _admitted(second[1]) != _admitted(first[1])
    assert memory_tree.resolve_config() is memory_tree.LIVE
