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

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `f740261` or later.

---

## A. The CLI matches what the docs promise

- [ ] **A1. Every command the README lists exists.**
      ```
      simplex --help
      ```
      Pass: the list includes `simplex checklist audit`, `simplex checklist complete`,
      `simplex checklist new`, `simplex distill`, `simplex digest`, `simplex doctor`.
      <!-- src: src/simplex_cli/cli.py COMMANDS -->
      Fail: any of those four checklist/distill lines missing.

- [ ] **A2. The doctor count in the docs is the real count.**
      ```
      simplex doctor | head -1
      grep -n "Fifteen read-only checks" AGENT_PROTOCOL.md
      grep -n "15 health checks" SETUP.md
      ```
      Pass: doctor prints `simplex_mind doctor — 15 checks`, and both greps print one line each.
      <!-- src: doctor.py CHECKS -->

---

## B. Each document says the new thing in the right place

- [ ] **B1. README, "What's included".** Open `README.md` and find the bullets
      `**Review-round workflow**`, `**Memory distiller**` and `**Protocol hooks**`.
      ```
      grep -n "Review-round workflow\|Memory distiller\|verify-gate" README.md
      ```
      Pass: three or more matching lines, and reading the Protocol hooks bullet it names the
      evidence capture and the `[verify-gate: …]` Stop-hook nag.

- [ ] **B2. README, "Usage".** Find the new `### Review rounds (user-facing changes)` block.
      ```
      grep -n "### Review rounds\|merge-master" README.md
      ```
      Pass: the heading is present and `merge-master` appears in both the maintenance block and
      the Git block. Read the five commands in the Review rounds block: they are the exact
      sequence you did in round 5 (create --user-facing, checklist new, park, complete, close).

- [ ] **B3. HUMAN_INSTRUCTIONS, "What happens from here".**
      ```
      grep -n "AWAITING YOUR CONFIRMATION\|needs the venv active\|simplex distill" HUMAN_INSTRUCTIONS.md
      ```
      Pass: three lines. Read the three bullets around them: they explain, for a person who
      has never seen this repo, that checklists arrive under `testing/<date>/`, that `simplex`
      needs the venv, and what the distiller does. Judge them as that person — if any bullet
      would have confused you on 2026-09-05, write which one under this box.

- [ ] **B4. SETUP-WINDOWS, "Verify the installation".**
      ```
      grep -n "command not found" SETUP-WINDOWS.md
      ```
      Pass: one line, inside a paragraph that gives both the Git Bash and PowerShell activation
      commands and the by-path alternative `venv\Scripts\simplex.exe`.

- [ ] **B5. PRIVACY, "What is collected".**
      ```
      grep -c "^| \*\*" PRIVACY.md
      grep -n "Verification evidence\|Memory candidates\|Manual-test checklists\|Session headers" PRIVACY.md
      ```
      Pass: the count is `12` rows, and the second grep shows the four new rows. Read the
      checklist row: it warns that pasted terminal output is committed on develop.
      Expected — do not report: the summary-row sentence about the distiller sending a
      transcript to the model provider is correct; that is the one manual egress.

- [ ] **B6. AGENT_PROTOCOL, ticket and history sections.**
      ```
      grep -n "Closure guard rule 2\|--user-facing\|--checklist\|Read a session without reading all of it" AGENT_PROTOCOL.md
      ```
      Pass: at least five lines, spanning the ticket protocol (4.1) and the conversation history
      protocol (4.5).

- [ ] **B7. SETUP, guardrails paste block.**
      ```
      grep -n "user-facing change without a checklist" SETUP.md CLAUDE.md AGENTS.md
      ```
      Pass: the same guardrail line appears in all three files (SETUP's copy is the paste
      template that new installs start from).

---

## C. Nothing stale survived

- [ ] **C1. No leftover references to the old report folder or the old check count.**
      ```
      grep -rn "database/reports\|14 checks\|Fourteen\|--bare" README.md SETUP.md SETUP-WINDOWS.md HUMAN_INSTRUCTIONS.md PRIVACY.md AGENT_PROTOCOL.md CLAUDE.md AGENTS.md src/utils/agent_skills/manifest.md
      ```
      Pass: no output at all.

---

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
