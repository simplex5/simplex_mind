# Recall judges side by side — manual tests (SIMP-D1-168)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-10-23_recall-judges-side-by-side-manual-tests_reviewed.md`. Ticket SIMP-D1-168 closes only on your marks.

**Verified against:** f4c24b108ad4ca0d15cbfc6d4f622094be2c69bb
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
      [agent] For you: your own terminal; every step below also sets up its own venv.
      ```
- [x] `git branch --show-current` prints `feature/SIMP-D1-161-addressed-tree`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed feature/SIMP-D1-161-addressed-tree.
      ```
- [x] The checkout carries the change (the feature branch is local only, so there is nothing to pull):
      ```
      cd /home/<user>/projects/<user>_mind && git merge-base --is-ancestor f4c24b1 HEAD && echo carries-f4c24b1
      ```
      Pass: `carries-f4c24b1`. Fail: no output (the checkout is on another commit: `git checkout feature/SIMP-D1-161-addressed-tree`).

      **Seen:**
      ```
      [agent] PASS: run in an empty shell outside the repo, printed carries-f4c24b1.
      ```

---

## A. Two judges in one report

Every step's first line goes to the repo, activates the venv and sets `D` (this checklist's folder), `R` (the run with
all memories) and `U` (the run without the 134 unsorted memories), so each step runs on its own in a fresh terminal.
Nothing here calls a model: both pools are already judged by Opus low and Opus high.

- [x] **A1. The full-memory run renders with Opus low as the main judge and Opus high beside it.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      rm -rf "${D:?}" && mkdir -p "$D" && <user> memory eval report --pool $R/pool.json --judged $R/judged-opus-low.json --check $R/judged-opus-high.json --out-dir $D/full 2>&1 | grep "best overall"
      ```
      Pass: two lines, `best overall: tree:V1 60.8 (finds the right: tree:V3@0.55, catches what is needed: tree:V3@0.55, stays quiet: tree:V5)`
      and `best overall (check opus high): tree:V2 58.6`.
      <!-- src: recall_eval.py cmd_report, rank_line, judges (check_best) -->
      Fail: one line only, an `ERROR` line or a traceback.
      Expected, do not report: the two judges name different winners. Their overall scores sit within a few points,
      which is why no winner is named yet (memory #530).

      **Seen:**
      ```
      [agent] PASS: in an empty shell, printed best overall: tree:V1 60.8 (finds the right: tree:V3@0.55, catches what is needed: tree:V3@0.55, stays quiet: tree:V5) and best overall (check opus high): tree:V2 58.6.
      ```

- [x] **A2. The new section sits right after the overall ranking and names both judges.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      grep "^## " $D/full/recall-eval.md | sed -n 3,5p; grep -A2 "^## Judges side by side" $D/full/recall-eval.md | tail -1
      ```
      Pass: `## Overall ranking`, `## Judges side by side`, `## Every system at its own floor`, then
      `On the 150 messages both judges rated: main judge opus, effort low (columns opus low), check judge opus, effort high (columns opus high); a difference is opus high minus opus low.`
      <!-- src: recall_eval.py judges, md_judges -->
      Fail: no `## Judges side by side` line, or it is not between the other two. Run A1 first: this step reads its output.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): ## Overall ranking, ## Judges side by side, ## Every system at its own floor, then On the 150 messages both judges rated: main judge opus, effort low (columns opus low), check judge opus, effort high (columns opus high); a difference is opus high minus opus low.
      ```

- [x] **A3. A check judge that rated fewer messages: both sides use only the shared messages.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      python -c "import json; j = json.load(open('$R/judged-opus-high.json')); j['messages'] = j['messages'][:30]; json.dump(j, open('$D/part.json', 'w'))" && <user> memory eval report --pool $R/pool.json --judged $R/judged-opus-low.json --check $D/part.json --out-dir $D/part > /dev/null 2>&1; grep -A2 "^## Judges side by side" $D/part/recall-eval.md | tail -1 | grep -o "On the 30 messages.*\|The main judge rated .*"
      ```
      Pass: a line starting `On the 30 messages both judges rated` and ending
      `The main judge rated 150 messages and the check judge 30: every value here, the main judge's too, is computed on the 30 both rated only.`
      <!-- src: recall_eval.py judges (lead, intro) -->
      Fail: `On the 150 messages`, no line, or an `ERROR`. Run A1 first: it makes `$D`.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): On the 30 messages both judges rated ... The main judge rated 150 messages and the check judge 30: every value here, the main judge's too, is computed on the 30 both rated only.
      ```

- [x] **A4. Without a second judge the report has no such section.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      <user> memory eval report --pool $R/pool.json --judged $R/judged-opus-low.json --out-dir $D/single > /dev/null 2>&1; grep -c "^## Judges side by side" $D/single/recall-eval.md
      ```
      Pass: `0`. Fail: `1`, or `No such file` (the report did not run). Run A1 first: it makes `$D`.

      **Seen:**
      ```
      [agent] PASS: printed 0.
      ```

- [ ] **A5. Look at the run without the unsorted memories, both judges side by side, in your browser.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      <user> memory eval report --pool $U/pool.json --judged $U/judged-opus-low.json --check $U/judged-opus-high.json --out-dir $D/reduced --tree-note "meaning tree of the SIMP-D1-155 snapshot with the 134 unsorted memories of either tree retired (SIMP-D1-166), keywords rebuilt" --tree-note "addr=addressed tree built on the same reduced copy (192 memories, no unsorted)" --open 2>&1 | grep "best overall"
      ```
      Pass: the terminal shows `best overall: tree:V2 61.9 (finds the right: –, catches what is needed: tree:V3@0.55, stays quiet: tree:V5)`
      and `best overall (check opus high): tree:V1 60.7`; the page opens, and after the overall ranking a
      **Judges side by side** section shows each system's precision, F1, needed-hit rate, noise and overall score under
      opus low, opus high and their difference.
      This step is your judgement: write one line on whether the two judges read clearly side by side.
      Fail: write what is missing or unclear.
      Expected, do not report: "finds the right" shows `–`. One system (`tree.addr:V5`) showed something on under 10
      messages, so precision and F1 are left out of every score in this run (ranking rule K5).

      **Seen:**
      ```
      i didn't see anything happen
      ```

- [x] **A6. The tests pass.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      python -m pytest tests/test_recall_eval.py
      ```
      Pass: a last line `74 passed in …`. Fail: any `failed` or `error` count.

      **Seen:**
      ```
      [agent] PASS: 74 passed in 28.19s.
      ```

- [x] **A7. Clean up this checklist's copies** (the judged runs in `$R` and `$U` stay). Run it once you are done.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-D1-168/check && R=.work/SIMP-D1-162/run && U=.work/SIMP-D1-166/run
      rm -rf "${D:?}" && echo cleaned
      ```
      Pass: `cleaned`.

      **Seen:**
      ```
      [agent] PASS: printed cleaned. Run it again yourself once you are done with A5.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-168 F1): Differences in the judges side-by-side table are rounded on their own, so a row can read 0.64 | 0.60 | -0.03 and a difference can show -0.00. — A difference is computed from unrounded values, so it can differ by 0.01 from the two shown values and can read -0.00.
- Accepted limit (SIMP-D1-168 F2): Without --check the page still carries the hidden judges section, its script and "judges": null, so the HTML is not byte-identical, though it renders the same; the Markdown is byte-identical. — A report without a second judge still carries the page's empty judges section in its HTML source; nothing extra shows on the page.
- Accepted limit (SIMP-D1-168 F3): The test that the side-by-side overall scores match each judge's own analyse() ranking runs only on full overlap, not on a partial one. — The match between the side-by-side scores and a full single-judge report is tested when both judges rated the same messages; the partial-overlap case is tested for counts only.
- Not covered: which judge is right. The section shows where Opus low and Opus high differ; the Agreement section gives how often they agree (kappa 0.82 on both runs).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `<user> memory eval report --pool P --judged J [--check J2] --out-dir DIR [--open]` | Writes the Markdown and the page from saved ratings; no model call |
| `python -m pytest FILE` | Runs the tests |

Nothing here writes anything unless a step says so.
