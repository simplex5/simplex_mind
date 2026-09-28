# SETUP.md — simplex_mind Onboarding

simplex_mind is the **brain repo** that sits alongside your project repos. It provides persistent memory, ticket tracking, conversation history, and a response summary protocol.

> **On native Windows?** Follow this flow together with [SETUP-WINDOWS.md](SETUP-WINDOWS.md): it substitutes the Linux-only steps (`python3`, venv paths, cron).

---

DO NOT PROCEED WITH INITIALIZING THE PROJECT WITHOUT DOING STEP 0 FIRST
READ THE EXISTING CLAUDE.md or AGENTS.md FILE BEFORE WELCOMING THE USER SO YOU KNOW THEIR PROJECT
DURING STEP 0 GUIDE THEM, BASED ON YOUR ANALYSIS OF THE EXISTING CLAUDE.md or AGENTS.md, ON HOW TO CHANGE THEIR CLAUDE.md or AGENTS.md

## Your Behavior

Do not assume the user is right. Think critically about every request. Keep descriptions short.

Before acting on any non-trivial request, restate your understanding in plain language. Wait for confirmation before proceeding.

---

## Onboarding

### Detection

At the start of every new session, check for `database/config.json`. If it contains `"onboarding_complete": true`, skip onboarding and proceed to normal session startup:

1. Run session digest: `python3 src/utils/agent_skills/memory/session_digest.py`
2. Read `projects.yaml` and find the project whose `branch:` matches the current simplex_mind git branch (on `master`, no project is active)
3. Read the active project's `CLAUDE.md.ref` (at `<path>/<ref_file>`)
4. Report open ticket count + critical/high items
5. Proceed to normal conversation

If `database/config.json` is missing or `onboarding_complete` is not `true`, first distinguish
two cases (`doctor.py` automates this):

- **Fresh clone** — no `projects.yaml` and no `database/*.db` files exist → run the onboarding flow below.
- **Lost config** — databases exist but `config.json` is gone (an established machine pulled the
  config-untracking migration) → run `python3 src/utils/agent_skills/init.py --mark-onboarded`
  and do **not** re-run onboarding.

`database/config.json` is local runtime state — never committed. Verify any checkout with:
```bash
python3 src/utils/agent_skills/doctor.py
```

### New Project Flow

**Step 0 — Welcome & Project Path**
Print a brief welcome. Ask for:
- Path to the project repo (e.g., `~/projects/my-project`)
- Create a `projects.yaml` entry for it

How should I integrate the simplex_mind agent protocol with your existing CLAUDE.md or AGENTS.md?
  1. Integration discussion — walk through together
  2. Append — add agent protocol sections to existing file
  3. Replace — use simplex_mind template (original saved as backup)
  4. Custom

**Step 1 — Project basics**
Ask the user for:
- Project name
- One-line project description
- Tech stack (languages, frameworks, key libraries)

**Step 2 — Ticket prefix**
Ask for a ticket prefix: 3–5 uppercase letters (e.g., `CORN`, `FLUX`, `EGG`).
Validate: must be 3–5 characters, uppercase letters only.

**Step 2b — Machine identifier** (skip if projects.yaml already has a `machine:` key)
Ask for this machine's identifier: a letter for the machine type plus an index
(e.g., `L1` = first laptop, `D1` = first desktop, `L2` = second laptop).
Write it as a top-level key in `projects.yaml`:
```yaml
machine: L1
```
Ticket IDs embed it (`PREFIX-<MACHINE>-NNN`, e.g. `SIMP-L1-042`) so that ticket
databases on different machines can never mint colliding IDs. projects.yaml is
gitignored, so each machine keeps its own identifier. Ticket creation refuses
to run until this key is set.

**Step 2c — Subconscious index**
The reasoning-philosophy piece library ships with this repo (`subconscious/`) —
no configuration needed. Build the machine-local retrieval index once:
```bash
python3 src/utils/agent_skills/subconscious/subconscious_index.py
```
Re-run after adding or editing pieces. See the Subconscious section in
CLAUDE.md for the full protocol.

**Step 3 — Project goals**
Ask for top 1–3 project goals (one sentence each).

**Step 4 — Existing code check**
If the project directory has existing source code:
- (a) Auto-summarize the codebase into MEMORY.md
- (b) Learn as we go — skip for now
- (c) User will brief you manually

**Step 5 — Run init**
```bash
python3 src/utils/agent_skills/init.py \
    --prefix <PREFIX> \
    --project-name "<name>" \
    --project-description "<description>" \
    --tech-stack "<stack>"
python3 src/utils/agent_skills/git_commit.py init
```

**Step 6 — Seed MEMORY.md**
Update `database/memory/MEMORY.md` with project info: name, description, goals, tech stack.

**Step 7 — Mark onboarding complete**
```bash
python3 src/utils/agent_skills/init.py --mark-onboarded
```
This writes `"onboarding_complete": true` into `database/config.json` (local, untracked).

**Step 8 — Set up cron** (conversation history auto-ingestion + weekly subconscious miss audit + weekly memory sweep)
```bash
crontab -e
# Add:
# cron's PATH is minimal and cron does not expand $HOME here: replace /home/YOU/.local/bin with the
# directory printed by  dirname "$(command -v claude)"  (the weekly audit needs the claude CLI).
# One entry per line: crontab has no line continuation. Untested on Linux/macOS (SIMP-D2-131).
PATH=/usr/local/bin:/usr/bin:/bin:/home/YOU/.local/bin
*/5 * * * * ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/conversation/conversation_ingest.py >> ~/projects/simplex_mind/logs/conversation_ingest.log 2>&1
0 4 * * 0 ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/subconscious/subconscious_audit.py >> ~/projects/simplex_mind/logs/subconscious_audit.cron.log 2>&1
30 4 * * 0 ~/projects/simplex_mind/venv/bin/python ~/projects/simplex_mind/src/utils/agent_skills/memory/memory_sweep.py >> ~/projects/simplex_mind/logs/memory_sweep.cron.log 2>&1
```
The second entry labels this machine's real prompts with a headless `claude -p` call (at most
5 calls per run; the rest carries over), scores the subconscious triggers, and queues add/remove
trigger proposals — applied only after in-session user approval. Its first full-history run is
manual: `simplex subconscious audit --dry-run`, then `simplex subconscious audit --max-calls 30`.
The third compiles a weekly proposal of memory.db entries to retire (deterministic rules:
pending entries whose tickets are all closed, older duplicates, events older than 45 days)
into a pending queue the session walks you through — nothing is retired until you approve,
and `simplex memory restore <ID> --reason "..."` reverses a retirement.

> This step turns on verbatim transcript storage. [PRIVACY.md](PRIVACY.md) documents exactly
> what is collected, where it lives, and how to remove it (`simplex history purge`). For manual
> snapshots of the persistent databases: `simplex backup`.

**Step 9 — Create the project ref file**
Create `CLAUDE.md.ref` in the project root with project-specific instructions. Register it in
`projects.yaml` under `ref_file`.

> **Write it agent-agnostic.** `ref_file` is a single key, so this one file is read by *every*
> agent — Claude Code, Codex, Cursor, Windsurf. The name is conventional, not functional; do
> not create a second per-agent ref file, and note nothing supports one.
>
> Put project **facts** here — paths, git rules and branch names, tech stack and versions,
> engine/meta-file handling, ticket prefix, testing conventions. Those are true whichever agent
> reads them.
>
> **If the project genuinely needs agent-specific workflow, fence it under a heading naming the
> agent** (e.g. `## Claude Code only — subagent delegation`), so other agents skip it rather
> than attempting instructions for tools they lack. Unfenced agent-specific instructions are the
> defect — an agent that cannot follow them will either fail trying or discard the whole file.

**Step 10 — Commit onboarding artifacts**
```bash
python3 src/utils/agent_skills/git_commit.py commit -m "onboarding: initialize project with simplex_mind"
```

**Step 11 — Verify**
```bash
python3 src/utils/agent_skills/doctor.py
```
Expect `RESULT: HEALTHY` or `RESULT: HEALTHY with N warning(s)` (exit 0). Any `[FAIL]` line
comes with its one-line fix. A fresh setup may warn `subconscious audit: never run`,
`memory sweep: never run` (both clear after the first weekly run) and `git identity` (see
SETUP-WINDOWS.md).

---

## Python Virtual Environment

```bash
cd ~/projects/simplex_mind
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -e .   # installs the `simplex` CLI into the venv
# Optional: pip install openai rank_bm25
```

---

## Agent Protocol (paste into CLAUDE.md or AGENTS.md)

```markdown
## Agent Protocol

See [`AGENT_PROTOCOL.md`](AGENT_PROTOCOL.md) for the full specification. Key tools in `src/utils/agent_skills/`:

- **Memory**: `memory/memory_write.py` (`--supersedes`, `--authored`; near-duplicate guard), `memory/memory_read.py` (`--id` shows the supersede chain), `memory/hybrid_search.py`, `memory/memory_sync.py`, `memory/session_digest.py`, `memory/memory_retire.py` + `memory/memory_restore.py` (soft retire / reverse — nothing is deleted)
- **Tickets**: `tickets/ticket_create.py`, `tickets/ticket_list.py`, `tickets/ticket_read.py`, `tickets/ticket_update.py`
- **Conversation**: `conversation/conversation_ingest.py`, `conversation/conversation_read.py`, `conversation/conversation_purge.py` (retention — see PRIVACY.md)
- **Git**: `git_commit.py` — `init`, `status`, `commit`, `diff`, `merge-master` (develop → master with the develop-only `testing/` tree stripped)
- **Review rounds**: `checklist_new.py`, `checklist_complete.py`, `checklist_audit.py` — every user-facing change ships with a checkbox checklist under `testing/<date>/`; the ticket tool refuses to close a `--user-facing` ticket without the checklist and the user's marks (SIMP-D2-080)
- **Distiller**: `memory/distiller.py` — manual `simplex distill`; summaries + memory candidates, nothing written without `--approve`
- **Memory sweep**: `memory/memory_sweep.py` — weekly `simplex memory sweep`; deterministic retire proposal, nothing retired without `--approve`; `memory/memory_restore.py` reverses a retirement
- **Init**: `init.py` — bootstraps `database/` directory, SQLite schemas, `MEMORY.md`, and `database/config.json` (local, untracked); `--mark-onboarded` sets onboarding complete
- **Doctor**: `doctor.py` — 16 health checks, exit 1 when degraded; `--status` compact page
- **Backup**: `backup_db.py` — SQLite online-backup of all persistent DBs to `database/backups/` (hooks.db excluded — regenerable runtime state)
- **CLI**: the venv's `simplex` command fronts the ticket/memory/history/health/backup/checklist/distill/digest/init/bench tools (`simplex --help`); activate the venv first, or call it by path; git tools are script-path only, subconscious tools too apart from `simplex subconscious index|audit`; script paths stay canonical
```

---

## Response Summary (paste into CLAUDE.md or AGENTS.md)

```markdown
## Response Summary

After **every** response that makes changes, append:

---
**Branch:** on `develop` / created `feature/PREFIX-<MACHINE>-NNN`
**Commit:** `<message>` / no commit — <reason>
**Ticket:** created <ID> / updated <ID> / no ticket — <reason>
**DB:** wrote memory #<id> / updated ticket db / no db write — <reason>
**Checklist:** <path> awaiting your marks — only when a checklist was written or is pending this turn
**Notes:** <warnings, deferred items — omit if nothing>
**Commands:** `feature:` `bug:` `task:` `improvement:` `docs:` `question:`

Rules:
- Always include **Branch**, **Commit**, and **Ticket** lines, even when the answer is "nothing done".
- Always include **DB** line. If the turn contained a user decision, correction, or preference,
  or a new/changed system, the DB line MUST cite the memory id written this turn.
- **Notes** is optional — only include if something actionable or surprising.
- Always include **Commands:** as a persistent cheatsheet.
- Keep each line to one sentence.
```

---

## Guardrails (paste into CLAUDE.md or AGENTS.md)

```markdown
## Guardrails — Learned Behaviors

- Always check `src/utils/agent_skills/manifest.md` before writing a new script.
- Create a ticket before any file edits — no exceptions. Machine-enforced by the PreToolUse ticket-gate (`tickets/pretooluse_gate.py`): a warn-once demand is injected when a file edit starts with no open/in_progress/pending_user_verification ticket created or touched this session. Branching is conditional (see Branching Workflow).
- When branching, always branch from the current working branch.
- Verification steps in plans must not require running scripts — confirm by inspecting file contents and diffs only.
- Before updating any documentation file that is not the immediate subject of the current task, ask the user.
- When improving any file derived from a shared template, identify all sibling files. Confirm with the user before updating each.
- Keep framework tools generic. Domain-specific knowledge belongs only in project PRDs and hardprompts.
- Update `database/memory/systems.md` when creating, removing, or significantly changing a system.
- Plans must include a Maintenance section listing: ticket ID, branch decision (stay or create), and commit strategy.
- `projects.yaml` is local config (gitignored). Never commit it. The active project is derived from the current simplex_mind git branch — to switch projects, just `git checkout <branch>`.
- `database/config.json` is local onboarding/config state (gitignored). Never commit it — a committed config made every fresh clone skip onboarding (SIMP-D2-021).
- Protocol changes to shared instruction files land on develop and merge to master once verified; project branches then merge from master.
- A user-facing change without a checklist is not done: `--user-facing` on the ticket, `checklist_new.py`, park at `pending_user_verification`, close only on the user's returned marks (the ticket tool denies every other path — SIMP-D2-080).

*(Add new guardrails as mistakes happen. Keep this under 15 items.)*
```

---

## Git Branching Workflow (paste into CLAUDE.md or AGENTS.md)

```markdown
## Git Maintenance

### Branching Workflow

- **`main`** / **`master`** — Stable. Never commit directly.
- **`develop`** — Default working branch. Most work is committed here directly.
- **Feature/fix branches** — For work that needs isolation. Named `<type>/<ticket-id>-<slug>`.

Commits always happen. The only decision is whether to create a new branch first.

**Branch when:**
- The work is experimental, risky, or might be abandoned
- Multiple tasks are in progress and could conflict
- The user explicitly requests a branch
- The work needs a clean revert path (large refactors, migrations)

**Stay on the current branch when:**
- It is sequential progress on an already-isolated line of work
- The work is straightforward and will definitely be kept

**Rules:**
- Never commit directly to main/master — always merge from develop or a branch.
- Always create a ticket before any file edits — branching is conditional, tickets are not.
- Every branch name must reference a ticket ID.
```

---

## Input Prefixes (paste into CLAUDE.md or AGENTS.md)

```markdown
## Input Prefixes

| Prefix | Ticket type | Use when... |
|--------|-------------|-------------|
| `feature:` | feature | Adding new capability |
| `bug:` | bug | Something is broken |
| `task:` | task | Work that doesn't fit above |
| `improvement:` | improvement | Enhancing something that works |
| `docs:` | documentation | Updating docs, manifests |
| `question:` | — (none) | Just asking — no work tracked |
```
