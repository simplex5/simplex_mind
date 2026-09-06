# Documentation alignment — manual tests (SIMP-D2-087)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-09-06_docs-alignment-manual-tests_reviewed.md`. Ticket SIMP-D2-087 closes only on your marks.

**Verified against:** f740261805f20eabb54ee1cfdfa2aebe9a95cd1c
**Covers:** README.md, SETUP.md, SETUP-WINDOWS.md, HUMAN_INSTRUCTIONS.md, PRIVACY.md, AGENT_PROTOCOL.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This round is a read-through: each step opens one document at the place that changed and
asks whether it matches what the tools actually do. Nothing here writes anything.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `f740261` or later.

---

## A. The CLI matches what the docs promise

- [ x] **A1. Every command the README lists exists.**
      ```
      simplex --help
      ```
      Pass: the list includes `simplex checklist audit`, `simplex checklist complete`,
      `simplex checklist new`, `simplex distill`, `simplex digest`, `simplex doctor`.
      <!-- src: src/simplex_cli/cli.py COMMANDS -->
      Fail: any of those four checklist/distill lines missing.
evidence:
$ simplex --help
simplex — simplex_mind brain CLI

  simplex project use <name>   checkout the project's branch (= activate it)
  simplex project list         registered projects, active one starred
  simplex backup
  simplex checklist audit
  simplex checklist complete
  simplex checklist new
  simplex digest
  simplex distill
  simplex doctor
  simplex history ingest
  simplex history purge
  simplex history search
  simplex history stats
  simplex init
  simplex memory read
  simplex memory search
  simplex memory sync
  simplex memory write
  simplex status
  simplex ticket create
  simplex ticket list
  simplex ticket read
  simplex ticket update

Every subcommand forwards to the corresponding agent-skills tool —
append --help for its flags (e.g. simplex ticket create --help).
(venv)

- [x ] **A2. The doctor count in the docs is the real count.**
      ```
      simplex doctor | head -1
      grep -n "Fifteen read-only checks" AGENT_PROTOCOL.md
      grep -n "15 health checks" SETUP.md
      ```
      Pass: doctor prints `simplex_mind doctor — 15 checks`, and both greps print one line each.
      <!-- src: doctor.py CHECKS -->

---
evidence:
$ simplex doctor | head -1
simplex_mind doctor ▒ 15 checks
(venv)

## B. Each document says the new thing in the right place

- [x ] **B1. README, "What's included".** Open `README.md` and find the bullets
      `**Review-round workflow**`, `**Memory distiller**` and `**Protocol hooks**`.
      ```
      grep -n "Review-round workflow\|Memory distiller\|verify-gate" README.md
      ```
      Pass: three or more matching lines, and reading the Protocol hooks bullet it names the
      evidence capture and the `[verify-gate: …]` Stop-hook nag.
evidence:
$ grep -n "Review-round workflow\|Memory distiller\|verify-gate" README.md
62:- **Review-round workflow** — every user-facing change ships with a checkbox checklist the user runs (`simplex checklist new` scaffolds it, `simplex checklist complete` closes the round, `simplex checklist audit` reports staleness); the ticket tool refuses to close a user-facing ticket without the checklist and the user's marks (SIMP-D2-080)
63:- **Memory distiller** — `simplex distill` (manual, never unattended) summarises quiet sessions with a headless model call and queues memory *candidates* for approval; nothing reaches memory.db without `--approve` (SIMP-D2-046)
68:- **Protocol hooks** — beyond subconscious recall: a SessionStart digest (with the project ref file injected), a UserPromptSubmit protocol gate (memory-cadence, pending-candidate, ref-file-changed and `[branch-drift: …]` demands), a UserPromptSubmit memory-recall hook that injects the one or two memory.db entries matching the prompt (`[memory-recall: #id]` marker), a PreToolUse ticket-gate that warns once per session (`[ticket-gate: ...]` marker) when a file edit — including Unity MCP authoring calls — starts with no ticket created or touched this session, a PreToolUse push guard that denies agent-driven pushes of any brain branch other than `master`/`develop` and of a master that carries `testing/` (`[push-guard: ...]` marker), a PostToolUse evidence capture that records edits and test/lint runs, and a Stop-hook `[verify-gate: …]` nag when code was edited and no test run passed since (SIMP-D2-042)
188:├── verification_stop.py     # Stop hook: [verify-gate] nag when code edits outlive the last passing test run
(venv)

- [ x] **B2. README, "Usage".** Find the new `### Review rounds (user-facing changes)` block.
      ```
      grep -n "### Review rounds\|merge-master" README.md
      ```
      Pass: the heading is present and `merge-master` appears in both the maintenance block and
      the Git block. Read the five commands in the Review rounds block: they are the exact
      sequence you did in round 5 (create --user-facing, checklist new, park, complete, close).
evidence:
$ grep -n "### Review rounds\|merge-master" README.md
61:- **Git wrapper** — Structured git operations scoped to framework files; `merge-master` merges develop into master while stripping the develop-only `testing/` tree
245:python3 src/utils/agent_skills/git_commit.py merge-master   # develop → master, pytest first, strips develop-only testing/
248:### Review rounds (user-facing changes)
313:python3 src/utils/agent_skills/git_commit.py merge-master   # develop → master with testing/ stripped
(venv)

- [x ] **B3. HUMAN_INSTRUCTIONS, "What happens from here".**
      ```
      grep -n "AWAITING YOUR CONFIRMATION\|needs the venv active\|simplex distill" HUMAN_INSTRUCTIONS.md
      ```
      Pass: three lines. Read the three bullets around them: they explain, for a person who
      has never seen this repo, that checklists arrive under `testing/<date>/`, that `simplex`
      needs the venv, and what the distiller does. Judge them as that person — if any bullet
      would have confused you on 2026-09-05, write which one under this box.
evidence:
$ grep -n "AWAITING YOUR CONFIRMATION\|needs the venv active\|simplex distill" HUMAN_INSTRUCTIONS.md
157:  is waiting under AWAITING YOUR CONFIRMATION with the file path.
158:- **`simplex` needs the venv active** in every new terminal: `source venv/Scripts/activate`
161:- **To turn old conversations into memory**: `simplex distill --limit 1` summarises one
163:  `simplex distill --review`, then `--approve <id>` / `--reject <id>`. Nothing is written
(venv)

- [x] **B4. SETUP-WINDOWS, "Verify the installation".**
      ```
      grep -n "command not found" SETUP-WINDOWS.md
      ```
      Pass: one line, inside a paragraph that gives both the Git Bash and PowerShell activation
      commands and the by-path alternative `venv\Scripts\simplex.exe`.
$ grep -n "command not found" SETUP-WINDOWS.md
99:`venv\Scripts\simplex.exe` by path — a bare `simplex` outside the venv is `command not found`. The transcript-ingest check below is the one
(venv)

- [ ] **B5. PRIVACY, "What is collected".**
      ```
      grep -c "^| \*\*" PRIVACY.md
      grep -n "Verification evidence\|Memory candidates\|Manual-test checklists\|Session headers" PRIVACY.md
      ```
      Pass: the count is `12` rows, and the second grep shows the four new rows. Read the
      checklist row: it warns that pasted terminal output is committed on develop.
      Expected — do not report: the summary-row sentence about the distiller sending a
      transcript to the model provider is correct; that is the one manual egress.
evidence:
$ grep -c "^| \*\*" PRIVACY.md
12
(venv)

$ grep -n "Verification evidence\|Memory candidates\|Manual-test checklists\|Session headers" PRIVACY.md
19:| **Verification evidence** (which files you or the agent edited — suffix only — and which test/lint/build commands ran, with pass/fail; the first 120 chars of the command) | `database/hooks.db` (`evidence`) | Written by the PostToolUse `evidence_capture.py` hook (SIMP-D2-042); same 90-day pruning; delete the file to remove it |
20:| **Session headers, keywords and summaries** (first prompt, ticket ids, edited file names, a keyword list per session; a prose summary when you run the distiller) | `database/conversation_history.db` (`sessions.header/keywords/summary`) | Header + keywords are derived locally at ingest; the summary comes from a headless model call you start yourself (`simplex distill`) — the transcript is sent to the model provider for that call, never automatically |
21:| **Memory candidates** (facts proposed by the distiller, awaiting your approve/reject) | `database/memory/distiller_state.json` (local, gitignored) | Written by `simplex distill`; approved entries move into memory.db with `provenance=distiller`; delete the file to discard the queue |
22:| **Manual-test checklists** (steps, your `[x]` marks and pasted terminal output; screenshots you add) | `testing/<date>/` in the repo (committed on develop only, never on master); `testing/**/evidence/` is gitignored | Written by `simplex checklist new` and by you; `simplex checklist complete` moves finished rounds into `completed/`. Remember that pasted output is committed on develop — keep secrets out of it |
(venv)

- [ x] **B6. AGENT_PROTOCOL, ticket and history sections.**
      ```
      grep -n "Closure guard rule 2\|--user-facing\|--checklist\|Read a session without reading all of it" AGENT_PROTOCOL.md
      ```
      Pass: at least five lines, spanning the ticket protocol (4.1) and the conversation history
      protocol (4.5).
evidence:
$ grep -n "Closure guard rule 2\|--user-facing\|--checklist\|Read a session without reading all of it" AGENT_PROTOCOL.md
99:    --user-facing   # the change alters what the user runs/reads/sees: closes only on a checklist + their marks (SIMP-D2-080)
124:    --id PROJ-L1-001 --checklist testing/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification
135:**Closure guard rule 2 (SIMP-D2-080):** a `--user-facing` ticket (set-only flag) cannot park at
136:`pending_user_verification` without `--checklist <path>` recorded (an existing
333:**Read a session without reading all of it (SIMP-D2-043):**
(venv)

- [x ] **B7. SETUP, guardrails paste block.**
      ```
      grep -n "user-facing change without a checklist" SETUP.md CLAUDE.md AGENTS.md
      ```
      Pass: the same guardrail line appears in all three files (SETUP's copy is the paste
      template that new installs start from).

---
evidence:
$ grep -n "user-facing change without a checklist" SETUP.md CLAUDE.md AGENTS.md
SETUP.md:243:- A user-facing change without a checklist is not done: `--user-facing` on the ticket, `checklist_new.py`, park at `pending_user_verification`, close only on the user's returned marks (the ticket tool denies every other path — SIMP-D2-080).
CLAUDE.md:669:- A user-facing change without a checklist is not done: `--user-facing` on the ticket, `simplex checklist new`, park at `pending_user_verification`, close only on the user's returned marks (the ticket tool denies every other path — SIMP-D2-080).
AGENTS.md:612:- A user-facing change without a checklist is not done: `--user-facing` on the ticket, `checklist_new.py`, park at `pending_user_verification`, close only on the user's returned marks (the ticket tool denies every other path — SIMP-D2-080).
(venv)


## C. Nothing stale survived

- [x ] **C1. No leftover references to the old report folder or the old check count.**
      ```
      grep -rn "database/reports\|14 checks\|Fourteen\|--bare" README.md SETUP.md SETUP-WINDOWS.md HUMAN_INSTRUCTIONS.md PRIVACY.md AGENT_PROTOCOL.md CLAUDE.md AGENTS.md src/utils/agent_skills/manifest.md
      ```
      Pass: no output at all.

---
evidence:
$ grep -rn "database/reports\|14 checks\|Fourteen\|--bare" README.md SETUP.md SETUP-WINDOWS.md HUMAN_INSTRUCTIONS.md PRIVACY.md AGENT_PROTOCOL.md CLAUDE.md AGENTS.md src/utils/agent_skills/manifest.md
(venv)

## Known limits

- This round checks that the documents say the right things; it does not re-test the tools
  they describe (round 5 did that).
- Prose quality is judged by you in B3; there is no mechanical check for "would a newcomer
  understand this".

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex --help` | Lists every CLI command (from `cli.py`'s COMMANDS table) |
| `simplex doctor` | 15 read-only health checks; exit 1 when degraded |
| `grep -n "<text>" <file>` | Prints matching lines with line numbers; `-c` counts them; `-r` recurses |

No step writes anything or spends tokens.
