# 210 Ticket commands

Rule file 210 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## Where tickets live

- Each project's in `<project_path>/database/tickets.db`; the brain's own in simplex_mind's
  `database/tickets.db`, prefix `SIMP`, used on `master` or `develop` with no active project.
- Ids are `PREFIX-<MACHINE>-NNN` (`SIMP-L1-042`). MACHINE is `machine:` in projects.yaml, so machines
  never collide. `NNN` has at least 3 digits and keeps counting past 999.
- A new ticket goes to the active project's database; `--target <name>` picks another. `--project` is a
  label only. Read and update find the database from the id's prefix.

## Create

```bash
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type <bug|feature|task|improvement|documentation|consideration> --title "Short summary" \
    --project <name> --priority <low|medium|high|critical> --description "Full details" \
    --origin <user_report|agent_found|checklist_review|automated>      # required for --type bug
python3 src/utils/agent_skills/tickets/ticket_create.py --type task --title "..." --target other-project
# an entirely new bug found while working another ticket; prints the new-bug test, inherits its subject and epic
python3 src/utils/agent_skills/tickets/ticket_create.py --type bug --origin agent_found --split-from PROJ-L1-001 --title "..."
# a group: subject slug and epic ticket (same database)
python3 src/utils/agent_skills/tickets/ticket_create.py --type bug --origin agent_found --title "..." --subject mob-combat --epic PROJ-L1-009
# a consideration: seen on placeholder content; --subject (the placeholder) is required, --origin is not
python3 src/utils/agent_skills/tickets/ticket_create.py --type consideration --origin agent_found --subject placeholder-mobs --title "..."
```

## Read and list

```bash
python3 src/utils/agent_skills/tickets/ticket_read.py --id PROJ-L1-001
python3 src/utils/agent_skills/tickets/ticket_list.py --status open
python3 src/utils/agent_skills/tickets/ticket_list.py --all
python3 src/utils/agent_skills/tickets/ticket_list.py --target other-project
python3 src/utils/agent_skills/tickets/ticket_list.py --all-projects            # only with no project active
python3 src/utils/agent_skills/tickets/ticket_list.py --query "campfire"        # duplicate check: title and description, every status, no cap
python3 src/utils/agent_skills/tickets/ticket_list.py --all --limit 0           # the full list; the default 50 prints a truncation banner
python3 src/utils/agent_skills/tickets/ticket_list.py --next 10                 # the 10 open bugs to work next (0 = all)
python3 src/utils/agent_skills/tickets/ticket_list.py --subject mob-combat      # one group ("none" = ungrouped); --epic <ID> likewise
python3 src/utils/agent_skills/tickets/ticket_list.py --type bug --group-by subject   # or --group-by epic: counts per group, then rows
python3 src/utils/agent_skills/tickets/ticket_list.py --epics                   # one row per epic, its tickets by status, open findings
```

- Lists are tables; `--json` adds the machine-readable block. Order: critical, high, medium, low,
  oldest first within each.
- The `Find` column is open/total findings. Merged tickets are hidden from `--all` (a `+N merged` line
  says so); `--include-merged`, `--status merged` and `--query` show them.

## Update

```bash
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --status <open|in_progress|blocked|pending_user_verification|done|wont_fix>
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --priority high --note "Context note"
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --subject mob-combat --epic PROJ-L1-009   # "" or none clears either
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --size M --note "Size M: one coherent change"   # S|M|L, Careful only; none clears
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --fast 5cf7407   # fast mark (rule 220, guard rule 4); none clears
# re-type: adds the note "Re-typed <old> -> <new>"; a user-reported bug leaves bug only with --user-confirmed; refused on a merged ticket
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --type consideration --subject placeholder-mobs
```

## Findings and merge

```bash
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --finding "Chase also stalls on slopes" --found-by reviewer   # repeatable
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --resolve-finding 1 --as fixed
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --resolve-finding 2 --as accepted_limit --finding-note "Slopes over 40 degrees still stall"
python3 src/utils/agent_skills/tickets/ticket_update.py --id PROJ-L1-001 --promote-finding 3   # an entirely new bug after all: its own ticket
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --into PROJ-L1-009 --dry-run
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --into PROJ-L1-009 --reason "..."
python3 src/utils/agent_skills/tickets/ticket_merge.py PROJ-L1-014 --undo       # its own ticket again
```

What the finding states and the merge mean, and when the guard refuses: rule 220.
