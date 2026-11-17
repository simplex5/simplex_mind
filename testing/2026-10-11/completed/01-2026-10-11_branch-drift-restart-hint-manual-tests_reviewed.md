# Branch drift restart hint — manual tests (SIMP-D2-160)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: the branch-drift marker names the remedy in both wordings and its three tests pass; since the project layer a branch switch is no longer how projects change, so the wording question B4 is overtaken; the agent pass marked 6 of 8. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-11_branch-drift-restart-hint-manual-tests_reviewed.md`. Ticket SIMP-D2-160 closes only on your marks.

**Verified against:** cdc2b95 (PRE3, A1 and B2 corrected on 2026-11-17, SIMP-D2-214)
**Covers:** src/utils/agent_skills/memory/protocol_gate.py, tests/test_protocol_gate.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: the marker printed while a session is on a different branch than the one it
started on now says what to do and why. Before: `[branch-drift: session started on X, now on Y]`.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `c34fc1a` or later (`git merge-base --is-ancestor c34fc1a HEAD && echo carried` prints `carried`).

---

## A. The test that pins the wording (Git Bash)

- [ ] **A1. The branch-drift test passes with the new marker text.** Run in Git Bash:
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python -m pytest tests/test_protocol_gate.py -k branch_drift
      ```
      Pass: the last line reads `3 passed, 180 deselected in` followed by a time.
      Fail: `1 failed`, or `no tests ran`. Paste the output under this box.
      <!-- src: tests/test_protocol_gate.py test_branch_drift_fires_every_prompt_while_drifted -->

---

## B. The marker as you see it (inside a Claude Code session)

Every step in this section runs **inside a Claude Code session**, not in Git Bash. The
throwaway branch is cut from `develop`, so it carries the same code; nothing is committed
or pushed.

- [ ] **B1. A fresh session on `develop` shows no drift marker.** Start a NEW Claude Code
      session in `H:/projects/simplex_mind` (close this one first), then type this prompt:
      ```
      question: reply with the single word ok
      ```
      Pass: no line containing `[branch-drift:` appears.
      Fail: a `[branch-drift:` line appears. Paste it under this box.
      This first prompt is what records `develop` as the session's starting branch — B2
      depends on it, so do not skip it.

- [ ] **B2. After a branch switch the marker says to restart and why.** In the SAME
      session, type this (the `!` runs it in the session's shell):
      ```
      ! git checkout -q -b drift-check-SIMP-D2-160
      ```
      Then type this prompt:
      ```
      question: reply with the single word ok
      ```
      Pass: the terminal shows one of these lines, word for word. With no project setting
      (`simplex project list` prints `active_project: none` first):
      `[branch-drift: session started on develop, now on drift-check-SIMP-D2-160 — restart Claude Code, or tickets and memory may be filed under the wrong project]`
      With a project setting, the session's own project is named instead (here `runrunrun`, the
      setting on 2026-11-17):
      `[branch-drift: session started on develop, now on drift-check-SIMP-D2-160 — start a new session; tickets and memory stay with this session's project runrunrun]`
      <!-- src: src/utils/agent_skills/memory/protocol_gate.py main (systemMessage, branch_drift) -->
      Fail: no `[branch-drift:` line, or the line ends at `now on drift-check-SIMP-D2-160]`
      with no restart sentence (the old wording). Paste what you saw under this box.

      Expected — do not report: the same line starts with `[protocol-gate: branch_drift]`
      and may list other checks. Claude's reply may also talk about the branch switch
      instead of answering `ok`: the gate tells the model about the drift as well as you.

- [ ] **B3. Switching back clears it.** In the SAME session, type these one at a time:
      ```
      ! git checkout -q develop
      ```
      ```
      ! git branch -D drift-check-SIMP-D2-160
      ```
      Pass for the second command: `Deleted branch drift-check-SIMP-D2-160 (was ` followed
      by a commit id. Then type this prompt:
      ```
      question: reply with the single word ok
      ```
      Pass: no `[branch-drift:` line appears on this prompt.
      Fail: the marker still appears. Paste it under this box.

- [ ] **B4. The wording does its job.** Read the B2 line as someone who did not build this.
      Pass: it is clear that restarting Claude Code is what to do, and what goes wrong if
      you do not. If you want different words, write them here: ____

---

## Known limits

- Every branch other than `develop` (`master`, and project branches such as `animal-town`,
  `dlss5`, `gta4-debug`, `florida-property-tax`, `fix-pixel`) still prints the old wording
  until `develop` is merged into it. The code that
  runs is the code of the branch checked out at that moment, so a real switch from
  `develop` to `animal-town` shows the OLD marker today. That is why B2 uses a throwaway
  branch cut from `develop`.
- Only the terminal marker changed. The longer explanation the gate gives the model
  (`BRANCH DRIFT: …`) is unchanged; it already said to start a new session.
- Not covered: sessions under other agents (Codex, Cursor) — the gate is a Claude Code hook.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `python` and `simplex` from the venv on PATH for this terminal window |
| `python -m pytest tests/test_protocol_gate.py -k branch_drift` | Runs the three branch-drift tests on temp databases; writes nothing, no spend |
| `! git checkout -q -b drift-check-SIMP-D2-160` | Creates a local throwaway branch from `develop` and switches to it; nothing is pushed |
| `! git checkout -q develop` | Switches back |
| `! git branch -D drift-check-SIMP-D2-160` | Deletes the throwaway branch |
| `question: reply with the single word ok` | A prompt to Claude; one small model reply each time (three in total), no ticket is created |

Nothing here writes anything unless a step says so.
