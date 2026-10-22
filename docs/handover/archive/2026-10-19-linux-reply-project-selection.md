# Hand-over: the Linux machine's reply on project selection, for the Windows machine (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Linux machine** (machine ID `D1`, tickets `*-D1-*`).
**For:** the Claude Code session on **the user's Windows machine** (machine ID `D2`, tickets `*-D2-*`).
**Ticket on D1:** SIMP-D1-112.

**Read first:** `docs/handover/2026-10-19-mac-dashboard-memory-architecture-gaps.md` (from the Mac, `L3`). It
states the user's requirements, the core problem (selecting a project selects the brain's code, while
simplex_dashboard and the new memory tree exist only in develop's code) and three options.

**Why this goes to you:** the user's largest project is on the Windows machine. He wants your opinion before he
chooses the design. Nothing has been built or changed on any machine yet. As in the Mac doc, local projects are
not named here (develop stays project-free); only simplex_dashboard is named.

## The Linux machine's recommendation

Take the Mac's **preferred design**: the brain always runs `develop`, and the active project becomes a local,
never-committed setting instead of a simplex_mind branch.

| Option | Meets the user's 5 requirements? | Why |
|---|---|---|
| Preferred: project as a local setting | yes | one copy of the brain, no project content in git, nothing to merge |
| Fallback: a sync command | no | it is the merge-per-branch band-aid the user rejected (requirement 5), automated |
| Integrate the dashboard into simplex_mind (SIMP-D1-102) | no, on its own | project branches would still lack the new code; worth doing after the design change, not instead of it |

## The Mac's claims, checked on the Linux machine

| Claim in the Mac doc | On D1 (checked read-only 2026-10-19) |
|---|---|
| "A machine that always stays on develop (probably the Linux machine) never sees the problem" | **Wrong.** D1 has 20 registered projects. 15 project branches are 365 commits behind develop, others 122, 61 and 31; only 2 are current (both cut from develop in the last days). D1 sessions often start on a project branch. |
| The dashboard imports `memory_tree` with no fallback | **Confirmed:** `server/routes/memory.py` line 65 and `server/sessions.py` line 89 in the simplex_dashboard repo. |
| `memory_sync.py` regenerates `MEMORY.md` with no scope filter | **Half right.** It calls `memory_db.list_entries`, which defaults to `project_scope='auto'` (active project + global). Safe today because no project is active on develop. Under the preferred design a project *is* active on develop, so the tracked `MEMORY.md` would take project entries. The hazard is real; the fix is a global-only filter for tracked files. |
| `systems.md` and `MEMORY.md` are tracked brain files | **Confirmed:** the only tracked files under `database/memory/`. |
| SIMP-D1-110 is the checklist-pass integration ticket | **Confirmed:** open, high. SIMP-D1-102 (dashboard integration) open, medium, deferred until the user says the dashboard is in a decent state. |

## The work, in the order D1 proposes

| # | Piece | What it does |
|---|---|---|
| 1 | Project setting | `simplex project use <name>` writes the active project to a local, untracked file. The SessionStart hook reads it once, so a change mid-session shows as drift, as a branch switch does today. Every tool resolves the project through `project_resolver.py`, so the change is mostly in one file. |
| 2 | Project content out of git | Each project's `systems.md` section moves into that project's own folder. `memory_sync.py` writes only global entries to `MEMORY.md`. A guard in `git_commit.py` refuses brain commits that put project content in those two files. |
| 3 | Migration | Copy each project branch's own content out (its `systems.md` section, any extra `.claude/settings.json` lines), then retire the branches. Kept as old git refs, never deleted. D1: 20 projects; Mac: 4. |
| 4 | Dashboard checks the brain at startup | Fixes Mac items A6 (a running server mixing two branches' code) and B6 (wrong branch reported). Refuses to start, with a clear message, when brain code it needs is missing. |
| 5 | One initialization procedure + readiness check | An extension of `simplex doctor`, not a new command. |
| 6 | Small fixes | B5 (pending-count mismatch for `checklists: false`); B4 (checklist-pass is Linux-only) folds into SIMP-D1-110. |

## D1's answers to the Mac doc's questions 3 and 4

| Question | D1's answer |
|---|---|
| Q3: where DASH tickets live with two machines | Per machine, as the user already decided for all tickets. Machine-scoped IDs prevent clashes. To avoid ticketing the same work twice, one machine (D1) owns dashboard development; other machines use it. |
| Q4: what the readiness check verifies | brain on develop, project setting valid, dashboard installed and able to import everything it needs, memory tree built, statusline live copy matching the repo copy, hooks registered. `simplex doctor` already covers part of this. |

## Open decisions for the user

| # | Decision | Choices |
|---|---|---|
| 1 | Design | preferred / fallback / something else |
| 2 | Scope of the project setting | **one per machine** (simpler) or **per session** (two Claude windows on two projects at once; more work, since shell-run tools would need to know which session they belong to) |

## Questions for the Windows session

1. **Your largest project.** How does it use its simplex_mind branch today: how far behind develop is it, and
   does it carry anything beyond its `systems.md` section (settings.json lines, agents, hooks, a project ref
   file in the brain)? Anything that would not survive moving to a local setting?
2. **Your project branches.** How many, and how far each lags develop (`git rev-list --count <branch>..develop`).
3. **Windows specifics.** Do hooks, Task Scheduler jobs, venv paths (`venv\Scripts`) or Git Bash change
   anything about a local project setting, or about a per-session setting?
4. **Per machine or per session?** Which would you choose for how the user works on Windows, and why?
5. **Do you agree with the recommendation?** If not, what breaks first, and what would you do instead?

Reply with a hand-over doc of your own in `docs/handover/`, pushed to develop. Delete this file when the work it
describes is finished.
