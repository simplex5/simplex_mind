"""
Tool: Recall Evaluation (SIMP-D1-155)
Purpose: Measure whether recall with the memory tree shows memories more
         relevant to the user's real messages than today's recall. `sample`
         freezes a stratified sample of the user's real messages from
         conversation_history.db; `pool` runs every recall system on each of
         them, on copies of memory.db (one without a tree, one or more with
         one), and pools what they show with the top of a plain search, so a
         judge can later rate every pooled memory without a database.

Usage:
    simplex memory eval sample [--n 150] [--since 2026-10-01] [--seed 1] [--out PATH]
    simplex memory eval pool --sample FILE --db NOTREE_COPY --tree-db [NAME=]TREE_COPY [--tree-db ...]
                             [--sweep] [--out PATH]
    simplex memory eval merge --pool LABEL=FILE --pool LABEL=FILE [--pool LABEL=FILE] --id-map COPY [--out PATH]
    simplex memory eval judge --pool FILE --model MODEL --effort EFFORT [--budget-usd 10]
                              [--per-call-usd 0.30] [--limit N] [--out PATH] [--dry-run]
    simplex memory eval report --pool FILE --judged FILE [--check FILE] [--out-dir DIR]
                               [--tree-note [NAME=]TEXT ...] [--reference SYSTEM] [--open]

sample reads conversation_history.db and hooks.db read-only and keeps the user
messages the memory recall hook would see (task notifications, harness prompts, slash
commands and harness rows dropped; short messages kept), each exact text once.
Each message's scope is the one recall used, or would have used: the scope the
memory-recall hook logged for it in hooks.db recall_log, else the session's
SessionStart stamp, else the registered project whose transcript folder holds
the session, else the project whose branch: is the message's git branch, else
simplex_mind. Default output: database/memory/eval/sample-<UTC>.json (gitignored).

pool runs on copies only (memory_db.use_db): --db must hold no memory tree,
every --tree-db must hold one. --tree-db repeats (SIMP-D1-161, ruling R6): a
bare PATH (at most one) gives tree:V1 ... tree:V6, a NAME=PATH (NAME
[a-z0-9]+, unique) gives tree.NAME:V1 ... tree.NAME:V6, so several trees are
measured in one pool and one judge run. Systems: old (V0) and today (V4, the
old live config, frozen since SIMP-D1-172) on --db; the tree systems on each
--tree-db; with --sweep every other floor too, named <system>@<floor>. For every tree system and message
the pool records `routed` (rulings R5, R7, R8): the pooled memories linked
under a node the walk lit with an own match above 0, read from that tree copy
(a node lit by inherited strength alone routes nothing), and, when that system
opened the unsorted tier for the message, every pooled memory in it (under
<scope>/unsorted, or unfiled: the tree's default route). A message the memory-recall hook skips (empty, a
slash command, under MIN_PROMPT_WORDS words) shows nothing under any system,
as live (ruling R5), and is marked hook_skipped; its plain search still
fills the pool. No model call beyond the local prompt embedding recall
already uses; byte-identical output for the same inputs apart from created_at.
Default output: pool-<UTC>.json beside the sample.

merge (SIMP-D1-188) makes one pool of the 2 or 3 pools that two codes built
on one sample (today's recall on a copy from before v7, the memory split's on
that copy migrated, and split), given oldest first as LABEL=FILE (LABEL
[a-z0-9-]+, not 'tree'). Every id in every pool is mapped to the text id the
--id-map copy (v7 or later, its old_id column) stores, a text id to itself;
the systems are renamed <LABEL>:<system> with `side` added (old:today,
new:tree:V6, new-split:tree:V6@0.55 ...); a message's search is the sides'
searches joined, the old side's first, and its pool every side's pool joined,
oldest written first in the id-map copy, so a memory several sides showed is
rated once. memories holds each pooled entry as the newest side (the last
--pool) has it; db, tree_db and tree_dbs are the newest side's, and `sides`
names each side's pool and copies. Refused, nothing written: the pools'
samples differ, their message lists or orders differ, a message the hook
skips on one side and not on another, an --out that exists or is a live
store, an id the id-map copy does not hold (the first 10 and the count
named). The merged pool goes to judge and report as any pool. Default
output: pool-merged-<UTC>.json beside the first pool.

judge SPENDS MONEY: one configured headless CLI call per message (call_judge via headless_llm.py), the
model and effort always named (never xhigh or max, Haiku never below high), the
API key removed so the user's login pays, each call capped by --per-call-usd and
the run by --budget-usd (an unknown cost counts as the full per-call cap). The
judge sees one message, its last turns (a turn over 1,400 characters cut to
its head and tail, ruling R7) and its pooled memories shuffled under local
labels M1..Mk, never a memory id or a system name (ruling R3), and rates each
0, 1 or 2. The output is written after every message; a rerun with the
same --out, pool, model and effort skips what is judged, except a message
that failed over the per-call cap, judged again when this --per-call-usd is
higher than the cap it failed under (ruling R17). --dry-run calls
nothing and prints the size and a cost estimate. Default output:
judged-<model>-<effort>-<UTC>.json beside the pool.

report is read-only on its inputs: the metrics per system with bootstrap
intervals, the paired difference of each tree system against today (or the
system --reference names: by default today when the pool has it, else
old:tree:V6, else refused naming the choices; a merged pool has no today), route
recall for the tree systems (the needed memories the tree routed,
from `routed`; "–" for a pool without it), the floor
sweep (every point with the same intervals and difference, ruling R13; the
best own-floor system and sweep point per tree family; a rate
over fewer than 10 messages shows its count, ruling R15), the metrics per scope, and with --check the agreement of two judges;
and a second signal with no model: the memories the agent fetched itself right
after a message (conversation_history.db and hooks.db, read-only), and the share
of them each system showed. Written as recall-eval.md and the self-contained
page recall-comparison.html (no network) into --out-dir, default the pool's
folder. The provenance names every tree copy with its system family (tree:,
tree.NAME:), path and sha256; --tree-note repeats, NAME=TEXT for the copy
given as NAME=PATH, TEXT for the bare one (or a pool's only copy). In a
merged pool each side's tree systems are a family of their own
(<LABEL>:tree:, <LABEL>:tree.NAME:): the sweep, the best own-floor lines and
route recall are per side, and a side's copy takes --tree-note <LABEL>:=TEXT
or <LABEL>:NAME=TEXT; <LABEL>:today and <LABEL>:old are plain systems.

Exit codes: 0 done, 1 refused or stopped, 2 usage.
"""

import argparse
import json
import math
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# Every module recall and the plain search reach is imported here, before any
# use_db block (recall_battery's header: a module first imported inside the
# block reads the live database).
try:
    from . import embed_memory, memory_db, memory_recall, memory_tree  # noqa: F401 (embed_memory: loaded first)
    from . import hook_state, hybrid_search, recall_battery, semantic_search  # noqa: F401
    from . import distiller
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import distiller
    import embed_memory  # noqa: F401
    import memory_db
    import memory_recall  # noqa: F401
    import memory_tree
    import hook_state
    import hybrid_search
    import recall_battery
    import semantic_search  # noqa: F401

try:
    from .. import _common, headless_llm, project_resolver
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import _common
    import headless_llm
    import project_resolver

DEFAULT_N = 150
DEFAULT_SINCE = "2026-10-01"   # ruling R1 (memory #505)
DEFAULT_SEED = 1
MIN_PER_SCOPE = 10             # each scope gets at least this many, when it has them
MAX_TURNS = 3
SEARCH_TAKE = 10               # the plain search's top, pooled only (ruling R2)
PROGRESS_EVERY = 10
NOTREE_VARIANTS = (("V0", "old"), ("V4", "today"))
TREE_NAME = re.compile(r"[a-z0-9]+")
# A tree system's family: "tree:" for the bare --tree-db, "tree.NAME:" for NAME=PATH; in a
# merged pool each side's own, "<side>:tree:" and "<side>:tree.NAME:" (SIMP-D1-188).
TREE_FAMILY = re.compile(r"^(?:([a-z0-9-]+):)?tree(?:\.([a-z0-9]+))?:")
SIDE_LABEL = re.compile(r"[a-z0-9-]+")   # merge --pool LABEL=FILE; 'tree' is refused (it reads as a family)


def tree_label(name: str) -> str:
    """The db label and system prefix of a tree copy: 'tree' for the bare one,
    'tree.NAME' for NAME=PATH (ruling R6)."""
    return f"tree.{name}" if name else "tree"


def tree_variants(name: str = "") -> tuple:
    return tuple((v, f"{tree_label(name)}:{v}") for v in ("V1", "V2", "V3", "V4", "V5", "V6"))


def tree_family(system: str):
    """'tree:' or 'tree.NAME:' for a tree system (sweep points included), with
    its side's '<side>:' before it in a merged pool, else None."""
    m = TREE_FAMILY.match(system or "")
    return m.group(0) if m else None


TREE_VARIANTS = tree_variants("")
STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
# A message that opens with a bare harness-style tag (<system-reminder>,
# <command-name>, ...). A tag with attributes (<pasted_content id="...">) is
# the user's own paste and is kept.
LEADING_TAG = re.compile(r"<[A-Za-z][A-Za-z0-9_-]*>")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _ro(path: Path) -> sqlite3.Connection:
    """Read-only: a database file, or a folder copy of the memory stores
    (SIMP-D1-180) read as one (memory_tree.read_only_db)."""
    if Path(path).is_dir():
        return memory_tree.read_only_db(path)
    return _common.connect_db(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


def _copy_exists(path) -> bool:
    """True for a memory copy that is there: a file, or a folder holding store files."""
    path = Path(path)
    if str(path) in ("", "."):
        return False
    return path.is_file() or (path.is_dir() and bool(memory_tree.folder_stores(path)))


# --- sample: which messages ---------------------------------------------------

# User-role rows the harness writes that conversation_db.is_harness_row does not
# know: a compaction summary (ruling R11), the nudge after a reply with no
# visible output and an attached image's source note (ruling R18), and, read in
# the stored history on 2026-10-23, a skill's instructions loaded behind a slash
# command and a background process's watch-pattern notice. The nudge never
# reaches the UserPromptSubmit hooks: E130's row of 2026-10-21 has no
# protocol_gate or memory_recall event in hooks.db.
HARNESS_TEXT_PREFIXES = (_common.COMPACTION_SUMMARY_PREFIX,
                         "[Your previous response had no visible output.", "[Image: source: ",
                         "[IMPORTANT: The user has invoked ", "[IMPORTANT: Background process ")


def harness_written(text: str) -> bool:
    """True for a harness-written row that is not the user's words: a compaction
    summary, a no-visible-output nudge, an image source note, a loaded skill's
    instructions or a watch-pattern notice (HARNESS_TEXT_PREFIXES; rulings R11,
    R18)."""
    return (text or "").lstrip().startswith(HARNESS_TEXT_PREFIXES)


def hook_skips(text: str) -> bool:
    """True for a user text row the memory recall hook never sees as the user's words:
    empty, a slash command (memory_recall.main's own test), a task notification
    or harness prompt (hook_state), a harness row (conversation_db.is_harness_row:
    local-command caveats, command names, reminders), a harness-written row
    (harness_written) or a bare leading tag.
    Short messages are kept: a 'continue' is a case where nothing should show."""
    _, cdb = memory_tree._conversation_modules()
    prompt = (text or "").strip()
    return (not prompt or prompt.startswith("/") or hook_state.is_task_notification(prompt)
            or hook_state.is_harness_prompt(prompt) or cdb.is_harness_row(prompt) or harness_written(prompt)
            or LEADING_TAG.match(prompt) is not None)


def _stamped_projects() -> dict:
    """{session id: project} from every SessionStart stamp in hooks.db, read-only;
    only stamps that name a registered project."""
    db = Path(hook_state.DB_PATH)
    if not db.is_file():
        return {}
    con = _ro(db)
    try:
        rows = con.execute("SELECT session_id, state FROM hook_session_state WHERE hook = ?",
                           (hook_state.SESSION_HOOK,)).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    out = {}
    for sid, state in rows:
        try:
            project = (json.loads(state) or {}).get("project")
        except (ValueError, AttributeError):
            continue
        if project and project_resolver.is_valid_project_name(project):
            out[sid] = project
    return out


def _folder_projects(con) -> dict:
    """{transcript file name: project} for the sessions that ran in a registered
    project's own folder: ingest_state's directory key of the file is one of the
    project's transcript folders (conversation_ingest's own discovery). The
    brain's folder maps to no project; a file name found under two projects is
    left out."""
    ingest, _ = memory_tree._conversation_modules()
    brain = Path(ingest._REPO_ROOT).resolve()
    keys = {}
    projects = project_resolver.load_projects()
    for name in sorted(projects):
        raw = projects[name].get("path")
        if not raw:
            continue
        path = Path(str(raw)).expanduser().resolve()
        if path == brain:
            continue
        for folder in ingest._transcript_dirs_for(path):
            keys.setdefault(ingest._dir_key(str(Path(folder) / "x.jsonl")), name)
    try:
        rows = con.execute("SELECT file_name, source_dir FROM ingest_state").fetchall()
    except sqlite3.Error:
        return {}
    found = {}
    for file_name, source_dir in rows:
        if source_dir in keys:
            found.setdefault(file_name, set()).add(keys[source_dir])
    return {f: next(iter(p)) for f, p in found.items() if len(p) == 1}


def _logged_scopes() -> dict:
    """{session id: [(prompt_excerpt, scope)]} from hooks.db recall_log rows that
    carry the scope the hook resolved, read-only, oldest first."""
    db = Path(hook_state.DB_PATH)
    if not db.is_file():
        return {}
    con = _ro(db)
    try:
        rows = con.execute("SELECT session_id, prompt_excerpt, scope FROM recall_log "
                           "WHERE scope IS NOT NULL AND scope != '' ORDER BY id").fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    out = {}
    for sid, excerpt, scope in rows:
        out.setdefault(sid, []).append((excerpt, scope))
    return out


def _logged_scope(logged: dict, session_id: str, prompt: str):
    """The scope the live hook logged for this prompt (same session, the
    excerpt the start of the prompt: _same_prompt), or None."""
    for excerpt, scope in logged.get(memory_recall.sanitize_session_id(session_id), []):
        if _same_prompt(excerpt, prompt):
            return scope
    return None


def _branch_projects() -> dict:
    """{git branch: project} from projects.yaml's branch: keys."""
    projects = project_resolver.load_projects()
    return {cfg["branch"]: name for name, cfg in sorted(projects.items()) if cfg.get("branch")}


def candidates(since: str) -> list:
    """The user messages since `since` that recall would see, oldest first
    (timestamp, then uuid), each exact text once (the earliest kept), each
    with its scope: the one the live hook logged for it in recall_log when
    there is one (F1), else rebuilt from stamp, folder and branch."""
    _, cdb = memory_tree._conversation_modules()
    db = Path(cdb.DB_PATH)
    if not db.is_file():
        raise FileNotFoundError(f"no conversation history at {db}")
    stamps, branches, logged = _stamped_projects(), _branch_projects(), _logged_scopes()
    con = _ro(db)
    try:
        folders = _folder_projects(con)
        rows = con.execute(
            "SELECT m.uuid, m.session_id, m.content, m.timestamp, m.git_branch, "
            "s.git_branch AS session_branch, s.source_file "
            "FROM messages m LEFT JOIN sessions s ON s.session_id = m.session_id "
            "WHERE m.role = 'user' AND COALESCE(m.kind, 'text') = 'text' AND m.timestamp >= ? "
            "ORDER BY m.timestamp, m.uuid", (since,)).fetchall()
    finally:
        con.close()
    out, seen = [], set()
    for uuid, sid, content, ts, branch, session_branch, source_file in rows:
        if hook_skips(content):
            continue
        prompt = content.strip()
        if prompt in seen:
            continue
        seen.add(prompt)
        scope = (_logged_scope(logged, sid, prompt) or stamps.get(sid) or folders.get(source_file or "")
                 or branches.get(branch or session_branch or "") or "simplex_mind")
        out.append({"session_id": sid, "uuid": uuid, "timestamp": ts, "scope": scope, "prompt": prompt})
    return out


def quotas(available: dict, n: int) -> dict:
    """{scope: how many}: min(available, max(MIN_PER_SCOPE, round(n x share)))
    each, then trimmed from the largest quota or topped up from the largest
    scope with room, one at a time, until the total is min(n, available)."""
    total = sum(available.values())
    if not total:
        return {}
    target = min(n, total)
    names = sorted(available)
    q = {s: min(available[s], max(MIN_PER_SCOPE, round(n * available[s] / total))) for s in names}
    while sum(q.values()) > target:
        q[max(names, key=lambda s: (q[s], available[s]))] -= 1
    while sum(q.values()) < target:
        room = [s for s in names if q[s] < available[s]]
        q[max(room, key=lambda s: (available[s], -q[s]))] += 1
    return q


def draw(pool: list, n: int, seed: int) -> list:
    """The stratified sample of `pool` (sorted by timestamp, then uuid):
    random.Random(seed) draws each scope's quota, scopes in name order."""
    rng = random.Random(seed)
    by_scope = {}
    for c in pool:
        by_scope.setdefault(c["scope"], []).append(c)
    q = quotas({s: len(v) for s, v in by_scope.items()}, n)
    chosen = []
    for scope in sorted(by_scope):
        chosen += rng.sample(by_scope[scope], q[scope])
    return sorted(chosen, key=lambda c: (c["timestamp"], c["uuid"]))


def message(n: int, c: dict) -> dict:
    """One sample message: its id, where it is, its time in the battery's
    format, its scope, the turns recall sees before it and the tickets in play."""
    turns = memory_tree.history_turns_before(c["session_id"], c["timestamp"], c["prompt"], limit=MAX_TURNS)
    when = memory_tree._utc(c["timestamp"])
    return {"id": f"E{n:03d}", "session_id": c["session_id"], "uuid": c["uuid"], "timestamp": c["timestamp"],
            "created_at": when.astimezone(timezone.utc).strftime(recall_battery.TIME_FORMAT) if when else None,
            "scope": c["scope"], "prompt": c["prompt"], "turns": turns,
            "tickets": memory_tree.ticket_ids_in(c["prompt"] + " " + " ".join(turns))}


def cmd_sample(n: int, since: str, seed: int, out) -> int:
    if out is None:
        stamp = datetime.now(timezone.utc).strftime(STAMP_FORMAT)
        out = memory_tree.memory_home() / "eval" / f"sample-{stamp}.json"
    out = Path(out)
    refused = memory_db.live_store_refusal(out)    # every live memory store, either layout (SIMP-D1-180)
    if refused:
        print(f"ERROR {out} {refused}; a sample goes to another file")
        return 1
    if out.exists():
        print(f"ERROR {out} already exists; a sample never overwrites")
        return 1
    try:
        pool = candidates(since)
    except (FileNotFoundError, sqlite3.Error) as e:
        print(f"ERROR {e}")
        return 1
    available = {}
    for c in pool:
        available[c["scope"]] = available.get(c["scope"], 0) + 1
    messages = [message(i, c) for i, c in enumerate(draw(pool, n, seed), 1)]
    _write_json(out, {"version": 1, "kind": "recall-eval-sample", "created_at": _now_iso(), "since": since,
                      "seed": seed, "n": n, "candidates": {s: available[s] for s in sorted(available)},
                      "messages": messages})
    counts = {}
    for m in messages:
        counts[m["scope"]] = counts.get(m["scope"], 0) + 1
    parts = ", ".join(f"{s} {k}" for s, k in sorted(counts.items(), key=lambda p: (-p[1], p[0])))
    print(f"OK sample written to {out}: {len(messages)} messages ({parts})")
    return 0


# --- pool: what each system shows ---------------------------------------------

def holds_tree() -> bool:
    """True when the database memory_db points at has an active node below a
    scope root (memory_tree.tree_built's node test), read-only."""
    con = memory_tree.read_only_db()      # the copy memory_db points at: a file or a folder of stores
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'memory_nodes'").fetchone() is None:
            return False
        return con.execute("SELECT 1 FROM memory_nodes WHERE is_active = 1 AND parent_path IS NOT NULL "
                           "LIMIT 1").fetchone() is not None
    finally:
        con.close()


def case_of(m: dict) -> dict:
    """A sample message as a battery case (recall_battery.case_pool / decision)."""
    return {"id": m["id"], "kind": "eval", "prompt": m["prompt"], "turns": list(m["turns"]),
            "tickets": memory_tree.ticket_facts(list(m["tickets"])), "scope": m["scope"],
            "created_at": m["created_at"], "must_show": [], "ok_to_show": []}


def tree_copies(values) -> tuple:
    """([(name, Path)] in the given order, None) or (None, error line) for the
    --tree-db values (ruling R6): a value is NAME=PATH only when the part
    before its first '=' matches [a-z0-9]+ and is not itself a file; any other
    value is a bare PATH, named '' (at most one). Names are unique, a NAME=
    needs a PATH; at least one value."""
    out, names = [], set()
    for value in values or []:
        name, sep, path = str(value).partition("=")
        if not sep or not TREE_NAME.fullmatch(name) or Path(name).is_file():
            name, path = "", str(value)
        elif not path:
            return None, f"--tree-db {value}: no path after '='"
        if name in names:
            return None, ("--tree-db: at most one bare PATH; name the others NAME=PATH" if not name else
                          f"--tree-db: the name {name} is given twice")
        names.add(name)
        out.append((name, Path(path)))
    if not out:
        return None, "--tree-db: at least one copy with a memory tree is required"
    return out, None


def _copy_systems(variants, label: str, sweep: bool) -> list:
    out = []
    for variant, name in variants:
        for i, (floor, _) in enumerate(recall_battery._points(variant, sweep)):
            shown = round(floor, 2) if floor is not None else None
            out.append((variant, name if i == 0 else f"{name}@{floor:.2f}", label, shown))
    return out


def _variants_of(label: str) -> tuple:
    return NOTREE_VARIANTS if label == "notree" else tree_variants(label.partition(".")[2])


def systems(sweep: bool, trees=("",)) -> list:
    """[(variant, system name, db label, floor)] in run order: every point of
    recall_battery._points, a point off the variant's own floor named @floor;
    the no-tree systems, then those of each tree copy named in `trees`
    ('' the bare one), in that order."""
    out = _copy_systems(NOTREE_VARIANTS, "notree", sweep)
    for name in trees:
        out += _copy_systems(tree_variants(name), tree_label(name), sweep)
    return out


def plain_search(case: dict, limit: int) -> list:
    """The top SEARCH_TAKE of hybrid_search for the prompt in the case's scope,
    among the memories in its pool (those that existed then): over-fetched to
    `limit`, filtered, then cut."""
    pool = {e["id"] for e in recall_battery.case_pool(case)}
    found = hybrid_search.hybrid_search(case["prompt"], limit=limit, project_scope=case["scope"])
    return [r["id"] for r in found.get("results", []) if r["id"] in pool][:SEARCH_TAKE]


def _progress(label: str, i: int, total: int) -> None:
    if i % PROGRESS_EVERY == 0 or i == total:
        print(f"pool: {label} {i}/{total} messages", file=sys.stderr, flush=True)


def _links() -> dict:
    """{node path: {entry id}} over the active nodes of the database memory_db
    points at, read-only."""
    con = memory_tree.read_only_db()      # the copy memory_db points at: a file or a folder of stores
    try:
        rows = con.execute("SELECT n.path, l.entry_id FROM memory_node_links l JOIN memory_nodes n "
                           "ON n.id = l.node_id WHERE n.is_active = 1").fetchall()
    finally:
        con.close()
    out = {}
    for path, entry_id in rows:
        out.setdefault(path, set()).add(entry_id)
    return out


def _run_copy(cases: list, db: str, label: str, sweep: bool, embed, shown: list, search=None,
              reach=None) -> None:
    """Every case under the variants of the `db` systems ('notree', 'tree' or
    'tree.NAME') on the database memory_db points at, its admitted ids added
    to `shown` per system name; with `search`, the plain search's ids appended
    too; with `reach` (a tree copy), the ids the system routed, a set per
    system name (route recall): those this copy links under a node the walk lit
    with an own match above 0 (rulings R5, R7: the battery refile's test; a
    node lit by inheritance alone does not route), and those in the unsorted
    tier when the system opened it (ruling R8: the default route). A message the memory-recall hook skips
    (memory_recall.short_or_command) shows nothing under any system, as live
    (ruling R5), and lights nothing; its plain search still runs."""
    variants = _variants_of(db)
    names = {v: n for v, n in variants}
    skipped_names = [name for _, name, _, _ in _copy_systems(variants, db, sweep)]
    links = _links() if reach is not None else {}
    limit = None
    if search is not None:
        con = memory_tree.read_only_db()      # the copy memory_db points at: a file or a folder of stores
        try:
            limit = max(SEARCH_TAKE, con.execute("SELECT COUNT(*) FROM memory_entries").fetchone()[0])
        finally:
            con.close()
    for i, case in enumerate(cases, 1):
        if memory_recall.short_or_command(case["prompt"]):
            shown[i - 1].update({name: [] for name in skipped_names})
            if reach is not None:
                reach[i - 1].update({name: set() for name in skipped_names})
        else:
            result = recall_battery.run_tree([case], [v for v, _ in variants], sweep, embed,
                                             with_lit=reach is not None)
            for variant, _ in variants:
                for k, point in enumerate(result[variant]):
                    floor, per_case = point[0], point[1]
                    name = names[variant] if k == 0 else f"{names[variant]}@{floor:.2f}"
                    shown[i - 1][name] = per_case[0]
                    if reach is not None:      # point[2]: what the walk routed per case
                        walked = point[2][0]
                        reach[i - 1][name] = set().union(*(links.get(path, set()) for path, own in walked["lit"]
                                                           if own > 0))
                        if walked["unsorted_open"]:
                            reach[i - 1][name] |= set(walked["unsorted"])
        if search is not None:
            search.append(plain_search(case, limit))
        _progress(label, i, len(cases))


def _ages(paths) -> dict:
    """{id: rowid} over the memory.db copies in `paths`, the first copy that
    holds an id wins: the order memories were written in (copies of one
    database share it), by which ids are ordered; ids are never compared."""
    out = {}
    for path in paths:
        con = _ro(Path(path))
        try:
            for i, rowid in con.execute("SELECT id, rowid FROM memory_entries"):
                out.setdefault(i, rowid)
        finally:
            con.close()
    return out


def _oldest_first(ids, ages: dict) -> list:
    return sorted(ids, key=lambda i: (ages.get(i, math.inf), str(i)))


def memories(ids: list, db: Path, tree_dbs: list) -> dict:
    """{str(id): type, importance, scope, created_at, content} from the --db
    copy; an id it does not hold is read from the first --tree-db copy that
    does, in the given order. Oldest written first."""
    out, ages = {}, {}
    for path in (db, *tree_dbs):
        wanted = [i for i in ids if str(i) not in out]
        if not wanted:
            break
        con = _ro(path)
        try:
            con.row_factory = sqlite3.Row
            for start in range(0, len(wanted), 500):
                chunk = wanted[start:start + 500]
                # rowid AS seq: on an INTEGER PRIMARY KEY (a copy from before v7) rowid reads back as "id".
                for r in con.execute(f"SELECT rowid AS seq, id, type, importance, scope, created_at, content FROM "
                                     f"memory_entries WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                    ages[str(r["id"])] = r["seq"]
                    out[str(r["id"])] = {"type": r["type"], "importance": r["importance"], "scope": r["scope"],
                                         "created_at": r["created_at"], "content": r["content"]}
        finally:
            con.close()
    return {k: out[k] for k in sorted(out, key=ages.__getitem__)}


def _file(path: Path) -> dict:
    """{path, sha256}; a folder copy of the stores hashes as recall_battery._sha256 does."""
    return {"path": Path(path).resolve().as_posix(), "sha256": recall_battery._sha256(Path(path))}


def cmd_pool(sample_path: Path, db: Path, trees: list, sweep: bool, out) -> int:
    """`trees`: [(name, Path)] from tree_copies, '' the bare copy."""
    t0 = time.time()
    try:
        sample = json.loads(Path(sample_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"ERROR cannot read the sample {sample_path}: {e}")
        return 1
    if not isinstance(sample, dict) or sample.get("kind") != "recall-eval-sample":
        print(f"ERROR {sample_path} is not a recall-eval sample (kind recall-eval-sample)")
        return 1
    if out is None:
        out = Path(sample_path).parent / f"pool-{datetime.now(timezone.utc).strftime(STAMP_FORMAT)}.json"
    out = Path(out)
    refused = memory_db.live_store_refusal(out)    # every live memory store, either layout (SIMP-D1-180)
    if refused:
        print(f"ERROR {out} {refused}; a pool goes to another file")
        return 1
    if out.exists():
        print(f"ERROR {out} already exists; a pool never overwrites")
        return 1
    checks = [("--db", db, False, str(db))]
    checks += [("--tree-db", path, True, f"{name}={path}" if name else str(path)) for name, path in trees]
    for flag, path, wanted, given in checks:
        try:
            with memory_db.use_db(path):
                # Once, before any id is read: else hybrid_search migrates a copy taken
                # before v7 partway through the pool (recall_battery.bring_copy_to_current).
                recall_battery.bring_copy_to_current()
                has = holds_tree()
        except (ValueError, RuntimeError, sqlite3.Error) as e:
            print(f"ERROR {flag}: {e}")
            return 1
        if has != wanted:
            print(f"ERROR {flag} {given} " + ("holds a memory tree; --db is the copy without one" if has else
                                              "holds no memory tree; --tree-db is the copy with one"))
            return 1
    if not embed_memory.HAS_FASTEMBED:
        # The plain search would fall back to a paid embedding API; recall would score on keywords alone.
        print(f"ERROR the local embedding model ({embed_memory.LOCAL_EMBEDDING_MODEL}, fastembed) is not "
              f"installed; nothing written")
        return 1
    # Rulings R11, R18: a harness-written message sampled before sample skipped
    # it is left out here, without re-sampling.
    left_out = [m["id"] for m in sample.get("messages") or [] if harness_written(m.get("prompt"))]
    messages = [m for m in sample.get("messages") or [] if m["id"] not in left_out]
    cases = [case_of(m) for m in messages]
    embed = recall_battery._embedder()
    shown = [{} for _ in cases]
    reach = [{} for _ in cases]
    search = []
    try:
        with memory_db.use_db(db):
            _run_copy(cases, "notree", "no-tree copy", sweep, embed, shown, search)
        for name, path in trees:
            with memory_db.use_db(path):
                _run_copy(cases, tree_label(name), f"tree copy {name}".rstrip(), sweep, embed, shown,
                          reach=reach)
    except recall_battery.EmbeddingUnavailable as e:
        print(f"ERROR {e}")
        return 1
    order = systems(sweep, [name for name, _ in trees])
    ages = _ages([db, *(path for _, path in trees)])
    rows = []
    for m, s, found, reached in zip(messages, shown, search, reach):
        ordered = {name: s[name] for _, name, _, _ in order}
        pooled = _oldest_first(set(found).union(*ordered.values()), ages)
        rows.append({"id": m["id"], "hook_skipped": memory_recall.short_or_command(m["prompt"]), "shown": ordered,
                     "search": found, "pool": pooled,
                     "routed": {name: [i for i in pooled if i in reached[name]] for _, name, label, _ in order
                                if label != "notree"}})
    ids = _oldest_first({i for r in rows for i in r["pool"]}, ages)
    # tree_db: the bare copy, else the first (an older reader still finds one); tree_dbs: every copy by name.
    first = next((path for name, path in trees if not name), trees[0][1])
    data = {"version": 1, "kind": "recall-eval-pool", "created_at": _now_iso(),
            "sample": _file(sample_path), "db": _file(db), "tree_db": _file(first),
            "tree_dbs": {name: _file(path) for name, path in trees}, "sweep": sweep,
            "systems": [{"name": name, "db": label, "variant": variant, "floor": floor}
                        for variant, name, label, floor in order],
            "harness_written": left_out, "messages": rows,
            "memories": memories(ids, db, [path for _, path in trees])}
    _write_json(out, data)
    mean = sum(len(r["pool"]) for r in rows) / len(rows) if rows else 0.0
    note = f"; {_harness_note(left_out)}" if left_out else ""
    print(f"OK pool written to {out}: {len(rows)} messages, {len(order)} systems, {len(ids)} pooled memories "
          f"(mean {mean:.1f} per message), {time.time() - t0:.1f}s{note}")
    return 0


def _harness_note(ids: list) -> str:
    return f"{len(ids)} harness-written message{'' if len(ids) == 1 else 's'} left out" + (
        f" ({', '.join(ids)})" if ids else "")


# --- merge: the pools of several codes on one sample, as one pool --------------
# SIMP-D1-188: today's recall (one code, a copy of memory.db from before v7)
# and the memory split's (another code, the same copy migrated, and split)
# are pooled apart on one sample; merge makes them one pool, every id as the
# id-map copy stores it, so the judge rates a memory both sides showed once.

MERGE_SIDES = (2, 3)
UNRESOLVED_SHOWN = 10


def merge_sides(values) -> tuple:
    """([(label, Path)] in the given order, None) or (None, error line) for the
    --pool LABEL=FILE values: LABEL matches SIDE_LABEL and is not 'tree',
    each once; 2 or 3 of them."""
    out = []
    for value in values or []:
        label, sep, path = str(value).partition("=")
        if not sep or not path or not SIDE_LABEL.fullmatch(label) or label == "tree":
            return None, f"--pool {value}: give LABEL=FILE, LABEL [a-z0-9-]+ and not 'tree'"
        if label in [lb for lb, _ in out]:
            return None, f"--pool: the label {label} is given twice"
        out.append((label, Path(path)))
    if len(out) not in MERGE_SIDES:
        return None, f"--pool: {' or '.join(map(str, MERGE_SIDES))} pools are merged, {len(out)} given"
    return out, None


def _pool_ids(pool: dict) -> list:
    """Every memory id a pool names, in its rows (shown, search, pool, routed)
    and its memories block, each once in order of appearance."""
    ids = []
    for r in pool.get("messages") or []:
        for key in ("shown", "routed"):
            for found in (r.get(key) or {}).values():
                ids += found
        ids += list(r.get("search") or []) + list(r.get("pool") or [])
    ids += list((pool.get("memories") or {}).keys())
    return list(dict.fromkeys(ids))


def _held_ids(path: Path) -> set:
    con = _ro(Path(path))
    try:
        return {r[0] for r in con.execute("SELECT id FROM memory_entries")}
    finally:
        con.close()


def _has_old_id(path: Path) -> bool:
    con = _ro(Path(path))
    try:
        return "old_id" in {r[1] for r in con.execute("PRAGMA table_info(memory_entries)")}
    finally:
        con.close()


def cmd_merge(sides: list, id_map: Path, out) -> int:
    """`sides`: [(label, pool file)] from merge_sides, oldest first: the last is
    the newest side. Refused, nothing written: another sample, other messages
    or another order, a message one side's hook skips and another's does not,
    an --out that exists or is a live store, an --id-map copy before v7, an id
    the id-map copy does not hold."""
    t0 = time.time()
    if out is None:
        out = sides[0][1].parent / f"pool-merged-{datetime.now(timezone.utc).strftime(STAMP_FORMAT)}.json"
    out = Path(out)
    refused = memory_db.live_store_refusal(out)    # every live memory store, either layout (SIMP-D1-180)
    if refused:
        print(f"ERROR {out} {refused}; a merged pool goes to another file")
        return 1
    if out.exists():
        print(f"ERROR {out} already exists; a pool never overwrites")
        return 1
    pools = []
    for label, path in sides:
        pool, _, err = load_pool(path)
        if err:
            print(err)
            return 1
        pools.append((label, path, pool))
    first_label, _, first = pools[0]
    for label, _, pool in pools[1:]:
        if (pool.get("sample") or {}).get("sha256") != (first.get("sample") or {}).get("sha256"):
            print(f"ERROR --pool {label} was built on another sample than --pool {first_label} (sample sha256 differs)")
            return 1
        mine, theirs = [r["id"] for r in pool.get("messages") or []], [r["id"] for r in first.get("messages") or []]
        if mine != theirs:
            at = next((i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b), min(len(mine), len(theirs)))
            print(f"ERROR --pool {label} holds other messages than --pool {first_label}: {len(mine)} against "
                  f"{len(theirs)}, the first difference at position {at + 1}; the same messages in the same order "
                  f"are merged")
            return 1
        for r, f in zip(pool.get("messages") or [], first.get("messages") or []):
            if bool(r.get("hook_skipped")) != bool(f.get("hook_skipped")):
                print(f"ERROR message {r['id']}: the hook skips it in --pool "
                      f"{label if r.get('hook_skipped') else first_label} and not in --pool "
                      f"{first_label if r.get('hook_skipped') else label}")
                return 1
    if not _copy_exists(id_map):
        print(f"ERROR --id-map {id_map}: no memory.db copy there")
        return 1
    try:
        if not _has_old_id(id_map):
            print(f"ERROR --id-map {id_map} is a copy from before v7 (no old_id column): give a copy at v7 or later")
            return 1
        held = _held_ids(id_map)
        stored = _stored_ids(id_map, [i for _, _, pool in pools for i in _pool_ids(pool)])
        ages = _ages([id_map])
    except sqlite3.Error as e:
        print(f"ERROR --id-map {id_map}: {e}")
        return 1
    unresolved = list(dict.fromkeys(str(i) for i, mapped in stored.items() if mapped not in held))   # 471 and "471" once
    if unresolved:
        print(f"ERROR {len(unresolved)} memory id{'' if len(unresolved) == 1 else 's'} the pools name "
              f"{'does' if len(unresolved) == 1 else 'do'} not resolve to a memory the --id-map copy holds: "
              + ", ".join(str(i) for i in unresolved[:UNRESOLVED_SHOWN])
              + (" ..." if len(unresolved) > UNRESOLVED_SHOWN else "") + "; nothing written")
        return 1

    def ids(found):
        return list(dict.fromkeys(stored[i] for i in found or []))
    systems_out = [{**s, "name": f"{label}:{s['name']}", "side": label}
                   for label, _, pool in pools for s in pool.get("systems") or []]
    rows = []
    for k, r in enumerate(first.get("messages") or []):
        per = [(label, pool["messages"][k]) for label, _, pool in pools]
        shown = {f"{label}:{name}": ids(found) for label, row in per for name, found in row["shown"].items()}
        search = list(dict.fromkeys(i for _, row in per for i in ids(row.get("search"))))
        pooled = _oldest_first({i for _, row in per for i in ids(row.get("pool"))}, ages)
        row = {"id": r["id"], "hook_skipped": bool(r.get("hook_skipped")), "shown": shown, "search": search,
               "pool": pooled}
        if any("routed" in row_ for _, row_ in per):
            row["routed"] = {f"{label}:{name}": ids(found) for label, row_ in per
                             for name, found in (row_.get("routed") or {}).items()}
        rows.append(row)
    every = _oldest_first({i for r in rows for i in r["pool"]}, ages)
    entries = {}
    for _, _, pool in reversed(pools):       # the newest side's entry first
        for key, entry in (pool.get("memories") or {}).items():
            entries.setdefault(str(stored[key]), entry)
    newest = pools[-1][2]
    data = {"version": 1, "kind": "recall-eval-pool", "created_at": _now_iso(), "merged": True,
            "sample": first["sample"], "db": newest.get("db"), "tree_db": newest.get("tree_db"),
            "tree_dbs": newest.get("tree_dbs") or {},
            "sides": {label: {"pool": _file(path), "db": pool.get("db"), "tree_db": pool.get("tree_db"),
                              "tree_dbs": pool.get("tree_dbs") or {}} for label, path, pool in pools},
            "id_map": _file(id_map), "sweep": any(pool.get("sweep") for _, _, pool in pools),
            "systems": systems_out, "harness_written": list(first.get("harness_written") or []), "messages": rows,
            "memories": {str(i): entries[str(i)] for i in every if str(i) in entries}}
    _write_json(out, data)
    shared = sum(len(r["pool"]) for r in rows)
    apart = sum(len(set(ids(row.get("pool")))) for _, _, pool in pools for row in pool.get("messages") or [])
    print(f"OK merged pool written to {out}: {len(rows)} messages, {len(systems_out)} systems from "
          f"{len(pools)} pools ({', '.join(label for label, _, _ in pools)}), {len(every)} pooled memories, "
          f"{shared} memory-message pairs to rate against {apart} in the pools apart (a memory several sides pooled "
          f"is rated once), {time.time() - t0:.1f}s")
    return 0


# --- judge: a blind model rates every pooled memory ---------------------------

JUDGE_SEED = 1                 # the per-message shuffle: random.Random(f"{JUDGE_SEED}:{message id}")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
RULED_OUT_EFFORTS = ("xhigh", "max")          # the user's standing limits (SIMP-D1-134)
HAIKU_BELOW_HIGH = ("low", "medium")
# Ruling R7: an earlier turn longer than TURN_HEAD + TURN_TAIL characters is cut
# to its head and tail with a marker line between; the user's message and every
# memory stay whole.
TURN_HEAD = 1000
TURN_TAIL = 400
DEFAULT_BUDGET_USD = 10.0
DEFAULT_PER_CALL_USD = 0.30
JUDGE_TIMEOUT = 600
BUDGET_EXCEEDED = "error_max_budget_usd"     # the result subtype when a call passes --max-budget-usd
OVER_CAP_REASON = "per-call budget exceeded"
# The child run must use the user's login, not a key this machine's shell exports;
# an inherited CLAUDE_EFFORT could override the named effort (agent_bench's note).
JUDGE_ENV_DROP = {"ANTHROPIC_API_KEY", "CLAUDE_EFFORT"}
# Approximate list prices, USD per million tokens (input, output), matched by
# substring of the model name. For the dry-run estimate only.
LIST_PRICES = (("opus", 5.0, 25.0), ("sonnet", 3.0, 15.0), ("haiku", 1.0, 5.0))
CHARS_PER_TOKEN = 4
REPLY_TOKENS_PER_MEMORY = 12   # {"m": "M12", "r": 1}, about 12 tokens
# The estimate's high end: Claude Code's own context per headless call and the
# thinking an effort may spend before the reply. Both are rough allowances.
CALL_OVERHEAD_TOKENS = 20000
THINKING_TOKENS = {"low": 500, "medium": 2000, "high": 6000}

JUDGE_PROMPT = """You are rating which saved memories are relevant to a message a user just sent to their coding assistant.
The assistant has a store of memories (facts, decisions, preferences, events) from earlier work. Before
it answers, some memories may be shown to it. Your job: for each memory below, judge how much the
assistant needs it to answer THIS message well.

Rate each memory:
2 = needed: without it the assistant would likely answer wrongly, miss something the user expects it to
    know, or make the user repeat themselves.
1 = somewhat relevant: same topic and useful background, but the answer would be fine without it.
0 = not relevant: a different topic, or so general it adds nothing for this message.

Judge only relevance to this message in its conversation. Do not judge whether the memory is well
written. A short message like "continue" usually needs nothing unless a memory is about exactly what
is being continued.

The project this conversation is in: {scope}

Earlier turns, newest first (for context only):
{turns}

The user's message:
<<<
{prompt}
>>>

Memories:
{memories}

Reply with only this JSON object and nothing else:
{{"ratings": [{{"m": "M1", "r": 0}}, {{"m": "M2", "r": 2}}]}}
"""


class JudgeUnavailable(RuntimeError):
    """The headless claude command cannot run at all (nothing was spent)."""


def effort_refusal(model: str, effort: str):
    """The one-line reason a model and effort are ruled out, or None."""
    if effort in RULED_OUT_EFFORTS:
        return f"effort {effort} is ruled out (never xhigh or max)"
    if "haiku" in model.lower() and effort in HAIKU_BELOW_HIGH:
        return f"Haiku never runs below high effort (got {effort})"
    return None


def trim_turn(text: str) -> str:
    """An earlier turn for the judge: whole up to TURN_HEAD + TURN_TAIL
    characters, else its first TURN_HEAD and last TURN_TAIL with a line
    naming how many characters were cut (ruling R7)."""
    text = str(text)
    if len(text) <= TURN_HEAD + TURN_TAIL:
        return text
    cut = len(text) - TURN_HEAD - TURN_TAIL
    return f"{text[:TURN_HEAD]}\n[…{cut} characters cut…]\n{text[-TURN_TAIL:]}"


def judge_prompt(m: dict, pool_ids: list, memories: dict):
    """(prompt text, {label: memory id}) for one sample message: its pooled
    memories in a per-message shuffled order under local labels M1..Mk; its
    earlier turns trimmed (trim_turn), the message and the memories whole."""
    order = list(pool_ids)
    random.Random(f"{JUDGE_SEED}:{m['id']}").shuffle(order)
    labels = {f"M{i}": mid for i, mid in enumerate(order, 1)}
    lines = []
    for label, mid in labels.items():
        mem = memories.get(str(mid)) or {}
        lines.append(f"[{label}] ({mem.get('type') or '?'}, written {str(mem.get('created_at') or '?')[:10]}) "
                     f"{mem.get('content') or ''}")
    turns = "\n".join(f"[turn {i}] {trim_turn(t)}" for i, t in enumerate(m.get("turns") or [], 1)) or "(none)"
    text = JUDGE_PROMPT.format(scope=m.get("scope") or "simplex_mind", turns=turns, prompt=m["prompt"],
                               memories="\n".join(lines))
    return text, labels


def _child_env() -> dict:
    return {k: v for k, v in os.environ.items() if k.upper() not in JUDGE_ENV_DROP}


def call_judge(prompt: str, model: str, effort: str, per_call_usd: float, timeout: int = JUDGE_TIMEOUT,
               backend: str = None) -> dict:
    """One headless LLM call: {"reply": text or None, "cost_usd": float or None,
    "error": text or None}. The tests replace this function; nothing else spends.

    Supports configurable headless CLI backends (`claude`, `agy`, `hermes`, `codex`,
    or `auto` via --backend / SIMPLEX_HEADLESS_BACKEND / config.json). Prompt goes
    on stdin, cwd is an empty temp directory so no project hooks fire, tools are
    disabled where supported, and API keys are removed from the child environment."""
    resolved, exe, requested = headless_llm.resolve_backend(backend, which=shutil.which)
    if not exe or not resolved:
        raise JudgeUnavailable(headless_llm.missing_backend_message(requested))
    cmd = headless_llm.build_prompt_cmd(
        resolved, exe, model=model, effort=effort, max_budget_usd=per_call_usd, no_tools=True)
    with tempfile.TemporaryDirectory(prefix="simplex-judge-") as workdir:
        try:
            res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                                 encoding="utf-8", errors="replace", cwd=workdir, env=_child_env())
        except subprocess.TimeoutExpired:
            return {"reply": None, "cost_usd": None, "error": f"timed out after {timeout}s"}
    parsed = headless_llm.parse_prompt_output(resolved, res.stdout, res.stderr, res.returncode)
    if parsed["error"]:
        return {"reply": None, "cost_usd": parsed["cost_usd"], "error": parsed["error"],
                "budget_exceeded": parsed["budget_exceeded"]}
    return {"reply": parsed["reply"], "cost_usd": parsed["cost_usd"], "error": None}


def parse_ratings(reply, labels: dict):
    """({label: 0|1|2} with every label rated once, None) or (None, reason)."""
    if not isinstance(reply, str) or not reply.strip():
        return None, "empty reply"
    try:
        parsed = distiller._extract_json(reply)
    except ValueError as e:
        return None, f"reply is not JSON: {e}"
    items = parsed.get("ratings") if isinstance(parsed, dict) else None
    if not isinstance(items, list):
        return None, "reply has no ratings list"
    out = {}
    for item in items:
        if not isinstance(item, dict):
            return None, "a rating is not an object"
        label, r = item.get("m"), item.get("r")
        if label not in labels:
            return None, f"unknown label {label!r}"
        if label in out:
            return None, f"{label} rated twice"
        if isinstance(r, bool) or r not in (0, 1, 2):
            return None, f"{label} rated {r!r}, not 0, 1 or 2"
        out[label] = r
    missing = [lb for lb in labels if lb not in out]
    if missing:
        return None, f"not rated: {', '.join(missing)}"
    return out, None


def _read_json(path: Path, kind: str, what: str):
    """(data, None) or (None, error line) for a file of the given kind."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return None, f"ERROR cannot read the {what} {path}: {e}"
    if not isinstance(data, dict) or data.get("kind") != kind:
        return None, f"ERROR {path} is not a recall-eval {what} (kind {kind})"
    return data, None


def load_pool(pool_path: Path):
    """(pool, sample, None) or (None, None, error line): the pool and the sample
    it names, the sample's sha256 checked against the pool's record of it."""
    pool, err = _read_json(pool_path, "recall-eval-pool", "pool")
    if err:
        return None, None, err
    ref = pool.get("sample") or {}
    sample_path = Path(ref.get("path") or "")
    sample, err = _read_json(sample_path, "recall-eval-sample", "sample")
    if err:
        return None, None, err
    if recall_battery._sha256(sample_path) != ref.get("sha256"):
        return None, None, f"ERROR the sample {sample_path} changed since the pool was built (sha256 differs)"
    return pool, sample, None


# The starts of the error lines call_judge returns (distiller._envelope_error,
# a timeout, a missing CLI), as an older run recorded them in a failed reason.
CALL_ERROR = re.compile(
    r"reply \d+: ((?:claude|agy|hermes|codex) exited |timed out after |"
    r"(?:claude|agy|hermes|codex|headless LLM) CLI not found)")


def call_error_failure(entry: dict) -> bool:
    """True for a message an older run recorded failed because a call errored,
    not because a reply was unusable: resume judges it again."""
    return entry.get("status") == "failed" and CALL_ERROR.search(entry.get("reason") or "") is not None


def over_cap_failure(entry: dict, per_call: float) -> bool:
    """True for a message recorded failed over the per-call cap (ruling R9) at a
    cap lower than this run's `per_call`: resume judges it again (ruling R17).
    An entry written before R17 records no cap and stays failed."""
    cap = entry.get("per_call_usd")
    return (entry.get("status") == "failed" and entry.get("reason") == OVER_CAP_REASON
            and isinstance(cap, (int, float)) and not isinstance(cap, bool) and per_call > cap + 1e-9)


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-") or "model"


def price_of(model: str):
    """(name, input, output) USD per million tokens, or None."""
    low = model.lower()
    return next((p for p in LIST_PRICES if p[0] in low), None)


def estimate(prompts: list, effort: str, model: str) -> dict:
    """The dry run's numbers for [(prompt text, labels)]."""
    chars = sum(len(t) for t, _ in prompts)
    memories = sum(len(lb) for _, lb in prompts)
    tokens_in = chars / CHARS_PER_TOKEN
    tokens_out = memories * REPLY_TOKENS_PER_MEMORY + 10 * len(prompts)
    out = {"messages": len(prompts), "memories": memories, "chars": chars, "tokens_in": tokens_in,
           "tokens_out": tokens_out, "price": price_of(model), "low": None, "high": None}
    if out["price"]:
        _, pin, pout = out["price"]
        out["low"] = (tokens_in * pin + tokens_out * pout) / 1e6
        extra_in = CALL_OVERHEAD_TOKENS * len(prompts)
        extra_out = THINKING_TOKENS.get(effort, 0) * len(prompts)
        out["high"] = ((tokens_in + extra_in) * pin + (tokens_out + extra_out) * pout) / 1e6
    return out


def _print_estimate(est: dict, model: str, effort: str, budget: float, per_call: float, spent: float = 0.0) -> None:
    print(f"DRY RUN judge: {est['messages']} messages, {est['memories']} pooled memories, "
          f"{est['chars']:,} prompt characters; no call made")
    print(f"estimate: about {est['tokens_in']:,.0f} input tokens (characters / {CHARS_PER_TOKEN}) and "
          f"{est['tokens_out']:,} output tokens for the replies")
    if not est["price"]:
        print(f"estimate: no list price for {model} (known: {', '.join(p[0] for p in LIST_PRICES)}); "
              f"no cost range")
    else:
        name, pin, pout = est["price"]
        print(f"estimate: ${est['low']:.2f} to ${est['high']:.2f} at {name}'s approximate list price "
              f"(${pin:.2f} in, ${pout:.2f} out per million tokens); the high end adds about "
              f"{CALL_OVERHEAD_TOKENS:,} tokens of Claude Code's own context and "
              f"{THINKING_TOKENS.get(effort, 0):,} thinking tokens per call")
        left = budget - spent
        head = f"budget: ${budget:.2f}" + (f", ${spent:.2f} already spent, ${left:.2f} left" if spent else "")
        if not est["messages"]:
            print(f"{head}; nothing left to judge")
        elif spent + 2 * per_call > budget + 1e-9:
            # The live run's rule: a message starts only with room for two calls.
            print(f"{head}; the run would stop before its first call (a message needs room for two calls of "
                  f"up to ${per_call:.2f})")
        else:
            # The run stops once less than two caps are left, so one cap is held back.
            usable = left - per_call
            verdict = ("fits" if est["high"] <= usable else "may not fit" if est["low"] <= usable else "does not fit")
            print(f"{head}; the estimate {verdict} the {'remaining ' if spent else ''}budget, which holds "
                  f"${per_call:.2f} back for a retry")
    print(f"cap: at most ${per_call:.2f} per call ({est['messages']} calls without retries, "
          f"${per_call * est['messages']:.2f}); the run stops before the budget ${budget:.2f} could be passed")


def cmd_judge(pool_path: Path, model: str, effort: str, budget: float, per_call: float, limit, out,
              dry_run: bool, backend: str = None) -> int:
    refusal = effort_refusal(model, effort)
    if refusal:
        print(f"ERROR {refusal}", file=sys.stderr)
        return 2
    refused = memory_db.live_store_refusal(out) if out is not None else ""   # every live store (SIMP-D1-180)
    if refused:
        print(f"ERROR {out} {refused}; a judged file goes to another file")
        return 1
    pool, sample, err = load_pool(pool_path)
    if err:
        print(err)
        return 1
    pool_ref = _file(pool_path)
    if out is None:
        stamp = datetime.now(timezone.utc).strftime(STAMP_FORMAT)
        out = Path(pool_path).parent / f"judged-{_slug(model)}-{_slug(effort)}-{stamp}.json"
    out = Path(out)
    data = {"version": 1, "kind": "recall-eval-judged", "pool": pool_ref, "model": model, "effort": effort,
            "spent_usd": 0.0, "calls": 0, "messages": []}
    if out.exists():
        done, err = _read_json(out, "recall-eval-judged", "judged file")
        if err:
            print(err)
            return 1
        if ((done.get("pool") or {}).get("sha256"), done.get("model"), done.get("effort")) != (
                pool_ref["sha256"], model, effort):
            print(f"ERROR {out} was judged on another pool, model or effort; give another --out")
            return 1
        data = done
    rows = list(pool.get("messages") or [])
    position = {r["id"]: i for i, r in enumerate(rows)}
    if limit is not None:
        rows = rows[:limit]
    # A message in this run's range that an older run recorded failed by a call
    # error, or over a per-call cap lower than this run's (ruling R17), is judged
    # again (its spend stays counted); an unusable reply stays failed.
    in_range = {r["id"] for r in rows}
    again = [m["id"] for m in data["messages"] if m["id"] in in_range and call_error_failure(m)]
    raised = [m["id"] for m in data["messages"] if m["id"] in in_range and over_cap_failure(m, per_call)]
    data["messages"] = [m for m in data["messages"] if m["id"] not in again and m["id"] not in raised]
    judged = {m["id"] for m in data["messages"]}
    by_id = {m["id"]: m for m in sample.get("messages") or []}
    missing = [r["id"] for r in rows if r["id"] not in by_id]
    if missing:
        print(f"ERROR the sample has no message {missing[0]} the pool names")
        return 1
    todo = [r for r in rows if r["id"] not in judged]
    memories = pool.get("memories") or {}
    spent_before = float(data.get("spent_usd") or 0)
    if dry_run:
        prompts = [judge_prompt(by_id[r["id"]], r["pool"], memories) for r in todo]
        if judged or again or raised:
            print(f"{len(rows) - len(todo)} of {len(rows)} messages already judged in {out}, "
                  f"${spent_before:.2f} spent"
                  + (f"; {len(again)} failed by a call error will be judged again" if again else "")
                  + (f"; {len(raised)} failed over a lower per-call cap will be judged again at "
                     f"${per_call:.2f}" if raised else ""))
        _print_estimate(estimate(prompts, effort, model), model, effort, budget, per_call, spent_before)
        return 0
    if again:
        print(f"{len(again)} message(s) recorded failed by a call error will be judged again: {', '.join(again)}",
              file=sys.stderr)
    if raised:
        print(f"{len(raised)} message(s) recorded failed over a lower per-call cap will be judged again at "
              f"${per_call:.2f}: {', '.join(raised)}", file=sys.stderr)

    def save() -> None:
        data["messages"].sort(key=lambda m: position.get(m["id"], len(position)))
        _write_json(out, data)

    def stop(line: str) -> int:
        save()
        print(line)
        return 1

    def where() -> str:
        return f"{len(data['messages'])} of {len(rows)} messages judged, written to {out}; rerun with --out {out}"

    for row in todo:
        text, labels = judge_prompt(by_id[row["id"]], row["pool"], memories)
        entry = {"id": row["id"], "status": "ok", "labels": labels, "ratings": {}, "reason": "", "cost_usd": 0.0}
        # Room for the retry is checked before the first call, so a budget stop
        # never falls between a bad reply and its retry (one call never paid twice).
        if labels and data["spent_usd"] + 2 * per_call > budget + 1e-9:
            return stop(f"STOPPED budget: ${data['spent_usd']:.2f} spent of ${budget:.2f}, and a message may take "
                        f"two calls of up to ${per_call:.2f}; {where()} and a higher --budget-usd to continue")
        reasons, over_cap = [], False
        for _ in range(2 if labels else 0):        # an unusable reply is retried once with the same prompt
            try:
                if backend is not None:
                    res = call_judge(text, model, effort, per_call, backend=backend)
                else:
                    res = call_judge(text, model, effort, per_call)
            except JudgeUnavailable as e:
                res = {"reply": None, "cost_usd": 0.0, "error": str(e)}
            # An unknown cost counts as the full per-call cap (agent_bench's rule).
            cost = res.get("cost_usd")
            cost = per_call if cost is None else float(cost)
            data["spent_usd"] = round(data["spent_usd"] + cost, 6)
            data["calls"] += 1
            entry["cost_usd"] = round(entry["cost_usd"] + cost, 6)
            if res.get("error") and res.get("budget_exceeded"):
                # This message's call passed --per-call-usd: a limit of the message, so it
                # is recorded failed, not retried, and the run goes on (ruling R9).
                over_cap = True
                print(f"WARN {row['id']}: the call passed --per-call-usd ${per_call:.2f}; recorded failed "
                      f"({OVER_CAP_REASON}), the run goes on; rerun with the same --out and a higher "
                      f"--per-call-usd to judge it")
                break
            if res.get("error"):
                # Login, a usage limit, a timeout: every later call would fail the same
                # way, so the run stops and this message stays unjudged (ruling R8).
                return stop(f"STOPPED call error: {res['error']}; {where()} once that is resolved")
            rated, reason = parse_ratings(res.get("reply"), labels)
            if rated is not None:
                entry["ratings"] = {str(labels[lb]): rated[lb] for lb in labels}
                break
            reasons.append(reason)
        if labels and not entry["ratings"]:
            entry["status"] = "failed"
            entry["reason"] = OVER_CAP_REASON if over_cap else "; ".join(
                f"reply {i}: {r}" for i, r in enumerate(reasons, 1))
            entry["per_call_usd"] = per_call       # the cap this message failed under (ruling R17)
        data["messages"].append(entry)
        save()
        if len(data["messages"]) % PROGRESS_EVERY == 0:
            print(f"judge: {len(data['messages'])}/{len(rows)} messages, ${data['spent_usd']:.2f} spent",
                  file=sys.stderr, flush=True)
    save()
    failed = sum(1 for m in data["messages"] if m["status"] == "failed")
    print(f"OK judged written to {out}: {len(data['messages']) - failed} ok, {failed} failed "
          f"({len(rows) - len(todo)} judged before this run), ${data['spent_usd']:.2f} spent in {data['calls']} calls")
    return 0


# --- report: the metrics, the markdown and the page ---------------------------

REFERENCE = "today"
BOOT_SEED = 1
BOOT_RESAMPLES = 2000
# (key, label, direction): 1 higher is better, -1 lower is better, 0 neither.
METRICS = (("shown_mean", "shown per message", 0), ("precision", "precision", 1), ("recall", "recall", 1),
           ("needed_recall", "needed recall", 1), ("route_recall", "route recall", 1),
           ("noise", "noise per message", -1),
           ("quiet", "quiet rate", 1), ("needed_hit", "needed-hit rate", 1), ("f1", "F1", 1))
# One plain sentence per metric, shown under its chart and below the markdown table.
METRIC_MEANING = {
    "shown_mean": "How many memories the system put in front of the agent per message, on average.",
    "precision": "Of the memories it showed, the share the judge rated relevant.",
    "recall": "Of all the relevant memories found for a message, the share this system showed.",
    "needed_recall": "Like recall, but counting only the memories the judge rated needed.",
    "route_recall": ("Of the memories the judge rated needed, the share that sat under a node the tree matched, or "
                     "in the unsorted group when the system opened that group; beside needed recall it shows whether "
                     "a miss happened in routing (never lit) or in delivery (lit but not shown)."),
    "noise": "How many unrelated memories it showed per message, on average.",
    "quiet": "When no relevant memory existed, how often it correctly showed nothing.",
    "needed_hit": "When a needed memory existed, how often it showed at least one.",
    "f1": "One score combining precision and recall; high only when both are high.",
}
HEADLINE = ("precision", "recall", "needed_hit", "noise", "quiet")
SWEEP_COLUMNS = ("shown_mean", "precision", "recall", "needed_recall", "route_recall", "noise", "f1")
# The ratios: each shows the number of messages it is taken over (rate_counts).
RATES = ("precision", "recall", "needed_recall", "route_recall", "quiet", "needed_hit", "f1")
# Route recall (ruling R5) exists only for a tree system of a pool that records
# `routed`; elsewhere its cell is ABSENT.
ROUTE = "route_recall"
ABSENT = "–"
# Ruling R15: a metric over fewer messages shows its count and TOO_FEW instead of
# an interval and a difference (the second signal's MIN_LOOKUPS rule, for messages).
MIN_MESSAGES = 10
TOO_FEW = "too few to compare"
# The overall ranking (SIMP-D1-165, rulings K1-K6, memory #524): (key, label,
# short label, counted metrics, metrics shown but not counted). Route recall is
# shown, never counted: only tree systems have it (K3).
RANK_GROUPS = (("finds", "finds the right memories", "finds the right", ("precision", "f1"), ()),
               ("catches", "catches what is needed", "catches what is needed",
                ("recall", "needed_recall", "needed_hit"), (ROUTE,)),
               ("quiet", "stays quiet", "stays quiet", ("noise", "quiet"), ()))
HEADLINE_POINT = "V3@0.55"     # each tree family's sweep point fixed in advance (K1)
RANK_INTRO_OF = ("Systems ranked: old, today, each tree family's V1-V6 at its own floor and its V3@0.55, the headline "
              "point fixed in advance; the other sweep points are exploratory and left out. Each metric scores 0-100 "
              "over the ranked systems of the table: 100 the best value, 0 the worst (flipped where lower is "
              "better), 50 for all when every value is equal. A group score is the mean of its counted metrics; "
              "overall is the mean of the group scores. Route recall is shown under \"catches what is needed\" but "
              "not counted: only tree systems have it. A metric cell shows the value, then its 0-100 score in "
              "brackets. The order is not the score alone: the systems that find a needed memory more often than "
              "{ref} (the 95% interval of the paired difference in needed-hit rate above 0) come first, by overall "
              "score; every other system comes after them, also by overall score, marked \"finds less than {ref}\" "
              "when that interval is below 0, \"no better than {ref}\" when it crosses 0 and \"too few to "
              "compare\" when fewer than 10 of the messages need a memory, with {ref} among them as the reference. "
              "When no system beats {ref}, the order is the overall score alone, with the same marks. The scores "
              "are not changed by this. In each group's score column the best score is marked (* in the markdown); "
              "in the overall column the top row is, which need not hold the highest number. The system the "
              "Verdict names is marked \"verdict\"; the ranking names no winner of its own.")
# The texts that name the reference take the one the report compares against
# (report --reference, SIMP-D1-188); the constants are today's.
RANK_INTRO = RANK_INTRO_OF.format(ref=REFERENCE)
RANK_NOTE = ("The scores rank systems on their point values only; whether a gap is real is read from the intervals "
             "and paired differences in the tables below.")
# SIMP-D1-171 F5 (memory #541): the overall score rewards silence, so the
# systems that beat today on the needed-hit rate rank above every other
# (rank_table); the others carry one of these marks, today the reference's.
FINDS_LESS_OF = "finds less than {ref}"
NO_BETTER_OF = "no better than {ref}"
FINDS_LESS = FINDS_LESS_OF.format(ref=REFERENCE)
NO_BETTER = NO_BETTER_OF.format(ref=REFERENCE)
REFERENCE_MARK = "the reference"
VERDICT_MARK = "verdict"       # the Verdict's system, in every judge's ranking (mark_verdict)
MD_NAME = "recall-eval.md"
PAGE_NAME = "recall-comparison.html"
SCALE = ("2 = needed: without it the assistant would likely answer wrongly, miss something the user expects "
         "it to know, or make the user repeat themselves.",
         "1 = somewhat relevant: same topic and useful background, but the answer would be fine without it.",
         "0 = not relevant: a different topic, or so general it adds nothing for this message.")


def message_counts(shown: list, ratings: dict, routed=None) -> dict:
    """One message under one system: what it showed, by rating, and what the
    pool held. `ratings` is {str(memory id): 0|1|2} over the message's pool;
    `routed` the pooled ids the tree routed (None: not recorded)."""
    rated = [ratings[str(i)] for i in shown if str(i) in ratings]
    pool_rel = sum(1 for r in ratings.values() if r >= 1)
    pool_need = sum(1 for r in ratings.values() if r == 2)
    need = sum(1 for r in rated if r == 2)
    return {"shown": len(shown), "rated": len(rated), "rel": sum(1 for r in rated if r >= 1), "need": need,
            "zero": sum(1 for r in rated if r == 0), "pool_rel": pool_rel, "pool_need": pool_need,
            "quiet_den": int(pool_rel == 0), "quiet_num": int(pool_rel == 0 and not shown),
            "hit_den": int(pool_need > 0), "hit_num": int(pool_need > 0 and need > 0),
            "routed_need": sum(1 for i in routed or [] if ratings.get(str(i)) == 2), "routed_on": int(routed is not None)}


def columns(rows: list, ratings: dict, system: str) -> dict:
    """{count: [value per message]} of `system` over the pool rows, in row order."""
    per = [message_counts(r["shown"].get(system) or [], ratings[r["id"]], (r.get("routed") or {}).get(system))
           for r in rows]
    keys = per[0].keys() if per else message_counts([], {}).keys()
    return {k: [p[k] for p in per] for k in keys}


def _ratio(a, b):
    return a / b if b else None


def metrics_of(col: dict, idx: list) -> dict:
    """The metrics over the messages at positions `idx` (repeats count again):
    precision and recall micro over the messages; None where undefined."""
    s = {k: sum(map(v.__getitem__, idx)) for k, v in col.items()}
    n = len(idx)
    p, r = _ratio(s["rel"], s["rated"]), _ratio(s["rel"], s["pool_rel"])
    f1 = None if p is None or r is None else (2 * p * r / (p + r) if p + r else 0.0)
    return {"messages": n, "shown": s["shown"], "shown_mean": _ratio(s["shown"], n), "precision": p, "recall": r,
            "needed_recall": _ratio(s["need"], s["pool_need"]),
            "route_recall": _ratio(s["routed_need"], s["pool_need"]) if s["routed_on"] else None,
            "noise": _ratio(s["zero"], n),
            "quiet": _ratio(s["quiet_num"], s["quiet_den"]), "needed_hit": _ratio(s["hit_num"], s["hit_den"]),
            "f1": f1}


def rate_counts(col: dict, idx: list) -> dict:
    """{metric: how many of the messages at `idx` it is taken over}: every
    message for the per-message means; for precision those where the system
    showed a rated memory, for recall those whose pool held a relevant one,
    for needed recall and the needed-hit rate those whose pool held a needed
    one (route recall too, when the system records what it routed, else 0),
    for the quiet rate those whose pool held nothing relevant; for F1 the
    smaller of precision's and recall's."""
    def count(key):
        return sum(1 for j in idx if col[key][j] > 0)
    n, p, r, need = len(idx), count("rated"), count("pool_rel"), count("pool_need")
    return {"shown_mean": n, "precision": p, "recall": r, "needed_recall": need,
            "route_recall": need if count("routed_on") else 0, "noise": n,
            "quiet": count("quiet_den"), "needed_hit": need, "f1": min(p, r)}


def _percentile(values: list, q: float) -> float:
    pos = (len(values) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def _interval(values: list):
    if not values:
        return None
    values = sorted(values)
    return [round(_percentile(values, 0.025), 4), round(_percentile(values, 0.975), 4)]


def verdict(ci, direction: int) -> str:
    """A difference's label from its 95% interval: one that crosses 0 is not
    distinguishable."""
    if ci is None:
        return "n/a"
    if ci[0] > 0:
        return "better" if direction > 0 else "worse" if direction < 0 else "higher"
    if ci[1] < 0:
        return "worse" if direction > 0 else "better" if direction < 0 else "lower"
    return "not distinguishable"


def bootstrap(cols: dict, positions: list, reference: str = REFERENCE, resamples: int = BOOT_RESAMPLES,
              seed: int = BOOT_SEED) -> dict:
    """Percentile 95% intervals by resampling the messages at `positions` with
    replacement, random.Random(seed), the same resamples for every system; and
    each other system's paired difference against `reference`.
    {"ci": {system: {metric: [lo, hi] or None}}, "diff": {system: {metric:
    {"ci", "verdict"}}}} (the point differences are the caller's)."""
    rng = random.Random(seed)
    n = len(positions)
    keys = [k for k, _, _ in METRICS]
    draws = {name: {k: [] for k in keys} for name in cols}
    deltas = {name: {k: [] for k in keys} for name in cols if name != reference}
    for _ in range(resamples if n else 0):
        idx = [positions[j] for j in rng.choices(range(n), k=n)]
        got = {name: metrics_of(col, idx) for name, col in cols.items()}
        ref = got.get(reference)
        for name, m in got.items():
            for k in keys:
                if m[k] is not None:
                    draws[name][k].append(m[k])
                if ref is not None and name != reference and m[k] is not None and ref[k] is not None:
                    deltas[name][k].append(m[k] - ref[k])
    direction = {k: d for k, _, d in METRICS}
    ci = {name: {k: _interval(v) for k, v in d.items()} for name, d in draws.items()}
    diff = {name: {k: {"ci": _interval(v), "verdict": verdict(_interval(v), direction[k])} for k, v in d.items()}
            for name, d in deltas.items()} if reference in cols else {}
    return {"ci": ci, "diff": diff}


def _rounded(m: dict) -> dict:
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}


def _point_diffs(point: dict, names: list, reference: str = REFERENCE) -> dict:
    ref = point.get(reference)
    out = {}
    for name in names:
        if name == reference or ref is None:
            continue
        out[name] = {k: (None if point[name][k] is None or ref[k] is None else round(point[name][k] - ref[k], 4))
                     for k, _, _ in METRICS}
    return out


def agreement(judged: dict, check: dict) -> dict:
    """Two judges over the memories both rated (ok messages only): exact
    agreement on 0/1/2, agreement on relevant (1 or 2) against not, Cohen's
    kappa on that split, and the item count."""
    first = {m["id"]: m["ratings"] for m in judged["messages"] if m["status"] == "ok"}
    pairs = []
    for m in check["messages"]:
        if m["status"] != "ok" or m["id"] not in first:
            continue
        for mid, r in m["ratings"].items():
            if mid in first[m["id"]]:
                pairs.append((first[m["id"]][mid], r))
    n = len(pairs)
    if not n:
        return {"items": 0, "exact": None, "relevant": None, "kappa": None}
    a = [int(x >= 1) for x, _ in pairs]
    b = [int(y >= 1) for _, y in pairs]
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return {"items": n, "exact": round(sum(1 for x, y in pairs if x == y) / n, 4), "relevant": round(po, 4),
            "kappa": round((po - pe) / (1 - pe), 4) if pe < 1 else None}


def _families(systems: list) -> list:
    """[(family, [(floor, system name)] by floor)]: every own-floor system with
    a floor, with its sweep points (<family>@<floor>)."""
    out = []
    for s in systems:
        if "@" in s["name"] or s["floor"] is None:
            continue
        points = [(p["floor"], p["name"]) for p in systems
                  if p["name"] == s["name"] or p["name"].startswith(s["name"] + "@")]
        out.append((s["name"], sorted(points)))
    return out


def _settled(boot: dict, counts: dict, names: list, reference: str = REFERENCE):
    """(ci, diff) of a bootstrap with ruling R15 applied: a metric a system takes
    over fewer than MIN_MESSAGES messages (rate_counts) has no interval, and a
    difference where either side does is TOO_FEW."""
    ci = {n: {k: (None if counts[n][k] < MIN_MESSAGES else v) for k, v in boot["ci"][n].items()} for n in names}
    diff = {n: {k: ({"ci": None, "verdict": TOO_FEW} if min(counts[n][k], counts[reference][k]) < MIN_MESSAGES
                    else d) for k, d in per.items()}
            for n, per in boot["diff"].items()}
    return ci, diff


def failure_cause(entry: dict) -> str:
    """Why the judge recorded a message failed, for the provenance (F12)."""
    if entry.get("reason") == OVER_CAP_REASON:
        return OVER_CAP_REASON
    return "call error" if call_error_failure(entry) else "judge reply unusable twice"


def ranked_systems(names: list) -> list:
    """Ruling K1: old and today, then per tree family its own-floor systems and
    its HEADLINE_POINT sweep point; only the names present."""
    own = [n for n in names if "@" not in n]
    out = [n for n in own if not tree_family(n)]
    for family in dict.fromkeys(tree_family(n) for n in own if tree_family(n)):
        out += [n for n in own if tree_family(n) == family]
        if family + HEADLINE_POINT in names:
            out.append(family + HEADLINE_POINT)
    return out


def _mean(values: list):
    return sum(values) / len(values) if values else None


def _tenth(v):
    return None if v is None else round(v, 1)


def rank_table(point: dict, counts: dict, names: list, routed=(), diff=None, reference: str = REFERENCE) -> dict:
    """The ranking of `names` from their point values (rulings K2, K3, K5):
    each counted metric scores 0-100 by min-max over `names`, flipped when
    lower is better, 50 for all when every value is equal; a metric under
    MIN_MESSAGES messages (rate_counts) or without a value for any system is
    left out for every system, and named. A group is the mean of its counted
    metrics' scores (None with none), overall the mean of the groups that have
    one. Rows by overall score, highest first; scores rounded to 0.1, the best
    of each score column by that rounding. `diff` holds the paired differences
    from today ({system: {metric: {"ci", "verdict"}}}, _settled); with it the
    systems whose needed-hit rate is better than today's (`beats_today`) rank
    first, every other below them, each part by overall score; `mark` is
    FINDS_LESS (interval below 0), NO_BETTER (crossing 0), TOO_FEW (no interval:
    under MIN_MESSAGES messages that need a memory), REFERENCE_MARK for today
    (`reference`: the system every other is compared against), None for a
    system that beats today. Without `diff`, or without the reference, no
    order rule and no mark. The scores stay; the overall column's best is the
    top row's (F5, memories #541, #542). `verdict` is False here (mark_verdict)."""
    direction = {k: d for k, _, d in METRICS}
    scores, notes = {}, []
    for _, _, _, keys, _ in RANK_GROUPS:
        for k in keys:
            few = [n for n in names if counts[n][k] < MIN_MESSAGES]
            missing = [n for n in names if point[n][k] is None]
            if few or missing:
                why = (f"{TOO_FEW}: under {MIN_MESSAGES} messages for {', '.join(few)}" if few
                       else f"no value for {', '.join(missing)}")
                notes.append(f"{_label(k)} left out of every score ({why}).")
                continue
            lo, hi = min(point[n][k] for n in names), max(point[n][k] for n in names)
            scores[k] = {n: 50.0 if hi == lo else ((hi - point[n][k]) if direction[k] < 0 else (point[n][k] - lo))
                         / (hi - lo) * 100 for n in names}
    groups = {n: {g: _mean([scores[k][n] for k in keys if k in scores]) for g, _, _, keys, _ in RANK_GROUPS}
              for n in names}
    overall = {n: _mean([s for s in groups[n].values() if s is not None]) for n in names}
    empty = [label for g, label, _, keys, _ in RANK_GROUPS if not any(k in scores for k in keys)]
    if empty and len(empty) < len(RANK_GROUPS):
        notes.append(f"{' and '.join(empty)}: no counted metric ({ABSENT}); overall is the mean of the other groups.")
    elif empty:
        notes.append(f"No group has a counted metric ({ABSENT}): there is no overall score.")
    shown = [k for _, _, _, keys, extra in RANK_GROUPS for k in keys + extra]
    hit = {n: (((diff or {}).get(n) or {}).get("needed_hit") or {}).get("verdict") for n in names}
    beats = {n for n in names if hit[n] == "better"}
    compare = diff is not None and reference in names
    mark = {n: (None if not compare or n in beats else REFERENCE_MARK if n == reference else
                {"worse": FINDS_LESS_OF.format(ref=reference), "not distinguishable": NO_BETTER_OF.format(ref=reference)}
                .get(hit[n], TOO_FEW)) for n in names}
    order = sorted(names, key=lambda n: (n not in beats, -overall[n] if overall[n] is not None else math.inf))
    rows = [{"name": n, "headline_point": "@" in n, "routed": n in routed, "beats_today": n in beats, "mark": mark[n],
             "verdict": False,
             "values": {k: point[n][k] for k in shown}, "n": {k: counts[n][k] for k in shown},
             "scores": {k: _tenth(scores[k][n]) for k in scores},
             "groups": {g: _tenth(s) for g, s in groups[n].items()}, "overall": _tenth(overall[n])} for n in order]
    best = {}
    for g in [g for g, *_ in RANK_GROUPS] + ["overall"]:
        got = [(r["name"], r["overall"] if g == "overall" else r["groups"][g]) for r in rows
               if g != "overall" or r["beats_today"] or not beats]
        top = max((s for _, s in got if s is not None), default=None)
        best[g] = [n for n, s in got if top is not None and s == top]
    return {"rows": rows, "counted": list(scores), "notes": notes, "best": best}


def ranking(cols: dict, names: list, routed: list, total: list, by_scope: dict, scope_order: list,
            diff=None, reference: str = REFERENCE) -> dict:
    """The overall ranking (ruling K6): one rank_table over every message, and
    one per scope of at least MIN_MESSAGES messages; the smaller scopes named.
    `diff` is the paired differences from today over every message when the
    caller has them (analyse); otherwise, and for every scope, the same
    bootstrap is run on the ranked systems at the table's messages, against
    `reference`."""
    ranked = ranked_systems(names)

    def table(pos, d=None):
        counts = {n: rate_counts(cols[n], pos) for n in ranked}
        if d is None:
            d = _settled(bootstrap({n: cols[n] for n in ranked}, pos, reference), counts, ranked, reference)[1]
        return rank_table({n: _rounded(metrics_of(cols[n], pos)) for n in ranked}, counts, ranked, routed, d,
                          reference)
    return {"systems": ranked, "headline_point": HEADLINE_POINT, "intro": RANK_INTRO_OF.format(ref=reference),
            "note": RANK_NOTE,
            "groups": [{"key": g, "label": lb, "short": sh, "counted": list(keys), "shown_only": list(extra)}
                       for g, lb, sh, keys, extra in RANK_GROUPS],
            "all": {"messages": len(total), **table(total, diff)},
            "scopes": [{"scope": s, "messages": len(by_scope[s]), **table(by_scope[s])}
                       for s in scope_order if len(by_scope[s]) >= MIN_MESSAGES],
            "too_few_scopes": [{"scope": s, "messages": len(by_scope[s])}
                               for s in scope_order if len(by_scope[s]) < MIN_MESSAGES]}


# Two judges side by side (SIMP-D1-168): each judge's metrics and its own
# ranking (the ranking above, over every message) on the messages both rated.
JUDGE_KEYS = ("precision", "f1", "needed_hit", "noise")
JUDGES_NOTE = ("The ranking is recomputed per judge on these messages; where the judges disagree on the winner, "
               "read the metric columns, not the score.")


def judge_label(judged: dict) -> str:
    """A judge by its model and effort, as the judged file records them."""
    return f"{judged.get('model')} {judged.get('effort')}"


def _ok_ids(judged: dict) -> set:
    return {m["id"] for m in judged.get("messages") or [] if m["status"] == "ok"}


def _judge_ranking(pool: dict, judged: dict, ids: set, names: list, routed: list,
                   reference: str = REFERENCE) -> dict:
    """ranking()'s table over every message for one judge, on the pool
    messages in `ids` only."""
    ratings = {m["id"]: m["ratings"] for m in judged.get("messages") or []
               if m["status"] == "ok" and m["id"] in ids}
    rows = [r for r in pool.get("messages") or [] if r["id"] in ratings]
    cols = {n: columns(rows, ratings, n) for n in ranked_systems(names)}
    return ranking(cols, names, routed, list(range(len(rows))), {}, [], reference=reference)["all"]


def mark_verdict(ranking_of: dict, name) -> None:
    """Mark the Verdict's system (`name`, None for no winner) in every table of
    one judge's ranking (memory #542); the order is left as it is."""
    for t in [ranking_of["all"]] + list(ranking_of["scopes"]):
        for r in t["rows"]:
            r["verdict"] = r["name"] == name


def _top_overall(label: str, table: dict) -> str:
    rows = table["rows"]
    if not rows or rows[0]["overall"] is None:
        return f"top overall score ({label}): no overall score"
    return f"top overall score ({label}): {rows[0]['name']} {rows[0]['overall']:.1f}"


def judges(pool: dict, judged: dict, check: dict, names: list, routed: list, reference: str = REFERENCE) -> dict:
    """The two judges compared like for like: on the pool messages both rated
    with status ok, per ranked system (K1) the JUDGE_KEYS metrics and the
    overall score of each judge's own ranking, and the difference check minus
    main (None where either side is missing or under MIN_MESSAGES messages).
    Rows in the main judge's ranking order (rank_table); none when the overlap is under
    MIN_MESSAGES. Columns are named by model and effort, `main` and `check`
    when both judges have the same."""
    pooled = {r["id"] for r in pool.get("messages") or []}
    main_ok, check_ok = _ok_ids(judged) & pooled, _ok_ids(check) & pooled
    both = main_ok & check_ok
    lm, lc = judge_label(judged), judge_label(check)
    labels = [lm, lc] if lm != lc else ["main", "check"]
    out = {"labels": labels, "messages": len(both), "main_messages": len(main_ok), "check_messages": len(check_ok),
           "keys": list(JUDGE_KEYS), "too_few": len(both) < MIN_MESSAGES, "note": JUDGES_NOTE, "rows": [],
           "notes": [], "best_lines": [], "check_best": None}
    lead = f"On the {len(both)} messages both judges rated"
    if out["too_few"]:
        out["intro"] = f"{lead}: {TOO_FEW} (under {MIN_MESSAGES})."
        return out
    intro = (f"{lead}: main judge {judged.get('model')}, effort {judged.get('effort')} (columns {labels[0]}), check "
             f"judge {check.get('model')}, effort {check.get('effort')} (columns {labels[1]}); a difference is "
             f"{labels[1]} minus {labels[0]}.")
    if len(both) < max(len(main_ok), len(check_ok)):
        intro += (f" The main judge rated {len(main_ok)} messages and the check judge {len(check_ok)}: every value "
                  f"here, the main judge's too, is computed on the {len(both)} both rated only.")
    out["intro"] = intro
    m, c = (_judge_ranking(pool, j, both, names, routed, reference) for j in (judged, check))
    other = {r["name"]: r for r in c["rows"]}
    for r in m["rows"]:
        o = other[r["name"]]
        cells = {}
        for k in JUDGE_KEYS:
            a, b, n = r["values"][k], o["values"][k], [r["n"][k], o["n"][k]]
            few = min(n) < MIN_MESSAGES
            cells[k] = {"main": a, "check": b, "n": n, "too_few": few,
                        "diff": None if few or a is None or b is None else round(b - a, 4)}
        a, b = r["overall"], o["overall"]
        cells["overall"] = {"main": a, "check": b, "diff": None if a is None or b is None else round(b - a, 1)}
        out["rows"].append({"name": r["name"], "headline_point": r["headline_point"], "cells": cells})
    out["notes"] = [f"{label}: {note}" for label, t in zip(labels, (m, c)) for note in t["notes"]]
    out["best_lines"] = [_top_overall(label, t) for label, t in zip(labels, (m, c))]
    if c["rows"] and c["rows"][0]["overall"] is not None:
        out["check_best"] = f"top overall score (check {lc}): {c['rows'][0]['name']} {c['rows'][0]['overall']:.1f}"
    return out


def analyse(pool: dict, sample: dict, judged: dict, check=None, reference: str = REFERENCE) -> dict:
    """Everything the markdown and the page show, from the pool and judged files.
    Every system, sweep points included, gets its 95% intervals and its paired
    difference from today (`reference`, report --reference) over the same
    resamples (ruling R13); a metric over fewer than MIN_MESSAGES messages
    gets neither (ruling R15)."""
    systems = list(pool.get("systems") or [])
    names = [s["name"] for s in systems]
    own = [n for n in names if "@" not in n]
    status = {m["id"]: m for m in judged.get("messages") or []}
    ratings = {mid: m["ratings"] for mid, m in status.items() if m["status"] == "ok"}
    rows = [r for r in pool.get("messages") or [] if r["id"] in ratings]
    scope_of = {m["id"]: m.get("scope") or "simplex_mind" for m in sample.get("messages") or []}
    cols = {n: columns(rows, ratings, n) for n in names}
    full = list(range(len(rows)))
    point = {n: _rounded(metrics_of(cols[n], full)) for n in names}
    counts = {n: rate_counts(cols[n], full) for n in names}
    ci, boot_diff = _settled(bootstrap(cols, full, reference), counts, names, reference)
    diffs = _point_diffs(point, names, reference)
    # Route recall: the tree systems of a pool that records `routed`; today has
    # none, so no system has a difference from it there (the key is left out).
    routed = [n for n in names if any(n in (r.get("routed") or {}) for r in pool.get("messages") or [])]
    diff = {n: {k: {"point": diffs[n][k], **boot_diff[n][k]} for k, _, _ in METRICS
                if not (k == ROUTE and reference not in routed)} for n in diffs}
    by_scope = {}
    for i, r in enumerate(rows):
        by_scope.setdefault(scope_of.get(r["id"], "simplex_mind"), []).append(i)
    scopes = []
    scope_order = sorted(by_scope, key=lambda s: (-len(by_scope[s]), s))
    for scope in scope_order:
        pos = by_scope[scope]
        sn = {n: rate_counts(cols[n], pos) for n in own}
        sci, _ = _settled(bootstrap({n: cols[n] for n in own}, pos), sn, own)
        scopes.append({"scope": scope, "messages": len(pos),
                       "systems": {n: {"point": _rounded(metrics_of(cols[n], pos)), "ci": sci[n], "n": sn[n]}
                                   for n in own}})
    sweep = [{"family": fam, "points": [{"floor": f, "name": n, **point[n], "ci": ci[n], "n": counts[n],
                                         "diff": diff.get(n), "routed": n in routed} for f, n in pts]}
             for fam, pts in _families(systems)]
    failed = [m for m in status.values() if m["status"] == "failed"]
    causes = {}
    for m in failed:
        causes[failure_cause(m)] = causes.get(failure_cause(m), 0) + 1
    # Per tree family ('tree:', 'tree.NAME:'): the own-floor system with the
    # highest F1, and the best sweep point, the family's point with the highest
    # F1, own floors included, picked after the fact from every point (only when
    # the pool was swept). best_tree / best_sweep: the bare family's.
    by_family = {}
    for family in dict.fromkeys(tree_family(n) for n in own if tree_family(n)):
        tree = [n for n in own if tree_family(n) == family]
        best = max((n for n in tree if point[n]["f1"] is not None), key=lambda n: point[n]["f1"], default=None)
        tree_points = [p for fam in sweep if tree_family(fam["family"]) == family for p in fam["points"]]
        pick = max((p for p in tree_points if p["f1"] is not None), key=lambda p: p["f1"], default=None) \
            if any("@" in p["name"] for p in tree_points) else None
        by_family[family] = {"best": best,
                             "sweep": {"name": pick["name"], "points": len(tree_points)} if pick else None}
    bare = by_family.get("tree:") or {}
    return {"systems": own, "reference": reference, "metric_defs": [{"key": k, "label": lb, "direction": d, "meaning": METRIC_MEANING[k]}
                                            for k, lb, d in METRICS],
            "headline_keys": list(HEADLINE), "rates": list(RATES), "min_messages": MIN_MESSAGES, "too_few": TOO_FEW,
            "point": {n: point[n] for n in own}, "ci": {n: ci[n] for n in own}, "n": {n: counts[n] for n in own},
            "diff": {n: diff[n] for n in own if n in diff},
            "routed": routed, "sweep": sweep, "scopes": scopes, "best_tree": bare.get("best"),
            "best_sweep": bare.get("sweep"), "best_by_family": by_family,
            "ranking": ranking(cols, names, routed, full, by_scope, scope_order, diff, reference),
            "agreement": agreement(judged, check) if check is not None else None,
            "judges": judges(pool, judged, check, names, routed, reference) if check is not None else None,
            "counts": {"pool": len(pool.get("messages") or []), "ok": len(rows), "failed": len(failed),
                       "failed_by": {c: causes[c] for c in sorted(causes)},
                       "not_judged": len(pool.get("messages") or []) - len(status),
                       "hook_skipped": sum(1 for r in rows if r.get("hook_skipped"))}}


# Several judges in one report (SIMP-D1-168 F5): each judge gets the whole
# analysis above on its own messages; the comparison takes the messages every
# judge rated. COMPARED_KEYS: the parts of an analysis the page's comparison reads.
COMPARED_KEYS = ("systems", "point", "ci", "n", "diff", "routed", "ranking")


def _side_rows(tables: list) -> list:
    """Piece 1's side-by-side rows for any number of judges: per ranked system,
    in the first judge's ranking order (rank_table), each JUDGE_KEYS metric and the overall
    score of every judge's own ranking, and each later judge's difference from
    the first (None where either side is missing or under MIN_MESSAGES)."""
    by_name = [{r["name"]: r for r in t["rows"]} for t in tables]
    rows = []
    for r in tables[0]["rows"]:
        same = [b[r["name"]] for b in by_name]
        cells = {}
        for k in JUDGE_KEYS:
            vals, n = [s["values"][k] for s in same], [s["n"][k] for s in same]
            few = [min(n[0], m) < MIN_MESSAGES for m in n[1:]]
            cells[k] = {"values": vals, "n": n, "too_few": few,
                        "diffs": [None if f or v is None or vals[0] is None else round(v - vals[0], 4)
                                  for f, v in zip(few, vals[1:])]}
        vals = [s["overall"] for s in same]
        cells["overall"] = {"values": vals, "diffs": [None if v is None or vals[0] is None else round(v - vals[0], 1)
                                                      for v in vals[1:]]}
        rows.append({"name": r["name"], "headline_point": r["headline_point"], "cells": cells})
    return rows


def compared(pool: dict, sample: dict, judged_list: list, labels: list, analyses: list) -> dict:
    """Every judge like for like, on the pool messages every judge rated with
    status ok: per judge its headline and ranking values (COMPARED_KEYS of
    analyse() over those messages: the judge's own analysis when it rated no
    others) and its best-overall line; the side-by-side rows; the agreement of
    every pair of judges over those messages. Nothing but the intro under
    MIN_MESSAGES shared messages."""
    pooled = {r["id"] for r in pool.get("messages") or []}
    own = [_ok_ids(j) & pooled for j in judged_list]
    shared = set.intersection(*own)
    out = {"labels": list(labels), "messages": len(shared), "own": [len(o) for o in own], "keys": list(JUDGE_KEYS),
           "too_few": len(shared) < MIN_MESSAGES, "note": JUDGES_NOTE, "judges": [], "side": [], "agreement": []}
    lead = f"On the {len(shared)} messages every judge rated"
    if out["too_few"]:
        out["intro"] = f"{lead}: {TOO_FEW} (under {MIN_MESSAGES})."
        return out
    out["intro"] = (f"{lead}: {', '.join(labels)}; a difference is a judge's value minus {labels[0]}'s, the first "
                    f"judge given.")
    if any(len(o) > len(shared) for o in own):
        out["intro"] += (" " + ", ".join(f"{lb} rated {len(o)}" for lb, o in zip(labels, own))
                         + f": every value here is computed on the {len(shared)} every judge rated only; each "
                           f"judge's own report below uses every message it rated.")
    narrowed = [{**j, "messages": [m for m in j.get("messages") or [] if m["id"] in shared]} for j in judged_list]
    on_shared = [a if o == shared else analyse(pool, sample, j, reference=a.get("reference", REFERENCE))
                 for a, o, j in zip(analyses, own, narrowed)]
    out["judges"] = [{"label": lb, "rank_line": rank_line(a, lb) or f"top overall score ({lb}): no overall score",
                      **{k: a[k] for k in COMPARED_KEYS}} for lb, a in zip(labels, on_shared)]
    out["side"] = _side_rows([a["ranking"]["all"] for a in on_shared])
    out["agreement"] = [{"labels": [labels[i], labels[k]], **agreement(narrowed[i], narrowed[k])}
                        for i in range(len(labels)) for k in range(i + 1, len(labels))]
    return out


# The verdict (SIMP-D1-171 F5): the page names the system that finds needed
# memories more often than today under every judge, from each judge's own
# analysis and its paired differences from today (bootstrap, _settled).
NO_WINNER_OF = "No system found needed memories more often than {ref} under every judge."
NO_WINNER = NO_WINNER_OF.format(ref=REFERENCE)


def _against_today(a: dict) -> dict:
    """{ranked system: {"point": its metrics, "diff": its paired differences
    from today or None}} of one analysis: own-floor systems from the analysis,
    the headline points from its sweep."""
    out = {n: {"point": a["point"][n], "diff": a["diff"].get(n)} for n in a["systems"]}
    out.update({p["name"]: {"point": p, "diff": p.get("diff")} for fam in a["sweep"] for p in fam["points"]
                if "@" in p["name"]})
    return {n: out[n] for n in a["ranking"]["systems"] if n in out}


def verdict_section(analyses: list, labels: list) -> dict:
    """The verdict over every judge given: the ranked systems (K1) whose
    needed-hit rate is better than today's (the 95% interval of the paired
    difference above 0) under every judge, ordered by their needed-hit rate
    averaged over the judges, highest first, a tie to the lower mean noise per
    message; the first is the winner, the next the runner-up. Each with its
    gain and its noise cost against today per judge. `lines` is what the
    markdown and the page both show under `headline`."""
    tables = [_against_today(a) for a in analyses]
    reference = analyses[0].get("reference", REFERENCE)
    names = [n for n in tables[0] if n != reference]

    def beats(t, n):
        d = (t.get(n) or {}).get("diff") or {}
        return (d.get("needed_hit") or {}).get("verdict") == "better"

    qualify = [n for n in names if all(beats(t, n) for t in tables)]
    mean = {n: {k: _mean([t[n]["point"][k] for t in tables]) for k in ("needed_hit", "noise")} for n in qualify}
    order = sorted(qualify, key=lambda n: (-mean[n]["needed_hit"],
                                           mean[n]["noise"] if mean[n]["noise"] is not None else math.inf))

    def entry(n):
        return {"name": n, "headline_point": "@" in n, "needed_hit": round(mean[n]["needed_hit"], 4),
                "noise": None if mean[n]["noise"] is None else round(mean[n]["noise"], 4),
                "judges": [{"label": lb, "needed_hit": t[n]["diff"]["needed_hit"], "noise": t[n]["diff"].get("noise")}
                           for lb, t in zip(labels, tables)]}
    winner, runner = (entry(order[0]) if order else None), (entry(order[1]) if len(order) > 1 else None)

    def named(e):           # plain text: the page shows it as it is, the markdown too
        return e["name"] + (" (headline point, fixed in advance)" if e["headline_point"] else "")
    rule = (f"the ranked system whose needed-hit rate is better than {reference}'s, the 95% interval of the paired "
            f"difference above 0")
    tie = ("among several, the one with the highest needed-hit rate{} wins, a tie going to the one with less "
           "noise per message.")
    if len(labels) == 1:
        intro = (f"One judge on this page ({labels[0]}): the verdict uses that judge alone. The winner is {rule}; "
                 + tie.format(""))
    else:
        intro = (f"The winner is {rule} under every judge on this page ({', '.join(labels)}); "
                 + tie.format(" averaged over the judges"))
    out = {"labels": list(labels), "intro": intro, "winner": winner, "runner_up": runner, "lines": []}
    if winner is None:
        out["headline"] = NO_WINNER_OF.format(ref=reference)
        return out
    over = "" if len(labels) == 1 else " averaged over the judges"
    out["headline"] = (f"Winner: {named(winner)}, needed-hit rate {_f(winner['needed_hit'])}{over}, "
                       f"noise per message {_f(winner['noise'])}.")
    out["lines"] = [f"{j['label']}: needed-hit rate {_diff_text(j['needed_hit'])} against {reference}; noise per message "
                    f"{_diff_text(j['noise']) if j['noise'] else 'n/a'}." for j in winner["judges"]]
    out["lines"].append(f"Runner-up: {named(runner)}, needed-hit rate {_f(runner['needed_hit'])}{over}, "
                        f"noise per message {_f(runner['noise'])}." if runner else
                        f"No runner-up: no other system found needed memories more often than {reference} under "
                        f"every judge.")
    return out


# The second signal (piece 3): right after a message, the agent fetched a
# memory itself, so the memory was needed and recall had not put it in front of
# the agent. A system that would have shown it is credited. No model, no rating.

MIN_LOOKUPS = 10               # under this many looked-up ids: no interval
# Ruling R12: each system's coverage over every message, and over the messages
# the live hook sees (a hook-skipped message shows nothing under any system).
SUBSETS = ("all messages", "messages the hook sees")
READ_CMD = re.compile(r"memory_read\.py|\bsimplex(?:\.exe)?\s+memory\s+read\b")
SEARCH_CMD = re.compile(r"hybrid_search\.py|\bsimplex(?:\.exe)?\s+memory\s+search\b")
# A memory id as history holds it: a text id since v7, an integer before it.
TEXT_ID = r"[A-Za-z0-9]+-[Mm]-[A-Za-z0-9]+-\d+"
ID_ARG = re.compile(r"--id(?:=|\s+)[\"']?(" + TEXT_ID + r"|\d+|\$\{?\w+\}?)")
SHELL_LOOP = re.compile(r"\bfor\s+(\w+)\s+in\s+([^;\n]*?)\s*[;\n]\s*do\b")
SUBSTITUTION = re.compile(r"\$\([^)]*\)|`[^`]*`")    # $(seq 1 3) in a for list is not a literal
SEGMENT_END = re.compile(r"\|\||&&|[;|\n]")
RESULT_ID = re.compile(r'"id":\s*(?:(\d+)|"(' + TEXT_ID + r')")')
CITED = re.compile(r"(?<![\w#&/])#(\d+)\b|(?<![\w-])(" + TEXT_ID + r")(?![\w-])")
DB_FOOTER = "**DB:**"          # the reply footer naming memories written that turn
DESCRIPTION = " | description: "


def command_of(content: str):
    """The shell command of a stored tool_use row ('[tool_use: Bash] command:
    ... | description: ...'), or None for a row without one (a Read of the
    script's file is not a fetch)."""
    head, sep, rest = (content or "").partition("] command: ")
    if not sep or not head.startswith("[tool_use:"):
        return None
    return rest.split(DESCRIPTION)[0]


def _history_id(text: str):
    """A memory id as a transcript wrote it: an old integer id from before
    v7, or a text id (upper-cased, as stored); None for anything else."""
    if text.isdigit():
        return int(text)
    return text.upper() if re.fullmatch(TEXT_ID, text) else None


def read_ids(command: str, clipped: bool = False) -> list:
    """The memory ids a command fetches with memory_read.py --id N (or simplex
    memory read --id N): a literal id (a text id, or a number from before
    v7), or a shell-loop variable whose for list holds literal ids. Anything
    else is skipped, and so is an id cut off at the end of a row ingest
    clipped."""
    text = command[:-3] if clipped and command.endswith("...") else command
    out = []
    for m in READ_CMD.finditer(text):
        end = SEGMENT_END.search(text, m.end())
        arg = ID_ARG.search(text, m.end(), end.start() if end else len(text))
        if arg is None:
            continue
        value = arg.group(1)
        if _history_id(value) is not None:
            if not (clipped and arg.end() == len(text)):
                out.append(_history_id(value))
            continue
        var = value.strip("${}")
        loops = [lp for lp in SHELL_LOOP.finditer(text, 0, m.start()) if lp.group(1) == var]
        if loops:
            words = [_history_id(w.strip("\"'")) for w in SUBSTITUTION.sub(" ", loops[-1].group(2)).split()]
            out += [w for w in words if w is not None]
    return out


# Ruling R14: what the user typed, as stored. A slash command raw (/clear) or as
# the harness echoes it, and a `!` shell command (its output is the harness's).
TYPED_PREFIXES = ("/", "<command-name>", "<command-message>", "<command-args>", "<bash-input>")


def ends_turn(text: str) -> bool:
    """A user text row ends a turn only when the user typed it, a prompt or a
    slash command, or when it is a compaction summary (ruling R14, refining
    R10). A harness-written row does not: a task notification, an
    auto-continue prompt, a skill body, an image note, a usage-limit note, an
    interrupt marker, `!` command output, a local command's caveat or output,
    a reminder or another bare leading tag."""
    t = (text or "").strip()
    if t.startswith(_common.COMPACTION_SUMMARY_PREFIX) or t.startswith(TYPED_PREFIXES):
        return True
    _, cdb = memory_tree._conversation_modules()
    return bool(t) and not (hook_state.is_task_notification(t) or hook_state.is_harness_prompt(t)
                            or cdb.is_harness_row(t) or harness_written(t) or LEADING_TAG.match(t) is not None)


def turn_after(con, uuid):
    """[(uuid, role, kind, content)] of the message's session after it, in
    sequence_num order, up to the next user text row that ends_turn (a
    tool_result row never ends it); None when the message's row is not found."""
    row = con.execute("SELECT session_id, sequence_num FROM messages WHERE uuid = ?", (uuid or "",)).fetchone()
    if row is None or row[1] is None:
        return None
    turn = []
    for r in con.execute("SELECT uuid, role, COALESCE(kind, 'text'), content FROM messages "
                         "WHERE session_id = ? AND sequence_num > ? ORDER BY sequence_num", row):
        if r[1] == "user" and r[2] == "text" and ends_turn(r[3]):
            break
        turn.append(r)
    return turn


def _result_of(turn: list, i: int):
    """The tool_result row of the tool_use at turn[i]: ingest stores both as
    <message uuid>#<tool-call id>, so it is the row with the same suffix
    (parallel calls interleave). A call ingest had no id for is stored as
    #tool_use-N and matches no result."""
    call = turn[i][0].partition("#")[2]
    for uuid, _, kind, content in turn[i + 1:]:
        if kind == "tool_result" and uuid.partition("#")[2] == call:
            return content
    return None


def fetched_in_turn(turn: list) -> list:
    """The memory ids the agent fetched in a turn, as the transcript wrote
    them (an integer from before v7, else a text id; lookups() maps them to
    stored ids), each once: memory_read --id N in turn order, then each id a
    memory search listed ("id": N) that an assistant text row of the same
    turn cites (#N, or a text id bare), not on a **DB:** footer line, in the
    order the search listed it."""
    reads, found, cited = [], [], set()
    for i, (_, role, kind, content) in enumerate(turn):
        if kind == "tool_use":
            command = command_of(content)
            if command is None:
                continue
            reads += read_ids(command, clipped=content.endswith("...") and DESCRIPTION not in content)
            if SEARCH_CMD.search(command):
                found += [_history_id(n or t) for n, t in RESULT_ID.findall(_result_of(turn, i) or "")]
        elif role == "assistant" and kind == "text":
            for line in (content or "").splitlines():
                if not line.lstrip().startswith(DB_FOOTER):
                    cited.update(_history_id(n or t) for n, t in CITED.findall(line))
    return list(dict.fromkeys(reads + [i for i in found if i in cited]))


def _same_prompt(excerpt: str, prompt: str) -> bool:
    """recall_log's prompt_excerpt is the start of the prompt: the whole prompt,
    or its first RECALL_PROMPT_CHARS characters (whitespace normalised)."""
    ex, p = " ".join((excerpt or "").split()), " ".join((prompt or "").split())
    return bool(ex) and (p == ex or (len(excerpt) >= hook_state.RECALL_PROMPT_CHARS and p.startswith(ex)))


def injected_for(hooks, session_id: str, prompt: str):
    """(matched, ids): whether hooks.db recall_log holds a row for this prompt
    (same session, prompt_excerpt the start of the prompt), and the ids the live
    hook injected in such rows."""
    try:
        rows = hooks.execute("SELECT prompt_excerpt, injected FROM recall_log WHERE session_id = ?",
                             (memory_recall.sanitize_session_id(session_id),)).fetchall()
    except sqlite3.Error:
        return False, set()
    matched, ids = False, set()
    for excerpt, injected in rows:
        if _same_prompt(excerpt, prompt):
            matched = True
            try:
                ids.update(i for i in json.loads(injected or "[]")
                           if isinstance(i, (int, str)) and not isinstance(i, bool))
            except (ValueError, TypeError):
                pass
    return matched, ids


def _stored_ids(path: Path, ids) -> dict:
    """{id: the id the memory.db copy at `path` stores} for memory ids from
    history (old integer ids from before v7, or text ids): memory_db's
    resolver on a copy at v7 (old_id). An id maps to itself when the copy is
    older, missing or unreadable, or the id does not resolve."""
    out = {i: i for i in ids}
    if not out or not _copy_exists(path):
        return out
    con = _ro(Path(path))
    try:
        if "old_id" in {r[1] for r in con.execute("PRAGMA table_info(memory_entries)")}:
            for i in out:
                out[i] = memory_db._resolve_on(con, i) or i
    except sqlite3.Error:
        return {i: i for i in out}
    finally:
        con.close()
    return out


def _copy_memories(path: Path, ids: list) -> dict:
    """{str(id): type, created_at, content} from a memory.db copy, read-only;
    {} when the file is not there."""
    if not ids or not _copy_exists(path):
        return {}
    con = _ro(Path(path))
    try:
        rows = con.execute(f"SELECT id, type, created_at, content FROM memory_entries "
                           f"WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    return {str(i): {"type": t, "created_at": c, "content": text} for i, t, c, text in rows}


def _coverage_intervals(covered: dict, totals: list, resamples: int = BOOT_RESAMPLES, seed: int = BOOT_SEED) -> dict:
    """{system: [lo, hi]}: percentile 95% intervals of covered / looked up,
    resampling the messages with a lookup, the same resamples for every system."""
    rng = random.Random(seed)
    n = len(totals)
    draws = {name: [] for name in covered}
    for _ in range(resamples if n else 0):
        idx = rng.choices(range(n), k=n)
        total = sum(totals[j] for j in idx)
        for name, cov in covered.items():
            draws[name].append(sum(cov[j] for j in idx) / total)
    return {name: _interval(v) for name, v in draws.items()}


def _coverage(subset: str, per: list, own: list) -> dict:
    """One subset's counts and, per system, covered / looked up with its
    interval (none under MIN_LOOKUPS ids)."""
    total = sum(len(keep) for _, keep in per)
    covered = {n: [len(set(keep) & set(r["shown"].get(n) or [])) for r, keep in per] for n in own}
    ci = {} if total < MIN_LOOKUPS else _coverage_intervals(covered, [len(keep) for _, keep in per])
    return {"name": subset, "with_lookups": len(per), "ids": total, "too_few": total < MIN_LOOKUPS,
            "systems": [{"name": n, "covered": sum(covered[n]), "total": total,
                         "share": round(sum(covered[n]) / total, 4) if total else None, "ci": ci.get(n)}
                        for n in own]}


def lookups(pool: dict, sample: dict) -> dict:
    """The second signal over every pool message, judged or not: the memories
    the agent fetched right after the message (fetched_in_turn), written before
    it (pool memories block, else the --db copy the pool names) and not
    injected by the live hook for that prompt; per own-floor system, the share
    of them it showed. Reads conversation_history.db and hooks.db read-only."""
    _, cdb = memory_tree._conversation_modules()
    history, hooks_path = Path(cdb.DB_PATH), Path(hook_state.DB_PATH)
    rows = list(pool.get("messages") or [])
    own = [s["name"] for s in pool.get("systems") or [] if "@" not in s["name"]]
    db_copy = Path((pool.get("db") or {}).get("path") or "")
    out = {"available": history.is_file(), "history": history.as_posix(), "messages": len(rows),
           "db_copy": db_copy.as_posix(), "db_copy_found": _copy_exists(db_copy), "hooks": hooks_path.is_file(),
           "turn_not_found": [], "recall_log_matched": 0, "recall_log_since": None,
           "left_out": {"injected": 0, "not_before": 0}, "per_message": [], "with_lookups": 0, "ids": 0,
           "too_few": True, "min_lookups": MIN_LOOKUPS, "subsets": [], "memories": {}}
    if not out["available"]:
        return out
    by_id = {m["id"]: m for m in sample.get("messages") or []}
    raw = {}
    con = _ro(history)
    hooks = _ro(hooks_path) if out["hooks"] else None
    try:
        if hooks is not None:
            try:
                out["recall_log_since"] = hooks.execute("SELECT MIN(created_at) FROM recall_log").fetchone()[0]
            except sqlite3.Error:
                pass
        for r in rows:
            m = by_id.get(r["id"]) or {}
            turn = turn_after(con, m.get("uuid"))
            if turn is None:
                out["turn_not_found"].append(r["id"])
                continue
            matched, injected = injected_for(hooks, m.get("session_id"), m.get("prompt") or "") \
                if hooks is not None else (False, set())
            out["recall_log_matched"] += int(matched)
            raw[r["id"]] = (fetched_in_turn(turn), injected)
    finally:
        con.close()
        if hooks is not None:
            hooks.close()
    # History from before v7 names memories by their old integer ids: each id as the copy stores it.
    stored = _stored_ids(db_copy, [i for ids, injected in raw.values() for i in [*ids, *injected]])
    fetched = {}
    for mid, (ids, injected) in raw.items():
        injected = {stored[i] for i in injected}
        ids = list(dict.fromkeys(stored[i] for i in ids))
        out["left_out"]["injected"] += sum(1 for i in ids if i in injected)
        fetched[mid] = [i for i in ids if i not in injected]
    pooled = pool.get("memories") or {}
    wanted = list(dict.fromkeys(i for ids in fetched.values() for i in ids if str(i) not in pooled))
    known = {**_copy_memories(db_copy, wanted), **pooled}
    per = []
    for r in rows:
        if r["id"] not in fetched:
            continue
        when = memory_tree._utc((by_id.get(r["id"]) or {}).get("timestamp"))
        keep = []
        for i in fetched[r["id"]]:
            made = memory_tree._utc((known.get(str(i)) or {}).get("created_at"))
            if when is not None and made is not None and made < when:
                keep.append(i)
            else:
                out["left_out"]["not_before"] += 1
        if keep:
            per.append((r, keep))
    out["per_message"] = [{"id": r["id"], "looked_up": keep, "hook_skipped": bool(r.get("hook_skipped"))}
                          for r, keep in per]
    out["with_lookups"] = len(per)
    out["ids"] = sum(len(keep) for _, keep in per)
    out["too_few"] = out["ids"] < MIN_LOOKUPS
    out["subsets"] = [_coverage(SUBSETS[0], per, own),
                      _coverage(SUBSETS[1], [(r, keep) for r, keep in per if not r.get("hook_skipped")], own)]
    out["memories"] = {str(i): {"type": known[str(i)].get("type"),
                                "created_at": known[str(i)].get("created_at"),
                                "content": known[str(i)].get("content")}
                       for _, keep in per for i in keep}
    return out


def lookup_caution(lk: dict) -> str:
    """The section's explanation, shared by the markdown and the page."""
    clip = memory_tree._conversation_modules()[0].TOOL_RESULT_CHARS
    return (f"A second signal with no model and no rating: when the agent, right after a message, fetched a memory "
            f"itself (memory_read --id N, or a memory search whose result it then cited as #N in the same turn), "
            f"it counts as a memory the agent fetched because today's recall did not show it. A system that would "
            f"have shown it is credited. So it can only credit systems that differ from today: a memory today's "
            f"recall showed is never looked up, and no system is marked down for missing it. It is not a check of "
            f"the judge. Ingest keeps only the first {clip} characters of a tool result, so a search result's ids "
            f"beyond that clip are not seen. Only memories written before the message count; a memory the live "
            f"hook injected for that same prompt (hooks.db recall_log) is left out, and so is a citation on the "
            f"reply footer's DB: line. Expect few: the agent rarely looks a memory up, so few messages have one, "
            f"and each id moves the share a lot. Each system has two rows: all messages, and the messages the live "
            f"hook sees (a message it skips shows nothing under any system, so its lookups only lower every share "
            f"alike). Under {lk['min_lookups']} looked-up ids in a row there is no interval, only \"{TOO_FEW}\".")


def lookup_summary(lk: dict) -> str:
    """One line of counts under the explanation, shared by the markdown and the page."""
    if not lk["available"]:
        return f"No conversation history at {lk['history']}: the second signal was not computed."
    since = f" (its rows start {lk['recall_log_since']}, so an earlier message has none)" \
        if lk["recall_log_since"] else ""
    hooks = "" if lk["hooks"] else " No hooks.db was found, so no injected memory was left out."
    copy = "" if lk["db_copy_found"] else (f" The --db copy {lk['db_copy']} was not found, so only pooled memories "
                                           f"could be dated.")
    return (f"Over all {lk['messages']} pool messages, judged or not: {lk['with_lookups']} with a looked-up memory, "
            f"{lk['ids']} looked-up ids. Turn not found: {len(lk['turn_not_found'])}. A matching recall_log row: "
            f"{lk['recall_log_matched']} messages{since}. Left out: {lk['left_out']['injected']} injected for that "
            f"prompt, {lk['left_out']['not_before']} written after the message or not in the copy."
            + hooks + copy)


def _covered_text(s: dict) -> str:
    return f"{_f(s['share'])} ({s['covered']} / {s['total']})"


def lookup_rows(lk: dict) -> list:
    """[(system, subset, messages with a lookup, covered text, interval text)],
    two rows per system: all messages, then the messages the hook sees."""
    out = []
    for i, name in enumerate(s["name"] for s in (lk["subsets"][0]["systems"] if lk["subsets"] else [])):
        for sub in lk["subsets"]:
            s = sub["systems"][i]
            out.append((name, sub["name"], sub["with_lookups"], _covered_text(s),
                        TOO_FEW if s["ci"] is None else _ci(s["ci"]).strip()))
    return out


# The markdown, one function per section, so a section can be added.

def _f(v) -> str:
    return "n/a" if v is None else f"{v:.2f}"


def _ci(ci) -> str:
    return "" if ci is None else f" [{ci[0]:.2f}, {ci[1]:.2f}]"


def _signed(v) -> str:
    return "n/a" if v is None else f"{v:+.2f}"


def _diff_text(d: dict) -> str:
    if d["verdict"] == TOO_FEW:
        return TOO_FEW
    ci = "" if d["ci"] is None else f" [{d['ci'][0]:+.2f}, {d['ci'][1]:+.2f}]"
    return f"{_signed(d['point'])}{ci} {d['verdict']}"


def _cell(value, ci, n: int, key: str, diff=None) -> str:
    """One metric's cell: the value, its interval and, for a rate, the messages
    it is taken over; then the difference from today when given. Under
    MIN_MESSAGES messages: the value, the count and TOO_FEW only (ruling R15)."""
    count = f" (n={n})" if key in RATES or n < MIN_MESSAGES else ""
    if n < MIN_MESSAGES:
        return f"{_f(value)}{count} {TOO_FEW}"
    return _f(value) + _ci(ci) + count + ("; " + _diff_text(diff) if diff else "")


def _system_cell(a: dict, name: str, key: str, with_diff: bool = True) -> str:
    """_cell for an own-floor system of the analysis; ABSENT for route recall
    where it does not exist."""
    if key == ROUTE and name not in a["routed"]:
        return ABSENT
    d = (a["diff"].get(name) or {}).get(key) if with_diff else None
    return _cell(a["point"][name][key], a["ci"][name][key], a["n"][name][key], key, d)


def _point_cell(p: dict, key: str) -> str:
    """_cell for a sweep point (it carries its own ci, n and diff)."""
    if key == ROUTE and not p.get("routed"):
        return ABSENT
    return _cell(p[key], p["ci"][key], p["n"][key], key, (p.get("diff") or {}).get(key))


def _kind(family: str) -> str:
    return family.rstrip(":")


def best_tree_text(a: dict, family: str = "tree:"):
    """The best own-floor system of a tree family by F1, with its headline
    metrics, shared by the markdown, the page and the command's output; None
    when the family has none."""
    best = ((a.get("best_by_family") or {}).get(family) or {}).get("best")
    if not best:
        return None
    return f"best {_kind(family)} system by F1: " + _headline_line(best, a)


def best_sweep_text(a: dict, family: str = "tree:"):
    """The best-sweep-point line of a tree family (ruling R13), shared by the
    markdown, the page and the command's output; None when the pool has no
    sweep."""
    b = ((a.get("best_by_family") or {}).get(family) or {}).get("sweep")
    if not b:
        return None
    kind = _kind(family)
    p = next(q for fam in a["sweep"] for q in fam["points"] if q["name"] == b["name"])
    against = ""
    if p.get("diff"):
        against = f"; against {a.get('reference', REFERENCE)}: " + ", ".join(
            f"{_label(k)} {_diff_text(p['diff'][k])}" for k in HEADLINE + ("f1",))
    lead = "Best sweep point" if kind == "tree" else f"Best sweep point of {kind}"
    return (f"{lead}: {b['name']}, the {kind} point with the highest F1: F1 {_cell(p['f1'], p['ci']['f1'], p['n']['f1'], 'f1')}"
            f"{against}. Caution: picked from {b['points']} points on this one sample; a fresh sample is needed to "
            f"confirm it.")


def best_lines(a: dict) -> list:
    """Per tree family, its best own-floor system, then its best sweep point."""
    out = []
    for family in a.get("best_by_family") or {}:
        out += [t for t in (best_tree_text(a, family), best_sweep_text(a, family)) if t]
    return out


def _table(headers: list, rows: list) -> list:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    return out + ["| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows]


def _direction_text(direction: int) -> str:
    return "higher is better" if direction > 0 else "lower is better" if direction < 0 else "neither better nor worse"


def _label(key: str) -> str:
    return next(lb for k, lb, _ in METRICS if k == key)


def _header(key: str) -> str:
    """A table header: the label with its direction arrow, ↑ higher is better, ↓ lower is better."""
    d = next(d for k, _, d in METRICS if k == key)
    return _label(key) + (" ↑" if d > 0 else " ↓" if d < 0 else "")


SCORE = "score"   # a _dir_row cell for a 0-100 score column of the ranking


def _dir_row(cells: list) -> list:
    """The subheader row under a table's headers, in italics: under a metric
    column (its key) the direction that is better, under a SCORE column higher
    is better; blank under any other column (None)."""
    direction = {k: d for k, _, d in METRICS}
    return ["" if c is None else f"*{_direction_text(1 if c == SCORE else direction[c])}*" for c in cells]


def md_verdict(ctx: dict) -> list:
    """The verdict (verdict_section), first; nothing when the report has none."""
    v = ctx.get("verdict")
    if v is None:
        return []
    return ["## Verdict", "", v["intro"], "", f"**{v['headline']}**"] + ([""] + [f"- {line}" for line in v["lines"]]
                                                                           if v["lines"] else [])


def md_provenance(ctx: dict) -> list:
    rows = [(r["what"], r["value"]) for r in ctx["provenance"]]
    return ["## Provenance", ""] + _table(["", ""], rows)


def md_headline(ctx: dict) -> list:
    a = ctx["analysis"]
    ref = a.get("reference", REFERENCE)
    out = ["## Headline", "", f"`{ref}` against each tree system at its own floor: the value with its 95% "
           f"interval and, for a rate, the number of messages it is taken over (n); then the paired difference from "
           f"`{ref}` with its interval. A difference whose interval crosses 0 is not distinguishable. A value "
           f"over fewer than {MIN_MESSAGES} messages shows only its count and \"{TOO_FEW}\".", ""]
    rows = [[f"`{n}`"] + [_system_cell(a, n, k) for k in HEADLINE]
            for n in a["systems"] if n == ref or tree_family(n)]
    return out + _table(["system"] + [_header(k) for k in HEADLINE], [_dir_row([None, *HEADLINE])] + rows)


def md_metrics(ctx: dict) -> list:
    a = ctx["analysis"]
    rows = []
    for n in a["systems"]:
        rows.append([f"`{n}`", str(a["point"][n]["shown"])] + [_system_cell(a, n, k, False) for k, _, _ in METRICS])
    return (["## Every system at its own floor", "", f"{a['counts']['ok']} judged messages. Intervals: 95%, "
             f"bootstrap over messages ({BOOT_RESAMPLES:,} resamples, seed {BOOT_SEED}). n: the messages a rate is "
             f"taken over; under {MIN_MESSAGES}, \"{TOO_FEW}\" instead of an interval.", ""]
            + _table(["system", "shown"] + [_header(k) for k, _, _ in METRICS],
                     [_dir_row([None, None] + [k for k, _, _ in METRICS])] + rows)
            + ["", "What each column means (↑ higher is better, ↓ lower is better):", ""]
            + [f"- **{lb}** ({_direction_text(d)}): {METRIC_MEANING[k]}" for k, lb, d in METRICS])


def md_sweep(ctx: dict) -> list:
    a = ctx["analysis"]
    out = ["## Floor sweep", "", f"Every floor of each family, with the same 95% intervals and paired difference "
           f"from `{a.get('reference', REFERENCE)}` as the systems at their own floors, over the same resamples. A "
           f"value over fewer than "
           f"{MIN_MESSAGES} messages shows only its count and \"{TOO_FEW}\".", ""]
    for line in best_lines(a):
        out += [line, ""]
    for fam in a["sweep"]:
        out += [f"### `{fam['family']}`", ""]
        out += _table(["floor", "system"] + [_header(k) for k in SWEEP_COLUMNS],
                      [_dir_row([None, None, *SWEEP_COLUMNS])]
                      + [[_f(p["floor"]), f"`{p['name']}`"] + [_point_cell(p, k) for k in SWEEP_COLUMNS]
                         for p in fam["points"]])
        out.append("")
    return out[:-1]


def md_scopes(ctx: dict) -> list:
    out = ["## Per scope", "", f"The same metrics within each scope, with 95% bootstrap intervals over that "
           f"scope's messages. A scope with few messages has wide intervals; a value over fewer than "
           f"{MIN_MESSAGES} messages shows only its count and \"{TOO_FEW}\".", ""]
    keys = ("shown_mean", "precision", "recall", "needed_hit", "noise", "quiet", "f1")
    rows = []
    for sc in ctx["analysis"]["scopes"]:
        for n, v in sc["systems"].items():
            rows.append([sc["scope"], str(sc["messages"]), f"`{n}`"]
                        + [_cell(v["point"][k], v["ci"][k], v["n"][k], k) for k in keys])
    return out + _table(["scope", "messages", "system"] + [_header(k) for k in keys],
                        [_dir_row([None, None, None, *keys])] + rows)


def _rank_columns(r: dict) -> list:
    """The ranking table's columns in order: (metric key, None) per metric of
    a group, then (None, group key); last (None, "overall")."""
    out = []
    for g in r["groups"]:
        out += [(k, None) for k in g["counted"] + g["shown_only"]] + [(None, g["key"])]
    return out + [(None, "overall")]


def _rank_header(r: dict, key, score) -> str:
    if score == "overall":
        return "overall"
    if score:
        return next(g["label"] for g in r["groups"] if g["key"] == score)
    return _header(key) + (" (not counted)" if any(key in g["shown_only"] for g in r["groups"]) else "")


def _rank_cell(row: dict, key, score, table: dict) -> str:
    """A ranking cell: a metric's value with its score in brackets when it is
    counted (n under MIN_MESSAGES shown); a group's or the overall score, the
    best of its column bold and starred."""
    if score:
        value = row["overall"] if score == "overall" else row["groups"][score]
        if value is None:
            return ABSENT
        return f"**{value:.1f}** *" if row["name"] in table["best"][score] else f"{value:.1f}"
    if key == ROUTE and not row["routed"]:
        return ABSENT
    n = row["n"][key]
    text = _f(row["values"][key]) + (f" (n={n})" if n < MIN_MESSAGES else "")
    return text + (f" ({row['scores'][key]:.0f})" if key in row["scores"] else "")


def _rank_name(name: str) -> str:
    return f"`{name}`" + (" (headline point, fixed in advance)" if "@" in name else "")


def rank_md(r: dict, table: dict) -> list:
    """One ranking table in markdown, with its direction row, its notes and the
    sentence on what the scores are not."""
    cols = _rank_columns(r)
    rows = [[_rank_name(row["name"]) + "".join(f" ({m})" for m in (VERDICT_MARK if row.get("verdict") else None,
                                                                    row.get("mark")) if m)]
            + [_rank_cell(row, k, sc, table) for k, sc in cols] for row in table["rows"]]
    out = _table(["system"] + [_rank_header(r, k, sc) for k, sc in cols],
                 [_dir_row([None] + [SCORE if sc else k for k, sc in cols])] + rows)
    return out + [""] + [f"- {note}" for note in table["notes"]] + ([""] if table["notes"] else []) + [r["note"]]


def md_ranking(ctx: dict) -> list:
    r = ctx["analysis"].get("ranking")
    if not r or not r["systems"]:
        return ["## Overall ranking", "", "No system to rank."]
    out = ["## Overall ranking", "", r["intro"], "", f"### All messages ({r['all']['messages']})", ""]
    out += rank_md(r, r["all"])
    for sc in r["scopes"]:
        out += ["", f"### Scope `{sc['scope']}` ({sc['messages']} messages)", ""] + rank_md(r, sc)
    if r["too_few_scopes"]:
        out += ["", f"Too few messages to rank (under {MIN_MESSAGES}): " + ", ".join(
            f"`{sc['scope']}` ({sc['messages']})" for sc in r["too_few_scopes"]) + "."]
    return out


def rank_line(a: dict, label=None):
    """The command's one-line summary of the ranking over every message, named
    `top overall score (<label>)` when a judge's label is given; None when no system
    has an overall score."""
    r = a.get("ranking")
    rows = (r or {}).get("all", {}).get("rows") or []
    if not rows or rows[0]["overall"] is None:
        return None
    best = r["all"]["best"]
    groups = ", ".join(f"{g['short']}: {(best[g['key']] or [ABSENT])[0]}" for g in r["groups"])
    name = f"top overall score ({label})" if label else "top overall score"
    return f"{name}: {rows[0]['name']} {rows[0]['overall']:.1f} ({groups})"


def _judge_cells(cell: dict, key: str) -> list:
    """One metric's (or the overall score's) three cells: main, check, difference."""
    if key == "overall":
        return [ABSENT if v is None else f"{v:.1f}" for v in (cell["main"], cell["check"])] + [
            ABSENT if cell["diff"] is None else f"{cell['diff']:+.1f}"]
    vals = [_f(v) + (f" (n={n})" if n < MIN_MESSAGES else "") for v, n in zip((cell["main"], cell["check"]), cell["n"])]
    return vals + [TOO_FEW if cell["too_few"] else _signed(cell["diff"])]


def md_judges(ctx: dict) -> list:
    """Two judges side by side (SIMP-D1-168); nothing without a --check file."""
    j = ctx["analysis"].get("judges")
    if j is None:
        return []
    out = ["## Judges side by side", "", j["intro"]]
    if j["too_few"]:
        return out
    if not j["rows"]:
        return out + ["", "No system to rank."]
    lm, lc = j["labels"]
    keys = j["keys"] + ["overall"]
    headers, dirs = ["system"], [None]
    for k in keys:
        name = "overall" if k == "overall" else _header(k)
        diff = "overall" if k == "overall" else _label(k)
        headers += [f"{name} ({lm})", f"{name} ({lc})", f"{diff} difference ({lc} minus {lm})"]
        dirs += [SCORE, SCORE, None] if k == "overall" else [k, k, None]
    rows = [[_rank_name(r["name"])] + [c for k in keys for c in _judge_cells(r["cells"][k], k)] for r in j["rows"]]
    out += [""] + _table(headers, [_dir_row(dirs)] + rows) + [""]
    if j["notes"]:
        out += [f"- {note}" for note in j["notes"]] + [""]
    return out + [f"- {line}" for line in j["best_lines"]] + ["", j["note"]]


def md_agreement(ctx: dict) -> list:
    ag = ctx["analysis"]["agreement"]
    if ag is None:
        return ["## Agreement", "", "Judge not cross-checked: no --check file was given."]
    return ["## Agreement", "", f"Second judge: {ctx['check_label']}. Over the memories both judges rated.", ""] + _table(
        ["items", "exact (0/1/2)", "relevant vs not", "Cohen's kappa (relevant vs not)"],
        [[str(ag["items"]), _f(ag["exact"]), _f(ag["relevant"]), _f(ag["kappa"])]])


def md_lookups(ctx: dict) -> list:
    lk = ctx["lookups"]
    out = ["## Second signal: memories the agent looked up", "", lookup_caution(lk), "", lookup_summary(lk)]
    if not lk["available"]:
        return out
    rows = [[f"`{name}`", sub, str(n), cov, ci] for name, sub, n, cov, ci in lookup_rows(lk)]
    if any(not sub["too_few"] for sub in lk["subsets"]):
        out += ["", f"Intervals: 95%, bootstrap over the row's messages with a lookup ({BOOT_RESAMPLES:,} "
                f"resamples, seed {BOOT_SEED})."]
    out += [""] + _table(["system", "messages", "with a lookup", "lookups covered", "95% interval"], rows)
    out += ["", "### Looked up per message", ""]
    if not lk["per_message"]:
        return out + ["No message has a looked-up memory."]
    return out + _table(["message", "looked-up ids"],
                        [[e["id"], ", ".join(str(i) for i in e["looked_up"])] for e in lk["per_message"]])


MD_SECTIONS = (md_verdict, md_provenance, md_headline, md_ranking, md_judges, md_metrics, md_sweep, md_scopes, md_agreement,
               md_lookups)


def render_md(ctx: dict) -> str:
    ref = ctx["analysis"].get("reference", REFERENCE)
    lines = ["# Recall evaluation: " + ("today's recall against the memory tree" if ref == REFERENCE else
                                       f"{ref} against every other system"), ""]
    for section in MD_SECTIONS:
        body = section(ctx)
        if body:                    # a section with nothing to say (md_judges without --check) is left out
            lines += body + [""]
    return "\n".join(lines)


def _tree_dbs(ref: dict) -> dict:
    return dict(ref.get("tree_dbs") or ({"": ref["tree_db"]} if ref.get("tree_db") else {}))


def tree_copies_of(pool: dict) -> dict:
    """{copy name: {path, sha256} or None} of a pool, '' the bare copy: its
    tree_dbs, or for an older pool its one tree_db as the bare copy; a tree
    family in the systems with no record maps to None. A merged pool names
    each side's copies '<side>:' and '<side>:NAME' (SIMP-D1-188)."""
    if pool.get("merged"):
        copies = {f"{side}:{name}": ref for side, given in (pool.get("sides") or {}).items()
                  for name, ref in _tree_dbs(given).items()}
    else:
        copies = _tree_dbs(pool)
    for s in pool.get("systems") or []:
        m = TREE_FAMILY.match(s["name"] or "")
        if m:
            copies.setdefault((f"{m.group(1)}:" if m.group(1) else "") + (m.group(2) or ""), None)
    return copies


def _family_of(name: str) -> str:
    """The system family of a tree copy name: 'tree:', 'tree.NAME:', '<side>:tree:' ..."""
    side, sep, bare = name.rpartition(":")
    return f"{side}{sep}{tree_label(bare)}:"


def tree_notes(values, pool: dict):
    """({copy name: note}, None) or (None, error line) for the --tree-note
    values: NAME=TEXT when NAME is a named tree copy of the pool, else TEXT
    for the bare copy (or the pool's only copy). One note per copy."""
    copies = tree_copies_of(pool)
    notes = {}
    for value in values or []:
        name, sep, text = str(value).partition("=")
        if not (sep and name and name in copies):
            name, text = ("" if "" in copies or len(copies) != 1 else next(iter(copies))), str(value)
            if name not in copies:
                return None, (f"--tree-note {value}: say which tree copy it describes, NAME=TEXT with NAME one of "
                              f"{', '.join(sorted(copies))}")
        if name in notes:
            return None, f"--tree-note: two notes for {_family_of(name)}"
        notes[name] = text
    return notes, None


def provenance(paths: dict, pool: dict, judged: dict, check, analysis: dict, tree_note, left_out=()) -> list:
    """The provenance rows; `tree_note` is {copy name: note} (tree_notes), and
    every tree copy gets a row naming its system family, path and sha256."""
    c = analysis["counts"]
    rows = [{"what": "sample", "value": f"{pool['sample']['path']} (sha256 {pool['sample']['sha256']})"},
            {"what": "pool", "value": f"{paths['pool']['path']} (sha256 {paths['pool']['sha256']})"},
            {"what": "judged", "value": f"{paths['judged']['path']} (sha256 {paths['judged']['sha256']})"},
            {"what": "judge", "value": f"{judged['model']}, effort {judged['effort']}, "
                                       f"${float(judged.get('spent_usd') or 0):.2f} in {judged.get('calls', 0)} calls"}]
    if check is not None:
        rows += [{"what": "check", "value": f"{paths['check']['path']} (sha256 {paths['check']['sha256']})"},
                 {"what": "second judge", "value": f"{check['model']}, effort {check['effort']}, "
                                                   f"${float(check.get('spent_usd') or 0):.2f}"}]
    rows += [{"what": "messages", "value": f"{c['pool']} in the pool; {c['ok']} judged and counted, "
                                           f"{c['not_judged']} not judged"},
             {"what": "failed", "value": f"{c['failed']}" + (" (" + ", ".join(
                 f"{k} {cause}" for cause, k in c["failed_by"].items()) + ")" if c["failed"] else "")
                 + "; left out of the metrics"},
             {"what": "hook skips", "value": f"{c['hook_skipped']} of the {c['ok']} counted messages: the live hook "
                                             f"skips them, so every system shows nothing; their memories are "
                                             f"still judged"},
             {"what": "harness-written", "value": f"{_harness_note(list(left_out))}: compaction summaries and "
                                                  f"other harness text, not the user's words, left out of every "
                                                  f"count (rulings R11, R18)"}]
    notes = tree_note if isinstance(tree_note, dict) else ({"": tree_note} if tree_note else {})
    for name, ref in tree_copies_of(pool).items():
        value = f"{ref['path']} (sha256 {ref['sha256']})" if ref else "not recorded in the pool"
        if notes.get(name):
            value += f"; {notes[name]}"
        rows.append({"what": f"tree copy, systems {_family_of(name)}", "value": value})
    return rows


# The provenance rows that depend on the judge: with several judges, one each,
# named by the judge's label; every other row once.
JUDGE_ROWS = ("judged", "judge", "messages", "failed", "hook skips")


def provenance_of_judges(per_judge: list, labels: list) -> list:
    """One provenance for several judges from each judge's provenance rows:
    the shared rows once, in place, and in the place of the judge's rows each
    judge's, named `<what> (<label>)`."""
    out = []
    for row in per_judge[0]:
        if row["what"] not in JUDGE_ROWS:
            out.append(row)
        elif row["what"] == JUDGE_ROWS[0]:
            out += [{**r, "what": f"{r['what']} ({lb})"} for lb, rows in zip(labels, per_judge)
                    for r in rows if r["what"] in JUDGE_ROWS]
    return out


def _first_words(text: str, n: int = 8) -> str:
    words = str(text or "").split()
    return " ".join(words[:n]) + (" …" if len(words) > n else "")


def _sweep_only(row: dict, ratings: dict, own: list) -> dict:
    """{str(memory id): text} for each relevant memory of a pool row that no
    system showed at its own floor: the sweep points that showed it, by family
    ("tree:V3 at 0.50, 0.55"), or "" when none did (F24)."""
    seen = set().union(*(row["shown"].get(n) or [] for n in own)) if own else set()
    out = {}
    for i in row["pool"]:
        if i in seen or ratings.get(str(i), -1) < 1:
            continue
        floors = {}
        for name, ids in row["shown"].items():
            if "@" in name and i in ids:
                fam, _, floor = name.partition("@")
                floors.setdefault(fam, []).append(floor)
        out[str(i)] = "; ".join(f"{fam} at {', '.join(fl)}" for fam, fl in floors.items())
    return out


def page_data(ctx: dict, pool: dict, sample: dict, judged: dict) -> dict:
    """The page's embedded JSON: the analysis, the provenance, the second
    signal and one entry per pool message for the explorer (with what the agent
    looked up, and the sweep points that showed a relevant memory no system
    showed at its own floor), with the memories they name."""
    a, lk = ctx["analysis"], ctx["lookups"]
    by_id = {m["id"]: m for m in sample.get("messages") or []}
    status = {m["id"]: m for m in judged.get("messages") or []}
    looked = {e["id"]: list(e["looked_up"]) for e in lk["per_message"]}
    msgs, used = [], set()
    for r in pool.get("messages") or []:
        s, j = by_id.get(r["id"]) or {}, status.get(r["id"])
        shown = {n: list(r["shown"].get(n) or []) for n in a["systems"]}
        used.update(r["pool"], looked.get(r["id"], []))
        msgs.append({"id": r["id"], "scope": s.get("scope") or "simplex_mind", "created_at": s.get("created_at"),
                     "prompt": s.get("prompt") or "", "turns": list(s.get("turns") or []),
                     "hook_skipped": bool(r.get("hook_skipped")),
                     "status": j["status"] if j else "not judged", "reason": (j or {}).get("reason") or "",
                     "ratings": dict((j or {}).get("ratings") or {}), "pool": list(r["pool"]), "shown": shown,
                     "sweep_only": _sweep_only(r, dict((j or {}).get("ratings") or {}), a["systems"]),
                     "looked_up": looked.get(r["id"], [])})
    memories = {**lk["memories"], **(pool.get("memories") or {})}
    mems = {str(i): {"type": memories.get(str(i), {}).get("type"),
                     "created_at": str(memories.get(str(i), {}).get("created_at") or "")[:10],
                     "content": memories.get(str(i), {}).get("content") or "",
                     "words": _first_words(memories.get(str(i), {}).get("content"))} for i in sorted(used, key=str)}
    return {"analysis": a, "provenance": ctx["provenance"], "scale": list(SCALE), "best_sweep": best_sweep_text(a),
            "best_lines": best_lines(a), "absent": ABSENT, "reference_mark": REFERENCE_MARK,
            "verdict_mark": VERDICT_MARK,
            "cross_checked": a["agreement"] is not None, "check_label": ctx.get("check_label"),
            "lookups": {**{k: v for k, v in lk.items() if k != "memories"}, "caution": lookup_caution(lk),
                        "summary": lookup_summary(lk), "rows": [list(r) for r in lookup_rows(lk)]},
            "messages": msgs, "memories": mems}


# What of a page's data belongs to one judge: the page keys, and per message.
PAGE_JUDGE_KEYS = ("analysis", "best_sweep", "best_lines", "cross_checked", "check_label")
MESSAGE_JUDGE_KEYS = ("status", "reason", "ratings", "sweep_only")


def page_data_of_judges(datas: list, labels: list, comparison: dict) -> dict:
    """The page's data for several judges, from each judge's page_data: what
    does not depend on the judge once (the first judge's), and `analyses`, one
    entry per judge in the order given, its label, its analysis, its other
    PAGE_JUDGE_KEYS and its MESSAGE_JUDGE_KEYS per message id; the page shows
    one at a time. `compared` is the comparison (compared())."""
    out = {k: v for k, v in datas[0].items() if k not in PAGE_JUDGE_KEYS}
    out["analyses"] = [{"label": lb, **{k: d[k] for k in PAGE_JUDGE_KEYS},
                        "judged": {m["id"]: {k: m[k] for k in MESSAGE_JUDGE_KEYS} for m in d["messages"]}}
                       for lb, d in zip(labels, datas)]
    out["compared"] = comparison
    return out


def render_page(data: dict) -> str:
    # Every "<" inside the JSON is escaped, so no memory text can close the script block.
    blob = json.dumps(data, ensure_ascii=False, sort_keys=False).replace("<", "\\u003c")
    return PAGE_TEMPLATE.replace("/*DATA*/", blob)


def _headline_line(name: str, a: dict) -> str:
    parts = [f"{_label(k)} {_system_cell(a, name, k, False)}" for k in HEADLINE + ("f1",)]
    return f"{name}: " + ", ".join(parts)


def open_page(path: Path) -> None:
    """Open the page with the OS opener; raises OSError when it cannot."""
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # noqa: S606 (Windows only)
        return
    opener = shutil.which("open" if sys.platform == "darwin" else "xdg-open")
    if not opener:
        raise OSError("no opener found (xdg-open or open)")
    subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# The reference report compares every system against when --reference is not
# given: today, else the old side's tree:V6 of a merged pool (SIMP-D1-188).
DEFAULT_REFERENCES = (REFERENCE, "old:tree:V6")


def reference_of(systems: list, given=None):
    """(reference, None) or (None, error line): the own-floor system every other
    is compared against. `given` when the pool has it, else the first of
    DEFAULT_REFERENCES the pool has; refused naming the choices."""
    own = [s["name"] for s in systems if "@" not in s["name"]]
    if given is not None:
        if given in own:
            return given, None
        return None, f"--reference {given}: the pool has no such system at its own floor; one of {', '.join(own)}"
    for name in DEFAULT_REFERENCES:
        if name in own:
            return name, None
    return None, (f"the pool has neither {' nor '.join(DEFAULT_REFERENCES)}: name the system every other is compared "
                  f"against with --reference SYSTEM, one of {', '.join(own)}")


def cmd_report(pool_path: Path, judged_paths, check_path, out_dir, tree_note, open_it: bool, reference=None) -> int:
    """The report. `judged_paths` is one judged file or several (SIMP-D1-168 F5):
    with several, each gets the whole analysis on its own messages, the page
    shows one judge at a time with the judges compared above, and the markdown
    is the first judge's report with every judged file in its provenance.
    `reference` is --reference (reference_of: None picks the default)."""
    judged_paths = [judged_paths] if isinstance(judged_paths, (str, Path)) else list(judged_paths)
    # A folder its two files go into: never at or inside a live store's place (SIMP-D1-180).
    refused = memory_db.live_store_refusal(out_dir, folder=True) if out_dir is not None else ""
    if refused:
        print(f"ERROR --out-dir {out_dir} {refused}; the report goes to another folder")
        return 1
    pool, sample, err = load_pool(pool_path)
    if err:
        print(err)
        return 1
    reference, err = reference_of(pool.get("systems") or [], reference)
    if err:
        print(f"ERROR {err}")
        return 1
    if len(judged_paths) > 1 and check_path is not None:
        print("ERROR --check takes one --judged: with several --judged every pair of judges is compared, so give "
              "the check file as one more --judged")
        return 1
    paths = {"pool": _file(pool_path)}
    loaded = []
    for flag, path in [("judged", p) for p in judged_paths] + ([("check", check_path)] if check_path is not None else []):
        data, err = _read_json(path, "recall-eval-judged", "judged file")
        if err:
            print(err)
            return 1
        if (data.get("pool") or {}).get("sha256") != paths["pool"]["sha256"]:
            print(f"ERROR --{flag} {path} was judged on another pool (its pool sha256 differs)")
            return 1
        loaded.append((flag, path, data, _file(path)))
    judges_given = [(path, data, ref) for flag, path, data, ref in loaded if flag == "judged"]
    labels = [judge_label(data) for _, data, _ in judges_given]
    for i, lb in enumerate(labels):
        if lb in labels[:i]:
            print(f"ERROR --judged {judges_given[labels.index(lb)][0]} and --judged {judges_given[i][0]} were judged "
                  f"by the same model and effort ({lb}): give each judge once")
            return 1
    paths["judged"] = judges_given[0][2]
    check = next((data for flag, _, data, _ in loaded if flag == "check"), None)
    if check is not None:
        paths["check"] = loaded[-1][3]
    notes, err = tree_notes(tree_note, pool)
    if err:
        print(f"ERROR {err}")
        return 1
    copies = tree_copies_of(pool)
    if not notes and len(copies) <= 1:
        print("WARN no --tree-note given: say how the tree copy differs from the automatic build, if it does")
    else:
        for name in copies:
            if name not in notes:
                print(f"WARN no --tree-note for the copy of systems {_family_of(name)} "
                      f"(--tree-note {name + '=TEXT' if name else 'TEXT'}): say how that tree copy differs from the "
                      f"automatic build, if it does")
    # Rulings R11, R18: harness-written messages sampled before sample skipped them
    # are left out of every count, without re-sampling, so the judged files stay valid.
    left_out = [m["id"] for m in sample.get("messages") or [] if harness_written(m.get("prompt"))]
    pool = {**pool, "messages": [r for r in pool.get("messages") or [] if r["id"] not in left_out]}

    def kept(j):
        return {**j, "messages": [m for m in j.get("messages") or [] if m["id"] not in left_out]}
    judged_list = [kept(data) for _, data, _ in judges_given]
    judged = judged_list[0]
    if check is not None:
        check = kept(check)
    analyses = [analyse(pool, sample, j, check, reference) for j in judged_list]
    analysis = analyses[0]
    lk = lookups(pool, sample)
    per_judge = [provenance({**paths, "judged": ref}, pool, j, check, a, notes, left_out)
                 for (_, _, ref), j, a in zip(judges_given, judged_list, analyses)]
    verdict_of = verdict_section(analyses, labels)
    winner = (verdict_of["winner"] or {}).get("name")
    for a in analyses:
        mark_verdict(a["ranking"], winner)
    ctxs = [{"analysis": a, "verdict": verdict_of,
             "provenance": per_judge[0] if len(per_judge) == 1 else provenance_of_judges(per_judge, labels),
             "check_label": f"{check['model']}, effort {check['effort']}" if check is not None else None,
             "lookups": lk} for a in analyses]
    ctx = ctxs[0]
    if len(judged_list) == 1:
        page = page_data(ctx, pool, sample, judged)
    else:
        comparison = compared(pool, sample, judged_list, labels, analyses)
        for j in comparison["judges"]:
            mark_verdict(j["ranking"], winner)
        page = page_data_of_judges([page_data(c, pool, sample, j) for c, j in zip(ctxs, judged_list)], labels,
                                   comparison)
    page["verdict"] = verdict_of
    out_dir = Path(out_dir) if out_dir is not None else Path(pool_path).parent
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in ((MD_NAME, render_md(ctx)), (PAGE_NAME, render_page(page))):
        with open(out_dir / name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print(f"OK report written to {out_dir}: {MD_NAME}, {PAGE_NAME}")
    if reference in analysis["point"]:
        print(_headline_line(reference, analysis))
    for line in best_lines(analysis):
        print(line)
    first = labels[0] if len(labels) > 1 else None
    if rank_line(analysis, first):
        print(rank_line(analysis, first))
    if (analysis.get("judges") or {}).get("check_best"):
        print(analysis["judges"]["check_best"])
    for lb, a in zip(labels[1:], analyses[1:]):
        print(rank_line(a, lb) or f"top overall score ({lb}): no overall score")
    if open_it:
        try:
            open_page(out_dir / PAGE_NAME)
        except OSError as e:
            print(f"WARN could not open the page: {e}")
    return 0


PAGE_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recall comparison</title>
<style>
:root{
  --bg:#f6f5f1;--panel:#ffffff;--ink:#1d1d1b;--muted:#6b6a65;--line:#d9d6cc;--mark:#fff1a8;
  --good:#2f6f4f;--good-bg:#e3f0e8;--bad:#a23b2a;--bad-bg:#f7e2dc;--same:#6b6a65;--same-bg:#ecebe6;
  --r2:#2f6f4f;--r2-bg:#dcefe3;--r1:#3d5a99;--r1-bg:#e5ebf7;--r0:#8a5a14;--r0-bg:#f5ead6;--rn:#6b6a65;--rn-bg:#ecebe6;
  --c1:#3d5a99;--c2:#c2410c;--c3:#2f6f4f;--c4:#7e3fa0;--c5:#a16207;--c6:#0e7490;--c7:#6b6a65;
}
@media (prefers-color-scheme: dark){
  :root{--bg:#161614;--panel:#20201d;--ink:#ecebe6;--muted:#9c9a92;--line:#38372f;--mark:#5a4e10;
  --good:#7fcfa2;--good-bg:#1d3329;--bad:#f0907c;--bad-bg:#3d1f19;--same:#9c9a92;--same-bg:#2a2a26;
  --r2:#7fcfa2;--r2-bg:#1d3329;--r1:#9db4ee;--r1-bg:#1f2841;--r0:#e2b46a;--r0-bg:#382a14;--rn:#9c9a92;--rn-bg:#2a2a26;
  --c1:#9db4ee;--c2:#fb923c;--c3:#7fcfa2;--c4:#d8a4f0;--c5:#facc15;--c6:#67e8f9;--c7:#9c9a92;}
}
*{box-sizing:border-box}
html,body{background:var(--bg)}
body{margin:0;color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:28px 16px 80px}
h1{font-size:26px;margin:0 0 4px}
h2{font-size:19px;margin:30px 0 10px}
.sub{color:var(--muted);margin:0 0 18px}
code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.92em}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin-bottom:14px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;white-space:nowrap}
td small{color:var(--muted);display:block;font-size:12px}
.prov td:first-child{color:var(--muted);white-space:nowrap}
.prov td{overflow-wrap:anywhere}
.v{font-weight:650}
.d{display:block;font-size:12px;border-radius:6px;padding:0 6px;margin-top:2px;width:max-content;max-width:100%}
.d.better{color:var(--good);background:var(--good-bg)}
.d.worse{color:var(--bad);background:var(--bad-bg)}
.d.same{color:var(--same);background:var(--same-bg)}
.bars{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.bars .panel{margin:0}
.meaning{color:var(--muted);font-size:13px;margin:-4px 0 8px;line-height:1.4}
.verdict{font-size:16px;margin:4px 0 10px}
small.less{color:var(--bad)}
small.ref{font-style:italic}
small.win{color:var(--good);font-weight:650}
.dirrow th{padding-top:0}
.best{font-weight:700}
.dir{font-size:12px;font-weight:500;color:var(--muted);border:1px solid var(--line);border-radius:6px;padding:0 6px;margin-left:4px;white-space:nowrap}
.bars h3{margin:0 0 6px;font-size:14.5px}
svg{display:block;width:100%;height:auto}
svg text{fill:var(--ink);font:11px system-ui,-apple-system,"Segoe UI",sans-serif}
svg .axis{stroke:var(--line)}
svg .muted{fill:var(--muted)}
.legend{display:flex;flex-wrap:wrap;gap:10px;font-size:13px;margin-top:6px}
.legend span{display:inline-flex;align-items:center;gap:5px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px}
.boxes{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.boxes .panel p{margin:4px 0}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
input[type=search],select{padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--ink);font:inherit}
input[type=search]{flex:1;min-width:200px}
.count{color:var(--muted);font-size:13px}
.msg{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin-bottom:12px}
.msg header{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;margin-bottom:4px}
.msg header small{color:var(--muted)}
.badge{font-size:11.5px;padding:1px 8px;border-radius:99px;font-weight:600;background:var(--same-bg);color:var(--same)}
.badge.warn{background:var(--r0-bg);color:var(--r0)}
.badge.fail{background:var(--bad-bg);color:var(--bad)}
.ptxt{white-space:pre-wrap;word-break:break-word;margin:4px 0}
details{margin:4px 0;font-size:13.5px}
details summary{cursor:pointer;color:var(--muted)}
details ol{margin:4px 0;padding-left:22px}
details li{white-space:pre-wrap;word-break:break-word;margin:4px 0;color:var(--muted)}
.sys{display:flex;gap:8px;align-items:flex-start;padding:4px 0;border-top:1px dashed var(--line)}
.sname{flex:none;width:96px;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12.5px;color:var(--muted);padding-top:3px}
.chips{display:flex;flex-wrap:wrap;gap:5px}
.chip{font:inherit;font-size:12.5px;border:0;border-radius:7px;padding:2px 8px;cursor:pointer;text-align:left}
.chip small{opacity:.75;margin-left:4px}
.chip.r2{background:var(--r2-bg);color:var(--r2)}
.chip.r1{background:var(--r1-bg);color:var(--r1)}
.chip.r0{background:var(--r0-bg);color:var(--r0)}
.chip.rn{background:var(--rn-bg);color:var(--rn)}
.chip.lk{box-shadow:inset 0 0 0 2px var(--c4)}
.chip .lkm{opacity:1;color:var(--c4);font-weight:600}
.none{color:var(--muted);font-size:12.5px;font-style:italic;padding-top:2px}
.full{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:6px 0;background:var(--bg);white-space:pre-wrap;word-break:break-word;font-size:14px}
.hidden{display:none}
#judgepick{margin:0 0 12px}
#judgepick button{font:inherit;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--ink);padding:5px 12px;margin:0 6px 6px 0;cursor:pointer}
#judgepick button.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
@media (max-width:560px){.sys{flex-direction:column;gap:2px}.sname{width:auto}main{padding:18px 10px 60px}}
</style>
</head>
<body>
<main>
<h1>Recall comparison</h1>
<div id="judgepick" hidden></div>
<div id="verdictsec" hidden>
<h2>Verdict</h2>
<p class="sub" id="verdictintro"></p>
<div class="panel" id="verdict"></div>
</div>
<p class="sub" id="lede"></p>
<div class="panel scroll"><table class="prov" id="prov"></table></div>

<div id="comparesec" hidden>
<h2>Judges compared</h2>
<p class="sub" id="compareintro"></p>
<div id="compare"></div>
</div>

<h2>Headline: <span class="refname">today</span> against each tree system</h2>
<p class="sub" id="headnote"></p>
<div class="panel scroll"><table id="headline"></table></div>

<h2>Overall ranking</h2>
<p class="sub" id="rankintro"></p>
<div id="ranking"></div>

<div id="judgesec" hidden>
<h2>Judges side by side</h2>
<p class="sub" id="judgesintro"></p>
<div id="judges"></div>
</div>

<h2>Every system at its own floor</h2>
<div class="bars" id="bars"></div>

<h2>Precision against recall across the floor sweep</h2>
<p class="sub">One line per system across its floors. The large dot is the system at its own floor; hover over a point for its floor, its values with their intervals and its difference from <span class="refname">today</span> (no tooltip on a phone).</p>
<p class="sub" id="bestsweep"></p>
<div class="panel"><div class="legend" id="prlegend"></div><div id="pr"></div></div>
<div class="panel scroll" id="sweeptables"></div>

<h2>Per scope</h2>
<div class="panel scroll"><table id="scopes"></table></div>

<div class="boxes">
  <div class="panel" id="agree"></div>
  <div class="panel" id="meaning"></div>
</div>

<h2>Second signal: memories the agent looked up</h2>
<div class="panel" id="lookups"></div>

<h2>Per message</h2>
<div class="bar">
  <input type="search" id="q" placeholder="Filter by any word in a message">
  <select id="scope"></select>
  <select id="kind">
    <option value="all">all messages</option>
    <option value="needed">a needed memory in the pool</option>
    <option value="missed">a relevant memory no system showed at its own floor</option>
    <option value="skipped">hook skips this message</option>
    <option value="failed">judge failed or not judged</option>
  </select>
  <span class="count" id="count"></span>
</div>
<div class="legend" id="chiplegend"></div>
<div id="msgs"></div>
</main>

<script type="application/json" id="data">/*DATA*/</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Several judges (SIMP-D1-168 F5): D.analyses holds one entry per judge; show(i) puts judge i's parts into D and
// draws the whole page from them, so every judge gets the same page. One judge: D.analysis, drawn once.
const JUDGES = D.analyses || null;
// The verdict (SIMP-D1-171 F5) is over every judge: drawn once, the judge switch leaves it as it is.
if (D.verdict) {
  document.getElementById('verdictsec').hidden = false;
  document.getElementById('verdictintro').textContent = D.verdict.intro;
  document.getElementById('verdict').innerHTML = '<p class="verdict"><strong>' + esc(D.verdict.headline) +
    '</strong></p>' + D.verdict.lines.map(l => '<p class="meaning">' + esc(l) + '</p>').join('');
}
function show(pick) {
if (JUDGES) {
  const P = JUDGES[pick];
  for (const k of ['analysis', 'best_sweep', 'best_lines', 'cross_checked', 'check_label']) D[k] = P[k];
  for (const m of D.messages) Object.assign(m, P.judged[m.id]);
  document.querySelectorAll('#judgepick button').forEach((b, i) => b.classList.toggle('on', i === pick));
}
const A = D.analysis;
const f2 = v => v == null ? 'n/a' : Number(v).toFixed(2);
const sg = v => v == null ? 'n/a' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(2);
const iv = c => c ? '[' + f2(c[0]) + ', ' + f2(c[1]) + ']' : '';
const arrow = d => d > 0 ? ' ↑' : d < 0 ? ' ↓' : '';
const dirText = d => d > 0 ? 'higher is better' : d < 0 ? 'lower is better' : 'neither better nor worse';
const label = k => { const m = A.metric_defs.find(m => m.key === k); return m.label + arrow(m.direction); };
// The subheader row under a table's headers: which direction is better under each metric column
// (its key), higher is better under a 0-100 score column ('score'), blank elsewhere (null).
const dirOf = c => c === 'score' ? dirText(1) : dirText(A.metric_defs.find(m => m.key === c).direction);
const dirRow = cells => '<tr class="dirrow">' + cells.map(c => '<th>' + (c == null ? '' :
  '<span class="dir">' + esc(dirOf(c)) + '</span>') + '</th>').join('') + '</tr>';
const RATE = new Set(['precision','recall','needed_recall','route_recall','quiet','needed_hit','f1']);
// Route recall exists only for a tree system of a pool that records what the walk routed.
const ROUTED = new Set(A.routed || []), absent = (n, k) => k === 'route_recall' && !ROUTED.has(n);
const COLORS = ['--c1','--c3','--c4','--c5','--c6'];   // --c2 is the reference's (today), --c7 old's, as in the bars
// The system every other is compared against (report --reference) and a tree system's name, a merged pool's
// side prefix included (TREE_FAMILY).
const REF = A.reference || 'today', TREE = /^([a-z0-9-]+:)?tree(\.[a-z0-9]+)?:/;
document.querySelectorAll('.refname').forEach(e => { e.textContent = REF; });
const C = A.counts;
// Ruling R15: a value over fewer than A.min_messages messages shows its count and A.too_few only.
const MINM = A.min_messages, TOO = A.too_few, NRATE = new Set(A.rates);
const cnt = (k, n) => (NRATE.has(k) || n < MINM) ? ' (n=' + n + ')' : '';
const dcls = d => d.verdict === 'better' ? 'better' : d.verdict === 'worse' ? 'worse' : 'same';
const cellH = (v, c, n, k, d) => {
  if (n < MINM) return '<span class="v">' + f2(v) + '</span><small>' + esc(cnt(k, n) + ' ' + TOO) + '</small>';
  let h = '<span class="v">' + f2(v) + '</span><small>' + iv(c) + esc(cnt(k, n)) + '</small>';
  if (d) h += '<span class="d ' + dcls(d) + '">' + (d.verdict === TOO ? esc(TOO) : sg(d.point) + ' ' + iv(d.ci) + ' ' + esc(d.verdict)) + '</span>';
  return h;
};
const cellT = (p, k) => p.n[k] < MINM ? f2(p[k]) + cnt(k, p.n[k]) + ' ' + TOO : f2(p[k]) + ' ' + iv(p.ci[k]) + cnt(k, p.n[k]);
const SWEPT = A.sweep.some(f => f.points.length > 1);
const diffT = d => !d ? '' : d.verdict === TOO ? TOO : sg(d.point) + ' ' + iv(d.ci) + ' ' + d.verdict;

document.getElementById('lede').textContent =
  'A model read ' + C.ok + ' real messages and rated every memory any system could have shown, 0 (not relevant), ' +
  '1 (somewhat) or 2 (needed), without knowing which system showed what. Precision is the share of shown memories ' +
  'that were relevant; recall is the share of relevant memories that were shown. Every metric carries a 95% interval, ' +
  'sweep points included, and each rate the number of messages it is taken over (n); a value over fewer than ' + MINM +
  ' messages shows only its count and "' + TOO + '".';
document.getElementById('prov').innerHTML = D.provenance.map(r =>
  '<tr><td>' + esc(r.what) + '</td><td>' + esc(r.value) + '</td></tr>').join('') +
  (D.cross_checked || D.compared ? '' : '<tr><td>agreement</td><td>judge not cross-checked</td></tr>');

// Headline
document.getElementById('headnote').textContent = 'Each cell: the value and its interval; under it, for a tree ' +
  'system, the difference from ' + REF + '. Green or red only when the difference’s interval excludes 0. ' +
  '↑ higher is better, ↓ lower is better.';
(function () {
  const keys = A.headline_keys, names = A.systems.filter(n => n === REF || TREE.test(n));
  let h = '<thead><tr><th>system</th>' + keys.map(k => '<th>' + esc(label(k)) + '</th>').join('') + '</tr>' +
    dirRow([null].concat(keys)) + '</thead>';
  for (const n of names) {
    h += '<tr><td><code>' + esc(n) + '</code></td>';
    for (const k of keys) h += '<td>' + cellH(A.point[n][k], A.ci[n][k], A.n[n][k], k, (A.diff[n] || {})[k]) + '</td>';
    h += '</tr>';
  }
  document.getElementById('headline').innerHTML = h;
})();

// Overall ranking (rulings K1-K6): the same tables as the markdown, from A.ranking. rankPanel draws one table of
// a ranking R, the comparison's too.
const rankPanel = (R, title, t) => {
  const cols = [];
  for (const g of R.groups) {
    for (const k of g.counted.concat(g.shown_only)) cols.push({key: k});
    cols.push({score: g.key, label: g.label});
  }
  cols.push({score: 'overall', label: 'overall'});
  const shownOnly = new Set(R.groups.flatMap(g => g.shown_only));
  const cell = (row, c, t) => {
    if (c.score) {
      const v = c.score === 'overall' ? row.overall : row.groups[c.score];
      if (v == null) return esc(D.absent);
      return t.best[c.score].includes(row.name) ? '<span class="v best">' + v.toFixed(1) +
        '</span><span class="d better">' + (c.score === 'overall' ? 'top' : 'best') + '</span>' : v.toFixed(1);
    }
    if (absent(row.name, c.key)) return esc(D.absent);
    const n = row.n[c.key];
    return f2(row.values[c.key]) + (n < MINM ? ' (n=' + n + ')' : '') +
      (c.key in row.scores ? ' <small>(' + row.scores[c.key].toFixed(0) + ')</small>' : '');
  };
  let h = '<h3>' + esc(title) + '</h3><div class="scroll"><table><thead><tr><th>system</th>' + cols.map(c =>
    '<th>' + esc(c.score ? c.label : label(c.key) + (shownOnly.has(c.key) ? ' (not counted)' : '')) + '</th>').join('') +
    '</tr>' + dirRow([null].concat(cols.map(c => c.score ? 'score' : c.key))) + '</thead><tbody>';
  for (const row of t.rows) h += '<tr><td><code>' + esc(row.name) + '</code>' + (row.headline_point ?
    '<small>headline point, fixed in advance</small>' : '') + (row.verdict ? '<small class="win">' + esc(D.verdict_mark) + '</small>' : '') + (row.mark ? '<small class="' +
    (row.mark === D.reference_mark ? 'ref' : 'less') + '">' + esc(row.mark) + '</small>' : '') + '</td>' + cols.map(c => '<td>' + cell(row, c, t) + '</td>').join('') + '</tr>';
  h += '</tbody></table></div>' + t.notes.map(n => '<p class="meaning">' + esc(n) + '</p>').join('') +
    '<p class="meaning">' + esc(R.note) + '</p>';
  return '<div class="panel">' + h + '</div>';
};
(function () {
  const R = A.ranking;
  if (!R || !R.systems.length) { document.getElementById('ranking').innerHTML = '<p>No system to rank.</p>'; return; }
  document.getElementById('rankintro').textContent = R.intro;
  let out = rankPanel(R, 'All messages (' + R.all.messages + ')', R.all);
  for (const sc of R.scopes) out += rankPanel(R, 'Scope ' + sc.scope + ' (' + sc.messages + ' messages)', sc);
  if (R.too_few_scopes.length) out += '<p class="sub">Too few messages to rank (under ' + MINM + '): ' +
    R.too_few_scopes.map(sc => esc(sc.scope) + ' (' + sc.messages + ')').join(', ') + '.</p>';
  document.getElementById('ranking').innerHTML = out;
})();

// Judges side by side (SIMP-D1-168), for any number of judges: each metric's value per judge, then each later
// judge's difference from the first (piece 1's table with two)
const sideTable = (labels, keys, rows) => {
  const first = labels[0], later = labels.slice(1), one = v => v == null ? esc(D.absent) : v.toFixed(1);
  const cells = (c, k) => k === 'overall' ? c.values.map(one).concat(c.diffs.map(d => d == null ? esc(D.absent) :
      (d >= 0 ? '+' : '−') + Math.abs(d).toFixed(1))) :
    c.values.map((v, i) => f2(v) + (c.n[i] < MINM ? ' (n=' + c.n[i] + ')' : ''))
      .concat(c.diffs.map((d, i) => c.too_few[i] ? esc(TOO) : sg(d)));
  let h = '<div class="scroll"><table><thead><tr><th>system</th>' + keys.map(k => {
    const name = k === 'overall' ? 'overall' : label(k), diff = k === 'overall' ? 'overall' :
      A.metric_defs.find(m => m.key === k).label;
    return labels.map(l => '<th>' + esc(name + ' (' + l + ')') + '</th>').join('') + later.map(l => '<th>' +
      esc(diff + ' difference (' + l + ' minus ' + first + ')') + '</th>').join('');
  }).join('') + '</tr>' + dirRow([null].concat(keys.flatMap(k => labels.map(() => k === 'overall' ? 'score' : k)
    .concat(later.map(() => null))))) + '</thead><tbody>';
  for (const row of rows) h += '<tr><td><code>' + esc(row.name) + '</code>' + (row.headline_point ?
    '<small>headline point, fixed in advance</small>' : '') + '</td>' +
    keys.flatMap(k => cells(row.cells[k], k)).map(c => '<td>' + c + '</td>').join('') + '</tr>';
  return h + '</tbody></table></div>';
};
// Piece 1's section: the table above for the main and the check judge, from A.judges; only with a second judge
(function () {
  const J = A.judges;
  if (!J) return;
  document.getElementById('judgesec').hidden = false;
  document.getElementById('judgesintro').textContent = J.intro;
  if (J.too_few) return;
  if (!J.rows.length) { document.getElementById('judges').innerHTML = '<p>No system to rank.</p>'; return; }
  const rows = J.rows.map(r => ({...r, cells: Object.fromEntries(Object.entries(r.cells).map(([k, c]) =>
    [k, {values: [c.main, c.check], n: c.n, diffs: [c.diff], too_few: [c.too_few]}]))}));
  document.getElementById('judges').innerHTML = '<div class="panel">' + sideTable(J.labels, J.keys.concat(['overall']),
    rows) + J.notes.concat(J.best_lines, [J.note]).map(n => '<p class="meaning">' + esc(n) + '</p>').join('') + '</div>';
})();

// Judges compared (SIMP-D1-168 F5): on the messages every judge rated, each judge's headline and best-overall line,
// its ranking over every message, the judges side by side and the agreement of every pair; only with several judges
(function () {
  const X = D.compared;
  if (!X) return;
  document.getElementById('comparesec').hidden = false;
  document.getElementById('compareintro').textContent = X.intro;
  if (X.too_few) { document.getElementById('compare').innerHTML = ''; return; }
  const keys = A.headline_keys, names = X.judges[0].systems.filter(n => n === REF || TREE.test(n));
  let h = '<h3>Headline: ' + esc(REF) + ' against each tree system</h3><div class="scroll"><table><thead><tr><th>system</th>' +
    X.judges.map(j => keys.map(k => '<th>' + esc(label(k) + ' (' + j.label + ')') + '</th>').join('')).join('') +
    '</tr>' + dirRow([null].concat(X.judges.flatMap(() => keys))) + '</thead><tbody>';
  for (const n of names) h += '<tr><td><code>' + esc(n) + '</code></td>' + X.judges.map(j => keys.map(k => '<td>' +
    cellH(j.point[n][k], j.ci[n][k], j.n[n][k], k, (j.diff[n] || {})[k]) + '</td>').join('')).join('') + '</tr>';
  h += '</tbody></table></div>' + X.judges.map(j => '<p class="meaning">' + esc(j.rank_line) + '</p>').join('');
  let out = '<div class="panel">' + h + '</div>' + X.judges.map(j => rankPanel(j.ranking, j.label +
    ': overall ranking, all messages (' + j.ranking.all.messages + ')', j.ranking.all)).join('');
  out += '<div class="panel"><h3>Judges side by side</h3>' + sideTable(X.labels, X.keys.concat(['overall']), X.side) +
    '<p class="meaning">' + esc(X.note) + '</p></div>';
  out += '<div class="panel"><h3>Agreement of every pair of judges</h3><div class="scroll"><table><thead><tr>' +
    '<th>judges</th><th>items</th><th>exact (0/1/2)</th><th>relevant vs not</th><th>Cohen’s kappa (relevant vs not)</th>' +
    '</tr></thead><tbody>' + X.agreement.map(g => '<tr><td>' + esc(g.labels.join(' and ')) + '</td><td>' + g.items +
    '</td><td>' + f2(g.exact) + '</td><td>' + f2(g.relevant) + '</td><td>' + f2(g.kappa) + '</td></tr>').join('') +
    '</tbody></table></div></div>';
  document.getElementById('compare').innerHTML = out;
})();

// Bars: one chart per metric, every own-floor system, interval whiskers
(function () {
  const out = [];
  for (const m of A.metric_defs) {
    const names = A.systems, rowH = 22, left = 74, right = 108, W = 360, H = names.length * rowH + 8;
    let max = 1;
    if (!RATE.has(m.key)) {
      max = 0;
      for (const n of names) max = Math.max(max, A.point[n][m.key] || 0, ((A.ci[n] || {})[m.key] || [0, 0])[1]);
      max = max > 0 ? max * 1.1 : 1;
    }
    const x = v => left + (W - left - right) * Math.min(v, max) / max;
    let s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(m.label) + '">';
    s += '<line class="axis" x1="' + left + '" y1="2" x2="' + left + '" y2="' + (H - 4) + '"/>';
    names.forEach((n, i) => {
      const y = 4 + i * rowH, v = A.point[n][m.key], c = (A.ci[n] || {})[m.key], cn = A.n[n][m.key], few = cn < MINM;
      if (absent(n, m.key)) {
        s += '<text x="' + (left - 6) + '" y="' + (y + 14) + '" text-anchor="end">' + esc(n) + '</text>' +
          '<text class="muted" x="' + (W - 2) + '" y="' + (y + 14) + '" text-anchor="end">' + esc(D.absent) + '</text>';
        return;
      }
      const col = n === REF ? 'var(--c2)' : n === 'old' ? 'var(--c7)' : 'var(--c1)';
      s += '<text x="' + (left - 6) + '" y="' + (y + 14) + '" text-anchor="end">' + esc(n) + '</text>';
      if (v != null) s += '<rect x="' + left + '" y="' + (y + 4) + '" width="' + Math.max(0, x(v) - left) +
        '" height="12" rx="2" style="fill:' + col + ';opacity:.8"/>';
      if (c && !few) {
        const cy = y + 10;
        s += '<line x1="' + x(c[0]) + '" y1="' + cy + '" x2="' + x(c[1]) + '" y2="' + cy + '" style="stroke:var(--ink)"/>' +
             '<line x1="' + x(c[0]) + '" y1="' + (cy - 4) + '" x2="' + x(c[0]) + '" y2="' + (cy + 4) + '" style="stroke:var(--ink)"/>' +
             '<line x1="' + x(c[1]) + '" y1="' + (cy - 4) + '" x2="' + x(c[1]) + '" y2="' + (cy + 4) + '" style="stroke:var(--ink)"/>';
      }
      s += '<text class="muted" x="' + (W - 2) + '" y="' + (y + 14) + '" text-anchor="end">' + esc(f2(v) +
        (NRATE.has(m.key) || few ? ' n=' + cn : '') + (few ? ' too few' : '')) + '</text>';
    });
    out.push('<div class="panel"><h3>' + esc(m.label + arrow(m.direction)) + ' <span class="dir">' +
      esc(dirText(m.direction)) + '</span></h3><p class="meaning">' + esc(m.meaning || '') +
      '</p>' + s + '</svg></div>');
  }
  document.getElementById('bars').innerHTML = out.join('');
})();

// Precision against recall: one line per family; identical neighbouring points drawn once
(function () {
  const fams = A.sweep.map((f, i) => {
    const pts = [];
    for (const p of f.points) {
      if (p.precision == null || p.recall == null) continue;
      const last = pts[pts.length - 1];
      const own = p.name === f.family;
      if (last && last.precision.toFixed(4) === p.precision.toFixed(4) && last.recall.toFixed(4) === p.recall.toFixed(4)) {
        last.to = p.floor; last.own = last.own || own;
      } else pts.push({precision: p.precision, recall: p.recall, from: p.floor, to: p.floor, own, src: p});
    }
    return {name: f.family, pts, color: f.family === REF ? 'var(--c2)' : 'var(' + COLORS[i % COLORS.length] + ')',
            dash: i % 2 ? '5 3' : ''};
  });
  let xmax = 0, ymax = 0;
  fams.forEach(f => f.pts.forEach(p => { xmax = Math.max(xmax, p.recall); ymax = Math.max(ymax, p.precision); }));
  xmax = Math.min(1, xmax > 0 ? xmax * 1.15 : 1); ymax = Math.min(1, ymax > 0 ? ymax * 1.15 : 1);
  const W = 640, H = 400, L = 46, R = 16, T = 12, B = 40;
  const x = v => L + (W - L - R) * v / xmax, y = v => H - B - (H - T - B) * v / ymax;
  let s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="precision against recall">';
  for (let i = 0; i <= 5; i++) {
    const vx = xmax * i / 5, vy = ymax * i / 5;
    s += '<line class="axis" x1="' + x(vx) + '" y1="' + T + '" x2="' + x(vx) + '" y2="' + (H - B) + '"/>';
    s += '<text class="muted" x="' + x(vx) + '" y="' + (H - B + 14) + '" text-anchor="middle">' + vx.toFixed(2) + '</text>';
    s += '<line class="axis" x1="' + L + '" y1="' + y(vy) + '" x2="' + (W - R) + '" y2="' + y(vy) + '"/>';
    s += '<text class="muted" x="' + (L - 6) + '" y="' + (y(vy) + 4) + '" text-anchor="end">' + vy.toFixed(2) + '</text>';
  }
  s += '<text x="' + ((L + W - R) / 2) + '" y="' + (H - 6) + '" text-anchor="middle">recall</text>';
  s += '<text x="12" y="' + ((T + H - B) / 2) + '" text-anchor="middle" transform="rotate(-90 12 ' + ((T + H - B) / 2) + ')">precision</text>';
  for (const f of fams) {
    if (f.pts.length > 1) s += '<polyline points="' + f.pts.map(p => x(p.recall) + ',' + y(p.precision)).join(' ') +
      '" style="fill:none;stroke:' + f.color + ';stroke-width:1.8' + (f.dash ? ';stroke-dasharray:' + f.dash : '') + '"/>';
    for (const p of f.pts) {
      const lab = p.from === p.to ? f2(p.from) : f2(p.from) + '–' + f2(p.to);
      s += '<circle cx="' + x(p.recall) + '" cy="' + y(p.precision) + '" r="' + (p.own ? 5 : 3.5) + '" style="fill:' + f.color +
        '"><title>' + esc(f.name + ' at floor ' + lab + ': precision ' + cellT(p.src, 'precision') + ', recall ' +
          cellT(p.src, 'recall') + ', F1 ' + cellT(p.src, 'f1') + (p.src.diff ? '; against ' + REF + ': precision ' +
          diffT(p.src.diff.precision) + ', recall ' + diffT(p.src.diff.recall) + ', F1 ' + diffT(p.src.diff.f1) : '')) +
        '</title></circle>';
    }
  }
  document.getElementById('pr').innerHTML = s + '</svg>';
  document.getElementById('prlegend').innerHTML = fams.map(f => '<span><svg viewBox="0 0 26 10" style="width:26px;height:10px">' +
    '<line x1="1" y1="5" x2="25" y2="5" style="stroke:' + f.color + ';stroke-width:2.5' + (f.dash ? ';stroke-dasharray:' + f.dash : '') +
    '"/></svg>' + esc(f.name) + ' (own floor ' + f2((A.sweep.find(w => w.family === f.name).points.find(p => p.name === f.name) || {}).floor) +
    (f.pts.length === 1 ? '; one point: every floor gives the same result' : '') + ')</span>').join('');
  document.getElementById('bestsweep').innerHTML = (D.best_lines || []).map(esc).join('<br>');
  const keys = ['shown_mean', 'precision', 'recall', 'needed_recall', 'route_recall', 'noise', 'f1'];
  document.getElementById('sweeptables').innerHTML = '<h3>Every floor, with intervals and the difference from ' +
    esc(REF) + '</h3>' +
    A.sweep.map(f => '<details><summary><code>' + esc(f.family) + '</code>: ' + f.points.length + ' floor' +
      (f.points.length === 1 ? '' : 's') + '</summary><table><thead><tr><th>floor</th><th>system</th>' +
      keys.map(k => '<th>' + esc(label(k)) + '</th>').join('') + '</tr>' + dirRow([null, null].concat(keys)) +
      '</thead>' + f.points.map(p => '<tr><td>' + f2(p.floor) +
        '</td><td><code>' + esc(p.name) + '</code></td>' + keys.map(k => '<td>' + (absent(p.name, k) ? esc(D.absent) :
        cellH(p[k], p.ci[k], p.n[k], k, (p.diff || {})[k])) + '</td>').join('') + '</tr>').join('') + '</table></details>').join('');
})();

// Per scope
(function () {
  const keys = ['shown_mean', 'precision', 'recall', 'needed_hit', 'noise', 'quiet', 'f1'];
  let h = '<thead><tr><th>scope</th><th>messages</th><th>system</th>' + keys.map(k => '<th>' + esc(label(k)) + '</th>').join('') +
    '</tr>' + dirRow([null, null, null].concat(keys)) + '</thead>';
  for (const sc of A.scopes) for (const n of A.systems) {
    const v = sc.systems[n];
    h += '<tr><td>' + esc(sc.scope) + '</td><td>' + sc.messages + '</td><td><code>' + esc(n) + '</code></td>' +
      keys.map(k => '<td>' + cellH(v.point[k], v.ci[k], v.n[k], k) + '</td>').join('') + '</tr>';
  }
  document.getElementById('scopes').innerHTML = h;
})();

// Agreement and meaning
(function () {
  const g = A.agreement;
  document.getElementById('agree').innerHTML = '<h3>Agreement</h3>' + (D.compared ?
    '<p>Every pair of judges: under Judges compared, at the top.</p>' : g == null ?
    '<p>Judge not cross-checked: no second judge was run on this pool.</p>' :
    '<p>Second judge: ' + esc(D.check_label) + ', over ' + g.items + ' memories both rated.</p>' +
    '<p>Exact agreement on 0/1/2: <b>' + f2(g.exact) + '</b></p><p>Agreement on relevant against not: <b>' +
    f2(g.relevant) + '</b></p><p>Cohen’s kappa on relevant against not: <b>' + f2(g.kappa) + '</b></p>');
  document.getElementById('meaning').innerHTML = '<h3>What the metrics mean</h3>' +
    D.scale.map(s => '<p>' + esc(s) + '</p>').join('') +
    '<p><b>Relevant</b> is 1 or 2, <b>needed</b> is 2. <b>Precision</b>: shown and relevant over shown. ' +
    '<b>Recall</b>: shown and relevant over relevant in the pool. <b>Noise per message</b>: memories rated 0 that were shown, ' +
    'per message. <b>Quiet rate</b>: where the pool held nothing relevant, the share of messages where the system showed ' +
    'nothing. <b>Needed-hit rate</b>: where a needed memory existed, the share where at least one was shown. ' +
    '<b>Route recall</b> (tree systems only): needed memories the tree routed (under a node the walk lit and matched, own match above 0, a node lit by inheritance alone not counting; or in the unsorted group when the system opened it) over needed memories in the ' +
    'pool; beside needed recall it tells a routing miss (never lit) from a delivery miss (lit but not shown). ' +
    'The pool is what any system showed plus the top of a plain search, so recall counts only memories some ' +
    'method found. <b>n</b>: the messages a rate is taken over; under ' + MINM + ', no interval and no difference. ' +
    'Known limit: the plain search scores against every memory in the copy, those written after the message too, ' +
    'and drops the later ones only afterwards, so its ranking of the earlier ones can differ a little from a search ' +
    'run at the time; this changes only which memories reach the pool, never what a system showed.</p>';
})();

// Second signal: the same table and caution as the markdown
(function () {
  const L = D.lookups;
  let h = '<h3>Memories the agent looked up</h3><p>' + esc(L.caution) + '</p><p>' + esc(L.summary) + '</p>';
  if (L.available) {
    h += '<div class="scroll"><table><tr><th>system</th><th>messages</th><th>with a lookup</th><th>lookups covered</th>' +
      '<th>95% interval</th></tr>' + L.rows.map(r => '<tr><td><code>' + esc(r[0]) + '</code></td>' +
        r.slice(1).map(c => '<td>' + esc(c) + '</td>').join('') + '</tr>').join('') + '</table></div>';
    h += '<p>Messages with a looked-up memory: ' + (L.per_message.length ? L.per_message.map(e => esc(e.id) + ' (' +
      e.looked_up.map(i => esc(i)).join(', ') + ')').join('; ') : 'none') + '.</p>';
  }
  document.getElementById('lookups').innerHTML = h;
})();

// Explorer
(function () {
  const scopeSel = document.getElementById('scope'), keep = scopeSel.value;
  const scopes = [...new Set(D.messages.map(m => m.scope))];
  scopeSel.innerHTML = '<option value="">every scope</option>' + scopes.map(s => '<option>' + esc(s) + '</option>').join('');
  scopeSel.value = keep;
  document.getElementById('chiplegend').innerHTML = [['r2', '2 needed'], ['r1', '1 somewhat relevant'],
    ['r0', '0 not relevant'], ['rn', 'not rated'], ['rn lk', 'looked up by the agent']].map(([c, t]) => '<span><i class="chip ' + c + '" style="padding:0;width:12px;height:12px"></i>' + t + '</span>').join('');
  const chip = (m, id) => {
    const r = m.ratings[String(id)], mem = D.memories[String(id)] || {};
    const cls = (r === 2 ? 'r2' : r === 1 ? 'r1' : r === 0 ? 'r0' : 'rn') + (m.looked_up.includes(id) ? ' lk' : '');
    return '<button class="chip ' + cls + '" data-id="' + id + '" title="' + esc(mem.content) + '">' + esc(mem.words || '(no text)') +
      '<small>#' + id + '</small>' + (m.looked_up.includes(id) ? '<small class="lkm">looked up by the agent</small>' : '') + '</button>';
  };
  const cards = D.messages.map(m => {
    const shownAll = new Set();
    let rows = '';
    for (const n of A.systems) {
      const ids = m.shown[n] || [];
      ids.forEach(i => shownAll.add(i));
      rows += '<div class="sys"><span class="sname">' + esc(n) + '</span>' + (ids.length ?
        '<span class="chips">' + ids.map(i => chip(m, i)).join('') + '</span>' : '<span class="none">nothing shown</span>') + '</div>';
    }
    const missed = m.pool.filter(i => !shownAll.has(i) && m.ratings[String(i)] >= 1);
    const at = i => !SWEPT ? '' : m.sweep_only[String(i)] ? '<small class="none">shown by sweep points: ' + esc(m.sweep_only[String(i)]) +
      '</small>' : '<small class="none">no sweep point showed it</small>';
    rows += '<div class="sys"><span class="sname">shown by no system at its own floor</span>' + (missed.length ?
      '<span class="chips">' + missed.map(i => chip(m, i) + at(i)).join('') + '</span>' :
      '<span class="none">no relevant memory missed</span>') + '</div>';
    if (m.looked_up.length) rows += '<div class="sys"><span class="sname">looked up</span><span class="chips">' +
      m.looked_up.map(i => chip(m, i)).join('') + '</span></div>';
    const needed = m.pool.some(i => m.ratings[String(i)] === 2);
    const badges = (m.hook_skipped ? '<span class="badge warn">hook skips this message</span>' : '') +
      (m.status !== 'ok' ? '<span class="badge fail" title="' + esc(m.reason) + '">' + esc(m.status === 'failed' ? 'judge failed' : m.status) + '</span>' : '');
    const turns = m.turns.length ? '<details><summary>Earlier turns (' + m.turns.length + ')</summary><ol>' +
      m.turns.map(t => '<li>' + esc(t) + '</li>').join('') + '</ol></details>' : '';
    const el = document.createElement('div');
    el.className = 'msg';
    el.innerHTML = '<header><b>' + esc(m.id) + '</b><span class="badge">' + esc(m.scope) + '</span><small>' +
      esc(m.created_at || '') + '</small>' + badges + '</header><div class="ptxt">' + esc(m.prompt) + '</div>' + turns +
      rows + '<div class="full hidden"></div>';
    el.addEventListener('click', ev => {
      const b = ev.target.closest('.chip');
      if (!b) return;
      const id = b.dataset.id, mem = D.memories[id] || {}, r = m.ratings[id], box = el.querySelector('.full');
      const same = box.dataset.id === id && !box.classList.contains('hidden');
      box.dataset.id = id;
      box.classList.toggle('hidden', same);
      box.textContent = id + ' (' + (mem.type || '?') + ', written ' + (mem.created_at || '?') + ', rated ' +
        (r == null ? 'not rated' : r) + ')\n' + (mem.content || '');
    });
    return {m, el, text: (m.prompt + ' ' + m.turns.join(' ')).toLowerCase(), needed, missed: missed.length > 0};
  });
  const box = document.getElementById('msgs');
  box.innerHTML = '';
  cards.forEach(c => box.appendChild(c.el));
  const apply = () => {
    const q = document.getElementById('q').value.trim().toLowerCase(), sc = scopeSel.value,
      kind = document.getElementById('kind').value;
    let shown = 0;
    for (const c of cards) {
      const ok = (!q || c.text.includes(q)) && (!sc || c.m.scope === sc) && (kind === 'all' ||
        (kind === 'needed' && c.needed) || (kind === 'missed' && c.missed) ||
        (kind === 'skipped' && c.m.hook_skipped) || (kind === 'failed' && c.m.status !== 'ok'));
      c.el.classList.toggle('hidden', !ok);
      shown += ok ? 1 : 0;
    }
    document.getElementById('count').textContent = shown + ' of ' + cards.length + ' messages';
  };
  ['q', 'scope', 'kind'].forEach(id => { document.getElementById(id).oninput = apply; });
  apply();
})();
}
if (JUDGES) {
  const pick = document.getElementById('judgepick');
  pick.innerHTML = '<span class="count">Judge shown below the comparison: </span>' + JUDGES.map((j, i) =>
    '<button type="button" data-i="' + i + '">' + esc(j.label) + '</button>').join('');
  pick.hidden = false;
  pick.addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) show(Number(b.dataset.i)); });
}
show(0);
</script>
</body>
</html>
"""


# --- the command --------------------------------------------------------------

def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _usd(text: str) -> float:
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError("must be more than 0")
    return value


def _date(text: str) -> str:
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not YYYY-MM-DD")
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(allow_abbrev=False, description="Recall evaluation: today's recall against the memory tree on the "
                                             "user's real messages (SIMP-D1-155)")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("sample", allow_abbrev=False, help="freeze a stratified sample of real user messages")
    p.add_argument("--n", type=_positive, default=DEFAULT_N, help=f"messages to sample (default {DEFAULT_N})")
    p.add_argument("--since", type=_date, default=DEFAULT_SINCE,
                   help=f"only messages on or after this UTC date (default {DEFAULT_SINCE})")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"the sampling seed (default {DEFAULT_SEED})")
    p.add_argument("--out", type=Path, help="the sample file (default: database/memory/eval/sample-<UTC>.json); "
                                            "never an existing file")
    p = sub.add_parser("pool", allow_abbrev=False, help="run every recall system on a sample and pool what they show")
    p.add_argument("--sample", type=Path, required=True, help="the sample file")
    p.add_argument("--db", type=Path, required=True, help="a copy of memory.db without a memory tree")
    p.add_argument("--tree-db", action="append", required=True, metavar="[NAME=]PATH",
                   help="a copy of memory.db with a memory tree; repeatable: a bare PATH (at most one) gives "
                        "tree:V1 ..., NAME=PATH (NAME [a-z0-9]+) gives tree.NAME:V1 ...")
    p.add_argument("--sweep", action="store_true",
                   help="also run every system but old at floors 0.50 to 0.95 step 0.05")
    p.add_argument("--out", type=Path, help="the pool file (default: pool-<UTC>.json beside the sample); "
                                            "never an existing file")
    p = sub.add_parser("merge", allow_abbrev=False, help="merge the pools several codes built on one sample into one pool")
    p.add_argument("--pool", action="append", required=True, metavar="LABEL=FILE",
                   help="a pool file and its side's label (LABEL [a-z0-9-]+); 2 or 3, oldest first: the last is "
                        "the newest side")
    p.add_argument("--id-map", type=Path, required=True,
                   help="a memory.db copy at v7 or later (a file or a folder of stores) whose old_id links an old "
                        "integer id to its text id")
    p.add_argument("--out", type=Path, help="the merged pool (default: pool-merged-<UTC>.json beside the first "
                                            "pool); never an existing file")
    p = sub.add_parser("judge", allow_abbrev=False, help="rate every pooled memory with a blind headless model (SPENDS MONEY; "
                                     "--dry-run is free)")
    p.add_argument("--pool", type=Path, required=True, help="the pool file")
    p.add_argument("--model", required=True, help="the judge model (required: no default)")
    p.add_argument("--effort", required=True, choices=EFFORTS,
                   help="the judge effort (required; never xhigh or max, Haiku never below high)")
    p.add_argument("--budget-usd", type=_usd, default=DEFAULT_BUDGET_USD,
                   help=f"stop before the total could pass this (default {DEFAULT_BUDGET_USD:.2f})")
    p.add_argument("--per-call-usd", type=_usd, default=DEFAULT_PER_CALL_USD,
                   help=f"each call's cap; an unknown cost counts as all of it (default {DEFAULT_PER_CALL_USD:.2f})")
    p.add_argument("--limit", type=_positive, help="judge only the first N messages in sample order")
    p.add_argument("--out", type=Path, help="the judged file (default: judged-<model>-<effort>-<UTC>.json beside "
                                            "the pool); an existing one for the same pool, model and effort resumes")
    p.add_argument("--dry-run", action="store_true", help="call nothing; print the size and a cost estimate")
    p.add_argument("--backend", default=None, choices=("auto", *headless_llm.BACKENDS),
                   help="headless CLI backend (default: SIMPLEX_HEADLESS_BACKEND / config / auto)")
    p = sub.add_parser("report", allow_abbrev=False, help="the metrics, recall-eval.md and the page recall-comparison.html")
    p.add_argument("--pool", type=Path, required=True, help="the pool file")
    p.add_argument("--judged", type=Path, action="append", required=True,
                   help="a judged file; repeatable: each judge (its model and effort, once each) gets the whole "
                        "report on the page, one at a time, with the judges compared on the messages all rated")
    p.add_argument("--check", type=Path, help="a second judged file on the same pool, for the agreement (with "
                                              "one --judged only)")
    p.add_argument("--out-dir", type=Path, help="where the two files go (default: the pool's folder)")
    p.add_argument("--tree-note", action="append", metavar="[NAME=]TEXT",
                   help="one line on how a tree copy was built, shown in the provenance beside that copy; repeatable: "
                        "NAME=TEXT for the copy given as --tree-db NAME=PATH, TEXT for the bare one")
    p.add_argument("--open", action="store_true", help="open the page with the OS opener")
    p.add_argument("--reference", metavar="SYSTEM",
                   help="the system every other is compared against (default: today when the pool has it, else "
                        "old:tree:V6, a merged pool's)")
    args = ap.parse_args(argv)

    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (sample, pool, merge, judge, report)", file=sys.stderr)
        return 2
    if args.command == "sample":
        return cmd_sample(args.n, args.since, args.seed, args.out)
    if args.command == "judge":
        return cmd_judge(args.pool, args.model, args.effort, args.budget_usd, args.per_call_usd, args.limit,
                         args.out, args.dry_run, backend=args.backend)
    if args.command == "merge":
        sides, err = merge_sides(args.pool)
        if err:
            ap.print_usage(sys.stderr)
            print(f"error: {err}", file=sys.stderr)
            return 2
        return cmd_merge(sides, args.id_map, args.out)
    if args.command == "report":
        return cmd_report(args.pool, args.judged, args.check, args.out_dir, args.tree_note, args.open,
                          args.reference)
    trees, err = tree_copies(args.tree_db)
    if err:
        ap.print_usage(sys.stderr)
        print(f"error: {err}", file=sys.stderr)
        return 2
    return cmd_pool(args.sample, args.db, trees, args.sweep, args.out)


if __name__ == "__main__":
    sys.exit(main())
