"""The recall scoring battery (SIMP-D1-098 piece 3): `simplex memory battery
snapshot | check | run`. Every test builds a tiny tree and pool in a temp
memory.db (the "live" database here), copies it to a snapshot with the
snapshot command, and runs against the snapshot under memory_db.use_db.
A fake projects.yaml gives the scopes 'simplex_mind', 'you' and 'alpha'; embeddings are
stubbed, so no model is loaded."""
import hashlib
import sqlite3
import sys
import tempfile
import types
from dataclasses import fields, replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from memory import memory_recall, memory_tree, recall_battery
from simplex_cli import cli

PROMPT = "did you happen to look into this during yesterday's review session together"
BAFFLE_TURN = ("The internal baffle plates are already fabricated; the hole positions, corner angle "
               "mounts and fasteners are fixed by the vendor.")
BAFFLE_MEMORY = "Plates are made, so their mount points can never shift; reshape printed parts around them."
NAV_PROMPT = "why do agents re-snap after enable when the navmesh bake changes the walkable layer"
NAVS = ("The navmesh bake uses the walkable layer only; agents re-snap after enable.",
        "Agents re-snap to the navmesh after enable when the walkable layer changes.",
        "A navmesh bake change moves the walkable layer; agents re-snap after enable.")
OLD = "2026-01-01 00:00:00"      # every fixture memory's time
CASE_AT = "2026-02-01 00:00:00"  # every fixture case's time
# The live recall until SIMP-D1-172, every RecallConfig field: the battery's frozen base (V4, V0's flat fields).
ROUND4 = {"w_prompt": 1.0, "w_turns": (0.6, 0.4, 0.25), "w_ticket": 0.5, "terms_per_source": 8,
          "root_project": 1.0, "root_you": 0.7, "root_other": 0.6, "name_boost": True, "inherit": 0.3,
          "trickle": 0.05, "own_full": 0.8,
          "term_max": 0.5, "w_meaning": 0.5, "cos_base": 0.6, "text_base": 0.7, "imp_step": 0.05,
          "show_floor": 0.9, "unsorted_gate": 0.9, "max_entries": 4, "max_chars": 4000, "max_per_node": 2,
          "min_bm25": 0.35, "strong_bm25": 0.6, "min_hits": 2, "min_coverage": 0.34, "strong_coverage": 0.4,
          "min_embed_tokens": 4, "noise_df_share": 0.2, "noise_df_min_pool": 20, "min_cosine": 0.7,
          "min_combined": 0.45, "own_match": "capped", "text_mode": "situation", "unsorted_pool": "whole",
          "admit_needs_prompt": False, "node_min_terms": 1, "min_text": 0.0,
          "restore_power": 0.0}
# V6 (SIMP-D1-173, memory #547): V3 at floor 0.55 with the generic-word fix; live recall since.
V6 = {**ROUND4, "term_max": 1.0, "show_floor": 0.55, "unsorted_gate": 0.55, "node_min_terms": 3, "min_text": 0.1,
      "restore_power": 1.5}


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture
def bat(tmp_path, monkeypatch, mem_db, fake_projects, on_branch):
    """A tree (alpha/internal-baffles, paint-shop, wiring), the baffle memory
    under it, three unfiled navmesh memories, an unfiled simplex_mind memory and two
    events, all dated OLD; its snapshot (the snapshot command); and a battery
    file writer."""
    from memory import embed_memory
    monkeypatch.setattr(embed_memory, "generate_embedding",
                        lambda text, client=None: {"success": False, "error": "stubbed"})
    # A stand-in vector: the embedding "ran". No memory or node carries one, so every cosine is 0.
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [1.0, 0.0, 0.0])
    on_branch("alpha-branch")

    def add(content, importance=7, scope="alpha", entry_type="fact", when=OLD):
        r = mem_db.add_entry(content, entry_type=entry_type, importance=importance, scope=scope)
        assert r["success"], r
        eid = r["entry"]["id"]
        con = sqlite3.connect(mem_db.DB_PATH)
        con.execute("UPDATE memory_entries SET created_at = ?, authored_at = ? WHERE id = ?", (when, when, eid))
        con.commit()
        con.close()
        return eid

    for path, desc in (("alpha/internal-baffles", "baffle plates already fabricated by the vendor: hole "
                                                  "positions, corner angle mounts and fasteners fixed"),
                       ("alpha/paint-shop", "paint booth humidity and primer drying times"),
                       ("alpha/wiring", "wire harness routing and connector pinouts"),
                       ("alpha/storage", "warehouse shelving"),
                       ("alpha/storage/crates", "crate labels and pallet barcodes"),
                       ("simplex_mind/ops", "office logistics"),
                       ("simplex_mind/ops/release", "release checklist cadence calendar")):
        assert memory_tree.add_node(path, description=desc, allow_similar=True)["success"]
    ids = SimpleNamespace()
    ids.baffle = add(BAFFLE_MEMORY, importance=9)
    assert memory_tree.link(ids.baffle, "alpha/internal-baffles")["success"]
    ids.navs = [add(text) for text in NAVS]
    ids.glob = add("The release checklist cadence is weekly on Fridays.", scope="simplex_mind")
    ids.crate = add("Crates get their labels at the loading dock.")
    ids.low = add("A low-importance aside about the release checklist.", importance=3)
    ids.ev_old = add("Session event: the release checklist cadence was reviewed.", entry_type="event",
                     when="2026-01-01 00:00:00")   # 31 days before CASE_AT
    ids.ev_new = add("Session event: the release checklist cadence was tightened.", entry_type="event",
                     when="2026-01-25 00:00:00")   # 7 days before CASE_AT
    live = Path(mem_db.DB_PATH)
    snap = tmp_path / "snap" / "memory-snap.db"
    assert recall_battery.main(["snapshot", "--out", str(snap)]) == 0

    def case(cid, kind, prompt, must_show=(), ok_to_show=(), turns=(), tickets=(), scope="alpha",
             created_at=CASE_AT):
        return {"id": cid, "kind": kind, "prompt": prompt, "turns": list(turns), "tickets": list(tickets),
                "scope": scope, "created_at": created_at, "must_show": list(must_show),
                "ok_to_show": list(ok_to_show), "source": {"session": "s", "message": "m"}}

    def write(cases, name="fixture-battery", file="battery.yaml"):
        path = tmp_path / file
        path.write_text(yaml.safe_dump({"battery": name, "cases": cases}, sort_keys=False), encoding="utf-8")
        return path

    def good():
        return write([
            case("M1", "miss", PROMPT, [ids.baffle], turns=[BAFFLE_TURN]),
            case("S1", "should_show", NAV_PROMPT, [ids.navs[0]], [ids.navs[1]],
                 tickets=[{"id": "ALPH-T9-001", "title": "navmesh bake", "subject": "navigation"}]),
            case("R1", "should_show", "the paint booth humidity keeps the primer drying slowly today",
                 [ids.navs[2]]),
            case("C1", "should_show", "the pallet barcodes on the crate labels are smudged", [ids.crate]),
            case("GA", "should_show", "when is the release checklist cadence on the calendar", [ids.glob]),
            case("Q1", "short_task", "run the wiring tests again and push the branch please"),
            case("N1", "needs_nothing", "what time is it in the paint booth right now please"),
            case("G1", "miss", "when is the release checklist cadence on the calendar", [ids.glob],
                 scope="global"),
        ])

    return SimpleNamespace(ids=ids, live=live, snap=snap, case=case, write=write, good=good, tmp=tmp_path,
                           db=mem_db)


def _main(*argv):
    return recall_battery.main([str(a) for a in argv])


def _loaded(bat, path):
    name, cases, problems = recall_battery.load(path)
    assert not problems, problems
    return {c["id"]: c for c in cases}


# --- snapshot ---------------------------------------------------------------

def test_snapshot_writes_a_copy_and_refuses_an_existing_out_and_the_live_path(bat, capsys):
    out = bat.tmp / "copies" / "one.db"
    assert _main("snapshot", "--out", out) == 0
    assert capsys.readouterr().out.strip() == f"snapshot: {out}"
    con = sqlite3.connect(out)
    try:
        assert con.execute("SELECT COUNT(*) FROM memory_entries").fetchone()[0] == 9
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    finally:
        con.close()
    before = _sha(out)
    assert _main("snapshot", "--out", out) == 1
    assert "already exists" in capsys.readouterr().out
    assert _sha(out) == before
    live_before = _sha(bat.live)
    assert _main("snapshot", "--out", bat.live) == 1
    assert "is the live memory database" in capsys.readouterr().out
    assert _sha(bat.live) == live_before


def test_snapshot_defaults_to_a_battery_folder_beside_the_live_database(bat, capsys):
    assert _main("snapshot") == 0
    made = list((bat.live.parent / "battery").glob("memory-*Z.db"))
    assert len(made) == 1 and capsys.readouterr().out.strip() == f"snapshot: {made[0]}"


# --- check ------------------------------------------------------------------

def test_check_reports_every_problem_in_one_run(bat, capsys):
    ids = bat.ids
    no_prompt = bat.case("X1", "miss", PROMPT, [ids.baffle])
    del no_prompt["prompt"]
    path = bat.write([
        no_prompt,
        bat.case("D1", "miss", PROMPT, [99999]),
        bat.case("D1", "miss", PROMPT, [ids.baffle], created_at="2025-12-01 00:00:00"),
        bat.case("V1", "miss", PROMPT, [ids.glob], scope="global"),   # a case from before the split: fine
        bat.case("I1", "should_show", PROMPT, [ids.low]),
        bat.case("Q1", "short_task", PROMPT, [ids.baffle]),
        bat.case("K1", "hunch", PROMPT),
        bat.case("U1", "short_task", PROMPT, scope="alpah"),
        bat.case("E1", "should_show", PROMPT, [ids.ev_old]),
    ])
    assert _main("check", "--file", path, "--db", bat.snap) == 1
    out = capsys.readouterr().out
    assert out.startswith(f"ERROR 9 problem(s) in {path}:")
    for expected in ("case 1 (X1) lacks prompt",
                     "case 3 (D1): id D1 listed twice (also case 2)",
                     "case 2 (D1): must_show memory 99999 does not exist in the snapshot",
                     f"must_show memory {ids.baffle} was created {OLD}, after the case (2025-12-01 00:00:00)",
                     f"case 5 (I1): must_show memory {ids.low} has importance 3, below MIN_IMPORTANCE 6",
                     "case 6 (Q1): a short_task case must have an empty must_show",
                     "case 7 (K1): kind 'hunch' is not one of",
                     "case 8 (U1): scope 'alpah' is not a registered scope: one of simplex_mind, you, alpha",
                     f"case 9 (E1): must_show memory {ids.ev_old} is an event from {OLD}, more than "
                     "EVENT_MAX_AGE_DAYS (14) before the case: never in the pool"):
        assert expected in out, (expected, out)


def test_check_passes_a_good_file_and_run_stops_on_a_problem(bat, capsys):
    assert _main("check", "--file", bat.good(), "--db", bat.snap) == 0
    assert capsys.readouterr().out.strip() == "ok: 8 cases"
    bad = bat.write([bat.case("B1", "miss", PROMPT, [99999])], file="bad.yaml")
    out = bat.tmp / "report.md"
    assert _main("run", "--file", bad, "--db", bat.snap, "--out", out) == 1
    assert "does not exist in the snapshot" in capsys.readouterr().out and not out.exists()


def test_check_reports_repeated_and_overlapping_ids(bat, capsys):
    """A repeated must_show id would count twice in the recall totals (F12)."""
    b, n = bat.ids.baffle, bat.ids.navs[0]
    path = bat.write([bat.case("R2", "miss", PROMPT, [b, b], [n, n, b])])
    assert _main("check", "--file", path, "--db", bat.snap) == 1
    out = capsys.readouterr().out
    assert out.startswith(f"ERROR 3 problem(s) in {path}:")
    for expected in (f"case 1 (R2): must_show lists memory {b} twice",
                     f"case 1 (R2): ok_to_show lists memory {n} twice",
                     f"case 1 (R2): memory {b} is in both must_show and ok_to_show"):
        assert expected in out, (expected, out)


def test_run_refuses_an_out_that_is_one_of_its_inputs_or_the_live_database(bat, capsys):
    """F10: --out never overwrites the snapshot, the live memory.db or the battery file."""
    path = bat.good()
    for out, what in ((bat.snap, "the --db snapshot"), (bat.live, "the live memory.db"),
                      (path, "the battery file")):
        before = _sha(out)
        assert _main("run", "--file", path, "--db", bat.snap, "--out", out) == 2
        assert capsys.readouterr().out.startswith(f"ERROR --out {out} is {what};")
        assert _sha(out) == before


def test_check_and_run_refuse_the_live_database(bat, capsys):
    assert _main("check", "--file", bat.good(), "--db", bat.live) == 2
    assert "is the live memory database" in capsys.readouterr().out


# --- run --------------------------------------------------------------------

def test_run_twice_gives_byte_identical_reports(bat, capsys):
    path = bat.good()
    one, two = bat.tmp / "one.md", bat.tmp / "two.md"
    for out in (one, two):
        assert _main("run", "--file", path, "--db", bat.snap, "--sweep", "--tree", "as-built,refiled",
                     "--out", out) == 0
    assert one.read_bytes() == two.read_bytes()
    text = one.read_text(encoding="utf-8")
    assert f"| snapshot SHA-256 | {_sha(bat.snap)} |" in text
    assert f"| battery file SHA-256 | {_sha(path)} |" in text
    assert "| cases | 8 (miss 2, should_show 4, short_task 1, needs_nothing 1) |" in text
    assert "### as-built, V1, floor sweep" in text and "| 0.92 |" in text   # V1's own floor joins the grid
    assert "### refiled, V5 (floor 0.90)" in text and "| V2 | 0.65 |" in text
    assert "| prompt embedding | BAAI/bge-small-en-v1.5 (local fastembed); a run where it does not load " \
           "is refused |" in text
    assert "Known limit: memory_db.scope_predicate compares expires_at with the run date" in text


def test_run_refuses_when_the_prompt_embedding_is_unavailable(bat, monkeypatch, capsys):
    """Ruling R8: a model that does not load gives every prompt None; the run
    stops instead of reporting keyword-only numbers."""
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: None)
    out = bat.tmp / "report.md"
    assert _main("run", "--file", bat.good(), "--db", bat.snap, "--out", out) == 1
    text = capsys.readouterr().out
    assert text.startswith("ERROR case M1 under V0: the prompt embedding is unavailable") and not out.exists()
    # A short prompt skips the embedding by design: not refused.
    short = bat.write([bat.case("Q1", "short_task", "push the wiring branch")], file="short.yaml")
    assert _main("run", "--file", short, "--db", bat.snap, "--out", out) == 0 and out.exists()


def test_live_is_v6_and_the_first_tree_build_is_ready():
    """SIMP-D1-173: live recall is the battery's V6, V3 at the sweep point 0.55 with the
    generic-word fix, pinned to literals; the weekly upkeep may build a machine's first tree."""
    assert _fields(memory_tree.LIVE) == V6
    assert memory_tree.LIVE == recall_battery.VARIANTS["V6"]
    v3_at_055 = dict(recall_battery._points("V3", sweep=True))[0.55]
    assert _fields(v3_at_055) == {**V6, "node_min_terms": 1, "min_text": 0.0, "restore_power": 0.0}   # V6 = V3@0.55 + the fix
    assert memory_tree.TREE_BUILD_READY is True


def _fields(cfg) -> dict:
    return {f.name: getattr(cfg, f.name) for f in fields(memory_tree.RecallConfig)}


def test_the_variants_stay_frozen_at_the_old_live_setting():
    """Rulings memory #538 and #543: V0-V5 are built on the live setting measured until SIMP-D1-172,
    every field a literal, never on the live constants, so earlier measurements keep their meaning.
    Every field of every variant (and of V0's flat-match config) pinned as it was before."""
    v = recall_battery.VARIANTS
    assert v["V0"] is None
    assert _fields(recall_battery.V0_CFG) == ROUND4
    assert _fields(v["V4"]) == ROUND4
    assert _fields(v["V1"]) == {**ROUND4, "own_match": "sum", "own_full": 3.0, "imp_step": 0.15,
                                "show_floor": 0.92, "unsorted_gate": 0.92, "text_mode": "prompt",
                                "terms_per_source": None, "max_per_node": None, "unsorted_pool": "subpool"}
    assert _fields(v["V2"]) == {**ROUND4, "term_max": 1.0, "text_base": 0.4, "show_floor": 0.65,
                                "unsorted_gate": 0.65, "max_per_node": None}
    assert _fields(v["V3"]) == {**ROUND4, "term_max": 1.0}
    assert _fields(v["V5"]) == {**ROUND4, "admit_needs_prompt": True}
    assert _fields(v["V6"]) == V6
    assert recall_battery.REFILE_WITH == "V4"


def test_the_variants_do_not_follow_a_changed_live_constant(monkeypatch):
    """A later tuning of the live constants changes memory_tree.LIVE at import; a fresh copy of the
    battery module built on such a LIVE has every variant and V0's config where they were."""
    import importlib.util
    moved = {f.name: getattr(memory_tree.LIVE, f.name) for f in fields(memory_tree.RecallConfig)
             if isinstance(getattr(memory_tree.LIVE, f.name), float)}
    moved_live = replace(memory_tree.LIVE, **{k: v * 0.5 + 0.01 for k, v in moved.items()})
    monkeypatch.setattr(memory_tree, "LIVE", moved_live)
    spec = importlib.util.spec_from_file_location("memory._battery_on_moved_live", recall_battery.__file__)
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)        # its `from . import memory_tree` is the patched module
    assert fresh.memory_tree is memory_tree and fresh.memory_tree.LIVE.text_base != 0.7
    assert {n: _fields(c) for n, c in fresh.VARIANTS.items() if c is not None} == \
        {n: _fields(c) for n, c in recall_battery.VARIANTS.items() if c is not None}
    assert _fields(fresh.V0_CFG) == ROUND4


def test_frozen_integer_case_ids_map_through_old_id_on_the_copy(bat, capsys):
    """SIMP-D1-180: a frozen case names memories by their ids from before v7.
    On a migrated copy each maps by old_id to the stored text id, which the
    run compares and the report shows; an old id with no row is reported as
    an unknown id is; an old id beside its own text id counts twice."""
    con = sqlite3.connect(bat.snap)
    con.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (bat.ids.baffle,))
    con.execute("UPDATE memory_entries SET old_id = 472 WHERE id = ?", (bat.ids.navs[0],))
    con.commit()
    con.close()
    path = bat.write([bat.case("M1", "miss", PROMPT, [471], [472], turns=[BAFFLE_TURN])])
    assert _main("check", "--file", path, "--db", bat.snap) == 0
    assert _main("run", "--file", path, "--db", bat.snap, "--variants", "V4") == 0
    out = capsys.readouterr().out
    assert f"| M1 | miss | {bat.ids.baffle} | {bat.ids.baffle} HIT | {bat.ids.baffle} | - |" in out
    bad = bat.write([bat.case("B1", "miss", PROMPT, [473, 471, bat.ids.baffle])], file="bad.yaml")
    assert _main("check", "--file", bad, "--db", bat.snap) == 1
    out = capsys.readouterr().out
    assert out.startswith(f"ERROR 2 problem(s) in {bad}:")
    assert "case 1 (B1): must_show memory 473 does not exist in the snapshot" in out
    assert f"case 1 (B1): must_show lists memory {bat.ids.baffle} twice" in out


def _as_v6(db, src: Path, dst: Path) -> dict:
    """A copy of `src` (v7) as it was before v7: integer ids (its rowids),
    links by those ids, user_version 6. Returns {text id: integer id}."""
    from _common import run_migrations
    dst.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(dst)
    assert run_migrations(con, db.MIGRATIONS[:6]) == 6
    con.execute("ATTACH DATABASE ? AS s", (str(src),))
    cols = [r[1] for r in con.execute("PRAGMA main.table_info(memory_entries)") if r[1] not in ("id", "superseded_by")]
    con.execute(f"INSERT INTO main.memory_entries (id, {', '.join(cols)}) "
                f"SELECT rowid, {', '.join(cols)} FROM s.memory_entries ORDER BY rowid")
    for table in ("memory_nodes", "node_keywords"):
        con.execute(f"INSERT INTO main.{table} SELECT * FROM s.{table}")
    link_cols = [r[1] for r in con.execute("PRAGMA main.table_info(memory_node_links)") if r[1] != "entry_id"]
    con.execute(f"INSERT INTO main.memory_node_links (entry_id, {', '.join(link_cols)}) "
                f"SELECT e.rowid, {', '.join('l.' + c for c in link_cols)} FROM s.memory_node_links l "
                f"JOIN s.memory_entries e ON e.id = l.entry_id")
    ids = {r[0]: r[1] for r in con.execute("SELECT id, rowid FROM s.memory_entries")}
    con.commit()
    con.execute("DETACH DATABASE s")
    con.close()
    return ids


def test_a_snapshot_from_before_v7_is_brought_to_v7_before_the_ids_are_read(bat, capsys):
    """Fix round 1 (Important 2): a run on a snapshot taken before v7 brings it
    to v7 first, so its integer case ids map by old_id on both trees. Without
    that, refiling migrated the temporary copy partway through the run and the
    refiled tree compared integer case ids with text ids: every must_show a
    MISS, every admitted id noise."""
    v6 = bat.tmp / "snap6" / "memory-v6.db"
    old = _as_v6(bat.db, bat.snap, v6)
    path = bat.write([bat.case("M1", "miss", PROMPT, [old[bat.ids.baffle]], turns=[BAFFLE_TURN])])
    assert _main("run", "--file", path, "--db", v6, "--tree", "as-built,refiled", "--variants", "V4") == 0
    out = capsys.readouterr().out
    con = sqlite3.connect(v6)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(bat.db.MIGRATIONS)
        (eid,) = con.execute("SELECT id FROM memory_entries WHERE old_id = ?", (old[bat.ids.baffle],)).fetchone()
    finally:
        con.close()
    assert out.count(f"| M1 | miss | {eid} | {eid} HIT | {eid} | - |") == 2      # as-built and refiled
    assert " MISS |" not in out and "| 0 / 1 |" not in out


def test_v4_admits_what_decide_admits_under_the_old_live_setting(bat, capsys):
    """The frozen history: the battery's V4 decides as the live config did until SIMP-D1-172."""
    old_live = memory_tree.RecallConfig(**ROUND4)
    assert recall_battery.VARIANTS["V4"] == old_live
    cases = _loaded(bat, bat.good())
    case = cases["M1"]
    when = datetime.strptime(CASE_AT, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    pool = [e for e in memory_recall.candidates(set(), "alpha", now=when) if e["created_at"] <= CASE_AT]
    terms = memory_tree.situation(PROMPT, [BAFFLE_TURN], [], memory_tree.term_specificity("alpha"))
    result = memory_recall.decide(PROMPT, pool, terms, "alpha", cfg=old_live)
    expected = [r["entry"]["id"] for r in result["rows"] if r["admitted"]]
    assert expected == [bat.ids.baffle]   # reached through the turn alone
    with bat.db.use_db(bat.snap):
        got = recall_battery.admitted(case, recall_battery.VARIANTS["V4"], recall_battery.case_pool(case),
                                      recall_battery.case_specificity(case))
    assert got == expected
    assert _main("run", "--file", bat.good(), "--db", bat.snap, "--variants", "V4") == 0
    assert f"| M1 | miss | {bat.ids.baffle} | {bat.ids.baffle} HIT | {bat.ids.baffle} | - |" \
        in capsys.readouterr().out


def test_v0_is_analyses_first_two_admitted_rows(bat, monkeypatch, capsys):
    cases = _loaded(bat, bat.good())
    case = cases["S1"]
    with bat.db.use_db(bat.snap):
        pool = recall_battery.case_pool(case)
        rows = memory_recall.analyse(NAV_PROMPT, pool, cfg=memory_tree.RecallConfig(**ROUND4))["rows"]
        got = recall_battery.admitted(case, None, pool, {})
        # V0 runs on its frozen flat-match fields: live floors raised past every score change nothing.
        with monkeypatch.context() as patched:
            for name in ("MIN_BM25", "STRONG_BM25", "MIN_COSINE", "MIN_COMBINED"):
                patched.setattr(memory_recall, name, 99.0)
            assert [r for r in memory_recall.analyse(NAV_PROMPT, pool)["rows"] if r["path"] != "none"] == []
            assert recall_battery.admitted(case, None, pool, {}) == got
    flat = [r["entry"]["id"] for r in rows if r["path"] != "none"]
    assert len(flat) >= 3 and set(flat) == set(bat.ids.navs)   # the cap of 2 is what cuts
    assert got == flat[:2] == [r["entry"]["id"] for r in rows if r["admitted"]][:2]
    assert _main("run", "--file", bat.good(), "--db", bat.snap, "--variants", "V0") == 0
    out = capsys.readouterr().out
    assert f"| S1 | should_show | {bat.ids.navs[0]} |" in out and "### as-built, V0 (floor -)" in out


def test_v0_keeps_the_old_hooks_pool_the_cases_scope_plus_you(bat):
    """Review fix 1 (SIMP-D1-180): V0 (and eval's "old" system) reads the pool the old hook had live, the
    case's scope plus you, unweighted; the tree variants read every scope. GA asks from alpha for the
    simplex_mind memory: V0 cannot see it; G1 asks from simplex_mind, where V0 sees it."""
    cases = _loaded(bat, bat.good())
    case = cases["GA"]
    with bat.db.use_db(bat.snap):
        pool = recall_battery.case_pool(case)
        assert bat.ids.glob in {e["id"] for e in pool}                       # the pool spans every scope
        v0 = recall_battery.admitted(case, None, pool, {})
        g1 = recall_battery.admitted(cases["G1"], None, pool, {})
        alpha_only = recall_battery.admitted(case, None, [e for e in pool if e["scope"] in ("alpha", "you")], {})
    assert bat.ids.glob not in v0 and v0 == alpha_only and bat.ids.glob in g1


def test_refiled_links_only_in_a_temp_copy(bat, monkeypatch, capsys):
    temp = bat.tmp / "system-temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    before = _sha(bat.snap)
    assert _main("run", "--file", bat.good(), "--db", bat.snap, "--tree", "refiled", "--variants", "V4") == 0
    out = capsys.readouterr().out
    assert _sha(bat.snap) == before
    con = sqlite3.connect(bat.snap)
    try:
        assert con.execute("SELECT COUNT(*) FROM memory_node_links WHERE source = 'miss'").fetchone()[0] == 0
    finally:
        con.close()
    assert list(temp.iterdir()) == []                                  # the copy is gone
    assert sorted(p.name for p in bat.snap.parent.iterdir()) == ["memory-snap.db"]   # nothing beside the snapshot
    assert f"| M1 | {bat.ids.baffle} | alpha/internal-baffles (already linked) |" in out
    assert f"| R1 | {bat.ids.navs[2]} | alpha/paint-shop |" in out         # the node the prompt lights
    assert f"| S1 | {bat.ids.navs[0]} | not refiled |" in out              # R9: every node lit by INHERIT alone
    # R9b: a matched node behind brighter unmatched ones. C1 matches only alpha/storage/crates, under the
    # unmatched alpha/storage (0.3); GA's simplex_mind memory matches only simplex_mind/ops/release (0.6 x 0.3
    # at most, another project's root), behind the project's unmatched level-1 nodes at 0.3.
    assert f"| C1 | {bat.ids.crate} | alpha/storage/crates |" in out
    assert f"| GA | {bat.ids.glob} | simplex_mind/ops/release |" in out
    assert f"| G1 | {bat.ids.glob} | simplex_mind/ops/release (already linked) |" in out   # GA linked it first
    assert "## Tree as-built" not in out and "## Tree refiled" in out


def test_no_read_inside_the_run_reaches_the_live_database(bat, monkeypatch, capsys):
    """Piece 2's interface: use_db swaps only loaded memory_db modules, so every
    connection the run opens must be to the snapshot or the temp refiled copy."""
    temp = bat.tmp / "system-temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    path = bat.good()
    seen = []
    real = sqlite3.connect

    def spy(database, *args, **kwargs):
        seen.append(str(database))
        return real(database, *args, **kwargs)
    monkeypatch.setattr(sqlite3, "connect", spy)
    assert _main("run", "--file", path, "--db", bat.snap, "--tree", "as-built,refiled", "--sweep") == 0
    monkeypatch.setattr(sqlite3, "connect", real)

    def target(text):
        text = text[len("file:"):].split("?", 1)[0] if text.startswith("file:") else text
        return Path(text).resolve()
    opened = {target(s) for s in seen}
    assert bat.snap.resolve() in opened
    assert bat.live.resolve() not in opened
    assert all(p == bat.snap.resolve() or temp.resolve() in p.parents for p in opened), opened


def test_candidates_ages_events_from_the_given_now(bat):
    when = datetime.strptime(CASE_AT, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    ids = {e["id"] for e in memory_recall.candidates(set(), "alpha", now=when)}
    assert bat.ids.ev_new in ids and bat.ids.ev_old not in ids
    today = {e["id"] for e in memory_recall.candidates(set(), "alpha")}   # the hook's default: aged from now
    assert bat.ids.ev_new not in today and bat.ids.ev_old not in today
    case = bat.case("E1", "should_show", PROMPT)
    with bat.db.use_db(bat.snap):
        pool = {e["id"] for e in recall_battery.case_pool(case)}
    assert bat.ids.ev_new in pool and bat.ids.ev_old not in pool


def test_the_cli_routes_memory_battery_run(monkeypatch):
    assert cli.COMMANDS[("memory", "battery")] == ("memory.recall_battery", [])
    seen = {}
    fake = types.ModuleType("memory.recall_battery")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "memory.recall_battery", fake)
    assert cli.main(["memory", "battery", "run", "--file", "b.yaml", "--db", "s.db", "--sweep"]) == 0
    assert seen["argv"] == ["run", "--file", "b.yaml", "--db", "s.db", "--sweep"]
