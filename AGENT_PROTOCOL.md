# Agent Protocol — Ticketing, Memory, Conversation History & Git

The simplex_mind brain repo provides persistent memory, issue tracking, conversation history,
and structured git commit behaviour across all projects.

---

## 1. Prerequisites

- Python 3.10+ (macOS: Apple's `/usr/bin/python3` is 3.9 — `brew install python@3.12`)
- Git
- simplex_mind cloned as a sibling repo (e.g. `~/projects/simplex_mind/`)
- Tools live in `src/utils/agent_skills/` (memory, tickets, conversation,
  doctor, backup, git); the installable `simplex` CLI lives in `src/simplex_cli/`

**Which Python:** commands below are written `python3 src/...`. On macOS/Linux run them as
`venv/bin/python src/...` inside agent shells (the venv is not activated there, and system
`python3` lacks the requirements); on Windows as `venv/Scripts/python.exe src/...`. See
[SETUP.md](SETUP.md#which-python-runs-the-tools).

---

## 2. Install dependencies

On every OS (in Git Bash on Windows), `scripts/bootstrap.sh --machine L1` does sections 2–3 in one
idempotent run (venv, requirements, `simplex` CLI, `projects.yaml`, databases, cron or Task Scheduler,
onboarding marker) — see
[SETUP.md#initialize-macos-linux-windows](SETUP.md#initialize-macos-linux-windows). Install into the
`venv/` only: pip without a venv fails on Homebrew Python and Debian 12+/Ubuntu 23.04+
(PEP 668 `externally-managed-environment`). The commands below assume the venv is active.

```bash
pip install -r requirements.txt
# Includes fastembed — semantic memory search runs fully locally, no API key.
pip install -e .
# Installs the `simplex` CLI into the venv — a unified front for every tool below:
# simplex doctor / status / digest / init / backup / distill
# simplex ticket create|list|read|update|merge
# simplex memory write|search|read|sync|explain|miss|retire|restore|sweep|split|tree|battery|eval
# simplex history ingest|search|stats|purge
# simplex checklist new|marks|complete|audit
# simplex project add <name> --path <dir> --prefix <PFX> [--ref-file <file>] (registers a project with no brain branch and creates its ref file, simplex-systems.md and ticket database in its own folder) / project db setup|pull|status (a commit_db project's databases in its own git repo)
# simplex project use <name> | --clear (writes the local active_project setting and generates the project's agents, skills and MCP servers from its manifest, beside other generated projects, refusing a project whose old brain branch carries more than its systems.md section; --clear clears the setting only, and it or use <other> is all leaving a project needs) / project clean <name> | --all [--user-confirmed "<the user's words>"] (removes generated files, only right before a git checkout of a brain branch and on the user's word; refused while a session of that project was active in the last 24 hours unless --user-confirmed) / project list
# back to branch mode: simplex project use --clear, then on the user's word simplex project clean --all, then git checkout <branch>; a Claude Code session uses only its own project's generated agents and skills, a branch-mode session none
# simplex bench (sandboxed subagent benchmark — SPENDS MONEY unless --dry-run/--self-test/--list-tasks)
# simplex agents (the subagent launches the Claude Code agent guard logged: type, ticket, model/effort, launched or refused)
# simplex cost (tokens counted once per API response: per session, per agent with --session, per ticket with --ticket)
# simplex review-package (the diff for a review as a file in <repo>/.work/<TICKET-ID>/)
# simplex ci | ci status | ci report (local CI: tests HEAD in a fresh clone and posts a GitHub commit status local-ci/<os>; the GitHub workflow runs by hand only)
# simplex office up|down|status (a local page showing what the running Claude Code subagents are doing)
# simplex hooks timing (how long each hook took, from hooks.db)
# Output is forced to UTF-8, so piping it in Git Bash is safe (SIMP-D2-104).
# The script paths in this document remain canonical and always work without the
# install — hooks and cron call them directly.
# Optional — OpenAI embeddings fallback instead of the local model:
# pip install openai
```

---

## 3. One-time init

```bash
python3 src/utils/agent_skills/init.py
```

Creates:
- `database/memory/MEMORY.md` — curated persistent memory file
- `database/memory/logs/` — daily log directory
- `database/memory.db` — SQLite: simplex_mind's own memory store (facts, insights, daily logs). Each project's store is `<project>/database/memory.db`, and the user's working rules live in `database/memory/you.db` (SIMP-D1-180)
- `database/tickets.db` — SQLite: simplex_mind's own (fallback) issue tracker
- `database/conversation_history.db` — SQLite: conversation transcripts + token usage
- `database/config.json` — local onboarding/config state (**never committed**; written
  when init flags are passed)
- `logs/` and `.tmp/` — runtime directories

After setup is complete, mark onboarding done (the session-start check depends on it):
```bash
python3 src/utils/agent_skills/init.py --mark-onboarded
```
A missing/unmarked config.json routes agents into onboarding — deliberately, that is how
fresh clones are detected. Two states look similar but differ: **fresh clone** (no
projects.yaml, no databases → run full onboarding per SETUP.md) vs **lost config**
(databases exist but config.json is gone, e.g. after pulling the untracking migration →
just re-run `--mark-onboarded`, never re-onboard). `doctor.py` classifies this automatically.

Ticket IDs are machine-scoped: `PREFIX-<MACHINE>-NNN` (e.g. `SIMP-L1-042`), where MACHINE comes from the top-level `machine:` key in projects.yaml — each machine mints in its own namespace so IDs never collide across computers.

Per-project ticket databases (`<project_path>/database/tickets.db`) are created automatically
on first use, routed via `projects.yaml`.

Only when simplex_mind is a brand-new folder that is not yet a git repo, create the first
commit (a clone needs nothing here):
```bash
python3 src/utils/agent_skills/git_commit.py init
```

---

## 4. Protocol — Rules Claude or Codex must follow

### 4.0 Moments that change the answer (always on — SIMP-D2-130)

A labelled audit of 691 real prompts showed the user almost never words a correction (82) or a
bug report (70) the same way twice — no keyword list catches them, so you recognise them yourself.

- **The user corrects you or pushes back.** Your last answer most likely solved a neighbour of
  what they asked. Re-read their original request beside the correction, say in one line what
  you misread, then answer the request they actually made.
- **The user reports a bug.** Their symptom, in their scenario, is the acceptance test. Split it
  into claims you can check one at a time, upstream first. If the cause is somewhere other than
  what they named, tell them before implementing the reframe; the bug closes on their word.

**Before you send** any substantive answer:
1. Point to the sentence of the request it answers — your first sentence answers that.
2. Label load-bearing claims by provenance — verified here (ran it, read it), inferred, or
   assumed — and say what would show an assumption wrong.
3. Effort went where being wrong is costly and silent, not where the volume was.
4. Name the attack you actually ran on your conclusion (a counterexample, a flipped assumption).
5. The risk stays in: what breaks first if you are wrong, and the cheapest check.

### 4.1 Ticket Protocol

**Hard rule: Create a ticket before starting any work that edits files.**
No exceptions. Talk mode (section 5) is the only exemption: it edits nothing.

**Routing:** Each registered project has its own ticket database at
`<project_path>/database/tickets.db`. Commands auto-target the active project (the session's
`active_project` setting, else the current simplex_mind git branch); use `--target <name>` to override. Ticket ID prefix is
auto-inferred for read/update operations (e.g. PROJ-L1-122 → my-project). On `master` or `develop`
(no active project), tickets fall through to simplex_mind's own `database/tickets.db` under prefix `SIMP`.

**Commands:**
```bash
# Create (targets active project by default)
# --project is metadata only; --target picks the database
# --origin is REQUIRED for --type bug
# --user-facing: the change alters what the user runs/reads/sees: closes only on a checklist + their marks (SIMP-D2-080)
python3 src/utils/agent_skills/tickets/ticket_create.py \
    --type <bug|feature|task|improvement|documentation|consideration> \
    --title "Short summary" \
    --project <name> \
    --priority <low|medium|high|critical> \
    --description "Full details" \
    --origin <user_report|agent_found|checklist_review|automated> \
    --user-facing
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
List output is table-only; add `--json` for the machine-readable block. Every listing is ordered critical → high → medium → low, oldest first within a priority; take bugs in that order (`--next N`). The `Find` column is open/total findings; merged tickets are hidden from `--all` (a `+N merged` line says so; `--include-merged`, `--status merged` and `--query` show them).
```bash
# Update (auto-infers project from ticket ID prefix)
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --status <open|in_progress|blocked|pending_user_verification|done|wont_fix>
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --priority high --note "Context note"
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --checklist testing/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification
# Re-type (appends the note "Re-typed <old> -> <new>"). A user-reported bug leaves `bug` only
# with --user-confirmed "<the user's words>"; refused on a merged ticket
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --type consideration --subject placeholder-mobs
python3 src/utils/agent_skills/tickets/ticket_update.py \
    --id PROJ-L1-001 --subject mob-combat --epic PROJ-L1-009      # "" or none clears either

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

**Closure guard (SIMP-D2-063):** `done`/`wont_fix` on a user-reported bug
(`origin=user_report`, or any pre-migration NULL-origin bug) is DENIED unless
`--user-confirmed "<the user's verbatim confirmation>"` is passed — only pass words the
user actually said; the quote is stored on the ticket as an audit string. Until the user
confirms, park the fix with `--status pending_user_verification` (surfaced in the session
digest as AWAITING YOUR CONFIRMATION — capped at 50 rows; a longer queue ends with
`…and N more — run simplex ticket list --status pending_user_verification --limit 0`, SIMP-D2-135). The user is the only oracle for "the symptom is
gone" — mechanism verification in a fixture does not close a user-reported bug.

**Closure guard rule 2 (SIMP-D2-080):** a `--user-facing` ticket (set-only flag) cannot park at
`pending_user_verification` without `--checklist <path>` recorded (an existing
`*-manual-tests.md`), and cannot reach `done`/`wont_fix` without that checklist AND
`--user-confirmed` quoting the user's marks. Scaffold the checklist with `checklist_new.py
--feature <slug> --ticket <ID> --covers <paths>` (records the path), close the round with
`checklist_complete.py <path> --result "…" --tickets <IDs>` after the user's `_reviewed.md` copy
comes back (the annotations first: what the user found about this change is a finding on its ticket, `--finding "..." --found-by user`, an entirely new bug its own ticket; then the summary, then the move into `completed/`). Rule 2 is Careful mode: a Quick ticket is not marked `--user-facing` and closes on the user's word in chat, and the rule is skipped for a project with `checklists: false` in projects.yaml (SIMP-L3-025). Authoring rules: the Checklist Authoring Protocol, `.claude/skills/checklist-authoring/SKILL.md` (CLAUDE.md and AGENTS.md point to it).
**Declined before anything ships (SIMP-D2-136, user decision 2026-09-27).** The closure guard
has no exception. Scaffold a one-box decline checklist with
`simplex checklist new --feature <slug>-declined --ticket <ID>`: it states what was proposed
and the user's words, and has one box
`- [ ] D1. I declined <ID>; nothing was built and nothing should be.` with a blank for their
reason. Park at `pending_user_verification`; when the ticked copy comes back,
`simplex checklist complete`, then close `--status wont_fix --user-confirmed "<their mark>"`.

**Closure guard rule 3 (SIMP-D2-155):** `pending_user_verification`, `done` and `wont_fix`
are DENIED while any finding on the ticket is `open`; the denial lists them and names the
exits per finding: `--resolve-finding N --as fixed`, `--resolve-finding N --as accepted_limit
--finding-note "<the limit, as the user will be told>"`, or `--promote-finding N` (an entirely
new bug: its own ticket). `--as wont_fix` also needs `--finding-note`; `--as open` reopens.
Rules 1 and 2 still apply afterwards. `checklist_new.py` copies accepted limits into the
scaffold's Known limits section.

**Findings, groups, merge (SIMP-D2-155):** a finding (`F1`, `F2`, … per ticket; states `open`,
`fixed`, `accepted_limit`, `wont_fix`, `moved`) is recorded on the ticket being worked and
printed by `ticket_read`; it is refused on a `done`/`wont_fix`/`merged` ticket and warned
about on a parked one. `--subject <slug>` groups related tickets; `--epic <ID>` ties a ticket
to its epic in the same DB (one level deep). `ticket_merge.py CHILD --into PARENT` turns the
child into one finding on the parent (open, `fixed` or `wont_fix` by the child's status),
moves the child's findings over and leaves the child `merged`. The parent inherits what the
child still owed the user (rules 1 and 2), and unfinished work cannot be folded into a
`done`/`wont_fix` parent. Full text: AGENTS.md, Ticket Protocol.

**Duplicate warning and note ordering (SIMP-D2-071):** `ticket_create.py` prints a `WARN`
listing near-duplicate titles already in the routed DB (any status, difflib/Jaccard ≥ 0.6)
before creating — advisory only, creation proceeds; check the listed IDs before minting a
twin. `ticket_update.py` runs finding steps first (each stays recorded), then field updates (status/priority/type/title/description), then `--note`: a closure-guard denial leaves the ticket's fields and notes untouched.

**A finding made while resolving a ticket is NOT a new ticket (SIMP-D2-155, user decision
2026-10-07).** It is recorded on the ticket being worked (`ticket_update.py --id <ID>
--finding "..." --found-by <role>`), and that ticket closes the way its kind closes (closure
guard rules 1 to 3). An entirely new bug gets its own ticket (`ticket_create.py --split-from
<ID>`, or `--promote-finding N`): recorded, not worked right away. A ticket that turns out to
be part of another's work is folded back with `ticket_merge.py CHILD --into PARENT`.

**The relevance test comes first (SIMP-D2-157, user decision 2026-10-09).** A project's ref
file says what in it is placeholder content — stand-in models, test scenes, temporary assets.
Before anything an agent finds is recorded, it is sorted:
- **A bug** — a user of the final product would meet it whatever replaces the placeholder →
  the new-bug test (CLAUDE.md / AGENTS.md, "When to create tickets") decides finding or ticket.
- **Placeholder-only** — it exists only because of the placeholder itself, or of a rig built
  for the test → one line in the report. No ticket, no finding, no fix.
- **A consideration** — seen on a placeholder, but may still apply once real content replaces
  it → `ticket_create.py --type consideration --origin agent_found --subject
  placeholder-<what>`. It is recorded and NOT worked until that placeholder is replaced;
  `ticket_list.py --type consideration --subject placeholder-<what>` is the list to revisit
  then. The origin is given so that a consideration later re-typed to a bug is not taken
  for one the user reported.

"Found in the test scene" is not the test; whether the problem depends on the placeholder is.
What the user reports is never sorted away: their symptom is a bug until they say otherwise.
A project whose ref file names no placeholder content skips this test. (In eleven days one
project collected 76 agent-found bugs against 1 user-reported, about half tied to test
content.)

**Also create a ticket immediately (without being asked) for:**
1. An entirely new bug (the new-bug test in CLAUDE.md / AGENTS.md): recorded, not worked now. What is part of the ticket being worked is a finding on it (`ticket_update.py --finding`), not a ticket.
2. Feature or improvement mentioned in passing.
3. Topic shifted before resolution — log what was left unresolved.
4. Deferred work — user says "let's do X first" while discussing Y.
5. Anything unexpected that is neither placeholder-only nor part of the ticket being worked: odd behaviour, suspicious code, missing file.
6. Memory writes — any time MEMORY.md or the DB is updated as part of a task.
7. Task incomplete — work stopped before finishing.

**Session triggers:**
- **Start**: greet the user from the session digest's Latest tickets section; run `ticket_list.py --status open --limit 0` only when the digest is missing or the user asks for the list.
- When the user asks about tickets without naming a project, ask which project — do not guess.
- `--all-projects` only on master/develop; with a project active every ticket query scopes to it.
- **During work**: record findings on the ticket being worked and ticket entirely new bugs as they surface; do not batch at the end.
- **End**: summarise tickets created and findings recorded this session by ID and title.

Work handed to subagents follows the delegated-work protocol in CLAUDE.md ("Delegated Work"); it is Claude Code's, and an agent without subagents skips it.

---

### 4.2 Memory Protocol

**Session start runs no memory command.** The digest (Session Start Protocol, step 1) carries
the newest decisions; search with `hybrid_search.py` when a request may depend on a recorded
decision (the note below). `memory_read.py --format markdown` is a manual dump of MEMORY.md,
the whole systems.md and the daily logs of today and yesterday, every scope; it prints no
memory.db entry without `--include-db`. To check that a write landed, use
`memory_read.py --id <ID>` or a search, never a grep of the dump (SIMP-D1-105).

**Write a memory entry:**
```bash
python3 src/utils/agent_skills/memory/memory_write.py \
    --content "..." \
    --type <fact|preference|event|insight|task|relationship|decision> \
    --importance <1-10>
```
(`--type note` is accepted but is daily-log-only — never persisted to memory.db.)

Every memory has a scope (SIMP-D1-180): a write takes the session's scope, the active project,
else `simplex_mind`. Pass `--scope you` for a rule about how the user works (true everywhere) and
`--scope simplex_mind` for brain development; `--scope global` is refused. Each scope has its own
SQLite store (a project's `<project>/database/memory.db`, `database/memory.db`, `database/memory/you.db`);
until `simplex memory split --apply` has run on a computer, everything stays in the one combined file
`database/memory/memory.db`. Ids are text, `<PREFIX>-M-<MACHINE>-NNN` (`SIMP-M-D1-217`); an old
number (`217`) still resolves on the computer that wrote it.

**Supersede, retire, restore (SIMP-D2-093/103):** `--supersedes <ID>` replaces an earlier entry
and closes it in the same transaction (`is_active = 0`, `superseded_by` link; with no `--scope`
the new entry takes the old one's scope, with `--scope` the link points across); `simplex memory retire <ID> --reason "..."` closes an entry that
stopped being true; `simplex memory restore <ID> --reason "..."` reverses either. Nothing is
deleted — `memory_read.py --id <ID>` shows the chain. `--authored <DATE>` dates a fact by when
it was decided. **Near-duplicate guard (SIMP-D2-094):** a plain write whose content is ≥ 0.85
covered by an existing visible entry is refused and the message names the exits
(`--supersedes <ID>`, `--supersedes <ID> --scope you`, `--allow-duplicate`); 0.6–0.85 warns.
**Weekly retire sweep (SIMP-D2-102):** `memory_sweep.py` queues retire candidates from
deterministic rules; the session renders them as the MANDATORY proposal table (CLAUDE.md /
AGENTS.md Memory Protocol) and only `--approve` retires.

**Search memory:**
```bash
python3 src/utils/agent_skills/memory/hybrid_search.py --query "..."
python3 src/utils/agent_skills/memory/memory_read.py --id SIMP-M-D1-217     # one entry with its supersede chain
```

> Claude Code additionally recalls memory automatically: the `memory/memory_recall.py`
> `UserPromptSubmit` hook (SIMP-D2-072) injects up to four matching entries per prompt with a
> `[memory-recall: <id> topic]` marker (for example `[memory-recall: SIMP-M-D1-530 memory tree]`). Agents without hooks must search explicitly.

When a project is active, `memory_write.py` auto-appends a `project:<name>` tag to the
database row (not the daily log). The `protocol_gate.py` UserPromptSubmit hook uses these
tags to scope its 5-resolved-tickets memory-cadence demand per project — a memory write
about another project no longer suppresses the active project's cadence.

**Direct MEMORY.md edits** (for curated, human-readable notes):
- Use Read + Edit tools on `database/memory/MEMORY.md`.
- Keep it under ~200 lines; content beyond that is truncated from context.
- Organise by topic, not chronologically. Remove outdated entries promptly.
- Save stable, confirmed patterns — not session-specific state.

---

### 4.3 Git Commit Rules

**Commands:**
```bash
python3 src/utils/agent_skills/git_commit.py status   # see what's changed
python3 src/utils/agent_skills/git_commit.py diff     # review before committing
python3 src/utils/agent_skills/git_commit.py commit -m "message"
python3 src/utils/agent_skills/git_commit.py commit -m "message" --paths path/to/file.py
python3 src/utils/agent_skills/git_commit.py merge-master   # develop -> master, strips develop-only testing/, needs local CI (simplex ci) green on macOS, Linux and Windows for develop's commit (--skip-ci-check overrides), runs pytest first (--skip-tests to skip)
```

By default `commit` stages all framework source directories and root config files (`testing/` only on develop).
Use `--paths` to stage specific files only.

**Commit automatically after:**
- Running `init.py` for the first time in a non-git folder → use `git_commit.py init` (a clone needs no init commit)
- Writing or updating any source file
- Modifying documentation, config, or instruction files at the project root

**Never commit after:**
- Benchmark or test runs — generated output is gitignored by design
- Edits to `database/memory/logs/` or `database/*.db` — local session state only

---

### 4.4 Response Summary Block

End **every** reply to the user with this footer, also when nothing was changed (the layout is
the user's, SIMP-D2-206):

```
---
current mode: quick (default) - I build it now, you try it, your word closes it.
  instruction:
    to change mode: start your message with one of these words and its colon, like  careful: fix the login
      careful: your task is reviewed with a checklist (old simplex_mind workflow)
      debug: claude finds the cause and shows you before changing anything
      talk: answer only, no changes
status:
  branch: on develop / created feature/PREFIX-<MACHINE>-NNN
  commit: <message> / no commit - <reason>
  ticket: created <ID> / updated <ID> / no ticket - <reason>
  db: wrote memory <ID> / updated ticket db / no db write - <reason>
  checklist: <path> awaiting your marks
  notes: <warnings, deferred items>
```

When the turn wrote nothing anywhere, the whole status block is the single line
`status: nothing changed`. Otherwise `branch`, `commit`, `ticket` and `db` always appear, each in
its "no ... - <reason>" form when that part did nothing. A turn that contained a user
decision, correction, or preference, or a new/changed system, MUST cite the memory id written.
`checklist` appears only when a checklist was written or is pending this turn; `notes` only for
something actionable or surprising. The full rules: CLAUDE.md / AGENTS.md, Response Summary.

---

## 5. Modes

Every task runs in one of four modes (SIMP-D2-206). Quick is the default. The user changes the
mode by starting a message with a mode word and a colon (`careful: fix X`), or the word alone on
the first line; a typed mode stays on until another mode word or the end of the session. The
ticket type is inferred from the request; no prefix is typed.

| You type | Mode | Ticket | What it means |
|----------|------|--------|---------------|
| (nothing) | quick | yes | The agent builds it now, the user tries it, their word in chat closes it |
| `careful:` | careful | yes, with a size S/M/L | Built with a review and, when the user would see the change, a checklist; their marks close it |
| `debug:` | debug | yes, a bug | The agent finds the cause and shows it before changing anything |
| `talk:` | talk | none | Answer only: no edit, no ticket, no commit |

The agent raises Quick to Careful on its own for four kinds of work only: a database schema or
migration change, a change to a hook or a guard, anything merged to `master`, and anything that
deletes data or files that are not its own scratch. Full text: CLAUDE.md / AGENTS.md, Modes.

---

## 6. Schema Reference

**Ticket fields:** `id` (`PREFIX-<MACHINE>-NNN`), `ticket_type` (CLI flag: `--type`), `status`, `priority`, `title`, `description`, `project`, `how_discovered`, `notes`, `origin` (set-only; required for bugs), `split_from`, `user_facing` (set-only), `checklist`, `subject` (group slug; required on a consideration), `epic` (a ticket in the same DB), `merged_into` (set with status `merged`), `size` (`S`/`M`/`L`, Careful mode), `fast_base` (the fast mark; fast mode is being retired, SIMP-D2-208), `created_at`, `updated_at`, `resolved_at`

**Ticket types:** `bug` · `feature` · `task` · `improvement` · `documentation` · `consideration` (needs a `subject`; not worked until its placeholder is replaced — SIMP-D2-157)

**Ticket statuses:** `open` · `in_progress` · `blocked` · `pending_user_verification` (non-terminal — awaiting the user's confirmation or checklist marks) · `done` · `wont_fix` · `merged` (set only by `ticket_merge.py`; `--status` can neither set nor undo it, `--undo` can)

**Finding states:** `open` · `fixed` · `accepted_limit` (a known limit the user is told about) · `wont_fix` · `moved` (promoted to its own ticket, or un-merged)

**Ticket origins:** `user_report` · `agent_found` · `checklist_review` · `automated`

**Ticket priorities:** `low` · `medium` · `high` · `critical`

**Memory types:** `fact` · `preference` · `event` · `insight` · `task` · `relationship` · `decision` (`note` is accepted by memory_write.py but is daily-log-only — never persisted to memory.db)

**Memory importance:** 1–10 (default 5). Higher = surfaced more prominently in search.

---

### 4.5 Conversation History Protocol

Conversation transcripts are ingested automatically from Claude Code JSONL files via two
mechanisms: a Stop hook in `.claude/settings.json` (runs after every Claude Code response,
~0 lag) and an optional cron job every 5 minutes (safety net for crashes or missed hooks).
The scheduled job ingests Claude Code transcripts only (`~/.claude/projects/*/`); sessions run
in other agents are not captured, so decisions made there must go to memory.db/tickets explicitly.

**Search past conversations:**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action search --query "..."            # add --kind tool_use to find commands/paths, --kind tool_result for outputs
```
Tool calls and results are stored as compact rows (SIMP-D2-073), so "what command ran" and
"what did it return" are answerable from history, not only what was said.

**List recent sessions:**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action list-sessions --limit 10
```

**Read a session without reading all of it (SIMP-D2-043):**
```bash
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID>                    # header + keywords + summary + outline of user prompts
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID> --query "..."      # only the windows around matching messages (--context N)
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action get-session --session-id <UUID> --around <uuid-prefix>   # one window; --full prints everything (head+tail truncated)
python3 src/utils/agent_skills/conversation/conversation_read.py \
    --action list-sessions --query "campfire smoke"             # sessions ranked by stored keywords
```
The prose summary at the top of a session appears once it has been distilled (`memory/distiller.py`,
manual `simplex distill`: summary + memory candidates queued for the user's approval — never run it
unattended, it spends tokens). Sessions ingested before migration 4 get their header/keywords via
`conversation_ingest.py --rebuild-headers` once per machine.

**Manual ingest (if cron is not set up):**
```bash
python3 src/utils/agent_skills/conversation/conversation_ingest.py
```

Ingestion also captures per-response API token usage into the `message_usage` table
(input/output/cache counts — including tool-call-only responses), so token accounting
survives Claude Code's ~30-day transcript cleanup. Lifetime totals + per-month breakdown:
`conversation_read.py --action stats`.
Each API response is counted once: a response is written as several transcript records, and
the repeats stay stored, flagged, never deleted (SIMP-D1-079). Subagent transcripts are
ingested for their usage under the parent session; their messages are not stored. `simplex cost` shows tokens per session,
per agent and per ticket. On a machine updated from before this measure, run
`simplex history ingest --force` once so the figures of its on-disk transcripts are exact;
until its first ingest after the update `simplex cost` refuses and says so.
A forced ingest re-reads every transcript still on disk, so a session removed with
`simplex history purge` comes back unless its JSONL file was deleted first (PRIVACY.md).

**Delete stored transcripts** (retention/removal — see [PRIVACY.md](PRIVACY.md)):
```bash
python3 src/utils/agent_skills/conversation/conversation_purge.py \
    --older-than 90 --dry-run          # preview; selectors: --project/--older-than/--session/--all
# re-run with --yes to delete. Token usage (message_usage) is preserved by default;
# add --with-usage to remove it too. No stdin prompts — --yes is the confirmation.
```

---

### 4.6 Session Digest

Run at the start of every session for focused context (< 200 lines; the ref-file section is appended after the cap):

```bash
python3 src/utils/agent_skills/memory/session_digest.py
```

Outputs: a `## Latest tickets` section (the 5 most recently updated active tickets with a one-line
brief each, SIMP-D1-217), open ticket count (the uncapped total — SIMP-D2-058; open considerations are left out
and get their own `Considerations: N (placeholder-mobs 4 · placeholder-scene 2)` line when
there is one — SIMP-D2-157) + critical/high items, the `Open bugs by subject:` and `Open findings:` lines (SIMP-D2-155), in-progress
and AWAITING YOUR CONFIRMATION lists (capped at 50 rows; a longer queue ends with
`…and N more — run simplex ticket list --status pending_user_verification --limit 0`, SIMP-D2-135), the 5 newest decisions from the last 14 days (up to 800
chars each — SIMP-D2-071; dated by `authored_at`), active systems summary, last 5 git commits,
the `Pending checklists:` line, and — when non-empty — the distiller queue (`## Memory
Candidates`) and the retire sweep
(`## Memory Sweep`: last run, `PENDING RETIRE CANDIDATES: N`, cron failure). When a project
is active its ref file is injected verbatim under a `[ref-file: …]` marker; as a Claude Code hook the digest keeps within that program's 10,000-character limit on hook text, says `[ref-file: <path> — N lines, not injected: …]` when the ref file does not fit (read that file whole then) and ends with `(digest shortened to fit …)` when lists were cut (SIMP-D2-176; `simplex digest` prints all of it). Under the Branch line a `RESUME: <ID> (<title>), noted <UTC time>: <note>` line shows the newest ticket note starting `HAND-OVER:` on an open, in-progress, blocked or parked ticket, cut at 300 characters and left out after 7 days (SIMP-D1-079). Broken
subsystems render as `UNAVAILABLE — <reason> (run doctor.py)` — never as a healthy-looking zero. The digest also self-heals onboarding state: it prints
`CONFIG LOST: …` (config.json missing but databases exist → run `init.py --mark-onboarded`)
or `ONBOARDING INCOMPLETE: …` (fresh clone → follow SETUP.md) under `## Environment`.

---

### 4.7 Decision Logging

When a significant architectural or process decision is made, log it:

```bash
python3 src/utils/agent_skills/memory/memory_write.py \
    --content "Decided to use FTS5 for conversation search" \
    --type decision --importance 7 --ticket PROJ-L1-087
```

Decisions appear in the session digest and in MEMORY.md (via memory_sync.py).

---

### 4.8 Memory Sync

Regenerate MEMORY.md from the database:

```bash
python3 src/utils/agent_skills/memory/memory_sync.py          # regenerate
python3 src/utils/agent_skills/memory/memory_sync.py --dry-run # preview
```

Non-destructive: only a marker-delimited AUTO-SYNC block is rebuilt from memory.db — all
hand-curated content outside the block is preserved verbatim.

---

### 4.9 Systems Inventory

Maintain `database/memory/systems.md` — a registry of significant features and systems.
Update when creating, removing, or significantly changing a system.
Read by session_digest.py for the "Active Systems" summary.

---

### 4.10 Doctor — Health Validation

```bash
python3 src/utils/agent_skills/doctor.py            # full validation, exit 1 when degraded
python3 src/utils/agent_skills/doctor.py --status   # compact status page, always exit 0
python3 src/utils/agent_skills/doctor.py --json     # machine-readable results
```

Thirty-five read-only checks (some print several lines: one per memory store), each reporting `[ OK ]/[WARN]/[FAIL]` plus a one-line remediation:
onboarding classification, projects.yaml validity (incl. each project's ref file existing), a second instruction file in a project,
every ticket DB, closure-guard schema (v7: origin, user_facing/checklist, findings/groups/merged, the consideration type, size, fast_base), the memory stores (each one's schema and integrity, what `simplex memory split` left, an id active in two stores),
conversation DB + FTS, ingest discovery (the brain's own transcript directory resolves) and ingest freshness (no transcript message more than 15 minutes ahead of the DB; SIMP-D2-147), memory sweep state
(the weekly retire proposal, SIMP-D2-102), venv deps vs pins, hook
registration (digest, gate, memory-recall, ingest, ticket-gate, push-guard, pip-guard, rm-guard,
evidence-capture, verify-gate, agent-guard, doctor-stop), hook events (degraded-outcome scan of hooks.db), the tab's project record, Claude Code version (WARN when the installed CLI is newer than the last compatibility audit; SIMP-D2-148), the `gh` login `simplex ci` reports through, db integrity
(FK + integrity_check over all local DBs incl. hooks.db), git identity, branch→project
mapping, the project layer (the active project setting, brain branches that track config.json, the generation record, the project's manifest, the brain's Python, the relay's registration, generated paths ignored by git, the changeover state, machine-level content outside any manifest), the statusline copy, the memory tree, project repos with unpushed commits, a `commit_db` project's git wiring, and master free of the develop-only `testing/` tree. `classify_onboarding()` (the
fresh-clone vs lost-config distinction from §3) is exported for reuse — session_digest.py
imports it. Run doctor after any pull that changes brain state, and whenever a digest
line or a `[protocol-gate degraded: …]` marker tells you to.

---

### 4.11 Backup

```bash
python3 src/utils/agent_skills/backup_db.py         # or: simplex backup
```

Copies every memory store (the combined memory.db, or simplex_mind's, each project's and `you.db`), every ticket DB (brain + per-project), and conversation_history.db to
`database/backups/<YYYYMMDD-HHMMSSZ>/` using SQLite's online backup API — consistent even
while hooks hold the DBs open. Gitignored; no scheduling. Take one before any purge —
purge is irreversible without it.
