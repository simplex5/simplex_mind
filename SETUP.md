# SETUP.md — simplex_mind Setup

simplex_mind is the **brain repo** that sits alongside your project repos. It provides persistent
memory, ticket tracking, conversation history, and a response summary protocol.

- **Every OS:** follow [Initialize](#initialize-macos-linux-windows) below: one script,
  `scripts/bootstrap.sh`, does the setup.
- **Windows:** first install the [Prerequisites in SETUP-WINDOWS.md](SETUP-WINDOWS.md#prerequisites)
  (Git for Windows, Python with the py launcher, Claude Code), then follow the same Initialize in
  **Git Bash**. SETUP-WINDOWS.md says what differs there.

## Your Behavior

Do not assume the user is right. Think critically about every request. Keep descriptions short.
Before acting on any non-trivial request, restate your understanding in plain language.

---

## Detection: which state is this checkout in?

The SessionStart digest and `doctor.py` classify the checkout (`doctor.classify_onboarding`):

| State | How it is recognised | What to do |
|---|---|---|
| **Onboarded** | `database/config.json` has `"onboarding_complete": true` | Normal session start (CLAUDE.md / AGENTS.md) |
| **Fresh clone** | no config, no `projects.yaml`, no recorded tickets or memory | Digest prints `ONBOARDING INCOMPLETE` → run **Initialize** |
| **Lost config** | no config, but `projects.yaml` or recorded tickets/memory exist | Run `python3 src/utils/agent_skills/init.py --mark-onboarded`; do **not** re-onboard |

Empty database files do **not** count as an established machine: the session hooks create
`hooks.db`, `tickets.db` and the simplex_mind memory store `database/memory.db` the moment Claude Code opens a fresh clone
(SIMP-L3-002: that used to misread a brand-new Mac as "lost config").

---

<a id="initialize-macos--linux"></a>
## Initialize (macOS, Linux, Windows)

The whole setup is one idempotent script, `scripts/bootstrap.sh`, the same on every OS. Safe to
re-run: every step checks before it acts, so a re-run repairs a half-finished setup.

### What the user does

On Windows, install [SETUP-WINDOWS.md's Prerequisites](SETUP-WINDOWS.md#prerequisites) first and
type everything below in **Git Bash** (Claude Code runs its commands and hooks in it too).

```bash
git clone <simplex_mind repo URL> ~/projects/simplex_mind
cd ~/projects/simplex_mind
claude            # then type: initialize
```

### What the agent does when the user says "initialize"

Do these in order. Do **not** create tickets or memory entries before step 3 finishes: ticket
creation refuses without a machine ID, and recorded memory would make the checkout look
established.

**Step 1 — Ask two questions** (one question round, each explained in plain words):

1. **Machine ID**: one letter + number, unique across every computer the user runs simplex_mind
   on (`L1` = laptop 1, `D1` = desktop 1). It is stamped into every ticket ID
   (`SIMP-L1-001`) so tickets from different machines never collide. Ask which IDs their
   other machines already use.
2. **Scheduled jobs** (recommended yes; cron, or Task Scheduler on Windows): every 5 min,
   backfill conversation history (the Stop hook already captures it; this catches crashed
   sessions). Sundays 04:30, a local memory-sweep proposal. Transcripts stay on this machine;
   see [PRIVACY.md](PRIVACY.md).

**Step 2 — Check the machine** (skip what the script will report anyway):

```bash
git --version && uname -s
```

**Step 3 — Run the installer** with the answers:

```bash
scripts/bootstrap.sh --machine L1                  # scheduled jobs: yes
scripts/bootstrap.sh --machine L1 --no-cron        # scheduled jobs: no
```

On Windows the agent runs the same line in Git Bash (Claude Code's own shell there).

It prints nine numbered steps:

| # | Step | What it does |
|---|---|---|
| 1 | git branch | a fresh clone lands on `master`; switches to **`develop`**, the working branch (`--stay-on-branch` skips this) |
| 2 | Python ≥ 3.10 | finds one: `python3.13` … `python3`, Homebrew, `/usr/local/bin`; on Windows through the py launcher (`py -3.13` … `py -3`), never a bare `python3`; `--python PATH` overrides |
| 3 | venv | `venv/` + `requirements.txt` + `requirements-dev.txt` + editable install (`simplex` CLI); the interpreter is `venv/bin/python`, on Windows `venv/Scripts/python.exe` |
| 4 | projects.yaml | local, gitignored: `machine: <ID>` and `projects: {}` |
| 5 | git identity | repo-local `simplex5 <dev@simplex5.com>` unless this repo already has one (`--git-name/--git-email`); the global identity is never touched |
| 6 | databases | `init.py`: `database/memory.db` (simplex_mind's memory store), `tickets.db`, `conversation_history.db`, `logs/` |
| 7 | embedding model | loads the memory system's embedding model once through `memory/embed_memory.py`, so the first run downloads it (about 130 MB, needs internet) here rather than in the first memory-recall hook; a failure is a `WARN` and setup continues |
| 8 | scheduled jobs | `scripts/setup_cron.sh`: one managed block in the user's crontab; other entries untouched. On Windows `scripts/setup_windows_tasks.ps1` registers per-user Task Scheduler tasks |
| 9 | verify | marks onboarding complete, then runs `doctor.py` |

**Success:** the output ends with `RESULT: HEALTHY with 1 warning(s)`, then `simplex_mind is initialized on machine L1.` and a `Next:` line with two continuation lines, exit code 0. The warning (`memory sweep: never run`) is expected on a new machine. A second, `claude code: verified against <version>, installed <newer>`, appears when the installed Claude Code is newer than `CLAUDE_CODE_VERIFIED_VERSION` in `src/utils/agent_skills/_common.py`; it is a warning, not a failure.
**Failure:** a `bootstrap: FAILED — …` line naming the fix; see
[Troubleshooting](#troubleshooting). Fix it and re-run the same command.

**Step 4 — Restart Claude Code.** Tell the user to quit and start `claude` again in the repo.
The branch switch changed CLAUDE.md, and the hooks and digest must start from the new state.
After the restart the digest has no `ONBOARDING INCOMPLETE` line.

**Step 5 — Offer the projects.** Ask whether the user has a project to track:
a new one is registered with [Add a project](#add-a-project); one already used on another
machine (its repo carries its ref file) with
[Use an existing project on this machine](#use-an-existing-project-on-this-machine). Brain-only
is a complete setup; projects can be added any time.

### What bootstrap.sh runs (manual equivalent)

For transparency, or for an agent that cannot run the script:

```bash
git checkout develop                                     # fresh clones land on master
python3.12 -m venv venv                                  # any Python >= 3.10
venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .
printf 'machine: L1\nprojects: {}\n' > projects.yaml     # local, gitignored
git config --local user.name simplex5 && git config --local user.email dev@simplex5.com
venv/bin/python src/utils/agent_skills/init.py
venv/bin/python src/utils/agent_skills/memory/embed_memory.py --content warm-up   # downloads the embedding model once
scripts/setup_cron.sh                                    # or skip cron
venv/bin/python src/utils/agent_skills/init.py --mark-onboarded
venv/bin/python src/utils/agent_skills/doctor.py
```

On Windows (Git Bash): `py -3.12 -m venv venv`, `venv/Scripts/python.exe` wherever the lines say
`venv/bin/python`, and `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1`
instead of `scripts/setup_cron.sh`.

### Which Python runs the tools

- **Hooks** run `venv/bin/python` when it exists and fall back to `python3`
  (`.claude/settings.json`, SIMP-L3-003); on Windows `venv/Scripts/python.exe`, else `py`.
- **Cron** runs `venv/bin/python`; the Windows scheduled tasks run `venv/Scripts/pythonw.exe`.
- **The agent's own commands:** CLAUDE.md and AGENTS.md write tool commands as `python3 …`.
  On macOS/Linux, run them as `venv/bin/python …`, on Windows as `venv/Scripts/python.exe …`. Claude Code's shell does not activate the
  venv, and system `python3` lacks the requirements: on macOS it may be Apple's 3.9.
- **You, in a terminal:** `source venv/bin/activate`, then `python` and `simplex` are the
  venv's.

### What the repo's settings change in Claude Code

The committed `.claude/settings.json` does three things in every Claude Code session started
in this repo, on every platform:

- **Agent guard.** A PreToolUse hook (`agent_guard.py`) refuses a subagent launch that sets
  its own model or effort, and a launch of an agent type that has no definition file
  (`Explore`, `Plan` and `claude-code-guide` excepted). The refusal reads
  `[agent-guard: refused launch of '<type>': no-definition-file]`: use a type the refusal
  lists, or add a definition file for it under `.claude/agents/` or `~/.claude/agents/`.
  A launch that names a report file Claude Code refuses a subagent to write (a `.md` name starting
  with `report`, `summary`, `findings` or `analysis`, in the prompt or in a brief file it names) reads
  `[agent-guard: refused launch of '<type>': report-name]`, and such a Write by a subagent reads
  `[agent-guard: refused a write by '<type>' to a report name Claude Code refuses]`: rename the file
  to the safe name the refusal gives (`out-` + the name) and launch again (SIMP-D1-196).
  `venv/bin/simplex agents --refused` shows what was refused. Once several projects are
  generated (`simplex project use`), every session lists each project's `<project>--<name>`
  agents and skills, and the guard refuses another project's: the refusal reads
  `[agent-guard: refused skill '<project>--<name>': it belongs to project <project>, this session works in <other>]`
  (`agent` for an agent; `this session has no project (branch mode)` in a branch-mode session,
  which uses none). Start a session in that project (`simplex project use <project>`, then a fresh
  `claude`; or `! simplex project use <project>` inside the open session, then `/clear`) to use it. A refused skill is not a launch, so `simplex agents` does not list it.
- **Superpowers switched off.** The file sets `"superpowers@claude-plugins-official": false`:
  the brain has its own delegated-work procedure, so that plugin's skills are missing in
  sessions started here. Expected; nothing to fix.
- **Scratch folder.** Delegated work keeps its papers (briefs, reports, review diffs) in
  `<repo>/.work/<TICKET-ID>/`, inside the repository the ticket belongs to; `.work/` is in
  `.gitignore`, and a project needs the same line before its first folder is made (the tool
  refuses otherwise and says so). The folder is created on first use, the settings allow
  reads and edits under `~/projects/**/.work/`, and nothing cleans it. To put every folder
  under one root instead, set `"work_dir": "<path>"` in `database/config.json`.

<a id="troubleshooting-macos--linux"></a>
### Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `no Python >= 3.10 found (python3 = /usr/bin/python3 …)` | macOS: `/usr/bin/python3` is Apple's Xcode Python 3.9 | `brew install python@3.12` (or the python.org installer), re-run |
| `no Python >= 3.10 found through the py launcher` | Windows: no python.org Python, or its py launcher was left out | install it per [SETUP-WINDOWS.md Prerequisites](SETUP-WINDOWS.md#prerequisites), open a new Git Bash, re-run |
| `could not create the venv` / `ensurepip is not available` | Debian/Ubuntu split `venv` into a package | `sudo apt install python3-venv` (or `python3.12-venv`), re-run |
| `externally-managed-environment` from pip | PEP 668: system pip refuses installs | Never pip-install into system Python; use the venv (`bootstrap.sh` does) |
| `setup_cron: 'crontab' not found` | minimal Linux without cron | Debian/Ubuntu `sudo apt install cron && sudo systemctl enable --now cron`; Fedora/Arch `cronie` + `crond`; re-run `scripts/setup_cron.sh` |
| `WARN scheduled tasks not registered` | Windows: PowerShell or Task Scheduler refused (the lines above it say why) | fix that, then `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1` |
| `ModuleNotFoundError: No module named 'yaml'` under a response | a hook ran system `python3` (`py` on Windows): no `venv/` yet, or an old checkout | run `scripts/bootstrap.sh`, restart Claude Code |
| cron jobs never write `logs/conversation_ingest.log` on macOS | the repo sits in a privacy-protected folder (`~/Documents`, `~/Desktop`, iCloud) that `cron` may not read | keep the repo outside those folders (e.g. `~/projects/`), or grant `/usr/sbin/cron` Full Disk Access |
| `on master with uncommitted changes` | the branch switch would carry local edits | commit/stash them, or `--stay-on-branch` |
| `projects.yaml already says machine: X` | re-run with a different ID | IDs are permanent per machine (ticket IDs depend on them); re-run with `--machine X` |
| Hugging Face "unauthenticated requests" warning | first-run model download | expected; no token needed |
| `simplex cost` prints `ERROR: this conversation_history.db was last written before the token measure` | the checkout was updated from before 2026-10-13 and has not ingested since | `venv/bin/simplex history ingest --force` once (it also makes the stored token figures of transcripts still on disk exact; it re-reads every transcript on disk, so sessions removed with `simplex history purge` come back unless their JSONL files were deleted) |

Remove the cron jobs: `scripts/setup_cron.sh --remove`. Show what would be installed:
`scripts/setup_cron.sh --print`. Windows: the remove line is in the header of
`scripts/setup_windows_tasks.ps1`.

Statusline (optional, not installed by `bootstrap.sh`): `cp scripts/statusline.sh ~/.claude/statusline.sh`, then add `"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}` to `~/.claude/settings.json`. After pulling a change to the script, copy it again. PRIVACY.md says what it reads and sends.

---

## Add a project

A project is a separate repo the brain tracks, with its own ticket prefix and one ref file. Under the project layer
(SIMP-D1-139) it has **no simplex_mind branch**: everything project-specific lives in the project's own repo, and
`master` and `develop` stay project-free (CLAUDE.md guardrails).

**Step 0 — Ask for the project path** (e.g. `~/projects/my-project`) and read its existing
`CLAUDE.md` / `AGENTS.md`, if any, before welcoming the user, so you know the project. Then ask
how to integrate the simplex_mind protocol with that file:
  1. Integration discussion (walk through together)
  2. Append (add the agent-protocol sections below to the existing file)
  3. Replace (use the simplex_mind template; original saved as a backup)
  4. Custom

**Step 1 — Project basics:** name, one-line description, tech stack.

**Step 2 — Ticket prefix:** 3–5 uppercase letters (`CORN`, `FLUX`, `EGG`); validate it.

**Step 3 — Register it** (writes the local `projects.yaml` entry with no `branch:`, and creates the ref file,
`simplex-systems.md` and the project's ticket database in its folder when they are missing; it never makes a brain
branch and never commits). `--ref-file` names the ref file when it is not `CLAUDE.md.ref`; a path starting with `~` is
kept as typed, any other is written absolute:

```bash
venv/bin/simplex project add my-project --path ~/projects/my-project --prefix PROJ
```

It prints what it wrote or kept, a WARN when the folder is not a git repo or does not ignore `database/`, and the
`git -C … add … && git -C … commit …` line for step 9.

The rest of the onboarding runs in this same session, which still has no project: give the ticket tools
`--target my-project` and `memory_write.py` `--scope my-project`. Create the first ticket for the onboarding work
itself before editing files.

Expected, do not act on it: the ticket gate in this session checks the brain's own tickets, so the first edit in
the project folder may show one `[ticket-gate: …]` warning although the onboarding ticket exists in the project's
database. Do not create a SIMP ticket for it.

**Step 4 — Project goals:** top 1–3 goals, one sentence each.

**Step 5 — Existing code check.** If the project has source code:
(a) auto-summarise it into memory, (b) learn as we go, or (c) the user briefs you.

**Step 6 — Seed memory** with name, description, goals and stack via `memory_write.py --scope my-project`.
Systems the project ships go in its `simplex-systems.md`, which the digest reads while the project is active.

**A computer that already has memories in the combined file** (before SIMP-D1-180): run `simplex memory split` once to see the plan, then `simplex memory split --apply`; run `simplex memory split` before pulling a commit_db project on that computer. When that project's store has already arrived through a pull, the split merges this computer's memories of that project into it (the table says `merged`). A project with `commit_db: true`: after cloning it, run `simplex project db setup <name> --apply` on this computer.

**Step 7 — Fill in the ref file** (`<project>/CLAUDE.md.ref`, or the name `--ref-file` gave; step 3 wrote a
template; `ref_file` names it).

> **Write it agent-agnostic.** `ref_file` is a single key, so this one file is read by *every*
> agent: Claude Code, Codex, Cursor, Windsurf. The name is conventional, not functional; do
> not create a second per-agent ref file, and note that nothing supports one.
>
> Put project **facts** here: paths, git rules and branch names, tech stack and versions,
> engine/meta-file handling, ticket prefix, testing conventions. Those are true whichever agent
> reads them.
>
> **If the project genuinely needs agent-specific workflow, fence it under a heading naming the
> agent** (e.g. `## Claude Code only — subagent delegation`), so other agents skip it rather
> than attempting instructions for tools they lack. Unfenced agent-specific instructions are the
> defect: an agent that cannot follow them will either fail trying or discard the whole file.

**Step 8 — Its own agents, skills, hooks or MCP servers** (only when it needs them): a `simplex.yaml` in the project
repo declares them (docs/project-layer-spec.md section 3); `simplex project use` generates them as
`<project>--<name>`. Without one the project uses the brain's `project-implementer-<size>` (S, M or L, from the ticket).

**Step 9 — Commit in the project's repo** with the line step 3 printed (native git there). Pushing follows the ref
file's `- Pushing:` line, which step 3 wrote as `- Pushing: the user's` (you push). The other values are
`- Pushing: allowed after the user says yes` (an agent may push an ordinary branch to origin once you say yes in
that session) and `- Pushing: never (<reason>)` (nobody pushes it). The push guard denies an agent's push the line
does not allow, and every force-push, delete, `--all` and push to a remote other than `origin`.

**Step 10 — Switch it on:** `venv/bin/simplex project use my-project`, then start a fresh `claude`; or, inside a
running session, `! venv/bin/simplex project use my-project`, then `/clear` (a tab keeps its project across `/clear`,
so the command run in another terminal changes only what new sessions start on).

**Step 11 — Verify:** `venv/bin/python src/utils/agent_skills/doctor.py` → `RESULT: HEALTHY` (warnings allowed); the
new session's digest shows `Project: my-project` and `[ref-file: … injected — N lines]`.

### Use an existing project on this machine

For a project already on the project layer elsewhere (its repo holds its ref file and `simplex-systems.md`, maybe a
`simplex.yaml`): clone its repo, then run step 3 with its path, its **existing** prefix and, when its ref file is not
`CLAUDE.md.ref`, `--ref-file <its ref file>` (the files there are kept; only the entry and a ticket database are
added), then step 10. Its tickets on other machines stay in their own databases; ticket ids carry the machine's
segment, so they never collide.

The project's files travel between machines only through its repo:
- Pull the project repo (`git -C <path> pull`) before a step that touches it.
- Push per its ref file's `- Pushing:` line: `the user's` (you push), `allowed after the user says yes` (an agent
  may push once you say yes) or `never (<reason>)` (nobody pushes it). `simplex doctor`'s `project repos` line lists
  unpushed commits.
- The ticket database stays on its machine.

---

## Python Virtual Environment

`scripts/bootstrap.sh` creates and maintains `venv/` (re-running it repairs one). To rebuild it by hand on macOS/Linux:

```bash
rm -rf venv
python3.12 -m venv venv          # any Python >= 3.10, never Apple's /usr/bin/python3 (3.9)
venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .
source venv/bin/activate         # optional: puts `python` and `simplex` on PATH in this terminal
# Optional extras: venv/bin/pip install openai rank_bm25
```

Windows (Git Bash): the same lines with `py -3.12 -m venv venv` and `venv/Scripts/python.exe` in place of
`venv/bin/python`; `source venv/Scripts/activate` activates it.

---

## Agent Protocol (paste into CLAUDE.md or AGENTS.md)

```markdown
## Agent Protocol

See [`AGENT_PROTOCOL.md`](AGENT_PROTOCOL.md) for the full specification. Key tools in `src/utils/agent_skills/`:

- **Memory**: `memory/memory_write.py` (`--supersedes`, `--authored`; near-duplicate guard), `memory/memory_read.py` (`--id` shows the supersede chain), `memory/hybrid_search.py`, `memory/memory_sync.py`, `memory/session_digest.py`, `memory/memory_retire.py` + `memory/memory_restore.py` (soft retire / reverse — nothing is deleted)
- **Tickets**: `tickets/ticket_create.py`, `tickets/ticket_list.py`, `tickets/ticket_read.py`, `tickets/ticket_update.py`, `tickets/ticket_merge.py` (fold a ticket into the one it belongs to)
- **Conversation**: `conversation/conversation_ingest.py`, `conversation/conversation_read.py`, `conversation/conversation_purge.py` (retention — see PRIVACY.md)
- **Git**: `git_commit.py` — `init`, `status`, `commit`, `diff`, `merge-master` (develop → master with the develop-only `testing/` tree stripped)
- **Review rounds**: `checklist_new.py`, `checklist_complete.py`, `checklist_audit.py` — every user-facing change ships with a checkbox checklist under `testing/<date>/`; the ticket tool refuses to close a `--user-facing` ticket without the checklist and the user's marks (SIMP-D2-080)
- **Distiller**: `memory/distiller.py` — manual `simplex distill`; summaries + memory candidates, nothing written without `--approve`
- **Memory sweep**: `memory/memory_sweep.py` — weekly `simplex memory sweep`; deterministic retire proposal, nothing retired without `--approve`; `memory/memory_restore.py` reverses a retirement
- **Setup**: `scripts/bootstrap.sh` — one-command, idempotent initialize on macOS, Linux and Windows (Git Bash) (venv, projects.yaml, identity, DBs, cron or Task Scheduler, doctor); `scripts/setup_cron.sh` — managed crontab block (`--print`, `--remove`); `scripts/setup_windows_tasks.ps1` — the Task Scheduler tasks
- **Init**: `init.py` — creates the `database/` directory, SQLite schemas, `MEMORY.md`, and `database/config.json` (local, untracked); `--mark-onboarded` sets onboarding complete
- **Doctor**: `doctor.py` — 30 health checks, exit 1 when degraded; `--status` compact page
- **Backup**: `backup_db.py` — SQLite online-backup of all persistent DBs to `database/backups/` (hooks.db excluded — regenerable runtime state)
- **CLI**: the venv's `simplex` command fronts the ticket/memory/history/health/backup/checklist/distill/digest/init/bench/review-package/agents/cost tools (`simplex --help`); activate the venv first, or call it by path; git tools are script-path only; script paths stay canonical
```

---

## Response Summary (paste into CLAUDE.md or AGENTS.md)

````markdown
## Response Summary

End **every** reply to the user with this footer, also when nothing changed. A subagent's reply to
the agent that launched it carries none. The footer is a fenced code block:

```
---
current mode: quick (default) - I build it now, you try it, your word closes it.
  instruction:
    to change mode: start your message with one of these words and its colon, like  careful: fix the login
      careful: your task is reviewed with a checklist (old simplex_mind workflow)
      debug: claude finds the cause and shows you before changing anything
      talk: answer only, no changes
status:
  branch: on develop / created feature/PROJ-L1-NNN
  commit: <message> / no commit - <reason>
  ticket: created <ID> / updated <ID> / no ticket - <reason>
  db: wrote memory <ID> / updated ticket db / no db write - <reason>
  rules: read 220, 310
  checklist: <path> awaiting your marks
  notes: <warnings, deferred items>
```

- **current mode** is one of:
  - `quick (default) - I build it now, you try it, your word closes it.` Typed by the user:
    `quick (you typed it) - ...`.
  - `careful (you typed it) - an agent builds it, reviewed from size M up, with a checklist when you would see the change.` Raised by
    you: `careful (raised by claude: <which of the four kinds>) - ...`. Asked for inside a
    sentence: `careful (you asked for it for this task) - ...`. A raise shows here from the reply
    that announces it, also when that reply only asks a question; never only in `notes`.
  - `debug (you typed it) - I find the cause and show you before changing anything.`
  - `talk (you typed it) - answer only, no changes.`
- **instruction** opens with the `to change mode` line word for word, then lists the three modes
  that are not the current one, with these words: `quick: claude builds it now, you try it, your
  word closes it`, `careful: your task is reviewed with a checklist (old simplex_mind workflow)`,
  `debug: claude finds the cause and shows you before changing anything`, `talk: answer only, no changes`.
- **status:** a turn that wrote nothing anywhere has the single line `status: nothing changed`,
  followed only by an indented `rules` line when one is due, never by `notes`.
  Otherwise `branch`, `commit`, `ticket` and `db` always appear, each in its "no ... - <reason>"
  form when that part did nothing.
- **db:** a turn with a user decision, correction or preference, or a new or changed system, cites
  the memory id written this turn. `no db write` is valid only when none of those occurred.
- `rules` appears only when a rule file was read this turn, and lists the ids. Work a row covers
  with no `rules` line that session is a skipped read.
- `checklist` appears only when one was written or is pending this turn; `notes` only for
  something actionable or surprising.
- One sentence per line.
````

---

## Guardrails (paste into CLAUDE.md or AGENTS.md)

```markdown
## Guardrails — Learned Behaviors

- Always check `src/utils/agent_skills/manifest.md` before writing a new script.
- Create a ticket before any file edits — no exceptions. Machine-enforced by the PreToolUse ticket-gate (`tickets/pretooluse_gate.py`): a warn-once demand is injected when a file edit starts with no open/in_progress/pending_user_verification ticket created or touched this session. Branching is conditional (see Branching Workflow).
- When branching, always branch from the current working branch.
- Each verification step in a plan names the exact command to run and the output that shows success; reading files and diffs verifies a docs-only change only.
- A change updates, without asking, the documents that describe what it changes: the other instruction file (`AGENTS.md` for `CLAUDE.md` and the reverse) where it carries the same passage, `src/utils/agent_skills/manifest.md` and `database/memory/systems.md`. Before updating any other documentation file that is not the subject of the task (README.md, the SETUP files, PRIVACY.md, HUMAN_INSTRUCTIONS.md, AGENT_PROTOCOL.md, `database/ARCHITECTURE.md`), ask the user.
- When improving a file that has siblings (the `-s/-m/-l` variants of one agent, a template and the files made from it), identify all of them and say which change and which stay. The size variants of one agent change together (`tests/test_agent_definitions.py` requires one body); a generated `<project>--` agent or skill is changed in the project's manifest or role file it is built from; a sibling in a project's own repo is updated only on the user's word.
- Keep framework tools generic. Domain-specific knowledge belongs only in the project's own repo: its ref file, its `simplex.yaml` manifest and role files, its PRD.
- Update `database/memory/systems.md` when creating, removing, or significantly changing a system.
- Plans must include a Maintenance section listing: ticket ID, branch decision (stay or create), and commit strategy.
- `projects.yaml` is local config (gitignored). Never commit it. The active project is the local `active_project` setting in `database/config.json` when set (`simplex project use <name>` / `--clear`), otherwise the current simplex_mind git branch (branch mode: `git checkout <branch>`).
- `database/config.json` is local onboarding/config state (gitignored). Never commit it — a committed config made every fresh clone skip onboarding (SIMP-D2-021).
- Protocol changes to shared instruction files land on develop and merge to master once verified; project branches then merge from master.
- A user-facing change without a checklist is not done: `--user-facing` on the ticket, `checklist_new.py`, park at `pending_user_verification`, close only on the user's returned marks (the ticket tool denies every other path — SIMP-D2-080).

*(Add new guardrails as mistakes happen. Keep this at 15 items or fewer.)*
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
| `consider:` | consideration | Seen on placeholder content; may matter once it is replaced |
| `question:` | — (none) | Just asking — no work tracked |
```
