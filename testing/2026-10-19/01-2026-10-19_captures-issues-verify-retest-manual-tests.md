# Checklist 06 re-test: the corrected C6 and E20, and B11 reworded

Checklist 06 came back with three steps open. C6 and E20 quoted values that are out of date (the
app works; the text was wrong), and B11 read as if there were a Next button to click. This file
asks the same three things again, with the text corrected. Steps an agent already checked carry
its evidence, starting `[agent]`: read it and tick the box if you accept it.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-19_captures-issues-verify-retest-manual-tests_reviewed.md`. DASH-D1-010 and
DASH-D1-019 close only on your marks of section A, DASH-D1-065 on B1; A3 is DASH-D1-069 (deferred).

**Verified against:** 6e7be9c (code unchanged since 63a9a40; section B added 2026-10-19)
**Covers:** web/src/issues/IssuesScreen.tsx, web/src/screens/filters.tsx, web/src/checklist/StepCard.tsx, web/src/issues/ReproSteps.tsx, web/src/issues/model.ts, web/src/screens/boardProfiles.tsx
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries this code, served by a dashboard started after it.

## Prerequisites

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd ~/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: `develop`, then `63a9a40` or a later commit.
      Fail: another branch. Paste both lines.

- [ ] **P2. The dashboard is restarted.** This matters this time: on 2026-10-19 your running
      dashboard server was the one started at 01:48 on 2026-10-18, older than several fixes these
      checklists test, while its pages came from a newer build (the Issues page read
      `0 OF 0 ISSUES` because of it). In the terminal where `simplex-dashboard` runs, press
      Ctrl-C, then start it again:
      ```
      simplex-dashboard
      ```
      Pass: possibly `simplex-dashboard: building the web app` first, then
      `simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/simplex-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `simplex-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: find its terminal and stop it there first). Paste the output.

---

## A. The three steps

- [ ] **A1. Issue filters count and fold (corrected C6).** Open this address:
      ```
      http://127.0.0.1:4317/review/issues?project=simplex_dashboard
      ```
      1. Write down the count line under the toolbar: `N OF M ISSUES · BUGS YOU REPORTED`.
         M is every bug you reported, in every project; the project choice is one of the filters,
         so it narrows N, not M. Write M here: ____
      2. Click `FILTERS`, click `+ MAJOR` in `SEVERITY`, then click `FILTERS` again to fold the groups.
      3. Remove the `SEVERITY: major` tag beside the button with its `×`.

      Pass:
      - At the start the button reads `FILTERS · 1` and the tag beside it `PROJECT: simplex_dashboard`.
      - After step 2 it reads `FILTERS · 2` with both tags, only major issues are listed, the
        address holds `severity=major`, and the count line still ends `OF M ISSUES` with the same M.
      - After step 3 it reads `FILTERS · 1` again and the list is back to N rows.
      <!-- src: web/src/issues/IssuesScreen.tsx countLine(list.length, all.length), the Filters button "Filters" + (set ? " · " + set : ""); web/src/screens/filters.tsx ChosenTags -->
      Fail: M changes when a chip is set, the button count is off, or no tag shows while folded.
      Paste the count line and the toolbar.
      > Expected, do not report: `FILTERS · 1` before you choose anything. The project in the
      > address counts as a chosen filter (true since 3e00210). Old C6 said `FILTERS` and `1 OF 2`.

- [ ] **A2. A passed step shows no issue chip (corrected E20).** The runner draws a step's issue
      chip only while the step is failed; once Verify's `PASSES NOW` turns it to pass, the chip
      goes, and the issue link stays in the saved mark (Verify and Rounds still use it).
      ```
      cd ~/projects/simplex_dashboard && grep -c 'st === "fail" && <StepIssue' web/src/checklist/StepCard.tsx
      ```
      Pass: `1`.
      <!-- src: web/src/checklist/StepCard.tsx line 131, {st === "fail" && <StepIssue .../>} -->
      Fail: `0` (the chip rule changed: then the chip may show on passed steps; say what you see).
      > The rest of old E20 (the `C2 now passes` toast, `FAILED STEPS TO RE-RUN · 0`, PASS lit with
      > the text kept after F5) passed in the agent run on 2026-10-18; only the chip line was wrong.

- [ ] **A3. Dictate (B11, reworded).** You need Chrome with a microphone. Nothing is saved: a new
      issue stays a draft in this browser until you press `SAVE`, and this step never does.
      1. On the Issues page click `NEW ISSUE`.
      2. Under `REPRO STEPS` click `DICTATE`. Allow the microphone if Chrome asks.
      3. Speak this sentence aloud, as one sentence. It is only words to say; there is no Next
         button on the page: **"open the board then click the next button"**
      4. Click `STOP DICTATION`.

      Pass: one of these three.
      - Two new steps, `1. Open the board` and `2. Click the next button`. The word "next" inside
        the sentence must not split it (ruling R-D26).
      - Or a yellow toast `Dictation is not available in this browser`.
      - Or a toast starting `Dictation stopped:`, such as `Dictation stopped: network` (Brave and
        Chromium have the speech interface but no speech service).
      <!-- src: web/src/issues/ReproSteps.tsx toggleRec (DICTATION_UNAVAILABLE, "Dictation stopped: " + e.error); web/src/issues/model.ts splitDictation (splits on "then", and on "next" only at the start or after "and") -->
      Fail: the steps split as `Click the` and `Button`, or `DICTATE` does nothing and shows no
      toast. Write which browser you used.
      Clean up: remove the dictated steps with their `×` (`Remove step 1`, `Remove step 2`) and
      leave the page without pressing `SAVE`.

---

## B. Board profiles (checklist 04, re-test of A7)

Added 2026-10-19 when checklist 04 came back with A7 open: after A6, `Critical` was already
chosen, so the `+ CRITICAL` chip A7 told you to click did not exist (DASH-D1-065 F8). This
version starts from a clean Board and cleans up after itself. It writes one profile to the
dashboard's `data/board-profiles.json` and deletes it again.

- [ ] **B1. A profile without a project keeps the project you are on (corrected A7).**
      1. Open `http://127.0.0.1:4317/board`. In `Project` choose `All projects`. If any chip is
         set, click `CLEAR ALL` (the button shows only while something is chosen).
      2. Click `+ CRITICAL`, then `SAVE AS PROFILE`.
      3. In the dialog type the name `all critical` and click `SAVE`.
      4. In `Project` choose `simplex_mind`. In the `PROFILES` menu choose `all critical`.
      5. Clean up: click `DELETE`, then `DELETE` in the dialog.

      Pass:
      - In step 3 the `Save the project with it` box is unticked and greyed (it cannot be ticked
        while `All projects` is chosen), and Save shows the toast `Profile all critical saved`.
      - After step 4 `Project` still reads `simplex_mind`, `Critical` is the only chip chosen, and
        the address holds `priority=critical`, `project=simplex_mind` and `profile=bp…`, with no
        other filter key.
      - After step 5 a toast `Profile all critical deleted`, `profile=` leaves the address, and the
        menu reads `No profile`.
      <!-- src: web/src/screens/boardProfiles.tsx SAVE_PROJECT (disabled without a chosen project), create: toast "Profile " + name + " saved", apply keeps the project when the profile saved none (R-D49), delete toast "Profile " + name + " deleted" -->
      Fail: the box can be ticked with All projects, applying `all critical` changes the project,
      or the profile stays after Delete. Paste the address.

---

## Known limits

- Accepted limit (DASH-D1-010 F7): spend.py cost_of_ticket runs one extra history query per issue per minute (internal, not visible).
- Accepted limit (DASH-D1-010 F9): at the default limit (80k tokens, 3 rounds) about 3 in 10 of your tickets show 'going in circles'; the limit is changeable per project on the Issues screen; a ticket closed from the command line without Verify counts 0 fix rounds.
- Dictation is only tested in the browser you use; A3's second and third Pass lines are the
  browsers without a working speech service.
- A1 and A2 re-check only the lines that were wrong; the rest of C6 and E20 passed on 2026-10-18.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard's branch and commit |
| `simplex-dashboard` | Builds the web app if needed and starts the dashboard on 127.0.0.1:4317 |
| `grep -c '...' web/src/checklist/StepCard.tsx` | Counts the line that limits the issue chip to failed steps |

Nothing here writes anything. No step spends money.
