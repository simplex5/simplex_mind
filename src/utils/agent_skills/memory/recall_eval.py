"""
Tool: Recall Evaluation (SIMP-D1-155)
Purpose: Measure whether recall with the memory tree shows memories more
         relevant to the user's real messages than today's recall. `sample`
         freezes a stratified sample of the user's real messages from
         conversation_history.db; `pool` runs every recall system on each of
         them, on two copies of memory.db (one without a tree, one with), and
         pools what they show with the top of a plain search, so a judge can
         later rate every pooled memory without a database.

Usage:
    simplex memory eval sample [--n 150] [--since 2026-10-01] [--seed 1] [--out PATH]
    simplex memory eval pool --sample FILE --db NOTREE_COPY --tree-db TREE_COPY [--sweep] [--out PATH]

sample reads conversation_history.db and hooks.db read-only and keeps the user
messages the recall hooks would see (task notifications, harness prompts, slash
commands and harness rows dropped; short messages kept), each exact text once.
Each message's scope is the one recall used, or would have used: the session's
SessionStart stamp, else the registered project whose transcript folder holds
the session, else the project whose branch: is the message's git branch, else
global. Default output: database/memory/eval/sample-<UTC>.json (gitignored).

pool runs on copies only (memory_db.use_db): --db must hold no memory tree,
--tree-db must hold one. Systems: old (V0) and today (V4, the live config) on
--db; tree:V1 ... tree:V5 on --tree-db; with --sweep every other floor too,
named <system>@<floor>. A message the memory-recall hook skips (empty, a
slash command, under MIN_PROMPT_WORDS words) shows nothing under any system,
as live (ruling R5), and is marked hook_skipped; its plain search still
fills the pool. No model call beyond the local prompt embedding recall
already uses; byte-identical output for the same inputs apart from created_at.
Default output: pool-<UTC>.json beside the sample.

Exit codes: 0 done, 1 refused, 2 usage.
"""

import argparse
import json
import random
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Every module recall and the plain search reach is imported here, before any
# use_db block (recall_battery's header: a module first imported inside the
# block reads the live database).
try:
    from . import embed_memory, memory_db, memory_recall, memory_tree  # noqa: F401 (embed_memory: loaded first)
    from . import hook_state, hybrid_search, recall_battery, semantic_search  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import embed_memory  # noqa: F401
    import memory_db
    import memory_recall  # noqa: F401
    import memory_tree
    import hook_state
    import hybrid_search
    import recall_battery
    import semantic_search  # noqa: F401

try:
    from .. import project_resolver
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import project_resolver

DEFAULT_N = 150
DEFAULT_SINCE = "2026-10-01"   # ruling R1 (memory #505)
DEFAULT_SEED = 1
MIN_PER_SCOPE = 10             # each scope gets at least this many, when it has them
MAX_TURNS = 3
SEARCH_TAKE = 10               # the plain search's top, pooled only (ruling R2)
PROGRESS_EVERY = 10
NOTREE_VARIANTS = (("V0", "old"), ("V4", "today"))
TREE_VARIANTS = tuple((v, f"tree:{v}") for v in ("V1", "V2", "V3", "V4", "V5"))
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
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)


# --- sample: which messages ---------------------------------------------------

def hook_skips(text: str) -> bool:
    """True for a user text row the recall hooks never see as the user's words:
    empty, a slash command (memory_recall.main's own test), a task notification
    or harness prompt (hook_state), a harness row (conversation_db.is_harness_row:
    local-command caveats, command names, reminders) or a bare leading tag.
    Short messages are kept: a 'continue' is a case where nothing should show."""
    _, cdb = memory_tree._conversation_modules()
    prompt = (text or "").strip()
    return (not prompt or prompt.startswith("/") or hook_state.is_task_notification(prompt)
            or hook_state.is_harness_prompt(prompt) or cdb.is_harness_row(prompt)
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


def _branch_projects() -> dict:
    """{git branch: project} from projects.yaml's branch: keys."""
    projects = project_resolver.load_projects()
    return {cfg["branch"]: name for name, cfg in sorted(projects.items()) if cfg.get("branch")}


def candidates(since: str) -> list:
    """The user messages since `since` that recall would see, oldest first
    (timestamp, then uuid), each exact text once (the earliest kept), each
    with its scope."""
    _, cdb = memory_tree._conversation_modules()
    db = Path(cdb.DB_PATH)
    if not db.is_file():
        raise FileNotFoundError(f"no conversation history at {db}")
    stamps, branches = _stamped_projects(), _branch_projects()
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
        scope = (stamps.get(sid) or folders.get(source_file or "")
                 or branches.get(branch or session_branch or "") or "global")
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
        out = Path(memory_db.DB_PATH).parent / "eval" / f"sample-{stamp}.json"
    out = Path(out)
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
    con = _ro(Path(memory_db.DB_PATH))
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


def systems(sweep: bool) -> list:
    """[(variant, system name, db label, floor)] in run order: every point of
    recall_battery._points, a point off the variant's own floor named @floor."""
    out = []
    for variants, label in ((NOTREE_VARIANTS, "notree"), (TREE_VARIANTS, "tree")):
        for variant, name in variants:
            for i, (floor, _) in enumerate(recall_battery._points(variant, sweep)):
                shown = round(floor, 2) if floor is not None else None
                out.append((variant, name if i == 0 else f"{name}@{floor:.2f}", label, shown))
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


def _run_copy(cases: list, db: str, label: str, sweep: bool, embed, shown: list, search=None) -> None:
    """Every case under the variants of the `db` systems ('notree' or 'tree')
    on the database memory_db points at, its admitted ids added to `shown` per
    system name; with `search`, the plain search's ids appended too. A message the memory-recall hook skips
    (memory_recall.short_or_command) shows nothing under any system, as live
    (ruling R5); its plain search still runs."""
    variants = NOTREE_VARIANTS if db == "notree" else TREE_VARIANTS
    names = {v: n for v, n in variants}
    skipped_names = [name for _, name, on, _ in systems(sweep) if on == db]
    limit = None
    if search is not None:
        con = _ro(Path(memory_db.DB_PATH))
        try:
            limit = max(SEARCH_TAKE, con.execute("SELECT COUNT(*) FROM memory_entries").fetchone()[0])
        finally:
            con.close()
    for i, case in enumerate(cases, 1):
        if memory_recall.short_or_command(case["prompt"]):
            shown[i - 1].update({name: [] for name in skipped_names})
        else:
            result = recall_battery.run_tree([case], [v for v, _ in variants], sweep, embed)
            for variant, _ in variants:
                for k, (floor, per_case) in enumerate(result[variant]):
                    name = names[variant] if k == 0 else f"{names[variant]}@{floor:.2f}"
                    shown[i - 1][name] = per_case[0]
        if search is not None:
            search.append(plain_search(case, limit))
        _progress(label, i, len(cases))


def memories(ids: list, db: Path, tree_db: Path) -> dict:
    """{str(id): type, importance, scope, created_at, content} from the --db
    copy; an id only the --tree-db copy holds is read from it."""
    out = {}
    for path in (db, tree_db):
        wanted = [i for i in ids if str(i) not in out]
        if not wanted:
            break
        con = _ro(path)
        try:
            con.row_factory = sqlite3.Row
            for start in range(0, len(wanted), 500):
                chunk = wanted[start:start + 500]
                for r in con.execute(f"SELECT id, type, importance, scope, created_at, content FROM memory_entries "
                                     f"WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                    out[str(r["id"])] = {"type": r["type"], "importance": r["importance"], "scope": r["scope"],
                                         "created_at": r["created_at"], "content": r["content"]}
        finally:
            con.close()
    return {k: out[k] for k in sorted(out, key=int)}


def _file(path: Path) -> dict:
    return {"path": Path(path).resolve().as_posix(), "sha256": recall_battery._sha256(Path(path))}


def cmd_pool(sample_path: Path, db: Path, tree_db: Path, sweep: bool, out) -> int:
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
    if out.exists():
        print(f"ERROR {out} already exists; a pool never overwrites")
        return 1
    for flag, path, wanted in (("--db", db, False), ("--tree-db", tree_db, True)):
        try:
            with memory_db.use_db(path):
                has = holds_tree()
        except (ValueError, sqlite3.Error) as e:
            print(f"ERROR {flag}: {e}")
            return 1
        if has != wanted:
            print(f"ERROR {flag} {path} " + ("holds a memory tree; --db is the copy without one" if has else
                                             "holds no memory tree; --tree-db is the copy with one"))
            return 1
    if not embed_memory.HAS_FASTEMBED:
        # The plain search would fall back to a paid embedding API; recall would score on keywords alone.
        print(f"ERROR the local embedding model ({embed_memory.LOCAL_EMBEDDING_MODEL}, fastembed) is not "
              f"installed; nothing written")
        return 1
    messages = list(sample.get("messages") or [])
    cases = [case_of(m) for m in messages]
    embed = recall_battery._embedder()
    shown = [{} for _ in cases]
    search = []
    try:
        with memory_db.use_db(db):
            _run_copy(cases, "notree", "no-tree copy", sweep, embed, shown, search)
        with memory_db.use_db(tree_db):
            _run_copy(cases, "tree", "tree copy", sweep, embed, shown)
    except recall_battery.EmbeddingUnavailable as e:
        print(f"ERROR {e}")
        return 1
    order = systems(sweep)
    rows = []
    for m, s, found in zip(messages, shown, search):
        ordered = {name: s[name] for _, name, _, _ in order}
        pooled = sorted(set(found).union(*ordered.values()))
        rows.append({"id": m["id"], "hook_skipped": memory_recall.short_or_command(m["prompt"]), "shown": ordered,
                     "search": found, "pool": pooled})
    ids = sorted({i for r in rows for i in r["pool"]})
    data = {"version": 1, "kind": "recall-eval-pool", "created_at": _now_iso(),
            "sample": _file(sample_path), "db": _file(db), "tree_db": _file(tree_db), "sweep": sweep,
            "systems": [{"name": name, "db": label, "variant": variant, "floor": floor}
                        for variant, name, label, floor in order],
            "messages": rows, "memories": memories(ids, db, tree_db)}
    _write_json(out, data)
    mean = sum(len(r["pool"]) for r in rows) / len(rows) if rows else 0.0
    print(f"OK pool written to {out}: {len(rows)} messages, {len(order)} systems, {len(ids)} pooled memories "
          f"(mean {mean:.1f} per message), {time.time() - t0:.1f}s")
    return 0


# --- the command --------------------------------------------------------------

def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _date(text: str) -> str:
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not YYYY-MM-DD")
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Recall evaluation: today's recall against the memory tree on the "
                                             "user's real messages (SIMP-D1-155)")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("sample", help="freeze a stratified sample of real user messages")
    p.add_argument("--n", type=_positive, default=DEFAULT_N, help=f"messages to sample (default {DEFAULT_N})")
    p.add_argument("--since", type=_date, default=DEFAULT_SINCE,
                   help=f"only messages on or after this UTC date (default {DEFAULT_SINCE})")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"the sampling seed (default {DEFAULT_SEED})")
    p.add_argument("--out", type=Path, help="the sample file (default: database/memory/eval/sample-<UTC>.json); "
                                            "never an existing file")
    p = sub.add_parser("pool", help="run every recall system on a sample and pool what they show")
    p.add_argument("--sample", type=Path, required=True, help="the sample file")
    p.add_argument("--db", type=Path, required=True, help="a copy of memory.db without a memory tree")
    p.add_argument("--tree-db", type=Path, required=True, help="a copy of memory.db with a memory tree")
    p.add_argument("--sweep", action="store_true",
                   help="also run every system but old at floors 0.50 to 0.95 step 0.05")
    p.add_argument("--out", type=Path, help="the pool file (default: pool-<UTC>.json beside the sample); "
                                            "never an existing file")
    args = ap.parse_args(argv)

    if args.command is None:
        ap.print_usage(sys.stderr)
        print("error: a subcommand is required (sample, pool)", file=sys.stderr)
        return 2
    if args.command == "sample":
        return cmd_sample(args.n, args.since, args.seed, args.out)
    return cmd_pool(args.sample, args.db, args.tree_db, args.sweep, args.out)


if __name__ == "__main__":
    sys.exit(main())
