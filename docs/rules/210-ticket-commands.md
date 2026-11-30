# 210 Ticket commands

Rule file 210 of the index in CLAUDE.md. Read it whole before the work it covers.

**Location:** Per-project: `<project_path>/database/tickets.db`
Ticket IDs are machine-scoped: `PREFIX-<MACHINE>-NNN` (e.g. `SIMP-L1-042`), where MACHINE comes from the top-level `machine:` key in projects.yaml — each machine mints in its own namespace so IDs never collide across computers. `NNN` is zero-padded to a 3-digit minimum and keeps counting past 999 (no cap).
Tickets auto-target the active project. Use `--target <name>` to override.
Ticket ID prefix is auto-inferred for read/update operations (e.g. PROJ-L1-122 → my-project).
On `master` or `develop` (no active project), tickets fall through to simplex_mind's own `database/tickets.db` under prefix `SIMP` — that DB is the brain's, all others live in their project's directory.

**Commands:**
```bash
# Create (targets active project by default)
# --project is metadata only; --target picks the database
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type <bug|feature|task|improvement|documentation|consideration> \
    --title "Short summary" \
    --project <name> \
    --priority <low|medium|high|critical> \
    --description "Full details" \
    --origin <user_report|agent_found|checklist_review|automated>  # REQUIRED for --type bug
# Create targeting a specific project
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type task --title "..." --target other-project
# An ENTIRELY NEW bug found while working another ticket: record the ticket being worked
# (prints the new-bug test; inherits that ticket's subject and epic)
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type bug --origin agent_found --split-from PROJ-L1-001 --title "..."
# Group related tickets: a subject slug, and the ticket that is their epic (same DB)
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type bug --origin agent_found --title "..." --subject mob-combat --epic PROJ-L1-009
# A consideration (SIMP-D2-157): seen on placeholder content, may still apply once real content
# replaces it. --subject (the placeholder) is REQUIRED, --origin is not; recorded, not worked until then
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type consideration --origin agent_found --subject placeholder-mobs --title "..."

# Read / list
python3 src/utils/agent_skills/tickets/ticket_read.py --id PROJ-L1-001
python3 src/utils/agent_skills/tickets/ticket_list.py --status open
python3 src/utils/agent_skills/tickets/ticket_list.py --all
python3 src/utils/agent_skills/tickets/ticket_list.py --target other-project
python3 src/utils/agent_skills/tickets/ticket_list.py --all-projects
python3 src/utils/agent_skills/tickets/ticket_list.py --query "campfire"  # duplicate check: LIKE over title+description, all statuses, no cap
python3 src/utils/agent_skills/tickets/ticket_list.py --all --limit 0     # full plain listing (default limit 50 prints a truncation banner)
python3 src/utils/agent_skills/tickets/ticket_list.py --next 10           # the 10 open bugs to work next (0 = all)
python3 src/utils/agent_skills/tickets/ticket_list.py --subject mob-combat   # one group ("none" = ungrouped); --epic <ID> likewise
python3 src/utils/agent_skills/tickets/ticket_list.py --type bug --group-by subject   # or --group-by epic: counts per group, then its rows
python3 src/utils/agent_skills/tickets/ticket_list.py --epics             # one row per epic: tickets tied to it by status, open findings
```
List output is table-only; add `--json` for the machine-readable block. Every listing is
ordered critical → high → medium → low, oldest first within a priority. The `Find` column is
open/total findings; merged tickets are hidden from `--all` (a `+N merged` line says so;
`--include-merged`, `--status merged` and `--query` show them).
```bash
# Update (auto-infers project from ticket ID prefix)
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --status <open|in_progress|blocked|pending_user_verification|done|wont_fix>
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --priority high --note "Context note"
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --subject mob-combat --epic PROJ-L1-009      # "" or none clears either
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --size M --note "Size M: one coherent change"   # S|M|L, delegated-work track; none clears (SIMP-D1-200)
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --fast 5cf7407   # fast mark: built fast, unchecked since that commit; none clears (SIMP-D1-208, rule 4)
# Re-type (appends the note "Re-typed <old> -> <new>"). A user-reported bug leaves `bug` only
# with --user-confirmed "<the user's words>"; refused on a merged ticket
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --type consideration --subject placeholder-mobs

# Findings: what was found while working PROJ-L1-001 goes ON PROJ-L1-001 (repeat --finding)
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --finding "Chase also stalls on slopes" --found-by reviewer
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --resolve-finding 1 --as fixed               # several numbers share one --as
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --resolve-finding 2 --as accepted_limit --finding-note "Slopes over 40 degrees still stall"
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --promote-finding 3                          # entirely new bug after all: its own ticket

# Merge: a ticket that was part of another's work becomes ONE finding on it; nothing is deleted
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --into PROJ-L1-009 --dry-run
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --into PROJ-L1-009 --reason "..."
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --undo   # its own ticket again
```
