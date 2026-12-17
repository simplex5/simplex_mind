# 220 Tickets: closure guard, findings, groups, merge

Rule file 220 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## Closure guard

The ticket tool refuses these; its refusal names the exits.

1. **A user-reported bug** (`origin=user_report`, or a bug with no origin from before origins existed)
   reaches `done` or `wont_fix` only with `--user-confirmed "<the user's exact words>"`. Pass only words
   the user said; they are stored on the ticket. Until then park it: `--status pending_user_verification`.
   The user is the only judge that the symptom is gone; a passing test or fixture does not close it.
   The digest lists parked tickets under AWAITING YOUR CONFIRMATION, 50 at most, then
   `…and N more — run simplex ticket list --status pending_user_verification --limit 0`.
2. **A user-facing ticket** (`--user-facing`, set-only, `UF *` in lists) parks only with
   `--checklist <path>` recorded (an existing `*-manual-tests.md`), and reaches `done` or `wont_fix`
   only with that checklist and `--user-confirmed` quoting the user's marks (rule 410). Skipped for a
   project with `checklists: false`. `ticket_read` shows `User-facing:` and `Checklist:` lines.
3. **An open finding** blocks `pending_user_verification`, `done` and `wont_fix`. Settle each one:
   - `--resolve-finding N --as fixed`
   - `--resolve-finding N --as accepted_limit --finding-note "<the limit, as the user will be told>"`
   - `--resolve-finding N --as wont_fix --finding-note "..."`
   - `--promote-finding N`: an entirely new bug, its own ticket
   - `--as open` reopens one. Several numbers can share one `--as`.
   Rules 1 and 2 still apply after. An accepted limit is told to the user, and `simplex checklist new`
   copies it into the checklist's Known limits.
4. **A fast mark** (`--fast <sha>`: built in Fast mode, never checked) blocks `done` and size S;
   `wont_fix` and parking are allowed. `--fast none` clears it after hardening or at the start of a
   rebuild (rule 420; the `delegated-work`
   skill, section 7). On a merge, an unfinished fast child's mark passes to an unmarked parent (refused
   into a size S parent); `--undo` clears a mark taken that way.

## Findings

- A finding (`F1`, `F2`, ... per ticket) goes on the ticket being worked. States: `open`, `fixed`,
  `accepted_limit`, `wont_fix`, `moved`. `ticket_read` prints them.
- A finding is refused on a `done`, `wont_fix` or `merged` ticket: reopen it, or it is a new ticket.
  On a parked ticket it is accepted with a warning.
- `ticket_update.py` applies finding steps first, then field changes (status, priority, type, title,
  description), then `--note`. A refusal leaves the fields and notes as they were.

## Groups and duplicates

- `--subject <slug>` groups related tickets; `--epic <ID>` ties a ticket to its epic in the same
  database, one level deep.
- `ticket_create.py` prints a `WARN` with near-duplicate titles in that database (any status). Creation
  goes ahead; check the listed ids before making a twin.

## Merge

- A ticket that is part of another's work is folded into it. Preview first, then merge:
  ```bash
  python3 src/utils/agent_skills/tickets/ticket_merge.py CHILD --into PARENT --dry-run
  python3 src/utils/agent_skills/tickets/ticket_merge.py CHILD --into PARENT
  ```
- The child's title, description and notes become one finding on the parent, its findings move over,
  and the child is left `merged` with its text kept; `ticket_read CHILD` starts
  `MERGED into PARENT (finding F<n>)`. Nothing is deleted.
- The finding's state follows the child's status: `open`, `in_progress` or `blocked` -> `open`;
  `pending_user_verification` or `done` -> `fixed`; `wont_fix` -> `wont_fix`.
- A merge does not get round the guard. The parent takes on what the child still owed: an unconfirmed
  user-reported child means the parent needs `--user-confirmed`; an unfinished user-facing child makes
  the parent user-facing. Unfinished work cannot fold into a `done` or `wont_fix` parent. An open child
  raises the parent's priority to its own.
- Only the merge tool sets `merged`; `--status` cannot set or undo it. `--undo` makes the child its own
  ticket again.
