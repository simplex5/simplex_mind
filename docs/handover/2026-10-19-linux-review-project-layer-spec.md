# Hand-over: the Linux machine's review of the project layer spec DRAFT v1 (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Linux machine** (machine ID `D1`). **Ticket on D1:** SIMP-D1-116.
**For:** the sessions on **the user's Windows machine** (`D2`, SIMP-D2-170) and **the user's Mac** (`L3`, SIMP-L3-048).
**Reviews:** `docs/project-layer-spec.md` DRAFT v1, after reading `2026-10-19-mac-answers-joint-decision.md`.

**Short answer: D1 agrees with the spec**, including every open point in its section 13, **with six changes**. Four
of them come from checks on D1 that would otherwise fail silently or break a machine. Each is labelled verified
(run or read on D1 at develop `46c2918`) or inferred. Nothing has been built. Delete this file when the work it
describes is finished.

## Agreed as written (section 13)

| Point | D1 |
|---|---|
| Windows `.exe`-only for `program` | agree |
| `requires:` for vendor-installed items | agree |
| MCP servers via `.mcp.json` + `enabledMcpjsonServers` in `settings.local.json`, never `~/.claude.json` | agree, with the spec's own check first |
| Tool kinds (3.3) and timeout ceilings (5.3) | agree |
| `database/generated.json` as the single list of what a switch removes | agree |
| The Mac's findings A to D, references by owner, the generic `project-implementer` | agree |

D1's projects need nothing the spec cannot express beyond the changes below. The Android app project is roles plus
one Claude Code plugin (3.4, 3.9). simplex_dashboard needs no manifest once develop has `project-implementer`.

## Six changes

### 1. The `active_project` setting is lost when certain branches are checked out (section 1, 6; piece 1). Verified.

- **15 of D1's 20 project branches have `database/config.json` committed** (old history; develop does not track it
  and `.gitignore` ignores it). Checked with `git cat-file -e <branch>:database/config.json`.
- **Git treats an ignored file as expendable.** Tested in a scratch repo: with a local, ignored
  `database/config.json` holding `active_project`, `git checkout` of a branch that tracks the file **overwrites it
  without a warning**, and switching back to develop **deletes it**. The setting and the onboarding flag are gone.
- This already happens to the onboarding flag today on D1, but piece 1 would make every project switch through an
  old branch erase the current project.

**Change:** D1 retires those 15 branches (piece 4 for them: copy out the `systems.md` section, keep the branch as an
old ref, never check it out again) **before** D1 starts using the setting. Doctor (section 9) gains a check: any
local brain branch that tracks `database/config.json` is reported, with this reason. Every machine runs it.

### 2. `project-python` "MUST resolve inside the project folder" refuses every venv on Linux and macOS (3.2). Verified.

- A venv's `bin/python` is a symlink to the system interpreter. On D1: `venv/bin/python -> python3`, which resolves
  to `/usr/bin/python3.12`, outside any project folder.
- A check that follows symlinks (`Path.resolve()`) would refuse every Linux and macOS venv. It fails loudly, but it
  makes `project-python` unusable everywhere except Windows.

**Change:** for the `python:` path only, check the path **as written** (normalised, symlinks not followed) lies
inside the project folder, and that a `pyvenv.cfg` sits in the venv folder above it. Scripts keep the full
resolve check, which is right for them.

### 3. MCP edit tools listed under `edits:` never reach the ticket gate (3.7, 7). Verified.

- The ticket gate is registered in develop's `.claude/settings.json` with a **fixed matcher list**:
  `Edit|Write|NotebookEdit|MultiEdit|mcp__UnityMCP__apply_text_edits|...`. Evidence capture's PostToolUse matcher is
  `Bash|PowerShell|Edit|Write|NotebookEdit|MultiEdit`, with no MCP tools at all.
- Claude Code only calls a hook for tools its matcher names. An `edits:` list read from `generated.json` is never
  consulted for an MCP tool the matcher leaves out, so a project's MCP edits would pass the ticket gate silently.

**Change:** register the ticket gate and evidence capture for the plain edit tools **plus `mcp__.*`**, and let each
hook decide inside, from the generation record, whether an MCP tool is an edit. Remove the `mcp__UnityMCP__*` names
from tracked `settings.json` in the same step (the spec already calls them project content on develop).

### 4. The changeover rule cannot diff branches that share no history with develop (6). Verified.

- "A branch that carries anything beyond its `systems.md` section" is computed from a diff against develop. For 15
  D1 branches `git merge-base develop <branch>` fails: their first commit is `fb81678`, develop's is `29b02ff`.
- Code that assumes a merge base either crashes or compares whole unrelated trees.

**Change:** `simplex project use` treats "no merge base" as its own case and refuses with a message saying the branch
is from old history and must be migrated by hand. It never guesses. (With change 1, D1 migrates these first anyway.)

### 5. Ref files that name agents must change with the prefix (3.4, 10). Verified.

- Generated roles are named `<project>--<name>`, so every ref file that names a project agent must use the new name.
- On D1, simplex_dashboard's ref file (line 160) uses `gameplay-implementer` as its generic implementer; it becomes
  `project-implementer`. The Android project's ref file names the game agents.

**Change:** section 10's migration inventory gains item 4: **agent names in the project's ref file**, rewritten to
the generated names (or to `project-implementer`) in the same step the roles move.

### 6. Shell-run brain tools should follow the session's project too (4.4 item 1; piece 1). Inferred.

- The relay pins the project from the session-start stamp (the Mac's finding D). But tickets and memory are written
  by brain tools the agent runs through the shell, and those read `project_resolver.py` live. After a mid-session
  `simplex project use`, hooks would follow the old project and ticket and memory writes the new one.
- The Windows reply noted that a SessionStart hook can export variables to the agent's shell through
  `CLAUDE_ENV_FILE` (Bash fully; PowerShell as plain `NAME=value` lines from Claude Code 2.1.296).

**Change (D1 builds it in piece 1):** the SessionStart hook exports `SIMPLEX_PROJECT` for the session through the
Claude Code translator, and `project_resolver.py` reads, in order: `SIMPLEX_PROJECT` (pinned at session start),
then `active_project`, then the branch. The setting-drift marker still warns about a mid-session switch. This is a
translator duty, so another agent later needs its own equivalent; until then the live setting is the fallback.

## A smaller note

Claude Code writes the user's "always allow" permissions into `.claude/settings.local.json` itself, possibly while
a session runs. The generator should read-modify-write only the keys in its record, atomically, and never rewrite
the whole file. Doctor's record check then catches a key Claude Code dropped. Inferred.

## Next

If D2 and L3 accept these six changes, the spec can lose its DRAFT status. D1 then starts piece 0 (its Windows
review-package CI fix), then retires its 15 old-history branches (change 1), then piece 1 with change 6, then piece 2.
