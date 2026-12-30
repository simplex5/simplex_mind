# SETUP.md — simplex_mind Setup

simplex_mind is the **brain repo** that sits alongside your project repos. It provides persistent
memory, ticket tracking, conversation history, and a response summary protocol.

- **Every OS:** follow [Initialize](#initialize-macos-linux-windows) below: one script,
  `scripts/bootstrap.sh`, does the setup.
- **Windows:** first install the [Prerequisites in SETUP-WINDOWS.md](SETUP-WINDOWS.md#prerequisites)
  (Git for Windows, Python with the py launcher, your AI CLI), then follow the same Initialize in
  **Git Bash**. SETUP-WINDOWS.md says what differs there.

## Your Behavior

Do not assume the user is right. Think critically about every request. Keep descriptions short.
Before acting on any non-trivial request, restate your understanding in plain language.

---

## Detection: which state is this checkout in?

The SessionStart digest and `doctor.py` classify the checkout (`doctor.classify_onboarding`):

| State | How it is recognised | What to do |
|---|---|---|
| **Onboarded** | `database/config.json` has `"onboarding_complete": true` | Normal session start (AGENTS.md / CLAUDE.md) |
| **Fresh clone** | no config, no `projects.yaml`, no recorded tickets or memory | Digest prints `ONBOARDING INCOMPLETE` → run **Initialize** |
| **Lost config** | no config, but `projects.yaml` or recorded tickets/memory exist | Run `python3 src/utils/agent_skills/init.py --mark-onboarded`; do **not** re-onboard |

Empty database files do **not** count as an established machine: the session hooks create
`hooks.db`, `tickets.db` and the simplex_mind memory store `database/memory.db` the moment a hooked
CLI (Antigravity CLI, Claude Code, or Hermes Agent) opens a fresh clone
(SIMP-L3-002: that used to misread a brand-new Mac as "lost config").

---

<a id="initialize-macos--linux"></a>
## Initialize (macOS, Linux, Windows)

The whole setup is one idempotent script, `scripts/bootstrap.sh`, the same on every OS. Safe to
re-run: every step checks before it acts, so a re-run repairs a half-finished setup.

### What the user does

On Windows, install [SETUP-WINDOWS.md's Prerequisites](SETUP-WINDOWS.md#prerequisites) first and
type the setup commands below in **Git Bash**.

```bash
git clone <simplex_mind repo URL> ~/projects/simplex_mind
cd ~/projects/simplex_mind
agy               # or your AI CLI (e.g. claude, hermes) — then type: initialize
```

If you start `hermes` in `~/projects/simplex_mind` and type `initialize`, `scripts/bootstrap.sh`
wires Hermes automatically (`HERMES_SESSION_ID` is detected; `--no-hermes` skips it) — then
restart `hermes`. If another CLI already initialized the brain, wire Hermes once with
`venv/bin/python scripts/hermes_setup.py --apply` (Windows Git Bash:
`venv/Scripts/python.exe scripts/hermes_setup.py --apply`). See
[docs/hermes-setup.md](docs/hermes-setup.md).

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
scripts/bootstrap.sh --machine L1 --hermes         # also wire Hermes outside a Hermes session
```

On Windows the agent runs the same line in Git Bash (or via `bash` from PowerShell). Inside a
Hermes session (`HERMES_SESSION_ID` set), `bootstrap.sh` runs `scripts/hermes_setup.py --apply`
automatically in step 9 (`--no-hermes` skips it).

It prints ten numbered steps:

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
| 9 | Hermes wiring | optional: runs `scripts/hermes_setup.py --apply` automatically when `HERMES_SESSION_ID` is set or `--hermes` is passed (`--no-hermes` skips; no-op outside Hermes sessions; warns and continues if Hermes `config.yaml` is missing) |
| 10 | verify | marks onboarding complete, runs memory tree upkeep, then runs `doctor.py` |

**Success:** the output ends with `RESULT: HEALTHY with N warning(s)`, then `simplex_mind is initialized on machine L1.` and a `Next:` line with two continuation lines, exit code 0. One warning (`memory sweep: never run`) is expected on a new machine. `local ci: gh not found / not logged in` appears until `gh auth login` has run (only `simplex ci` needs it). Each is a warning, not a failure.
**Failure:** a `bootstrap: FAILED — …` line naming the fix; see
[Troubleshooting](#troubleshooting). Fix it and re-run the same command.

**Step 4 — Restart your AI CLI.** Tell the user to quit and start their CLI session again in the repo.
The branch switch updated `AGENTS.md` / `CLAUDE.md`, and the hooks and digest must start from the new state.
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
venv/bin/python scripts/hermes_setup.py --apply          # optional: Hermes Agent only (auto-run when HERMES_SESSION_ID is set or --hermes is passed)
venv/bin/python src/utils/agent_skills/init.py --mark-onboarded
venv/bin/python src/utils/agent_skills/doctor.py
```

On Windows (Git Bash): `py -3.12 -m venv venv`, `venv/Scripts/python.exe` wherever the lines say
`venv/bin/python`, and `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1`
instead of `scripts/setup_cron.sh`.

### Which Python runs the tools

- **Hooks** run `venv/bin/python` when it exists and fall back to `python3`
  (`.agents/hooks.json` via `antigravity_hooks.py`, and `.claude/settings.json`, SIMP-L3-003);
  on Windows `venv/Scripts/python.exe`, else `py`.
- **Cron** runs `venv/bin/python`; the Windows scheduled tasks run `venv/Scripts/pythonw.exe`.
- **The agent's own commands:** `AGENTS.md` and `CLAUDE.md` write tool commands as `python3 …`.
  On macOS/Linux, run them as `venv/bin/python …`, on Windows as `venv/Scripts/python.exe …`.
  Agent tool shells do not activate the venv, and system `python3` lacks the requirements: on
  macOS it may be Apple's 3.9.
- **You, in a terminal:** `source venv/bin/activate`, then `python` and `simplex` are the
  venv's.

### What the repo's hook and agent settings change

`.agents/` (Antigravity CLI), `.claude/settings.json` (Claude Code), and optional
`scripts/hermes_setup.py --apply` (Hermes Agent) wire the same brain rules in sessions started in
this repo, on every platform:

- **Antigravity CLI (`.agents/`).** `.agents/hooks.json` runs all 15 brain hooks (including
  `quick_loop_guard.py`) across `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, and
  `Stop` via `src/utils/agent_skills/antigravity_hooks.py` (cross-platform `cmd /c` on Windows,
  `sh -c` on macOS/Linux). Root `SessionStart` injects project ref files `<= 46,080` UTF-8 bytes
  inline as Step 1 of a 2-step `injectSteps` payload for prefix caching, and `agy_tab` in
  `database/hooks.db` persists each tab's active project across `/clear` and `/resume`.
  `.agents/skills.json` exposes `.claude/skills/` directly with zero duplication.
  `simplex agents sync` generates `.agents/agents/*.md` from `.claude/agents/*.md` +
  `.agents/model_map.json` (pinning exact display models via `[Antigravity Model: <name>]` enforced
  on `invoke_subagent`, with local per-machine overrides in gitignored
  `.agents/model_map.local.json`) and generates `.agents/rules/agents-overflow-*.md` (<24,000 B) so
  `AGENTS.md` is never silently truncated. `.agents/custom/trinity.md` + `simplex trinity` provide
  an optional Antigravity-only read-only sparring partner on `Claude Opus 5.5 (High)`.
- **Hermes Agent (optional, `.hermes/` + `~/.hermes/`).** `scripts/bootstrap.sh` runs
  `scripts/hermes_setup.py --apply` automatically when started inside Hermes (`HERMES_SESSION_ID`)
  or with `--hermes` (`--no-hermes` skips it); on an already-initialized checkout, run
  `venv/bin/python scripts/hermes_setup.py --apply` (Windows:
  `venv/Scripts/python.exe scripts/hermes_setup.py --apply`). That wires `~/.hermes/config.yaml`
  hooks (through
  `src/utils/agent_skills/hermes_bridge/` adapters), links the `simplex` delegation plugin
  (`~/.hermes/plugins/simplex`), and links the TUI statusline widget
  (`~/.hermes/tui-widgets/simplex.mjs`). `simplex agents sync` also keeps `.hermes/agents/*.md` in
  sync from `.claude/agents/*.md` and `.hermes/model_map.json` (with optional gitignored
  `.hermes/model_map.local.json` overrides), and `.hermes/skills/` holds the Hermes-tailored skill
  copies. `simplex doctor` reports `hermes: not wired (optional)` until you run `--apply`. See
  [docs/hermes-setup.md](docs/hermes-setup.md) and [docs/HERMES-GAPS.md](docs/HERMES-GAPS.md).
- **Agent guard.** A PreToolUse hook (`agent_guard.py`, or `hermes_bridge/delegate_adapter.py` on
  Hermes) refuses a subagent launch that breaks model/effort pinning (on Antigravity CLI,
  `antigravity_hooks.py` enforces exact `[Antigravity Model: <name>]` matching on `invoke_subagent`),
  and a launch of an agent type that has no definition file (`Explore`, `Plan`, `claude-code-guide`,
  `browser`, and `image-generator` excepted; definition files live under `.agents/agents/`,
  `.claude/agents/`, and `.hermes/agents/`). The refusal reads
  `[agent-guard: refused launch of '<type>': no-definition-file]`: use a type the refusal
  lists, or add a definition file for it.
  A launch that names a report file blocked for subagents (a `.md` name starting with `report`,
  `summary`, `findings` or `analysis`, in the prompt or in a brief file it names) reads
  `[agent-guard: refused launch of '<type>': report-name]`: rename the file to the safe name the
  refusal gives (`out-` + the name) and launch again (SIMP-D1-196).
  `venv/bin/simplex agents --refused` shows what was refused. Once several projects are
  generated (`simplex project use`), every session lists each project's `<project>--<name>`
  agents and skills, and the guard refuses another project's: switch to that project
  (`simplex project use <project>` switches live inside Antigravity CLI or Hermes; in Claude Code,
  run `! simplex project use <project>` then `/clear`; on hookless CLIs, start a fresh session) to
  use it.
- **Scratch folder.** Delegated work keeps its papers (briefs, reports, review diffs) in
  `<repo>/.work/<TICKET-ID>/`, inside the repository the ticket belongs to; `.work/` is in
  `.gitignore`, and a project needs the same line before its first folder is made (the tool
  refuses otherwise and says so). The folder is created on first use, and nothing cleans it. To
  put every folder under one root instead, set `"work_dir": "<path>"` in `database/config.json`.
- **Claude Code-only plugin switch.** `.claude/settings.json` also disables
  `"superpowers@claude-plugins-official": false` so that plugin does not collide with the brain's
  delegated-work procedure if Claude Code is used.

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
| `ModuleNotFoundError: No module named 'yaml'` under a response | a hook ran system `python3` (`py` on Windows): no `venv/` yet, or an old checkout | run `scripts/bootstrap.sh`, restart your AI CLI |
| cron jobs never write `logs/conversation_ingest.log` on macOS | the repo sits in a privacy-protected folder (`~/Documents`, `~/Desktop`, iCloud) that `cron` may not read | keep the repo outside those folders (e.g. `~/projects/`), or grant `/usr/sbin/cron` Full Disk Access |
| `on master with uncommitted changes` | the branch switch would carry local edits | commit/stash them, or `--stay-on-branch` |
| `projects.yaml already says machine: X` | re-run with a different ID | IDs are permanent per machine (ticket IDs depend on them); re-run with `--machine X` |
| Hugging Face "unauthenticated requests" warning | first-run model download | expected; no token needed |
| `simplex cost` prints `ERROR: this conversation_history.db was last written before the token measure` | the checkout was updated from before 2026-10-13 and has not ingested since | `venv/bin/simplex history ingest --force` once (it also makes the stored token figures of transcripts still on disk exact; it re-reads every transcript on disk, so sessions removed with `simplex history purge` come back unless their JSONL files were deleted) |

Remove the cron jobs: `scripts/setup_cron.sh --remove`. Show what would be installed:
`scripts/setup_cron.sh --print`. Windows: the remove line is in the header of
`scripts/setup_windows_tasks.ps1`.

Statusline (optional, not installed by `bootstrap.sh`):
- **Antigravity CLI (`agy`)**: `cp scripts/agy_statusline.sh ~/.gemini/antigravity-cli/statusline.sh`, then add `"statusLine": {"command": "bash ~/.gemini/antigravity-cli/statusline.sh"}` to `~/.gemini/antigravity-cli/settings.json`. Makes no network call.
- **Claude Code (optional)**: `cp scripts/statusline.sh ~/.claude/statusline.sh`, then add `"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}` to `~/.claude/settings.json`.
- **Hermes Agent (optional)**: wired automatically by `bootstrap.sh` inside Hermes (or with `--hermes`); otherwise `venv/bin/python scripts/hermes_setup.py --apply` (Windows: `venv/Scripts/python.exe scripts/hermes_setup.py --apply`) links `src/utils/agent_skills/hermes_bridge/tui_widgets/simplex.mjs` into `~/.hermes/tui-widgets/` for `hermes --tui` (`/simplex` toggles it).
After pulling a change to the Antigravity or Claude script, copy it again (`simplex doctor` flags drift); for Hermes, restart `hermes --tui`. PRIVACY.md says what each reads and stores.

Dashboard (optional, not installed by `bootstrap.sh`): `dashboard/bin/install` once, then `simplex-dashboard` starts the local browser dashboard over the brain's tickets, memory, checklists and history (`127.0.0.1:4317`, Ctrl-C stops it). It runs on the venv `bootstrap.sh` made and installs nothing into it. [dashboard/README.md](dashboard/README.md) has the steps and settings; PRIVACY.md says what it keeps.

---

## Add a project

A project is a separate repo the brain tracks, with its own ticket prefix and one ref file. Under the project layer
(SIMP-D1-139) it has **no simplex_mind branch**: everything project-specific lives in the project's own repo, and
`master` and `develop` stay project-free (`AGENTS.md` / `CLAUDE.md` guardrails).

**Step 0 — Ask for the project path** (e.g. `~/projects/my-project`) and read its existing
`CLAUDE.md` / `AGENTS.md`, if any, before welcoming the user, so you know the project. A project's
ref file is its only instruction file (SIMP-D1-242): the facts of an existing `CLAUDE.md` or
`AGENTS.md` that are still true in the code go into the ref file in step 7, and that file is then
removed in the same commit. The one exception is an upstream's file in a fork, which the ref file
marks with the line ``- Upstream file kept: `AGENTS.md` ``. `simplex doctor`'s `instruction files`
line names a project that still has a second one.

**Step 1 — Project basics:** name, one-line description, tech stack.

**Step 2 — Ticket prefix:** 3–5 uppercase letters (`CORN`, `FLUX`, `EGG`); validate it.

**Step 3 — Register it** (writes the local `projects.yaml` entry with no `branch:`, and creates the ref file,
`simplex-systems.md` and the project's ticket database in its folder when they are missing; it never makes a brain
branch and never commits). `--ref-file` names the ref file when it is not `AGENTS.md.ref` (an existing `CLAUDE.md.ref`
in the folder is detected and kept automatically); a path starting with `~` is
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

**Step 7 — Fill in the ref file** (`<project>/AGENTS.md.ref`, or the name `--ref-file` / auto-detected legacy
`CLAUDE.md.ref` gave; step 3 wrote a template; `ref_file` names it). Keep it within **46,080 bytes
and 800 lines** (checked by `simplex doctor`'s `ref file sizes` so every runtime reads or injects it
whole in one pass; move large trees or inventories into `docs/code-map.md` and link them).

> **Write it agent-agnostic.** `ref_file` is a single key, so this one file is read by *every*
> agent: Antigravity CLI, Codex, Cursor, Windsurf, Hermes, Claude Code. The name is conventional,
> not functional; do not create a second per-agent ref file, and note that nothing supports one.
>
> Put project **facts** here: paths, git rules and branch names, tech stack and versions,
> engine/meta-file handling, ticket prefix, testing conventions. Those are true whichever agent
> reads them.
>
> **If the project genuinely needs agent-specific workflow, fence it under a heading naming the
> agent** (e.g. `## Antigravity CLI only — ...`, `## Claude Code only — ...`, or
> `## Hermes Agent only — ...`), so other agents skip it rather
> than attempting instructions for tools they lack. Unfenced agent-specific instructions are the
> defect: an agent that cannot follow them will either fail trying or discard the whole file.

**Step 8 — Its own agents, skills, hooks or MCP servers** (only when it needs them): a `simplex.yaml` in the project
repo declares them (docs/project-layer-spec.md section 3); `simplex project use` generates them as
`<project>--<name>` (into `.agents/agents/`, `.claude/agents/`, and `.hermes/agents/`, plus
`.claude/skills/` and `.hermes/skills/`, with `.agents/skills.json` exposing `.claude/skills/`
automatically). Without one the project uses the brain's `project-implementer-<size>` (S, M or L,
from the ticket).

**Step 9 — Commit in the project's repo** with the line step 3 printed (native git there). Pushing follows the ref
file's `- Pushing:` line, which step 3 wrote as `- Pushing: the user's` (you push). The other values are
`- Pushing: allowed after the user says yes` (an agent may push an ordinary branch to origin once you say yes in
that session) and `- Pushing: never (<reason>)` (nobody pushes it). The push guard denies an agent's push the line
does not allow, and every force-push, delete, `--all` and push to a remote other than `origin`.

**Step 10 — Switch it on:** `venv/bin/simplex project use my-project`. Inside Antigravity CLI or
Hermes, running that command switches only that session right away without `/clear` or touching
`database/config.json` (Antigravity tabs keep their project across `/clear` and `/resume`). In
Claude Code, run `! venv/bin/simplex project use my-project` inside an open tab then `/clear`. On
hookless CLIs, start a fresh session.

**Step 11 — Verify:** `venv/bin/python src/utils/agent_skills/doctor.py` → `RESULT: HEALTHY` (warnings allowed); the
new session's digest shows `Project: my-project` and `[ref-file: … injected — N lines]`.

### Use an existing project on this machine

For a project already on the project layer elsewhere (its repo holds its ref file and `simplex-systems.md`, maybe a
`simplex.yaml`): clone its repo, then run step 3 with its path, its **existing** prefix and, when its ref file is not
`AGENTS.md.ref` or `CLAUDE.md.ref`, `--ref-file <its ref file>` (existing `AGENTS.md.ref` and `CLAUDE.md.ref` files are
detected and kept automatically; only the entry and a ticket database are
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

## Instruction files

[`AGENTS.md`](AGENTS.md) (CLI-agnostic: Antigravity CLI, Codex, Cursor, Windsurf, Hermes — with
generated `.agents/rules/agents-overflow-*.md` for Antigravity) and [`CLAUDE.md`](CLAUDE.md) (Claude
Code) are the instruction files; the rule files in `docs/rules/` hold their detail. To use them
elsewhere, copy the files whole. Do not paste sections of them into another document: a pasted copy
drifts.
