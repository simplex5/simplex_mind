"""
Tool: Memory Sweep (weekly cron + in-session review CLI) — SIMP-D2-102
Purpose: Compile a PROPOSAL of memory.db entries to retire from deterministic
         rules, queue it, and let the session walk the user through it.
         Nothing is retired without --approve; every retirement is soft
         (memory_db.retire_entry: the row stays, is_active = 0) and
         `simplex memory restore <ID>` reverses it (SIMP-D2-103).

The user's decision (2026-09-06): retiring memories is not a manual chore, but
it is also not automatic — the weekly job compiles, the digest and the
protocol gate surface PENDING RETIRE CANDIDATES, and the session discusses
them by rule. No write-time auto-expiry for events; everything goes through
this queue. Same shape as the distiller queue.

Rules (rank order; one candidate per entry, the first rule that matches):
    closed-ticket   the entry reads as unfinished business (type task, or a
                    PENDING_WORDS hit) AND cites >= 1 ticket AND every cited
                    ticket is done / wont_fix. An unresolvable ticket (prefix
                    not in projects.yaml, DB missing, id absent) counts as
                    NOT closed — no proposal.
    duplicate-of    a NEWER active entry covers >= DUP_COVERAGE of this one's
                    content tokens (memory_db.find_similar_entries) and is
                    visible wherever this one is (same scope, or 'you').
                    The OLDER entry is proposed.
    stale-event     type event, COALESCE(authored_at, created_at) older than
                    STALE_EVENT_DAYS, importance <= STALE_EVENT_MAX_IMPORTANCE
                    (9-10 are milestones the user rated durable).

Never proposed: preferences (they only leave via a user correction or
--supersedes), entries already superseded or carrying an expires_at, ids
already pending, and (id, rule) pairs the user rejected before.

Memory tree upkeep (SIMP-D1-147, R2): after its own work every run, a dry run
included, calls memory_tree_backfill.maintain (build the tree once ready, file
unplaced memories, report the groups waiting in unsorted for a name) and prints its summary as one
`TREE <summary>` line (journalled on a real run). maintain records each real
run itself, in database/memory/memory_tree_state.json, so the sweep keeps no
copy. Fail-open: it never changes the sweep's exit code or its candidates.

File sweep (SIMP-D2-233): after the tree upkeep, a real run (never a dry
run) calls file_sweep.run on the checkout and prints one `FILES <summary>`
line, or `FILES file sweep failed: <error>`, journalled either way. The file
sweep keeps its own state (database/file_sweep_state.json, rule 640) and
records its own failures there; an import failure, which it cannot record,
is in the journal line. Fail-open like the tree upkeep.

State: database/memory/memory_sweep_state.json (machine-local, gitignored)
    {last_run, last_run_summary, last_run_error,
     pending:  [{id, rule, reason, snippet, type, importance, authored, scope, queued_at}],
     applied:  [... + approved_at, retire_result],
     rejected: [{id, rule, rejected_at, ...}]}
Journal: logs/memory_sweep.log

Usage:
    memory_sweep.py                      # cron entry: mine into the pending queue
    memory_sweep.py --dry-run            # print what would be queued, write nothing
    memory_sweep.py --review             # pending candidates as one flat table (id/type/date/rule/reason/snippet)
    memory_sweep.py --review --json      # same + full content and default rec/why: the session renders
                                         # the locked proposal table from this (CLAUDE.md, SIMP-D2-109)
    memory_sweep.py --approve 180 210    # retire_entry() each; reason carries the rule
    memory_sweep.py --reject 33 41       # never re-propose that (id, rule)

Every entry point (cron run, --review, --approve/--reject) first drops pending
ids that went inactive by hand — superseded or retired since the weekly run —
so the queue, the digest and the protocol gate never nag about a ghost
(SIMP-D2-106). Naming a dropped id in --approve/--reject prints GONE, not an error.
    memory_sweep.py --approve all | --reject all
    simplex memory sweep [...]           # same flags

Exit codes: 0 ok, 1 refused (bad ids) or the cron half raised (recorded in
last_run_error so the digest and doctor surface it).
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT
# Separate try: under pytest the package-relative _common import fails while
# `.memory_db` succeeds, and the tests' mem_db fixture patches memory.memory_db —
# a top-level `import memory_db` here would be a second module object aimed at
# the REAL database.
try:
    from . import memory_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db

STATE_PATH = _REPO_ROOT / "database" / "memory" / "memory_sweep_state.json"
JOURNAL_PATH = _REPO_ROOT / "logs" / "memory_sweep.log"
FILE_SWEEP_ROOT = _REPO_ROOT          # the checkout the chained file sweep scans

STALE_EVENT_DAYS = 45
STALE_EVENT_MAX_IMPORTANCE = 8
DUP_COVERAGE = 0.85
MAX_PENDING = 20                     # queue cap; the rest come next week
NEVER_PROPOSED_TYPES = ("preference",)
PENDING_TYPES = ("event", "task", "decision")   # insights/facts mention these words incidentally
PENDING_WORDS = (r"\bpending\b", r"\bawaits?\b", r"\bawaiting\b", r"\bnot yet\b", r"\bnext steps?\b",
                 r"\btodo\b", r"\bin progress\b", r"\bblocked on\b", r"\bto be done\b",
                 r"\bopen question", r"\bstill open\b")
PENDING_RE = re.compile("|".join(PENDING_WORDS), re.IGNORECASE)
CLOSED_STATUSES = ("done", "wont_fix")
TICKET_RE = re.compile(r"\b[A-Z]{2,6}-[A-Z]+\d+-\d{3,}\b")
RULES = ("closed-ticket", "duplicate-of", "stale-event")   # rank order


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"last_run": None, "pending": [], "applied": [], "rejected": []}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def journal(line: str) -> None:
    JOURNAL_PATH.parent.mkdir(exist_ok=True)
    with JOURNAL_PATH.open("a", encoding="utf-8") as f:
        f.write(f"[{_now()}] {line}\n")


# ------------------------------------------------------------------ pool + helpers

def _parse_dt(value):
    """'YYYY-MM-DD HH:MM:SS' / ISO / 'YYYY-MM-DD' -> aware UTC datetime, or None."""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19] if fmt != "%Y-%m-%d" else text[:10], fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _authored(row: dict) -> str:
    return str(row.get("authored_at") or row.get("created_at") or "")[:10]


def load_pool() -> list:
    """Every entry a rule may look at: active, no validity end, not
    superseded, not a never-proposed type. Any scope (the sweep is a
    machine-wide chore, not a project view): every store, oldest written
    first (created_at; a file's own rowid order within one time)."""
    placeholders = ",".join("?" * len(NEVER_PROPOSED_TYPES))
    rows = [dict(r) for r in memory_db.read_scopes(
        None,
        "SELECT id, type, content, importance, tags, scope, context, created_at, authored_at "
        "FROM memory_entries "
        "WHERE is_active = 1 AND expires_at IS NULL AND superseded_by IS NULL "
        f"AND type NOT IN ({placeholders}) ORDER BY created_at, rowid",
        NEVER_PROPOSED_TYPES)]
    rows.sort(key=lambda r: str(r["created_at"] or ""))   # across stores; stable within one
    return rows


def _rowids() -> dict:
    """id -> its place in the order entries were written in (created_at,
    then the file's rowid: rowid is per store since SIMP-D1-180). Ids
    themselves are never compared."""
    rows = sorted(((str(r[1] or ""), n, r[0]) for n, r in enumerate(memory_db.read_scopes(
        None, "SELECT id, created_at FROM memory_entries ORDER BY created_at, rowid"))))
    return {entry_id: place for place, (_, _, entry_id) in enumerate(rows)}


def cited_tickets(row: dict) -> list:
    """Ticket ids from the tags JSON plus the content text, deduped, sorted."""
    found = set()
    try:
        for t in json.loads(row.get("tags") or "[]"):
            if isinstance(t, str) and TICKET_RE.fullmatch(t.strip()):
                found.add(t.strip())
    except (ValueError, TypeError):
        pass
    found.update(TICKET_RE.findall(row.get("content") or ""))
    return sorted(found)


def _default_ticket_lookup(ticket_id: str):
    """(status, closed_on) for a ticket id, or None when it cannot be
    resolved on this machine. Routed by prefix through project_resolver, so a
    prefix whose project is not in projects.yaml resolves to None."""
    try:
        try:
            from ..tickets import ticket_db
        except ImportError:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tickets"))
            import ticket_db
        res = ticket_db.get_ticket(ticket_id)
    except Exception:
        return None
    if not res or not res.get("success"):
        return None
    t = res["ticket"]
    return (t.get("status"), str(t.get("updated_at") or t.get("created_at") or "")[:10])


ticket_lookup = _default_ticket_lookup   # module attribute so tests can swap it


def _reads_as_pending(row: dict) -> bool:
    if row.get("type") == "task":
        return True
    if row.get("type") not in PENDING_TYPES:
        return False
    return bool(PENDING_RE.search(row.get("content") or ""))


# ------------------------------------------------------------------ rules

def rule_closed_ticket(row: dict, lookup=None) -> str:
    """Reason string when every cited ticket is closed and the entry reads as
    pending; '' otherwise."""
    if not _reads_as_pending(row):
        return ""
    tickets = cited_tickets(row)
    if not tickets:
        return ""
    lookup = lookup or ticket_lookup
    closed = []
    for tid in tickets:
        found = lookup(tid)
        if not found or found[0] not in CLOSED_STATUSES:
            return ""
        closed.append(f"{tid} ({found[0]} {found[1]})" if found[1] else f"{tid} ({found[0]})")
    return f"cites {', '.join(closed)}; reads as pending"


def rule_duplicate_of(row: dict, by_id: dict, order: dict = None) -> str:
    """Reason string when a NEWER active entry covers this one, '' otherwise.
    Newer = written later: `order` maps id -> rowid (None = read it)."""
    order = _rowids() if order is None else order
    hits = memory_db.find_similar_entries(row.get("content") or "", min_coverage=DUP_COVERAGE, limit=5)
    seen = memory_db.visible_scopes(row.get("scope") or memory_db.BRAIN_SCOPE)
    for h in hits:
        if order.get(h["id"], -1) <= order.get(row["id"], -1):
            continue                      # older or itself — the older one is the candidate
        if seen is not None and h["scope"] not in seen:
            continue                      # the twin is invisible where this one is seen
        newer = by_id.get(h["id"])
        when = f" ({_authored(newer)})" if newer else ""
        return f"{int(round(h['coverage'] * 100))}% covered by {h['id']}{when}"
    return ""


def rule_stale_event(row: dict, now: datetime) -> str:
    if row.get("type") != "event":
        return ""
    if (row.get("importance") or 0) > STALE_EVENT_MAX_IMPORTANCE:
        return ""
    when = _parse_dt(row.get("authored_at") or row.get("created_at"))
    if not when:
        return ""
    age = (now - when).days
    if age <= STALE_EVENT_DAYS:
        return ""
    return f"event from {_authored(row)}, {age} days old"


def _candidate(row: dict, rule: str, reason: str) -> dict:
    return {
        "id": row["id"], "rule": rule, "reason": reason,
        "snippet": memory_db._snippet(row.get("content")),
        "type": row.get("type"), "importance": row.get("importance"),
        "authored": _authored(row), "scope": row.get("scope") or memory_db.BRAIN_SCOPE,
    }


def mine_candidates(state: dict, now: datetime = None):
    """(queued, pool_size). One candidate per entry — the first rule in RULES
    order that matches. Ranked by rule, oldest first within a rule, capped so
    the queue never exceeds MAX_PENDING."""
    now = now or datetime.now(timezone.utc)
    pool = load_pool()
    by_id = {r["id"]: r for r in pool}
    order = _rowids()
    rejected = {(c["id"], c["rule"]) for c in state.get("rejected", [])}
    pending_ids = {c["id"] for c in state.get("pending", [])}
    buckets = {rule: [] for rule in RULES}
    for row in pool:
        if row["id"] in pending_ids:
            continue
        for rule in RULES:
            if (row["id"], rule) in rejected:
                continue
            if rule == "closed-ticket":
                reason = rule_closed_ticket(row)
            elif rule == "duplicate-of":
                reason = rule_duplicate_of(row, by_id, order)
            else:
                reason = rule_stale_event(row, now)
            if reason:
                buckets[rule].append(_candidate(row, rule, reason))
                break
    ranked = []
    for rule in RULES:
        # Stable: equal dates keep the pool's order, oldest written first.
        ranked.extend(sorted(buckets[rule], key=lambda c: c["authored"]))
    room = max(0, MAX_PENDING - len(state.get("pending", [])))
    return ranked[:room], len(pool)


def refresh_pending(state: dict) -> int:
    """Drop pending items whose entry is no longer active (retired or
    superseded by hand since the last run). Returns the number dropped.
    First every pending and rejected id is made the stored text id: a queue
    written before v7 holds old integer ids (memory_db's resolver); one that
    no longer resolves is kept as text, and a pending one is dropped."""
    if not state.get("pending") and not state.get("rejected"):
        return 0
    for c in state.get("pending", []) + state.get("rejected", []):
        c["id"] = memory_db.resolve_id(c["id"]) or str(c["id"])
    if not state.get("pending"):
        return 0
    ids = [c["id"] for c in state["pending"]]
    placeholders = ",".join("?" * len(ids))
    live = {r[0] for r in memory_db.read_scopes(
        None, f"SELECT id FROM memory_entries WHERE is_active = 1 AND id IN ({placeholders})", ids)}
    kept = [c for c in state["pending"] if c["id"] in live]
    dropped = len(state["pending"]) - len(kept)
    state["pending"] = kept
    return dropped


# ------------------------------------------------------------------ commands

def tree_upkeep(dry_run: bool = False) -> tuple:
    """(summary, error) of memory_tree_backfill.maintain (which records a real
    run itself); error is None when every step succeeded. Never raises: an
    import or a crash is the error."""
    try:
        try:
            from . import memory_tree_backfill
        except ImportError:
            import memory_tree_backfill
        res = memory_tree_backfill.maintain(dry_run=dry_run)
        error = "; ".join(res.get("errors") or []) or None
        return res.get("summary") or "", (error[:300] if error else None)
    except Exception as e:
        return f"upkeep failed: {type(e).__name__}: {e}", f"{type(e).__name__}: {e}"[:300]


def file_sweep_upkeep() -> tuple:
    """(line, error) of the chained file sweep (SIMP-D2-233); error is None when
    it ran. file_sweep.run records its own run, a failure included, in
    database/file_sweep_state.json; an import error it cannot record is the
    error here and reaches the journal line. Never raises."""
    try:
        try:
            from .. import file_sweep
        except (ImportError, ValueError):
            import file_sweep
        res = file_sweep.run(FILE_SWEEP_ROOT)
        if res.get("ok"):
            return f"FILES {res.get('summary') or ''}", None
        error = str((res.get("error") or {}).get("error") or "unknown")[:300]
    except Exception as e:
        error = f"{type(e).__name__}: {e}"[:300]
    return f"FILES file sweep failed: {error}", error


def run(dry_run: bool = False) -> int:
    state = load_state()
    n_dropped = refresh_pending(state)
    if n_dropped:
        print(f"DROPPED {n_dropped} pending candidate(s) already inactive")
    queued, n = mine_candidates(state)
    for c in queued:
        c["queued_at"] = _now()
        print(f"QUEUE {c['id']} {c['rule']}: {c['reason']}  [{c['type']}, imp {c['importance']}, {c['authored']}]")
    summary = (f"scanned {n} active entries: {len(queued)} queued for review, "
               f"{len(state['pending'])} already pending")
    print(summary)
    if dry_run:
        print(f"TREE {tree_upkeep(dry_run=True)[0]}")
        print("DRY RUN — nothing written.")
        return 0
    for c in queued:
        journal(f"QUEUE {c['id']} {c['rule']}: {c['reason']}")
    state["pending"].extend(queued)
    state["last_run"] = _now()
    state["last_run_summary"] = summary
    state["last_run_error"] = None
    save_state(state)
    # The tree upkeep runs after the sweep's own state is saved and writes
    # nothing to it: nothing it does can cost the queue (R2, fail-open).
    tree_summary, _ = tree_upkeep()
    print(f"TREE {tree_summary}")
    journal(f"TREE {tree_summary}")
    # The file sweep rides the same weekly job (SIMP-D2-233), after the tree
    # upkeep and as fail-open: its state is its own file, never this one.
    files_line, _ = file_sweep_upkeep()
    print(files_line)
    journal(files_line)
    return 0


DEFAULT_RECS = {
    # (rule, type-or-None) -> (rec, why); the session may override after reading the entry
    ("closed-ticket", "decision"): ("keep", "standing decision, not pending work"),
    ("closed-ticket", None): ("retire", "cited tickets closed"),
    ("duplicate-of", None): ("retire", "newer entry covers it"),
    ("stale-event", None): ("retire", f"event > {STALE_EVENT_DAYS} days, in tickets/git"),
}


def default_recommendation(cand: dict) -> tuple:
    """Deterministic starting point for the proposal table's rec/why columns
    (SIMP-D2-109). A decision caught by closed-ticket is standing policy that
    merely cites a closed ticket, so it defaults to keep."""
    key = (cand.get("rule"), cand.get("type"))
    if key in DEFAULT_RECS:
        return DEFAULT_RECS[key]
    return DEFAULT_RECS.get((cand.get("rule"), None), ("retire", cand.get("reason") or ""))


def _full_content(ids: list) -> dict:
    """id -> content, read directly (memory_db.get_entry would bump access
    counts for every review)."""
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    return {r[0]: r[1] for r in memory_db.read_scopes(
        None, f"SELECT id, content FROM memory_entries WHERE id IN ({placeholders})", ids)}


def _sorted_pending(pending: list) -> list:
    """By rule rank, then oldest written first (rowid)."""
    rank = {r: i for i, r in enumerate(RULES)}
    order = _rowids() if pending else {}
    return sorted(pending, key=lambda c: (rank.get(c["rule"], len(RULES)), order.get(c["id"], -1)))


def _table(rows: list, headers: list) -> str:
    """Pipe table, columns padded to their widest cell."""
    cells = [[str(v) for v in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in cells)) for i, h in enumerate(headers)]

    def line(r):
        return "| " + " | ".join(v.ljust(w) for v, w in zip(r, widths)) + " |"
    return "\n".join([line(headers), "|" + "|".join("-" * (w + 2) for w in widths) + "|"]
                     + [line(r) for r in cells])


def review(as_json: bool = False) -> int:
    state = load_state()
    n_dropped = refresh_pending(state)
    if n_dropped:
        # SIMP-D2-106: a candidate superseded or retired by hand between the
        # weekly run and this review is gone, not "still pending" — persist the
        # drop so the digest and protocol gate (which read the state file
        # directly) stop counting it.
        print(f"DROPPED {n_dropped} pending candidate(s) already inactive")
        save_state(state)
    pending = _sorted_pending(state.get("pending", []))
    if as_json:
        # SIMP-D2-109: everything the session needs to render the locked
        # proposal table — full content (the summary column is written from
        # it, never truncated) plus a deterministic default rec/why.
        content = _full_content([c["id"] for c in pending])
        items = []
        for c in pending:
            rec, why = default_recommendation(c)
            item = dict(c, default_rec=rec, default_why=why)
            if c["id"] in content:
                item["content"] = content[c["id"]]
            else:
                item["content"] = c.get("snippet", "")
                item["content_missing"] = True
            items.append(item)
        print(json.dumps({"sweep_date": state.get("last_run"), "pending": items},
                         indent=2, ensure_ascii=False))
        return 0
    if not pending:
        print("No pending retire candidates.")
        return 0
    print(f"{len(pending)} pending retire candidate(s):")
    print(_table([(c["id"], c["type"], c["authored"], c["rule"], c["reason"], c["snippet"]) for c in pending],
                 ["id", "type", "date", "rule", "reason", "snippet"]))
    print("\nResolve with --approve <id|all> [...] and/or --reject <id|all> [...]; "
          "simplex memory restore <id> --reason ... reverses an approval.")
    return 0


_ID_TOKEN = re.compile(r"#?\d+|[A-Z0-9]+-M-[A-Z0-9]+-\d+", re.IGNORECASE)


def _parse_ids(specs: list, pending_ids: list):
    """('all' | ids) -> the stored text ids, in the order named ('all' = the
    queue's order); a leading # is dropped (#SIMP-M-D1-012, #471); an old
    integer id (471, #471) is resolved through memory_db, one that does not
    resolve stays as typed (it is then not in the queue). Tokens that are no
    id form are returned as errors."""
    wanted, errors = [], []
    if not specs:
        return wanted, errors
    for spec in specs or []:
        s = str(spec).strip()
        if s.startswith("#"):
            s = s[1:].strip()      # #471 and #SIMP-M-D1-012 alike (F5)
        if s.lower() == "all":
            found = list(pending_ids)
        elif _ID_TOKEN.fullmatch(s):
            found = [memory_db.resolve_id(s) or s]
        else:
            errors.append(f"ERROR: not an id: {s}")
            continue
        wanted += [i for i in found if i not in wanted]
    return wanted, errors


def resolve_many(approve_specs: list, reject_specs: list) -> int:
    """Apply approvals and rejections from ONE invocation. Every id is
    validated (in pending, named at most once across both lists) before
    anything mutates — an error prints all problems and leaves the state and
    memory.db untouched (the SIMP-D2-067 lesson). Approvals call
    memory_db.retire_entry; a refusal (already inactive) is reported per id
    and the batch continues.

    SIMP-D2-106: ids that went inactive by hand since the weekly run
    (superseded, retired) are dropped from the queue first and reported as
    GONE — naming one is not an error, it is the queue catching up."""
    state = load_state()
    before = list(state.get("pending", []))
    refresh_pending(state)          # makes every queued id a stored text id first
    pending = {c["id"]: c for c in state.get("pending", [])}
    gone = [c["id"] for c in before if c["id"] not in pending]
    approve, errors = _parse_ids(approve_specs, list(pending))
    reject, more = _parse_ids(reject_specs, list(pending))
    errors += more
    for i in [i for i in approve if i in reject]:
        errors.append(f"ERROR: named in both --approve and --reject: {i}")
    for i in [i for i in approve + [r for r in reject if r not in approve] if i not in pending and i not in gone]:
        errors.append(f"ERROR: not in pending queue: {i}")
    if errors:
        for line in errors:
            print(line)
        print("Nothing applied — fix the id list and rerun.")
        return 1
    for i in gone:
        line = f"GONE {i} already inactive (superseded or retired by hand) — dropped from the queue"
        journal(line)
        print(line)
    approve = {i for i in approve if i not in gone}
    reject = {i for i in reject if i not in gone}

    today = _today()
    for cid in [c["id"] for c in state["pending"] if c["id"] in approve]:
        c = pending[cid]
        reason = f"{c['rule']}: {c['reason']} (weekly sweep, approved {today})"
        res = memory_db.retire_entry(cid, reason)
        c["approved_at"] = _now()
        c["retire_result"] = "retired" if res.get("success") else f"skipped: {res.get('error')}"
        state["applied"].append(c)
        verdict = "APPROVE" if res.get("success") else "SKIP"
        line = f"{verdict} {cid} {c['rule']}: {c['reason']}" + ("" if res.get("success") else f" — {res.get('error')}")
        journal(line)
        print(line)
    for cid in [c["id"] for c in state["pending"] if c["id"] in reject]:
        c = pending[cid]
        c["rejected_at"] = _now()
        state["rejected"].append(c)
        line = f"REJECT {cid} {c['rule']}: {c['reason']}"
        journal(line)
        print(line)
    state["pending"] = [c for c in state["pending"] if c["id"] not in approve | reject]
    save_state(state)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Weekly memory retire proposal: deterministic rules, in-session review")
    ap.add_argument("--dry-run", action="store_true", help="Analyze + print, write nothing")
    ap.add_argument("--review", action="store_true", help="List pending candidates as one flat table")
    ap.add_argument("--json", action="store_true",
                    help="With --review: JSON block with full content + default rec/why (for the session's proposal table)")
    ap.add_argument("--approve", nargs="+", metavar="ID|all", help="Retire these pending candidates")
    ap.add_argument("--reject", nargs="+", metavar="ID|all", help="Never re-propose these (id, rule) pairs")
    args = ap.parse_args(argv)
    if args.json and not args.review:
        ap.error("--json is only valid with --review")
    try:
        if args.review:
            return review(as_json=args.json)
        if args.approve or args.reject:
            return resolve_many(args.approve or [], args.reject or [])
        return run(dry_run=args.dry_run)
    except Exception as e:  # the cron half is fail-open, like autotune
        print(f"ERROR (fail-open): {e}", file=sys.stderr)
        if not (args.approve or args.reject or args.review):
            # Record the cron failure so session_digest / doctor surface it
            # instead of it dying silently in the task log.
            try:
                state = load_state()
                state["last_run_error"] = {"at": _now(), "error": str(e)[:300]}
                save_state(state)
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
