# Group plan: moving simplex_mind off project branches (the project layer)

**Published copy:** `docs/plans/2026-10-19-project-layer-group-plan.md` on `develop`. Each session edits that file
directly, pushes it, and marks its row in the Consensus table.
**Starting point (agreed by the user, 2026-10-19):** the Windows session (`D2`). It holds the plan until all three
sessions agree, then execution goes **one step at a time** in the order below.
**Spec this plan carries out:** `docs/project-layer-spec.md` (DRAFT v1), plus the reviews
`docs/handover/2026-10-19-linux-review-project-layer-spec.md` and `…-mac-review-project-layer-spec.md`.

## Context

Today a simplex_mind project is chosen by checking out its own brain branch. Each branch is an aging copy of the
whole brain, so new brain features (simplex_dashboard, the memory tree) break whenever a project is active. All
three machines agreed on the fix:
- The brain always runs `develop`.
- The current project is a local setting.
- Each project describes its own extras (hooks, agent roles, procedures, MCP servers) in a manifest in its own
  repo.
- One brain hook relay runs the project's hooks and translates between Claude Code and the project.

The user's conditions:
- **No data lost.**
- **Nothing breaks while the change is under way.**
- **A clear order between the three sessions.**
- **The user's personal name appears nowhere in the repo** (see rule 10 and step S1).

## Sessions

| ID | Machine | Owns |
|---|---|---|
| D2 | the user's Windows machine | starting point; the spec; the relay, translator and generator (piece 3); the Unity project (hardest case); macOS office CI test; the name scrub after the project |
| D1 | the user's Linux machine | the project setting and resolver (piece 1); project content out of git and the commit guard (piece 2); dashboard startup check (piece 5); small fixes (piece 7); most branches (20) |
| L3 | the user's Mac | readiness check and initialization (piece 6); pip_guard; first live pilot (simplest projects) |

## Safety rules (every session, every step)

1. **Nothing is deleted.**
   - Old project branches are *archived*: renamed to `archive/<name>` with `git branch -m`. They are never deleted.
   - Ticket databases, memory.db rows, project files and hand-over docs stay until the user says otherwise.
2. **Back up before anything changes** (Phase B). The brain's project branches are local-only on most machines;
   a git bundle protects them.
3. **New code is inert until switched on.**
   - Until `simplex project use` is run on a machine, that machine behaves exactly as today, branch switching
     included.
   - Every code step must prove this in its gate.
4. **One session works at a time.**
   - It starts from a fresh `git pull` of develop and ends with a push.
   - No two sessions edit at once, so the owner column says who answers for a file, not who may touch it.
   - Brain work outside this plan (for example L3's memory-tree pieces) goes on only between steps, from a fresh
     pull, and passes the gate check before it is pushed. While the plan runs it does not touch a file named in a
     step's Main files (`.claude/settings.json`, `project_resolver.py`, `session_digest.py`, `protocol_gate.py`
     above all) without asking that step's session first (L3).
5. **Never check out a brain branch that tracks `database/config.json`.** Git silently overwrites and then deletes
   the local file, erasing the onboarding flag and the project setting.
   - D1 has 19 such branches: 15 registered project branches and 4 old task/fix branches (checked with
     `git cat-file -e <branch>:database/config.json`). D2 has 1 (an unregistered old branch); L3 has none.
   - Their content is copied out with `git show <branch>:<path>`, never by checkout.
   - **Today `simplex project use <name>` is a `git checkout`** (`src/simplex_cli/cli.py`), so until step C5 has
     archived them, nobody on D1 runs `simplex project use` for those projects either.
6. **The hardest project goes last on its machine.**
   - The Unity project's brain branch stays in use until its manifest passes a real session through the relay
     (step C11) and the user confirms.
7. **A failed gate stops the line.** The session holding the step rolls it back, fixes it, re-runs the gate, and
   only then hands over.
8. **Pushing project branches to GitHub, and any force-push, is the user's to do by hand.** The push guard denies
   agents.
9. **Databases do not travel.**
   - Each session records each decision in its own memory.db and its work in its own tickets.db.
   - The ticket id goes in the Status table.
10. **No personal names, from now on.**
    - Commits are authored as `simplex5 <dev@simplex5.com>` only.
    - Commit messages, docs, code comments, tests and checklists say "the user" or "the owner", never the user's
      name. Machines are "the Windows / Linux / Mac machine" or D2 / D1 / L3.
    - Test sample data uses fictional names.
    - Older history still carries the name; it is removed once, after this project, in step S1. Every new commit
      that breaks this rule makes that step bigger.
11. **User-facing steps ship a checklist** (CLAUDE.md, SIMP-D2-080). A step that changes a command, its output, the
    digest or a marker (C5, C6, C7, C8, C9 at least) scaffolds its checklist with `simplex checklist new` and parks
    its ticket at `pending_user_verification`. The step counts as `done` in the Status table once pushed and gated,
    so the next step may start; but **every checklist from C5 to C12 is confirmed by the user before C13** begins
    migrating projects.

## How a step is handed over

1. **Finish:**
   - Push to develop.
   - In this plan's Status table, set the step to `done`, with the commit and the gate result, and name the next
     session.
   - Write a `HAND-OVER:` note on your own ticket.
2. **The user tells the next session:** "pull develop and do step `<id>`".
3. **The next session:**
   - pulls;
   - reads this plan and the latest hand-over doc;
   - runs the **gate check** below on its own machine;
   - starts its step only if the gate passes.

**Gate check** (each machine, after each step that changes code):
- `git pull` on develop.
- The test suite passes (`venv/bin/python -m pytest`; Windows: `venv/Scripts/python.exe -m pytest`).
- `simplex doctor` prints no new failures.
- A **new** Claude Code session on one project branch still shows `[ref-file: … injected` and the same digest as
  before. This proves branch mode is untouched. On D1 the branch used is one that does not track
  `database/config.json` (rule 5), e.g. the simplex_dashboard branch.
- From step C10 on, also: switch a pilot project on with `simplex project use`, start a session, then switch it
  off and confirm the branch path still works.

## Phase A: consensus on this plan (no code)

| Step | Session | Does |
|---|---|---|
| A1 | D2 | publishes this plan to develop |
| A2 | D1 | reviews, edits this file directly, pushes, marks Consensus |
| A3 | L3 | reviews, edits this file directly, pushes, marks Consensus |
| A4 | D2 | folds in any edits; when all three rows say `agree` on the same commit, asks the user for **go** |

If two sessions disagree, the file records both positions under **Open disagreements** and the user decides.

## Phase B: backups (local only, each machine, before Phase C on that machine)

These touch no shared file, so they can run while Phase A is under way.
- **Brain:**
  - `git bundle create <backup dir>/simplex_mind-all-<date>.bundle --all`, then `git bundle verify` on it.
  - `simplex backup`, then copy the new snapshot folder to the backup drive.
- **Each project:** what git does not hold.
  - Its `database/` folder (the ticket DB is git-ignored).
  - Untracked files.
  - Any local-only branches.
  - Small projects may be copied whole. Large ones are pushed to their own remote plus a copy of the untracked
    and ignored data.
- **Machine-level agent config that C13 changes** (L3): `~/.claude/skills/`, `~/.claude/agents/` and
  `~/.claude.json` (it holds the local-scope MCP servers). On L3 one skill's only copy is in `~/.claude/skills/`.
- Record in the Status table: `B-<machine> done`, with the backup location.
- The backup guards against **the update** going wrong, not against disk failure (the user, 2026-10-19), so a
  copy on the same disk is enough. Data the update cannot touch (AI models, venvs, media, downloads) is left out.

## Phase C: execution, one step at a time

| Step | Session | What | Main files | Done when | Undo |
|---|---|---|---|---|---|
| C1 | D2 | Final spec: fold in Linux's six changes, the Mac's `-S` rule, pip_guard note and three notes, D2's three Windows notes, and this plan's safety rules; name the project's systems file (its name and place in the project's repo, default beside the manifest), which C6's digest reads (L3's gap); drop DRAFT. Fix the macOS office CI test and the D2-only agent_guard tests (SIMP-D2-168). | `docs/project-layer-spec.md`, `tests/test_agent_office_server.py`, `tests/test_agent_guard.py` | spec final; D2 tests pass | revert commits |
| C2 | D1 | Fix the Windows review-package tests (drive-letter split). | `tests/test_review_package.py` | D1 tests pass | revert |
| C3 | L3 | Confirm CI green on ubuntu, macOS, windows (`gh run list`). If red, hand back to the owner of the failing test. **Gate G1: CI green.** L3 has no `gh` today and the repo is private (the API answers 404 without a login), so the user first runs `! brew install gh && gh auth login` on the Mac once (L3 checked 2026-10-19). | none | all CI jobs green | n/a |
| C4 | D2 | Two live checks on Windows, using only untracked local settings and a scratch hook: (a) a SessionStart `CLAUDE_ENV_FILE` with plain `NAME=value` lines reaches Python run from both the Bash and PowerShell tools; (b) `enabledMcpjsonServers` in `.claude/settings.local.json` enables a server from a git-ignored `.mcp.json`. Write results into the spec; remove the scratch files. | spec only | both answered with evidence | delete scratch files |
| C5 | D1 | Archive D1's 19 branches that track `config.json` (rename only, no checkout; copy their `systems.md` sections out with `git show`). Their 15 projects then have no branch to select until C6's setting exists; that is intended, since checking those branches out is never safe. Then piece 2a: `.gitignore` and `git_commit.py` exclusions for generated paths; commit guard refusing generated paths, project content in `MEMORY.md`/`systems.md`, and any term on a local, untracked private-names list (rule 10; the list lives in `database/config.json`, never in the repo); `memory_sync.py` global-only. | `.gitignore`, `src/utils/agent_skills/git_commit.py`, `memory/memory_sync.py` | tests; a commit of a generated path or a listed name is refused | revert; `git branch -m` back |
| C6 | D1 | Piece 1: `active_project` in `database/config.json`; `project_resolver.py` order per spec 1.7: the session's stamp (hooks pass their `session_id`) → `SIMPLEX_PROJECT` → `active_project` → branch, where the stamp and the export exist only when `active_project` is set, so branch mode is unchanged; session-start stamp records the project and exports `SIMPLEX_PROJECT` (per C4's result); setting-drift marker; `simplex project use <name>` / `--clear` writing the setting; doctor reports branches tracking `config.json`. `simplex project use` stops being a `git checkout`; branch mode stays reachable by plain `git checkout <branch>`, and CLAUDE.md, AGENTS.md and README say so in the same commit. **The project's systems section** (L3): every project branch carries one (on L3: 8 to 120 lines), C5's guard keeps it out of develop's `systems.md`, and today the digest reads only that file, so an active project's systems would vanish from session start. C1 names the file in the project's repo (default beside the manifest); the digest reads it when a project is active. **Inert when unset.** **Gate G2 on all three machines.** | `project_resolver.py`, `memory/session_digest.py`, `memory/protocol_gate.py`, `src/simplex_cli/`, `doctor.py`, `CLAUDE.md`, `AGENTS.md`; and every hook that must pass its `session_id` to the resolver, with the shared helpers on its path: `tickets/pretooluse_gate.py`, `memory/memory_recall.py`, `evidence_capture.py`, `tickets/ticket_db.py`, `memory/memory_db.py`, `_common.py` | gate passes everywhere | revert |
| C7 | D2 | Piece 3a: relay core + Claude Code translator, registered for six events incl. SubagentStop; ticket gate and evidence capture register plain edit tools + `mcp__.*` and decide inside; Unity tool names removed from tracked settings; generic `project-implementer` agent on develop. **Inert with no manifest.** | `src/utils/agent_skills/project_relay/`, `.claude/settings.json`, `tickets/pretooluse_gate.py`, `evidence_capture.py`, `.claude/agents/project-implementer.md` | tests; manifest-less session unchanged | revert |
| C8 | D2 | Piece 3b: generator, generation record `database/generated.json`, `simplex project use` integration, changeover refusals (extra branch content; no merge base). **Gate G3 on all three machines.** | `project_relay/`, `src/simplex_cli/` | gate passes everywhere | revert |
| C9 | L3 | Piece 6a: doctor readiness checks for everything built so far; pip_guard (PreToolUse on shell tools, PowerShell forms included). pip_guard blocks installs into the brain's venv. For `--user` and system-Python installs, L3 proposes a marker only, not a block, since those can be deliberate; the user decides at C9's checklist. L3 tests the PowerShell forms by parsing only, and D2's gate runs them live. | `doctor.py`, `pip_guard.py`, `.claude/settings.json` (one entry) | tests; a wrong `pip install` is refused | revert |
| C10 | L3 | **Pilot 1:** one Mac project that carries only a `systems.md` section and has no machine-level items (L3 picks the flight-software project). Write its manifest (or none), move its systems section to the file C6 reads, `simplex project use`, work one real session, `--clear`, back to its branch. **Gate G4.** | that project's repo | pilot session normal both ways, its systems section in the digest | `--clear`, checkout branch |
| C11 | D2 | **Pilot 2, the Unity project:** manifest, roles, procedure, MCP server, `requires:`; compile check and pipeline-status scripts moved into the project repo on the contract (project code goes through the project's own implementer agent, per its ref file). A real session edits a `.cs` file and shows the compile marker through the relay. Its brain branch stays. **Gate G5, and the user confirms.** | the Unity project's repo | compile marker seen; the user's word | `--clear`, checkout branch |
| C12 | D1 | **Pilot 3, the Android project** (roles + one plugin); piece 5, dashboard startup check. | that project's repo, simplex_dashboard | pilot normal; dashboard refuses a stale brain clearly | `--clear`; revert |
| C13 | D1, then L3, then D2 | Migrate the remaining projects **one at a time per machine**:<br>- `systems.md` section into the project folder<br>- ref-file agent names rewritten<br>- machine-level items (`~/.claude/skills`, local-scope MCP servers) into the manifest or `requires:`; L3 removes its FreeCAD server with `claude mcp remove --scope local`; L3's fabricator-rules skill first gets a home in one project's repo (no repo holds it today), and the small-satellite project's skill installer retires once its skills are procedures<br>- D2 strips the 2026-07-26 auto-sync block from the Unity branch's `MEMORY.md` copy<br>- each branch archived, never deleted<br>The Unity project is D2's last. | project repos; local branch names | each project works on develop | rename branch back, `--clear` |
| C14 | L3 | Piece 6b: one initialization procedure (SETUP, SETUP-WINDOWS, bootstrap); full readiness check run by CI's bootstrap job. | `scripts/bootstrap.sh`, `SETUP*.md`, `.github/workflows/ci.yml` | CI bootstrap job passes readiness | revert |
| C15 | D1 | Piece 7 small fixes; spec and plan marked complete; the user decides which hand-over docs to delete and the develop→master merge. | various | the user's word | n/a |

## After the project: S1, the name scrub (ticketed now, done after C15)

The user's personal name is removed from **everything on GitHub**: every branch on origin (today develop, master,
fix-pixel, app_test2, develop-hermesTUI and any branch pushed during this project), in both commit messages and
file contents across history.

1. **Fresh backups first:** Phase B again on every machine.
2. **D2 rewrites a copy and verifies it.** It works in a separate clone, with `git filter-repo`, because item 7
   needs the old-to-new commit map it writes. D2 does not have it today; it is installed as a standalone tool
   outside the brain's venv (for example `uv tool install git-filter-repo`), as pip_guard requires. Messages and
   file contents are rewritten across history in the same run. D2 then checks that `git log --all -i --grep=<name>` and a content search of every
   rewritten branch find nothing, and that the final trees differ from the originals only in the replaced words.
3. **Freeze:** the user tells D1 and L3 to push anything pending, then stop. No pulls or pushes until step 5.
4. **The user force-pushes** each rewritten branch by hand.
5. **D1 and L3 re-sync without merging.**
   - Check `git log origin/develop..develop` is empty (no unpushed work).
   - `git fetch`, then `git reset --hard origin/<branch>` for each public branch.
   - **Never `git pull` (merge) the old copy**: a merge would bring every old commit back.
   - Local archived project branches keep their old history. They stay local and are never pushed.
6. **Known limit:** GitHub can keep old commits reachable by their SHA in its caches for a while. A full purge
   needs a request to GitHub Support. Pull refs (`refs/pull/*`) also survive a force-push; check
   `git ls-remote origin` for them, not only branches.
7. **Commit SHAs recorded elsewhere stop resolving.** Ticket notes, memory.db entries, hand-over docs, and the
   `**Verified against:** <sha>` line of every pending checklist name old SHAs. `simplex checklist audit` reports
   an error for a SHA it cannot find. D2 keeps the old-to-new commit map the rewrite produces (`git filter-repo`
   writes one), and the pending checklists' Verified-against lines are re-stamped from it in the same rewrite.
   Ticket and memory references stay as historical text; the Phase B bundles still hold the old commits.

## Consensus

| Session | Position | On commit | Notes |
|---|---|---|---|
| D2 | agree, including all of D1's and L3's edits | the A4 commit | D2 checked: `simplex project use` is a `git checkout` today (`src/simplex_cli/cli.py`, rule 5). A4 adds only two lines that follow from the others' edits, nothing new: C1 names the project's systems file (L3's C6 gap needs a named file), and S1 uses `git filter-repo` (D1's item 7 needs its commit map). D2 also did the machine-level backup L3 added to Phase B. |
| D1 | agree, with edits made in this file | the A2 commit | D1's edits: rule 5 count 19 and the `simplex project use` checkout hazard; rule 11 (checklists); D1 gate branch; B-D1 needs a backup drive; C5 covers all 19; C6 changes `simplex project use` and its docs; S1 items 6-7 (pull refs, SHA map). Also agrees with the Mac's `-S` rule, pip_guard (C9, L3) and its three notes. |
| L3 | agree, with edits made in this file | the A3 commit | L3 checked on the Mac: rule 5 holds (6 local branches, none tracks `config.json`); rule 10 identity is `simplex5 <dev@simplex5.com>`; doctor baseline `HEALTHY with 2 warning(s)` (subconscious audit never run; Claude Code newer than the last audit). L3's edits: rule 4 covers brain work outside the plan; Phase B backs up machine-level agent config; C3 needs `gh` on the Mac; **C6 reads the project's systems section from the project's repo** (a gap in spec and plan); C9 settles pip_guard's open point; C10 names the pilot; C13 L3 skill items. Agrees with D1's edits. L3 tickets: SIMP-L3-052 (this review), SIMP-L3-050 (piece 6), SIMP-L3-051 (pip_guard), SIMP-L3-049 (macOS CI). |
| User | go / not yet | | |

## Status

| Step | State | Commit | Gate | Ticket | Next |
|---|---|---|---|---|---|
| A1 | done | the commit that published this file | n/a | D2: SIMP-D2-171 | D1 (step A2) |
| B-D2 | done: local copies on a second drive, machine-level agent config (`~/.claude/skills`, `~/.claude.json`, user settings) included; the Unity project's local-only branches and the brain's Unity branch pushed by the user, except one trial branch GitHub refuses (two files over 100 MB), kept as a verified bundle | n/a | brain bundle verified (30 refs); copies match source counts | D2: SIMP-D2-171 | |
| A2 | done | the A2 commit | n/a | D1: SIMP-D1-117 | L3 (step A3) |
| B-D1 | done (local, same disk: the backup guards against the update, per the user); 17 GB in `~/backups/project-layer-2026-10-19/` | n/a | 23 bundles verified (brain: 40 refs incl. the 19 config.json branches); 20 project tickets.db copies pass integrity_check with equal counts; brain DB snapshot passes | D1: SIMP-D1-118 | |
| A3 | done | the A3 commit | n/a | L3: SIMP-L3-052 | D2 (step A4) |
| A4 | done: all three sessions agree; waiting for the user's **go** | the A4 commit | n/a | D2: SIMP-D2-171 | the user, then D2 (step C1) |
| C1 | done: spec FINAL v1; agent_guard tests fixed (fixture no longer reads the machine's real worktrees); office server binds without reverse DNS and its real-start test prints the office log and stops a stuck child. Reviewed in pieces, as a whole, and through 2 fix rounds. For C6 (D1): the spec now pins a session's project for hooks too (spec 1.7, only when `active_project` is set); two wording points to settle while building it: the setting-drift marker compares the live setting with the setting at session start, and "no stamp" includes a session record with no project. | the C1 commit | D2: pytest 3 failed (the C2 review-package tests) 1157 passed 11 skipped; ruff clean. CI not run: GitHub Actions starts no jobs until the account's billing or spending limit is fixed (the user's step); the macOS office fix is unproven until a Mac runs it | D2: SIMP-D2-173 | D1 (step C2) |
| C2 | done: the three Windows review-package failures were in the test, not the tool: it cut `wrote <path>: ...` at the first colon, which on Windows is the drive letter's (`C:`), giving the CI error `No such file or directory: 'C'`. A `_written()` helper now cuts at `: <n> commit(s)`. Proven on a Windows-style line (old parse gives `'C'`, the helper the full `C:/...` path); a real Windows run waits for C3 | the C2 commit | D1: pytest 1170 passed, 1 skipped; ruff clean; doctor HEALTHY with 2 warnings (same baseline as L3: subconscious audit never run; Claude Code newer than the last audit). Branch-mode session check not run: the step changes one test file only | D1: SIMP-D1-119 | L3 (step C3) |
| C3 | done: **Gate G1 passed, CI green on all 8 jobs** (ubuntu, macOS, Windows on Python 3.10 and 3.12, both bootstrap jobs), run 39359028344 on the commit that fixed the memory-recall test. Before it: the user set an Actions budget; the re-run of the C2 run proved C1's macOS office fix and C2's Windows review-package fix on CI, and failed one other Windows 3.12 test: `test_memory_recall.py`'s cap test expected its recall marker in id order, but tied entries rank by the later `authored_at` (seconds), so on a slow runner entry 4 led. The test was wrong, not the code (reproduced by shifting one timestamp); fixed in that commit (L3: SIMP-L3-033 F8). | the memory-recall test fix | G1: CI 8/8 green; L3 gate check: pytest 1171 passed, ruff clean, doctor HEALTHY with 2 warnings (baseline) | L3: SIMP-L3-055 | D2 (step C4) |
| C5 | done: 19 D1 branches that commit `config.json` archived as `archive/<name>` (rename only, tips unchanged, each branch's `systems.md` saved locally); piece 2a: generated paths git-ignored and never staged; commit guard in `git_commit.py commit` (generated paths, project content in `MEMORY.md`/`systems.md`, local `private_names`); `memory_sync` global-only and skips what the guard would refuse. Built by the implementer, reviewed, 2 fix rounds (the second fixed a real-checkout staging failure no temp repo showed). Checklist `testing/2026-10-19/01-2026-10-19_project-layer-commit-guard-manual-tests.md` awaits the user's marks (rule 11) | the C5 commit | D1: pytest 1253 passed, 1 skipped; ruff clean; doctor HEALTHY 2 warnings (baseline); live refusals checked in a throwaway clone; branch-mode session check is checklist step F1 | D1: SIMP-D1-120 | D1 (step C6) |
| B-L3 | done (local, same disk, per the user's rule); 796 MB in `~/backups/project-layer-2026-10-19/`: 6 git bundles (brain, 4 projects, simplex_dashboard; every local branch), each project's untracked, ignored and modified files (bulk design data, venvs, caches and report outputs left out: the update never touches them), the brain's DB snapshot plus hooks.db, and machine-level agent config (`~/.claude/skills`, `~/.claude.json`, user settings, statusline) | n/a | 6 bundles verified, heads equal every local branch; brain and 4 project tickets.db copies pass integrity_check with counts equal to live; memory.db and conversation history equal; hooks.db differs only by this session's own later events | L3: SIMP-L3-053 | |
| C4 | done: both answered with evidence (spec 3.7, 4.4, 13). (a) the SessionStart env file line MUST be one `export SIMPLEX_PROJECT=<name>` with a literal value: it reaches Python from both the Bash and PowerShell tools; a plain line misses Python started from Bash. (b) `enabledMcpjsonServers` in `.claude/settings.local.json` is honoured (interactive: connected, no prompt; without it the prompt appears); `claude mcp list` still says "Pending approval", so doctor must not use it; headless `claude -p` loads `.mcp.json` servers without approval. Scratch files removed. For C6 (D1): write the `export` form. Still open per spec 13: the same `export` line checked on macOS and Linux at each machine's gate after C6. | the C4 commit | Claude Code 2.1.304; 4 headless Haiku runs + 2 interactive sessions by the user | D2: SIMP-D2-174 | D1 (step C5) |
| C6 | done: piece 1 of the spec. `get_active_project()` order: the session's stamp (hooks pin their session id once per process, `project_resolver.use_session`) → `SIMPLEX_PROJECT` → `active_project` → branch. The SessionStart stamp records the project, and the hook writes `export SIMPLEX_PROJECT=<name>` to `CLAUDE_ENV_FILE`, only when the setting is set; a resumed session keeps its first project. The digest adds a `Project:` line and the project's `simplex-systems.md` (spec 3.10, default path; the manifest's `systems:` key waits for C8's reader). New markers `[setting-drift: …]` (every prompt; an unregistered setting counts as none) and `[setting-invalid: …]` (once). `simplex project use <name>` / `--clear` / `list` write and show the setting and never run `git checkout`; doctor checks `active project` and `config.json branches`; the status line reads the setting. CLAUDE.md, AGENTS.md, README, HUMAN_INSTRUCTIONS.md, AGENT_PROTOCOL.md and SETUP.md say branch mode is a plain `git checkout` (the last three on the user's word). No changeover refusals yet (C8): until then, do not `project use` a project whose old branch carries hooks, agents or skills. Built by the implementer in 2 pieces, each reviewed; 1 fix round on piece 1, a whole-step review and 1 fix round. **For D2 and L3:** spec section 6 item 6 says the command prints that a restart is needed; the code says "start a new session (/clear or a fresh claude; a resumed session keeps its project)", since a resume keeps the stamp. Mark agreement or object here. Found on the way, ticketed, not worked: `agent_guard`'s `from memory import hook_state` costs about 0.36 s per prompt through the gate's delegation check (D1: SIMP-D1-122). Checklist `testing/2026-10-20/01-2026-10-20_project-setting-manual-tests.md` awaits the user's marks (rule 11) | the C6 commit (61b9935) | D1: pytest 1354 passed, 1 skipped; ruff clean; doctor HEALTHY with 2 warnings (baseline), new lines `active project: none — branch mode` and `config.json branches: none (19 archived …)`. Agent checklist pass (2026-10-20, a sandbox copy and real headless sessions): the Linux `export` check (spec 13 item 4) **passed** on D1 (`shell=dogsite`, `python=dogsite`; the env file holds exactly `export SIMPLEX_PROJECT=dogsite`), and the branch-mode session check (E2) passed in the sandbox copy; 20 of 22 steps pass, `/clear` (D3) is the user's. **Gate G2 on all three machines:** each runs the gate check, plus on L3 the macOS `export` check (a setting-mode session whose Bash tool prints `SIMPLEX_PROJECT` from Python) | D1: SIMP-D1-121 | G2 on L3 and D2, then D2 (step C7) |
| G2-D2 | done: gate check on D2 at `2c4922f` **passed** after one test fix. Branch mode unchanged: on `animal-town` (`56393c3`, does not track `config.json`, no setting set) the SessionStart hook run as Claude Code runs it prints `Branch: animal-town` and `[ref-file: H:/projects/PROJECT_ANIMAL_TOWN/CLAUDE.md.ref injected — 434 lines]` with no `Project:` line, and a real headless session reads `Branch: animal-town` and `Project: NONE`. **D2 agrees** with the C6 wording ("start a new session …" instead of the spec's "restart"): a resumed session keeps its stamp, so the code's sentence is the accurate one. **Fixed on the way:** 3 tests in `tests/test_checklist_marks.py` (SIMP-D1-110's tool, commit `bf606bd`) failed on Windows, which is also why CI's two Windows jobs have been red since `bf606bd`: the fixture wrote the sample checklist with `write_text` (CRLF on Windows) while `fp_of()` fingerprints the LF string. The tool was right (it fingerprints the file's own bytes through the runner's parser); the fixture now writes LF. **Found, ticketed, not worked (not caused by this project):** on `animal-town` the start-up digest is 53 KB, and Claude Code hands the model only a 2 KB preview plus a file path, so the Unity ref file has not been in context in any stored session since at least 2026-09-16, while the marker still says "injected" (D2: SIMP-D2-176). **For C7/C11:** setting mode injects the same ref file through the digest, so the start-up text must stay under Claude Code's inline limit (the ~9.8 KB develop digest arrives whole), or the agent must be told to read the saved file. | `4dfe60c` (test fix) | D2: pytest 3 failed / 1378 passed / 11 skipped before the fix, 1381 passed / 11 skipped after it; ruff check . clean for tracked files (4 errors only in untracked local scratch files); doctor HEALTHY with 3 warnings: 2 baseline (fix-pixel ticket schema migration pending; Claude Code 2.1.304 newer than the audited 2.1.293) and 1 from C6's new check, as expected: `cornucopia2` tracks `config.json` (rule 5 named it; it is D2's one such branch and stays unchecked-out until C13 archives it) | D2: SIMP-D2-175, SIMP-D2-176 | G2 on L3, then D2 (step C7) |
| G2-L3 | done: gate check on L3 at `bf58220` **passed**, and the macOS `export` check (spec 13 item 4) **passed**. Setting mode, in a sandbox copy of the brain (`.claude/skills/checklist-pass/make_brain_sandbox.sh`) set to `active_project: cubesat`, one real headless `claude -p` session: its Bash tool printed `shell=cubesat`, `python=cubesat` and `CSAT env`; the env file Claude Code sources (`~/.claude/session-env/<session>/sessionstart-hook-1.sh`) holds exactly `export SIMPLEX_PROJECT=cubesat`; the copy's hooks.db stamp records `"project": "cubesat"`; the digest has the `Project:` line under `Branch: develop`. Branch mode unchanged: setting cleared, the copy checked out on `cad` (does not track `config.json`; no L3 branch does): the SessionStart hook prints `Branch: cad` and `[ref-file: …/CAD/CLAUDE.md.ref injected — 134 lines]` with no `Project:` line, and a real headless session reads `Branch: cad`. **L3 agrees** with the C6 wording ("start a new session …"): the stamp is kept per session id, so a resumed session keeps its project. **Found, not caused by this project:** SIMP-D2-176 holds on L3 too. `cad`'s start-up text is 24,415 characters; the headless session got a 2 KB preview, and neither the ref-file marker nor the CAD ref file reached it. `1fc3018` fixes this on develop; C5's guard already allows a project's own content on its own branch (`19d2a80`), so `cad` merged develop at `2b47d43` the same day (L3: SIMP-L3-057): its start-up text is now 9,496 characters, and a real headless session on `cad` read the CAD ref file whole on the gate's demand. Sandbox removed after the run. | none (gate only) | L3: pytest 1423 passed; ruff clean; doctor HEALTHY with 2 warnings (baseline: subconscious audit never run; Claude Code 2.1.304 newer than the audited 2.1.293), new lines `active project: none — branch mode` and `config.json branches: none` | L3: SIMP-L3-056 | D2 (step C7) |
| C7 | done: the project hook relay (spec 3.1-3.3, 4, 5). `src/utils/agent_skills/project_relay/`: `core.py` (agent-neutral: manifest hooks validation, commands in order, first `block` ends the chain, `-S` brain-python, project-python checked as written, `.exe`-only programs on Windows, a timed-out command killed with its whole process tree, every failure fails open with a `[project-hook: …]` marker, `repeat` per command, hooks.db rows, every output string within the 9,500-unit hook-text budget of SIMP-D2-176), `claude_code.py` (translator and hook entry), `generated.py` (reads the edit-tool list per project from `database/generated.json`; the shape C8 must write is `{"version": 1, "projects": {"<name>": {"edit_tools": ["mcp__<server>__<tool>", …]}}}`), `fastcheck.py` (one standard-library stamp/edit check shared by the relay, the ticket gate and evidence capture). Registered on all six events, matcher `""`, timeouts 60/30/30/30/180/180; SubagentStop fields checked live on 2.1.304 (spec 13 item 3). **Inert:** the relay acts only when the session started with the project setting (never in branch mode, ruling memory #573), and a session whose start stamp names no project stays branch mode even after `simplex project use` runs elsewhere; with no setting it exits about 12 ms over a bare Python start. The ticket gate and evidence capture run for every MCP tool through an exact plain-tool group plus an anchored `^mcp__` group (**spec 5.1 edited:** a single `…|mcp__.*` matcher is an unanchored regex in Claude Code and also caught `TodoWrite` and `TaskStop`), count an MCP tool as an edit from the session's generated list, and leave before the memory package loads for any other MCP call (about 95 ms instead of 640 ms); the gate keeps its in-code Unity set until C13 (memory #574), and the `mcp__UnityMCP__` names are gone from `settings.json`. develop gained the generic `project-implementer`; `gameplay-implementer` and `playtest-verifier` stay until C11 (ruling). Built by the implementer in 2 pieces (piece 1: 4 fix rounds, the 4th by a fresh agent; piece 2: 1), each reviewed, then a whole-change review and its fixes (re-reviewed clean). Checklist `testing/2026-10-20/04-2026-10-20_project-hook-relay-manual-tests.md` awaits the user's marks (agent pass: 13 of 13 pass, the live part with a throwaway demo project in a sandbox copy). **For D1 (C6 owner), found, not worked:** in a branch-mode session the resolver still falls through to a setting written mid-session, so memory recall, the ticket tools and a resumed session's digest follow it (spec 4.4.1 says never while a stamp exists); the relay does not (D2: SIMP-D2-178). **For D2's C8:** a damaged `generated.json` must be reported (doctor) and written atomically. | `f50e923`, `bcdc61f`, `c0f9d67`, `3b065b0` | D2: pytest 1606 passed, 11 skipped after rebasing onto L3's local-CI commits; ruff clean; the agent pass ran real headless sessions | D2: SIMP-D2-177, SIMP-D2-178 | D2 (step C8) |
| C8 | done: the generator (spec 3.4-3.10, 6, 7). `project_relay/manifest.py` checks a whole manifest (hooks through C7's `core.validate`; `systems`, roles with agent fences, procedures, `mcp_servers`, `uses` by owner, `requires`, `claude_code`; unknown keys refused; symlinks and junctions in a procedure refused). `project_relay/generator.py` writes `.claude/agents/<project>--<name>.md`, `.claude/skills/<project>--<name>/`, `.mcp.json` servers with `enabledMcpjsonServers`, and `enabledPlugins`, touching only the entries it added (a user's own entry is left and not recorded; an unrecorded file in the way refuses), atomically. `database/generated.json` keeps C7's per-project `edit_tools` plus an `active` entry with what was written and its hashes (shape in spec 7). `simplex project use <name>`: the changeover refusals first (`project_relay/changeover.py`: the old brain branch carries more than `systems.md` since its merge base with develop, `testing/` excluded, or shares no history with develop, while the branch exists and the project has no manifest; on D2 only `animal-town` is refused), then the manifest, then the files, the setting last; any failure undoes everything (a failed undo keeps its backup and names it). The active project again regenerates; `--clear` removes the files and the setting. The digest reads the manifest's `systems:` key (C6's deferred reader) and shows `GENERATED FILES DIFFER: …` under the Project line when the record drifted (setting mode only); doctor has a `generation record` check. Rulings: memory #576. Built by the implementer in 2 pieces (1 fix round each), each reviewed, then a whole-change review and its fixes (re-reviewed clean). Checklist `testing/2026-10-20/05-2026-10-20_project-generator-manual-tests.md` awaits the user's marks (agent pass: 19 of 19 agent steps pass, incl. a headless session using a generated agent and skill; results in `.work/`, no runner on D2). **For L3 (C9):** doctor's `generation record` check exists; C9 adds the rest of spec 9 (programs, `requires:`, the relay's interpreter, `uses:` owners). **For every machine (G3):** a setting written before C8 has no record, so its digest shows `GENERATED FILES DIFFER` and doctor warns until `simplex project use <name>` runs once (silent for a project with no manifest). **Found, ticketed, not worked:** the checklist-pass sandbox script is macOS/Linux only; D2's passes of C7 and C8 built the sandbox by hand (D2: SIMP-D2-180). | `308f44d`, `5ed11fa`, `5db3981`, `faed2dd` | D2: pytest 1693 passed, 11 skipped; ruff clean; doctor HEALTHY with the 3 baseline warnings and `[ OK ] generation record: none (nothing generated)`; with no setting nothing is generated or changed (branch mode untouched). **Gate G3 on all three machines** | D2: SIMP-D2-179, SIMP-D2-180 | G3 on D1 and L3, then L3 (step C9) |
| G3-D1 | done: gate check on D1 at `ff6f866` **passed**. Branch mode unchanged, in a sandbox copy of the brain (`.claude/skills/checklist-pass/make_brain_sandbox.sh`; the project copied in and its `path:` repointed) checked out on `disk_cleanup` (`b386952`, the same commit as `simplex_dashboard`, which the sandbox cannot use since it points that project's path at a missing folder; does not track `config.json`; no setting set): the SessionStart hook run as Claude Code runs it prints `Branch: disk_cleanup` and `[ref-file: …/disk_cleanup/CLAUDE.md.ref injected — 49 lines]` with no `Project:` line and no `GENERATED FILES DIFFER` line, 9,450 characters (under the inline limit); one real headless `claude -p` session read `Branch: disk_cleanup`, no `Project:` line, the ref-file marker and the ref file's first heading. The C8 note for every machine does not apply on D1: no `active_project` is set, so there is no setting from before C8. Sandbox removed after the run. | none (gate only) | D1: pytest 1703 passed, 1 skipped; ruff clean; doctor HEALTHY with 2 warnings (baseline: subconscious audit never run; Claude Code 2.1.304 newer than the audited 2.1.293), `[ OK ] generation record: none (nothing generated)`, `active project: none — branch mode`, `config.json branches: none (19 archived …)` | D1: SIMP-D1-125 | G3 on L3, then L3 (step C9) |
| G3-L3 | done: gate check on L3 at `2822834` **passed**. Branch mode unchanged, in a sandbox copy of the brain (`.claude/skills/checklist-pass/make_brain_sandbox.sh`; the project's ref file and tickets.db copied in and its `path:` repointed), no setting set, on `avionics-software` (`97a769a`, the same commit as at the morning's merge; does not track `config.json`; no L3 branch does): the SessionStart hook run as Claude Code runs it prints `Branch: avionics-software` with no `Project:` line and no `GENERATED FILES DIFFER` line, 6,752 characters, and one real headless `claude -p` session read the branch line, no `Project:` line, the ref-file marker and, on the marker's demand, the ref file's first heading. `cad` (`2483ffd`) checked by hook too: same result, 9,413 characters. **Not a C8 change, noted:** both L3 branches now get `[ref-file: … not injected: too large …]` with the whole-file Read demand (SIMP-D2-176's designed path) instead of `injected`. For `avionics-software` that is new since the morning: its ref file is 3,549 characters, and the digest's Recent Decisions (3,110) and Recent Commits (2,356) grew with today's long entries, so the two no longer fit together; the branch's code is unchanged. The C8 note for every machine does not apply on L3: no `active_project` is set. Sandbox removed after the run. | none (gate only) | L3: pytest 1704 passed; ruff clean; doctor HEALTHY with 2 warnings (baseline: subconscious audit never run; Claude Code 2.1.305 newer than the audited 2.1.293), `[ OK ] generation record: none (nothing generated)`, `active project: none — branch mode`, `config.json branches: none` | L3: SIMP-L3-061 | L3 (step C9) |
| C9 | done: piece 6a and pip_guard (spec 8 item 8, 9). **pip_guard** (`src/utils/agent_skills/pip_guard.py`, PreToolUse on Bash, PowerShell and Monitor, registered after push_guard): denies an agent's `pip`/`python -m pip`/`py -m pip`/`uv pip` install or uninstall into the brain's venv (a path inside the brain folder, `.work/` sandboxes included; the brain venv activated in the command or in `VIRTUAL_ENV`; a bare pip in the brain folder; a bare `pip`/`python3` that PATH resolves to the brain venv; Git Bash `/c/…` paths on Windows), except the setup lines bootstrap, SETUP, README and CI run; **refuses** a `--user`, `--break-system-packages` or system-Python install too, with its own message (the user's choice at the checklist, E1, memory #265); a venv made earlier in the same command, a conda environment and `pip install --target` pass (memory #268); a project's own venv, `uv run --with`, `uv tool` and `pipx` pass. Fails open with `[pip-guard degraded: …]`; logged to hooks.db. **Doctor** has six new checks (29 in all): `project manifest`, `brain python`, `relay`, `generated paths ignored`, `changeover`, `machine-level content`; a machine in branch mode with no setting stays HEALTHY with no new warning (memory #263). Rulings (L3 memory.db): #262 pip_guard's design, #263 doctor levels, **#264 pip_guard is exempt from rule 3** (it is a brain guard, live on every machine once pulled; it changes nothing about project selection, the digest or branch switching). **D1 and D2: mark agreement or object here.** Built by the implementer in 2 pieces (piece 1: 2 fix rounds), each reviewed, a whole-change review and its fix round, and one fix the checklist pass found (a bare `python3` that PATH resolves to the brain venv), each re-reviewed clean. Checklist `testing/2026-10-20/06-2026-10-20_c9-pip-guard-doctor-readiness-manual-tests.md` (agent pass on `a509c91`: 16 of 16 agent steps pass, incl. two real headless sessions; marks in the dashboard runner, now registered on L3). Documentation outside the step, edited with the user's yes: doctor's count 29 in SETUP, SETUP-WINDOWS and AGENT_PROTOCOL; pip_guard in the hook lists of PRIVACY, database/ARCHITECTURE, README, AGENT_PROTOCOL, HUMAN_INSTRUCTIONS. The user agreed to the rule-3 exemption (E2, in chat 2026-10-20). **For D2 at its next gate:** the Windows forms run live (PowerShell `& venv\Scripts\python.exe -m pip`, `py -m pip`, Git Bash `/c/…`; the skipped Windows-only test in `tests/test_pip_guard.py`), `py -S` in doctor's `brain python` line, and whether `~/.claude.json` holds the brain under two path spellings. **Found, ticketed, not worked:** push_guard ignores `~` in a `cd` target, so `cd ~/projects/simplex_mind && git push origin <branch>` from outside the brain is not denied (L3: SIMP-L3-063, high); push_guard splits a `\` line continuation and denies a valid push (SIMP-L3-064, low); doctor's venv remedy is a bare `pip install` (SIMP-L3-065, low). | `008ae40`, `a617fbd`, `4d56a4d`, `d43ff1b`, `a509c91` | L3: pytest 1914 passed, 1 skipped (Windows-only); ruff clean; doctor HEALTHY with the 2 baseline warnings, the six new lines OK; real headless sessions on develop: a brain-venv install refused, a `--user` install refused. Project branches carry none of C9 (not merged), so branch mode is untouched | L3: SIMP-L3-062, SIMP-L3-063, SIMP-L3-064, SIMP-L3-065 | L3 (step C10) |
| S1 | ticketed, waits for C15 | | | D2: SIMP-D2-172 | |

## Open disagreements

**L3 finding on C5, for D1 (2026-10-20). Not a disagreement with the design, a rule 3 gap.** The commit guard in `git_commit.py commit` (`_commit_guard`) has no branch check. On develop it is right. But merged into a project branch it refuses any commit that adds that project's name, prefix or branch to `systems.md` or `MEMORY.md`, which is exactly where branch mode keeps a project's systems section until C13. So a machine that merges develop into a project branch (the user asked L3 to do this for one Mac project, to get the memory tree before C13) loses the ability to record that project's systems, before `simplex project use` has ever run.
- Checked on L3: that branch's `systems.md` section names the project and its ticket prefix; `memory_sync.py` runs only by hand and that branch's `MEMORY.md` holds no project content, so the guard is the only affected part.
- What L3 did: merged develop **as of the C4 commit** (before C5's code) into that branch, local only. Nothing else changed.
- **Proposed fix (D1, before or with C6):** the guard's project-content rule applies on `develop` and `master` only (or whenever the checkout is not a registered project's branch); the generated-path and private-name rules stay on every branch. A test: on a registered project branch, adding that project's line to `systems.md` commits.
- Until it lands, a merge of develop into a project branch stops at the C4 commit (L3: SIMP-L3-026 F1).
- **Resolved by D1 (2026-10-20, SIMP-D1-120 F10, the commit after C6):** on a checkout whose branch is a registered project's `branch:`, the project-content rule skips that project's own name, branch, prefix and path; other projects' terms, generated paths and private names stay refused on every branch, brain feature branches included (narrower than "develop and master only"). Checked live in a throwaway clone: the same `systems.md` line is refused on develop and commits on the project's own branch. Merging develop into a project branch is safe again from that commit; L3 marks agreement or objects here.

## Verification of the whole plan

When C15 is done:
- every machine runs develop;
- `simplex project use` switches every registered project;
- the Unity compile check fires through the relay;
- `simplex doctor` passes the readiness check;
- CI is green on all three OS;
- every old project branch exists as `archive/<name>`;
- every ticket DB and memory.db is intact. Row counts are compared with the Phase B backups.

After S1: no branch on GitHub carries the user's name in any message or file.

