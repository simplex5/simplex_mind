# Project layer spec: the project manifest and the hook relay

**Status:** FINAL v1. Agreed by the Windows (D2), Linux (D1) and Mac (L3) sessions on 2026-10-19 through the
project-layer group plan (steps A1 to A4).
Carried out in full by that plan, complete on 2026-10-22 (step C15).
**Written by:** the D2 session, ticket SIMP-D2-170; finalized in plan step C1 (SIMP-D2-173).
**Folds in:**
- the joint decision of 2026-10-19 (`2026-10-19-joint-decision-project-layer.md`);
- Linux's gaps 1 to 3 and its six review changes (`2026-10-19-linux-confirms-joint-decision.md`,
  `2026-10-19-linux-review-project-layer-spec.md`);
- the Mac's findings A to D, its `mcp_servers` change and its review (`2026-10-19-mac-answers-joint-decision.md`,
  `2026-10-19-mac-review-project-layer-spec.md`);
- D2's Windows notes;
- the plan's safety rules.
The plan was completed on 2026-10-22. It and the hand-overs named above were archived outside the repo on
2026-11-30.

This file is the reference that relay, generator, setting and doctor code is reviewed against. A change to it
after FINAL is agreed the same way as the plan: an edit pushed to develop and marked by every session.

Words used here:
- **Brain:** simplex_mind.
- **Agent:** the AI coding tool running the session (originally Claude Code only; now Claude Code, Antigravity CLI, and Hermes Agent).
- **Project:** an entry in the machine's local `projects.yaml`.
- **Translator:** the per-agent part of the relay.
- **MUST** marks a rule the code enforces.

---

## 1. What the project layer is

1. The brain always runs `develop`. The current project is the `active_project` key in the local, untracked
   `database/config.json`, written by `simplex project use <name>` and removed by `simplex project use --clear`
   (plan step C6).
2. A project that needs extras describes them in **one manifest file in its own repository**. A project with no
   extras needs no manifest and nothing else.
3. Extras are of seven kinds:
   - **hooks:** commands run at fixed moments.
   - **roles:** agent definitions.
   - **procedures:** today's skills.
   - **mcp_servers.**
   - **requires:** things installed on the machine by someone else.
   - **agent-specific settings:** fenced by agent name.
   - **the project's systems file:** what used to be its `systems.md` section on its brain branch.
4. **Hooks** go through the **relay**: one brain program registered with the agent for every brain event. The
   relay translates the agent's hook input into the brain's input (section 4), runs the project's commands, and
   translates their answers back. Project commands never see the agent's format.
5. **Everything else** is turned into the agent's own files by the **generator**, which runs only on
   `simplex project use`. The generated files are git-ignored and never committed (section 7).
6. The manifest and the files it names are the only source. Generated files are copies, and doctor checks they
   still match.
7. **Which project a session belongs to is fixed at session start** (section 4.4), for every brain component
   that runs in the session: the relay, the brain's own hooks (ticket gate, memory recall, protocol gate,
   evidence capture, the digest) and the brain tools the agent runs through the shell. The resolver
   (`project_resolver.py`) answers in this order:
   0. **a Hermes or Antigravity CLI session's own record** (`SIMP-D1-260`, `SIMP-D1-341`, `SIMP-D1-348`):
      - **Step 0a (Hermes):** when the process is a Hermes session (`HERMES_SESSION_ID` set and neither
        `CLAUDE_PID` nor `CLAUDE_CODE_SESSION_ID`) or the pinned session has a `hermes_project` row in
        `hooks.db`, return the record's project (a delegated child's `follow` row: its parent's), else
        the session's stamp; steps 1–4 are not consulted.
      - **Step 0b (Antigravity CLI):** when the process is an Antigravity CLI session
        (`ANTIGRAVITY_CONVERSATION_ID` set) or the pinned session has an `agy_project` row in `hooks.db`,
        return the record's project (delegated subagents follow `follow` rows /
        `ANTIGRAVITY_ROOT_CONVERSATION_ID` up to 5 hops and cannot switch), else the session's stamp;
        steps 1–4 are not consulted. An Antigravity tab also persists its active project across `/clear`
        and `/resume` via a dedicated `agy_tab` pointer row in `hooks.db` (keyed on the interactive `agy`
        ancestor process, synced on root `SessionStart` and root `PreInvocation` turn 0).
      - Both fresh Hermes sessions and fresh Antigravity tabs start with no project, and
        `simplex project use <name>` / `--clear` run inside either switches only that session live
        without writing `database/config.json`;
   1. **the session's stamp**, when the caller knows its session id: the project recorded in hooks.db by the
      SessionStart stamp. Hooks know their session id (it is in every hook's input), so they pass it;
   2. `SIMPLEX_PROJECT`, exported into the agent's shell at session start, for shell-run brain tools, which do
      not know their session id;

   **Steps 1 and 2 exist only when the session started on a project.** A new session takes the project of
   its tab (one running Claude Code process, SIMP-D2-211): after a `/clear` the tab's waiting switch, else the
   tab's project; after a compaction the tab's project; at a fresh start or a resume, the setting (a resume
   keeps the stamp it has). When that is no project (branch mode, or a tab with none), the SessionStart hook
   stamps no project and exports no `SIMPLEX_PROJECT`; callers skip step 3 for such a session and fall
   through to step 4, so a mid-session `git checkout` moves hooks and tools to the new branch's project
   exactly as before, and only the branch-drift marker warns. A session with no project keeps none, whatever
   the setting says. This keeps new code inert until the setting is used (section 12, rule 3).
   - **The tab** is recognised by `CLAUDE_PID`, the Claude Code process id, which Claude Code hands its hooks
     and shell commands and which stays the same across `/clear` (not a documented variable; live check 5 in
     section 13). Its record is a `hook_session_state` row `pid-<CLAUDE_PID>` / `process` holding the tab's
     project (`current`) and a waiting switch (`pending`). When a hook does not get `CLAUDE_PID`, a `/clear`
     takes the setting as before and the SessionStart row says `pid=missing`.
   - **To switch a tab:** run `simplex project use <name>` (or `--clear`) inside it (`! simplex project use
     <name>`, or ask the agent), then `/clear`. Run inside a session, the command writes that tab's waiting
     switch as well as the setting; in a separate terminal it changes only what new sessions start on. A
     fresh `claude` starts on the last project switched to. `[setting-drift: this tab moves to <name> at
     /clear]` shows only in the tab that has a switch waiting. A waiting switch survives a compaction; a
     `/resume` typed in that tab, or closing the tab, forgets it (run the command again).
   3. the `active_project` setting, for anything outside a session (scheduled tasks, a terminal) and as the
      fallback when steps 1 and 2 give nothing, except for a session stamped with no project (above);
   4. the brain branch, as today. This is branch mode, kept during the changeover (section 6).

## 2. Where the manifest lives

- `projects.yaml` entry key `manifest:`, a path relative to the project's `path`. The default is `simplex.yaml`
  in the project root.
- The relay and generator **MUST** refuse a manifest path that resolves outside the project's folder.
- A missing default file means "no extras". A `manifest:` key naming a missing file is an error that doctor
  reports.

## 3. Manifest format (version 1)

YAML. Every relative path in it resolves inside the project's folder, except references by owner (3.6).

```yaml
version: 1                      # manifest format version; the relay refuses a major version it does not know

systems: simplex-systems.md     # section 3.10; default shown; relative to the manifest's folder

hooks:                          # section 3.1
  <brain event>:                # session_start | prompt | before_tool | after_tool | stop | subagent_stop
    - id: <slug>                # unique within the manifest; appears in markers and hooks.db
      run: brain-python         # brain-python | project-python | program  (section 3.2)
      script: <path>            # for brain-python / project-python
      program: <name>           # for program; must be listed under programs:
      args: [<arg>, ...]        # optional, an argument list, never a shell string
      timeout: <seconds>        # required; see 5.3
      tools: [<tool kind>, ...] # before_tool / after_tool only; section 3.3

python: <path>                  # project-python interpreter, e.g. .venv/bin/python or .venv/Scripts/python.exe
programs: [<name>, ...]         # allow-list for run: program (section 3.2)

roles:                          # section 3.4
  - <path to a role .md file>
procedures:                     # section 3.5
  - <path to a procedure folder>
uses:                           # section 3.6
  - <owner project>/<role | procedure | mcp server name>

mcp_servers:                    # section 3.7
  <name>:
    url: <http url>             # or command: [argv], env: {..}
    edits: [<tool>, ...]        # tools of this server that change files (ticket gate, evidence capture)

requires:                       # section 3.8
  skills: [<name>, ...]
  programs: [<name>, ...]

claude_code:                    # section 3.9, Claude Code only, fenced by name
  enabled_plugins: [<plugin@marketplace>, ...]
```

### 3.1 Hooks

- Several commands may be declared for one event. They run **in the order written**, one after another.
- The first command that answers `block` ends the chain for that call; later commands for that event do not run.
- A project that declares nothing for an event costs one relay start-up and an immediate exit. Measured on D2:
  about 85 ms. Hooks for one event run side by side, so in practice there is no added wait.

### 3.2 How a command runs

| `run:` | Interpreter | Rule |
|---|---|---|
| `brain-python` (default) | the interpreter the relay itself runs under, started with **`-S`** | standard library only (below) |
| `project-python` | the manifest's `python:` path | for scripts that need the project's own packages |
| `program` | a name from the manifest's `programs:` list, resolved on the hook's PATH | for tools (`uv`, `node`, `adb`, ...) |

**`brain-python`:**
- **`-S` (no site packages) is the only flag**, so a script can import the standard library and nothing from
  the brain's venv. A hidden dependency then fails at once in the project's own testing, not later when a brain
  dependency changes.
- **Never `-I` or `-E`:** they also drop environment variables, and the brain on Windows relies on
  `PYTHONUTF8=1` (set in `.claude/settings.json`); without it Windows Python decodes with the machine's code
  page.
- **The interpreter is not the same on every machine.** Hooks run through the brain's venv
  (`venv/Scripts/python.exe` on Windows, `venv/bin/python` on macOS and Linux), and through `py` or `python3`
  before a venv exists, so the Python version can differ by machine.
  Doctor prints the version the relay will use. A script **MUST NOT** rely on a newer Python than doctor reports
  on every machine.

**`project-python`:**
- The `python:` path is checked **as written**: normalized, symlinks not followed. It **MUST** lie inside the
  project folder, and a `pyvenv.cfg` **MUST** sit in the venv folder above it.
- The path is not resolved, because a venv's interpreter on macOS and Linux is a symlink to the system Python,
  outside every project folder. Following it would refuse every venv there.

**`program`:**
- The relay resolves the name in **the hook's own environment** (its PATH can differ from a terminal's, for
  example without Homebrew's `/opt/homebrew/bin` on a Mac). It logs the **resolved absolute path** of every run
  to hooks.db. Doctor resolves the same way and prints the same path, so a changed PATH shows.
- **On Windows only `.exe` is accepted.** `.cmd` and `.bat` files run through `cmd.exe`, which re-parses
  arguments and can be made to run extra commands, so the relay refuses them. A tool shipped as a `.cmd` shim,
  such as `npx`, is declared as `node.exe` plus its script.
- **Packages for a project command:** the recommended route is `uv`:

  ```yaml
  programs: [uv]
  # args: ["run", "--no-project", "--with", "<pkg>==<ver>", "python", "<script>"]
  ```

  It builds a cached, pinned environment per command and needs no venv. The alternative is `project-python`
  with a venv in the project folder. Project packages never go into the brain's venv; `pip_guard` (plan step C9)
  refuses that.

**For every kind:**
- `script:` **MUST** resolve (symlinks followed) inside the project folder, or inside the owner's folder for a
  reference (3.6).
- Arguments are an argument list, never a shell string.
- The working directory is the project folder.

### 3.3 Tool kinds (agent-neutral matchers)

`tools:` names brain tool kinds, not agent tool names. The translator maps them:

| Tool kind | Claude Code tools |
|---|---|
| `edit` | Edit, Write, MultiEdit, NotebookEdit, plus every MCP tool listed under an `edits:` key |
| `shell` | Bash, PowerShell, Monitor |
| `agent` | Agent |
| `mcp:<server>/<tool>` or `mcp:<server>/*` | `mcp__<server>__<tool>` |
| `any` | every tool (default when `tools:` is omitted) |

### 3.4 Roles

- One Markdown file per role. The front matter holds `name` and `description`; the body is the instructions.
- Fields only one agent understands sit under a key named for that agent. This is the same fencing rule
  CLAUDE.md sets for ref files:

```markdown
---
name: gameplay-implementer
description: Implements a well-specified change in the Unity project's code ...
claude_code:
  model: opus
  effort: high
  tools: [Read, Grep, Glob, Edit, Write, Bash, PowerShell, ToolSearch, mcp__UnityMCP__read_console]
---
<instructions>
```

- The generator writes `.claude/agents/<project>--<name>.md`. It sets `name: <project>--<name>` and lifts the
  `claude_code:` fields into Claude Code's own front matter.
- **Size variants (SIMP-D1-200).** A role whose work scales with the ticket's size (an implementer) may declare
  `sizes:` under `claude_code:`, one entry per size it serves, each with its own `model` and `effort`:

```yaml
claude_code:
  tools: [Read, Grep, Glob, Edit, Write, Bash]
  sizes:
    s: {model: haiku, effort: high}
    m: {model: opus, effort: medium}
    l: {model: opus, effort: high}
```

  The generator then writes one file per size, `.claude/agents/<project>--<name>-<size>.md`, each with
  `name: <project>--<name>-<size>`, the role's description led by the size's track sentence (the same sentence the
  brain's `implementer-<size>` description starts with), the size's `model` and `effort`, the role's other
  `claude_code:` fields and the same body; `sizes` itself is not copied into the front matter. A role without `sizes` produces one file as before.
  The delegated-work skill picks the variant from the ticket's size (S, M or L).
- `agent_guard.py` keeps working, because the generated file is a definition file.
- A project's ref file that names its agents uses the generated names (`<project>--<name>`). The migration
  rewrites them (section 10).
- **develop keeps a generic `project-implementer` (in `-s/-m/-l` size variants since SIMP-D1-200) and a generic `verifier`** with no engine tools, beside the
  generic reviewer. Most projects are plain code and need no role of their own. A project declares its own
  implementer or verifier only when it needs special tools. The `verifier` also runs the checklist-pass skill's
  steps. `gameplay-implementer`, `playtest-verifier` and `game-designer` are the Unity project's roles (plan steps C7
  and C11). Their develop copies left in plan step C13b; the Unity project's manifest generates them.

### 3.5 Procedures

- A folder holding a `SKILL.md` (name, description, body) and any files it uses. The layout is kept as-is so it
  copies without change.
- The generator writes `.claude/skills/<project>--<name>/` (and `.hermes/skills/<project>--<name>/` for Hermes).
- **A skill whose source lives in a project's repo is a procedure** of that project, even when an installer
  copies it into user skills (`~/.claude/skills/`, `~/.hermes/skills/`, or `~/.gemini/antigravity-cli/skills/`) today. The installer retires when the procedure lands.

### 3.6 References by owner

- Each role, procedure and MCP server has **one owning project**: the one whose repo holds its source.
- Another registered project lists it under `uses:` as `<owner>/<name>`. It is resolved inside the owner's
  folder, and the owner **MUST** be registered on this machine.
- The generator writes the item under the **using** project's prefix, so the session sees one consistent set.
  Doctor reports a `uses:` entry whose owner or item is missing.
- An item with no source in any repo gets one in its owner's repo first, and is then referenced from there.

### 3.7 MCP servers

- Neutral keys:
  - `url:` for HTTP servers;
  - or `command:` (an argument list) with `env:` for stdio servers.
- **`edits:`** lists the server's tools that change files. The ticket gate and the evidence capture treat them
  as edits (section 5.1). A tool whose every call only reads is simply not listed.
- **`read_only:`** (plan step C13b) maps a tool of `edits:` to the values of its `action` argument that only read,
  for a tool that both reads and writes depending on that argument (Unity's and comfyui-mcp's tools take one).
  Each tool named **MUST** also be in `edits:`, and its list **MUST** be a non-empty list of action names; the
  manifest is refused otherwise. The ticket gate and the evidence capture skip a call whose `action` is listed
  (section 5.1). The relay does not: section 3.3's tool kinds still class the tool as `edit`, so a project hook
  on `tools: [edit]` runs on its read calls too:

  ```yaml
  mcp_servers:
    Engine:
      url: http://127.0.0.1:8080/mcp
      edits: [manage_script, execute_code]
      read_only:
        manage_script: [read]
  ```
- The server name is kept as declared (no project prefix), because agent role tool lists name its tools.
  Every generated project's servers sit side by side (section 7): two projects declaring the same name with an
  identical definition share one entry; a differing definition refuses, naming both projects.
- **Claude Code translation:**
  - The generator writes the servers to a git-ignored `.mcp.json` in the brain folder.
  - It lists their names under `enabledMcpjsonServers` in `.claude/settings.local.json`.
  - It does **not** edit `~/.claude.json`, which Claude Code itself rewrites while running.
  - **Checked live in plan step C4 (Claude Code 2.1.304, Windows):**
    - `enabledMcpjsonServers` in `settings.local.json` is honoured. An interactive session connects the server
      with no approval prompt.
    - Without the key the approval prompt appears.
    - Claude Code's own per-folder record in `~/.claude.json` stays empty either way.
  - `claude mcp list` shows such a server as "Pending approval" even when the key enables it, so doctor
    **MUST NOT** judge enablement from `claude mcp list`. It checks the key in `settings.local.json` against
    the generation record instead.
  - Headless `claude -p` sessions load every server in `.mcp.json` **without** any approval (C4). A headless
    run started in the brain folder therefore gets the active project's servers. That is harmless for the
    brain's headless runs today: the distiller and the
    bench both run in temporary folders (`distiller.py`, `agent_bench.py`). It is also the reason
    generated servers come only from registered projects (section 8).
- A server already registered by hand in Claude Code's local scope for the brain folder is removed there
  (`claude mcp remove --scope local <name>`) when a manifest declares it, or it would be registered twice
  (section 10).

### 3.8 Requires: installed by someone else

- Some items are put on the machine by another tool's own installer, for example skills a vendor's tooling
  places in user skills (`~/.claude/skills/`, `~/.hermes/skills/`, or `~/.gemini/antigravity-cli/skills/`). Copying them into the project would fight that installer.
- `requires:` names them. Doctor checks they are present and the session-start marker says when one is missing.
  The generator does not copy or move them.
- `requires:` is only for vendor-installed items. A skill whose source is in a project repo is a procedure
  (3.5).

### 3.9 `claude_code:`

- v1 has one key, `enabled_plugins:`. The generator writes them to `enabledPlugins` in the brain's untracked
  `.claude/settings.local.json`.
- This is the manifest's `claude_code:`. A role file's own `claude_code:` holds the agent's settings and, since
  SIMP-D1-200, `sizes:` (3.4).
- New keys are added to this spec when a project needs one, not ahead of time.

### 3.10 The project's systems file

- What a project branch carries today as its section of `database/memory/systems.md` moves into a Markdown file
  in the project's repo. The manifest key is `systems:`. The default is `simplex-systems.md` in the manifest's
  folder, or in the project root when the project has no manifest.
- It **MUST** resolve inside the project folder.
- The session digest reads it at session start when a project is active (plan step C6), so an active project's
  systems stay in the digest.
- develop's tracked `systems.md` stays project-free; the commit guard enforces that (plan step C5).

---

## 4. The relay contract (agent-neutral)

This section is meant to be readable on its own, including by an agent other than Claude Code.

### 4.1 Events (v1)

| Brain event | When | The answer may | Claude Code event |
|---|---|---|---|
| `session_start` | a session starts | add context | SessionStart |
| `prompt` | the user sends a prompt | add context | UserPromptSubmit |
| `before_tool` | before a tool runs | block it | PreToolUse |
| `after_tool` | after a tool ran | add context | PostToolUse |
| `stop` | the agent finishes its reply | block once | Stop |
| `subagent_stop` | a subagent finishes | block once | SubagentStop |

Every answer may also carry a `marker` for the user.

### 4.2 What a project command receives

One JSON object on stdin:

```json
{
  "contract": 1,
  "event": "stop",
  "session": "<opaque id, stable for one session>",
  "project": {"name": "<name>", "path": "<absolute path>"},
  "repeat": false,
  "tool": {"kind": "edit", "name": "<agent tool name>", "input": {}},
  "prompt": "<text>",
  "subagent": {"type": "<role or agent type, when the agent gives one>"}
}
```

- `tool` is present on `before_tool` and `after_tool` only; `after_tool` adds `"output"` inside it.
- `prompt` is present on `prompt` only, and `subagent` on `subagent_stop` only.
- `repeat` is true when this command already blocked during this turn. It maps Claude Code's
  `stop_hook_active`, and a command uses it to avoid a loop.
- `tool.name` is the agent's own name, given for logging only. Commands match on `tool.kind`.

Environment variables, set for every command:

| Variable | Value |
|---|---|
| `SIMPLEX_CONTRACT` | `1` |
| `SIMPLEX_EVENT` | the brain event |
| `SIMPLEX_PROJECT` | the project name |
| `SIMPLEX_PROJECT_PATH` | the project's absolute path |
| `SIMPLEX_SESSION` | the session id |
| `SIMPLEX_STATE_DIR` | a folder for this project and session, created by the relay; a command may keep state in it |

Commands **MUST NOT** import brain modules **or the brain's packages**. The input above and the state folder
are the whole interface.

### 4.3 What a project command answers

Nothing (exit 0, empty stdout) means "nothing to say". Otherwise exit 0 and one JSON object on stdout:

```json
{"marker": "[unity-compile: clean - 6.4 s, 3 .cs changed]"}
{"block": true, "reason": "<what the agent must see>", "marker": "[unity-compile: 2 errors - ...]"}
{"context": "<text added to what the agent reads>"}
```

| Field | Allowed on | Claude Code translation |
|---|---|---|
| `marker` | every event | `systemMessage` (the user sees it) |
| `block` + `reason` | `before_tool` | `hookSpecificOutput.permissionDecision: "deny"` + `permissionDecisionReason` (as `push_guard.py` does today) |
| `block` + `reason` | `stop`, `subagent_stop` | `decision: "block"`, `reason` |
| `context` | `session_start`, `prompt`, `after_tool` | `hookSpecificOutput.additionalContext` (as `session_digest.py` and `memory_recall.py` do today) |

- A non-zero exit code is a **failure**, never a block. Blocking is said only in JSON, so an agent's
  exit-code conventions (Claude Code's exit 2) never leak into project scripts.
- A field on an event that does not allow it is ignored, and the relay notes it in hooks.db.

### 4.4 What the relay, the hooks and the session start do

1. **The session's project is fixed at session start.**
   - The SessionStart hook already stamps each session in hooks.db (`hook_state.stamp_session_start`). The
     stamp gains the project the session starts on (1.7): after a `/clear` its tab's waiting switch, else the
     tab's project; after a compaction the tab's project; at a fresh start the `active_project` setting. In
     branch mode, and in a tab with no project, it records none.
   - The relay **and every brain hook** read the stamp through the resolver's first step (1.7), passing the
     `session_id` from their hook input. They never read the live setting while a stamp exists, so a mid-session
     `simplex project use` cannot mix one project's hooks with another project's roles, tickets or memory.
   - `CLAUDE_ENV_FILE` (item 2) reaches only the agent's shell tools, not hook processes, which is why hooks
     take the stamp instead.
   - When there is no stamp (a hook before SessionStart), the relay and hooks use the live setting and say so in
     hooks.db. A stamp that names no project is not "no stamp": its session keeps no project.
2. **Shell-run brain tools follow the same project.**
   - When the session starts on a project, the SessionStart hook exports `SIMPLEX_PROJECT` to the agent's
     shell through the translator (with no project it exports nothing, 1.7). For Claude Code this is the
     `CLAUDE_ENV_FILE` a SessionStart hook receives.
   - Tickets and memory written by brain tools the agent runs then go to the session's project even after a
     mid-session switch. A switch made in another tab or a terminal moves new sessions only; the setting-drift
     marker speaks only in the tab whose own waiting switch differs from its project, and says it moves at
     `/clear`.
   - **Format (MUST), checked live in plan step C4 on Claude Code 2.1.304, Windows:** the hook writes exactly
     one line, `export SIMPLEX_PROJECT=<name>`, with a literal value: no quotes, no `$` references, nothing else
     in the line.
     - With that line, the Bash tool, the PowerShell tool and a Python process started from either one all see
       the value.
     - A plain `SIMPLEX_PROJECT=<name>` line reaches PowerShell and its child processes, and sets a Bash shell
       variable, but a Python process started from Bash does **not** see it (not exported).
     - So the docs' "any `export` line gives PowerShell none" does not hold for this simple form.
     - Project names are slugs, so the literal-value rule always fits.
     - Claude Code keeps the file under `~/.claude/session-env/<session>/`.
   - For any agent with no equivalent, shell-run tools fall back to the live setting (the hooks are unaffected:
     they take the stamp).
3. **Logs** every command run to hooks.db: project, command id, event, resolved interpreter or program path,
   duration, outcome. Project scripts do not log to the brain.
4. **Enforces timeouts** (5.3).
5. **Fails open, loudly.**
   - A command that crashes, exits non-zero, times out or answers JSON the relay cannot read is treated as if
     it allowed the action.
   - The relay then adds a marker that says what to do, e.g.
     `[project-hook: <project> stop/unity-compile timed out after 90 s - run simplex doctor]`. It is never
     silent.
6. **Tracks `repeat`** per session, event and command id.
7. **Owns the translation.** The neutral core and the Claude Code translator are separate modules
   (`project_relay/core.py`, `project_relay/claude_code.py`). Another agent later means one more translator
   module.

---

## 5. The Claude Code side

### 5.1 Registration

- `.claude/settings.json` on develop registers `project_relay` once per Claude Code event in 4.1, with matcher
  `""`. The relay filters by `tools:` itself.
- SubagentStop is new to the brain's registrations.
- The registration uses the same `bash` / `uname` command pattern as the brain's other hooks.
- **The ticket gate and the evidence capture** register for the plain edit tools **plus every MCP tool**, and decide
  inside, from the generation record, whether an MCP tool is an edit. The generation record keeps an edit-tool
  list **per project name**, written on every switch and never removed by a later switch. Since plan step C12a
  every session, branch mode too, watches the union of the lists of **every generated project** plus the list of
  its own stamped project (1.7), so a session that reaches another project's MCP editing tools is still gated
  and recorded, and a session still finds its own project's list after a mid-session `simplex project use` or
  `clean` (`project_relay/generated.py` `watched_edit_tools`). A gate demand still routes to the session's own ticket
  database. A project listed but neither generated nor the session's own adds no MCP edit tools. The relay's tool
  kinds for a project's own hook commands stay per project: they read that project's list only
  (`project_relay/claude_code.py`).
  - **Read actions (plan step C13b).** The generation record also keeps, per project name, the `read_only:`
    actions of its manifest (3.7) as `read_only_actions` (`{"mcp__<server>__<tool>": [<action>, ...]}`). The
    ticket gate and the evidence capture skip a call of a watched edit tool whose `action` argument is listed for
    that tool, read with the same union rule (`watched_read_only_actions`); when two projects list the same tool,
    its actions are the union. A record written before C13b has no such key and reads as none. The gate holds no
    project's tool names in its code: an engine's MCP edit is gated only while its project is generated or is the
    session's own.
  - A fixed matcher never reaches an `edits:` list: Claude Code only calls a hook for tools its matcher names.
  - The `mcp__UnityMCP__*` names in develop's tracked `settings.json` are removed in the same step.
  - **Matcher shape (plan step C7):** each hook has two groups running the same command: the plain tools as an
    exact list (`Edit|Write|NotebookEdit|MultiEdit`, which Claude Code compares name by name) and a separate
    `^mcp__` group. Claude Code tests any matcher holding other characters as an unanchored regular expression,
    against old tool alias names too, so a single `…|mcp__.*` matcher also started the hooks for `TodoWrite`,
    `ReadMcpResourceTool` and `TaskStop`.
  - Cost: one Python start-up per MCP tool call, which runs beside the other hooks.

### 5.2 What the translator reads from Claude Code's input

`hook_event_name`, `session_id`, `stop_hook_active`, `tool_name`, `tool_input`, `tool_response`, `prompt`, and
the subagent's type where SubagentStop supplies it.

- It never passes `transcript_path` or `cwd`: they are Claude-specific, and a project command has its own path.
- The field shapes are checked against the installed Claude Code at build time, the SubagentStop fields
  included.

### 5.3 Timeouts

- Registered ceilings per event: `session_start` 60 s, `prompt` 30 s, `before_tool` 30 s, `after_tool` 30 s,
  `stop` 180 s, `subagent_stop` 180 s.
- Each command's `timeout:` is required. One event's commands run one after another, so their timeouts add up,
  and the sum must stay within the event's limit, its ceiling minus 5 s: `session_start` 55 s, `prompt` 25 s,
  `before_tool` 25 s, `after_tool` 25 s, `stop` 175 s, `subagent_stop` 175 s (`core.EVENT_TIMEOUT_LIMITS`).
  The relay's own manifest check (`core.validate`) refuses a manifest over a limit: the relay shows its
  manifest-error marker and runs none of its commands, `simplex project use` refuses it, and doctor's
  `project manifest` line fails with the same message.
- The relay kills a command at its own timeout. A ceiling only costs time when a command actually runs that long.

---

## 6. `simplex project use <name>` and the changeover

Today `simplex project use` is a `git checkout` of the project's brain branch (`src/simplex_cli/cli.py`).
From plan step C6 it writes the setting instead. Branch mode stays reachable by a plain `git checkout <branch>`,
and CLAUDE.md, AGENTS.md and the README say so in the same commit.

`simplex project use <name>`:
1. Refuses an unregistered name.
2. **Refuses during the changeover** (until this machine's migration of that project is done):
   - a project whose brain branch carries anything beyond its `systems.md` section (hooks, agents, skills,
     settings lines) until its manifest exists. The message names what the branch carries.
   - a project whose brain branch **shares no history with develop** (`git merge-base` fails). The message says
     the branch is from old history and is migrated by hand. It never guesses or diffs unrelated trees.
   - "Beyond its `systems.md` section" means any path in the branch's changes since its merge base with develop
     other than `database/memory/systems.md`, `testing/` excluded; writing the project's manifest or archiving the
     branch (no local `refs/heads/<branch>`) lifts both refusals (`project_relay/changeover.py`). Both name the
     way to branch mode as three commands: `simplex project use --clear`, then on the user's word
     `simplex project clean --all`, then `git checkout <branch>`. A setting outranks the branch, and an old branch's `git_commit.py` would
     commit the generated files `clean` removes.
3. Validates the manifest (section 3); refuses on any error, naming it.
4. Writes or refreshes this project's files (section 7). Every other generated project's files stay, so a
   session still working in another project keeps its agents and skills. A project whose manifest is gone loses
   its files on its next `use`.
5. Writes `active_project` last, so a failure leaves the previous state whole.
6. Prints what happens to sessions (SIMP-D2-211): run inside a session, that tab moves to the project at its
   next `/clear` and other open sessions keep theirs; run in a separate terminal, only new sessions start on it,
   and an open tab is switched by running the command inside it, then `/clear`. A fresh `claude` starts on it.

`simplex project use --clear` clears the setting only; it, or `simplex project use <other>`, is all leaving a
project needs. When generated files remain it prints
`NOTE generated files remain for <p1>, <p2> for the sessions still using them; leave them. Only right before a git
checkout of a brain branch, and on the user's word: simplex project clean --all`.

`simplex project clean <name>` (or `--all`) removes one project's (or every project's) generated files and their
record entries. It is only for right before a `git checkout` of a brain branch, on the user's word. When a session
of a project it would remove was seen during the last 24 hours (its SessionStart stamp or its latest event in
hooks.db, read only), or hooks.db cannot be read, it removes nothing, prints a `REFUSED nothing was removed: ...`
line per such project and the two lines on leaving a project and on cleaning, and exits 1 (SIMP-D1-259). With
`--user-confirmed "<the user's words>"` it goes ahead: a WARN line per such project (that session loses the
project's agents and skills until `simplex project use <name>` runs again), then
`OK removed the generated files of <name> (user confirmed: "<words>")`.

- **One lock.** `use` and `clean` hold `database/generated.lock` for the whole run. A second run is refused with
  the lock file, the process id and the start time of the holder. A lock older than 10 minutes whose process
  is gone is taken over with a WARN line.
- **The per-clone exclude block.** Before `use` writes any file it makes sure the clone's `.git/info/exclude`
  holds section 7's five generated paths and the lock file, as one block between
  `# simplex project layer: generated outputs (do not edit)` and
  `# simplex project layer: end of generated outputs`. The block is rewritten in place and no other line is
  touched. `.gitignore` travels with the branch; this block stays with the clone, so a branch without the
  ignore rules still never stages a generated file. A worktree writes it into the common git folder; a brain
  folder that is not a git clone has none.

**Never check out a brain branch that tracks `database/config.json`.**
- Git silently overwrites the local, ignored file on checkout and deletes it when switching back, erasing the
  onboarding flag and `active_project`.
- Such branches are archived (renamed `archive/<name>`) before the setting is used on that machine, and their
  content is copied out with `git show <branch>:<path>`.
- Doctor reports any local brain branch that tracks `database/config.json`.

## 7. The generator and what it writes

| Output | From | Claude Code location |
|---|---|---|
| agent definitions | `roles`, `uses` | `.claude/agents/<project>--<name>.md`, or `<project>--<name>-<size>.md` per size when the role declares `sizes` (3.4) |
| procedures | `procedures`, `uses` | `.claude/skills/<project>--<name>/` |
| MCP servers | `mcp_servers`, `uses` | `.mcp.json` + `enabledMcpjsonServers` in `.claude/settings.local.json` |
| plugins | `claude_code.enabled_plugins` | `enabledPlugins` in `.claude/settings.local.json` |
| edit-tool list | `mcp_servers.*.edits` | kept in the generation record per project name; the ticket gate and evidence capture watch every generated project's list plus the session's stamped project's (5.1) |
| read actions | `mcp_servers.*.read_only` | kept beside the edit-tool list as `read_only_actions` (`{}` when none); the same union (5.1) |

- **The generation record** `database/generated.json` (untracked) lists every file and settings key the
  generator wrote for each generated project, with a hash of its manifest.
  - `use` and `clean` remove exactly those, so the user's own entries are never touched.
  - Session start and doctor compare the record against the manifest and the files, and warn on any difference.
  - Its shape: `projects` keeps every project's edit-tool list and read actions across every `use` and `clean`; `generated` holds
    one entry per project with generated files (a project with no manifest has none); `shared` records whether
    the generator created `.mcp.json` and `settings.local.json`. Paths are relative to the brain folder.
    ```json
    {"version": 2,
     "projects": {"<name>": {"edit_tools": ["mcp__<server>__<tool>"],
                             "read_only_actions": {"mcp__<server>__<tool>": ["<action>"]}}},
     "generated": {"<name>": {"project": "<name>", "manifest": "<absolute path>", "generated_at": "<UTC ISO>",
                   "sources_sha256": "<one hash over the manifest and every file it names>",
                   "files": {".claude/agents/<project>--<name>.md": "<sha256 of what was written>"},
                   "dirs": {".claude/skills/<project>--<name>": "<sha256 over the folder's relative paths + bytes>"},
                   "mcp_json": {"servers": {"<server>": "<sha256 of the entry's canonical JSON>"}},
                   "settings_local": {"enabledMcpjsonServers": ["<server>"],
                                      "enabledPlugins": ["<plugin>@<marketplace>"]}}},
     "shared": {"mcp_json": {"created": true}, "settings_local": {"created": false}}}
    ```
  - A version-1 record (one `active` entry, its `created` flags inside it) is read as one `generated` entry
    and written as version 2 on the next `use` or `clean`.
  - **Servers and plugins are the union** of every generated project. The same server or plugin declared by
    two projects is one entry in `.mcp.json` / `settings.local.json`, listed in both projects' entries, and
    removed only when no generated project declares it any more. A changed definition of a shared server is
    checked against the other holders' manifests as they are now: it is written when every holder that still
    declares the server agrees, and refused before anything is written, naming the holder, when one does not.
    A holder whose manifest is gone or no longer declares the server stops holding it. An entry the user had
    before the generator is never recorded and never removed. A file the generator created is removed when
    nothing is left in it.
  - During a run the project's previous outputs are moved to `database/generated-backup/<UTC>/` first; the
    folder is removed when the run succeeds or is undone, and kept, named in the error, only when the undo
    itself fails.
- **`settings.local.json` is shared with Claude Code**, which writes the user's "always allow" permissions into
  it, possibly while a session runs. The generator read-modify-writes only the keys in its record, atomically
  (write a temporary file, then replace), and never rewrites the whole file. Doctor's record check catches a key
  Claude Code dropped.
- **Before the generator writes anything (MUST; plan step C5 lands it first):**
  - `.gitignore` gains `.claude/settings.local.json`, `.mcp.json`, `.claude/agents/*--*.md`,
    `.claude/skills/*--*/` and `database/generated.json`. On D2, `settings.local.json` is ignored today only by a
    personal global git ignore file, not by the repo.
  - `git_commit.py` stops staging those paths (it stages `.claude/agents/` and `.claude/skills/` whole today).
  - The commit guard refuses them.

## 8. Security rules (summary)

1. Only manifests of projects registered in the local `projects.yaml` are read. A manifest path outside its
   project folder is refused.
2. Commands are argument lists, never shell strings.
3. Scripts resolve inside the project folder, or the owner's folder for `uses:`. `project-python` paths are
   checked as written, with a `pyvenv.cfg` in the venv folder above the interpreter (section 3.2).
4. `program` names come from the manifest's allow-list. They are resolved in the hook's environment, and their
   resolved paths are logged and shown by doctor. On Windows only `.exe` is accepted.
5. `brain-python` scripts run with `-S`: standard library only.
6. Project commands get the documented input and environment, not the agent's raw hook input.
7. Generated files are git-ignored, recorded, and refused by the commit guard. No project content enters the
   brain repo.
8. Related brain guard (not part of the project layer): `pip_guard` (plan step C9) refuses package installs into
   the brain's venv before they run.
   - The brain's own setup is allowed: `pip install -r requirements*.txt` and `pip install -e .` in the brain
     folder.
   - It reads the PowerShell forms (`& venv/Scripts/python.exe -m pip`, `py -m pip`, backslash paths) as
     `push_guard.py` already does.

## 9. Doctor checks (the readiness check, plan steps C9 and C14)

CI's bootstrap job and `simplex ci --bootstrap` run these checks against a fixture project, on macOS, Linux and
Windows: `scripts/readiness_check.sh` switches `tests/fixtures/readiness-project` on and off in a fresh brain
clone and requires doctor to pass both ways.

- `active_project` valid and registered.
- Its manifest valid:
  - version known;
  - paths inside the project folder;
  - each event's timeouts within its limit (5.3);
  - `programs` resolvable in the hook's environment, with the resolved paths printed;
  - `project-python` with its `pyvenv.cfg`;
  - `uses` owners registered;
  - `requires` present;
  - the systems file present.
- The `brain-python` interpreter and its version.
- Generated files and settings keys match the generation record and the manifest.
- The relay registered for every event in 4.1; the ticket gate and evidence capture registered for `^mcp__`.
- Generated paths git-ignored.
- Local brain branches that track `database/config.json` (section 6).
- Projects still in branch mode during the changeover.
- **Machine-level project content found:**
  - where it is looked for: `~/.claude/skills/`, `~/.claude/agents/`, and MCP servers in the brain folder's
    local scope in `~/.claude.json`;
  - items named by some project's `requires:` are expected;
  - anything else is reported for a decision.

## 10. Migration inventory (plan step C13, every machine)

For each project, collect:
1. Its branch diff against develop, `testing/` excluded. For a branch with no merge base, its files read with
   `git show`, never by checkout.
2. Machine-level items: skills, agents, local-scope MCP servers.
3. Project tool names inside develop's own tracked files (D2 found the ticket gate's `mcp__UnityMCP__*`
   matcher).
4. Agent names in the project's ref file, rewritten to the generated names or to `project-implementer-<size>`.

Then each item becomes one of:
- a manifest entry;
- the systems file;
- a `requires:` entry;
- or it is dropped on the user's word.

Also:
- A local-scope MCP server the manifest now declares is removed with `claude mcp remove --scope local <name>`.
- D2 strips the 2026-07-26 auto-sync block from the Unity project branch's `MEMORY.md` before copying anything.
- The branch is archived, never deleted.

## 11. Worked example: the Unity project on D2

Today its simplex_mind branch carries:
- a compile-check hook on Stop and SubagentStop;
- a Unity Pipeline line in the session digest;
- Unity versions of three agents;
- one skill;
- a systems section.

On the machine it has three user-level skills placed by Unity's tooling and the `UnityMCP` server in the brain
folder's local scope. Its manifest under this spec:

```yaml
version: 1
systems: simplex-systems.md
hooks:
  session_start:
    - {id: unity-pipeline-status, run: brain-python, script: Tools/simplex/unity_pipeline_status.py, timeout: 5}
  stop:
    - {id: unity-compile, run: brain-python, script: Tools/simplex/unity_compile_check.py, timeout: 170}
  subagent_stop:
    - {id: unity-compile-subagent, run: brain-python, script: Tools/simplex/unity_compile_check.py, timeout: 170}
roles:
  - simplex/roles/gameplay-implementer.md
  - simplex/roles/playtest-verifier.md
  - simplex/roles/game-designer.md
  - simplex/roles/code-reviewer.md
procedures:
  - simplex/procedures/aline-debug-draw
mcp_servers:
  UnityMCP:
    url: http://127.0.0.1:8080/mcp
    edits: [apply_text_edits, script_apply_edits, create_script, delete_script, manage_script,
            manage_asset, manage_prefabs, manage_material, execute_code]
    read_only:
      manage_script: [read]
      manage_asset: [search, get_info, get_components]
      # close_prefab_stage is not listed: with saveBeforeClose it saves the prefab.
      manage_prefabs: [get_info, get_hierarchy, open_prefab_stage]
requires:
  skills: [unity-cli, unity-mcp-skill, unity-pipeline]
```

What changes in `unity_compile_check.py`. It uses only the standard library once its two brain imports are gone,
so it runs under `-S` (checked against its current source):

| Today | Under the contract |
|---|---|
| reads `hook_event_name`, `session_id`, `stop_hook_active` from Claude Code's stdin | reads `event`, `session`, `repeat` |
| `project_resolver.get_active_project()` | `project.path` / `SIMPLEX_PROJECT_PATH` |
| `hook_state.get_state` / `set_state` (fingerprint per session) | a JSON file in `SIMPLEX_STATE_DIR` |
| `hook_state.log_event` | removed; the relay logs |
| answers `systemMessage`, or `decision: block` + `reason` | answers `marker`, or `block` + `reason` + `marker` |

The digest's Unity Pipeline section (`_get_unity_pipeline_status` on the branch) becomes the `session_start`
command, answering `context` with the same line.

Built in plan step C11 (2026-10-21), which settled three details of the example above:
- the commands sit in the repo's existing `Tools/` folder (capital T);
- every hook id is unique within a manifest, so the `subagent_stop` entry has its own id;
- the compile check can run about 159 s in the worst case (its own budgets: git listing 20 s, the first HTTP call
  8 s, the recompile poll, the stale-DLL wait), so its timeout is 170 s, inside the 175 s that `stop` allows.

## 12. Build order

The group plan (completed on 2026-10-22, archived outside the repo) was the order, with the session for each step:
- C4: live checks;
- C5: ignore rules and commit guard first;
- C6: setting and resolver;
- C7: relay;
- C8: generator;
- C9: readiness and pip_guard;
- C10 to C12: pilots;
- C13: migration;
- C14: initialization.

The plan's safety rules (all eleven, in its own numbering order) bind every step that builds this spec:
1. **Nothing is deleted.** Old project branches are archived by rename (`archive/<name>`), never deleted;
   ticket databases, memory rows and project files stay.
2. **Back up first** on every machine before its first change (plan Phase B).
3. **New code is inert until `simplex project use` is run on a machine.** Until then the machine behaves as
   today, branch switching included.
4. **One session works at a time,** from a fresh pull, ending with a push and a gate check on every machine.
5. **Never check out a brain branch that tracks `database/config.json`** (section 6).
6. **The hardest project goes last on its machine.** The Unity project's brain branch stays in use, as the way
   back, until its manifest passes a real session through the relay (plan step C11) and the user confirms.
7. **A failed gate stops the line** until the step is rolled back or fixed.
8. **An agent pushes a project repo only when its ref file allows it and the user says yes** (amended
   2026-10-21). An ordinary branch, to its origin, only when the ref file says `- Pushing: allowed after the user
   says yes` and the user said yes in that session; never a force-push, a delete or a brain branch; otherwise the
   user pushes. The push guard enforces force, delete, origin only, no `--all` and the ref file's line; asking
   first is the agent's. Pushing brain branches other than master/develop and any force-push on the brain stay denied.
9. **Databases do not travel.** Each session records decisions in its own memory.db and work in its own
   tickets.db; the ticket id goes in the plan's Status table.
10. **No personal names** in commits, docs, code, tests or checklists.
11. **User-facing steps ship a checklist** (CLAUDE.md, SIMP-D2-080); every checklist from C5 to C12 is
    confirmed by the user before C13 migrates projects.

## 13. Live checks

Settled in plan step C4 (2026-10-19, Claude Code 2.1.304, Windows, scratch folders outside every repo):
1. **The `CLAUDE_ENV_FILE` format** (4.4 item 2): one `export NAME=value` line with a literal value reaches a
   Python process from both the Bash and PowerShell tools; a plain `NAME=value` line misses Python started from
   Bash.
2. **`enabledMcpjsonServers` in `.claude/settings.local.json`** (3.7): honoured. The server connects in an
   interactive session with no approval prompt, and the prompt appears without the key. `claude mcp list` does
   not reflect it. Headless `claude -p` loads `.mcp.json` servers with no approval at all.

3. **The SubagentStop input** (5.2), settled in plan step C7 (2026-10-20, Claude Code 2.1.304, Windows, a
   scratch folder with a hook that saved its input, one headless session launching one subagent): it carries
   `session_id` (the **parent** session's), `agent_id`, `agent_type`, `hook_event_name`, `stop_hook_active`,
   `last_assistant_message` and `agent_transcript_path`. The translator passes `agent_type` as `subagent.type`.
   A main-session PostToolUse input carries no `agent_type`.
4. **The `export` line on macOS and Linux** (4.4 item 2), settled at gate G2: it reaches Python from the Bash
   tool on Linux (D1) and macOS (L3), as on Windows.
5. **`CLAUDE_PID` across `/clear`** (1.7, SIMP-D2-211), seen on 2026-11-16 (Claude Code on Windows): a
   SessionStart hook's row read `source=clear pid=82124`, the pid of the tab's shell and of the tab before the
   clear; each tab is its own `claude.exe` process. So a tab's record survives its `/clear` and two tabs never
   share one.
