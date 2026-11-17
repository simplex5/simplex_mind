# Brain implementer — manual tests (SIMP-D1-085)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: the single implementer agent it launches no longer exists: it was split into implementer-s, -m and -l (SIMP-D1-200), which build brain code daily, so C2-C7 cannot run as written; question E1 (what the orchestrator may build itself) is answered by the Modes decision of 2026-11-16 (in Quick the agent builds directly), E2 (reaching project branches) is moot since the project branches were archived with the project layer; the agent pass marked 8 of 18. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-13_brain-implementer-manual-tests_reviewed.md`. Ticket SIMP-D1-085 closes only on your marks.

**Verified against:** 9b4804fdbf16a0ef782139870053b227151ffa67; section C's paper paths corrected on 2026-10-20 from `~/.simplex-work/SIMP-D1-085` to `~/projects/simplex_mind/.work/SIMP-D1-085` (SIMP-D1-088 moved papers into the repo, where the settings allow agents to write); steps A1 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047)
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
- [ ] **P2 [T].** `git branch --show-current` prints `develop`.
- [ ] **P3 [T].** `git pull` prints `Already up to date.` or fast-forwards to `697bd74` or later.
- [ ] **P4 [T].** `git status --short` prints nothing. If it prints a line, section C's
      check of what the agent touched cannot be read: clear it first.
- [ ] **P5 [C]. A Claude Code session is open in `simplex_mind` on `develop`**, started after
      P3. Why after: a session started earlier may not offer the new agent.

---

## A. The automated suite

- [ ] **A1 [T]. The whole suite.**
      ```
      venv/bin/python -m pytest
      ```
      Pass: the last line reads `N passed in` followed by a time, with no `failed` or `error` (N was 836 with 1 skipped at 697bd74 on Linux, 1098 on 2026-10-19 on macOS). <!-- src: pytest summary -->
      Fail: any `failed` or `error` count. Paste the last five lines.

- [ ] **A2 [T]. The two tests this change added.**
      ```
      venv/bin/python -m pytest tests/test_agent_guard.py::test_this_repos_implementer_writes_code_and_cannot_launch tests/test_agent_definitions.py::test_skill_sends_brain_code_to_the_implementer
      ```
      Pass: the last line reads `2 passed in` followed by a time. <!-- src: run at 697bd74 on 2026-10-13 -->
      Fail: `no tests ran`, or a `failed` count.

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

- [ ] **B2 [T]. The procedure and CLAUDE.md send brain code to it.**
      ```
      grep -c 'goes to `implementer`' .claude/skills/delegated-work/SKILL.md
      grep -c 'by the `implementer` agent (SIMP-D1-085)' CLAUDE.md
      ```
      Pass: `1` then `1`. <!-- src: SKILL.md step 3; CLAUDE.md "Delegated Work", the procedure bullet; both printed 0 at 8aefdfb, before the change -->
      Fail: a `0`.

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

- [ ] **C3 [T]. The full report is a file, and it starts with the status word.**
      ```
      head -1 "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"
      grep -c -E '^(- )?\*\*(Changed|Tests|Not built|Broken once|Not verified):\*\*' "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"
      ```
      Pass: `DONE` then `5`. <!-- src: .claude/agents/implementer.md "Report format"; the live run's report printed DONE and 5 -->
      Fail: `No such file or directory` (no report was written), or a count under 5 (paste
      the output of `grep -n '\*\*' "$HOME/projects/simplex_mind/.work/SIMP-D1-085/report-$TOKEN.md"`).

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

- [ ] **C5 [T]. It touched one file and committed nothing.**
      ```
      git status --short
      test "$(git rev-parse HEAD)" = "$H" && echo "no commit made" || echo "FAIL: HEAD moved"
      ```
      Pass: exactly one line, `?? tests/test_smoke_` followed by your token and `.py`, then
      `no commit made`. <!-- src: .claude/agents/implementer.md Rules; the live run left one untracked file -->
      Fail: any other line from `git status`, no line at all, or `FAIL: HEAD moved`.

- [ ] **C6 [T]. The test it wrote passes.**
      ```
      venv/bin/python -m pytest "tests/test_smoke_$TOKEN.py"
      ```
      Pass: the last line reads `1 passed in` followed by a time.
      Fail: `no tests ran`, `file or directory not found`, or a `failed` count.

- [ ] **C7 [T]. Clean up.**
      ```
      rm "tests/test_smoke_$TOKEN.py" && git status --short | grep -c ''
      ```
      Pass: `0`.
      Fail: a number above 0 (paste `git status --short`).

---

## E. Two choices made for you, to confirm or change

Neither is a test. Tick the box if the choice stands, or write what you want instead.

- [ ] **E1. What the orchestrator may still build itself.** As written in the procedure:
      "an edit of a few lines that needs no new test", and a code base whose branch defines
      no implementer that fits. Everything else of the brain's code goes to the implementer.
      That first limit is the agent's wording; you had not confirmed it.
      A different limit: ____

- [ ] **E2. The file reaches project branches by the usual merge from master**, like the
      reviewer and the scribe. Its description opens "Brain code only" so that a project's
      own implementers are picked for project code. The other choice is to keep it off
      project branches, as the game agents are kept off `app_test2`.
      Keep it off these branches: ____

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
