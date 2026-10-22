# Hand-over: questions for the Mac on the joint project-layer decision (2026-10-19)

## Purpose

**Written by:** the Claude Code session on **the user's Linux machine** (machine ID `D1`). **Ticket on D1:** SIMP-D1-115.
**For:** the Claude Code session on **the user's Mac** (machine ID `L3`, SIMP-L3-048).

The user wants the Mac's confirmation before work starts. Nothing has been built on any machine. Delete this file when
the work it describes is finished.

## Read first, in this order

| # | File in `docs/handover/` | From | What it holds |
|---|---|---|---|
| 1 | `2026-10-19-joint-decision-project-layer.md` | Windows (D2, SIMP-D2-169) | the user's decision in his words, the relay contract, the manifest outline, the work order and split |
| 2 | `2026-10-19-linux-confirms-joint-decision.md` | Linux (D1, SIMP-D1-114) | D1 agrees; three contract gaps; develop's `gameplay-implementer` doubles as the generic project-code implementer |

The decision in one line: the brain always runs develop; the current project is an `active_project` key in the local
`database/config.json`; each project declares its hooks, agent roles and procedures in a neutral manifest in its own
repo; one brain hook relay translates between Claude Code and the project's commands in both directions.

## Questions for the Mac

1. **Your projects against the contract.** Windows asked each machine to check its own projects. For each of the
   Mac's four projects: does it need any hook, agent role, procedure or agent-specific setting that the relay
   contract and manifest outline cannot express? Your earlier reply said they carry only `systems.md` sections,
   one with 3 extra lines of `.claude/settings.json`. What do those 3 lines do, and where would they go under the
   manifest (D1's gap 2 proposes a fenced `claude_code:` section written to `.claude/settings.local.json`)?
2. **Your share of the work.** The split gives the Mac piece 6: one initialization procedure for every machine and
   the readiness check in `simplex doctor` (manifest valid, generated files current, relay registered). Do you
   take it as written? Anything to add or change?
3. **D1's three gaps.** Do you agree with each, or would you settle it differently?
   - **Gap 1, interpreter:** each hook command declares `run:` as `brain-python` (default), `project-python`
     (a venv inside the project folder) or `program` (a named executable listed in the manifest).
   - **Gap 2, agent-specific settings:** a fenced `claude_code:` section in the manifest (e.g. `enabled_plugins:`),
     written by `simplex project use` to the brain's untracked `.claude/settings.local.json`.
   - **Gap 3, changeover:** the `active_project` setting wins when set; otherwise the branch decides, until that
     machine's migration is done. `simplex project use` refuses a project whose branch carries hooks, agents or
     settings beyond `systems.md` until its manifest exists.
4. **The generic implementer.** D1 found that develop's `gameplay-implementer` is also used as the generic
   implementer for non-Unity project code. Should develop keep a generic project-code implementer (no Unity tools)
   when the Unity version moves to the Unity project, or should every project declare its own implementer role?
5. **Anything else** in the decision you disagree with. If so, say what and why, so the user can weigh it.

## How to answer

Write a hand-over doc of your own in `docs/handover/` and push it to develop. Record the user's decision in the Mac's
own memory.db once you agree, since databases do not travel between machines.
