# Checklist scaffold fresh terminal — manual tests (SIMP-D1-164)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: only the terminal prerequisites PRE1 and PRE3 were left; every checklist scaffolded since 2026-10-23 has opened its steps with the setup line; the agent pass marked 4 of 6. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-23_checklist-scaffold-fresh-terminal-manual-tests_reviewed.md`. Ticket SIMP-D1-164 closes only on your marks.

**Verified against:** 9187b83437309aebd1377b3e9acf96fc917cff11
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `9187b83` or later.

---

## A. What `simplex checklist new` writes

Every step's first line goes to the repo, activates the venv and sets `D`, so each step runs on its own in a fresh
terminal (the rule this ticket puts into the scaffold). Nothing here writes a file or a ticket.

- [ ] **A1. A scaffolded step opens with its own setup line.** Renders a scaffold in memory (no file is written).
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-164/check
      python -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import checklist_new as c; t = c.build(c.resolve_project(None), "demo", "SIMP-D1-164", [])[2]; print(t.split("- [ ] **A1.")[1].split("Pass:")[0])'
      ```
      Pass: the code block printed starts with the line
      `cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-164/check`,
      then `<exact command>`. <!-- src: checklist_new.py TEMPLATE, build step_repo -->
      Fail: the block holds only `<exact command>` (the old scaffold).

- [ ] **A2. The scaffold's comment teaches the file hand-over (rule 3) and the guarded `rm`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-164/check
      python -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import checklist_new as c; t = c.build(c.resolve_project(None), "demo", "SIMP-D1-164", [])[2]; print("file hand-over:", "echo \"$N\" > \"$D/N\"" in t, "| read back:", "N=$(cat \"$D/N\")" in t, "| guarded rm:", "rm -rf \"${D:?}\"" in t, "| old wording left:", "use $N in later commands" in t)'
      ```
      Pass: `file hand-over: True | read back: True | guarded rm: True | old wording left: False`.
      <!-- src: checklist_new.py TEMPLATE -->
      Fail: any `False` in the first three, or `old wording left: True` (the old scaffold prints
      `file hand-over: False | read back: False | guarded rm: False | old wording left: True`).

- [ ] **A3. The tests pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-164/check
      python -m pytest tests/test_review_workflow.py
      ```
      Pass: a last line `27 passed in …`.
      Fail: any `failed` or `error` count.

## Known limits

- Accepted limit (SIMP-D1-164 F1): The step's first line cd {step_repo} is unquoted, as the prerequisites cd already was; a repo path with a space fails every step's first line. — A brain checkout whose path holds a space fails the scaffolded steps' first line, as the prerequisites cd already did; no machine today has one.
- Accepted limit (SIMP-D1-164 F2): D=.work/<ticket>/check is fixed and does not follow the work_dir config; harmless, the brief fixed the value. — The scaffold's D folder is always .work/<ticket>/check inside the brain, even when work_dir moves the scratch folders elsewhere.
- Not covered: the rules' text in CLAUDE.md, AGENTS.md and the checklist-pass skill (SIMP-D1-163, docs only, closes on your word).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `python -c '…checklist_new.build(…)…'` | Renders a scaffold in memory without writing it; no spend |
| `python -m pytest FILE` | Runs the tests |

Nothing here writes anything unless a step says so.
