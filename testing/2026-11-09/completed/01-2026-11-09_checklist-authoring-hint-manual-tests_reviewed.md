# Checklist authoring hint — manual tests (SIMP-D1-220)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: only the terminal prerequisites PRE1 and PRE3 were left; simplex checklist new has printed the skill hint on every scaffold since; the agent pass marked 3 of 5. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-09_checklist-authoring-hint-manual-tests_reviewed.md`. Ticket SIMP-D1-220 closes only on your marks.

**Verified against:** 25e0191382a30a9031a68e492998c2b659939ef5
**Covers:** src/utils/agent_skills/checklist_new.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `25e0191` or later.

---

## A. The scaffold names the authoring skill

**What changed:** since SIMP-D1-219 the 15 checklist rules live in the `checklist-authoring` skill instead of in every session's CLAUDE.md. `simplex checklist new` now prints one line telling the agent to load that skill before it writes any step, so the rules can't be skipped by accident.

- [ ] **A1. The test that covers the new line passes.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      pytest tests/test_review_workflow.py
      ```
      Pass: the last line reads `28 passed in` followed by the time.
      <!-- src: tests/test_review_workflow.py test_checklist_new_scaffolds_and_records -->
      Fail: any `failed` count, or a line naming `test_checklist_new_scaffolds_and_records`. Paste the last lines under this box.

- [ ] **A2. The installed `simplex checklist new` carries the line.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      grep -c "load the checklist-authoring skill" src/utils/agent_skills/checklist_new.py
      ```
      Pass: `1`.
      <!-- src: src/utils/agent_skills/checklist_new.py main -->
      Fail: `0` (the checkout is older than `25e0191`: run `git pull` and try again).
      Note: this step reads the source rather than running the command. A real run creates a checklist file and records it on a ticket, which this check should not leave behind.

---

## Known limits

- Whether agents actually load the skill after reading the line is not something a checklist can show; the next few real checklists will.
- Not tested on Windows or macOS: the printed line is the same on every OS (plain `print`).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `pytest tests/test_review_workflow.py` | Runs the checklist tools' tests; no spend |
| `grep -c "..." src/utils/agent_skills/checklist_new.py` | Counts the new line in the source; read-only |

Nothing here writes anything unless a step says so.
