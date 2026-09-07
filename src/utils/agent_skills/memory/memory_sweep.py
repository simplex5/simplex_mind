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
this queue. Same shape as subconscious_autotune.py and the distiller queue.

Rules (rank order; one candidate per entry, the first rule that matches):
    closed-ticket   the entry reads as unfinished business (type task, or a
                    PENDING_WORDS hit) AND cites >= 1 ticket AND every cited
                    ticket is done / wont_fix. An unresolvable ticket (prefix
                    not in projects.yaml, DB missing, id absent) counts as
                    NOT closed — no proposal.
    duplicate-of    a NEWER active entry covers >= DUP_COVERAGE of this one's
                    content tokens (memory_db.find_similar_entries) and is
                    visible wherever this one is (same scope, or global).
                    The OLDER entry is proposed.
    stale-event     type event, COALESCE(authored_at, created_at) older than
                    STALE_EVENT_DAYS, importance <= STALE_EVENT_MAX_IMPORTANCE
                    (9-10 are milestones the user rated durable).

Never proposed: preferences (they only leave via a user correction or
--supersedes), entries already superseded or carrying an expires_at, ids
already pending, and (id, rule) pairs the user rejected before.

State: database/memory/memory_sweep_state.json (machine-local, gitignored)
    {last_run, last_run_summary, last_run_error,
     pending:  [{id, rule, reason, snippet, type, importance, authored, scope, queued_at}],
     applied:  [... + approved_at, retire_result],
     rejected: [{id, rule, rejected_at, ...}]}
Journal: logs/memory_sweep.log

Usage:
    memory_sweep.py                      # cron entry: mine into the pending queue
    memory_sweep.py --dry-run            # print what would be queued, write nothing
    memory_sweep.py --review             # list pending candidates grouped by rule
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
    machine-wide chore, not a project view)."""
    conn = memory_db.get_connection()
    try:
        placeholders = ",".join("?" * len(NEVER_PROPOSED_TYPES))
        rows = conn.execute(
            "SELECT id, type, content, importance, tags, scope, context, created_at, authored_at "
            "FROM memory_entries "
            "WHERE is_active = 1 AND expires_at IS NULL AND superseded_by IS NULL "
            f"AND type NOT IN ({placeholders}) ORDER BY id",
            NEVER_PROPOSED_TYPES).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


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


def rule_duplicate_of(row: dict, by_id: dict) -> str:
    """Reason string when a NEWER active entry covers this one, '' otherwise."""
    hits = memory_db.find_similar_entries(row.get("content") or "", min_coverage=DUP_COVERAGE, limit=5)
    my_scope = row.get("scope") or "global"
    for h in hits:
        if h["id"] <= row["id"]:
            continue                      # older or itself — the older one is the candidate
        if h["scope"] not in (my_scope, "global"):
            continue                      # the twin is invisible where this one is seen
        newer = by_id.get(h["id"])
        when = f" ({_authored(newer)})" if newer else ""
        return f"{int(round(h['coverage'] * 100))}% covered by #{h['id']}{when}"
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
        "authored": _authored(row), "scope": row.get("scope") or "global",
    }


def mine_candidates(state: dict, now: datetime = None):
    """(queued, pool_size). One candidate per entry — the first rule in RULES
    order that matches. Ranked by rule, oldest first within a rule, capped so
    the queue never exceeds MAX_PENDING."""
    now = now or datetime.now(timezone.utc)
    pool = load_pool()
    by_id = {r["id"]: r for r in pool}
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
                reason = rule_duplicate_of(row, by_id)
            else:
                reason = rule_stale_event(row, now)
            if reason:
                buckets[rule].append(_candidate(row, rule, reason))
                break
    ranked = []
    for rule in RULES:
        ranked.extend(sorted(buckets[rule], key=lambda c: (c["authored"], c["id"])))
    room = max(0, MAX_PENDING - len(state.get("pending", [])))
    return ranked[:room], len(pool)


def refresh_pending(state: dict) -> int:
    """Drop pending items whose entry is no longer active (retired or
    superseded by hand since the last run). Returns the number dropped."""
    if not state.get("pending"):
        return 0
    conn = memory_db.get_connection()
    try:
        ids = [c["id"] for c in state["pending"]]
        placeholders = ",".join("?" * len(ids))
        live = {r[0] for r in conn.execute(
            f"SELECT id FROM memory_entries WHERE is_active = 1 AND id IN ({placeholders})", ids)}
    finally:
        conn.close()
    kept = [c for c in state["pending"] if c["id"] in live]
    dropped = len(state["pending"]) - len(kept)
    state["pending"] = kept
    return dropped


# ------------------------------------------------------------------ commands

def run(dry_run: bool = False) -> int:
    state = load_state()
    n_dropped = refresh_pending(state)
    if n_dropped:
        print(f"DROPPED {n_dropped} pending candidate(s) already inactive")
    queued, n = mine_candidates(state)
    for c in queued:
        c["queued_at"] = _now()
        print(f"QUEUE #{c['id']} {c['rule']}: {c['reason']}  [{c['type']}, imp {c['importance']}, {c['authored']}]")
    summary = (f"scanned {n} active entries: {len(queued)} queued for review, "
               f"{len(state['pending'])} already pending")
    print(summary)
    if dry_run:
        print("DRY RUN — nothing written.")
        return 0
    for c in queued:
        journal(f"QUEUE #{c['id']} {c['rule']}: {c['reason']}")
    state["pending"].extend(queued)
    state["last_run"] = _now()
    state["last_run_summary"] = summary
    state["last_run_error"] = None
    save_state(state)
    return 0


def review() -> int:
    state = load_state()
    n_dropped = refresh_pending(state)
    if n_dropped:
        # SIMP-D2-106: a candidate superseded or retired by hand between the
        # weekly run and this review is gone, not "still pending" — persist the
        # drop so the digest and protocol gate (which read the state file
        # directly) stop counting it.
        print(f"DROPPED {n_dropped} pending candidate(s) already inactive")
        save_state(state)
    pending = state.get("pending", [])
    if not pending:
        print("No pending retire candidates.")
        return 0
    print(f"{len(pending)} pending retire candidate(s):")
    for rule in RULES:
        items = [c for c in pending if c["rule"] == rule]
        if not items:
            continue
        print(f"  {rule} ({len(items)}):")
        for c in items:
            print(f"    #{c['id']}  [{c['type']}, imp {c['importance']}, {c['authored']}, {c['scope']}]  {c['reason']}")
            print(f"         \"{c['snippet']}\"")
    print("\nResolve with --approve <id|all> [...] and/or --reject <id|all> [...]; "
          "simplex memory restore <id> --reason ... reverses an approval.")
    return 0


def _parse_ids(specs: list, pending_ids: set):
    """('all' | ids) -> set of ints; unparseable tokens are returned as errors."""
    wanted, errors = set(), []
    for spec in specs or []:
        s = str(spec).strip()
        if s.lower() == "all":
            wanted |= pending_ids
            continue
        try:
            wanted.add(int(s.lstrip("#")))
        except ValueError:
            errors.append(f"ERROR: not an id: {s}")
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
    was_pending = {c["id"] for c in state.get("pending", [])}
    refresh_pending(state)
    pending = {c["id"]: c for c in state.get("pending", [])}
    gone = was_pending - set(pending)
    approve, errors = _parse_ids(approve_specs, set(pending))
    reject, more = _parse_ids(reject_specs, set(pending))
    errors += more
    for i in sorted(approve & reject):
        errors.append(f"ERROR: named in both --approve and --reject: #{i}")
    for i in sorted((approve | reject) - set(pending) - gone):
        errors.append(f"ERROR: not in pending queue: #{i}")
    if errors:
        for line in errors:
            print(line)
        print("Nothing applied — fix the id list and rerun.")
        return 1
    for i in sorted(gone):
        line = f"GONE #{i} already inactive (superseded or retired by hand) — dropped from the queue"
        journal(line)
        print(line)
    approve -= gone
    reject -= gone

    today = _today()
    for cid in [c["id"] for c in state["pending"] if c["id"] in approve]:
        c = pending[cid]
        reason = f"{c['rule']}: {c['reason']} (weekly sweep, approved {today})"
        res = memory_db.retire_entry(cid, reason)
        c["approved_at"] = _now()
        c["retire_result"] = "retired" if res.get("success") else f"skipped: {res.get('error')}"
        state["applied"].append(c)
        verdict = "APPROVE" if res.get("success") else "SKIP"
        line = f"{verdict} #{cid} {c['rule']}: {c['reason']}" + ("" if res.get("success") else f" — {res.get('error')}")
        journal(line)
        print(line)
    for cid in [c["id"] for c in state["pending"] if c["id"] in reject]:
        c = pending[cid]
        c["rejected_at"] = _now()
        state["rejected"].append(c)
        line = f"REJECT #{cid} {c['rule']}: {c['reason']}"
        journal(line)
        print(line)
    state["pending"] = [c for c in state["pending"] if c["id"] not in approve | reject]
    save_state(state)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Weekly memory retire proposal: deterministic rules, in-session review")
    ap.add_argument("--dry-run", action="store_true", help="Analyze + print, write nothing")
    ap.add_argument("--review", action="store_true", help="List pending candidates grouped by rule")
    ap.add_argument("--approve", nargs="+", metavar="ID|all", help="Retire these pending candidates")
    ap.add_argument("--reject", nargs="+", metavar="ID|all", help="Never re-propose these (id, rule) pairs")
    args = ap.parse_args(argv)
    try:
        if args.review:
            return review()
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
