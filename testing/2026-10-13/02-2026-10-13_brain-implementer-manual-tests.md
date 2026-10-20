# Brain implementer — manual tests (SIMP-D1-085)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-13_brain-implementer-manual-tests_reviewed.md`. Ticket SIMP-D1-085 closes only on your marks.

**Verified against:** 697bd74aaded1bdf93768fc7877c85cdb5576505; section C's paper paths corrected on 2026-10-20 from `~/.simplex-work/SIMP-D1-085` to `~/projects/simplex_mind/.work/SIMP-D1-085` (SIMP-D1-088 moved papers into the repo, where the settings allow agents to write); steps A1 corrected on 2026-10-19 against 81f7d17 for later code (SIMP-L3-047)
**Covers:** .claude/agents/implementer.md, .claude/skills/delegated-work/SKILL.md, src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/agent_usage.py, CLAUDE.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## What changed

The brain has an implementer agent of its own, `.claude/agents/implementer.md`, set to opus at
high effort (your word of 2026-10-13: "yes to implementer opus 5.5 high"). Brain code is now
built by that agent from a brief file, and only a short reply reaches the main conversation.
The delegated-work procedure and `CLAUDE.md` say so. The session that built it ran one real
launch on 2026-10-13 at 21:55 UTC (a reply of 11 lines starting `DONE`, a report file, about
140 seconds and 45,000 tokens). Section C has you run the same launch yourself.

## How this round works

Two windows:

- **Window T** is a plain terminal in the repo. Every step marked **[T]** is typed there. It
  holds three values the steps mint (`TOKEN`, `BEFORE`, `H`); they live only in that
  window, so do not close it.
- **Window C** is a Claude Code session opened in `simplex_mind` on `develop`. The one step
  marked **[C]** is a prompt you paste into Claude.

About 10 minutes. Spend: one agent launch (about 45,000 tokens, two to three minutes) and one
short prompt. Nothing is pushed and nothing is committed.

Section C depends on its own order. Sections A, B and E stand alone.

## Prerequisites

- [ ] **P1 [T]. A terminal in the repo with the venv active** (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
      [agent] PASS: (sandbox) env.sh puts the sandbox copy's venv first on PATH and cds into the copy; `which python simplex` printed .../sb2/brain/venv/bin/python and .../sb2/brain/venv/bin/simplex.
- [ ] **P2 [T].** `git branch --show-current` prints `develop`.
      [agent] PASS: (sandbox) `git branch --show-current` printed `develop`.
- [ ] **P3 [T].** `git pull` prints `Already up to date.` or fast-forwards to `697bd74` or later.
      [agent] For you: git pull skipped by rule (the sandbox copy is at develop 26b85aa; `git merge-base --is-ancestor 697bd74 HEAD` confirmed 697bd74 is an ancestor, so the copy is 697bd74 or later).
- [ ] **P4 [T].** `git status --short` prints nothing. If it prints a line, section C's
      check of what the agent touched cannot be read: clear it first.
      [agent] PASS: (sandbox) `git status --short` printed nothing. Caution: the live checkout currently shows `?? design/`, so on your machine P4 prints a line and C7 would count it (1, not 0) until design/ is moved or committed.
- [ ] **P5 [C]. A Claude Code session is open in `simplex_mind` on `develop`**, started after
      P3. Why after: a session started earlier may not offer the new agent.
      [agent] For you: an interactive Claude Code session is yours to open; it is only needed for C2.

---

## A. The automated suite

- [ ] **A1 [T]. The whole suite.**
      ```
      venv/bin/python -m pytest
      ```
      Pass: the last line reads `N passed in` followed by a time, with no `failed` or `error` (N was 836 with 1 skipped at 697bd74 on Linux, 1098 on 2026-10-19 on macOS). <!-- src: pytest summary -->
      Fail: any `failed` or `error` count. Paste the last five lines.
      [agent] PASS: (sandbox) `venv/bin/python -m pytest -p no:cacheprovider` (the cache flag only keeps .pytest_cache out of the copy), last line:
      1360 passed, 1 skipped in 386.80s (0:06:26)
      No failed or error count.

- [ ] **A2 [T]. The two tests this change added.**
      ```
      venv/bin/python -m pytest tests/test_agent_guard.py::test_this_repos_implementer_writes_code_and_cannot_launch tests/test_agent_definitions.py::test_skill_sends_brain_code_to_the_implementer
      ```
      Pass: the last line reads `2 passed in` followed by a time. <!-- src: run at 697bd74 on 2026-10-13 -->
      Fail: `no tests ran`, or a `failed` count.
      [agent] PASS: (sandbox) the two named tests, last line:
      2 passed in 0.82s

---

## B. The definition and the procedure

- [ ] **B1 [T]. Model and effort are set in the file, and it can edit but not launch.**
      ```
      grep -E "^(name|model|effort|tools):" .claude/agents/implementer.md
      ```
      Pass: these four lines. <!-- src: .claude/agents/implementer.md frontmatter at 697bd74 -->
      ```
      name: implementer
      tools: Read, Grep, Glob, Edit, Write, Bash, PowerShell
      model: opus
      effort: high
      ```
      Fail: another model or effort, or `Agent` in the tools line.
      Why it matters: `Edit` in the list is what tells the agent guard to leave this agent's
      writes alone; an agent with `Write` and no `Edit` may only write its report.
      [agent] PASS: (sandbox) grep printed exactly:
      name: implementer
      tools: Read, Grep, Glob, Edit, Write, Bash, PowerShell
      model: opus
      effort: high
      No Agent in the tools line.

- [ ] **B2 [T]. The procedure and CLAUDE.md send brain code to it.**
      ```
      grep -c 'goes to `implementer`' .claude/skills/delegated-work/SKILL.md
      grep -c 'by the `implementer` agent (SIMP-D1-085)' CLAUDE.md
      ```
      Pass: `1` then `1`. <!-- src: SKILL.md step 3; CLAUDE.md "Delegated Work", the procedure bullet; both printed 0 at 8aefdfb, before the change -->
      Fail: a `0`.
      [agent] PASS: (sandbox) the two greps printed `1` then `1`.

---

## C. A real launch from a brief file

- [ ] **C1 [T]. Mint the round's token, note where things stand, write the brief.**
      ```
      TOKEN="imp$(date +%s)"; echo "TOKEN=$TOKEN"
      H=$(git rev-parse HEAD)
      BEFORE=$(venv/bin/simplex agents --ticket SIMP-D1-085 | grep -c "implementer .*opus/high .*launched  definition-file")
      mkdir -p "$HOME/projects/simplex_mind/.work/SIMP-D1-085"
      printf '%s\n' "# Piece: a smoke piece for the brain's implementer (SIMP-D1-085), round $TOKEN" "" "## What to build" "One new file, tests/test_smoke_$TOKEN.py, holding one test, test_implementer_definition_sets_a_model_and_an_effort. It reads .claude/agents/implementer.md and asserts that its frontmatter (the lines between the first two --- lines) holds a line that starts with model: and a line that starts with effort:, each with a value after the colon. It names no particular model or effort." "" "Acceptance: venv/bin/pytest tests/test_smoke_$TOKEN.py prints 1 passed; the whole suite passes; venv/bin/ruff check . is clean." "" "## Where it fits" "A throwaway piece that shows the agent at work. The file is deleted afterwards." "" "## Work in" "The simplex_mind checkout your shell starts in. You may create tests/test_smoke_$TOKEN.py. Touch no other file." "" "## Report" "Write the full report to $HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md in the format your definition gives. Then reply in at most 15 lines: the status word, one line of test result, concerns if any, the report's path." > "$HOME/projects/simplex_mind/.work/SIMP-D1-085/checklist-brief.md"
      grep -c "$TOKEN" "$HOME/projects/simplex_mind/.work/SIMP-D1-085/checklist-brief.md"; echo "BEFORE=$BEFORE"
      ```
      Pass: `TOKEN=imp` followed by ten digits, then `5`, then `BEFORE=` and a number (`1`
      if nobody has launched the agent since this file was written).
      Fail: `0` in place of `5`. Then the brief was not written.
      Write the token here for the record: ____
      [agent] PASS: (sandbox, HOME set to $SB/home so nothing landed in your real home) the step's commands printed:
      TOKEN=imp1792474879
      5
      BEFORE=1
      Caution: the old implementer row of 2026-10-13 21:55 UTC leaves the default 7-day window of `simplex agents` at 21:55 UTC today (2026-10-20), so from then on BEFORE prints 0; the Pass line still holds (a number) and C4 counts the difference. Caution 2: ~/.simplex-work is the folder used before SIMP-D1-088 moved papers to <repo>/.work; it no longer exists on this machine (the D1-085 papers are in .work/SIMP-D1-085/), and the settings allow edits only under ~/projects/**/.work, so the launched agent may ask permission to write the report there. The orchestrator then corrected the step's paths to ~/projects/simplex_mind/.work/SIMP-D1-085, so that caution no longer applies.

- [ ] **C2 [C]. Launch the implementer.** In window T, print the prompt:
      ```
      echo "Launch the implementer agent with exactly this prompt, wait for it, and show me its reply word for word. If the launch is refused, make no second attempt and quote the refusal. Prompt: Smoke piece of SIMP-D1-085, round $TOKEN. Brief: $HOME/projects/simplex_mind/.work/SIMP-D1-085/checklist-brief.md. Read it first. Report to: $HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md. Reply in the short form the brief gives."
      ```
      Paste the printed line into the Claude session (window C) and wait.
      Pass: Claude shows the agent's reply: its first line is `DONE`, it has at most 15
      lines, it gives a pytest result line and it ends with the path of the report file. <!-- src: .claude/agents/implementer.md "Where the report goes"; seen live 2026-10-13 21:55 UTC -->
      Fail: Claude writes the test file itself without an agent; or the reply is the whole
      report; or the launch is refused (paste the refusal).
      Expected, do not report: it takes two to three minutes, because the agent runs the
      whole suite once. If Claude answers that it has no agent type `implementer`, this
      session started before the file existed: open a new session and paste again.
      [agent] For you: this is the real implementer launch (opus/high, about 45,000 tokens); by the brief's rule a step whose point is that a subagent actually runs is yours.

- [ ] **C3 [T]. The full report is a file, and it starts with the status word.**
      ```
      head -1 "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"
      grep -c -E '^(- )?\*\*(Changed|Tests|Not built|Broken once|Not verified):\*\*' "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"
      ```
      Pass: `DONE` then `5`. <!-- src: .claude/agents/implementer.md "Report format"; the live run's report printed DONE and 5 -->
      Fail: `No such file or directory` (no report was written), or a count under 5 (paste
      the output of `grep -n '\*\*' "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"`).
      [agent] For you: depends on the C2 launch's report file.

- [ ] **C4 [T]. The launch is in the log, with the model and effort the file sets.**
      ```
      AFTER=$(venv/bin/simplex agents --ticket SIMP-D1-085 | grep -c "implementer .*opus/high .*launched  definition-file"); echo "new rows: $((AFTER - BEFORE))"
      venv/bin/simplex agents --ticket SIMP-D1-085 | grep "implementer " | tail -1
      ```
      Pass: `new rows: 1`, then a row with your time in the first column. <!-- src: agent_usage.py format_launches; hook_state.log_launch; seen live 2026-10-13 -->
      ```
      ...               implementer            SIMP-D1-085    opus/high     launched  definition-file
      ```
      Fail: `new rows: 0`, or `refused` in the row.
      Where the values come from: `opus/high` is what B1 printed from the file; the log shows
      whatever that file says. `new rows: 2` means Claude launched it twice: say so.
      [agent] For you: depends on the C2 launch. Part checked (sandbox): the step's grep pattern still matches the current `simplex agents` row format; the existing row `2026-10-13 21:55  implementer            SIMP-D1-085    opus/high     launched  definition-file` was counted by it.

- [ ] **C5 [T]. It touched one file and committed nothing.**
      ```
      git status --short
      test "$(git rev-parse HEAD)" = "$H" && echo "no commit made" || echo "FAIL: HEAD moved"
      ```
      Pass: exactly one line, `?? tests/test_smoke_` followed by your token and `.py`, then
      `no commit made`. <!-- src: .claude/agents/implementer.md Rules; the live run left one untracked file -->
      Fail: any other line from `git status`, no line at all, or `FAIL: HEAD moved`.
      [agent] For you: depends on the C2 launch.

- [ ] **C6 [T]. The test it wrote passes.**
      ```
      venv/bin/python -m pytest "tests/test_smoke_$TOKEN.py"
      ```
      Pass: the last line reads `1 passed in` followed by a time.
      Fail: `no tests ran`, `file or directory not found`, or a `failed` count.
      [agent] For you: depends on the C2 launch's test file.

- [ ] **C7 [T]. Clean up.**
      ```
      rm "tests/test_smoke_$TOKEN.py" && git status --short | grep -c ''
      ```
      Pass: `0`.
      Fail: a number above 0 (paste `git status --short`).
      [agent] For you: depends on the C2 launch. On the live checkout the count also includes `?? design/` (see P4) unless that folder is cleared first.

---

## E. Two choices made for you, to confirm or change

Neither is a test. Tick the box if the choice stands, or write what you want instead.

- [ ] **E1. What the orchestrator may still build itself.** As written in the procedure:
      "an edit of a few lines that needs no new test", and a code base whose branch defines
      no implementer that fits. Everything else of the brain's code goes to the implementer.
      That first limit is the agent's wording; you had not confirmed it.
      A different limit: ____
      [agent] For you: your choice. Part checked (sandbox): SKILL.md line 57 to 58 reads "an edit of a few lines that needs no new test, and a code base whose branch defines no implementer that fits", as quoted.

- [ ] **E2. The file reaches project branches by the usual merge from master**, like the
      reviewer and the scribe. Its description opens "Brain code only" so that a project's
      own implementers are picked for project code. The other choice is to keep it off
      project branches, as the game agents are kept off `app_test2`.
      Keep it off these branches: ____
      [agent] For you: your choice. Part checked (sandbox): implementer.md's description opens "Brain code only"; the file is on develop and not yet on master (master 0ec6255 lists six agent files, no implementer.md).

---

## Known limits

- This round is Linux only. The definition names the Windows venv programs
  (`venv/Scripts/python.exe`, `pytest.exe`, `ruff.exe`); no step runs them, and CI on macOS
  and Windows has not run on this commit.
- No fix round is run: resuming the implementer with review findings, and its appending to
  the same report file, are written in the definition and not tried here.
- The replies `NEEDS_CONTEXT` and `BLOCKED` are not provoked, and no brief with a missing
  ticket ID or scope is tried.
- On `develop` two implementers exist (`implementer` and `gameplay-implementer`). C2 names
  the agent, so this round does not test whether Claude picks the right one from the
  descriptions alone.
- In the session that built this, the agent list picked up the new file without a restart,
  after a branch switch. Whether every Claude Code version does that is not known; P5 asks
  for a session started after the pull for that reason.
- `README.md` still lists six agent roles; it is on the documentation ticket SIMP-D1-082.
- `~/projects/simplex_mind/.work/SIMP-D1-085/` keeps this round's brief and report; it is never cleaned
  automatically.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest` | Runs the whole test suite; changes nothing |
| `venv/bin/python -m pytest` with the two test ids of A2, or the file of C6 | Runs the named tests only |
| `grep -E ... .claude/agents/implementer.md` | Prints four lines of the definition's frontmatter |
| `grep -c ... SKILL.md` / `CLAUDE.md` | Counts the sentence that sends brain code to the implementer |
| `cat > ~/projects/simplex_mind/.work/SIMP-D1-085/checklist-brief.md` | Writes the round's brief, in the brain's git-ignored .work folder |
| The prompt of C2 | **Spend:** one launch of the implementer (about 45,000 tokens, two to three minutes); it creates one untracked test file |
| `venv/bin/simplex agents --ticket SIMP-D1-085` | Reads the launch log; changes nothing |
| `git status --short`, `git rev-parse HEAD` | Read only |
| `rm tests/test_smoke_$TOKEN.py` | Deletes the one file the launch created |

Nothing here writes anything unless a step says so.
