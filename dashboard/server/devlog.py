"""A project's devlog and known issues, derived from its tickets alone (DASH-D2-003). Pure functions.

    changes_since(tickets, since)   the player-facing tickets finished since the build mark, newest first
    known_issues(tickets)           the bug and improvement tickets not resolved yet
    row(ticket)                     the fields the dashboard shows of a ticket

Nobody writes a devlog by hand (the user, 2026-11-17: "im not writing any of this by hand"). The text
of every entry is the ticket's player line, the newest note starting `PLAYER:` that agents write
(simplex_mind CLAUDE.md "Player line", SIMP-D2-219); player_line is None when there is none, and the
screens fall back to the title.

- A change is a ticket of a player-facing type (bug, feature, improvement) that is done or waiting on
  the user (pending_user_verification). Its time is resolved_at when done, else updated_at (the brain
  stamps no time for the park itself, so a note added after the park moves it later). It counts when
  that time is after `since`; with no since, every such ticket counts.
- A known issue is a bug or improvement ticket that is open, in progress or blocked. A consideration
  (placeholder content) is not one, nor a feature not built yet.
- Times are the brain's: UTC, `YYYY-MM-DD HH:MM:SS`, compared as text.
"""

import re

PLAYER_TYPES =("bug", "feature", "improvement")
ISSUE_TYPES = ("bug", "improvement")
FINISHED = ("done", "pending_user_verification")
UNRESOLVED = ("open", "in_progress", "blocked")
FIELDS = ("id", "title", "ticket_type", "status", "priority", "subject", "origin", "created_at", "updated_at",
          "resolved_at")


_STAMP = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}"
# a note block is `[<stamp>] <text>` up to the next block's stamp (the brain's append_note layout)
_PLAYER_RE = re.compile(rf"^\[{_STAMP}\] PLAYER:(.*?)(?=\n\n\[{_STAMP}\] |\Z)", re.M | re.S)


def player_line(notes: str | None) -> str | None:
    """The newest `PLAYER:` note's text, its lines joined (SIMP-D2-219), or None when there is none."""
    found = _PLAYER_RE.findall(notes or "")
    text = " ".join(found[-1].split()) if found else ""
    return text or None


def row(ticket: dict) -> dict:
    return {**{k: ticket.get(k) for k in FIELDS}, "player_line": player_line(ticket.get("notes"))}


def changed_at(ticket: dict) -> str | None:
    """When a finished ticket was finished: resolved_at when done, else updated_at (see the docstring)."""
    if ticket.get("status") == "done":
        return ticket.get("resolved_at") or ticket.get("updated_at")
    return ticket.get("updated_at")


def changes_since(tickets: list[dict], since: str | None) -> list[dict]:
    out = []
    for t in tickets:
        if t.get("ticket_type") not in PLAYER_TYPES or t.get("status") not in FINISHED:
            continue
        at = changed_at(t)
        if since and (not at or at <= since):
            continue
        out.append({**row(t), "changed_at": at,
                    "state": "confirmed" if t.get("status") == "done" else "waiting"})
    return sorted(out, key=lambda c: (c["changed_at"] or "", c["id"]), reverse=True)


def known_issues(tickets: list[dict]) -> list[dict]:
    return [row(t) for t in tickets if t.get("ticket_type") in ISSUE_TYPES and t.get("status") in UNRESOLVED]
