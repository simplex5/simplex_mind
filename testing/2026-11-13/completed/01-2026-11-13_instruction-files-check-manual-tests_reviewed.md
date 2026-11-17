# Instruction files check — manual tests (SIMP-D1-242)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: only PRE3 (the pull) was left, and the pull of 2026-11-17 did it; the check itself works: on 2026-11-17 doctor warned on app_test2's pointer CLAUDE.md (still on main and feature/SHOP-D1-274-pantry-rebuild), recorded as SHOP-D1-491; the agent pass marked 6 of 7. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-13_instruction-files-check-manual-tests_reviewed.md`. Ticket SIMP-D1-242 closes only on your marks.

**Verified against:** 6256aca
**Covers:** src/utils/agent_skills/doctor.py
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `6256aca` or later.

---

## A. simplex doctor checks that each project has one instruction file

- [ ] **A1. On this computer, the check runs and names only files that really exist.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex doctor | grep "instruction files"; ls /home/simplex/projects/app_test2/CLAUDE.md 2>&1
      ```
      Pass: either `[WARN] instruction files: app_test2: CLAUDE.md` followed by the path
      `/home/simplex/projects/app_test2/CLAUDE.md` (the app_test2 checkout is on its feature branch, which still holds
      the pointer until it meets develop), or `[ OK ] instruction files: N project(s), ref file only` followed by
      `No such file or directory`. <!-- src: doctor.py check_instruction_files -->
      Fail: no `instruction files` line at all (the old doctor has none), or a project named whose file `ls` cannot find.

- [ ] **A2. A pointer CLAUDE.md beside a ref file is flagged, and goes away when removed.** Uses a throwaway copy, not
      your projects.
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=$(mktemp -d) && mkdir -p "$D/brain" "$D/proj" && echo "rules" > "$D/proj/CLAUDE.md.ref" && echo "launch from simplex_mind" > "$D/proj/CLAUDE.md" && printf 'machine: T9\nprojects:\n  p:\n    path: %s\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: P\n' "$D/proj" > "$D/brain/projects.yaml" && python -c "
      import sys; sys.path.insert(0, 'src/utils/agent_skills'); import doctor; from pathlib import Path
      r=doctor.check_instruction_files(Path('$D/brain')); print(r['level'], r['detail'])
      Path('$D/proj/CLAUDE.md').unlink(); r=doctor.check_instruction_files(Path('$D/brain')); print(r['level'], r['detail'])"; rm -rf "${D:?}"
      ```
      Pass: two lines, `warn p: CLAUDE.md` then `ok 1 project(s), ref file only`. <!-- src: doctor.py check_instruction_files -->
      Fail: `ok` on the first line, or `AttributeError: module 'doctor' has no attribute 'check_instruction_files'`.

- [ ] **A3. An upstream's AGENTS.md passes only with the marker line.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=$(mktemp -d) && mkdir -p "$D/brain" "$D/proj" && echo "Never edit \`AGENTS.md\` here: it is upstream's" > "$D/proj/CLAUDE.md.ref" && echo "upstream rules" > "$D/proj/AGENTS.md" && printf 'machine: T9\nprojects:\n  p:\n    path: %s\n    ref_file: CLAUDE.md.ref\n    ticket_prefix: P\n' "$D/proj" > "$D/brain/projects.yaml" && python -c "
      import sys; sys.path.insert(0, 'src/utils/agent_skills'); import doctor; from pathlib import Path
      print(doctor.check_instruction_files(Path('$D/brain'))['level'])
      with open('$D/proj/CLAUDE.md.ref','a') as f: f.write('- Upstream file kept: \`AGENTS.md\` (fork)\n')
      print(doctor.check_instruction_files(Path('$D/brain'))['level'])"; rm -rf "${D:?}"
      ```
      Pass: `warn` then `ok`. <!-- src: doctor.py check_instruction_files marker -->
      Fail: `ok` on the first line (a mention of "upstream" alone must not exempt the file).

- [ ] **A4. Capitalisman's real ref file carries the marker, so its upstream AGENTS.md is not flagged.**
      ```
      grep -n "^- Upstream file kept" /home/simplex/projects/Capitalisman/CLAUDE.md.ref
      ```
      Pass: one line holding `Upstream file kept:` and `AGENTS.md`. Fail: no output.

---

## Known limits

- The marker is matched case-sensitively and at the start of a line; a ref file spelled `claude.md` on macOS or Windows would see its own file flagged.
- Not tested on macOS or Windows.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex doctor` | Full health check, read-only |
| `python -c "... doctor.check_instruction_files(...)"` | Runs the one check on a throwaway folder (A2, A3) |

Nothing here writes outside a throwaway temp folder that A2 and A3 delete again.
