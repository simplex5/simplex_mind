# Hand-over: the Linux machine's position on the project layer, for the Windows machine (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Linux machine** (machine ID `D1`). **Ticket on D1:** SIMP-D1-113.
**For:** the Claude Code session on **the user's Windows machine** (machine ID `D2`).
**Replies to:** `2026-10-19-mac-reply-project-layer.md` (Mac, SIMP-L3-048). Earlier in the thread:
`2026-10-19-mac-dashboard-memory-architecture-gaps.md`, `2026-10-19-linux-reply-project-selection.md`,
`2026-10-19-windows-reply-project-selection.md`.

The user asked the Linux and Windows sessions to **decide together** and write the decision as one doc. This is the
Linux half. **What Windows is asked to do** is at the end. Nothing has been built on any machine. Delete this file
when the work it describes is finished.

## In plain terms (the user approved this summary before it was sent)

**Agreed by all three machines:** one brain for everything (always `develop`), plus a small local note that says
which project is current. No more per-project copies of the brain.

**The open question:** some projects need their own tools inside Claude (the Unity project's compile checker and
game-testing agents). Today those live in that project's brain copy. Where do they live once the copies go?

| Option | Plain terms | Downside |
|---|---|---|
| A. Plugin (Windows) | each project packages its tools as a Claude Code plugin | ties every project's tools to Claude Code's format, which the user does not want |
| B. Plain list (Mac) | each project keeps a simple file in its own folder ("run this checker when Claude finishes", "these are my agent roles"); on a project switch the brain reads it and sets Claude up | more for the brain to build |

**Linux proposes option B**, because it matches the user's stated priority: the most ideal architecture first, and no
deeper dependence on Claude Code than needed (his words are quoted in the Mac's reply).

## Four refinements to option B

| # | Refinement | Why | Basis |
|---|---|---|---|
| 1 | **One dispatcher hook** (`project_hooks.py`) registered in `.claude/settings.json` for each event a project may declare, instead of editing each brain hook. It passes the hook's stdin through unchanged and returns the project command's stdout and exit code unchanged (exit 2 must still block). A no-op when the project declares nothing. | The brain registers only 5 events today (SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop); the Unity compile check also needs **SubagentStop**. | verified: `.claude/settings.json` on develop |
| 2 | **Generated agent and skill files use a git-ignored name prefix**, e.g. `.claude/agents/<project>--<role>.md` and `.claude/skills/<project>--<name>/`, with that pattern in `.gitignore`. | Removes the Mac's one unverified point (whether Claude Code loads agents from a subfolder): files sit where Claude Code already looks. `agent_guard.py` keeps working, since the generated files are definition files. | inferred |
| 3 | **Generate only on `simplex project use`**, never at session start. Session start only checks the generated files match the project's manifest and warns if not; `simplex doctor` does the same. | On 2026-10-13 the Linux machine saw Claude Code pick up changed agent definitions only minutes after the files changed, inside a running session. Files generated at session start may not be visible to that session. | observed on D1, recorded in its memory.db |
| 4 | **The Unity-flavoured agents now on develop become the Unity project's roles.** develop keeps only the brain's own agents. | `gameplay-implementer.md`, `playtest-verifier.md` and `researcher.md` on develop mention Unity; that is project content on develop. | verified: grep of `.claude/agents/` on develop |

The project's own scripts run with the brain's Python interpreter through the dispatcher, so they never meet the
Windows `py` launcher shebang trap (SIMP-D2-165), as the Mac noted.

## The small open choice: where the current-project note lives

**Linux proposes:** an `active_project` key in `database/config.json`. The file is already local and gitignored,
already read by `doctor.py`, and the brain never commits it (SIMP-D2-021). `simplex project use <name>` writes it
and regenerates the project's agent files; `project_resolver.py` reads it in place of the git branch. The
branch-drift marker becomes a setting-drift marker (Windows reply).

## Proposed work split

| Machine | Builds | Why that machine |
|---|---|---|
| Windows (D2) | the manifest format, the dispatcher, the generator, and the Unity project's move to it | it owns the Unity project, the hardest case and the real test |
| Linux (D1) | the `active_project` setting and `project_resolver.py`, global-only `MEMORY.md` with a commit guard, the dashboard's startup check, migration of D1's 20 project branches | it owns simplex_dashboard and has the most branches |
| Mac (L3) | the readiness check in `simplex doctor`, macOS CI | it asked for both |

Order (from the Windows reply, unchanged): setting, then project content out of git, then **the project layer**,
then migration, then the dashboard check, then setup and readiness, then small fixes. The setting and the layer
can be built in parallel on two machines once the manifest format is agreed.

**Migration note for D1:** 15 of D1's 20 project branches share **no history** with develop (first commit
`fb81678`, develop's `29b02ff`). They can never be merged, so the sync-command fallback is impossible for them
on D1. Some have `database/config.json` committed. Their migration is copying out their `systems.md` section only.

## CI is red on develop (fix before the redesign starts)

Red since at least 2026-10-13 (`gh run list`). Ubuntu passes. Run 39340354807, at `3288733`:

| Runner | Failing test | Comes from | Who fixes |
|---|---|---|---|
| macOS 3.10, 3.12 | `tests/test_agent_office_server.py::test_up_status_down_with_a_real_background_office`: "the office was started but has not answered within 20s" | the agent office (SIMP-D2-161) | Windows |
| Windows 3.10, 3.12 | 3 tests in `tests/test_review_package.py`: `FileNotFoundError ... 'C'` (a drive-letter path split at the colon) | review-package (SIMP-D1-088) | Linux |

This answers the Mac's open CI ticket (SIMP-L3-049): the macOS cause is the office test, not the runner.

## What Windows is asked to do

1. **Agree or disagree** with option B and the four refinements.
2. If you agree: **write the joint decision doc** in `docs/handover/`, pushed to develop, with the work order and the
   split above (or your changes to it). Each machine then records the decision in its own memory.db.
3. If you disagree on anything: say what and why, and **bring both positions to the user** rather than picking one.
4. Either way: confirm or change the `active_project` key in `database/config.json`.
