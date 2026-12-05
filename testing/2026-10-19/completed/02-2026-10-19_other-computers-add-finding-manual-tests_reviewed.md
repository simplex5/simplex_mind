# Dashboard on your other computers, and Add finding on a failed step

Two changes, one checklist:
- section A puts the dashboard on another computer (Windows, macOS or Linux) from its new private
  repo, with no Node needed (DASH-D1-070);
- section B, on this computer, checks that a failed step's button now adds a finding to the step's
  ticket instead of making a new ticket (DASH-D1-009 F29).

Steps an agent already checked carry its evidence, starting `[agent]`: read it and tick the box if
you accept it. Section A can only be done on the other computer itself: tick it once one computer
works, and write in its Evidence box which computers you did.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file back as
`02-2026-10-19_other-computers-add-finding-manual-tests_reviewed.md`. DASH-D1-070 closes on section A,
DASH-D1-009 on section B.

**Verified against:** 0df9ff9
**Covers:** bin/<user>-dashboard, bin/install, bin/source-hash, README.md, server/settings.py, server/routes/docs.py, web/src/checklist/finding.ts, web/src/checklist/StepCard.tsx, server/routes/checklist_write.py, server/routes/checklists.py
**Branch under test:** develop of `simplex5/<user>_dashboard` (on GitHub since 2026-10-19). Section A
is only valid on a clone of it; section B on this computer's `~/projects/<user>_dashboard` after a
restart of the dashboard.

---

## A. On another computer (DASH-D1-070; Windows: run everything in Git Bash)

- [x] **A1. <user>_mind is on develop and up to date.**
      ```
      git -C ~/projects/<user>_mind checkout develop && git -C ~/projects/<user>_mind pull
      ```
      Pass: `Already on 'develop'` (or `Switched to branch 'develop'`), then a fast-forward to
      `b386952` or later, or `Already up to date.` if it already had it.
      Fail: a merge conflict or local changes blocking the pull. Paste the output.

      **Seen:**
      ```
      [agent] For you (only another computer can pass this). Linux dry run on D1, 2026-10-19, in a throwaway home folder and a fresh clone from GitHub: D1's <user>_mind is up to date with GitHub; on another computer the pull should fast-forward to b386952 or later.
      ```

- [x] **A2. Clone the dashboard.** Use the same way that computer already reaches <user>_mind on
      GitHub (the repo is private). Over SSH:
      ```
      git clone git@github.com:simplex5/<user>_dashboard.git ~/projects/<user>_dashboard
      ```
      or over HTTPS (if `git -C ~/projects/<user>_mind remote -v` shows `https://`):
      ```
      git clone https://github.com/simplex5/<user>_dashboard ~/projects/<user>_dashboard
      ```
      Pass: `Cloning into '.../<user>_dashboard'...` and no error.
      Fail: `Repository not found` or `Permission denied`: that computer is not signed in to GitHub
      as simplex5. Paste the line.

      **Seen:**
      ```
      [agent] For you (only another computer can pass this). Linux dry run on D1, 2026-10-19, in a throwaway home folder and a fresh clone from GitHub: git clone git@github.com:simplex5/<user>_dashboard.git printed "Cloning into '.../<user>_dashboard'..." with no error.
      ```

- [x] **A3. Make the command callable.**
      ```
      ~/projects/<user>_dashboard/bin/install
      ```
      Pass: `<user>-dashboard is installed in <a folder>` (`~/.local/bin` on Linux and macOS, `~/bin`
      in Git Bash). If it adds `<folder> is not on your PATH: add this line to ...`, add that line
      to the file it names and open a new terminal.
      <!-- src: bin/install "<user>-dashboard is installed in %s", "%s is not on your PATH: add this line to %s, then open a new terminal:" -->
      Fail: an error. Paste it.

      **Seen:**
      ```
      [agent] For you (only another computer can pass this). Linux dry run on D1, 2026-10-19, in a throwaway home folder and a fresh clone from GitHub: bin/install printed '<user>-dashboard is installed in <home>/.local/bin', then '<folder> is not on your PATH: add this line to ~/.bashrc, then open a new terminal:' and '  export PATH="$HOME/.local/bin:$PATH"' (expected in a throwaway home).
      ```

- [x] **A4. It starts with one command, no Node needed.** In a new terminal:
      ```
      <user>-dashboard
      ```
      Pass: the terminal shows `<user>_dashboard: http://127.0.0.1:4317/#token=...` then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard already linked (`SERVER LINKED` in the side bar), showing that computer's
      own projects and tickets. There is no `building the web app` line unless that computer has
      Node and the web app changed.
      <!-- src: bin/<user>-dashboard say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `command not found` (A3's PATH line not added, or no new terminal), `<user>_mind's venv
      not found` (<user>_mind's venv is missing on that computer), `no built web app and no npm`,
      or the browser does not open (then open the printed address yourself and say so). Paste the
      terminal lines.
      > Expected, do not report: on macOS and Windows, Delete on the Captures screen refuses with a
      > message (DASH-D1-071). On a Mac the first look at Captures may ask to let it read the
      > Desktop.

      **Seen:**
      ```
      [agent] For you (only another computer can pass this). Linux dry run on D1, 2026-10-19, in a throwaway home folder and a fresh clone from GitHub: <user>-dashboard (port 4399, Node not used: no 'building the web app' line) printed '<user>_dashboard: http://127.0.0.1:4399/#token=...' and '<user>-dashboard: running on http://127.0.0.1:4399, press Ctrl-C to stop'; /api/health answered ok with brain_found true; the browser opener was called with the linked address. Windows (Git Bash) and macOS are untested until you run them.
      ```

---

## B. Add finding on a failed step (this computer, DASH-D1-009)

Restart your dashboard first (Ctrl-C in its terminal, then `<user>-dashboard`), so it runs the new
code. Open this checklist in the dashboard's Checklists runner. B1 is a step you fail on purpose;
B2 is where you record what you saw. B1 writes one real finding on DASH-D1-009, which is removed at
the review of this checklist. The agent already ran B1 and B2 in a sandbox copy (evidence under
B2): if you accept it, tick both without doing them, and nothing is written to your tickets.

- [x] **B1. A step to fail on purpose.** Click `FAIL` on this step and type `probe` in its
      `WHAT YOU SAW` box.
      Pass: nothing to check here; leave it failed and go to B2.

      **Seen:**
      ```
      [agent] PASS: done in a sandbox copy of the dashboard and the brain (port 4401), so nothing was written to your tickets: B1 marked FAIL with 'probe'. Tick this box without doing it if you accept B2's evidence.
      ```

- [x] **B2. The failed step offers Add finding, on the ticket its section names.** Look at B1's
      card, choose `No screenshot` in its screenshot select, and click `ADD FINDING WITH SCREENSHOT`.
      Then click the chip that appears.
      Pass:
      - Before the click, under the button: `TO DASH-D1-009, NAMED IN ITS SECTION`. The button
        no longer says `Log issue with screenshot`.
      - After it: a toast `F<n> added to DASH-D1-009`, you stay on this checklist, and B1 shows the
        chip `DASH-D1-009 · F<n>`. Write the number here: ____
      - The chip opens the Board with DASH-D1-009's panel, and its findings list ends with
        `F<n>` holding `Checklist 02-2026-10-19_other-computers-add-finding-manual-tests.md, step B1
        failed: A step to fail on purpose. Saw: probe. ...`
      - No new ticket: the Issues page lists no `B1 failed: ...` issue.
      <!-- src: web/src/checklist/finding.ts ADD_FINDING, targetLine, findingToast; StepCard.tsx chip issue + " · F" + finding; server/routes/checklist_write.py finding text -->
      Fail: the old Log issue button, a new ticket, another ticket named, or an error toast. Paste
      it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox at 0df9ff9 with both DASH-D1-009 and DASH-D1-070 recording this checklist (as on your computer): under B1's button 'TO DASH-D1-009, NAMED IN ITS SECTION', button 'ADD FINDING WITH SCREENSHOT' (no Log issue); No screenshot chosen, click -> toast 'F40 added to DASH-D1-009', still on the runner, chip 'DASH-D1-009 · F40'; the chip opened '/board?ticket=DASH-D1-009' listing F40 'Checklist 02-2026-10-19_other-computers-add-finding-manual-tests.md, step B1 failed: A step to fail on purpose. Saw: probe. Expected: nothing to check here; leave it failed and go to B2. Screenshot: none.'; the Issues page has no 'B1 failed' issue. Also checked: a failed A2 reads 'TO DASH-D1-070, NAMED IN ITS SECTION'.
      ```

---

## Known limits

- Accepted limit (DASH-D1-070 F3): On Windows, if OneDrive has moved your Pictures folder, the
  dashboard does not find your screenshots by itself; on a Mac, if you refuse the prompt to let it
  read the Desktop, Captures stays empty. In both cases set the watched folder on the Captures screen.
- Accepted limit (DASH-D1-009 F38): if a screenshot you attached to a finding is later also chosen as
  the issue's own screenshot, clearing it on Captures takes two Unassign clicks.
- Accepted limit (DASH-D1-009 F39): on Verify you can still pick a finding's screenshot by hand as the
  After picture (it is never suggested); a ticket closed while a checklist page is open answers with
  the refusal until you reload the page.
- Delete-to-trash on macOS and Windows is DASH-D1-071, not built.
- Each computer keeps its own tickets and memory: the dashboard on another computer shows that
  computer's brain, not this one's.

## Dev command appendix

| Command | What it does |
|---|---|
| `git -C ~/projects/<user>_mind checkout develop && git -C ~/projects/<user>_mind pull` | Puts <user>_mind on develop and fetches the newest brain code |
| `git clone ... ~/projects/<user>_dashboard` | Downloads the dashboard from its private GitHub repo |
| `~/projects/<user>_dashboard/bin/install` | Makes `<user>-dashboard` a command in your terminal |
| `<user>-dashboard` | Starts the dashboard and opens the browser linked; Ctrl-C stops it |

Nothing here spends money. B1 and B2 write one finding on DASH-D1-009 (removed at review).
