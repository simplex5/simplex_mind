"""A project's devlog and known issues, derived from its tickets alone (DASH-D2-003). Pure functions.

    changes_since(tickets, since)   the player-facing tickets finished since the build mark, newest first
    known_issues(tickets)           the bug and improvement tickets not resolved yet
    row(ticket)                     the fields the dashboard shows of a ticket

Nobody writes a devlog by hand (the user, 2026-11-17: "im not writing any of this by hand"). The text
of every entry is the ticket's title.

- A change is a ticket of a player-facing type (bug, feature, improvement) that is done or waiting on
  the user (pending_user_verification). Its time is resolved_at when done, else updated_at (the brain
  stamps no time for the park itself, so a note added after the park moves it later). It counts when
  that time is after `since`; with no since, every such ticket counts.
- A known issue is a bug or improvement ticket that is open, in progress or blocked. A consideration
  (placeholder content) is not one, nor a feature not built yet.
- Times are the brain's: UTC, `YYYY-MM-DD HH:MM:SS`, compared as text.
"""

PLAYER_TYPES = ("bug", "feature", "improvement")
ISSUE_TYPES = ("bug", "improvement")
FINISHED = ("done", "pending_user_verification")
UNRESOLVED = ("open", "in_progress", "blocked")
FIELDS = ("id", "title", "ticket_type", "status", "priority", "subject", "origin", "created_at", "updated_at",
          "resolved_at")


def row(ticket: dict) -> dict:
    return {k: ticket.get(k) for k in FIELDS}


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
