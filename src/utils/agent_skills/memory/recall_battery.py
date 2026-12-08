"""
Tool: Recall Scoring Battery (SIMP-D1-098)
Purpose: Compare recall scorings on frozen, labelled cases. Each case is a
         prompt with its last turns, its tickets in play, its scope and its
         time, and the memories recall must show (must_show) or may show
         (ok_to_show). Every case runs under every chosen variant (named
         memory_tree.RecallConfig values V1-V6, and V0: the old flat recall)
         on a snapshot of memory.db, and a markdown report compares them.

Usage:
    simplex memory battery snapshot [--out PATH]
    simplex memory battery check --file CASES.yaml --db SNAPSHOT
    simplex memory battery run --file CASES.yaml --db SNAPSHOT [--variants V0,V1,...]
                               [--sweep] [--tree as-built,refiled] [--out REPORT.md]

snapshot copies the live memory.db with SQLite's online backup (default
database/memory/battery/memory-<UTC>.db, gitignored). check validates the
battery file against a snapshot and lists every problem in one pass. run checks
first, then decides every case inside memory_db.use_db(snapshot): read-only on
every live database, no model call beyond the local prompt embedding recall
already uses, and byte-identical output for the same inputs. --tree refiled
runs on a temporary copy where each case's must_show memories are also linked
(source 'miss') under the brightest node V4 lit for that case on the snapshot.

Exit codes: 0 done, 1 refused or problems, 2 usage.
"""

import argparse
import contextlib
import hashlib
import sqlite3
import sys
import tempfile
from dataclasses import fields, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

# Every module recall reaches is imported here, before any use_db block:
# use_db swaps DB_PATH only on the memory_db module objects already loaded
# when it opens, so a copy first imported inside the block would read the live
# database (piece 2's review; the fallback imports in memory_recall and
# embed_memory).
try:
    from . import embed_memory, memory_db, memory_recall, memory_tree  # noqa: F401 (embed_memory: loaded first)
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import embed_memory  # noqa: F401
    import memory_db
    import memory_recall
    import memory_tree

try:
    from .. import backup_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import backup_db
try:
    from .._common import connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import connect_db

KINDS = ("miss", "should_show", "short_task", "needs_nothing")
QUIET_KINDS = ("short_task", "needs_nothing")   # quiet when nothing outside must_show/ok_to_show is admitted
REQUIRED = ("id", "kind", "prompt", "turns", "tickets", "scope", "created_at", "must_show", "ok_to_show")
MAX_TURNS = 3
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"   # memory_entries.created_at, UTC
TREES = ("as-built", "refiled")
V0_TAKE = 2   # ruling R3: the old hook showed at most 2
SWEEP_FLOORS = tuple(round(0.50 + 0.05 * i, 2) for i in range(10))   # 0.50 ... 0.95

# The live recall as it was measured until SIMP-D1-172 (round 4, rework 3),
# every field written out so V0-V6 keep their meaning: it never follows the
# live constants (memories #538, #543). Live recall ran V3 at floor 0.55 from
# SIMP-D1-172 and runs V6 since SIMP-D1-173 (memory #547).
_ROUND4 = memory_tree.RecallConfig(
    w_prompt=1.0, w_turns=(0.6, 0.4, 0.25), w_ticket=0.5, terms_per_source=8,
    root_project=1.0, root_you=0.7, root_other=0.6, name_boost=True, inherit=0.3, trickle=0.05, own_full=0.8,
    term_max=0.5,
    w_meaning=0.5, cos_base=0.6, text_base=0.7, imp_step=0.05, show_floor=0.9, unsorted_gate=0.9,
    node_min_terms=1, min_text=0.0, restore_power=0.0,
    max_entries=4, max_chars=4000, max_per_node=2, min_bm25=0.35, strong_bm25=0.6, min_hits=2,
    min_coverage=0.34, strong_coverage=0.4, min_embed_tokens=4, noise_df_share=0.2,
    noise_df_min_pool=20, min_cosine=0.7, min_combined=0.45,
    own_match="capped", text_mode="situation", unsorted_pool="whole", admit_needs_prompt=False)
V0_CFG = _ROUND4   # V0 has no tree setting; its analyse() reads the flat-match fields from this
VARIANTS = {
    "V0": None,   # memory_recall.analyse() over the pool on the prompt alone, the first V0_TAKE admitted
    "V1": replace(_ROUND4, own_match="sum", own_full=3.0, imp_step=0.15, show_floor=0.92, unsorted_gate=0.92,
                  text_mode="prompt", text_base=0.7, terms_per_source=None, max_per_node=None,
                  unsorted_pool="subpool"),
    "V2": replace(_ROUND4, term_max=1.0, text_base=0.4, show_floor=0.65, unsorted_gate=0.65, max_per_node=None),
    "V3": replace(_ROUND4, term_max=1.0),
    "V4": _ROUND4,
    "V5": replace(_ROUND4, admit_needs_prompt=True),
    # V3 at floor 0.55 (live from SIMP-D1-172) with the generic-word fix: a node's keyword match counts in
    # full from three matched terms, a memory regains text^1.5 of what that took from its node, and its score
    # is x min(1, text / 0.1): its own words ramp it down.
    "V6": replace(_ROUND4, term_max=1.0, show_floor=0.55, unsorted_gate=0.55, node_min_terms=3, min_text=0.1,
                  restore_power=1.5),
}
WHAT = {
    "V0": "old flat recall",
    "V1": "round 1, 4a build",
    "V2": "round 2, rework 1",
    "V3": "round 3, rework 2 (live at floor 0.55 from SIMP-D1-172 to SIMP-D1-173)",
    "V4": "round 4, rework 3 (the old live setting, frozen)",
    "V5": "turns pick the branch, admission needs the message",
    "V6": "V3 at floor 0.55, one word no longer lights a node (live since SIMP-D1-173)",
}
REFILE_WITH = "V4"


# --- the battery file -------------------------------------------------------

def _is_time(value) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.strptime(value, TIME_FORMAT)
    except ValueError:
        return False
    return True


def _ids_problem(where: str, key: str, value) -> str:
    """A list of memory ids: text ids, or integer ids from before v7 (the
    frozen cases); check_against_db maps both to the snapshot's stored ids."""
    if not isinstance(value, list) or any(isinstance(v, bool) or not isinstance(v, (int, str)) for v in value):
        return f"{where}: {key} is not a list of memory ids"
    return ""


def _repeated(ids: list) -> list:
    """The ids listed more than once, in the order of their first listing."""
    return [m for n, m in enumerate(ids) if ids.count(m) > 1 and m not in ids[:n]]


def _case(n: int, raw, seen: dict, problems: list):
    """Case n normalised, every problem of it appended; None when it is not a
    mapping. 'checkable' marks a case whose scope, created_at and id lists are
    valid, so its ids are checked against the snapshot even when another of
    its fields has a problem (every problem in one pass)."""
    where = f"case {n}"
    if not isinstance(raw, dict):
        problems.append(f"{where} is not a mapping")
        return None
    if "id" in raw:
        where = f"case {n} ({raw['id']})"
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        problems.append(f"{where} lacks {', '.join(missing)}")
    case_id = str(raw.get("id")) if raw.get("id") is not None else None
    if case_id is not None:
        if case_id in seen:
            problems.append(f"{where}: id {case_id} listed twice (also case {seen[case_id]})")
        else:
            seen[case_id] = n
    if "kind" in raw and raw["kind"] not in KINDS:
        problems.append(f"{where}: kind {raw['kind']!r} is not one of {' | '.join(KINDS)}")
    if "prompt" in raw and (not isinstance(raw["prompt"], str) or not raw["prompt"].strip()):
        problems.append(f"{where}: prompt is not a text")
    turns = raw.get("turns")
    if "turns" in raw and (not isinstance(turns, list) or any(not isinstance(t, str) for t in turns)):
        problems.append(f"{where}: turns is not a list of texts")
    elif "turns" in raw and len(turns) > MAX_TURNS:
        problems.append(f"{where}: turns has {len(turns)} entries; at most {MAX_TURNS}, newest first")
    tickets = raw.get("tickets")
    if "tickets" in raw and (not isinstance(tickets, list) or any(
            not isinstance(t, dict) or not isinstance(t.get("id"), str) for t in tickets)):
        problems.append(f"{where}: tickets is not a list of {{id, title, subject}}")
    checkable = all(k in raw for k in ("scope", "created_at", "must_show", "ok_to_show"))
    scope = raw.get("scope")
    if scope == "global":   # a case written before migration 8 (SIMP-D1-180): the brain's scope then
        scope = memory_db.BRAIN_SCOPE
    if "scope" in raw and (not isinstance(scope, str) or not scope.strip()):
        problems.append(f"{where}: scope is not a text")
        checkable = False
    elif scope == "auto":
        problems.append(f"{where}: scope 'auto' depends on the checkout's branch; name the scope")
        checkable = False
    elif "scope" in raw and scope not in memory_tree.known_scopes():
        # An unknown scope has no tree of its own and weighs every memory as another project's:
        # a quiet case would pass for free.
        problems.append(f"{where}: scope {scope!r} is not a registered scope: one of "
                        f"{', '.join(memory_tree.known_scopes())}")
    created = raw.get("created_at")
    if isinstance(created, datetime):   # an unquoted time: YAML reads it as a datetime
        created = created.strftime(TIME_FORMAT)
    if "created_at" in raw and not _is_time(created):
        problems.append(f"{where}: created_at {raw['created_at']!r} is not 'YYYY-MM-DD HH:MM:SS' (UTC)")
        checkable = False
    for key in ("must_show", "ok_to_show"):
        if key in raw:
            problem = _ids_problem(where, key, raw[key])
            if problem:
                problems.append(problem)
                checkable = False
            else:   # a repeated id would count twice in the recall totals
                for mid in _repeated(raw[key]):
                    problems.append(f"{where}: {key} lists memory {mid} twice")
    if checkable:
        for mid in [m for m in dict.fromkeys(raw["must_show"]) if m in raw["ok_to_show"]]:
            problems.append(f"{where}: memory {mid} is in both must_show and ok_to_show")
    if raw.get("kind") in QUIET_KINDS and raw.get("must_show"):
        problems.append(f"{where}: a {raw['kind']} case must have an empty must_show")
    return {"where": where, "checkable": checkable, "id": case_id, "kind": raw.get("kind"),
            "prompt": raw.get("prompt"), "turns": list(turns) if isinstance(turns, list) else [],
            "tickets": [{"id": t["id"], "title": str(t.get("title") or ""), "subject": str(t.get("subject") or "")}
                        for t in tickets if isinstance(t, dict)] if isinstance(tickets, list) else [],
            "scope": scope, "created_at": created, "must_show": list(raw.get("must_show") or []),
            "ok_to_show": list(raw.get("ok_to_show") or [])}


def load(path: Path):
    """(battery name, [case], [problem]) of a battery file; the file alone."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        return None, [], [f"cannot read {path}: {e}"]
    except yaml.YAMLError as e:
        return None, [], [f"not valid YAML: {e}"]
    if not isinstance(data, dict):
        return None, [], ["the file is not a mapping with battery and cases"]
    problems = []
    name = data.get("battery")
    if not isinstance(name, str) or not name.strip():
        problems.append("lacks battery (the battery's name)")
    raw_cases = data.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        problems.append("lacks cases (a non-empty list)")
        raw_cases = []
    seen, cases = {}, []
    for n, raw in enumerate(raw_cases, 1):
        case = _case(n, raw, seen, problems)
        if case is not None:
            cases.append(case)
    return name, cases, problems


def bring_copy_to_current() -> None:
    """Migrate the memory.db copy use_db has swapped in to the current schema
    (memory_db's migrations; v7 gives a copy taken before it text ids and
    old_id), once, before any id is read. Otherwise the first writer to open
    the copy (memory_tree.link while refiling, hybrid_search while pooling)
    migrates it partway through a run, and integer case ids meet text ids.
    No backup: memory_db backs up only the live file, and this never touches
    it: without a copy in use it refuses (ValueError). Raises RuntimeError
    with memory_db's guidance when a copy with rows meets no machine id."""
    copy = memory_db.copy_in_use()
    if copy is None:
        raise ValueError("no memory.db copy in use: the live database is never migrated here")
    # A folder copy (SIMP-D1-180) is one file per store: each is migrated.
    for path in (memory_tree.folder_stores(copy) if Path(copy).is_dir() else [copy]):
        con = connect_db(str(path))
        con.row_factory = sqlite3.Row          # as memory_db.get_connection runs them, without its WAL switch
        try:
            memory_db.run_migrations(con, memory_db.MIGRATIONS)
        finally:
            con.close()


def check_against_db(cases: list, problems: list) -> None:
    """The memory ids of every case against the database memory_db points at
    (the snapshot under use_db), problems appended. Each id is first mapped
    to the snapshot's stored text id (memory_db's resolver: a frozen case's
    integer id is an id from before v7, found by old_id on a migrated copy),
    in the case itself, so the run compares stored ids; an id that does not
    resolve is kept and reported as not existing. Then: the id exists, it was
    created at or before the case, it is in the recall pool (active and
    unexpired; the pool spans every scope, memory_recall.POOL_SCOPE), its
    importance reaches MIN_IMPORTANCE, and a
    must_show event is not older than EVENT_MAX_AGE_DAYS at the case's time
    (candidates() leaves it out of the pool: a MISS under every variant).
    A folder snapshot is read as one (memory_tree.read_only_db)."""
    con = memory_tree.read_only_db()
    try:
        con.row_factory = sqlite3.Row
        have = {r[1] for r in con.execute("PRAGMA table_info(memory_entries)")}
        authored = "authored_at" if "authored_at" in have else "NULL AS authored_at"
        entries = {r["id"]: dict(r) for r in con.execute(
            f"SELECT id, type, created_at, {authored}, importance, scope FROM memory_entries")}
        for case in cases:
            if not case["checkable"]:
                continue
            if "old_id" in have:   # at v7; a snapshot older than v7 stores the integer ids themselves
                raw = {key: list(case[key]) for key in ("must_show", "ok_to_show")}
                stored = {m: memory_db._resolve_on(con, m) or m for key in raw for m in raw[key]}
                for key in ("must_show", "ok_to_show"):
                    case[key] = [stored[m] for m in raw[key]]
                    # Two forms of one memory (471 and its text id) count twice; _case
                    # already reported a repeat of one form.
                    told = {stored[m] for m in _repeated(raw[key])}
                    for mid in _repeated(case[key]):
                        if mid not in told:
                            problems.append(f"{case['where']}: {key} lists memory {mid} twice")
                told = {stored[m] for m in raw["must_show"] if m in raw["ok_to_show"]}
                for mid in dict.fromkeys(case["must_show"]):
                    if mid in case["ok_to_show"] and mid not in told:
                        problems.append(f"{case['where']}: memory {mid} is in both must_show and ok_to_show")
            when = datetime.strptime(case["created_at"], TIME_FORMAT)
            stale_before = (when - timedelta(days=memory_recall.EVENT_MAX_AGE_DAYS)).strftime(TIME_FORMAT)
            pred_sql, pred_params = memory_db.scope_predicate(memory_recall.POOL_SCOPE)
            visible = {r[0] for r in con.execute(f"SELECT id FROM memory_entries WHERE {pred_sql}", pred_params)}
            for key in ("must_show", "ok_to_show"):
                for mid in case[key]:
                    entry = entries.get(mid)
                    if entry is None:
                        problems.append(f"{case['where']}: {key} memory {mid} does not exist in the snapshot")
                        continue
                    if str(entry["created_at"] or "") > case["created_at"]:
                        problems.append(f"{case['where']}: {key} memory {mid} was created {entry['created_at']}, "
                                        f"after the case ({case['created_at']})")
                    if mid not in visible:
                        problems.append(f"{case['where']}: {key} memory {mid} (scope {entry['scope']}) is not "
                                        f"in the recall pool (inactive or expired)")
                    if (entry["importance"] or 0) < memory_recall.MIN_IMPORTANCE:
                        problems.append(f"{case['where']}: {key} memory {mid} has importance {entry['importance']}, "
                                        f"below MIN_IMPORTANCE {memory_recall.MIN_IMPORTANCE}")
                    decided = memory_recall._decided_at(entry)
                    if key == "must_show" and entry["type"] == "event" and decided < stale_before:
                        problems.append(f"{case['where']}: must_show memory {mid} is an event from {decided}, more "
                                        f"than EVENT_MAX_AGE_DAYS ({memory_recall.EVENT_MAX_AGE_DAYS}) before the "
                                        f"case: never in the pool")
    finally:
        con.close()


def check(path: Path):
    """(battery name, cases, problems): the file, then its ids against the
    database memory_db points at."""
    name, cases, problems = load(path)
    if cases:
        check_against_db(cases, problems)
    return name, cases, problems


# --- one case under one variant ---------------------------------------------

def _embedder():
    """The prompt embedding, once per prompt for the whole run;
    memory_recall._prompt_embedding resolved at call time (monkeypatchable)."""
    cache = {}

    def embed(text):
        if text not in cache:
            cache[text] = memory_recall._prompt_embedding(text)
        return cache[text]
    return embed


def case_pool(case: dict) -> list:
    """The hook's pool as it stood at the case's time: candidates() over every
    scope (memory_recall.POOL_SCOPE; the case's scope orders it in decide),
    aged from created_at, minus every entry created after it."""
    when = datetime.strptime(case["created_at"], TIME_FORMAT).replace(tzinfo=timezone.utc)
    pool = memory_recall.candidates(set(), memory_recall.POOL_SCOPE, now=when)
    return [e for e in pool if str(e.get("created_at") or "") <= case["created_at"]]


def case_specificity(case: dict) -> dict:
    """The situation's term specificity for the case's scope, as replay_situation computes it."""
    return memory_tree.term_specificity(case["scope"])


def decide(case: dict, cfg, pool: list, specificity: dict, embed=None) -> dict:
    """memory_recall.decide() for the case under `cfg` (a RecallConfig), with
    the scopes the case's prompt and turns name (memory_tree.named_scopes)."""
    terms = memory_tree.situation(case["prompt"], case["turns"], case["tickets"], specificity, cfg=cfg)
    return memory_recall.decide(case["prompt"], pool, terms, case["scope"], embed=embed, cfg=cfg,
                                named=memory_tree.named_scopes([case["prompt"], *case["turns"]]))


class EmbeddingUnavailable(RuntimeError):
    """A decision ran without the prompt embedding (the local model failed to
    load): every variant would score on keywords alone, so the run stops."""


def decision(case: dict, cfg, pool: list, specificity: dict, embed=None):
    """(admitted memory ids in order, embed state): under a RecallConfig
    through decide(); under None (V0) analyse() on the prompt alone, its rows
    with a path in its own order, the first V0_TAKE. The embed state is
    decide()'s or analyse()'s: 'ran', 'unavailable' or 'skipped...'."""
    ids, state, _ = _decision_lit(case, cfg, pool, specificity, embed)
    return ids, state


def _decision_lit(case: dict, cfg, pool: list, specificity: dict, embed=None):
    """decision() and what the walk routed, from decide(): {"lit": [(path, own
    match)] brightest first, "unsorted_open": whether the unsorted tier opened,
    "unsorted": the pool ids in the unsorted tier (under an unsorted node, a
    root only, or unfiled)}. V0 walks no tree: nothing lit, the tier closed;
    it reads only the case's scope plus you of the pool."""
    if cfg is None:
        # V0 keeps the pool the old hook had live: the case's scope plus you, unweighted (review fix 1).
        seen = memory_db.visible_scopes(case["scope"])
        pool = [e for e in pool if seen is None or e.get("scope") in seen]
        result = memory_recall.analyse(case["prompt"], pool, embed=embed, cfg=V0_CFG)
        return ([r["entry"]["id"] for r in result["rows"] if r["path"] != "none"][:V0_TAKE], result["embed"],
                {"lit": [], "unsorted_open": False, "unsorted": []})
    result = decide(case, cfg, pool, specificity, embed)
    return ([r["entry"]["id"] for r in result["rows"] if r["admitted"]], result["embed"],
            {"lit": [(n["path"], n["own"]) for n in result["lit"]], "unsorted_open": result["unsorted_open"],
             "unsorted": [r["entry"]["id"] for r in result["rows"] if r["tier"] == "unsorted"]})


def admitted(case: dict, cfg, pool: list, specificity: dict, embed=None) -> list:
    """decision()'s admitted ids."""
    return decision(case, cfg, pool, specificity, embed)[0]


def _embedded(case: dict, variant: str, state: str) -> None:
    """Raise EmbeddingUnavailable when a decision had no prompt embedding; a
    skipped embedding (a short prompt) is the hook's normal path."""
    if state == "unavailable":
        raise EmbeddingUnavailable(f"case {case['id']} under {variant}: the prompt embedding is unavailable "
                                   f"(the local model {embed_memory.LOCAL_EMBEDDING_MODEL} did not load); "
                                   f"every variant would score on keywords alone. Nothing written")


def _points(name: str, sweep: bool) -> list:
    """(floor, cfg) a variant runs at: its own floor first; with sweep also
    every SWEEP_FLOORS floor (unsorted_gate set to the floor). V0: one point."""
    cfg = VARIANTS[name]
    if cfg is None:
        return [(None, None)]
    points = [(cfg.show_floor, cfg)]
    if sweep:
        points += [(f, replace(cfg, show_floor=f, unsorted_gate=f)) for f in SWEEP_FLOORS
                   if round(f, 2) != round(cfg.show_floor, 2)]
    return points


def run_tree(cases: list, variants: list, sweep: bool, embed, with_lit: bool = False) -> dict:
    """{variant: [(floor, [admitted ids per case])]} on the database memory_db
    points at, the variant's own floor first. With `with_lit` (opt-in, the
    recall eval's route recall, SIMP-D1-161) each point is (floor, [admitted
    ids per case], [what the walk routed per case, _decision_lit's dict]); the
    admitted ids are the same."""
    prepared = [(case, case_pool(case), case_specificity(case)) for case in cases]
    out = {}
    for name in variants:
        out[name] = []
        for floor, cfg in _points(name, sweep):
            per_case, lit = [], []
            for case, pool, spec in prepared:
                ids, state, paths = _decision_lit(case, cfg, pool, spec, embed)
                _embedded(case, name, state)
                per_case.append(ids)
                lit.append(paths)
            out[name].append((floor, per_case, lit) if with_lit else (floor, per_case))
    return out


def lit_nodes(cases: list, embed) -> dict:
    """{case id: [(lit node path, own match), brightest first]} under REFILE_WITH."""
    cfg = VARIANTS[REFILE_WITH]
    out = {}
    for case in cases:
        result = decide(case, cfg, case_pool(case), case_specificity(case), embed)
        _embedded(case, REFILE_WITH, result["embed"])
        out[case["id"]] = [(n["path"], n["own"]) for n in result["lit"]]
    return out


def _entry_scope(entry_id: str):
    """The scope of a memory in the copy memory_db points at (its store's row), None when it is not there."""
    loc = memory_db.locate_entry(entry_id)
    return loc["scope"] if loc else None


def refile(cases: list, lit: dict) -> list:
    """Link each case's must_show memories (source 'miss') under the
    brightest of its lit nodes that matched the situation (own match > 0)
    and that the memory may link under (memory_tree's scope rule,
    check_link), through memory_tree.link. A node lit by inheritance alone is
    skipped (rulings R9, R9b): an unmatched level-1 node at INHERIT is
    brighter than a matched child under it, or than a matched node under
    another root behind the project's. No such node: the memory is not refiled.
    [(case id, memory id, path or None, already linked)]."""
    out = []
    for case in cases:
        for mid in case["must_show"]:
            placed, existing = None, False
            scope = _entry_scope(mid)
            target = next((path for path, own in lit.get(case["id"], [])
                           if own > 0 and memory_tree.check_link(scope, path) is None), None)
            if target is not None:
                result = memory_tree.link(mid, target, source="miss")
                if result["success"]:
                    placed, existing = target, bool(result.get("existing"))
            out.append((case["id"], mid, placed, existing))
    return out


def run(name: str, cases: list, db: Path, variants: list, trees: list, sweep: bool, file_sha: str) -> str:
    """Every case under every variant on every tree; the markdown report."""
    embed = _embedder()
    results, refiled = {}, None
    with memory_db.use_db(db):
        if "as-built" in trees:
            results["as-built"] = run_tree(cases, variants, sweep, embed)
        lit = lit_nodes(cases, embed) if "refiled" in trees else {}
    if "refiled" in trees:
        # The refiled tree lives in a temporary copy, never beside the snapshot.
        with tempfile.TemporaryDirectory(prefix="simplex-battery-") as tmp:
            copy = Path(tmp) / "refiled.db"
            if Path(db).is_dir():       # a folder snapshot: a folder of store copies (SIMP-D1-180)
                copy = Path(tmp) / "refiled"
                for store in memory_tree.folder_stores(db):
                    backup_db.backup_one(store, copy / store.name)
            else:
                backup_db.backup_one(Path(db), copy)
            with memory_db.use_db(copy):
                refiled = refile(cases, lit)
                results["refiled"] = run_tree(cases, variants, sweep, embed)
    return report(name, cases, db, file_sha, variants, trees, sweep, results, refiled)


# --- the report -------------------------------------------------------------

def _sha256(path: Path) -> str:
    """The SHA-256 of a file; of a folder snapshot of the stores (SIMP-D1-180)
    one stable digest over its store files: each '<name>:<file digest>' line
    in name order."""
    if Path(path).is_dir():
        digest = hashlib.sha256()
        for store in sorted(Path(path).glob("*.db")):
            digest.update(f"{store.name}:{_sha256(store)}\n".encode("utf-8"))
        return digest.hexdigest()
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _live_target(path) -> str:
    """Why `path` may not be written (a snapshot or a report): the memory
    database memory_db points at, or memory_db.live_store_refusal's reasons
    (every live store of either layout, SIMP-D1-180); "" when it may."""
    if Path(path).resolve() == Path(memory_db.DB_PATH).resolve():
        return f"is the live memory database ({Path(memory_db.DB_PATH).resolve()})"
    return memory_db.live_store_refusal(path)


def _cell(text) -> str:
    return str(text).replace("|", "\\|")


def _ids(ids) -> str:
    return ", ".join(str(i) for i in ids) or "-"


def _floor(floor) -> str:
    return "-" if floor is None else f"{floor:.2f}"


def _table(head: list, rows: list) -> list:
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return lines


def _noise(case: dict, ids: list) -> list:
    wanted = set(case["must_show"]) | set(case["ok_to_show"])
    return [i for i in ids if i not in wanted]


def _scores(cases: list, per_case: list) -> dict:
    """recall hits/total, noise per message, quiet kept quiet n/N, short tasks admitting."""
    hits = sum(1 for case, ids in zip(cases, per_case) for m in case["must_show"] if m in ids)
    total = sum(len(case["must_show"]) for case in cases)
    noise = sum(len(_noise(case, ids)) for case, ids in zip(cases, per_case))
    quiet = [(case, ids) for case, ids in zip(cases, per_case) if case["kind"] in QUIET_KINDS]
    kept = sum(1 for case, ids in quiet if not _noise(case, ids))
    short = [case["id"] for case, ids in zip(cases, per_case) if case["kind"] == "short_task" and ids]
    return {"recall": f"{hits} / {total}", "noise": f"{noise / len(cases):.2f}" if cases else "0.00",
            "quiet": f"{kept} / {len(quiet)}", "short": ", ".join(short) or "-"}


def report(name: str, cases: list, db: Path, file_sha: str, variants: list, trees: list, sweep: bool,
           results: dict, refiled) -> str:
    kinds = ", ".join(f"{k} {sum(1 for c in cases if c['kind'] == k)}" for k in KINDS)
    lines = [f"# Recall battery: {_cell(name)}", ""]
    lines += _table(["field", "value"], [
        ["battery", name],
        ["snapshot", Path(db).resolve().as_posix()],
        ["snapshot SHA-256", _sha256(Path(db))],
        ["battery file SHA-256", file_sha],
        ["cases", f"{len(cases)} ({kinds})"],
        ["variants", ", ".join(variants)],
        ["trees", ", ".join(trees)],
        ["prompt embedding", f"{embed_memory.LOCAL_EMBEDDING_MODEL} (local fastembed); a run where it does not "
                             f"load is refused"],
        ["sweep", (f"floors {SWEEP_FLOORS[0]:.2f} to {SWEEP_FLOORS[-1]:.2f} step 0.05, unsorted_gate = floor, "
                   f"plus each variant's own floor") if sweep else "off"],
    ])
    for tree in trees:
        lines += ["", f"## Tree {tree}"]
        if tree == "refiled":
            lines += ["", f"### Refiling: must_show memories linked (source miss) under the brightest node "
                          f"{REFILE_WITH} lit on the as-built tree", ""]
            rows = [[cid, mid, "not refiled" if path is None else
                     (f"{path} (already linked)" if existing else path)] for cid, mid, path, existing in refiled]
            lines += _table(["case", "memory", "linked under"], rows) if rows else ["No must_show memories."]
        for variant in variants:
            floor, per_case = results[tree][variant][0]
            lines += ["", f"### {tree}, {variant} (floor {_floor(floor)})", ""]
            rows = []
            for case, ids in zip(cases, per_case):
                verdicts = ", ".join(f"{m} {'HIT' if m in ids else 'MISS'}" for m in case["must_show"]) or "-"
                rows.append([case["id"], case["kind"], _ids(case["must_show"]), verdicts, _ids(ids),
                             _ids(_noise(case, ids))])
            lines += _table(["id", "kind", "must_show", "HIT/MISS per id", "admitted (ids)", "noise (ids)"], rows)
        lines += ["", f"### {tree}, summary", ""]
        rows = []
        for variant in variants:
            floor, per_case = results[tree][variant][0]
            s = _scores(cases, per_case)
            rows.append([variant, _floor(floor), s["recall"], s["noise"], s["quiet"], s["short"]])
        lines += _table(["variant", "floor", "must-show recall (hits / total)", "noise per message",
                         "quiet cases kept quiet (n / N)", "short task admitting (case ids)"], rows)
        if sweep:
            for variant in variants:
                lines += ["", f"### {tree}, {variant}, floor sweep", ""]
                rows = []
                for floor, per_case in sorted(results[tree][variant], key=lambda p: -1 if p[0] is None else p[0]):
                    s = _scores(cases, per_case)
                    rows.append([_floor(floor), s["recall"], s["noise"], s["quiet"]])
                lines += _table(["floor", "recall", "noise per message", "quiet kept quiet"], rows)
    lines += ["", "## Appendix: the variants", "",
              f"V0 ({WHAT['V0']}) walks no tree: memory_recall.analyse(prompt, pool) on the prompt alone, "
              f"the first {V0_TAKE} rows whose path is not none (ruling R3), at V4's flat-match fields "
              f"(column V4). In a floor sweep a variant runs with show_floor and unsorted_gate both set to the "
              f"floor and every other field as below.", "",
              "Known limit: memory_db.scope_predicate compares expires_at with the run date, not the case's "
              "time, so a memory that expires after a case drops out of its pool once that date has passed.", ""]
    names = [n for n in VARIANTS if VARIANTS[n] is not None]
    rows = [["what it is"] + [WHAT[n] for n in names]]
    rows += [[f.name] + [repr(getattr(VARIANTS[n], f.name)) for n in names] for f in fields(memory_tree.RecallConfig)]
    lines += _table(["field"] + names, rows)
    return "\n".join(lines) + "\n"


# --- the commands -----------------------------------------------------------

def _problems(path: Path, problems: list) -> int:
    print(f"ERROR {len(problems)} problem(s) in {path}:")
    for problem in problems:
        print(f"  {problem}")
    return 1


def cmd_snapshot(out) -> int:
    """The combined layout: one file. The split layout (SIMP-D1-180): a
    folder of store copies, each <folder>/<scope>.db, the form use_db(folder)
    reads, so check and run take it as --db."""
    live = Path(memory_db.DB_PATH)
    split = memory_db.layout() == memory_db.SPLIT
    if out is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = memory_tree.memory_home() / "battery" / (f"memory-{stamp}" if split else f"memory-{stamp}.db")
    out = Path(out)
    refused = _live_target(out)
    if refused:
        print(f"ERROR {out} {refused}; a snapshot is a copy")
        return 1
    if out.exists():
        print(f"ERROR {out} already exists; a snapshot never overwrites")
        return 1
    sources = [(scope, Path(path)) for scope, path in memory_db.stores()] if split else [(None, live)]
    sources = [(scope, path) for n, (scope, path) in enumerate(sources)
               if path not in [p for _, p in sources[:n]]]          # each file once
    if not sources or not all(path.is_file() for _, path in sources):
        print(f"ERROR no memory database at {live}")
        return 1
    try:
        for scope, path in sources:
            copy = out / f"{scope}.db" if split else out
            backup_db.backup_one(path, copy)
            # A frozen file: out of WAL mode, a read-only open leaves no -wal/-shm beside it.
            con = connect_db(str(copy))
            try:
                con.execute("PRAGMA journal_mode=DELETE")
            finally:
                con.close()
    except sqlite3.Error as e:
        print(f"ERROR snapshot failed: {type(e).__name__}: {e}")
        return 1
    print(f"snapshot: {out}")
    return 0


def _list_arg(text: str, allowed, what: str):
    """The comma-separated names in `text`, each once, or raises ValueError."""
    names = []
    for item in (text or "").split(","):
        item = item.strip()
        if not item:
            continue
        if item not in allowed:
            raise ValueError(f"unknown {what} '{item}': one of {', '.join(allowed)}")
        if item not in names:
            names.append(item)
    if not names:
        raise ValueError(f"no {what} given")
    return names


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The recall scoring battery: frozen labelled cases under named "
                                             "recall settings, on a snapshot of memory.db (SIMP-D1-098)")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("snapshot", help="copy the live memory.db with SQLite's online backup (split into "
                                        "stores: a folder of store copies)")
    p.add_argument("--out", type=Path, help="the copy (default: database/memory/battery/memory-<UTC>.db, or the "
                                            "folder memory-<UTC> for stores); never an existing file or the live "
                                            "database")
    on_snapshot = argparse.ArgumentParser(add_help=False)
    on_snapshot.add_argument("--file", type=Path, required=True, help="the battery file (YAML)")
    on_snapshot.add_argument("--db", type=Path, required=True,
                             help="the snapshot of memory.db (a file, or a folder of store copies)")
    sub.add_parser("check", parents=[on_snapshot], help="validate a battery file against a snapshot")
    p = sub.add_parser("run", parents=[on_snapshot], help="run every case under every variant, write the report")
    p.add_argument("--variants", default=",".join(VARIANTS),
                   help=f"comma-separated, of {', '.join(VARIANTS)} (default: all)")
    p.add_argument("--sweep", action="store_true",
                   help="also run V1-V6 at floors 0.50 to 0.95 step 0.05, unsorted_gate = floor")
    p.add_argument("--tree", default="as-built", help=f"comma-separated, of {', '.join(TREES)} (default: as-built)")
    p.add_argument("--out", type=Path, help="the report file (default: stdout)")
    args = ap.parse_args(argv)

    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (snapshot, check, run)", file=sys.stderr)
        return 2
    if args.command == "snapshot":
        return cmd_snapshot(args.out)
    if args.command == "run" and args.out is not None:
        # The report never overwrites its own inputs or the live database.
        taken = {Path(args.db).resolve(): "the --db snapshot", Path(memory_db.DB_PATH).resolve(): "the live memory.db",
                 Path(args.file).resolve(): "the battery file"}
        if args.out.resolve() in taken:
            print(f"ERROR --out {args.out} is {taken[args.out.resolve()]}; the report goes to another file")
            return 2
        if Path(args.db).is_dir() and Path(args.db).resolve() in args.out.resolve().parents:   # F38
            print(f"ERROR --out {args.out} is inside the --db snapshot folder; the report goes to another file")
            return 2
        refused = _live_target(args.out)       # every live store of either layout (SIMP-D1-180)
        if refused:
            print(f"ERROR --out {args.out} {refused}; the report goes to another file")
            return 2
    if args.command == "run":
        try:
            chosen = _list_arg(args.variants, tuple(VARIANTS), "variant")
            chosen_trees = _list_arg(args.tree, TREES, "tree")
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        variants = [v for v in VARIANTS if v in chosen]   # name order
        trees = [t for t in TREES if t in chosen_trees]
    with contextlib.ExitStack() as stack:
        try:
            stack.enter_context(memory_db.use_db(args.db))
        except ValueError as e:
            print(f"ERROR {e}")
            return 2
        try:
            bring_copy_to_current()   # before any case id is mapped (check, then run)
        except (RuntimeError, sqlite3.Error) as e:
            print(f"ERROR {args.db} could not be brought to the current schema: {e}")
            return 1
        name, cases, problems = check(args.file)
    if problems:
        return _problems(args.file, problems)
    if args.command == "check":
        print(f"ok: {len(cases)} cases")
        return 0
    try:
        text = run(name, cases, args.db, variants, trees, args.sweep, _sha256(args.file))
    except EmbeddingUnavailable as e:
        print(f"ERROR {e}")
        return 1
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"report: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
