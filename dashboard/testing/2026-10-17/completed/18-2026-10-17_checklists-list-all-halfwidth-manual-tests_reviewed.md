# Checklists list: finished rounds stay visible, and rows fit at half width, manual tests (DASH-D1-056, DASH-D1-061)

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `18-2026-10-17_checklists-list-all-halfwidth-manual-tests_reviewed.md`. DASH-D1-056 and
DASH-D1-061 close only on your marks.

This covers two of your reports:
- **DASH-D1-056.** You finished round 1 and could not find it in the Checklists list. It was there,
  but only under the `ALL` tab, and the list opened on `PENDING`. The list now opens on `ALL`, so
  finished checklists show with a grey `DONE` badge after the pending ones; `PENDING` is one click.
- **DASH-D1-061.** In a half-width window the list's rows overlapped: names shrank to a letter or
  vanished and the yellow badges sat on top of each other. A row now gives its name room and puts its
  badges and Rounds buttons on the lines below.

**What this changes.** Your marks on this checklist, which the runner saves as always. Every step
only reads; nothing else is written.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Covers:** web/src/checklist/ChecklistList.tsx, web/src/screens/OverviewScreen.tsx, web/src/issues/IssuesScreen.tsx
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the Checklists list (P4). Do not mark this checklist in tab 2.
- The dashboard shows labels and badges in capitals. The Pass lines quote them as you see them.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote, so
there is nothing to pull.

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped as briefed): git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335; git merge-base --is-ancestor 3e00210 HEAD -> true, so f572335 is later than 3e00210.
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the new build.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser` (the
      old server is still up: stop it in its own terminal first), or an error. Paste the output.

      **Seen:**
      ```
      [agent] For you: the sandbox ran npm run build (built in 318ms) and its own server on port 4407 (health {"ok": true}); the restart of your own <user>-dashboard terminal is yours.
      ```
- [x] **P3. Tab 1: this checklist in the new pages.** Paste this into the address bar and press
      Enter (or press F5 if it is already there):
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/18-2026-10-17_checklists-list-all-halfwidth-manual-tests.md
      ```
      Pass: this checklist in the runner.
      Fail: an error line in place of the checklist. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: /checklists/<user>_dashboard/2026-10-17/18-2026-10-17_checklists-list-all-halfwidth-manual-tests.md held the runner: "0 OF 16 MARKED", STEPS "All · 16", P1 "The dashboard folder is on develop at the tested commit or later."
      ```
- [x] **P4. Tab 2: the Checklists list, full width.** Open a new tab, keep the window maximised,
      paste this and press Enter:
      ```
      http://127.0.0.1:4317/checklists
      ```
      Pass: the Checklists list.
      Fail: an error, or another page. Paste what you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: /checklists held the Checklists list (PROJECT select, tabs ALL 162 / PENDING 119, groups <user>_mind ... <user>_dashboard).
      ```

## A. Finished checklists show by default (DASH-D1-056)

- [x] **A1. The list opens on ALL.** Look at tab 2.
      Pass: the tabs read `ALL` first, then `PENDING`, each with a count, and `ALL` is the active one.
      The address ends `/checklists` with nothing after it.
      <!-- src: web/src/checklist/ChecklistList.tsx show = query "pending" ? "pending" : "all"; Tabs All then Pending -->
      Fail: `PENDING` is active, or `PENDING` comes first. Say which.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: URL http://127.0.0.1:4407/checklists (nothing after it); tabs in order "ALL 162" (aria-selected=true) then "PENDING 119".
      ```
- [x] **A2. Your finished rounds are there.** In tab 2 choose `<user>_dashboard` in the `PROJECT`
      select.
      Pass: under `<user>_dashboard`, the pending checklists first, then rows with a grey `DONE`
      badge, among them `dashboard-v1` (round 01) and `captures-delete-duplicate` (round 02), both
      dated 2026-10-17.
      <!-- src: web/src/checklist/ChecklistList.tsx groupChecklists (pending before done); server/routes/checklists.py completed_files (testing/<date>/completed/) -->
      Fail: no `DONE` rows, or round 01 or 02 missing. Paste the rows you see.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: PROJECT=<user>_dashboard: 23 rows, 18 PENDING first, then 5 DONE: rows 18-22 "2026-10-18 ROUND 01 captures-names-memory-filters ... REVIEWED DONE", "2026-10-17 ROUND 04 captures-filters-ui ... DONE", "2026-10-17 ROUND 03 navigation-sort-filter ... DONE", "2026-10-17 ROUND 02 captures-delete-duplicate DASH-D1-008 · DASH-D1-038 · DASH-D1-004 REVIEWED DONE", "2026-10-17 ROUND 01 dashboard-v1 ... REVIEWED DONE". Badge colour not judged.
      ```
- [x] **A3. A finished round opens.** Click the `dashboard-v1` row's name (not a `ROUNDS ·` button).
      Pass: checklist 01 in the runner, with your marks from round 1 (all 29 steps passed). Then press
      Back.
      Fail: an error line, or the checklist shows no marks. Paste what you see.
      > Expected, do not report: a finished checklist's marks come from the reviewed file you sent
      > back.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: clicking the dashboard-v1 row opened /checklists/<user>_dashboard/2026-10-17/01-2026-10-17_dashboard-v1-manual-tests.md: "29 OF 29 MARKED | 29 / 29 | DONE · READ ONLY ... + UNMARKED · 0 | + FAILED · 0 | + PASSED · 29". Back returned to /checklists?project=<user>_dashboard with ALL active.
      ```
- [x] **A4. PENDING still hides them.** Click the `PENDING` tab.
      Pass: the address ends `/checklists?project=<user>_dashboard&show=pending`, and no row carries
      `DONE`.
      Fail: `DONE` rows remain. Paste one.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: after clicking PENDING the URL is http://127.0.0.1:4407/checklists?project=<user>_dashboard&show=pending, PENDING 18 selected, rows carrying a DONE badge: 0 (was 5 under ALL).
      ```
- [x] **A5. ALL removes the key.** Click the `ALL` tab.
      Pass: the address ends `/checklists?project=<user>_dashboard`, and the `DONE` rows are back.
      Fail: `show=` stays in the address, or no `DONE` rows. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: after clicking ALL the URL is http://127.0.0.1:4407/checklists?project=<user>_dashboard (no show=), ALL 23 selected, DONE rows: 5.
      ```
- [x] **A6. An older link with show=all still works.** Paste this into tab 2's address bar and
      press Enter:
      ```
      http://127.0.0.1:4317/checklists?show=all
      ```
      Pass: `ALL` is active and `DONE` rows are listed.
      Fail: `PENDING` is active. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: goto /checklists?show=all -> tabs "ALL 162" selected, "PENDING 119"; DONE rows listed: 43.
      ```

## B. Rows fit at half width (DASH-D1-061)

- [x] **B1. Make tab 2's window half the screen.** Drag tab 2 out into its own window if it is not
      already, then press Super+Left (the Windows key and the left arrow) so that window takes the
      left half of the screen. In it, choose `All projects` in `PROJECT`.
      Pass: the window fills the left half of the screen and the list shows every project.
      Fail: it does not snap. Resize it by hand to about half the screen's width instead and say so.

      **Seen:**
      ```
      [agent] For you: the window snap is your desktop. The agent stood in for it with a 960 px wide viewport (half of 1920) for B2 and B3; All projects listed 10 groups there.
      ```
- [x] **B2. Nothing overlaps; every name is readable.** Scroll through the whole list in tab 2.
      Pass: on every row the checklist's name is readable (cut with `…` only if it is long), no badge
      sits on top of another badge or a button, and when a row has several badges or `ROUNDS ·`
      buttons they move to their own lines under the name.
      <!-- src: web/src/checklist/ChecklistList.tsx ChecklistRow (name keeps at least 180 px; badges and Rounds buttons wrap) -->
      Fail: any overlap, or a name shrunk to one letter. Take a screenshot and name the row in this
      step's Evidence box.
      > Expected, do not report: a row with many badges can take three lines at half width (name,
      > badges, Rounds buttons). Fewer rows fit on the screen; nothing overlaps.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407, All projects: measured every one of 162 rows (date, round, name, each badge, each ROUNDS button): 0 overlapping boxes; narrowest name box 209 px (prd-trd-rewrite); 94 rows wrapped to two or more lines, 68 on one. Screenshot .work/DASH-D1-068/evidence/18-2026-10-17_checklists-list-all-halfwidth-manual-tests/B2.png. Readability by eye is still yours.
      ```
- [x] **B3. A finished row at half width.** Choose `<user>_dashboard` in `PROJECT` and look at
      the `dashboard-v1` row.
      Pass: its name, `ROUND 01`, the date and the grey `DONE` badge, none overlapping.
      Fail: an overlap on that row. Take a screenshot.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 960x1050, sandbox port 4407, PROJECT=<user>_dashboard: dashboard-v1 row reads "2026-10-17 ROUND 01 dashboard-v1 DASH-D1-004 ... REVIEWED DONE ROUNDS · DASH-D1-004 ROUNDS · DASH-D1-005 ROUNDS · DASH-D1-006", row height 94 px, 0 overlaps on all 23 rows. Screenshot evidence/18-2026-10-17_checklists-list-all-halfwidth-manual-tests/B3.png.
      ```
- [x] **B4. Full width is as before.** Maximise tab 2's window again.
      Pass: each row on one line where it fits, the badges at the right end of the row, and no
      overlap.
      Fail: an overlap at full width. Take a screenshot.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: All projects 156 of 162 rows on one line (<user>_dashboard: 19 of 23; the rest carry several ROUNDS buttons), 0 overlaps; first row's badges end 14 px from the row's right edge. "As before" by eye is yours.
      ```

## C. The Overview's link

- [x] **C1. The Overview's Checklists link opens on ALL.** In tab 2 click `Overview` in the side
      menu, then the `CHECKLISTS →` link on the Overview.
      Pass: the Checklists list with `ALL` active.
      <!-- src: web/src/screens/OverviewScreen.tsx Checklists link (no show key) -->
      Fail: `PENDING` is active. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: the Overview has one CHECKLISTS → link per project card (20, href /checklists?project=<name>, none with show=); clicking app_test2's opened /checklists?project=app_test2 with "ALL 27" selected.
      ```
- [x] **C2. The Issues page's CHECKLIST tab opens the pending ones.** Click `Issues` in the side
      menu and note the number on its `CHECKLIST` tab, then click that tab.
      Pass: the Checklists list opens with `PENDING` active, the address ends
      `/checklists?show=pending`, and the `PENDING` count is the number the tab showed.
      <!-- src: web/src/issues/IssuesScreen.tsx Checklist tab link "/checklists?show=pending" (+ "&project=" with one project chosen) -->
      Fail: `ALL` is active, or the counts differ. Paste both numbers.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4407: Issues page tab read "CHECKLIST 119"; clicking it opened http://127.0.0.1:4407/checklists?show=pending with "PENDING 119" selected (ALL 162).
      ```

---

## Known limits

- At half width a busy row takes up to three lines, so about 7 rows fit on the screen instead of 10
  (DASH-D1-056 F2).
- At full width the badges sit about 10 px further left than before, to leave a gap before the
  Rounds buttons (DASH-D1-056 F3).
- On the Issues page with two or more projects chosen, the CHECKLIST tab's count covers those
  projects, but its link opens the Checklists list's Pending view for every project, because the
  list filters by one project at a time (DASH-D1-056 F5).

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | Shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | Builds the web app if its code changed, starts the dashboard on 127.0.0.1:4317, opens the browser |

No step spends money or pushes anything.
