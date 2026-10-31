"""
Tool: Memory Distiller (SIMP-D2-046, phase 1 — candidate-only, MANUAL trigger)
Purpose: Off-path distillation of stored conversations into (a) a prose
         session summary and (b) memory CANDIDATES. Nothing reaches memory.db
         without the user's approval; the trigger is `simplex distill`, so
         there is zero unattended token spend.

Flow per session:
    1. select — sessions in conversation_history.db not yet in
       distilled_sessions, quiet for >= QUIET_MINUTES, >= MIN_MESSAGES rows
    2. transcript — text rows verbatim, tool rows as their compact one-liners,
       head+tail capped (TRANSCRIPT_HEAD / TRANSCRIPT_TAIL chars)
    3. call — `claude -p --no-session-persistence --output-format json` run in
       an empty temp dir (so no project hooks fire) with the review rules below
       and a strict JSON reply schema
    4. write — sessions.summary (+summary_source='distiller') immediately (a
       summary is not memory; it is what conversation_read shows at the top,
       SIMP-D2-043 layer 2); candidates go ONLY to the pending queue in
       database/memory/distiller_state.json, each with a near-duplicate hint
       from hybrid_search
    5. review — `--review` lists, `--approve <id…>` / `--reject <id…>` resolve
       (validated together, applied atomically, autotune-style). Approved
       entries are written via memory_db.add_entry with provenance='distiller'
       and scope = the project whose branch the session ran on (else simplex_mind).

Review rules given to the model (the Hermes review-prompt rules, SIMP-D2-046):
    declarative facts, not instructions; nothing that is stale in a week
    (no SHAs, PR numbers, "phase N done"); completed actions anchored in time;
    no environment-dependent failures as durable negatives; consolidate
    before creating; "nothing to save" is a valid answer.

State (gitignored): database/memory/distiller_state.json
    {pending: [{id, session_id, branch, scope, content, type, importance,
                tags, dup_hint, queued_at}], applied: [...], rejected: [...]}
Tracking table (conversation_history.db): distilled_sessions
    (session_id PK, distilled_at, model, candidates_n, summary_chars)

Surfacing: session_digest prints PENDING MEMORY CANDIDATES; protocol_gate
re-surfaces the queue once per session.

Usage:
    distiller.py [--limit N] [--session-id UUID] [--model M] [--dry-run]
    distiller.py --review
    distiller.py --approve id [id …] [--reject id …]
    simplex distill [...]
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT

try:
    from .memory_db import add_entry, VALID_TYPES
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from memory_db import add_entry, VALID_TYPES

try:
    from .. import project_resolver
except ImportError:
    import project_resolver

try:
    from . import memory_tree as _memory_tree
except ImportError:
    try:
        import memory_tree as _memory_tree
    except ImportError:
        _memory_tree = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "conversation"))
import conversation_db  # noqa: E402

STATE_PATH = _REPO_ROOT / "database" / "memory" / "distiller_state.json"
JOURNAL_PATH = _REPO_ROOT / "logs" / "distiller.log"
DEFAULT_MODEL = "claude-sonnet-5"
QUIET_MINUTES = 30
MIN_MESSAGES = 10
TRANSCRIPT_HEAD = 40000
TRANSCRIPT_TAIL = 20000
DUP_COVERAGE = 0.6      # share of the candidate's content tokens found in one existing entry
DUP_MIN_TOKENS = 6      # mirrors memory_db.DUP_MIN_TOKENS (SIMP-D2-098); the scan lives there
CLAUDE_TIMEOUT = 600

REVIEW_RULES = """You are distilling a finished agent work session into durable memory for a
software team's memory database. Reply with ONE JSON object and nothing else:

{"summary": "<3-5 sentences: what the session set out to do, what was decided, what shipped, what was left open>",
 "candidates": [{"content": "<one declarative fact>", "type": "<fact|preference|event|insight|decision|task|relationship>",
                 "importance": <1-10>, "tags": ["<short-tag>", ...]}, ...]}

Rules for candidates (violations are rejected, so obey them):
- Declarative facts, not instructions ("User prefers X" yes; "Always do X" no).
- Staleness test: nothing that is stale within a week — no commit SHAs, PR numbers,
  ticket status transitions, or "phase N done"; tickets and git already carry those.
- Anchor completed actions in time ("Sent the proposal on 2026-07-29"), never as a todo.
- Never record an environment-dependent failure as a durable negative rule ("X is
  broken"); record the fix, or nothing.
- Prefer user decisions, corrections, preferences, and durable project facts
  (architecture choices, conventions, tool quirks with their workaround).
- Consolidate: one candidate per distinct fact; do not restate the summary as facts.
- "Nothing to save" is a valid answer: candidates may be an empty list.
- importance: 9-10 user decisions/corrections; 6-8 durable project facts; <=5 minor.
"""


# ------------------------------------------------------------------ state I/O

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"pending": [], "applied": [], "rejected": []}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def journal(line: str) -> None:
    JOURNAL_PATH.parent.mkdir(exist_ok=True)
    with JOURNAL_PATH.open("a", encoding="utf-8") as f:
        f.write(f"[{_now()}] {line}\n")


# ------------------------------------------------------------------ selection

def ensure_table(conn) -> None:
    conn.execute('''
        CREATE TABLE IF NOT EXISTS distilled_sessions (
            session_id TEXT PRIMARY KEY,
            distilled_at TEXT,
            model TEXT,
            candidates_n INTEGER,
            summary_chars INTEGER
        )
    ''')


def select_sessions(conn, limit: int = 3, session_id: str = None,
                    quiet_minutes: int = QUIET_MINUTES, min_messages: int = MIN_MESSAGES) -> list:
    ensure_table(conn)
    if session_id:
        row = conversation_db.get_session(conn, session_id)
        return [row] if row else []
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=quiet_minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')
    rows = conn.execute('''
        SELECT * FROM sessions
        WHERE session_id NOT IN (SELECT session_id FROM distilled_sessions)
          AND message_count >= ?
          AND last_message_at IS NOT NULL AND last_message_at <= ?
        ORDER BY last_message_at DESC
        LIMIT ?
    ''', (min_messages, cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


# ------------------------------------------------------------------ transcript

def build_transcript(conn, session_id: str) -> str:
    lines = []
    for m in conversation_db.get_session_messages(conn, session_id):
        kind = m.get('kind') or 'text'
        if kind == 'text':
            lines.append(f"[{m['role'].upper()}] {m['content']}")
        else:
            lines.append(f"[TOOL] {m['content']}")
    text = "\n\n".join(lines)
    if len(text) > TRANSCRIPT_HEAD + TRANSCRIPT_TAIL:
        omitted = len(text) - TRANSCRIPT_HEAD - TRANSCRIPT_TAIL
        text = (text[:TRANSCRIPT_HEAD] + f"\n\n[... {omitted} chars of the middle omitted ...]\n\n"
                + text[-TRANSCRIPT_TAIL:])
    return text


def build_prompt(session: dict, transcript: str) -> str:
    return (REVIEW_RULES
            + f"\nSession {session['session_id']} on branch {session.get('git_branch') or '?'}, "
              f"{(session.get('first_message_at') or '')[:10]}"
            + (f", header: {session['header']}" if session.get('header') else '')
            + "\n\n=== TRANSCRIPT START ===\n" + transcript + "\n=== TRANSCRIPT END ===\n")


# ------------------------------------------------------------------ model call

def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model reply carries no JSON object")
    return json.loads(text[start:end + 1])


def _envelope_error(stdout: str, stderr: str, returncode: int) -> str:
    """Human-readable failure from a headless claude run. The JSON envelope
    carries the real message in `result` (e.g. 'Not logged in', 'You've hit
    your session limit'); a raw 300-char slice hid it (SIMP-D2-082)."""
    try:
        env = json.loads(stdout.strip())
        if isinstance(env, dict):
            return (f"claude exited {returncode} ({env.get('terminal_reason') or 'error'}): "
                    f"{str(env.get('result') or env.get('error') or '').strip()[:300]}")
    except (json.JSONDecodeError, ValueError):
        pass
    return f"claude exited {returncode}: {(stderr or stdout).strip()[:300]}"


def call_claude(prompt: str, model: str = DEFAULT_MODEL, timeout: int = CLAUDE_TIMEOUT) -> dict:
    """Run headless claude; return the parsed reply dict.

    No `--bare`: measured 2026-09-05, bare mode skips the login state too and
    every call fails 'Not logged in' (SIMP-D2-082). Hooks are kept out of the
    child run by executing it in an empty temp directory instead — hook
    registrations come from the cwd's .claude/settings.json."""
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("claude CLI not found on PATH")
    cmd = [exe, "-p", "--no-session-persistence", "--output-format", "json", "--model", model]
    with tempfile.TemporaryDirectory(prefix="simplex-distill-") as workdir:
        res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                             encoding="utf-8", errors="replace", cwd=workdir)
    outer = res.stdout.strip()
    if res.returncode != 0:
        raise RuntimeError(_envelope_error(outer, res.stderr, res.returncode))
    try:
        envelope = json.loads(outer)
        if isinstance(envelope, dict) and envelope.get("is_error"):
            raise RuntimeError(_envelope_error(outer, res.stderr, res.returncode))
        reply = envelope.get("result", outer) if isinstance(envelope, dict) else outer
    except json.JSONDecodeError:
        reply = outer
    parsed = _extract_json(reply if isinstance(reply, str) else json.dumps(reply))
    if not isinstance(parsed, dict):
        raise ValueError("model reply is not an object")
    return parsed


# ------------------------------------------------------------------ helpers

def scope_for_branch(branch: str) -> str:
    for cfg in project_resolver.load_projects().values():
        if cfg.get("branch") and cfg["branch"] == branch:
            return cfg["name"]
    return "simplex_mind"


def dup_hint(content: str):
    """'#<id>: <first 80 chars>' of the existing active memory entry that
    already contains most of this candidate's content tokens; None otherwise.

    SIMP-D2-083: the first version compared hybrid_search's top keyword score
    to a threshold, but that score is normalised by the best hit in the pool,
    so the top hit is ~1.0 whenever ANY word overlaps — 6/6 candidates were
    flagged on the first live run and 4 pointed at unrelated entries. Coverage
    (share of the candidate's content tokens present in one entry, the
    memory_recall floor idea) is absolute, not rank-relative."""
    # The scan lives in memory_db.find_similar_entries since SIMP-D2-094 so
    # memory_write's duplicate guard and this hint share one definition.
    try:
        try:
            from . import memory_db
        except ImportError:
            import memory_db
        hits = memory_db.find_similar_entries(content, min_coverage=DUP_COVERAGE, limit=1)
    except Exception:
        return None
    if not hits:
        return None
    best = hits[0]
    return f"{best['id']} ({int(best['coverage'] * 100)}% overlap): {best['snippet']}"


def session_date(session_id: str):
    """The session's first_message_at (ISO, as stored), or None when the
    session row is gone — add_entry then dates the entry now."""
    try:
        conn = conversation_db.get_connection()
        try:
            row = conversation_db.get_session(conn, session_id)
        finally:
            conn.close()
        return (row or {}).get("first_message_at") or None
    except Exception:
        return None


def normalize_candidate(raw: dict, session: dict) -> dict:
    content = ' '.join(str(raw.get("content") or "").split())
    if not content:
        raise ValueError("empty content")
    ctype = str(raw.get("type") or "fact").lower()
    if ctype not in VALID_TYPES:
        ctype = "fact"
    try:
        importance = max(1, min(10, int(raw.get("importance") or 5)))
    except (TypeError, ValueError):
        importance = 5
    tags = [str(t)[:40] for t in (raw.get("tags") or []) if str(t).strip()][:8]
    branch = session.get("git_branch") or ""
    return {
        "id": uuid.uuid4().hex[:8],
        "session_id": session["session_id"],
        "branch": branch,
        "scope": scope_for_branch(branch),
        "content": content[:2000],
        "type": ctype,
        "importance": importance,
        "tags": tags,
        "dup_hint": dup_hint(content),
        "queued_at": _now(),
    }


# ------------------------------------------------------------------ commands

def distill(limit: int = 3, session_id: str = None, model: str = DEFAULT_MODEL,
            dry_run: bool = False, quiet_minutes: int = QUIET_MINUTES) -> int:
    state = load_state()
    conn = conversation_db.get_connection()
    try:
        sessions = select_sessions(conn, limit=limit, session_id=session_id, quiet_minutes=quiet_minutes)
        if not sessions:
            print("No undistilled sessions match (quiet >= "
                  f"{quiet_minutes} min, >= {MIN_MESSAGES} messages).")
            return 0
        queued_total = 0
        for s in sessions:
            sid = s["session_id"]
            transcript = build_transcript(conn, sid)
            label = f"{sid[:12]} [{s.get('git_branch') or '?'}] {(s.get('header') or '')[:60]}"
            if dry_run:
                print(f"DRY RUN {label}: {len(transcript)} transcript chars, model {model} — nothing called")
                continue
            try:
                reply = call_claude(build_prompt(s, transcript), model=model)
            except Exception as e:
                print(f"ERROR {label}: {type(e).__name__}: {e} — session left undistilled")
                journal(f"ERROR {sid} {type(e).__name__}: {e}")
                continue
            summary = ' '.join(str(reply.get("summary") or "").split())
            candidates = []
            for raw in (reply.get("candidates") or []):
                if not isinstance(raw, dict):
                    continue
                try:
                    candidates.append(normalize_candidate(raw, s))
                except ValueError:
                    continue
            if summary:
                conversation_db.set_session_summary(conn, sid, summary, "distiller")
            conn.execute(
                "INSERT OR REPLACE INTO distilled_sessions (session_id, distilled_at, model, candidates_n, summary_chars) "
                "VALUES (?, ?, ?, ?, ?)", (sid, _now(), model, len(candidates), len(summary)))
            conn.commit()
            state["pending"].extend(candidates)
            queued_total += len(candidates)
            journal(f"DISTILLED {sid} model={model} summary={len(summary)}c candidates={len(candidates)}")
            print(f"DISTILLED {label}: summary {len(summary)} chars, {len(candidates)} candidate(s) queued")
            for c in candidates:
                hint = f"  (near-duplicate of {c['dup_hint']})" if c["dup_hint"] else ""
                print(f"  {c['id']}  [{c['type']} imp {c['importance']} scope {c['scope']}] {c['content'][:110]}{hint}")
        if not dry_run:
            save_state(state)
            print(f"{queued_total} candidate(s) pending — review with --review, resolve with --approve/--reject <id>")
        return 0
    finally:
        conn.close()


def review() -> int:
    state = load_state()
    if not state["pending"]:
        print("No pending memory candidates.")
        return 0
    print(f"{len(state['pending'])} pending memory candidate(s):")
    for c in state["pending"]:
        hint = f"  near-duplicate of {c['dup_hint']}" if c.get("dup_hint") else ""
        when = (session_date(c["session_id"]) or "")[:10]
        print(f"  {c['id']}  [{c['type']} imp {c['importance']} scope {c['scope']} "
              f"session {c['session_id'][:8]}{' of ' + when if when else ''}]{hint}")
        print(f"      {c['content']}")
    print("\nResolve with --approve <id> [...] and/or --reject <id> [...]")
    return 0


def _file_approved(entry_id, content: str, scope: str) -> None:
    """File an approved memory in the tree as memory_write files a write
    (memory_tree.file_auto, SIMP-D1-147): on a built tree, under its best node
    or <scope>/unsorted, one FILED line on stderr. Nothing on an unbuilt tree.
    Never raises: a failure is a WARN and the next weekly upkeep files it."""
    if _memory_tree is None or not entry_id:
        return
    try:
        auto = _memory_tree.file_auto(entry_id, content, scope or "simplex_mind")
        if auto is not None:
            why = (f"{auto['score']:.2f}" if auto["score"] is not None else
                   f"no group scored {_memory_tree.SUGGEST_MIN_SCORE:.2f} or more")
            print(f"FILED {entry_id} under {auto['path']} (auto, {why})", file=sys.stderr)
    except Exception as e:
        print(f"WARN filing memory {entry_id} in the tree failed: {e}", file=sys.stderr)


def resolve(approve_ids: list, reject_ids: list) -> int:
    """Validate every id first (exists, not in both lists); apply atomically."""
    state = load_state()
    approve, reject = set(approve_ids or []), set(reject_ids or [])
    pending = {c["id"]: c for c in state["pending"]}
    errors = [f"ERROR: named in both --approve and --reject: {i}" for i in sorted(approve & reject)]
    errors += [f"ERROR: not in pending queue: {i}" for i in sorted((approve | reject) - set(pending))]
    if errors:
        print("\n".join(errors))
        print("Nothing applied — fix the id list and rerun.")
        return 1
    failures = []
    for cid in [c["id"] for c in state["pending"] if c["id"] in approve]:
        c = pending[cid]
        tags = list(c.get("tags") or []) + ["distiller", f"session:{c['session_id'][:8]}"]
        if c["scope"] not in ("global", "simplex_mind", "you"):   # brain and you: no project tag
            tags.append(f"project:{c['scope']}")
        # The fact was decided in the session, not at approval time: date it
        # by the session's first message so digest/recall recency is honest
        # (SIMP-D2-093). A session row that vanished falls back to now.
        res = add_entry(content=c["content"], entry_type=c["type"], source="inferred",
                        importance=c["importance"], tags=tags,
                        context=f"distilled from session {c['session_id']} (branch {c['branch'] or '?'})",
                        scope=c["scope"], provenance="distiller",
                        authored_at=session_date(c["session_id"]))
        if not res.get("success"):
            failures.append(f"ERROR: {cid}: {res.get('error')}")
            continue
        c["applied_at"] = _now()
        c["memory_id"] = (res.get("entry") or {}).get("id") or res.get("id")
        state["applied"].append(c)
        journal(f"APPROVE {cid} -> memory {c['memory_id']}")
        print(f"APPROVE {cid} -> memory {c['memory_id']}")
        _file_approved(c["memory_id"], c["content"], c["scope"])
    for cid in [c["id"] for c in state["pending"] if c["id"] in reject]:
        c = pending[cid]
        c["rejected_at"] = _now()
        state["rejected"].append(c)
        journal(f"REJECT {cid}")
        print(f"REJECT {cid}")
    done = {c["id"] for c in state["applied"]} | {c["id"] for c in state["rejected"]}
    state["pending"] = [c for c in state["pending"] if c["id"] not in done]
    save_state(state)
    if failures:
        print("\n".join(failures))
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Distil stored sessions into a summary + memory candidates (manual)")
    ap.add_argument("--limit", type=int, default=3, help="Max sessions per run (default 3)")
    ap.add_argument("--session-id", help="Distil one specific session (bypasses the quiet/size gates)")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"Model for claude -p (default {DEFAULT_MODEL})")
    ap.add_argument("--quiet-minutes", type=int, default=QUIET_MINUTES,
                    help=f"Only sessions idle this long (default {QUIET_MINUTES})")
    ap.add_argument("--dry-run", action="store_true", help="Select + size transcripts, call nothing")
    ap.add_argument("--review", action="store_true", help="List pending candidates")
    ap.add_argument("--approve", nargs="+", metavar="ID", help="Write these candidates to memory.db")
    ap.add_argument("--reject", nargs="+", metavar="ID", help="Discard these candidates")
    args = ap.parse_args(argv)
    if args.review:
        return review()
    if args.approve or args.reject:
        return resolve(args.approve or [], args.reject or [])
    return distill(limit=args.limit, session_id=args.session_id, model=args.model,
                   dry_run=args.dry_run, quiet_minutes=args.quiet_minutes)


if __name__ == "__main__":
    sys.exit(main())
