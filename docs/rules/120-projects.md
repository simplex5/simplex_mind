# 120 Projects: navigation, switching, adding, private folders, ref files

Rule file 120 of the index in CLAUDE.md. Read it whole before the work it covers.

```yaml
# projects.yaml — maps project names to paths
machine: L1  # this machine's ticket-ID segment (e.g. L1 = laptop 1, D1 = desktop 1)
projects:
  my-project:
    path: ~/projects/my-project
    ref_file: CLAUDE.md.ref
    ticket_prefix: PROJ
    # branch: my-project      # only for a project still in branch mode (no new project gets one)
```

- `projects.yaml` is a **local config file** (gitignored, never committed). It is identical everywhere — not per-branch.
- The active project is resolved in this order (project layer, SIMP-D1-121): this session's project,
  fixed at session start when the setting below is set; `SIMPLEX_PROJECT`, exported into the agent's
  shell at session start; the `active_project` setting in the local `database/config.json`; and last
  the current simplex_mind git branch (whichever project's `branch:` matches). With no setting the
  branch alone decides, exactly as before (**branch mode**). A session that started with no project
  keeps none, whatever the setting says (SIMP-D2-211).
- **A tab keeps its project** (one running Claude Code, SIMP-D2-211): across `/clear` and a compaction.
  It is recognised by `CLAUDE_PID`, the Claude Code process id (not a documented variable); when a hook
  does not get it, a `/clear` takes the setting as before and the SessionStart row in hooks.db says
  `pid=missing`. A fresh `claude` starts on the last project switched to; a resumed session keeps its project.
- A project still in branch mode has a dedicated `branch` in simplex_mind (until its migration
  to the project layer archives it); a project added since C13a has none.
- **To switch projects:** `simplex project use <name>` writes the setting and generates the project's agents,
  skills and MCP servers from its manifest, beside those of projects generated before (it refuses a project whose
  old brain branch still carries more than its systems.md section). Each session uses only its own project's
  `<project>--` agents and skills: the others are listed but refused, and a branch-mode session uses none.
  `simplex project use --clear` clears the
  setting only, and it or `simplex project use <other>` is all leaving a project needs. `simplex project clean <name>|--all`
  removes generated files: only right before a `git checkout` of a brain branch, on the user's word; it refuses while
  a session of that project was active in the last 24 hours unless `--user-confirmed "<the user's words>"` is passed
  (SIMP-D1-259). To switch a tab, run the command
  inside it (`! simplex project use <name>`, or ask the agent), then `/clear`: the command records that tab's
  waiting switch, and `[setting-drift: this tab moves to <name> at /clear]` shows only in that tab until then.
  The same command in a separate terminal changes only what new sessions start on; other open tabs keep their
  project. A waiting switch survives a compaction; a `/resume` typed in that tab, or closing the tab, forgets it
  (run the command again).
  Branch mode stays reachable: the way back is `simplex project use --clear`, then on the user's word
  `simplex project clean --all`, then `git checkout <branch>`; with no setting, `git checkout <branch>` in simplex_mind switches as before. On `master` or `develop` with no setting, no project is active. Never check out a brain
  branch that tracks `database/config.json` (`simplex doctor` lists them): git erases the local file.
- **To add a project** (SIMP-D1-139): `simplex project add <name> --path <dir> --prefix <PFX> [--ref-file <file>]`
  registers it with no `branch:` and creates its ref file, `simplex-systems.md` and ticket database in the project's own
  folder when missing (never a brain branch, never a commit there); a `simplex.yaml` only when the project
  needs its own agents, skills, hooks or MCP servers (docs/project-layer-spec.md section 3); then
  `simplex project use <name>`. An existing project on a new machine: clone its repo, then the same
  `simplex project add` with its existing prefix and `--ref-file` naming its ref file when that is not
  `CLAUDE.md.ref` (its files are kept), then `simplex project use`.
  `branch:` stays only on a project still in branch mode.
- **Private folders** (SIMP-D2-220): a projects.yaml entry's `private_paths:` (a list or a comma-separated
  string, each relative to its `path`) names folders no agent tool call may name; `private_data_guard.py` refuses
  any Read, search, edit or shell command that does, so the user's data never enters the conversation.
- CLAUDE.md protocols are shared — protocol changes land on `develop`, merge to `master` once verified, then project branches merge from `master` (ask the user which).

### Ref files are agent-agnostic

`ref_file` is a **single key**, so a project has exactly ONE reference file and *every* agent —
Claude Code, Codex, Cursor, Windsurf — reads that same file. The filename is cosmetic; the
indirection is what matters, and one key means two agents can never disagree about which file
is authoritative. There is no per-agent project instruction file, and adding one would mean
changing this schema.

**Every project folder is uniform: its ref file is its only instruction file** (SIMP-D1-242, user
decision 2026-11-13). Claude Code and every other agent are launched only from simplex_mind, never
inside a project folder, so a project holds no `CLAUDE.md`, `AGENTS.md` or pointer file beside its
ref file, and nothing plans for a launch from inside a project. The one exception is an upstream's
file in a fork (Capitalisman's `AGENTS.md`), which the project's ref file marks with the line
``- Upstream file kept: `AGENTS.md` ``. A second instruction file found in a project is never simply deleted:
its facts that are still true in the code are cherry-picked into the ref file first (checked against the code,
not copied), then the file is removed in the same commit (user decision 2026-11-13).

So **a project ref file carries project FACTS, not agent workflow.** Facts stay true whichever
agent reads them: paths, git rules and branch names, tech stack and versions, engine/meta-file
handling, ticket prefix, testing conventions.

**If a project genuinely needs agent-specific workflow, fence it under a heading that names the
agent** — e.g. `## Claude Code only — subagent delegation`. Any other agent then knows to skip
that section instead of attempting instructions for tools it does not have. An *unfenced*
agent-specific instruction is the defect; the content itself is legitimate.

Why this matters concretely: the brain has two instruction files (CLAUDE.md and AGENTS.md)
*because* agents need different instructions — but projects have one. Writing "always delegate
to `gameplay-implementer`, `playtest-verifier` must PASS before done" unfenced into a ref file
hands binding orders to an agent with no subagents at all. It will either try and fail, or
discard its project instructions wholesale. Both are worse than the rule.
