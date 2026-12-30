"""
Tool: Session Digest — Focused Session-Start Context
Purpose: Produces a concise context digest (< 200 lines) for session start

Unlike memory_read.py which dumps everything, this produces focused output:
1. Open tickets — count + critical/high items
2. Recent decisions — last 14 days
3. Active systems summary — one line per system
4. In-progress work — tickets with status=in_progress
5. Recent git — last 5 commits on current branch
6. Project ref file — the active project's <path>/<ref_file> injected VERBATIM
   (SIMP-D2-062): the ref-file load was the only session-start step with zero
   machine enforcement, and a task-shaped first prompt made a session skip it.
   Appended AFTER the 200-line cap (the animal-town ref alone is 214 lines).
   In hook mode the whole text stays within HOOK_TEXT_BUDGET (SIMP-D2-176):
   Claude Code shows a longer hook string only as a 2,000-character preview.
   A ref file that does not fit is replaced by a directive to Read it, which
   the protocol gate repeats until evidence capture records the read.
7. RESUME line — under the Branch line, the newest `HAND-OVER:` note on an
   open, in-progress, blocked or parked ticket, with the time it was written
   (SIMP-D1-079): SessionStart also fires after /clear, so the session that
   follows a cleared one starts from the note the last one left. No such note
   within RESUME_MAX_AGE_DAYS, no line.
8. GENERATED FILES DIFFER line — under the Project line, when a project is
   active through the setting and the generation record (database/
   generated.json) differs from its manifest or the generated files
   (SIMP-D2-179). Branch mode: no line.
9. Latest tickets — under the header lines, before Tickets: the 5 most
   recently updated open, in-progress, blocked and parked tickets (no
   considerations), each with a one-line brief from its newest note or its
   description, and how many wait on the user (SIMP-D1-217). In hook mode the
   same lines, with the RESUME line, are the visible systemMessage greeting,
   the ref-file marker always its last line.

Usage:
    python src/utils/agent_skills/memory/session_digest.py          # plain text (simplex digest)
    python src/utils/agent_skills/memory/session_digest.py --hook   # SessionStart hook: JSON envelope
                                                                    # with a visible greeting + [ref-file: …] marker

Dependencies:
    - sqlite3 (stdlib)
    - subprocess (stdlib)
    - pathlib (stdlib)

Output:
    Markdown digest to stdout (< 200 lines)
"""

import argparse
import os
import re
import sys
import json
import logging
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Any, List

log = logging.getLogger(__name__)

# Paths
try:
    from .._common import (  # noqa: F401
        AGY_REF_INLINE_MAX_BYTES,
        HOOK_TEXT_BUDGET,
        HOOK_TEXT_LIMIT,
        REPO_ROOT as PROJECT_ROOT,
        hook_text_len,
        utf8_byte_len,
    )
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import (  # noqa: F401
        AGY_REF_INLINE_MAX_BYTES,
        HOOK_TEXT_BUDGET,
        HOOK_TEXT_LIMIT,
        REPO_ROOT as PROJECT_ROOT,
        hook_text_len,
        utf8_byte_len,
    )
MEMORY_DIR = PROJECT_ROOT / "database" / "memory"
DIGEST_DECISIONS = 5      # newest decisions shown (SIMP-D2-071)
DECISION_CHARS = 800      # per-decision cap; avg entry is ~800 chars, 150 made the section decorative
SYSTEMS_FILE = MEMORY_DIR / "systems.md"
DISTILLER_STATE = MEMORY_DIR / "distiller_state.json"
SWEEP_STATE = MEMORY_DIR / "memory_sweep_state.json"

# Import memory_db
try:
    from .memory_db import list_entries, get_recent
except ImportError:
    try:
        from memory_db import list_entries, get_recent
    except ImportError:
        def list_entries(**kwargs):
            return {"success": False, "entries": []}
        def get_recent(**kwargs):
            return {"success": False, "entries": []}

# Import ticket_db and project_resolver
_ticket_list = None
_get_active = None
_resolver = None   # project_resolver itself: the setting, the session pin, the answer's source
try:
    from ..tickets.ticket_db import list_tickets as _ticket_list
    from ..project_resolver import get_active_project as _get_active
    from .. import project_resolver as _resolver
except ImportError:
    try:
        sys.path.insert(0, str(Path(__file__).parent.parent / "tickets"))
        from ticket_db import list_tickets as _ticket_list
        sys.path.insert(0, str(Path(__file__).parent.parent))
        from project_resolver import get_active_project as _get_active
        import project_resolver as _resolver
    except ImportError:
        pass

# Notes a tool wrote by itself, skipped by the Latest tickets brief (SIMP-D1-217).
# Fail-open: when the import fails nothing is skipped.
try:
    from ..tickets.ticket_db import AUTO_NOTE_PREFIXES
except ImportError:
    try:
        sys.path.insert(0, str(Path(__file__).parent.parent / "tickets"))
        from ticket_db import AUTO_NOTE_PREFIXES
    except ImportError:
        AUTO_NOTE_PREFIXES = ()


RESUME_MAX_AGE_DAYS = 7    # an older hand-over is history, not where the work stands
RESUME_CHARS = 300         # the note is cut here; ticket_read has the rest
# Where a hand-over can sit: the gate's clear-due demand also follows a ticket
# being parked, and that ticket may be the one that carries the note.
# A blocked ticket still carries work (it waits on a decision), so it is read too.
RESUME_STATUSES = ("in_progress", "open", "blocked", "pending_user_verification")
# One note in a ticket's notes text: "[<UTC stamp>] <text>", notes parted by a blank line.
_STAMP = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d"
_HANDOVER_RE = re.compile(
    rf"^\[({_STAMP})\] HAND-OVER:(.*?)(?=\n\n\[{_STAMP}\] |\Z)", re.M | re.S)


def _get_resume_line() -> str:
    """`RESUME: <ID> (<title>), noted <UTC time>: <note>` for the newest ticket
    note starting `HAND-OVER:` on an open, in-progress, blocked or parked ticket in the
    routed DB (SIMP-D1-079), or '' when there is none within
    RESUME_MAX_AGE_DAYS. The time is on the line so an old hand-over is not
    read as where the work stands today. Fail-open: a broken ticket system is
    reported by the Tickets section."""
    if not _ticket_list:
        return ""
    try:
        active = _get_active() if _get_active else None
        target = active["name"] if active else None
        newest = None  # (stamp, ticket, note text)
        for status in RESUME_STATUSES:
            result = _ticket_list(status=status, limit=0, target=target)
            for t in (result.get("tickets", []) if result.get("success") else []):
                for stamp, text in _HANDOVER_RE.findall(t.get("notes") or ""):
                    if newest is None or stamp > newest[0]:
                        newest = (stamp, t, text)
        if not newest:
            return ""
        stamp, ticket, text = newest
        written = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - written > timedelta(days=RESUME_MAX_AGE_DAYS):
            return ""
        note = " ".join(text.split())
        if len(note) > RESUME_CHARS:
            note = note[:RESUME_CHARS].rstrip() + "…"
        return f"RESUME: {ticket.get('id')} ({ticket.get('title')}), noted {stamp[:16]} UTC: {note}"
    except Exception as e:
        log.warning("digest: resume line unavailable (%s)", e)
        return ""


def _get_open_tickets() -> Dict[str, Any]:
    """Get open ticket summary. A broken ticket system must never render as
    'Open: 0' — failures carry an 'error' key instead (SIMP-D2-022)."""
    empty: Dict[str, Any] = {"count": 0, "critical": [], "high": [], "in_progress": [],
                             "pending_user": []}
    if not _ticket_list:
        return {**empty, "error": "ticket tooling unavailable (import failed)"}

    try:
        # Route to active project's ticket DB
        active_target = None
        if _get_active:
            active = _get_active()
            if active:
                active_target = active["name"]

        result = _ticket_list(status='open', target=active_target)
        if not result.get('success'):
            return {**empty, "error": result.get('error', 'ticket query failed')}
        tickets = result.get('tickets', [])

        ip_result = _ticket_list(status='in_progress', target=active_target)
        ip_tickets = ip_result.get('tickets', []) if ip_result.get('success') else []

        # Closure-guard queue (SIMP-D2-063): fixes awaiting the USER's
        # confirmation that the reported symptom is gone.
        pv_result = _ticket_list(status='pending_user_verification', target=active_target)
        pv_tickets = pv_result.get('tickets', []) if pv_result.get('success') else []

        # Open considerations by subject (SIMP-D2-157) — uncapped. They wait on
        # placeholder content being replaced, so they are not part of the open
        # queue: left out of the count and of the CRITICAL / HIGH rows.
        cons_result = _ticket_list(status='open', ticket_type=CONSIDERATION, limit=0,
                                   target=active_target)
        considerations: Dict[str, int] = {}
        for t in (cons_result.get('tickets', []) if cons_result.get('success') else []):
            if t.get('ticket_type') == CONSIDERATION:
                key = t.get('subject') or ''
                considerations[key] = considerations.get(key, 0) + 1
        queue = [t for t in tickets if t.get('ticket_type') != CONSIDERATION]

        critical = [t for t in queue if t.get('priority') == 'critical']
        high = [t for t in queue if t.get('priority') == 'high']

        # Open bugs by subject group (SIMP-D2-155) — uncapped, so the counts are the queue.
        bug_result = _ticket_list(status='open', ticket_type='bug', limit=0, target=active_target)
        bug_subjects: Dict[str, int] = {}
        for t in (bug_result.get('tickets', []) if bug_result.get('success') else []):
            key = t.get('subject') or ''
            bug_subjects[key] = bug_subjects.get(key, 0) + 1

        return {
            "bug_subjects": bug_subjects,
            "considerations": considerations,
            "fast": _get_fast_ids(active_target),
            "findings": result.get('findings_summary') or {},
            # 'total' is the uncapped COUNT(*); the row list is capped at the
            # default limit (SIMP-D2-058 — the digest once printed 50 for 193).
            "count": result.get('total', len(tickets)) - sum(considerations.values()),
            "critical": critical,
            "high": high,
            "in_progress": ip_tickets,
            "pending_user": pv_tickets,
            # uncapped, like 'count': the row list stops at the default limit (SIMP-D2-135)
            "pending_total": pv_result.get('total', len(pv_tickets)) if pv_result.get('success') else len(pv_tickets),
        }
    except Exception as e:
        log.warning("digest: ticket section unavailable (%s)", e)
        return {**empty, "error": f"{type(e).__name__}: {e}"}


def _get_fast_ids(target) -> List[str]:
    """Ids of the tickets still carrying work whose code was built fast and
    never checked (fast_base set, SIMP-D1-208), in listing order. Its own
    failure only drops the FAST line, never the ticket section."""
    try:
        result = _ticket_list(show_all=True, fast=True, limit=0, target=target)
        if not result.get('success'):
            return []
        return [t.get('id') for t in result.get('tickets', [])
                if t.get('fast_base') and t.get('status') in FAST_STATUSES]
    except Exception as e:
        log.warning("digest: fast line unavailable (%s)", e)
        return []


CONSIDERATION = 'consideration'   # ticket type (SIMP-D2-157): waits on placeholder content


LATEST_TICKETS = 5         # rows in the Latest tickets section / greeting (SIMP-D1-217)
LATEST_BRIEF_CHARS = 110   # a row's brief is cut here, the … included
LATEST_TITLE_CHARS = 70    # a row's title is cut here, the … included
GREETING_RESUME_CHARS = 200    # the RESUME line in the greeting is cut here
GREETING_MAX_CHARS = 2000      # the whole visible systemMessage, the marker included
LATEST_STATUS_WORDS = {"open": "open", "in_progress": "in progress", "blocked": "blocked",
                       "pending_user_verification": "waiting on you"}
_NOTE_RE = re.compile(rf"^\[({_STAMP})\] (.*?)(?=\n\n\[{_STAMP}\] |\Z)", re.M | re.S)
WAITING_COMMAND = "simplex ticket list --status pending_user_verification"


def _cut(text: str, limit: int) -> str:
    """Whitespace collapsed, at most `limit` characters with a closing …."""
    text = " ".join(str(text or "").split())
    if len(text) > limit:
        text = text[:limit - 1].rstrip() + "…"
    return text


def _ticket_brief(ticket: Dict[str, Any]) -> str:
    """The newest note a person wrote (a HAND-OVER: prefix kept; notes a tool
    wrote by itself, AUTO_NOTE_PREFIXES, are skipped), else the first line of
    the description, cut to LATEST_BRIEF_CHARS; '' when there is neither."""
    newest = None   # (stamp, text): the later of two notes with one stamp wins
    for stamp, text in _NOTE_RE.findall(ticket.get("notes") or ""):
        if AUTO_NOTE_PREFIXES and text.lstrip().startswith(AUTO_NOTE_PREFIXES):
            continue
        if newest is None or stamp >= newest[0]:
            newest = (stamp, text)
    if newest and newest[1].strip():
        return _cut(newest[1], LATEST_BRIEF_CHARS)
    for line in str(ticket.get("description") or "").splitlines():
        if line.strip():
            return _cut(line, LATEST_BRIEF_CHARS)
    return ""


def _latest_label() -> str:
    """The active project's name, else simplex_mind (the brain's own tickets)."""
    try:
        active = _get_active() if _get_active else None
        if active and active.get("name"):
            return str(active["name"])
    except Exception as e:
        log.warning("digest: active project unavailable for the latest tickets (%s)", e)
    return "simplex_mind"


def _get_latest_tickets(limit: int = LATEST_TICKETS) -> Dict[str, Any]:
    """The `limit` most recently updated open, in-progress, blocked and parked
    tickets of the routed DB (considerations left out), each with a one-line
    brief, and how many are parked for the user (SIMP-D1-217). Fail-open: a
    failure sets 'error' and returns no rows."""
    if not _ticket_list:
        return {"tickets": [], "waiting": 0, "error": "ticket tooling unavailable (import failed)"}
    try:
        active = _get_active() if _get_active else None
        target = active["name"] if active else None
        rows: List[Dict[str, Any]] = []
        waiting = 0
        for status in LATEST_STATUS_WORDS:
            result = _ticket_list(status=status, limit=0, target=target)
            if not result.get("success"):
                return {"tickets": [], "waiting": 0,
                        "error": result.get("error", "ticket query failed")}
            for t in result.get("tickets", []):
                if t.get("ticket_type") == CONSIDERATION:
                    continue
                if status == "pending_user_verification":
                    waiting += 1
                rows.append({"id": t.get("id"), "status": status, "title": t.get("title") or "",
                             "brief": _ticket_brief(t), "updated_at": t.get("updated_at") or ""})
        rows.sort(key=lambda r: (str(r["updated_at"]), str(r["id"])), reverse=True)
        return {"tickets": rows[:limit], "waiting": waiting, "error": None}
    except Exception as e:
        log.warning("digest: latest tickets unavailable (%s)", e)
        return {"tickets": [], "waiting": 0, "error": f"{type(e).__name__}: {e}"}


def _latest_lines(latest: Dict[str, Any], project_label: str, resume: str = "",
                  rows=None) -> List[str]:
    """The greeting (SIMP-D1-217): `Latest tickets (<label>):`, a numbered row
    with a brief line under it per ticket, the Waiting on you line when tickets
    are parked for the user, then the RESUME line when there is one. `rows`
    keeps only that many tickets (None: all of them)."""
    head = f"Latest tickets ({project_label})"
    if latest.get("error"):
        return [f"{head}: unavailable — {latest['error']} (run simplex doctor)"]
    tickets = latest.get("tickets") or []
    if not tickets:
        return [f"{head}: none open."]
    lines = [f"{head}:"]
    for n, t in enumerate(tickets[:rows], 1):
        status = LATEST_STATUS_WORDS.get(t.get("status"), str(t.get("status")))
        lines.append(f"  {n}. {t.get('id')} · {status} · {_cut(t.get('title'), LATEST_TITLE_CHARS)}")
        if t.get("brief"):
            lines.append(f"     {t['brief']}")
    if latest.get("waiting", 0) > 0:
        lines.append(f"Waiting on you: {latest['waiting']} to confirm — {WAITING_COMMAND}")
    if resume:
        lines.append(_cut(resume, GREETING_RESUME_CHARS))
    return lines


def _greeting(data: Dict[str, Any], marker: str) -> str:
    """The hook's visible systemMessage: the greeting, then the ref-file marker
    as the last line, within GREETING_MAX_CHARS. Ticket rows give way from the
    end, then the RESUME line; the marker always stays."""
    latest, label = data["latest"], data["latest_label"]
    count = len(latest.get("tickets") or [])
    resume = data.get("resume") or ""
    # The chosen reading of "drop rows from the end, then cut the resume line":
    # with the RESUME line kept, rows go from the end down to none; only when
    # even no rows fit is the RESUME line dropped whole, and then as many rows
    # as fit are shown again. Reachable only with a marker of ~1,300+ characters.
    for shown_resume in ((resume, "") if resume else ("",)):
        for rows in range(count, -1, -1):
            lines = _latest_lines(latest, label, shown_resume, rows)
            if count and rows == 0:     # no bare header over no rows
                lines[0] = f"Latest tickets ({label}): see the digest."
            text = "\n".join(lines + [marker])
            if hook_text_len(text) <= GREETING_MAX_CHARS:
                return text
    return marker
BUG_SUBJECT_GROUPS = 5   # subject groups named on the digest line; the rest are summed
FINDING_TICKETS = 5      # tickets named on the open-findings line
FAST_TICKETS = 5         # tickets named on the FAST line
FAST_STATUSES = ('open', 'in_progress', 'blocked', 'pending_user_verification')  # still carry work


def _bug_subject_line(bug_subjects: Dict[str, int]) -> str:
    """`Open bugs by subject: mob-combat 12 · ui 4 · +2 more groups (5) · ungrouped 46`
    — most bugs first, then slug, so the line is the same for the same queue."""
    if not bug_subjects:
        return ""
    groups = sorted(((n, s) for s, n in bug_subjects.items() if s), key=lambda g: (-g[0], g[1]))
    parts = [f"{s} {n}" for n, s in groups[:BUG_SUBJECT_GROUPS]]
    rest = groups[BUG_SUBJECT_GROUPS:]
    if rest:
        parts.append(f"+{len(rest)} more groups ({sum(n for n, _ in rest)})")
    if bug_subjects.get(''):
        parts.append(f"ungrouped {bug_subjects['']}")
    return "Open bugs by subject: " + " · ".join(parts)


def _considerations_line(considerations: Dict[str, int]) -> str:
    """`Considerations: 6 (placeholder-mobs 4 · placeholder-scene 2)` — open
    considerations per subject, largest first, then slug (SIMP-D2-157). They
    are left out of `Open: N`; '' when there is none."""
    total = sum(considerations.values())
    if not total:
        return ""
    groups = sorted(((n, s or 'ungrouped') for s, n in considerations.items()),
                    key=lambda g: (-g[0], g[1]))
    return f"Considerations: {total} (" + " · ".join(f"{s} {n}" for n, s in groups) + ")"


def _fast_line(ids: List[str]) -> str:
    """`FAST (unchecked): 2 — X-4, X-9` — open, in-progress, blocked and parked
    tickets whose fast build was never checked (SIMP-D1-208); '' when none."""
    if not ids:
        return ""
    more = len(ids) - FAST_TICKETS
    return (f"FAST (unchecked): {len(ids)} — " + ", ".join(ids[:FAST_TICKETS])
            + (f", +{more} more" if more > 0 else ""))


def _findings_lines(findings: Dict[str, Any]) -> List[str]:
    """Open findings are unfinished work recorded on tickets rather than as
    tickets (SIMP-D2-155) — the digest counts them so they are not out of
    sight, and calls out any that sit behind a closed-looking status."""
    if not findings or not findings.get('open'):
        return []
    named = ", ".join(f"{r['id']} ({r['open']})" for r in findings.get('top', [])[:FINDING_TICKETS])
    more = findings.get('tickets', 0) - min(len(findings.get('top', [])), FINDING_TICKETS)
    lines = [f"Open findings: {findings['open']} on {findings.get('tickets', 0)} ticket(s) — "
             f"{named}{f', +{more} more' if more > 0 else ''}"]
    stranded = findings.get('closed_looking') or []
    if stranded:
        lines.append("  !! behind a closed-looking status: "
                     + ", ".join(f"{r['id']} ({r['status']})" for r in stranded[:FINDING_TICKETS])
                     + (f", +{len(stranded) - FINDING_TICKETS} more"
                        if len(stranded) > FINDING_TICKETS else ""))
    return lines


def _get_checklist_line() -> str:
    """Pending-checklist staleness for the active project (SIMP-D2-032).
    '' when no project is active or it has no testing dir; UNAVAILABLE on
    failure (never a healthy-looking zero — SIMP-D2-022)."""
    if not _get_active:
        return ''
    try:
        active = _get_active()
        if not active:  # master/develop: the brain's own testing/ tree (SIMP-D2-080)
            try:
                from ..project_resolver import get_project
            except ImportError:
                from project_resolver import get_project
            active = get_project('simplex_mind')
            if not active:
                return ''
        try:
            from ..project_resolver import checklists_enabled
        except ImportError:
            from project_resolver import checklists_enabled
        if not checklists_enabled(active.get('name')):  # checklists: false (SIMP-L3-025)
            return ''
        try:
            from ..checklist_audit import digest_line
        except ImportError:
            from checklist_audit import digest_line
        return digest_line(active)
    except Exception as e:
        log.warning("digest: checklist audit unavailable (%s)", e)
        return f"Pending checklists: UNAVAILABLE — {type(e).__name__}: {e} (checklist_audit.py)"


def _decided_at(entry: dict) -> str:
    """authored_at when present, else created_at (SIMP-D2-093)."""
    return str(entry.get('authored_at') or entry.get('created_at') or '')


def _get_recent_decisions(days: int = 14):
    """Get decision entries from the last N days. Returns (entries, error) —
    an empty list is only trustworthy when error is None (SIMP-D2-022)."""
    try:
        # Fetch by the date window itself, not the top-20 by importance: with
        # more than 20 higher-importance decisions on file, a decision made
        # today at importance 3 was cut before the window was applied
        # (SIMP-D2-097, round 07 C3). get_recent filters and orders by
        # COALESCE(authored_at, created_at) — when it was decided, not filed
        # (SIMP-D2-093).
        result = get_recent(hours=days * 24, entry_type='decision')
        if not result.get('success'):
            return [], result.get('error', 'memory query failed')

        # Defence in depth on the window and order (also keeps stubbed data honest).
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
        recent = [e for e in result.get('entries', []) if _decided_at(e) >= cutoff]
        recent.sort(key=_decided_at, reverse=True)
        # A memory store get_recent could not read (split layout, SIMP-D1-180) is
        # left out; the others' decisions are still shown, the gap named.
        skipped = result.get('skipped') or []
        error = ("memory store(s) unreadable: " + "; ".join(f"{s['store']} ({s['error']})" for s in skipped)
                 if skipped else None)
        return recent[:DIGEST_DECISIONS], error
    except Exception as e:
        log.warning("digest: recent-decisions section unavailable (%s)", e)
        return [], f"{type(e).__name__}: {e}"


def _systems_summaries(content: str, whole_file: bool = False) -> List[str]:
    """One-line summaries of a systems file: each ###/#### heading plus the
    first non-empty line beneath it. The brain's systems.md is read inside its
    `## Active Systems` section only. With whole_file (a project's
    simplex-systems.md, SIMP-D1-121) the whole file is read when it has no such
    section, and a heading with no qualifying line is still listed as
    `- **<heading>**`."""
    lines = content.split('\n')
    # The whole file is read when a project's file has no Active Systems section.
    whole = whole_file and not any(line.strip() == '## Active Systems' for line in lines)
    summaries = []
    in_active = whole
    current_name = None

    for line in lines:
        if line.strip() == '## Active Systems':
            in_active = True
            continue
        if line.startswith('## ') and in_active and not whole:
            break
        if not in_active:
            continue

        if line.startswith('### ') or line.startswith('#### '):
            if whole_file and current_name:
                summaries.append(f"- **{current_name}**")
            current_name = line.lstrip('#').strip()
        elif whole_file and line.startswith('#'):
            # another heading level ends the system above and is no summary line
            if current_name:
                summaries.append(f"- **{current_name}**")
            current_name = None
        elif current_name and line.strip() and not line.strip().startswith('*'):
            first_line = line.strip()
            # Legacy '- **Purpose:**' bullets stay supported
            if first_line.startswith('- **Purpose:**'):
                first_line = first_line.replace('- **Purpose:** ', '')
            if len(first_line) > 120:
                first_line = first_line[:117] + '...'
            summaries.append(f"- **{current_name}**: {first_line}")
            current_name = None

    if whole_file and current_name:
        summaries.append(f"- **{current_name}**")
    return summaries


def _get_active_systems_summary() -> List[str]:
    """Get one-line summaries from systems.md Active Systems section.

    systems.md entries are prose paragraphs under ###/#### headings — take
    each heading plus the first non-empty line beneath it as the summary.
    """
    if not SYSTEMS_FILE.exists():
        return []
    return _systems_summaries(SYSTEMS_FILE.read_text(encoding='utf-8'))


PROJECT_SYSTEMS_FILE = 'simplex-systems.md'   # a project's systems file (spec 3.10)


def _setting_project():
    """The active project's config when it came from this session's stamp,
    SIMPLEX_PROJECT or the active_project setting (SIMP-D1-121), else None: in
    branch mode the digest adds no Project line and no project systems block."""
    if not _get_active or not _resolver:
        return None
    try:
        if _resolver.active_source() not in ('session', 'env', 'setting'):
            return None
        return _get_active()
    except Exception as e:
        log.warning("digest: active project source unavailable (%s)", e)
        return None


def _project_relay():
    """(manifest, generator, ManifestError) from project_relay, importable as
    a top-level package once agent_skills is on sys.path."""
    try:
        from project_relay import generator, manifest
        from project_relay.core import ManifestError
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from project_relay import generator, manifest
        from project_relay.core import ManifestError
    return manifest, generator, ManifestError


def _project_systems_block(project) -> List[str]:
    """`### <name> (<file name>)` and the summaries of the project's systems
    file (spec 3.10): the manifest's `systems:` key, or simplex-systems.md
    beside the manifest, or in the project root when there is no manifest
    (manifest.systems_path). A manifest error, such as a path outside the
    project folder, is one line."""
    name = project.get('name')
    try:
        manifest, _, ManifestError = _project_relay()
        try:
            path = manifest.systems_path(project)
        except ManifestError as e:
            return [f"### {name} ({PROJECT_SYSTEMS_FILE})", f"- (manifest error: {e})"]
    except Exception as e:
        log.warning("digest: project systems file unreadable (%s)", e)
        return [f"### {name} ({PROJECT_SYSTEMS_FILE})",
                f"- ({PROJECT_SYSTEMS_FILE} unreadable: {type(e).__name__}: {e})"]
    lines = [f"### {name} ({path.name})"]
    try:
        if not path.is_file():
            lines.append(f"- (no {path.name} in {name})")
            return lines
        lines.extend(_systems_summaries(path.read_text(encoding='utf-8'), whole_file=True))
    except Exception as e:
        log.warning("digest: project systems file unreadable (%s)", e)
        lines.append(f"- ({path.name} unreadable: {type(e).__name__}: {e})")
    return lines


GENERATED_DIFFER_CHARS = 200    # the first difference is cut here; simplex doctor shows it whole


def _nothing_to_generate(generator, project) -> bool:
    """True when the record has no generated entry for the project and the
    project has no manifest: nothing would be generated, so a missing entry is
    no difference (a setting written before plan step C8, or other projects
    generated beside it since C12a). A damaged record or a manifest error is
    False: check() reports those."""
    from project_relay import core
    try:
        if project.get('name') in generator.read_record()["generated"]:
            return False
        return core.manifest_path(project) is None
    except Exception:
        return False


def _not_generated(generator, name) -> bool:
    """True when the record is readable and has no generated entry for `name`;
    a damaged record is False (check()'s one line names the damage)."""
    try:
        return name not in generator.read_record()["generated"]
    except generator.GeneratorError:
        return False


def _generated_line(project) -> str:
    """`GENERATED FILES DIFFER: …` when the generation record of the session's
    own project (the one the digest stamps) differs from its manifest or from
    the files (spec 7, ruling 10), else "". Another project generated beside it
    is never this session's line (plan step C12a, design item 1): doctor checks
    every one. Never raises: a failed check is a log warning and no line."""
    if not project:
        return ""
    try:
        _, generator, _ = _project_relay()
        name = project.get('name')
        if _nothing_to_generate(generator, project):
            return ""
        diffs = generator.check(name)
        if len(diffs) > 1 and _not_generated(generator, name):
            # check() goes on with every other entry's differences: not this session's
            diffs = diffs[:1]
        if not diffs:
            return ""
        first = diffs[0]
        if len(first) > GENERATED_DIFFER_CHARS:
            first = first[:GENERATED_DIFFER_CHARS].rstrip() + "…"
        more = f" (+{len(diffs) - 1} more)" if len(diffs) > 1 else ""
        return (f"GENERATED FILES DIFFER: {first}{more} — run simplex project use {name}, "
                f"then start a new session")
    except Exception as e:
        log.warning("digest: generation record check failed (%s)", e)
        return ""


def _get_recent_git(count: int = 5):
    """Get last N git commits on current branch. Returns (commits, error)."""
    try:
        result = subprocess.run(
            ['git', 'log', f'-{count}', '--oneline', '--no-decorate'],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(PROJECT_ROOT),
            timeout=5
        )
        if result.returncode == 0:
            return [line.strip() for line in result.stdout.strip().split('\n') if line.strip()], None
        return [], result.stderr.strip() or f"git log exited {result.returncode}"
    except Exception as e:
        log.warning("digest: git log unavailable (%s)", e)
        return [], f"{type(e).__name__}: {e}"


def _get_current_branch() -> str:
    """Get current git branch name."""
    try:
        result = subprocess.run(
            ['git', 'branch', '--show-current'],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(PROJECT_ROOT),
            timeout=5
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception as e:
        log.warning("digest: git branch unavailable (%s)", e)
    return "unknown"


def _get_distiller_status() -> List[str]:
    """Pending distiller candidates (SIMP-D2-046) — only when there is
    something to review; a missing state file means the distiller never ran."""
    try:
        if not DISTILLER_STATE.exists():
            return []
        pending = json.loads(DISTILLER_STATE.read_text(encoding='utf-8')).get('pending', [])
        if pending:
            return [f"PENDING MEMORY CANDIDATES: {len(pending)} — review with 'simplex distill --review', "
                    f"then --approve/--reject <id> (distiller.py)"]
    except Exception as e:
        log.warning("digest: distiller state unreadable (%s)", e)
        return [f"PENDING MEMORY CANDIDATES: UNAVAILABLE — {type(e).__name__}: {e} (distiller_state.json)"]
    return []


def _get_sweep_status() -> List[str]:
    """The weekly sweeps' lines: the memory sweep's, then the file sweep's
    (SIMP-D2-233). Neither hides the other."""
    return _memory_sweep_lines() + _file_sweep_lines()


def _memory_sweep_lines() -> List[str]:
    """Weekly retire sweep (SIMP-D2-102): last-run line, a failed-cron line,
    and the PENDING RETIRE CANDIDATES line when the queue is non-empty.
    A missing state file means the sweep never ran — no line."""
    try:
        if not SWEEP_STATE.exists():
            return []
        state = json.loads(SWEEP_STATE.read_text(encoding='utf-8'))
    except Exception as e:
        log.warning("digest: sweep state unreadable (%s)", e)
        return [f"PENDING RETIRE CANDIDATES: UNAVAILABLE — {type(e).__name__}: {e} (memory_sweep_state.json)"]
    lines = []
    err = state.get('last_run_error')
    if err:
        lines.append(f"MEMORY SWEEP CRON FAILED [{str(err.get('at', ''))[:10]}]: "
                     f"{err.get('error', 'unknown')} — check logs/memory_sweep.log")
    if state.get('last_run'):
        lines.append(f"Memory sweep last run: {state['last_run'][:10]} — {state.get('last_run_summary', '')}")
    pending = state.get('pending', [])
    if pending:
        lines.append(f"PENDING RETIRE CANDIDATES: {len(pending)} — render the MANDATORY proposal "
                     f"table for the user (simplex memory sweep --review --json, then "
                     f"--approve/--reject <id|all>); "
                     f"nothing is retired until approved, simplex memory restore reverses it")
    return lines


def _file_sweep_lines() -> List[str]:
    """Weekly file sweep (SIMP-D2-233, rule 640), chained to the memory sweep:
    a failed-run line and the PENDING FILE CANDIDATES line; nothing when it
    never ran, ran clean or has an empty queue. The state file is read from
    PROJECT_ROOT at call time (file_sweep.STATE_REL)."""
    path = PROJECT_ROOT / "database" / "file_sweep_state.json"
    try:
        if not path.exists():
            return []
        state = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(state, dict):
            raise ValueError(f"not a JSON object: {type(state).__name__}")
    except Exception as e:
        log.warning("digest: file sweep state unreadable (%s)", e)
        return [f"PENDING FILE CANDIDATES: UNAVAILABLE — {type(e).__name__}: {e} (file_sweep_state.json)"]
    lines = []
    err = state.get('last_run_error')
    if err:
        error = err.get('error', 'unknown') if isinstance(err, dict) else err
        lines.append(f"FILE SWEEP FAILED: {error} — simplex doctor")
    pending = state.get('pending') or []
    if pending:
        lines.append(f"PENDING FILE CANDIDATES: {len(pending)} — render the MANDATORY file proposal table (rule 640)")
    return lines


def _check_onboarding_state() -> List[str]:
    """Surface the config.json untracking seam (SIMP-D2-021): an established
    machine that pulls the untrack commit loses its working-tree config.json and
    must NOT be routed back through onboarding — just re-mark."""
    try:
        try:
            from ..doctor import classify_onboarding
        except ImportError:
            from doctor import classify_onboarding
        state = classify_onboarding(PROJECT_ROOT)
        if state == "lost_config":
            return ["CONFIG LOST: database/config.json is missing but projects.yaml or recorded "
                    "tickets/memory exist — the config untracking migration removed it. Run "
                    "'python3 src/utils/agent_skills/init.py --mark-onboarded' (do NOT re-run onboarding)."]
        if state == "fresh_clone":
            return ["ONBOARDING INCOMPLETE: fresh clone, not initialized. Tell the user, and when they "
                    "say 'initialize' run the Initialize procedure in SETUP.md (scripts/bootstrap.sh; "
                    "Git Bash on Windows). Do not create tickets or memory before it finishes."]
    except Exception as e:
        log.warning("digest: onboarding check failed (%s)", e)
    return []


def _check_memory_layout() -> List[str]:
    """One line when the combined memory file holds memories again after the
    split (doctor.stray_combined, review minor 6 of SIMP-D1-180); [] otherwise
    and on any error."""
    try:
        try:
            from .. import doctor
        except ImportError:
            import doctor
        stray = doctor.stray_combined(PROJECT_ROOT)
        if stray:
            return [f"MEMORY LAYOUT: {stray}. Tell the user; the fix: {doctor.STRAY_COMBINED_FIX}."]
    except Exception as e:
        log.warning("digest: memory layout check failed (%s)", e)
    return []


def _get_ingest_status() -> List[str]:
    """Conversation-ingest staleness (SIMP-D2-147): one line when the DB is more
    than 15 minutes behind the transcripts, one when this repo's own transcript
    directory no longer resolves on a machine that has ingested before — and
    nothing when fresh. On 2026-10-05 the ingest skipped the launch directory
    for 13 hours and exited 0 each time; nothing surfaced it. Same measure as
    doctor (conversation_ingest.ingest_health), taken once at session start, so
    the digest stays byte-stable. Fail-open."""
    try:
        try:
            from ..conversation import conversation_ingest
        except ImportError:
            from conversation import conversation_ingest
        health = conversation_ingest.ingest_health(PROJECT_ROOT / 'database' / 'conversation_history.db')
    except Exception as e:
        log.warning("digest: ingest staleness check failed (%s)", e)
        return []
    lines = []
    if health['unresolved'] and health['ingested']:
        lines.append("INGEST NOT FINDING THIS REPO: no transcript directory resolves for simplex_mind "
                     "although ~/.claude/projects has folders (likely cause: folder discovery) — "
                     "sessions launched here are not being stored; run doctor.py")
    if health['stale']:
        worst = health['stale'][0]
        more = f" (+{len(health['stale']) - 1} more)" if len(health['stale']) > 1 else ""
        lines.append(f"INGEST STALE: conversation history is "
                     f"{conversation_ingest.format_lag(worst['behind_seconds'])} behind the transcripts in "
                     f"{Path(worst['dir']).as_posix()}{more} — recent sessions are missing from history "
                     f"search; run doctor.py")
    return lines


REQUIREMENT_FILES = ('requirements.txt', 'requirements-dev.txt')   # runtime, then the dev tools ci needs
_REQ_NAME_END = re.compile(r'[=<>~!\[;@ ]')   # a requirement's name ends at its first operator or extras


def venv_install_command() -> str:
    """The one command that installs both requirement files into the repo venv (SIMP-L3-010).
    Forward slashes on Windows too: Git Bash drops unquoted backslashes, PowerShell takes both."""
    python = 'venv/Scripts/python.exe' if os.name == 'nt' else 'venv/bin/python'
    return f"{python} -m pip install -r {' -r '.join(REQUIREMENT_FILES)} -e ."


def _check_venv_drift() -> List[str]:
    """Compare requirements.txt and requirements-dev.txt against packages actually
    installed in the repo venv. SIMP-L1-006's root cause: fastembed was added to
    requirements but never installed, and nothing noticed for 10 days (SIMP-L1-007).
    `==` pins are compared; any other specifier is checked for presence only. The dev
    file counts too: a venv without ruff passed this check and `simplex ci` went red
    at its first step (SIMP-L3-010)."""
    issues = []
    try:
        reqs = [PROJECT_ROOT / name for name in REQUIREMENT_FILES if (PROJECT_ROOT / name).exists()]
        if not reqs:
            return []
        venv_lib = PROJECT_ROOT / 'venv' / 'lib'
        site = next(venv_lib.glob('python*/site-packages'), None) if venv_lib.exists() else None
        if site is None:
            win_site = PROJECT_ROOT / 'venv' / 'Lib' / 'site-packages'  # Windows venv layout
            site = win_site if win_site.is_dir() else None
        if site is None:
            return []
        fix = venv_install_command()
        import importlib.metadata as md
        installed = {}
        for dist in md.distributions(path=[str(site)]):
            name = (dist.metadata.get('Name') or '').lower().replace('_', '-')
            if name:
                installed[name] = dist.version
        for req in reqs:
            for line in req.read_text(encoding='utf-8').splitlines():
                line = line.split('#')[0].split(';')[0].strip()   # comment, then environment marker
                if not line:
                    continue
                raw_name = _REQ_NAME_END.split(line, 1)[0].strip()
                if not raw_name:
                    continue
                want = line.split('==', 1)[1].strip() if '==' in line else None
                key = raw_name.lower().replace('_', '-')
                have = installed.get(key)
                if have is None:
                    issues.append(f"DEP MISSING in venv: {raw_name} ({req.name}); run {fix}")
                elif want and have != want:
                    issues.append(f"DEP DRIFT: {key} installed {have}, {req.name} pins {want}")
    except Exception as e:
        log.warning("digest: venv drift check failed (%s)", e)
    return issues


def _get_ref_file():
    """(path, content, error) for the active project's ref file, or None when
    no project is active. Errors are strings — the section must say MISSING
    loudly, never render as a quietly absent project (SIMP-D2-022)."""
    if not _get_active:
        return None
    try:
        active = _get_active()
    except Exception as e:
        return (None, None, f"project resolution failed: {type(e).__name__}: {e}")
    if not active:
        return None
    ref = active.get('ref_file')
    if not ref:
        return (None, None, f"project '{active.get('name')}' has no ref_file: in projects.yaml")
    path = Path(active['path']) / ref
    try:
        return (path, path.read_text(encoding='utf-8'), None)
    except OSError as e:
        return (path, None, f"{type(e).__name__}: {e}")


def ref_section():
    """Render the project ref-file section. Returns (section_text, marker):
    the marker is the one-line terminal notice (systemMessage) so the user can
    see the injection happen (visible-markers rule, memory #78)."""
    return _ref_section_for(_get_ref_file())


def _ref_section_for(info):
    """ref_section() for an already-read _get_ref_file() result."""
    branch = _get_current_branch()
    if info is None:
        return (f"## Project Ref File\nNo active project on branch `{branch}` — brain tools only "
                f"(SIMP tickets).\n",
                f"[ref-file: none — branch {branch}, no active project]")
    path, content, error = info
    if error:
        shown = path.as_posix() if path else '?'
        return (f"## Project Ref File\nREF FILE MISSING: {shown} — {error} "
                f"(projects.yaml ref_file; run doctor.py). Session Start Protocol step 2 "
                f"cannot complete until this is fixed.\n",
                f"[ref-file MISSING: {shown} — run doctor.py]")
    n = len(content.splitlines())
    shown = path.as_posix()
    return (f"## Project Ref File\n[ref-file: {shown} injected — {n} lines] These are the "
            f"active project's standing instructions; follow them for the rest of the session. "
            f"This is a session-start snapshot — the protocol gate demands a re-read if the "
            f"file changes mid-session.\n"
            f'<project-ref-file path="{shown}">\n{content.rstrip()}\n</project-ref-file>\n',
            f"[ref-file: {shown} injected — {n} lines]")


def _collect() -> Dict[str, Any]:
    """Everything the digest shows, gathered once, in the order the sections
    are written. _compose renders it; the hook path renders it again with
    fewer rows when the text must shrink (SIMP-D2-176)."""
    data: Dict[str, Any] = {
        "title": f"# Session Digest — {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "branch": _get_current_branch(),
    }
    data["setting_project"] = _setting_project()
    data["generated"] = _generated_line(data["setting_project"])
    data["resume"] = _get_resume_line()
    data["latest"] = _get_latest_tickets()
    data["latest_label"] = _latest_label()
    data["tickets"] = _get_open_tickets()
    data["checklist"] = _get_checklist_line()
    data["decisions"], data["decisions_error"] = _get_recent_decisions()
    data["systems"] = _get_active_systems_summary()
    data["project_systems"] = (_project_systems_block(data["setting_project"])
                               if data["setting_project"] else [])
    data["commits"], data["git_error"] = _get_recent_git()
    data["distiller"] = _get_distiller_status()
    data["sweep"] = _get_sweep_status()
    data["env"] = _check_onboarding_state() + _check_memory_layout() + _check_venv_drift() + _get_ingest_status()
    return data


def _compose(data: Dict[str, Any], directive: str = "", awaiting=None, decisions=None,
             systems=None, commits=None) -> str:
    """The digest text from _collect's data. `directive` is a line placed
    under the Branch / Project / RESUME lines. awaiting, decisions, systems
    and commits keep only that many rows of their list (None: all of them)."""
    parts = []
    parts.append(data["title"])
    parts.append(f"Branch: `{data['branch']}`")
    setting_project = data["setting_project"]
    if setting_project:
        parts.append(f"Project: `{setting_project.get('name')}` (this session's project; "
                     f"its tickets and memory go to it)")
        if data.get("generated"):
            parts.append(data["generated"])
    if data["resume"]:
        parts.append(data["resume"])
    if directive:
        parts.append(directive)
    parts.append("")

    # 0. Latest tickets (SIMP-D1-217): the greeting's lines; the RESUME line is in the header
    latest_lines = _latest_lines(data["latest"], data["latest_label"])
    head = f"Latest tickets ({data['latest_label']})"
    parts.append(f"## {head}")
    if len(latest_lines) == 1 and latest_lines[0].startswith(head + ": "):
        parts.append(latest_lines[0][len(head) + 2:])     # none open. / unavailable — …
    else:
        parts.extend(latest_lines[1:])
    parts.append("")

    # 1. Open tickets
    tickets = data["tickets"]
    parts.append("## Tickets")
    if tickets.get("error"):
        parts.append(f"Open: UNAVAILABLE — {tickets['error']} (run doctor.py)")
    else:
        parts.append(f"Open: {tickets['count']}")
    if tickets['critical']:
        for t in tickets['critical']:
            parts.append(f"  CRITICAL: {t.get('id')} — {t.get('title')}")
    if tickets['high']:
        for t in tickets['high']:
            parts.append(f"  HIGH: {t.get('id')} — {t.get('title')}")
    subject_line = _bug_subject_line(tickets.get('bug_subjects') or {})
    if subject_line:
        parts.append(subject_line)
    considerations_line = _considerations_line(tickets.get('considerations') or {})
    if considerations_line:
        parts.append(considerations_line)
    fast_line = _fast_line(tickets.get('fast') or [])
    if fast_line:
        parts.append(fast_line)
    parts.extend(_findings_lines(tickets.get('findings') or {}))
    if tickets['in_progress']:
        parts.append("In progress:")
        for t in tickets['in_progress']:
            parts.append(f"  {t.get('id')} — {t.get('title')}")
    if tickets.get('pending_user'):
        parts.append("AWAITING YOUR CONFIRMATION (user-reported fixes — please test):")
        shown = tickets['pending_user'][:awaiting]
        for t in shown:
            line = f"  {t.get('id')} — {t.get('title')}"
            if t.get('checklist'):  # the file to run (SIMP-D2-080)
                line += f" — checklist: {t['checklist']}"
            parts.append(line)
        # counted against the uncapped total, so a list cut here or by the DB cap reads the same
        total = max(tickets.get('pending_total', 0), len(tickets['pending_user']))
        hidden = total - len(shown)
        if hidden > 0:  # a cut list must say so (SIMP-D2-135: 116 awaiting rendered as 50)
            parts.append(f"  …and {hidden} more — run "
                         f"`simplex ticket list --status pending_user_verification --limit 0`")
    if data["checklist"]:
        parts.append(data["checklist"])
    parts.append("")

    # 2. Recent decisions (newest first: a cut drops the oldest)
    decision_rows = data["decisions"][:decisions]
    if decision_rows or data["decisions_error"]:
        parts.append("## Recent Decisions (14d)")
        for d in decision_rows:       # rows from the stores that could be read, with an error below
            created = _decided_at(d)[:10]
            content = d.get('content', '')
            if len(content) > DECISION_CHARS:
                content = content[:DECISION_CHARS - 3] + '...'
            parts.append(f"- [{created}] {content}")
        if data["decisions_error"]:
            parts.append(f"UNAVAILABLE — {data['decisions_error']} (run doctor.py)")
        parts.append("")

    # 3. Active systems summary
    system_lines = list(data["systems"])
    if data["project_systems"]:
        if system_lines:
            system_lines.append("")
        system_lines.extend(data["project_systems"])
    system_lines = system_lines[:systems]
    while system_lines and not system_lines[-1]:
        system_lines.pop()
    if system_lines:
        parts.append("## Active Systems")
        parts.extend(system_lines)
        parts.append("")

    # 4. Recent git
    commit_rows = data["commits"][:commits]
    if data["git_error"]:
        parts.append("## Recent Commits")
        parts.append(f"UNAVAILABLE — {data['git_error']}")
        parts.append("")
    elif commit_rows:
        parts.append("## Recent Commits")
        for c in commit_rows:
            parts.append(f"- {c}")
        parts.append("")

    # 5. Distiller queue — only when candidates await review
    if data["distiller"]:
        parts.append("## Memory Candidates")
        parts.extend(data["distiller"])
        parts.append("")

    # 6. The weekly sweeps — the memory sweep's lines once it has run (SIMP-D2-102),
    # the file sweep's when it failed or has pending candidates (SIMP-D2-233). The
    # header stays `## Memory Sweep`: tests and database/ARCHITECTURE.md name it.
    if data["sweep"]:
        parts.append("## Memory Sweep")
        parts.extend(data["sweep"])
        parts.append("")

    if data["env"]:
        parts.append("## Environment")
        for line in data["env"]:
            parts.append(line)
        parts.append("")

    return '\n'.join(parts)


def generate_digest() -> str:
    """Generate the session digest."""
    return _compose(_collect())


def _cap_lines(digest: str) -> str:
    """The digest body capped at 200 lines; the ref section is appended after."""
    if len(digest.split('\n')) > 200:
        # Trim to keep under 200 lines — the ref section below is exempt
        lines = digest.split('\n')[:200]
        lines.append("\n*[truncated — digest exceeded 200 lines]*")
        digest = '\n'.join(lines)
    return digest


def render(include_ref: bool = True):
    """Digest body (capped at 200 lines) + the ref-file section appended
    AFTER the cap. Returns (text, marker)."""
    digest = _cap_lines(generate_digest())
    if not include_ref:
        return digest, ""
    section, marker = ref_section()
    return digest.rstrip('\n') + '\n\n' + section, marker


# Claude Code's 10,000-character cap on a hook string (SIMP-D2-176): the
# limit, the budget and the length rule live in _common, shared with the
# project hook relay.
SHORTENED_LINE = ("(digest shortened to fit the 10,000-character hook limit — "
                  "run `simplex digest` to see all of it)")
# What gives way, in order, when the hook text is over budget: a _compose
# keyword and the _collect list it cuts.
SHRINK_ORDER = (("awaiting", lambda d: d["tickets"].get("pending_user") or []),
                ("decisions", lambda d: d["decisions"]),
                ("systems", lambda d: d["systems"] + ([""] if d["systems"] and d["project_systems"] else [])
                 + d["project_systems"]),
                ("commits", lambda d: d["commits"]))


def ref_read_directive(path: Path, lines: int,
                       limit_label: str = "10,000-character hook limit") -> str:
    """The line that replaces an oversized ref file near the digest's top."""
    return (f"[ref-file: {path.as_posix()} — {lines} lines, not injected: too large for the "
            f"{limit_label}] Read the whole file now with the Read tool, "
            f"before anything else, and follow it for the rest of the session; these are the "
            f"active project's standing instructions. The protocol gate repeats this demand on "
            f"every prompt until the read is recorded.")


_hook_data = None   # the last render_hook() / render_hook_split_ref()'s _collect() data, for the greeting


def _fit_digest_to_budget(data: Dict[str, Any], directive: str, tail: str) -> str:
    """Shrink the digest body (plus optional `tail`) to fit within
    HOOK_TEXT_BUDGET using SHRINK_ORDER, then whole-line trimming as last resort."""
    limits: Dict[str, Any] = {}

    def build(shortened: bool) -> str:
        body = _cap_lines(_compose(data, directive, **limits)).rstrip('\n')
        if tail:
            body += '\n\n' + tail.rstrip('\n')
        return body + ('\n\n' + SHORTENED_LINE if shortened else '') + '\n'

    text = build(False)
    if hook_text_len(text) <= HOOK_TEXT_BUDGET:
        return text
    for key, rows in SHRINK_ORDER:
        for keep in range(len(rows(data)) - 1, -1, -1):
            limits[key] = keep
            text = build(True)
            if hook_text_len(text) <= HOOK_TEXT_BUDGET:
                return text
    # Last resort: whole lines from the end, the directive near the top stays.
    lines = build(False).rstrip('\n').split('\n')
    while lines:
        text = '\n'.join(lines) + '\n\n' + SHORTENED_LINE + '\n'
        if hook_text_len(text) <= HOOK_TEXT_BUDGET:
            break
        lines.pop()
    return text


def render_hook():
    """The SessionStart hook text within HOOK_TEXT_BUDGET. Returns (text,
    marker, ref_state), ref_state being what the protocol gate reads.

    When the digest and the whole ref section fit, the output is render()'s.
    Otherwise the ref file is left out and a directive to Read it goes under
    the Branch lines (read mode), and if the text is still over budget the
    awaiting rows, decisions, systems and commits give way in that order,
    then whole lines from the end; a shortened digest ends with SHORTENED_LINE."""
    global _hook_data
    data = _collect()
    _hook_data = data     # main's greeting reads it: the ticket DB is queried once per run
    info = _get_ref_file()
    section, marker = _ref_section_for(info)
    text = _cap_lines(_compose(data)).rstrip('\n') + '\n\n' + section
    if hook_text_len(text) <= HOOK_TEXT_BUDGET:
        return text, marker, {"mode": "inline"}

    directive, tail, ref_state = "", section, {"mode": "inline"}
    if info is not None and info[1] is not None:   # a ref file that was read: Read it instead
        path, content, _ = info
        n = len(content.splitlines())
        directive, tail = ref_read_directive(path, n), ""
        marker = f"[ref-file: {path.as_posix()} — {n} lines, too large to inject: the agent must Read it]"
        ref_state = {"mode": "read", "path": path.as_posix(), "lines": n, "read_at": None}

    return _fit_digest_to_budget(data, directive, tail), marker, ref_state


def render_hook_split_ref(max_ref_bytes: int = AGY_REF_INLINE_MAX_BYTES):
    """Antigravity root SessionStart variant (SIMP-D1-348): returns
    (ref_context, digest_text, marker, ref_state).

    When the active project has a readable ref file whose formatted section fits
    within `max_ref_bytes` UTF-8 bytes, it is returned separately in
    `ref_context` (for Step 1 of Antigravity `injectSteps`, preserving a
    byte-stable prefix across `/clear`) while `digest_text` carries only the
    digest body within HOOK_TEXT_BUDGET (never dropping `ref_context` when the
    digest shrinks). Above `max_ref_bytes`, `ref_context` is empty and
    `ref_state` falls back to `mode="read"` with `budget_label`. With no active
    project or a missing/unreadable ref file, `ref_context` is empty and the
    ref section stays in `digest_text`."""
    global _hook_data
    data = _collect()
    _hook_data = data
    info = _get_ref_file()
    section, marker = _ref_section_for(info)

    if info is not None and info[1] is not None:
        candidate = section.rstrip('\n') + '\n'
        if utf8_byte_len(candidate) <= max_ref_bytes:
            digest_text = _fit_digest_to_budget(data, "", "")
            return candidate, digest_text, marker, {"mode": "inline"}
        path, content, _ = info
        n = len(content.splitlines())
        limit_label = f"{max_ref_bytes:,}-byte Antigravity inline limit"
        directive = ref_read_directive(path, n, limit_label=limit_label)
        marker = f"[ref-file: {path.as_posix()} — {n} lines, too large to inject: the agent must Read it]"
        ref_state = {
            "mode": "read",
            "path": path.as_posix(),
            "lines": n,
            "read_at": None,
            "budget_label": limit_label,
        }
        digest_text = _fit_digest_to_budget(data, directive, "")
        return "", digest_text, marker, ref_state

    digest_text = _fit_digest_to_budget(data, "", section)
    return "", digest_text, marker, {"mode": "inline"}


def _hook_state():
    try:
        from . import hook_state
    except ImportError:
        import hook_state
    return hook_state


_session_source = "unknown"   # this SessionStart payload's source, sanitised (SIMP-D2-211)
# Why the stamp holds what it holds: "kept" when the session had one, else the
# chooser's word (project_resolver.choose_session_project: setting,
# no-process-key, record-unreadable, no-record, pending, inherited) or
# "unregistered" when the record named a project that is not registered; for a
# Hermes session (SIMP-D1-260) hermes-record, hermes-start, hermes-inherit (a
# kept stamp whose project the new record inherited), hermes-record-unreadable
# or hermes-record-write-failed (_hermes_choice); for an Antigravity session
# (SIMP-D1-341) agy-record, agy-tab, agy-start, agy-inherit,
# agy-record-unreadable or agy-record-write-failed (_agy_choice).
_stamp_why = None
# Antigravity tab-anchor outcome for _trace_session_start (SIMP-D1-348):
# None for Claude Code / Hermes sessions; else `<agy-pid-start>|missing|suppressed|subagent`.
_agy_anchor_trace = None


def _choose_project(hook_state, sid: str):
    """(project or None, why) for a session with no stamp yet (SIMP-D2-211):
    the chooser's answer from the payload's source and this process's record
    (read only after a /clear or a compaction, and only with a process key),
    a name that is not a registered project replaced by the setting
    (`unregistered`), and "take the setting" = the active_project setting
    when it names a registered project, else no project."""
    if not _resolver:
        return None, "setting"
    choice, why = None, "setting"
    try:
        key = hook_state.process_key(sid)
        read = (hook_state.read_process_record(key)
                if key and _session_source in ("clear", "compact") else None)
        choice, why = _resolver.choose_session_project(_session_source, bool(key), read)
        if choice and not _resolver.is_valid_project_name(choice):
            choice, why = None, "unregistered"
    except Exception:
        if choice:
            why = "unregistered"     # the pick could not be confirmed as registered
        choice = None
    if choice is None:
        try:
            setting = _resolver.get_active_setting()
            choice = setting if _resolver.is_valid_project_name(setting) else None
        except Exception:
            choice = None
    return choice or None, why


def _is_hermes_session(hook_state, sid: str, data) -> bool:
    """True when this SessionStart is a Hermes session's (SIMP-D1-260): the
    process is a Hermes one (hook_state.hermes_session_id), hooks.db holds a
    hermes_project row for `sid`, or the payload has the Hermes shell-hook
    shape (a dict `extra` and a `profile` key at the top level)."""
    if hook_state.hermes_session_id() is not None or hook_state.hermes_row_exists(sid):
        return True
    return isinstance(data, dict) and isinstance(data.get("extra"), dict) and "profile" in data


def _hermes_choice(hook_state, sid: str, before):
    """(project or None, why) for a Hermes session's stamp (SIMP-D1-260), from
    its own record and never the setting. Decided on the session's own row:
    none with a stamp already there (`before`: a session open before records
    existed, resumed) -> a record inheriting the stamp's project ("" when it
    names none) is written (by inherit), and the caller keeps the stamp
    (`hermes-inherit`); none with no stamp -> the record {"project": ""} is
    written (by start) and no project (`hermes-start`); a row that cannot be
    read is left as it is, no project (`hermes-record-unreadable`); else the
    record's project followed through any `follow` link, when it is a
    registered project (`hermes-record`; a parent with no record answers with
    its stamp, hook_state.read_hermes_answer). A child whose parent has no
    record keeps its `follow` row (ruling: memory SIMP-M-D1-298). A record
    write that fails is traced `hermes-record-write-failed`."""
    status, _ = hook_state.read_hermes_record(sid)
    if status == "none":
        if isinstance(before, dict) and before.get("session_start"):
            stamped = before.get("project")
            written = hook_state.set_hermes_project(sid, stamped if isinstance(stamped, str) else "", "inherit")
            return None, "hermes-inherit" if written else "hermes-record-write-failed"
        written = hook_state.set_hermes_project(sid, "", "start")
        return None, "hermes-start" if written else "hermes-record-write-failed"
    if status != "ok":
        return None, "hermes-record-unreadable"
    status, name = hook_state.read_hermes_answer(sid)
    if status in ("ok", "stamp") and name and _resolver and _resolver.is_valid_project_name(name):
        return name, "hermes-record"
    return None, "hermes-record"


def _is_agy_session(hook_state, sid: str) -> bool:
    """True when this SessionStart is an Antigravity session's (SIMP-D1-341):
    the process is an Antigravity one (hook_state.agy_session_id) or hooks.db
    holds an agy_project row for `sid`. Checked only when `_is_hermes_session`
    is False so Hermes always takes precedence."""
    return hook_state.agy_session_id() is not None or hook_state.agy_row_exists(sid)


def _agy_choice(hook_state, sid: str, before):
    """(project or None, why) for an Antigravity session's stamp (SIMP-D1-341,
    Option B2; SIMP-D1-348 `agy_tab` inheritance across `/clear`), from its own
    agy_project record (or tab pointer on `/clear`) and never the setting.
    Decided in order:
    1. existing readable own row -> keep behavior (`agy-record`), and if root
       (not a subagent / `follow` row) with a tab anchor, sync `agy_tab`;
    2. unreadable own row -> leave intact (`agy-record-unreadable`), do not
       overwrite `agy_tab`;
    3. none with a stamp already there (`before`) -> write inherit record
       (`agy-inherit`), and if root with a tab anchor, sync `agy_tab`;
    4. none with no stamp and a different `agy_root_session_id()` -> subagent
       `follow` row written (`by="child"`, `agy-record`), never touch `agy_tab`;
    5. none with no stamp and root with a tab anchor whose `agy_tab` points at
       a previous root conversation with a readable answer -> inherit its
       project (`by="tab"`, `agy-tab`) and update `agy_tab` to `sid`;
    6. fallback (fresh tab / no anchor / no prior tab row) -> write
       `{"project": ""}` (`by="start"`, `agy-start`) and record `agy_tab`.
    A failed record write is traced `agy-record-write-failed`."""
    global _agy_anchor_trace
    root = hook_state.agy_root_session_id()
    is_subagent = bool(root and root != sid)
    if is_subagent:
        _agy_anchor_trace = "subagent"
        tab_key = None
    elif hook_state.agy_tab_suppressed():
        tab_key = None
        _agy_anchor_trace = "suppressed"
    else:
        tab_key = hook_state.agy_tab_key()
        _agy_anchor_trace = tab_key or "missing"

    status, rec = hook_state.read_agy_record(sid)
    if status == "ok":
        if isinstance(rec, dict) and "follow" in rec:
            _agy_anchor_trace = "subagent"
        elif not is_subagent and tab_key:
            hook_state.set_agy_tab(tab_key, sid)
        a_status, name = hook_state.read_agy_answer(sid)
        if a_status in ("ok", "stamp") and name and _resolver and _resolver.is_valid_project_name(name):
            return name, "agy-record"
        return None, "agy-record"
    if status != "none":
        return None, "agy-record-unreadable"

    if isinstance(before, dict) and before.get("session_start"):
        stamped = before.get("project")
        written = hook_state.set_agy_project(sid, stamped if isinstance(stamped, str) else "", "inherit")
        if written and not is_subagent and tab_key:
            hook_state.set_agy_tab(tab_key, sid)
        return None, "agy-inherit" if written else "agy-record-write-failed"

    if is_subagent:
        written = hook_state.set_agy_follow(sid, root)
        if not written:
            return None, "agy-record-write-failed"
        a_status, name = hook_state.read_agy_answer(sid)
        if a_status in ("ok", "stamp") and name and _resolver and _resolver.is_valid_project_name(name):
            return name, "agy-record"
        return None, "agy-record"

    if tab_key:
        t_status, last_root = hook_state.read_agy_tab(tab_key)
        if t_status == "ok" and last_root and last_root != sid:
            a_status, prev_proj = hook_state.read_agy_answer(last_root)
            if a_status in ("ok", "stamp"):
                inherited = (
                    prev_proj
                    if (prev_proj and _resolver and _resolver.is_valid_project_name(prev_proj))
                    else ""
                )
                written = hook_state.set_agy_project(sid, inherited, "tab")
                if written:
                    hook_state.set_agy_tab(tab_key, sid)
                    return inherited or None, "agy-tab"
                return None, "agy-record-write-failed"

    written = hook_state.set_agy_project(sid, "", "start")
    if written and tab_key:
        hook_state.set_agy_tab(tab_key, sid)
    return None, "agy-start" if written else "agy-record-write-failed"


def _stamp_session_start_from_stdin() -> str:
    """SIMP-D2-108: the SessionStart hook is the only event guaranteed to run
    before any work, so it writes the session's authoritative session_start
    (hook_state.stamp_session_start). Both gates prefer this stamp; their own
    lazy stamps stay as fallbacks. Background: a prompt that starts with '!'
    never fires UserPromptSubmit, so protocol_gate's first-prompt stamp can
    land AFTER a ticket touched via '! simplex ticket update', and the ticket
    gate's first-call-minus-120 s fallback missed a touch 135 s earlier
    (round 16, 2026-09-07). Reads the harness payload from stdin; a tty,
    empty, or malformed stdin stamps nothing and never blocks. Output is
    untouched (the digest stays byte-stable, SIMP-D2-036).
    SIMP-D1-121: the stamp also records the session's project when it names a
    registered one, and this process is pinned to the session, so the digest
    resolves through the stamp just written. SIMP-D2-211: a new session's
    project is chosen by _choose_project: after a /clear or a compaction the
    project of this Claude Code process's record (the tab keeps its project,
    or takes the switch that waits for its /clear), else the active_project
    setting. Returns the session id ('' when there is none).
    The payload's `source` (startup, resume, clear, compact), sanitised, is
    kept in _session_source for the rest of the run, and _stamp_why says why
    the stamp holds its project (`kept` when the session already had one);
    _trace_session_start records both.
    SIMP-D1-260: a Hermes session (_is_hermes_session) takes its stamp's
    project from its own record (_hermes_choice), which is written when there
    is none: inheriting the kept stamp's project, else with no project; the
    setting is never read for it."""
    global _session_source, _stamp_why, _agy_anchor_trace
    _agy_anchor_trace = None
    try:
        hook_state = _hook_state()
        stdin = sys.stdin
        if stdin is None or stdin.isatty():
            return ""
        raw = stdin.buffer.read().decode("utf-8-sig")
        data = json.loads(raw) if raw.strip() else {}
        source = str(data.get("source") or "")
        _session_source = source if re.fullmatch(r"[a-z_-]{1,20}", source) else "unknown"
        sid = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id") or ""))[:64]
        if not sid:
            return ""
        before = hook_state.get_state(hook_state.SESSION_HOOK, sid)
        project = None
        hermes = _is_hermes_session(hook_state, sid, data)
        agy = (not hermes) and _is_agy_session(hook_state, sid)
        if hermes:
            hermes_project, hermes_why = _hermes_choice(hook_state, sid, before)
        elif agy:
            agy_project, agy_why = _agy_choice(hook_state, sid, before)
        if isinstance(before, dict) and before.get("session_start"):
            if hermes and hermes_why in ("hermes-inherit", "hermes-record-write-failed"):
                _stamp_why = hermes_why
            elif agy and agy_why in ("agy-inherit", "agy-record-write-failed"):
                _stamp_why = agy_why
            else:
                _stamp_why = "kept"
        elif hermes:
            project, _stamp_why = hermes_project, hermes_why
        elif agy:
            project, _stamp_why = agy_project, agy_why
        else:
            project, _stamp_why = _choose_project(hook_state, sid)
        hook_state.stamp_session_start(sid, project=project)
        if _resolver:
            _resolver.use_session(sid)
        return sid
    except Exception:
        return ""


def _export_session_project(sid: str) -> None:
    """Spec 4.4 item 2 (SIMP-D1-121): when this session's stamp names a
    project, append `export SIMPLEX_PROJECT=<name>` to the file Claude Code
    names in CLAUDE_ENV_FILE, so brain tools the agent runs through its shell
    follow the session's project. Read back from the stamp, so a resumed
    session exports the project it started with. A literal value only: no
    quotes, no `$` (checked live in plan step C4). In branch mode the stamp
    has no project and nothing is written. A failure never reaches the
    digest; it is logged to hooks.db."""
    if not sid:
        return
    hook_state = _hook_state()
    try:
        state = hook_state.get_state(hook_state.SESSION_HOOK, sid)
        project = state.get("project") if isinstance(state, dict) else None
        if not project:
            return
        target = os.environ.get("CLAUDE_ENV_FILE")
        if not target:
            return
        if not (_resolver and _resolver.is_valid_project_name(project)):
            raise ValueError(f"stamped project {project!r} is not a registered project")
        path = Path(target)
        lead = ""
        if path.is_file():
            with open(path, "rb") as f:
                size = f.seek(0, os.SEEK_END)
                if size:
                    f.seek(size - 1)
                    lead = "" if f.read(1) == b"\n" else "\n"
        with open(path, "a", encoding="utf-8", newline="") as f:
            f.write(f"{lead}export SIMPLEX_PROJECT={project}\n")
    except Exception as e:
        hook_state.log_event("session_digest", sid, "env_export", "degraded",
                             reason=f"{type(e).__name__}: {e}")


def _trace_session_start(sid: str) -> None:
    """One hooks.db row per SessionStart (SIMP-D2-211): hook session_digest,
    check session_start, outcome `recorded`, reason
    `source=<s> pid=<CLAUDE_PID or missing> project=<stamped or none> why=<w>`.
    Written after the stamp, so it names the project actually stamped. The
    outcome is never `degraded` (doctor warns on those). Prints nothing, and a
    failure is swallowed: the trace never costs the digest."""
    if not sid:
        return
    try:
        hook_state = _hook_state()
        state = hook_state.get_state(hook_state.SESSION_HOOK, sid)
        project = state.get("project") if isinstance(state, dict) else None
        pid = hook_state.claude_pid() or "missing"
        reason = (f"source={_session_source} pid={pid} "
                  f"project={project or 'none'} why={_stamp_why or 'unknown'}")
        if _agy_anchor_trace is not None:
            reason += f" agy_anchor={_agy_anchor_trace}"
        hook_state.log_event("session_digest", sid, "session_start", "recorded", reason=reason)
    except Exception:
        pass


def _record_process(sid: str) -> None:
    """Bring this Claude Code process's record up to date after the stamp
    (SIMP-D2-211), when this hook run has a process key: `current` = the
    project of the session's stamp read back from hooks.db ("" when it names
    none), never the chooser's pick, so a resumed session records the project
    it keeps. The waiting switch is kept only by a compaction; every other
    source drops it (a new process on a recycled pid that starts with resume
    must not take a dead process's switch). No stamp to read back (its write
    failed): nothing is written. Prints nothing; a failed write logs one
    degraded row (check process_record) and never reaches the digest."""
    if not sid:
        return
    try:
        hook_state = _hook_state()
        key = hook_state.process_key(sid)
        if not key:
            return
        state = hook_state.get_state(hook_state.SESSION_HOOK, sid)
        if not isinstance(state, dict) or not state.get("session_start"):
            return
        project = state.get("project")
        current = project if isinstance(project, str) else ""
        if not hook_state.set_process_current(key, current, keep_pending=_session_source == "compact"):
            hook_state.log_event("session_digest", sid, "process_record", "degraded",
                                 reason="hooks.db write failed")
    except Exception as e:
        try:
            _hook_state().log_event("session_digest", sid, "process_record", "degraded",
                                    reason=f"{type(e).__name__}: {e}")
        except Exception:
            pass


def _refresh_file_index(sid: str) -> None:
    """Incrementally refresh `database/file_index.db` on SessionStart (SIMP-D1-326).
    Fails open: logs a warning and a hooks.db degraded row on error, never prints
    to stdout and never raises."""
    if not (PROJECT_ROOT / "docs" / "repo_consistency.yaml").is_file():
        return
    try:
        try:
            from .. import file_index
        except ImportError:
            import file_index
        file_index.sync_index(PROJECT_ROOT)
    except Exception as e:
        log.warning("digest: file_index refresh unavailable (%s)", e)
        if sid:
            try:
                _hook_state().log_event(
                    "session_digest", sid, "file_index", "degraded",
                    reason=f"{type(e).__name__}: {e}",
                )
            except Exception:
                pass


def _record_ref_state(sid: str, ref_state) -> None:
    """Write this SessionStart's ref-file mode to hooks.db for the protocol
    gate and evidence capture (SIMP-D2-176). Every SessionStart rewrites it,
    so a compaction, which drops an earlier read from context, makes the gate
    demand the read again. A failure is logged and never reaches the digest."""
    if not sid:
        return
    hook_state = _hook_state()
    try:
        if not hook_state.set_state(hook_state.REF_FILE_HOOK, sid, ref_state):
            raise RuntimeError("hooks.db write failed")
    except Exception as e:
        hook_state.log_event("session_digest", sid, "ref_state", "degraded",
                             reason=f"{type(e).__name__}: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Session-start digest")
    ap.add_argument('--hook', action='store_true',
                    help='SessionStart hook mode: JSON envelope with additionalContext + a '
                         'visible systemMessage (the Latest tickets greeting, the ref-file '
                         'marker last), within the hook-text limit (plain text otherwise)')
    ap.add_argument('--agy-inline-ref', action='store_true',
                    help='Antigravity root SessionStart mode (with --hook): return the active '
                         'project ref file separately in hookSpecificOutput.refContext when '
                         'within AGY_REF_INLINE_MAX_BYTES UTF-8 bytes')
    args = ap.parse_args(argv)
    ref_context = ""
    if args.hook:
        global _hook_data, _session_source, _stamp_why, _agy_anchor_trace
        _hook_data = None
        _session_source, _stamp_why, _agy_anchor_trace = "unknown", None, None
        sid = _stamp_session_start_from_stdin()
        _export_session_project(sid)
        _trace_session_start(sid)
        _record_process(sid)
        _refresh_file_index(sid)
        if args.agy_inline_ref:
            ref_context, text, marker, ref_state = render_hook_split_ref()
        else:
            text, marker, ref_state = render_hook()
        _record_ref_state(sid, ref_state)
        visible = marker
        try:
            if _hook_data is not None:
                visible = _greeting(_hook_data, marker)
        except Exception as e:      # the greeting never costs the marker
            log.warning("digest: greeting unavailable (%s)", e)
    else:
        text, marker = render()
    if args.hook:
        hso: Dict[str, Any] = {
            "hookEventName": "SessionStart",
            "additionalContext": text,
        }
        if ref_context:
            hso["refContext"] = ref_context
        print(json.dumps({
            "systemMessage": visible,
            "hookSpecificOutput": hso,
        }))
    else:
        print(text)


if __name__ == "__main__":
    main()
