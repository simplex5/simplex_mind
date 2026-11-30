# 220 Tickets: closure guard, findings, groups, merge

Rule file 220 of the index in CLAUDE.md. Read it whole before the work it covers.

**Closure guard (SIMP-D2-063):** `done`/`wont_fix` on a user-reported bug
(`origin=user_report`, or any pre-migration NULL-origin bug) is DENIED unless
`--user-confirmed "<the user's verbatim confirmation>"` is passed — only pass words the
user actually said; the quote is stored on the ticket as an audit string. Until the user
confirms, park the fix with `--status pending_user_verification` (surfaced in the session
digest as AWAITING YOUR CONFIRMATION — capped at 50 rows; a longer queue ends with
`…and N more — run simplex ticket list --status pending_user_verification --limit 0`, SIMP-D2-135). The user is the only oracle for "the symptom is
gone" — mechanism verification in a fixture does not close a user-reported bug.

**Closure guard rule 2 (SIMP-D2-080):** a ticket marked `--user-facing` (set-only; `UF *` in
list output) cannot park at `pending_user_verification` without `--checklist <path>` recorded
(an existing `*-manual-tests.md`), and cannot reach `done`/`wont_fix` without that checklist
AND `--user-confirmed` quoting the user's marks. See rule file 410
(`docs/rules/410-checklists.md`). Skipped for a project with `checklists: false` (SIMP-L3-025). `ticket_read` prints `User-facing:` and `Checklist:` lines.

**Closure guard rule 3 (SIMP-D2-155):** `pending_user_verification`, `done` and `wont_fix`
are DENIED while any finding on the ticket is `open`; the denial lists them and names the
exits per finding: `--resolve-finding N --as fixed`, `--resolve-finding N --as accepted_limit
--finding-note "<the limit, as the user will be told>"`, or `--promote-finding N` (an entirely
new bug: its own ticket). `--as wont_fix` also needs `--finding-note`; `--as open` reopens.
Rules 1 and 2 still apply afterwards. Accepted limits are known limits the user is told about —
`simplex checklist new` copies them into the scaffold's Known limits section.

**Closure guard rule 4 (SIMP-D1-208):** a ticket with a fast mark (`--fast <sha>`: built in
fast mode, never checked) is DENIED `done` and size S; `wont_fix` and parking stay allowed. The
mark is cleared with `--fast none` after the hardening, or at the start of a rebuild (Fast mode,
under Delegated Work). An unfinished fast child's mark passes to an unmarked parent on merge (refused
into an S one); `--undo` clears a mark the parent took that way.

**Findings, groups, merge (SIMP-D2-155):** a finding (`F1`, `F2`, … per ticket; states `open`,
`fixed`, `accepted_limit`, `wont_fix`, `moved`) is recorded on the ticket being worked;
`ticket_read` prints a Findings section. A finding is refused on a `done`/`wont_fix`/`merged`
ticket (reopen it first, or it is a new ticket) and warned about on a parked one.
`--subject <slug>` groups related tickets; `--epic <ID>` ties a ticket to the ticket in the same
DB that is its epic (one level deep). Preview every merge first with `ticket_merge.py CHILD --into PARENT --dry-run`, then run it
without `--dry-run`. `ticket_merge.py CHILD --into PARENT` turns the child's
title, description and notes digest into one finding on the parent (state from the child's
status: open/in_progress/blocked → `open`, pending_user_verification/done → `fixed`, wont_fix →
`wont_fix`), moves the child's findings over, and leaves the child `merged` with
`ticket_read CHILD` leading `MERGED into PARENT (finding F<n>)`. Merging is not a way round the
guard: the parent inherits what the child still owed the user (an unconfirmed user-reported
child → the parent needs `--user-confirmed`; an unfinished user-facing child → the parent
becomes user-facing), unfinished work cannot be folded into a `done`/`wont_fix` parent, and an
open child raises the parent's priority to its own. `merged` is set only by the merge tool —
`--status` can neither set nor undo it; `--undo` can.

**Duplicate warning and note ordering (SIMP-D2-071):** `ticket_create.py` prints a `WARN`
listing near-duplicate titles already in the routed DB (any status, difflib/Jaccard ≥ 0.6)
before creating — advisory only, creation proceeds; check the listed IDs before minting a
twin. `ticket_update.py` runs finding steps first (each stays recorded), then field updates
(status/priority/type/title/description), then `--note` — a closure-guard denial leaves the
ticket's fields and notes untouched.
