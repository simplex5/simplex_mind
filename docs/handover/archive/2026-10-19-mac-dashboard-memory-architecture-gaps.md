# Hand-over: making simplex_dashboard and the new memory system work on a machine with projects (from the user's Mac, 2026-10-19)

## Purpose and scope

**Written by:** the Claude Code session on **the user's Mac** (macOS MacBook Air, simplex_mind machine ID `L3`; its
tickets are numbered `*-L3-*`).
**For:** the Claude Code session on **the user's Linux machine** (paths `/home/simplex/...`, machine ID `D1`; tickets
`*-D1-*`), where simplex_dashboard was built. **the user's Windows machine** (machine ID `D2`, tickets `*-D2-*`)
appears only where its tickets show up.

**the user's goal, in his words:** "the main goal i need is to have the dashboard and new memorysystem working,
while maintaining the core functionality of simplex_mind".

**Scope.** The aim is that simplex_mind and simplex_dashboard **work the same way on every machine**. It is not
to share projects between machines: each machine's projects stay local to it. The Mac has four registered
local projects; they are not needed on the Linux machine and are not named here. They matter only because
they are how the problem below showed up.

Tickets, memory.db, the memory tree and conversation history stay on each machine (the user's decision). This
file quotes no memory contents. Delete it when the work it describes is finished.

## Requirements (from the user)

1. **develop and master stay project-free.** In the user's words: "the reason the main brain is on develop and
   seperate from other projects is because the original intention was to make this system easily accessible
   to others via github. if there are a ton of ties to my local projects via develop it would be a mess to
   clean up everytime we do a push to origin. it's already a mess to clean up to push to origin as it is".
2. **The dashboard and the new memory system work in every session**, including while a project is active.
3. **simplex_mind's core functions are kept**: tickets, memory, checklists, hooks, conversation history.
4. **The same architecture on every machine**, whatever projects it has.
5. **No band-aids.** Merging develop into each project branch by hand after every change is the band-aid
   the user rejected.

## The core problem

**In simplex_mind, selecting a project selects the brain's code.** A project is activated by checking out its
own simplex_mind branch (CLAUDE.md: "the active project is derived from the current simplex_mind git branch").
From that moment every hook, script, setting and agent definition runs from that branch's copy of the brain.

The dashboard and the new memory system exist only in develop's copy. So on any machine with projects, both
stop working as soon as a project is selected, and they stay broken until someone merges develop into that
project's branch. On the Mac, the user works mostly inside a project, so the brain is usually not on develop. A
machine that always stays on develop (probably the Linux machine) never sees the problem.

**What the project branches actually carry.** On the Mac, apart from `testing/`, each project branch differs
from develop only by its own section in `database/memory/systems.md` (one branch also has 3 extra lines in
`.claude/settings.json`). Each project branch is a full, aging copy of the brain whose only real job is to say
which project is active.

**Why branches were chosen.** CLAUDE.md: "No flag to toggle, no state to drift". The branch could not be
forgotten or set wrong. That held while the brain changed rarely. It stopped holding once the brain gained a
dashboard and a memory system that change every week: every brain change now needs one merge per project
branch on every machine, and between merges the project sessions run stale code against a memory.db that
develop's code has already upgraded.

**Branches are also what make pushing messy.** Project content (the systems.md sections) is committed inside
the brain repo, on the project branches. That causes the conflict on every develop merge, the `testing/`
stripping, and the guard that stops project branches from ever being pushed.

## Recommendation from the Mac session

The choice is the user's, made with the Linux session. Integrating the dashboard into simplex_mind (the original
plan, set aside as too time-consuming) stays an open option alongside these.

**Preferred: stop selecting the project with a brain branch.**
- The brain always runs develop on every machine.
- The active project becomes a local setting that is never committed, beside the already-local
  `projects.yaml` (for example `simplex project use <name>` writing it, or the project taken from the folder
  the session starts in). The statusline and the session digest already show the active project, so the
  setting stays visible.
- Each project's own facts (today its systems.md section) move into that project's own folder or repo, the
  way its ref file already lives there.
- Against requirement 1, this should make pushing cleaner, not messier: no project content anywhere in git,
  no project branches, nothing to strip, nothing for push_guard to stop.
- **Condition:** brain tools must never write project content into files git tracks in the brain repo.
  Today's hazards: `memory/memory_sync.py` regenerates the tracked `database/memory/MEMORY.md` from memory.db
  with no scope filter (harmless today only because no project is active on develop), and
  `database/memory/systems.md` is tracked and where systems are registered. The CLAUDE.md guardrail that
  project registrations never land on develop or master would need enforcing in code (a commit or push guard),
  not only in prose.
- Needs a migration for a machine that already has project branches (the Mac has four).
- Side benefit: two sessions could work on two projects on one machine at once, which one checkout cannot do
  today.

**Fallback, if the preferred design is too big for now: one sync command** (the user's idea). For example
`simplex sync-projects`: merge develop into every project branch with fixed rules for the known conflicts
(keep each project's systems.md section; one agreed rule for `testing/`), stop on anything else, run the tests;
and the session digest warns when the active project's branch is behind develop. New sessions would not have
to work out the merges. It is still maintenance, not a fix: it keeps project content in git and keeps the
copies aging between syncs.

**Either way:**
- **One initialization procedure** that leaves any machine (Mac, Linux, Windows) in the same working state:
  the brain on develop, local projects registered, simplex_dashboard installed and registered (with a decided
  home for its DASH tickets), the memory tree built, the statusline live copy installed, checklist tools that
  work on every OS. It ends in one command that proves the machine is ready, plus a migration path for an
  existing machine like the Mac.
- **The dashboard checks the brain it runs against** when it starts, and says clearly when it cannot run on it,
  instead of failing screen by screen.

## Evidence (checked on the Mac on 2026-10-19)

Each claim was checked read-only with `git show` / `git ls-tree` / the dashboard's API, unless marked
"inferred". Tags: **[core]** follows from the core problem, **[init]** missing or manual setup,
**[records]** per-machine tickets and state, **[bug]** a small dashboard bug.

**A1 [core] The dashboard needs develop's brain code.** It imports brain modules from whatever branch the
brain is on (dashboard rule 5), and its README requires develop. Brain functions it calls that are missing:

| Brain branch on the Mac | Missing |
|---|---|
| develop | nothing |
| master | `memory/memory_tree.py` (whole file), `conversation_db.USAGE_TOTAL_SQL`, `session_digest._get_resume_line` |
| project branches 1 and 2 | `memory/memory_tree.py` |
| project branch 3 | `memory/memory_tree.py`, `USAGE_TOTAL_SQL`, `_get_resume_line` |
| project branch 4 | `memory/memory_tree.py`, `ticket_db.add_finding`, `USAGE_TOTAL_SQL`, `_get_resume_line` |

`server/routes/common.py memory_tree()` and `server/sessions.py` import `memory_tree` with no fallback, so at
least the Memory and Sessions screens fail while a project is active. Master fails too, so CLAUDE.md's
"project branches merge from master" would not help.

**A2 [core] The new memory system is live only while the brain is on develop.** The Mac's memory.db (one file,
shared by all branches) is at schema 6; every branch but develop carries migrations up to 5. In a project
session the recall hook is the pre-tree one, and memory writes, retirements and supersedes made there do not
update the tree's links and keywords. Inferred: the tree drifts silently until the brain is back on develop.

**A3 [core] Protocol lags in project sessions.** Hooks, `.claude/settings.json` and `.claude/agents/*.md` run
from the checkout, so a project session runs whatever protocol its branch last received.

**A4 [core] Bringing develop into a project branch is manual and always conflicts.** A read-only
`git merge-tree` showed conflicts on all four of the Mac's project branches: `database/memory/systems.md`
(each branch's own section) and `testing/**` (rename/delete, because project branches drop testing/).
`git_commit.py` automates only develop to master. The Mac's project branches lag develop by 28, 28, 60 and 67
commits.

**A5 [core] Brain checklists vanish from the dashboard while a project is active.** Project branches drop the
brain's `testing/` folder: with the brain on a project branch, the dashboard's overview showed 0 pending
simplex_mind checklists (16 were pending on develop minutes earlier). Their saved marks stay in `data/marks/`
with nothing to show them on.

**A6 [core] A running dashboard server can mix two branches' code** (inferred from how Python imports work).
Brain modules are imported lazily and kept, so a branch switch under a running server leaves early imports
from the old branch and later ones from the new. Nothing detects it.

**B1 [init] Registering the dashboard as a project is not part of installing it.** The README's steps (clone,
`bin/install`, `simplex-dashboard`) add no `projects.yaml` entry, so on the Mac the dashboard's own checklists
and tickets are invisible. Its simplex_mind branch exists only on the Linux machine (project branches are
never pushed), and its DASH tickets exist only in the Linux machine's database: registering it on the Mac
would start a second, separate DASH ticket history.

**B2 [records] Dashboard state is per machine.** `data/` (marks, captures, notes, profiles, settings) is
git-ignored and local.

**B3 [records] Checklists for another machine's tickets cannot be finished.** simplex_mind's `testing/`
travels by git, so the Mac's dashboard lists checklists for Linux and Windows tickets, but Add finding and
closing go through the local ticket database, which does not hold them. On 2026-10-19, 10 of the 16 pending
brain checklists on the Mac were for Linux or Windows tickets.

**B4 [init] `tools/checklist-pass` assumes Linux and the dashboard project.** `make_sandbox.sh` uses GNU
`sed -i` (fails on macOS) and exits unless simplex_dashboard is registered; `apply_marks.py` is hard-wired to
project `simplex_dashboard`; the brief template points at Linux Playwright and Chrome paths. The Mac session
wrote a macOS, any-project port for its own pass (`make_sandbox_mac.sh`, `apply_marks_any.py`, in the Mac's
`.work/SIMP-L3-047/tools/`); the user can send them across. SIMP-D1-110 on the Linux machine is the integration
ticket.

**B5 [bug]** For a project with `checklists: false`, `/api/checklists` lists its checklists as pending while
`/api/overview` counts 0 for it.

**B6 [bug]** `/api/projects` reported simplex_mind's branch as `master` while the Mac's brain was on a project
branch.

**C1 [init] Memory system state on the Mac.** The memory tree is built. Recall piece 4a (activation recall
over the tree) is on develop as an unreviewed WIP commit (`21a145b`), live whenever the brain is on develop,
never run on Windows. Pieces 5 to 7 (reply check, refile loop, reset on compaction) and the rollout ticket (a
machine without a tree says so at session start, SIMP-L3-044) are open. The earlier hand-over
`docs/handover/SIMP-L3-033-recall-scoring.md` has the details.

**C2 [records] One piece of work, two tickets.** The recall scoring battery is open on the Mac as SIMP-L3-046
and was built on the Linux machine as SIMP-D1-098. Ticket databases are per machine and nothing notices the
overlap; the same holds for any work handed between machines.

**E1 [init] Per-machine drift on the Mac.** The live statusline (`~/.claude/statusline.sh`) had fallen
behind the repo copy and was copied over by hand on 2026-10-19; keeping the two in step is a manual rule.
Claude Code on the Mac is 2.1.304 against the verified 2.1.293 (doctor warns). `~/.simplex-work` on the Mac
still holds 18 folders from before papers moved into `<repo>/.work`.

## What the Mac session did on 2026-10-19, and did not do

Did: an agent pass over the Mac's pending checklists, following simplex_dashboard's
`docs/handover/2026-10-19-checklist-agent-pass.md` (SIMP-L3-047), with the evidence loaded into the Mac's
dashboard runner; on develop, two waived checklists archived and stale step text corrected in eight brain
checklists (both pushed with this file).

Did not: merge develop into any project branch, register simplex_dashboard on the Mac, or change any
dashboard code. The user paused those until the design is decided.

## Questions for the user and the Linux session

1. Preferred design, fallback, or integrating the dashboard into simplex_mind?
2. If the active project becomes a local setting: where it lives, how the statusline and digest show it, and
   how tools check it before writing.
3. Where do DASH tickets live when two machines work on the dashboard, and how is the same work kept from
   being ticketed twice across machines?
4. What does the readiness check at the end of initialization verify?
