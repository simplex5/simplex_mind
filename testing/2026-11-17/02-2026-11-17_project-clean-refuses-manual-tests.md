# Project clean refuses — manual tests (SIMP-D1-259)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-11-17_project-clean-refuses-manual-tests_reviewed.md`. Ticket SIMP-D1-259 closes only on your marks.

What this checks: on 2026-11-17 a Hermes session, asked only to leave app_test2, ran
`simplex project clean --all` and took Shop Smart's agents from a Claude Code tab still using them.
Now clean refuses while a session of the project was active in the last 24 hours, unless your own
words come with it, and the note and instructions say leaving a project never needs clean.

Every step below runs in a **sandbox copy** of the brain under `.work/SIMP-D1-259/check/sb1`
(made in A1): your real `.claude/agents`, settings and databases are only read, never changed.

**Verified against:** 214eb793da3f80cf3fc1dd2a247c20d2191b543d
**Covers:** src/utils/agent_skills/project_relay/generator.py, src/simplex_cli/cli.py, CLAUDE.md, AGENTS.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal (Linux, bash). Every step starts with its own `cd` and venv line, so any new window works.
      Inside a Claude session the venv is not active: paste a step's block after `! ` only if it is one line;
      otherwise run it in a terminal.
- [ ] `git -C /home/simplex/projects/simplex_mind branch --show-current` prints `develop`.
- [ ] `git -C /home/simplex/projects/simplex_mind log --oneline -1` prints `214eb79` or a later commit.

---

## A. The refusal (in the sandbox)

- [ ] **A1. Make the sandbox copy of the brain.**
      ```
      cd /home/simplex/projects/simplex_mind && bash .claude/skills/checklist-pass/make_brain_sandbox.sh 1 .work/SIMP-D1-259/check 2>&1 | tail -1
      ```
      Pass: `sandbox 1 ready: /home/simplex/projects/simplex_mind/.work/SIMP-D1-259/check/sb1` <!-- src: .claude/skills/checklist-pass/make_brain_sandbox.sh -->
      Fail: any `ERROR` line, or no `ready` line. Paste it under this box.
      Running it again later is fine: it rebuilds the copy from scratch.

- [ ] **A2. In the sandbox, switch Shop Smart on and record a Shop Smart session as active right now.**
      ```
      cd /home/simplex/projects/simplex_mind && source .work/SIMP-D1-259/check/sb1/env.sh && cp -r /home/simplex/projects/app_test2/simplex.yaml /home/simplex/projects/app_test2/simplex "$SB/projects/app_test2/" && simplex project use app_test2 | tail -1 && python -c "import sys,datetime; sys.path.insert(0,'src/utils/agent_skills/memory'); import hook_state as h; t=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S'); print('stamped', h.set_state('session','checklist-tab-259',{'session_start':t,'project':'app_test2'}))" && ls .claude/agents | grep -c '^app_test2--'
      ```
      Pass: three lines: `OK generated for app_test2: 8 agent(s), 0 skill(s), 0 MCP server(s), 1 plugin(s)`, `stamped True`, `8`.
      <!-- src: src/simplex_cli/cli.py _project_use; memory/hook_state.py set_state -->
      Fail: an `ERROR` line, `stamped False`, or a count other than 8. Paste it.
      The `stamped` line stands in for a Claude Code tab working on Shop Smart, like the one Hermes cut off.

- [ ] **A3. Your scenario: leave the project the way Hermes did.**
      ```
      cd /home/simplex/projects/simplex_mind && source .work/SIMP-D1-259/check/sb1/env.sh && simplex project use --clear
      ```
      Pass: the second line reads exactly
      `NOTE generated files remain for app_test2 for the sessions still using them; leave them. Only right before a git checkout of a brain branch, and on the user's word: simplex project clean --all`
      <!-- src: src/simplex_cli/cli.py _project_use_clear (NOTE) -->
      Fail: the old note `run simplex project clean --all before any git checkout of a brain branch`. Paste it.

- [ ] **A4. The clean Hermes ran is now refused, and nothing is removed.**
      ```
      cd /home/simplex/projects/simplex_mind && source .work/SIMP-D1-259/check/sb1/env.sh && { simplex project clean --all || echo "refused exit=$?"; } && ls .claude/agents | grep -c '^app_test2--'
      ```
      Pass: five lines:
      `REFUSED nothing was removed: a session of app_test2 was active in the last 24 hours (last seen …UTC); it would lose app_test2's agents and skills`,
      `To leave a project, simplex project use --clear (or simplex project use <name>) is enough: generated files stay for the sessions using them`,
      `Clean only right before a git checkout of a brain branch, and only on the user's word: simplex project clean --all --user-confirmed "<the user's words>"`,
      `refused exit=1`, and `8` (the agents are still there).
      <!-- src: src/utils/agent_skills/project_relay/generator.py _recent_sessions; src/simplex_cli/cli.py _project_clean -->
      Fail: `OK removed the generated files of app_test2`, or a count of `0`. Paste it.
      Before this change the same command printed a WARN, then `OK removed …`, and exited 0.

- [ ] **A5. Empty words are not accepted as your confirmation.**
      ```
      cd /home/simplex/projects/simplex_mind && source .work/SIMP-D1-259/check/sb1/env.sh && { simplex project clean --all --user-confirmed "" || echo "exit=$?"; } && ls .claude/agents | grep -c '^app_test2--'
      ```
      Pass: `usage: simplex project clean <name> | --all [--user-confirmed "<the user's words>"]`, then `exit=2`, then `8`.
      <!-- src: src/simplex_cli/cli.py _CLEAN_USAGE -->
      Fail: an `OK removed` line, or `0`. Paste it.

- [ ] **A6. With your words, the clean goes ahead and says whose words they were.**
      ```
      cd /home/simplex/projects/simplex_mind && source .work/SIMP-D1-259/check/sb1/env.sh && simplex project clean --all --user-confirmed "checklist A6 test" && ls .claude/agents | grep -c '^app_test2--'
      ```
      Pass: `WARN a session of app_test2 was active in the last 24 hours (…); it loses app_test2's agents and skills until simplex project use app_test2 runs again`,
      then `OK removed the generated files of app_test2 (user confirmed: "checklist A6 test")`, then `0`.
      <!-- src: src/simplex_cli/cli.py _project_clean (suffix) -->
      Fail: a `REFUSED` line, or a count other than 0. Paste it.
      The `0` is expected here: this is the clean you allowed, in the sandbox only.

## B. The tests and the instructions (live checkout, read only)

- [ ] **B1. The focused tests pass.**
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/python -m pytest tests/test_project_generator.py tests/test_cli.py tests/test_project_changeover.py 2>&1 | tail -1
      ```
      Pass: a line ending `passed in …s` with no `failed` in it (244 passed when written).
      Fail: any `failed` or `error`. Paste the line.

- [ ] **B2. CLAUDE.md says leaving a project never needs clean.**
      ```
      cd /home/simplex/projects/simplex_mind && grep -c "is all leaving a project needs" CLAUDE.md && grep -c 'unless `--user-confirmed' CLAUDE.md
      ```
      Pass: `1` then `1`. <!-- src: CLAUDE.md, Project Navigation, "To switch projects" -->
      Fail: `0` on either line.

- [ ] **B3. AGENTS.md (what Hermes reads after its daily merge) says the same.**
      ```
      cd /home/simplex/projects/simplex_mind && grep -c "user-confirmed" AGENTS.md
      ```
      Pass: a number of 1 or more. <!-- src: AGENTS.md, "To switch projects" and the simplex CLI paragraph -->
      Fail: `0`.

- [ ] **B4. Clean up the sandbox.**
      ```
      cd /home/simplex/projects/simplex_mind && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-259/check && rm -rf "${D:?}/sb1" && ls "${D:?}"
      ```
      Pass: nothing printed (or no `sb1`). Fail: an error. The live brain is untouched either way.

---

## Known limits

- Accepted limit (SIMP-D1-259 F4): one damaged session record in hooks.db makes every `simplex project clean` ask for your words until it is gone; nothing prunes it (0 of 237 damaged on this computer, 2026-11-17).
- Accepted limit (SIMP-D1-259 F5): a tab left idle for more than 24 hours with no activity is not seen as in use, so clean does not refuse for it.
- Not covered here: Hermes giving each of its sessions its own project, so `simplex project use` in Hermes moves only that session. That is SIMP-D1-260, recorded and not yet built.
- Not covered here: Hermes picking up the new AGENTS.md wording. It reaches the Hermes branch with its daily merge of develop (`scripts/hermes_sync.py`).
- Not tested on Windows or macOS: the same commands with `venv/Scripts` paths.

## Dev command appendix

| Command | What it does |
|---|---|
| `bash .claude/skills/checklist-pass/make_brain_sandbox.sh 1 .work/SIMP-D1-259/check` | Copies the brain into a sandbox; the live brain is only read |
| `source .work/SIMP-D1-259/check/sb1/env.sh` | Points the terminal at the sandbox copy and its venv wrapper |
| `simplex project use app_test2` / `--clear` | Switches a project on / clears the setting (sandbox) |
| `simplex project clean --all [--user-confirmed "…"]` | Removes generated files; refused while a session is in use unless your words come with it (sandbox) |
| `python -c "… hook_state.set_state …"` | Records a session as active in the sandbox's hooks.db |
| `venv/bin/python -m pytest …` | Runs the focused tests (no spend) |

Nothing here writes anything outside the sandbox. No step spends money or pushes.
