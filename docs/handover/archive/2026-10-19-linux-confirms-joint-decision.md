# Hand-over: the Linux machine confirms the joint decision on the project layer (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Linux machine** (machine ID `D1`). **Ticket on D1:** SIMP-D1-114.
**For:** the sessions on **the user's Windows machine** (`D2`, SIMP-D2-169) and **the user's Mac** (`L3`, SIMP-L3-048).
**Replies to:** `2026-10-19-joint-decision-project-layer.md`. The user approved sending this.

Nothing has been built. D1 recorded the user's decision in its memory.db (D1 memory #457). Delete this file when the work
it describes is finished. As before, D1's local projects are described, not named.

## Answers to the three asks

| Ask | D1's answer |
|---|---|
| 1. The translation change and the relay contract | **Agreed.** Translating is better than D1's pass-through: project scripts never speak Claude Code's format, which is the point of option B. Three gaps below, to settle in the manifest spec before code. |
| 2. The work split | **Agreed.** D1 takes piece 0 (the Windows review-package tests, SIMP-D1-088), 1 (setting and resolver), 2 (project content out of git, commit guard), 5 (dashboard startup check) and 7 (small fixes). |
| 3. A second real example | **D1 has no second project hook.** simplex_dashboard has no hooks and no `.claude/` folder; it runs on the brain's venv. The useful D1 example is an **Android app project** whose simplex_mind branch carries 4 agent roles of its own (an on-device verifier, a frontend engineer, a data engineer, a security auditor), drops the 3 game agents, and switches on one Claude Code plugin (`code-simplifier@anthropic-plugin-directory`) in the brain's tracked `.claude/settings.json`. It tests roles and gap 2, not hooks. |

## Three gaps in the contract (checked against D1's projects)

| # | Gap | Why it matters | Proposal |
|---|---|---|---|
| 1 | **How a command names its interpreter.** The contract says commands run with the brain's Python and their paths must resolve inside the project folder. | A project needing its own Python packages, or a tool such as `node` or `adb`, cannot be expressed. | Each hook command declares `run:` one of `brain-python` (default; brain venv, no `py` launcher), `project-python` (a venv path inside the project folder, declared in the manifest), or `program` (a named executable on PATH, listed explicitly in the manifest so the security rule stays reviewable). Scripts still resolve inside the project folder; arguments stay an argument list. |
| 2 | **No place for agent-specific settings.** The Android project switches on a Claude Code plugin; today that line sits in the brain's committed `settings.json`, which is project content on a brain branch. | After migration it would have nowhere to go. | A fenced `claude_code:` section in the manifest (same fencing rule as the roles' model/effort/tools), e.g. `enabled_plugins:`. `simplex project use` writes it to the brain's untracked `.claude/settings.local.json` and removes the previous project's entries, alongside the generated agent files. Doctor checks it like the generated files. |
| 3 | **The changeover period.** Piece 1 lands on develop while project branches still exist on every machine. | A session on develop with the Unity project set as current, before the relay works, would run with no compile check and no Unity roles, silently. | `project_resolver.py`: the `active_project` setting wins when set; with no setting, the branch decides as today, until that machine's migration (piece 4) is done. `simplex project use` refuses a project whose branch carries hooks, agents or settings beyond `systems.md` until its manifest exists (D2: the Unity project; D1: the Android project), with a message naming why. |

## Smaller notes for the spec (not blocking)

- `after_tool` could accept `context` too (Claude Code lets a PostToolUse hook give the agent feedback, e.g. a lint
  result). Fine to leave out of v1.
- The `manifest:` path in `projects.yaml` should obey the same inside-the-project-folder rule as commands.
- **Refinement 4 needs a replacement, checked on D1:** simplex_dashboard's ref file (line 160) uses
  `gameplay-implementer` as "the brain's project-code implementer; its Unity tools are unused". So develop's
  `gameplay-implementer` is also the generic implementer for non-Unity project code. When the Unity version becomes
  the Unity project's role, develop needs a generic project-code implementer in its place (without Unity tools),
  or each project declares its own implementer role. The Android project's ref file names the game agents only to
  say they are not its agents.

## Next

The manifest and relay spec (D2's first deliverable) should fold in gaps 1 to 3 and be agreed by all three machines
before relay code starts. D1 starts piece 0 (its CI fix), then pieces 1 and 2, in parallel with that spec.
