# Project layer spec: the project manifest and the hook relay

**Status:** DRAFT v1, for agreement by all three machines (D2, D1, L3) before any relay code is written.
**Written by:** the session on the user's Windows machine (`D2`), ticket SIMP-D2-170.
**Decision it implements:** `docs/handover/2026-10-19-joint-decision-project-layer.md`. Since then it has folded in
`2026-10-19-linux-confirms-joint-decision.md` (gaps 1 to 3) and `2026-10-19-mac-answers-joint-decision.md`
(findings A to D, the `mcp_servers` change, the generic implementer).

**How to answer:** a hand-over doc in `docs/handover/` that agrees, or names the section number and the change.
After agreement this file loses its DRAFT status. It stays in `docs/` as the reference that relay, generator
and doctor code is reviewed against.

Words used here:
- **Brain:** simplex_mind.
- **Agent:** the AI coding tool running the session. Today that is only Claude Code.
- **Project:** an entry in the machine's local `projects.yaml`.
- **Translator:** the per-agent part of the relay.
- **MUST** marks a rule the code enforces.

---

## 1. What the project layer is

1. The brain always runs `develop`. The current project is the `active_project` key in the local, untracked
   `database/config.json`, written by `simplex project use <name>` (D1, piece 1).
2. A project that needs extras describes them in **one manifest file in its own repository**. A project with no
   extras needs no manifest and nothing else.
3. Extras are of six kinds:
   - **hooks:** commands run at fixed moments.
   - **roles:** agent definitions.
   - **procedures:** today's skills.
   - **mcp_servers.**
   - **requires:** things installed on the machine by someone else.
   - **agent-specific settings:** fenced by agent name.
4. **Hooks** go through the **relay**: one brain program registered with the agent for every brain event. The
   relay translates the agent's hook input into the brain's input (section 4), runs the project's commands, and
   translates their answers back. Project commands never see the agent's format.
5. **Everything else** is turned into the agent's own files by the **generator**, which runs only on
   `simplex project use`. The generated files are git-ignored and never committed (section 7).
6. The manifest is the only source. Generated files are copies, and doctor checks they still match.

## 2. Where the manifest lives

- `projects.yaml` entry key `manifest:`, a path relative to the project's `path`. The default is `simplex.yaml`
  in the project root. The relay and generator **MUST** refuse a manifest path that resolves outside the
  project's folder (D1 note).
- A missing default file means "no extras". A `manifest:` key naming a missing file is an error that doctor
  reports.

## 3. Manifest format (version 1)

YAML. Every relative path in it resolves inside the project's folder, except references by owner (3.6).

```yaml
version: 1                      # manifest format version; the relay refuses a major version it does not know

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

### 3.2 How a command runs (Linux gap 1, Mac and D2 additions)

| `run:` | Interpreter | Rule |
|---|---|---|
| `brain-python` (default) | the interpreter the relay itself runs under | for stdlib-only scripts; no `py` launcher involved, so no shebang trap (SIMP-D2-165) |
| `project-python` | the manifest's `python:` path | **MUST** resolve inside the project folder; for scripts that need the project's own packages |
| `program` | a name from the manifest's `programs:` list, resolved on PATH | the relay logs the **resolved absolute path** of every run to hooks.db, and doctor prints it, so a changed PATH shows (Mac). **On Windows only `.exe` is accepted**: `.cmd`/`.bat` run through `cmd.exe`, which re-parses arguments and can be made to run extra commands, so the relay refuses them (D2). A tool shipped as a `.cmd` shim, such as `npx`, is declared as `node.exe` plus its script. |

For every kind:
- `script:` **MUST** resolve inside the project folder, or the owner's folder for a reference (3.6).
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

An agent-specific tool name may be given under `claude_code:` (3.9) if ever needed; v1 has no case for it.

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
- `agent_guard.py` keeps working, because the generated file is a definition file.
- **develop keeps a generic `project-implementer`** with no engine tools, beside the generic reviewer (Mac,
  section 4 of its answers). A project declares its own implementer role only when it needs special tools.

### 3.5 Procedures

- A folder holding a `SKILL.md` (name, description, body) and any files it uses. The layout is kept as-is so it
  copies without change.
- The generator writes `.claude/skills/<project>--<name>/`.

### 3.6 References by owner (Mac finding B)

- Each role, procedure and MCP server has **one owning project**: the one whose repo holds its source.
- Another registered project lists it under `uses:` as `<owner>/<name>`. It is resolved inside the owner's
  folder, and the owner **MUST** be registered on this machine.
- The generator writes the item under the **using** project's prefix, so the session sees one consistent set.
  Doctor reports a `uses:` entry whose owner or item is missing.

### 3.7 MCP servers (Mac change to gap 2; D2 translation)

- Neutral keys: `url:` for HTTP servers (the Unity project's server is `http://127.0.0.1:8080/mcp`), or
  `command:` (argument list) with `env:` for stdio servers.
- **`edits:`** lists the server's tools that change files. The ticket gate and the evidence capture treat them
  as edits. (Today develop's tracked `.claude/settings.json` lists nine `mcp__UnityMCP__*` tools in the ticket
  gate's matcher. That is project content on develop, and `edits:` is where it moves.)
- The server name is kept as declared (no project prefix), because agent role tool lists name its tools. Only
  one project is active per machine, so names cannot collide.
- **Claude Code translation:** the generator writes the servers to a git-ignored `.mcp.json` in the brain folder
  and lists their names under `enabledMcpjsonServers` in `.claude/settings.local.json`. It does **not** edit
  `~/.claude.json`, which Claude Code itself rewrites while running. (Check before building: whether
  `enabledMcpjsonServers` is honoured from `settings.local.json`; it is honoured in `~/.claude.json` per folder.)

### 3.8 Requires: installed by someone else (D2)

- Some items are put on the machine by another tool's own installer. The Unity project's three skills
  (`unity-cli`, `unity-mcp-skill`, `unity-pipeline`) sit in `~/.claude/skills/`, apparently placed by Unity's
  tooling (inferred from their names). Copying them into the project would fight that installer.
- `requires:` names them. Doctor checks they are present and the session-start marker says when one is missing.
  The generator does not copy or move them.

### 3.9 `claude_code:` (Linux gap 2)

- v1 has one key, `enabled_plugins:`. The generator writes them to `enabledPlugins` in the brain's untracked
  `.claude/settings.local.json` (D1's Android project; the Mac's mechanical-design project's three plugins).
- New keys are added to this spec when a project needs one, not ahead of time.

---

## 4. The relay contract (agent-neutral)

This section is meant to be readable on its own. The user may take it to another agent's CLI.

### 4.1 Events (v1)

| Brain event | When | The answer may | Claude Code event |
|---|---|---|---|
| `session_start` | a session starts | add context | SessionStart |
| `prompt` | the user sends a prompt | add context | UserPromptSubmit |
| `before_tool` | before a tool runs | block it | PreToolUse |
| `after_tool` | after a tool ran | add context (D1 note) | PostToolUse |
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
| `SIMPLEX_STATE_DIR` | a folder for this project and session, created by the relay, which a command may keep state in (replaces the compile check's use of the brain's `hook_state`) |

Commands **MUST NOT** import brain modules. The input above and the state folder are the whole interface.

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

### 4.4 What the relay does itself

1. **Resolves the project from the session start (Mac finding D).** The SessionStart hook already stamps each
   session in hooks.db (`hook_state.stamp_session_start`). The stamp gains the active project. The relay reads
   the stamp, never the live setting, so a mid-session `simplex project use` cannot mix one project's hooks with
   another project's roles. When there is no stamp (a hook before SessionStart), it uses the live setting and
   says so in hooks.db.
2. **Logs** every command run to hooks.db: project, command id, event, resolved interpreter or program path,
   duration, outcome. Project scripts do not log to the brain.
3. **Enforces timeouts** (5.3).
4. **Fails open, loudly.** A command that crashes, exits non-zero, times out or answers JSON it cannot read
   allows the action and adds a marker that says what to do, e.g.
   `[project-hook: <project> stop/unity-compile timed out after 90 s - run simplex doctor]`. It is never silent.
5. **Tracks `repeat`** per session, event and command id.
6. **Owns the translation.** The neutral core and the Claude Code translator are separate modules
   (`project_relay/core.py`, `project_relay/claude_code.py`). Another agent later means one more translator
   module.

---

## 5. The Claude Code side

### 5.1 Registration

- `.claude/settings.json` on develop registers `project_relay` once per Claude Code event in 4.1, with matcher
  `""`. The relay filters by `tools:` itself.
- SubagentStop is new to the brain's registrations.
- The registration uses the same `bash` / `uname` command pattern as the brain's other hooks.

### 5.2 What the translator reads from Claude Code's input

`hook_event_name`, `session_id`, `stop_hook_active`, `tool_name`, `tool_input`, `tool_response`, `prompt`, and
the subagent's type where SubagentStop supplies it. It never passes `transcript_path` or `cwd`: they are
Claude-specific, and a project command has its own path. The field shapes are checked against the installed
Claude Code at build time and stamped with `_common.CLAUDE_CODE_VERIFIED_VERSION` (today 2.1.293), as the brain's
other hooks are.

### 5.3 Timeouts

- Registered ceilings per event: `session_start` 60 s, `prompt` 30 s, `before_tool` 30 s, `after_tool` 30 s,
  `stop` 180 s, `subagent_stop` 180 s.
- Each command's `timeout:` is required. Doctor rejects a manifest whose timeouts for one event add up to more
  than the ceiling minus 5 s.
- The relay kills a command at its own timeout. A ceiling only costs time when a command actually runs that long.

---

## 6. `simplex project use <name>`

1. Refuses an unregistered name.
2. **Changeover rule (Linux gap 3).** Until this machine's migration is done, a project whose simplex_mind
   branch carries anything beyond its `systems.md` section (hooks, agents, skills, settings lines) is refused
   until its manifest exists. The message names what the branch carries.
3. Validates the manifest (section 3); refuses on any error, naming it.
4. Removes everything the previous project generated, then writes the new project's files (section 7).
5. Writes `active_project` last, so a failure leaves the previous state whole.
6. Prints that a restart of the agent is needed.

`project_resolver.py`: `active_project` wins when set; with no setting, the branch decides as today (Linux gap 3).

## 7. The generator and what it writes

| Output | From | Claude Code location |
|---|---|---|
| agent definitions | `roles`, `uses` | `.claude/agents/<project>--<name>.md` |
| procedures | `procedures`, `uses` | `.claude/skills/<project>--<name>/` |
| MCP servers | `mcp_servers`, `uses` | `.mcp.json` + `enabledMcpjsonServers` in `.claude/settings.local.json` |
| plugins | `claude_code.enabled_plugins` | `enabledPlugins` in `.claude/settings.local.json` |
| edit-tool list | `mcp_servers.*.edits` | read by the ticket gate and evidence capture from the generation record |

- **The generation record** `database/generated.json` (untracked) lists every file and settings key the
  generator wrote, with a hash of the manifest. The next switch removes exactly those, so the user's own entries
  in `settings.local.json` are never touched. Session start and doctor compare the record against the manifest
  and the files, and warn on any difference (Linux refinement 3).
- **Before the generator writes anything (Mac finding C, MUST):**
  - `.gitignore` gains `.claude/settings.local.json`, `.mcp.json`, `.claude/agents/*--*.md`,
    `.claude/skills/*--*/` and `database/generated.json`. On D2, `settings.local.json` is ignored today only by
    a personal global git ignore file, not by the repo.
  - `git_commit.py` stops staging those paths (it stages `.claude/agents/` and `.claude/skills/` whole today).
  - Piece 2's commit guard refuses them.

## 8. Security rules (summary)

1. Only manifests of projects registered in the local `projects.yaml` are read. A manifest path outside its
   project folder is refused.
2. Commands are argument lists, never shell strings. Scripts and `project-python` resolve inside the project
   folder, or the owner's folder for `uses:`.
3. `program` names come from the manifest's allow-list. Their resolved paths are logged and shown by doctor.
   On Windows only `.exe` is accepted.
4. Project commands get the documented input and environment, not the agent's raw hook input.
5. Generated files are git-ignored, recorded, and refused by the commit guard. No project content enters the
   brain repo.

## 9. Doctor checks (for L3's readiness check, piece 6)

- `active_project` valid and registered.
- Its manifest valid: version known, paths inside, timeouts within ceilings, `programs` resolvable (with
  resolved paths printed), `uses` owners registered, `requires` present.
- Generated files and settings keys match the generation record and the manifest.
- The relay registered for every event in 4.1.
- Generated paths git-ignored.
- **Machine-level project content found** (Mac finding A): `~/.claude/skills/`, `~/.claude/agents/`, and MCP
  servers in the brain folder's local scope in `~/.claude.json`. Items named by some project's `requires:` are
  expected; anything else is reported for a decision.
- Projects still in branch mode during the changeover (Mac).

## 10. Migration inventory (piece 4, every machine)

For each project, collect:
1. Its branch diff against develop, `testing/` excluded.
2. Machine-level items: skills, agents, local-scope MCP servers.
3. **Project tool names inside develop's own tracked files** (D2 finding: the ticket gate's `mcp__UnityMCP__*`
   matcher).

Then each item becomes a manifest entry, a `requires:` entry, or is dropped with the user's word. D2 also strips the
2026-07-26 auto-sync block from the Unity project branch's `MEMORY.md` before copying anything.

## 11. Worked example: the Unity project on D2

Today its simplex_mind branch carries:
- a compile-check hook on Stop and SubagentStop;
- a Unity Pipeline line in the session digest;
- Unity versions of three agents;
- one skill.

On the machine it has three user-level skills and the `UnityMCP` server in the brain folder's local scope.
Its manifest under this spec:

```yaml
version: 1
hooks:
  session_start:
    - {id: unity-pipeline-status, run: brain-python, script: tools/simplex/unity_pipeline_status.py, timeout: 5}
  stop:
    - {id: unity-compile, run: brain-python, script: tools/simplex/unity_compile_check.py, timeout: 90}
  subagent_stop:
    - {id: unity-compile, run: brain-python, script: tools/simplex/unity_compile_check.py, timeout: 90}
roles:
  - simplex/roles/gameplay-implementer.md
  - simplex/roles/playtest-verifier.md
  - simplex/roles/code-reviewer.md
procedures:
  - simplex/procedures/aline-debug-draw
mcp_servers:
  UnityMCP:
    url: http://127.0.0.1:8080/mcp
    edits: [apply_text_edits, script_apply_edits, create_script, delete_script, manage_script,
            manage_asset, manage_prefabs, manage_material, execute_code]
requires:
  skills: [unity-cli, unity-mcp-skill, unity-pipeline]
```

What changes in `unity_compile_check.py` (checked against its current source):

| Today | Under the contract |
|---|---|
| reads `hook_event_name`, `session_id`, `stop_hook_active` from Claude Code's stdin | reads `event`, `session`, `repeat` |
| `project_resolver.get_active_project()` | `project.path` / `SIMPLEX_PROJECT_PATH` |
| `hook_state.get_state` / `set_state` (fingerprint per session) | a JSON file in `SIMPLEX_STATE_DIR` |
| `hook_state.log_event` | removed; the relay logs |
| answers `systemMessage`, or `decision: block` + `reason` | answers `marker`, or `block` + `reason` + `marker` |

The digest's Unity Pipeline section (`_get_unity_pipeline_status` on the branch) becomes the `session_start`
command, answering `context` with the same line.

## 12. Build order inside piece 3 (D2)

1. This spec agreed by D2, D1, L3.
2. `.gitignore`, `git_commit.py` and commit-guard entries for generated paths (section 7). Lands first, so
   nothing generated can ever be committed.
3. Relay core + Claude Code translator + registration, with tests. A manifest-less project must show no
   behaviour change.
4. Generator + `simplex project use` integration (needs D1's piece 1).
5. The Unity project's manifest and script changes in its own repo; one real session on D2 that edits a `.cs`
   file and sees the compile-check marker through the relay. Only then is the Unity project's branch retired.

## 13. Open points for D1 and L3

1. The three new rules from D2:
   - Windows `.exe`-only for `program`.
   - `requires:` for vendor-installed items.
   - MCP servers through `.mcp.json` + `settings.local.json`, not `~/.claude.json`.
2. The tool kinds in 3.3 and the timeout ceilings in 5.3.
3. The generation record (`database/generated.json`) as the single list of what a switch removes.
4. Anything in your projects this spec cannot express.
