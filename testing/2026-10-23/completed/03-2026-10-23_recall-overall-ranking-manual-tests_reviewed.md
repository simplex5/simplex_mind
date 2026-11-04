# Recall overall ranking — manual tests (SIMP-D1-165)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-10-23_recall-overall-ranking-manual-tests_reviewed.md`. Ticket SIMP-D1-165 closes only on your marks.

**Verified against:** 03fd6e35430ddec1010468e20d9bc99155c4378b
**Covers:** src/utils/agent_skills/memory/recall_eval.py
**Branch under test:** feature/SIMP-D1-161-addressed-tree — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/<user> ...` instead
      of `! <user> ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] For you: your own terminal. Each step activates the venv itself in its first line.
      ```
- [x] `git branch --show-current` prints `feature/SIMP-D1-161-addressed-tree`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed feature/SIMP-D1-161-addressed-tree.
      ```
- [x] The checkout carries the change (the feature branch is local only, so there is nothing to pull):
      ```
      cd /home/<user>/projects/<user>_mind && git merge-base --is-ancestor 03fd6e3 HEAD && echo carries-03fd6e3
      ```
      Pass: `carries-03fd6e3`. Fail: no output (the checkout is on another commit: `git checkout feature/SIMP-D1-161-addressed-tree`).

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): carries-03fd6e3. The step said git pull, but the feature branch has no upstream, so git pull fails.
      ```

---

## A. The overall ranking and the direction subheaders

Every step's first line goes to the repo, activates the venv and sets `D` (this checklist's folder), `S` (the
last benchmark) and `R` (today's paid run), so each step runs on its own in a fresh terminal. Nothing here calls
a model or spends money: the paid run's ratings are already saved in `$R`.

- [x] **A1. The last benchmark gets a ranking and a `best overall:` line.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-165/check && S=.work/SIMP-D1-155/confirm && R=.work/SIMP-D1-162/run
      rm -rf "${D:?}" && mkdir -p "$D" && <user> memory eval report --pool $S/pool.json --judged $S/judged-sonnet-medium.json --out-dir $D/report-old 2>&1 | tail -1
      ```
      Pass: `best overall: tree:V3 66.7 (finds the right: tree:V3, catches what is needed: tree:V3, stays quiet: today)`.
      <!-- src: recall_eval.py cmd_report, rank_line -->
      Fail: an `ERROR` line, a traceback, or no `best overall:` line.

      **Seen:**
      ```
      [agent] PASS (run alone in an empty shell started outside the repo): best overall: tree:V3 66.7 (finds the right: tree:V3, catches what is needed: tree:V3, stays quiet: today).
      ```

- [x] **A2. The Markdown has the ranking right after the headline, and every metric table has the subheader row.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-165/check && S=.work/SIMP-D1-155/confirm && R=.work/SIMP-D1-162/run
      grep "^## " $D/report-old/recall-eval.md | head -3; grep -c "\*higher is better\*\|\*lower is better\*" $D/report-old/recall-eval.md
      ```
      Pass: the first three section lines are `## Provenance`, `## Headline`, `## Overall ranking`, then `8`: one
      subheader row in each metric table (the headline, three ranking tables, every system, two floor-sweep tables,
      per scope).
      Fail: `## Overall ranking` missing or not third, or a count other than `8` (the code before this change prints `0`).
      Run A1 first: this step reads its output.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): ## Provenance, ## Headline, ## Overall ranking, then 8. The first count matched only tables with a blank first column (4).
      ```

- [x] **A3. Look at today's comparison page.** It holds old, today, the meaning tree V1–V5 and the addressed (TCP/IP)
      tree V1–V5, and opens in your browser.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-165/check && S=.work/SIMP-D1-155/confirm && R=.work/SIMP-D1-162/run
      <user> memory eval report --pool $R/pool.json --judged $R/judged-sonnet-medium.json --check $R/judged-opus-low.json --out-dir $D/report-run --tree-note "meaning tree of the SIMP-D1-155 confirmation snapshot, dashboard-v1/v2/v3 renamed (SIMP-D1-156)" --tree-note "addr=addressed tree (<user> memory tree address) on a copy of the same snapshot" --open 2>&1 | tail -1
      ```
      Pass: the terminal's last line is
      `best overall: tree:V3@0.55 59.8 (finds the right: tree:V3@0.55, catches what is needed: tree:V3@0.55, stays quiet: tree:V5)`,
      and on the page, near the top, an **Overall ranking** with one table for all messages and one per scope, each
      column topped by `higher is better` or `lower is better`, the best of each column marked; every other metric table
      also has the higher/lower row (the bar charts keep their direction badge instead).
      This step is your judgement: write one line on whether the ranking reads clearly.
      Fail: write what is missing or unclear.

      **Seen:**
      ```
      [agent] For you: the look of the page. Run without --open, the last line was best overall: tree:V3@0.55 59.8 (finds the right: tree:V3@0.55, catches what is needed: tree:V3@0.55, stays quiet: tree:V5).
      ```

- [x] **A4. The tests pass.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-165/check && S=.work/SIMP-D1-155/confirm && R=.work/SIMP-D1-162/run
      python -m pytest tests/test_recall_eval.py
      ```
      Pass: a last line `69 passed in …`.
      Fail: any `failed` or `error` count.

      **Seen:**
      ```
      [agent] PASS (run alone in an empty shell started outside the repo): 69 passed in 25.71s.
      ```

- [x] **A5. Clean up this checklist's copies** (it leaves today's run in `$R` alone). Run it once you are done.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-165/check && S=.work/SIMP-D1-155/confirm && R=.work/SIMP-D1-162/run
      rm -rf "${D:?}" && echo cleaned
      ```
      Pass: `cleaned`.

      **Seen:**
      ```
      [agent] PASS (run alone in an empty shell started outside the repo): cleaned. Run it yourself once you are done.
      ```

## Known limits

- Accepted limit (SIMP-D1-165 F1): Scores are computed from unrounded values, so two systems that both display 0.42 can score 100 and 0 in one column. — Ranking scores use the full values, not the two decimals the tables show, so two systems that look equal in a table can still score apart in the ranking.
- Accepted limit (SIMP-D1-165 F2): RANK_INTRO is fixed text naming old and V3@0.55 even when a pool lacks them. — The sentence above the ranking names old and V3@0.55 even on a pool that lacks them (an old or trimmed pool).
- Accepted limit (SIMP-D1-165 F3): The shown-per-message column's subheader reads 'neither better nor worse' rather than blank; matches the page's existing wording. — The 'shown per message' column is labelled 'neither better nor worse', as elsewhere on the page.
- Quiet rate counts only messages where the judge rated nothing needed; there were 6 in today's run, so it is shown but left out of every score.
- Not covered: whether the ranking's winner is really better. Read the intervals and paired differences on the page; the ranking uses point values only.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `<user> memory eval report --pool P --judged J [--check J2] --out-dir DIR [--open]` | Writes the Markdown and the page from saved ratings; no model call, no spend |
| `python -m pytest FILE` | Runs the tests |

Nothing here writes anything unless a step says so.
