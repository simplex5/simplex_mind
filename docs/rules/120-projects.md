# 120 Projects: which is active, switching, adding, settings, ref files

Rule file 120 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## projects.yaml

```yaml
machine: L1          # this machine's segment of every ticket and memory id
projects:
  my-project:
    path: ~/projects/my-project
    ref_file: AGENTS.md.ref
    ticket_prefix: PROJ
    # branch: my-project      # only a project still in branch mode; no new project gets one
```

- It is local config: git-ignored, never committed, and the same on every branch.
- Per-project settings beside `path`:
  - `private_paths:` folders, relative to `path` (a list or one comma-separated string), that no agent
    tool call may name. `private_data_guard.py` refuses any read, search, edit or shell command that
    does, so the user's data never enters the conversation.
  - `checklists: false` turns Careful checklists off for that project (rule 410). Only the user decides
    it; once they have, add the line yourself to every project the decision covers, never hand the
    edit back to them. projects.yaml shows which projects have it.
  - `commit_db: true`: the project keeps its databases in its own git repo (rule 320).

## Which project is active

- In a Hermes or Antigravity CLI session: that session's own record in `database/hooks.db`
  (`hermes_project` keyed on `HERMES_SESSION_ID`, or `agy_project` keyed on
  `ANTIGRAVITY_CONVERSATION_ID`; with none yet, its SessionStart stamp); never `SIMPLEX_PROJECT`,
  the setting (`database/config.json`) or the branch. Otherwise, in this order: the session's
  project, fixed at session start; `SIMPLEX_PROJECT`, exported into the agent's shell at session
  start; `active_project` in the local `database/config.json`; the brain's git branch, when a
  project's `branch:` matches it (branch mode, used only when there is no setting).
- A session that started with no project keeps none, whatever the setting says.
- A tab (one running Claude Code) keeps its project across `/clear` and a compaction. It is recognised
  by `CLAUDE_PID`, which Claude Code does not document; without it a `/clear` takes the setting, and the
  SessionStart row in hooks.db says `pid=missing`.
- A fresh session in Claude Code starts on the last project switched to; a resumed session keeps its own.
- On `master` or `develop` with no setting, no project is active.
- A Hermes or Antigravity CLI session keeps its own project: a record in `database/hooks.db` keyed on
  `HERMES_SESSION_ID` (`hermes_project`) or `ANTIGRAVITY_CONVERSATION_ID` (`agy_project`), never the
  shared setting or git branch. A fresh Hermes session or fresh Antigravity CLI tab starts with no
  project (pre-existing stamped Antigravity tabs inherit their `SessionStart` stamp); an
  Antigravity tab persists its active project across `/clear` and `/resume` via a dedicated
  `agy_tab` pointer row in `database/hooks.db` (keyed on the interactive `agy` ancestor process,
  synced on root `SessionStart` and root `PreInvocation` turn 0), and root `SessionStart` injects
  the project's `ref_file` inline in Step 1 of a 2-step `injectSteps` payload whenever its formatted
  section is `<= 46,080` UTF-8 bytes (falling back to `read_file` above that). A delegated subagent
  child follows its parent's project (`follow` row / `ANTIGRAVITY_ROOT_CONVERSATION_ID` fallback),
  does not use `agy_tab` or `--agy-inline-ref`, and cannot switch.

## Switching

- `simplex project use <name>` writes the setting and generates that project's agents (for `.claude/agents/`,
  `.agents/agents/`, and `.hermes/agents/`), skills (`.claude/skills/` and `.hermes/skills/`), and MCP
  servers beside those of other projects. It refuses a project whose old brain branch still carries more
  than its systems.md section.
- To switch a tab: run it in that tab (`! simplex project use <name>`, or ask the agent), then `/clear`.
  The tab shows `[setting-drift: this tab moves to <name> at /clear]` until then. The switch survives a
  compaction; a `/resume` in that tab, or closing the tab, forgets it: run the command again.
- The same command in another terminal changes only what new sessions start on. Open tabs keep theirs.
- Inside a Hermes or Antigravity CLI session, `simplex project use <name>` and `--clear` switch that
  session at once (no `/clear`) and leave the shared setting (`database/config.json`) and every other
  session as they are; the next prompt demands the new project's ref file.
- A session uses only its own project's `<project>--` agents and skills; the others are listed but
  refused. A branch-mode session uses none.
- Leaving a project: `simplex project use --clear` (clears the setting) or `simplex project use <other>`.
  Nothing else is needed.
- `simplex project clean <name>|--all` removes generated files, only right before a `git checkout` of a
  brain branch, and only on the user's word. It refuses while a session of that project was active in
  the last 24 hours unless `--user-confirmed "<the user's words>"` is passed.
- Back to branch mode: `simplex project use --clear`, then on the user's word `simplex project clean
  --all`, then `git checkout <branch>`. With no setting, `git checkout <branch>` alone switches.
- Never check out a brain branch that tracks `database/config.json` (`simplex doctor` lists them): git
  erases the local file.

## Adding a project

- `simplex project add <name> --path <dir> --prefix <PFX> [--ref-file <file>]` registers it with no
  `branch:` and creates, when missing, its ref file, `simplex-systems.md` and ticket database in its own
  folder. It never makes a brain branch and never commits there. Then `simplex project use <name>`.
- A `simplex.yaml` manifest only when the project needs its own agents, skills, hooks or MCP servers
  (docs/project-layer-spec.md, section 3).
- An existing project on a new machine: clone its repo, run the same `simplex project add` with its
  existing prefix (default `AGENTS.md.ref`; an existing `CLAUDE.md.ref` is detected and kept
  automatically; pass `--ref-file` for any other name), then `simplex project use`.
- A project still in branch mode keeps its brain branch until it is migrated.
- Brain instruction changes land on `develop`, merge to `master` once verified, and reach a project
  branch from `master` only on the user's word, branch by branch.

## Ref files

- Size ceiling: keep every project's ref file under **46,080 bytes and 800 lines** (Antigravity CLI's
  single-read cap; recommended target **<= 20-30 KB**) so every runtime loads it in a single read
  without silent truncation.
- Lean-ref + `docs/code-map.md` split pattern: keep operating rules, commands, git/testing
  conventions, architecture invariants, and use facts in the ref file; move large file trees, schema
  inventories, endpoint catalogs, or component maps into `docs/code-map.md` (or linked `docs/*.md`)
  and link to them from the ref file.
- `simplex doctor` warns (`ref file sizes`) whenever any registered project's `ref_file` exceeds
  46,080 bytes or 800 lines.
- `ref_file` is one key, so a project has exactly one instruction file and every agent (Antigravity
  CLI, Codex, Cursor, Windsurf, Hermes, Claude Code) reads that same file. There is no per-agent project file.
- It is the project folder's only instruction file. Agents are launched only from simplex_mind, so a
  project holds no `CLAUDE.md`, `AGENTS.md` or pointer file. The one exception is an upstream's file in a
  fork, which the ref file marks with the line ``- Upstream file kept: `AGENTS.md` ``.
- A second instruction file found in a project is never simply deleted: first copy into the ref file
  its facts that are still true in the code (checked against the code, not copied blind), then remove
  the file in the same commit.
- A ref file holds project facts: paths, git rules and branch names, tech stack and versions, engine and
  meta-file handling, the ticket prefix, testing conventions, and how it is used: which machines the
  user works from, how they start it and open what it produces, which install or copy is the live
  one, and what else writes in the project (another agent, a running job).
- Workflow for one agent goes under a heading that names it (e.g. `## Antigravity CLI only — ...`,
  `## Claude Code only — ...`, or `## Hermes Agent only — ...`), so another agent skips it. An unfenced agent-specific order is the defect: an agent
  without subagents told "always delegate to the implementer" either fails or drops the whole file.
