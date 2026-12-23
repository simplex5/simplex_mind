# simplex_mind

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)

TLDR the real value in simplex_mind is that it helps you keep track of what the hell your AI is doing and helps immensely for debugging.
you won't notice any improvements for smaller projects. when you start to work on extremely large projects with thousands of files, this is where simplex shines.
you will not lose control or watch your AI lose control of what is going on when you ask to make changes. 
simplex is an ongoing project in itself, so i'm constantly ironing out the kinks, far from perfect. it is my daily driver, can't imagine my life without it.
every god damn thing is tracked with commits, tickets, memories, and your convo is saved verbatim (locally).
that's not everything simplex does, but the most important aspects.  

The **brain repo**: a project-agnostic toolkit that gives AI coding agents persistent memory,
ticket tracking, conversation history, guard hooks and a fixed way of working. It sits beside
your project repos as a sibling, never inside them, and one brain serves every project.

> **New here?** [HUMAN_INSTRUCTIONS.md](HUMAN_INSTRUCTIONS.md) is the step-by-step quick start: clone, initialize, add a project, check it worked.

> **On native Windows?** [SETUP-WINDOWS.md](SETUP-WINDOWS.md): install its prerequisites, then run the same `scripts/bootstrap.sh` in Git Bash. It registers Task Scheduler tasks instead of cron jobs.

> **What does it store about me?** [PRIVACY.md](PRIVACY.md): transcripts, token usage and memories, all on this machine, and how to remove any of it.

Where the details live:

| You want | Read |
|---|---|
| How the agent must work (the binding rules) | [AGENTS.md](AGENTS.md) (Antigravity CLI, Codex, Cursor, Windsurf, Hermes), [CLAUDE.md](CLAUDE.md) (Claude Code), and the rule files they index in [docs/rules/](docs/rules/) |
| Every tool, its file and its flags | [src/utils/agent_skills/manifest.md](src/utils/agent_skills/manifest.md) (look a tool up with `grep -F 'simplex backup' src/utils/agent_skills/manifest.md`) |
| Install, onboarding, troubleshooting | [SETUP.md](SETUP.md), [SETUP-WINDOWS.md](SETUP-WINDOWS.md) |
| The project layer (manifests, generated agents, switching) | [docs/project-layer-spec.md](docs/project-layer-spec.md) |
| Database schemas | [database/ARCHITECTURE.md](database/ARCHITECTURE.md) |
| Hermes Agent setup & differences | [docs/hermes-setup.md](docs/hermes-setup.md), [docs/HERMES-GAPS.md](docs/HERMES-GAPS.md) |
| The browser dashboard (install, settings) | [dashboard/README.md](dashboard/README.md); its rules for agents: [docs/rules/650-dashboard.md](docs/rules/650-dashboard.md) |

## Why does an AI need a brain?

### TL;DR

AI coding chats start from a blank slate after every restart, `/clear`, or context compaction.
Stuffing every project rule, past decision, and bug history into one prompt file breaks down fast
as your work grows. `simplex_mind` moves your memory, tickets, and guardrails out of the chat
window into one local brain repo beside your projects:

- **Shared memory and tickets that stay outside your repos:** each project gets its own SQLite
  ticket and memory database, you get a personal `you.db` for your working rules, and
  `conversation_history.db` saves past transcripts and token spend — all without cluttering your
  project git history or tying you to one AI tool.
- **Right-sized context instead of giant prompts:** each session opens with a short summary
  digest (capped around 10,000 characters), pulls up to four relevant memories per prompt from a
  grouped memory tree, and loads detailed procedures (`docs/rules/`) only when a task needs them.
- **Real checks in code, not just polite reminders:** tool-level locks refuse to close a
  user-reported bug without your own words or close a ticket with open findings (in every CLI),
  while hooks in Antigravity CLI, Claude Code, and Hermes Agent block unsafe git pushes,
  wrong-venv package installs, private folder reads, unread rules, and invalid subagent launches.
- **Light for everyday work, strict when stakes are high:** `Quick` mode lets the agent edit
  directly; `Careful` mode adds sized subagent builds, independent code review, and manual-test
  checklists in an optional local browser dashboard (`simplex-dashboard`).

### The technical version

AI coding sessions are stateless across restarts, `/clear`, and context compaction. Relying on
a single markdown prompt file fails in three predictable ways: long instructions rot in context,
decisions vanish into old chat logs, and agents close bugs against partial checks instead of your
real symptom. `simplex_mind` separates durable state, selective retrieval, and enforcement from
the model's context window:

- **One external brain repo, isolated projects:** `simplex_mind` sits beside your project repos
  and never touches their git history. Each registered project keeps one agent-agnostic ref file
  (`AGENTS.md.ref`, or legacy `CLAUDE.md.ref`), an optional `simplex.yaml` manifest (custom agents, skills, hooks, and MCP
  servers), and its own `<project>/database/tickets.db` and `memory.db`. Separate Claude Code
  tabs and Hermes sessions each track their own active project independently.
- **Bounded, just-in-time context:** at session start, a hook injects a capped digest (latest
  tickets, fixes waiting on you, open findings, recent decisions, the newest `HAND-OVER:` resume
  line, and the project's ref file). Before each prompt, a recall hook walks a grouped memory
  tree across scopes (current project, personal `you`, brain, and other projects) using words from
  your prompt, recent turns, and active tickets, injecting at most four entries (~4,000
  characters). Detailed procedures stay out of context in `docs/rules/` until `rule_guard`
  requires a full read before a covered action (and `simplex agents sync` splits `AGENTS.md` into
  `.agents/rules/agents-overflow*.md` so Antigravity CLI never silently truncates it past 24 KB).
- **Durable SQLite state with write and closure locks:**
  - *Memory* (per-scope `memory.db` plus `you.db`): typed entries with local `fastembed` vectors,
    near-duplicate refusal and required `--path` tree-group filing on write, explicit
    supersede/retire chains (no hard deletes), and a weekly job that only queues retirement
    proposals for your approval.
  - *Tickets* (per-project `tickets.db`): machine-scoped IDs (`PROJ-L1-042`), attached findings
    that block closure while open, and a tool-level closure lock in `ticket_db.py` that refuses to
    close user-reported bugs without your confirmation and refuses to close user-facing Careful
    tickets without a recorded checklist.
  - *Conversation history* (`conversation_history.db`): incremental ingest (Stop/session-end hook
    plus 5-minute scheduled safety net) across Antigravity CLI transcripts, Claude Code JSONL
    logs, and Hermes `state.db`, storing verbatim messages, an FTS5 search index, compact
    tool-call rows, and deduplicated per-response token usage (`simplex cost`).
- **Layered enforcement matched to each CLI:**
  - *Blocking hooks* (`.agents/hooks.json` in Antigravity CLI, `.claude/settings.json` in Claude
    Code, and `~/.hermes/config.yaml` via `hermes_bridge/` adapters in Hermes Agent):
    `push_guard`, `pip_guard`, `rm_guard` (Claude Code and Antigravity; Hermes's `pre_tool_call`
    blocks destructive deletes before approval prompts), `private_data_guard`, `rule_guard`,
    `agent_guard` / `delegate_adapter`, and project-manifest hooks via `project_relay`.
  - *Gates and feedback:* `pretooluse_gate` warns once on Antigravity/Claude Code (or blocks the
    first un-ticketed edit once on Hermes), `protocol_gate` tracks mode switches, memory cadence,
    drift checks, and the `<reading-step>`, and `verification_stop` flags code edits with no
    passing test run since.
  - *Tool-level locks (every CLI, including hookless tools):* `ticket_db.py`'s closure guard,
    `memory_write.py`'s duplicate and `--path` checks, and `git_commit.py`'s unused-file gate
    enforce rules even in CLIs without hooks (Codex, Cursor, Windsurf, Copilot Workspace).
- **Structured execution and local UI:** four explicit modes (`Quick`, `Careful`, `Debug`,
  `Talk`). `Quick` edits directly; `Careful` sizes tickets (`S`/`M`/`L`), hands builds and
  read-only reviews to subagents with file-pinned models and efforts (papers in `.work/<ID>/`,
  durable state only in SQLite), runs an agent checklist pass, and closes on your marks in the
  optional localhost-only dashboard (`simplex-dashboard`).

### How it compares to Hermes Agent and other memory systems

| System | What it gives you out of the box | Where `simplex_mind` wins (pros) | Where the other system wins (cons of `simplex_mind`) |
|---|---|---|---|
| **Hermes Agent** (native) | Built-in `memory` (tight char-budgeted `MEMORY`/`USER` prompt stores), self-authoring `skills` + `curator`, `state.db` + `session_search`, `delegate_task`, `cronjob`, shell hooks, TUI/web/desktop apps, messaging gateways, 20+ providers | **Shared brain across CLIs:** keeps the same tickets, memories, and history across Antigravity CLI, Claude Code, Hermes Agent, and other CLIs (Hermes's built-in stores stay inside Hermes). **Larger, structured memory:** holds thousands of per-project and `you` entries with supersede/retire history, duplicate checks, and 4-entry per-prompt recall instead of a small always-loaded character budget. **QA and safety locks:** tool-enforced user confirmation on bugs, blocking findings, Careful review/checklist rounds, pre-tool guards (`push`, `pip`, `private_data`, `rule`), and optional per-project `commit_db` git sync. | **Setup and runtime limits:** requires wiring user-global `~/.hermes/config.yaml` (automated by `scripts/bootstrap.sh` when run from Hermes or with `--hermes`, or standalone `scripts/hermes_setup.py --apply`) and accepting runtime differences in [docs/HERMES-GAPS.md](docs/HERMES-GAPS.md) (25 s relay timeout, no hook-to-shell env so sessions track projects in `hooks.db`, subagents inherit all tools, and `simplex cost` reports Hermes usage per session/model rather than per delegated subagent). **Broader agent platform:** Hermes's native self-improving skills + `curator`, autonomous cron/kanban dispatch, and chat gateways (Telegram/Discord/Slack) are capabilities `simplex_mind` does not replace. **Less friction:** native Hermes has no ticket-before-edit gate or weekly cleanup reviews. |
| **Built-in CLI memory & instructions** (Claude Code `CLAUDE.md` + auto-memory, Antigravity, Codex, OpenCode, Cursor rules) | Zero-setup repo instructions and (in some CLIs) automatic session notes | **Portable external state** that keeps project repos clean and follows you between tools. **Code-enforced invariants** in hooks and CLI guards instead of prose rules a model can forget. **Bounded retrieval** (digest + tree recall + on-demand `docs/rules/`) instead of growing single-file prompts. **Built-in tickets, findings, modes, and checklists.** | **Much lighter setup:** no separate brain repo, Python venv, SQLite databases, hook stack, or scheduled jobs to maintain. **Faster for one-off tasks.** **Uniform native UX:** hookless CLIs (Codex, Cursor, Windsurf, Copilot Workspace) get `AGENTS.md` and tool-level guards, not automatic hooks or transcript ingest. |
| **Workflow plugins, memory MCPs & external trackers** (prompt-plugin workflows, memory MCP servers, GitHub Issues / Jira) | Drop-in agent workflows, pluggable vector/graph stores, or team issue boards | **Single local source of truth:** decisions and findings land directly in local SQLite wired into session digests, recall, and closure locks (not throwaway markdown files or disconnected boards). **Offline and private by default:** transcripts, token spend, and memories stay on disk with explicit backup and purge commands. | **Team collaboration:** `simplex_mind` is built for one developer across personal machines (`L1`, `D1`, `D2`), not multi-user teams, permissions, or cloud PR boards. **Drop-in simplicity:** a standalone plugin or MCP server installs in seconds without managing a brain repo or hook stack. |

## Architecture

```
~/projects/
├── simplex_mind/                 ← brain repo (your agent launches here, never inside a project)
│   ├── AGENTS.md / CLAUDE.md     ← binding agent instructions (CLI-agnostic / Claude Code)
│   ├── docs/rules/               ← rule files with the detail, read before the work each one covers
│   ├── projects.yaml             ← maps project names to paths (local, gitignored)
│   ├── .agents/                  ← Antigravity CLI wiring: hooks.json, skills.json, model_map.json, synced agents/ and rules/agents-overflow-*.md
│   ├── .claude/                  ← shared role sources (agents/), skills (skills/), and Claude Code hook registrations (settings.json)
│   ├── .hermes/                  ← Hermes Agent wiring: model_map.json, synced agents/, and Hermes-tailored skills/
│   ├── dashboard/                ← the browser dashboard (`simplex-dashboard`): server, built web app, capture extension
│   ├── database/                 ← the brain's own data (tickets, memory, history, hook state)
│   ├── src/utils/agent_skills/   ← the tools: one file per command or hook
│   ├── src/simplex_cli/          ← the `simplex` command
│   └── testing/                  ← manual-test checklists by day (develop only, never on master)
│
├── simplex_archive/              ← files the file sweep moved out of the brain (a plain folder: never a repo, never uploaded)
│
├── my-project/                   ← a project: its own repo, branches freely
│   ├── AGENTS.md.ref             ← its one instruction file, read by every agent
│   ├── simplex-systems.md        ← its systems inventory
│   ├── simplex.yaml              ← optional manifest: its own agents, skills, hooks, MCP servers
│   └── database/                 ← its tickets.db and memory.db
│
└── (more projects)/
```

**Key idea:** the agent's working state (rules, memory, tickets, history) lives in the brain
and is stable. Project code lives in its own repo. Switching branches in a project never
touches the brain.

## Compatible agents

`simplex_mind` is CLI-agnostic: the brain's tools, memory, tickets, and rules work with any AI coding CLI, and the harnesses below wire hooks and subagents automatically.

| Agent | Instruction file | Hooks & subagents |
|---|---|---|
| Antigravity CLI (`agy`) | `AGENTS.md` + `.agents/rules/agents-overflow-*.md` | all 14 hooks via `.agents/hooks.json` (`antigravity_hooks.py`); skills via `.agents/skills.json`; subagents synced to `.agents/agents/` (`simplex agents sync`) |
| Claude Code (`claude`) | `CLAUDE.md` | all hooks via `.claude/settings.json`; subagents in `.claude/agents/` |
| Hermes Agent (`hermes`) | `AGENTS.md` | auto-wired by `scripts/bootstrap.sh` when initialized from Hermes or with `--hermes` (or standalone `scripts/hermes_setup.py --apply`, see [docs/hermes-setup.md](docs/hermes-setup.md)): hooks in `~/.hermes/config.yaml` (`hermes_bridge/`), skills in `.hermes/skills/`, subagents synced to `.hermes/agents/` (`simplex agents sync`), TUI statusline widget `tui_widgets/simplex.mjs` |
| Codex, Cursor, Windsurf, Copilot Workspace | `AGENTS.md` | none: the agent runs the `simplex` tools itself |

## How work runs: four modes

Every task runs in one mode. **Quick is the default.** You change it by starting a message
with the word and a colon (`careful: fix the login`); the footer of every reply names the mode
in use.

| | Quick (default) | Careful | Debug | Talk |
|---|---|---|---|---|
| Who builds | the agent, directly | an implementer subagent from a written brief | nobody until you have seen the cause | nobody |
| Review | none | a reviewer subagent, at most 2 fix rounds | none | none |
| Checklist | none | yes, when you would see the change | none | none |
| Closes on | your word in chat | your marked checklist | your word that the symptom is gone | nothing to close |

The agent raises Quick to Careful on its own for four kinds of work only: a schema or
migration change, a change to a hook or a guard, a merge to `master`, and deleting data or
files that are not its own scratch. `AGENTS.md` (and `CLAUDE.md`), section Modes, has the full rules.

## What's included

- **Tickets**: per-project SQLite databases with machine-scoped ids (`PROJ-L1-042`). A bug you
  reported closes only on your own words; findings made while working a ticket are recorded on
  it and hold it open until each is resolved; `--subject` and `--epic` group tickets;
  `simplex ticket merge` folds one ticket into another; `simplex ticket list --next 10` lists
  the bugs to work next by priority.
- **Memory**: facts, decisions and preferences in SQLite, one store per scope: a project's
  `<project>/database/memory.db`, the brain's `database/memory.db`, your own working rules in
  `database/memory/you.db` (until `simplex memory split --apply` runs on a computer, one
  combined `database/memory/memory.db`). Ids read `SIMP-M-D1-217`. Entries are superseded or
  retired, never deleted; a duplicate guard refuses a write an existing entry already covers;
  a weekly sweep only proposes retirements for you to approve.
- **Memory recall**: before each prompt a hook walks the memory tree with the prompt's words
  and injects up to four matching entries, shown as `[memory-recall: SIMP-M-D1-530 memory tree]`.
  The agent that writes a memory names its group in the tree (`--path <group>`; a write without
  it is refused and lists the groups); a write with nobody to choose (the dashboard, an approved
  distiller candidate) is filed by likeness. `simplex memory explain "<prompt>"`
  replays a decision, `simplex memory miss` logs a memory that should have been shown, and
  `simplex memory battery` / `simplex memory eval` compare recall settings on copies of the
  database (`memory eval judge` spends money).
- **Conversation history**: every Antigravity CLI (`~/.gemini/antigravity-cli/brain/`),
  Claude Code (`~/.claude/projects/`), and Hermes Agent (`~/.hermes/state.db` via
  `hermes_ingest.py`) transcript stored whole, with compact tool-call rows and token usage,
  ingested by a Stop/session-end hook and a 5-minute scheduled job; search, session outlines and
  windows with `conversation_read.py`; `simplex cost` shows tokens per session, agent and ticket.
- **Session digest**: at session start the agent gets the newest tickets, what waits on you,
  open findings, recent decisions, recent commits, a `RESUME:` line from the newest hand-over
  note, and the active project's ref file. Sized to stay within CLI hook output caps (e.g.
  10,000 characters); `simplex digest` prints all of it.
- **Project layer**: `simplex project add` registers a project, `simplex project use <name>`
  switches to it and generates its agents (for `.agents/agents/`, `.claude/agents/`, and
  `.hermes/agents/`), skills (`.claude/skills/` and `.hermes/skills/`), and MCP servers from its
  `simplex.yaml`. Outside Claude Code and Hermes, tools follow a project switch at once; Claude
  Code tabs keep their own project across `/clear`; Hermes sessions keep their own project in
  `hooks.db` and a switch inside one moves only that session. Projects can keep their databases in
  their own git repo (`commit_db: true`, `simplex project db setup|pull|status`).
- **Delegated work** (Careful mode): tickets sized S, M or L pick the implementer and reviewer
  variants; briefs, reports and diffs are files in `<repo>/.work/<TICKET-ID>/`;
  `simplex review-package` writes the diff for a review; `simplex agents sync` keeps Antigravity
  `.agents/agents/`, `.agents/rules/agents-overflow-*.md`, and Hermes `.hermes/agents/` in sync;
  `simplex agents` lists every launch.
- **Checklists** (Careful mode): `simplex checklist new` scaffolds a manual-test checklist, the
  agent runs every step it can and puts its marks in the dashboard runner
  (`simplex checklist marks`), you do the rest, `simplex checklist complete` closes the round.
  A project with `checklists: false` skips them.
- **Dashboard** (optional): `simplex-dashboard` opens a local browser page, served to this
  computer only (127.0.0.1, behind a random token), over the data the brain already has: the
  ticket Board, Devlog, Concepts, Research, the checklist runner, memory review and captures
  (screenshots, with a Chrome extension that adds a page's console lines and requests). It keeps
  no second store of tickets, memories or checklists. Install once with `dashboard/bin/install`
  ([dashboard/README.md](dashboard/README.md)); `bootstrap.sh` does not install it.
- **pixelbrowse** (skill): the agent reads a web page or a PDF as screenshots when the layout
  carries the meaning (tables, datasheets, drawings) or no text fetch is available. It needs a
  one-time install per machine; `simplex doctor` prints the lines while it is missing.
- **Doctor and local CI**: `simplex doctor` runs read-only health checks with a fix for each;
  a Stop hook prints `[doctor: healthy, N warnings]` or `[doctor: DEGRADED - ...]` after brain
  work. `simplex ci` replaces GitHub Actions CI by running the full lint, pytest, bare-clone
  onboarding, and (with `--bootstrap`) installer + readiness checks locally on your own machine
  at zero GitHub Actions cost, then posting a free `local-ci/<os>` commit status via `gh` (see
  [Development](#development) for the full breakdown vs GitHub Actions).
- **Agent office**: `simplex office up --open` opens a local page where every running subagent
  is a pixel-art character at a desk with its current step. A patched copy of
  [W17ant/Claude-Office](https://github.com/W17ant/Claude-Office) (MIT), committed ready-built
  in `office/dist`.
- **Bench and distiller** (manual, they spend money): `simplex bench` benchmarks a subagent
  definition at chosen model and effort settings in throwaway sandboxes; `simplex distill`
  summarises quiet sessions and queues memory candidates that only you approve.
- **File sweep**: `simplex files scan` finds files no hook, command, scheduled script, import or
  doc link uses; the weekly job queues them, the session proposes them to you as a table, and a
  file you let go moves to `simplex_archive` beside the checkout (hash-checked), never deleted.
  `git_commit.py commit` refuses a newly added file nothing uses.
- **Backup and retention**: `simplex backup` snapshots the databases;
  `simplex history purge` deletes transcripts by project or age (PRIVACY.md).

## Hooks

Registered for Antigravity CLI in `.agents/hooks.json` (via `src/utils/agent_skills/antigravity_hooks.py`),
for Claude Code in `.claude/settings.json`, and (when wired by `scripts/bootstrap.sh` or `scripts/hermes_setup.py --apply`)
for Hermes Agent in `~/.hermes/config.yaml` (via `src/utils/agent_skills/hermes_bridge/`); nothing
to run by hand. See [docs/hermes-setup.md](docs/hermes-setup.md) for the Hermes event mapping.

| Event (Antigravity / Claude Code) | Hook | What it does |
|---|---|---|
| SessionStart | `memory/session_digest.py` | the digest, the project's ref file, the greeting in the terminal |
| PreInvocation / UserPromptSubmit | `memory/protocol_gate.py` | mode switches (`[mode: careful - you typed it]`), and demands: memory writes, ref-file reads, branch and setting drift, hand-over notes; outside Talk mode it also puts the reading step in front of the agent on every prompt (`<reading-step>`: note the reading taken, and any other reading, on the ticket before the first change) |
| PreInvocation / UserPromptSubmit | `memory/memory_recall.py` | injects matching memories |
| PreToolUse | `tickets/pretooluse_gate.py` | warns once when an edit starts with no ticket touched this session (`[ticket-gate: ...]`) |
| PreToolUse | `push_guard.py` | refuses pushes of brain branches other than `master`/`develop`, and risky pushes in project repos |
| PreToolUse | `pip_guard.py` | refuses package installs into the brain's venv or outside any venv |
| PreToolUse (and PermissionRequest in Claude Code) | `rm_guard.py` | refuses destructive deletes without confirmation (and in Claude Code bypass mode, shell permission prompts) |
| PreToolUse | `private_data_guard.py` | refuses a read, search, edit or shell command that names a project's private folder (`private_paths` in projects.yaml) |
| PreToolUse | `rule_guard.py` | refuses a command, agent launch or checklist write a rule file in `docs/rules/` covers until that file is read whole (`[rule-guard: read <file> first]`) |
| PreToolUse | `agent_guard.py` | refuses a subagent launch that sets its own model or effort, has no definition file, has the wrong size for its ticket, or belongs to another project; logs every launch |
| PostToolUse | `evidence_capture.py` | records edits, test, lint and build runs, and commits; notes when the project's ref file or a rule file was read whole (what ends the protocol gate's and the rule guard's demand for it) |
| Stop | `verification_stop.py` | `[verify-gate: ...]` when code was edited and no test passed since |
| Stop | `conversation/conversation_ingest.py` | stores the transcript |
| Stop | `doctor_stop.py` | the doctor line after brain work |
| project hooks | `project_relay/` (`antigravity_hooks.py` / `claude_code.py`) | runs the active project's own hooks from its manifest; does nothing without one |

## Installation

Full procedure and troubleshooting: [SETUP.md](SETUP.md). Native Windows: [SETUP-WINDOWS.md](SETUP-WINDOWS.md).

Clone, open your AI CLI (`agy`, `claude`, or `hermes`) in the repo, and type `initialize` (on
Windows: in Git Bash, after the SETUP-WINDOWS.md prerequisites):

```bash
git clone <repo-url> ~/projects/simplex_mind
cd ~/projects/simplex_mind
agy               # or claude / hermes — then type: initialize
```

The agent asks two questions (machine id, scheduled jobs), runs `scripts/bootstrap.sh`, and asks you
to restart your CLI session. When started inside Hermes (`HERMES_SESSION_ID` set), `bootstrap.sh`
wires Hermes hooks, the delegation plugin, and the TUI statusline widget automatically in the same
run (`--no-hermes` skips it; see [docs/hermes-setup.md](docs/hermes-setup.md)). Without an agent,
run the installer yourself (pick one line):

```bash
scripts/bootstrap.sh --machine L1                  # with scheduled jobs
scripts/bootstrap.sh --machine L1 --no-cron        # without scheduled jobs
scripts/bootstrap.sh --machine L1 --hermes         # also wire Hermes from a plain terminal
```

If another CLI already initialized the checkout, wire Hermes later with one command:
`venv/bin/python scripts/hermes_setup.py --apply` (Windows Git Bash:
`venv/Scripts/python.exe scripts/hermes_setup.py --apply`).

It is idempotent (a re-run repairs a half-finished setup). It switches a fresh clone to `develop`,
finds a Python 3.10 or newer, builds `venv/` with the requirements and the `simplex` command,
writes `projects.yaml` (`machine: L1`, no projects), sets a repo-local git identity if none
exists, creates the databases, loads the embedding model once, installs the scheduled jobs
(`scripts/setup_cron.sh`, or `scripts/setup_windows_tasks.ps1` on Windows), wires Hermes when
inside a Hermes session or `--hermes` is passed, marks onboarding complete, runs memory-tree
upkeep, and runs the doctor. It ends with `simplex_mind is initialized on machine L1`.

**Scheduled jobs**: `scripts/setup_cron.sh` installs one managed block in your crontab and
leaves every other line alone: transcript ingest every 5 minutes and the weekly memory sweep, which also runs the file sweep
(both only queue proposals). `--print` shows the block, `--remove` removes it.

## Adding a Project

Full agent-guided flow: [SETUP.md#add-a-project](SETUP.md#add-a-project).

1. Register it: `simplex project add <name> --path <dir> --prefix <PFX>` (default ref file
   `AGENTS.md.ref`; an existing `CLAUDE.md.ref` is kept automatically, or pass `--ref-file <file>`
   for another name). This writes the local
   `projects.yaml` entry and creates the ref file, `simplex-systems.md` and the ticket database
   in the project's folder when missing. It makes no brain branch and no commit.
2. Fill in the ref file with the project's facts. Add a `simplex.yaml` only when the project
   needs its own agents, skills, hooks or MCP servers (spec, section 3).
3. Switch it on: `simplex project use <name>`, then start a fresh session (outside Claude Code and
   Hermes, the CLI tools follow the switch immediately; in an open Claude Code tab, run
   `! simplex project use <name>` then `/clear`; inside a Hermes session, tell Hermes to run
   `simplex project use <name>` in its own terminal to move just that session).
4. Commit the new files in the project's own repo (`project add` prints the line).

An existing project on a new machine: clone its repo, then run the same `project add` with its
existing prefix and ref file name (its files are kept), then `simplex project use`.

To leave a project: `simplex project use --clear` or `simplex project use <other>`.

**Ref files are agent-agnostic.** A project has exactly one instruction file, its ref file, and
every agent reads it. It holds project **facts** (paths, git rules, tech stack, testing
conventions). Anything only one CLI can follow is fenced under a heading that names that CLI,
such as `## Antigravity CLI only: ...`, `## Claude Code only: ...`, or `## Hermes Agent only: ...`,
so other agents skip it.

## Configuration

`database/config.json` is local state, written during onboarding and never committed. A fresh
clone has none, which is what sends the agent into onboarding.

| Key | Meaning |
|---|---|
| `onboarding_complete` | `true` once the machine is initialized |
| `active_project` | the project new sessions start on (`simplex project use` writes it) |
| `work_dir` | one root for every delegated-work scratch folder (default: `<repo>/.work/`); set by hand |
| `clear_context_tokens` | context size from which the protocol gate asks for a hand-over note and `/clear` after finished work (default 500000); set by hand |
| `archive_dir` | where the file sweep's archive goes (default: `simplex_archive/` beside the checkout; must stay outside the repo); set by hand |
| `private_names` | a list of terms `git_commit.py commit` refuses to commit (names that must not reach the repo); set by hand |

Per-project keys in `projects.yaml`, beside `path`, `ref_file` and `ticket_prefix`:
`checklists: false` (no checklists for that project), `commit_db: true` (its databases live in
its git repo), `private_paths:` (folders, relative to `path`, that no agent tool call may name),
`manifest:` (its manifest file when it is not `simplex.yaml`), `testing_dir:` and
`completed_subdir:` (where its checklists and finished rounds sit when not `testing` and
`completed`), and `branch:` only on an old project still in branch mode.

## Prerequisites

- Python 3.10+. macOS: Apple's `/usr/bin/python3` is 3.9, so `brew install python@3.12` or the
  python.org installer. Debian/Ubuntu: also `sudo apt install python3-venv`.
- Git.
- cron (optional, for the scheduled jobs).
- `pip install -r requirements.txt` and `pip install -e .` into `venv/` (`bootstrap.sh` does
  both). Install packages into the venv only (`venv/bin/python -m pip ...`): Homebrew Python and
  newer Debian/Ubuntu refuse system-wide installs (PEP 668).

## Directory Structure

```
src/simplex_cli/cli.py           # the `simplex` command: a thin dispatcher over the tools
src/utils/agent_skills/
├── manifest.md                  # the inventory of every tool: look it up here
├── antigravity_hooks.py, antigravity_agents.py # Antigravity CLI hook adapter; agent & overflow-rule sync (`simplex agents sync`)
├── hermes_agents.py             # Hermes Agent role sync (invoked by `simplex agents sync` and `scripts/hermes_roles.py`)
├── hermes_bridge/               # Hermes Agent hook adapters, delegation plugin (`delegation/`), and TUI widget (`tui_widgets/simplex.mjs`)
├── doctor.py, doctor_stop.py    # health checks; the Stop-hook doctor line
├── local_ci.py                  # simplex ci
├── git_commit.py                # brain commits (refuses a new file nothing uses); merge-master (develop to master, strips testing/)
├── file_sweep.py                # simplex files: unused-file scan, weekly queue, archive mover
├── project_resolver.py          # which project a session is on; ticket database routing
├── project_db_git.py            # simplex project db (commit_db projects)
├── project_relay/               # the project layer: manifests, generated agents and skills, the hook relay
├── push_guard.py, pip_guard.py, rm_guard.py, agent_guard.py   # PreToolUse guards
├── private_data_guard.py, rule_guard.py                        # PreToolUse guards: private folders; unread rule files
├── evidence_capture.py, verification_stop.py                  # evidence and the verify-gate
├── checklist_new.py, checklist_marks.py, checklist_complete.py, checklist_audit.py
├── review_package.py, agent_usage.py, agent_bench.py          # review diffs; agents and cost; bench
├── pixelbrowse.py               # the pixelbrowse skill's runner
├── agent_office/                # simplex office
├── memory/                      # memory tools, the tree, recall, the digest, the protocol gate, hook_state (hooks.db)
├── tickets/                     # ticket tools; the ticket gate; closure guard, findings and merge in ticket_db.py
└── conversation/                # transcript ingest (incl. hermes_ingest.py, hermes_cli.py), search, purge
database/
├── tickets.db                   # the brain's own (SIMP) tickets
├── memory.db, memory/you.db     # the brain's memory store; your working rules
├── memory/MEMORY.md, systems.md # curated memory; the systems inventory
├── conversation_history.db      # transcripts and token usage
├── hooks.db                     # hook state, event log, evidence, agent launches (runtime)
└── config.json                  # local state (never committed)
dashboard/                       # the browser dashboard
├── bin/                         # simplex-dashboard (the launcher), install
├── server/, web/                # the Python server over the brain; the web app (web/dist is committed ready-built)
├── extension/                   # the Chrome capture extension, loaded unpacked
└── data/                        # local state (gitignored): marks, captures, notes, settings, the token
scripts/                         # bootstrap.sh, setup_cron.sh, setup_windows_tasks.ps1, hermes_setup.py, hermes_roles.py, statusline.sh, agy_statusline.sh
```

## Usage

`simplex --help` lists every command; append `--help` to any of them for its flags. `simplex`
lives in the repo's venv: activate it (`source venv/bin/activate`, or
`source venv/Scripts/activate` in Git Bash on Windows) or call `venv/bin/simplex` by path.
Agent shells do not activate the venv, so agents run `venv/bin/python src/...` (see
[SETUP.md](SETUP.md#which-python-runs-the-tools)).

```bash
# health
simplex doctor                     # health checks with fixes; exit 1 when degraded
simplex status                     # compact status page
simplex digest                     # the whole session digest
simplex ci                         # local CI for this OS; simplex ci status shows all three

# projects
simplex project list
simplex project add <name> --path <dir> --prefix <PFX>
simplex project use <name>         # --clear to leave

# tickets
simplex ticket create --type bug --origin user_report --title "..." --priority high
simplex ticket list --next 10      # the bugs to work next
simplex ticket list --query "campfire"
simplex ticket read --id PROJ-L1-001
simplex ticket update --id PROJ-L1-001 --finding "..." --found-by reviewer

# memory
simplex memory write --content "..." --type decision --importance 7 --path <group>   # no --path: refused, and the groups are listed
simplex memory search --query "..."
simplex memory read --id SIMP-M-D1-217        # one entry with its supersede chain
simplex memory retire SIMP-M-D1-217 --reason "..."
simplex memory sweep --review                  # the weekly retire proposal

# history and cost
simplex history search --query "..."
simplex history stats
simplex cost --ticket <ID>
simplex backup

# files
simplex files scan                 # files nothing uses; files review lists the weekly queue, files resolve settles it

# dashboard (after dashboard/bin/install, once)
simplex-dashboard                  # starts the local server and opens the browser; Ctrl-C stops it
```

Git on the brain itself goes through
`venv/bin/python src/utils/agent_skills/git_commit.py commit -m "..."`; `git_commit.py merge-master`
merges develop into master once local CI is green on all three OSes. Project repos use plain git.

## Development

```bash
venv/bin/python -m pytest          # hermetic: temp databases; a test that creates a *.db under database/ fails the run
venv/bin/ruff check .
simplex ci                         # local CI: fresh clone of HEAD on this machine's OS (zero GitHub Actions minutes)
simplex ci --bootstrap             # also runs bootstrap.sh twice + hook/sync/readiness checks in a second fresh clone
simplex ci status                  # check local-ci/{linux,macos,windows} statuses recorded for a commit
```

### Why `simplex ci` exists (local CI vs GitHub Actions)

`simplex ci` (`src/utils/agent_skills/local_ci.py`) was built specifically so you do **not** have
to run CI on GitHub Actions. Because this repo is private, automatic GitHub Actions runs burn
billed Actions minutes (macOS runners bill at 10× and Windows at 2× — roughly 130 billed minutes
per push). Instead, each machine runs the same verification suite locally for free and optionally
posts a single free commit status (`local-ci/linux`, `local-ci/macos`, or `local-ci/windows`) via
`gh` so your other machines can see the pass/fail mark.

**What `simplex ci` actually runs locally** (against a clean detached clone of `HEAD` in a temp
folder, with live session env vars and `HERMES_HOME` stripped so local config or databases never
leak into the run):

1. **`ruff check .`** — lints the fresh clone.
2. **`pytest`** — runs the full test suite (parallel via `pytest-xdist` `-n auto` when installed)
   against the clone's `src/` via `PYTHONPATH` without reinstalling packages.
3. **Bare-clone onboarding check** — invokes both the Claude Code `session_digest.py --hook` and
   the real `.agents/hooks.json` Antigravity `SessionStart` command on the uninitialized clone,
   verifying that empty hook-created DBs emit `ONBOARDING INCOMPLETE` (never "lost config") and
   that `simplex doctor` exits non-zero classifying it as a `fresh clone`.
4. **`--bootstrap` (opt-in)** — mirrors the cloud `bootstrap` job in a second fresh clone: runs
   `scripts/bootstrap.sh --machine C1 --no-cron --stay-on-branch` twice (proving idempotency),
   verifies `doctor.py` is healthy, confirms both `.claude/settings.json` and `.agents/hooks.json`
   resolve the venv interpreter, checks `simplex agents sync --check`, tests
   `scripts/setup_cron.sh --print` on macOS/Linux, and runs `scripts/readiness_check.sh` (adding,
   switching on, clearing, and cleaning a fixture project).
5. **Local record + free status post** — saves the run log under `database/ci/` and posts
   `local-ci/<os>` to GitHub via the free commit-status API (`simplex ci report` reposts a saved
   record; if `gh` is missing or offline, it prints a `WARN` and never fails the local run).

| | `simplex ci` (local — default) | `.github/workflows/ci.yml` (GitHub Actions) |
|---|---|---|
| **Where it runs** | Locally on your own machine (fresh temp clone) | GitHub-hosted cloud runners (`ubuntu`, `macos`, `windows`) |
| **Trigger** | Run on demand (`simplex ci` / `simplex ci --bootstrap`), e.g. before pushing | Manual button only (`workflow_dispatch`, never runs on push) |
| **Cost** | **Free** (0 Actions minutes; status post uses GitHub's free commit-status API) | **Billed** on private repos (~130 billed min/run across macOS 10× + Windows 2×) |
| **Checks run** | `ruff`, `pytest`, bare-clone hook + doctor check; `--bootstrap` adds double `bootstrap.sh`, venv hook probe, `agents sync --check`, and `readiness_check.sh` | Same `test` + `bootstrap` jobs across Linux, macOS, and Windows on Python 3.10 and 3.12 |
| **When to use** | Everyday brain development and pre-push verification | Occasional manual check of an OS or the Python 3.10 floor you don't have locally |
