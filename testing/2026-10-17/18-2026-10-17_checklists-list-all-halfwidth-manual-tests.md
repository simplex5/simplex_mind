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
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the Checklists list (P4). Do not mark this checklist in tab 2.
- The dashboard shows labels and badges in capitals. The Pass lines quote them as you see them.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote, so
there is nothing to pull.

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/simplex/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [ ] **P2. The dashboard is restarted, so its server and pages are the new build.** In the
      terminal where `simplex-dashboard` runs, press Ctrl-C, then start it again:
      ```
      simplex-dashboard
      ```
      Pass: possibly `simplex-dashboard: building the web app` first, then
      `simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard.
      <!-- src: bin/simplex-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `simplex-dashboard: already running on http://127.0.0.1:4317, opening the browser` (the
      old server is still up: stop it in its own terminal first), or an error. Paste the output.
- [ ] **P3. Tab 1: this checklist in the new pages.** Paste this into the address bar and press
      Enter (or press F5 if it is already there):
      ```
      http://127.0.0.1:4317/checklists/simplex_dashboard/2026-10-17/18-2026-10-17_checklists-list-all-halfwidth-manual-tests.md
      ```
      Pass: this checklist in the runner.
      Fail: an error line in place of the checklist. Paste it.
- [ ] **P4. Tab 2: the Checklists list, full width.** Open a new tab, keep the window maximised,
      paste this and press Enter:
      ```
      http://127.0.0.1:4317/checklists
      ```
      Pass: the Checklists list.
      Fail: an error, or another page. Paste what you see.

## A. Finished checklists show by default (DASH-D1-056)

- [ ] **A1. The list opens on ALL.** Look at tab 2.
      Pass: the tabs read `ALL` first, then `PENDING`, each with a count, and `ALL` is the active one.
      The address ends `/checklists` with nothing after it.
      <!-- src: web/src/checklist/ChecklistList.tsx show = query "pending" ? "pending" : "all"; Tabs All then Pending -->
      Fail: `PENDING` is active, or `PENDING` comes first. Say which.
- [ ] **A2. Your finished rounds are there.** In tab 2 choose `simplex_dashboard` in the `PROJECT`
      select.
      Pass: under `simplex_dashboard`, the pending checklists first, then rows with a grey `DONE`
      badge, among them `dashboard-v1` (round 01) and `captures-delete-duplicate` (round 02), both
      dated 2026-10-17.
      <!-- src: web/src/checklist/ChecklistList.tsx groupChecklists (pending before done); server/routes/checklists.py completed_files (testing/<date>/completed/) -->
      Fail: no `DONE` rows, or round 01 or 02 missing. Paste the rows you see.
- [ ] **A3. A finished round opens.** Click the `dashboard-v1` row's name (not a `ROUNDS ·` button).
      Pass: checklist 01 in the runner, with your marks from round 1 (all 29 steps passed). Then press
      Back.
      Fail: an error line, or the checklist shows no marks. Paste what you see.
      > Expected, do not report: a finished checklist's marks come from the reviewed file you sent
      > back.
- [ ] **A4. PENDING still hides them.** Click the `PENDING` tab.
      Pass: the address ends `/checklists?project=simplex_dashboard&show=pending`, and no row carries
      `DONE`.
      Fail: `DONE` rows remain. Paste one.
- [ ] **A5. ALL removes the key.** Click the `ALL` tab.
      Pass: the address ends `/checklists?project=simplex_dashboard`, and the `DONE` rows are back.
      Fail: `show=` stays in the address, or no `DONE` rows. Paste the address.
- [ ] **A6. An older link with show=all still works.** Paste this into tab 2's address bar and
      press Enter:
      ```
      http://127.0.0.1:4317/checklists?show=all
      ```
      Pass: `ALL` is active and `DONE` rows are listed.
      Fail: `PENDING` is active. Paste the address.

## B. Rows fit at half width (DASH-D1-061)

- [ ] **B1. Make tab 2's window half the screen.** Drag tab 2 out into its own window if it is not
      already, then press Super+Left (the Windows key and the left arrow) so that window takes the
      left half of the screen. In it, choose `All projects` in `PROJECT`.
      Pass: the window fills the left half of the screen and the list shows every project.
      Fail: it does not snap. Resize it by hand to about half the screen's width instead and say so.
- [ ] **B2. Nothing overlaps; every name is readable.** Scroll through the whole list in tab 2.
      Pass: on every row the checklist's name is readable (cut with `…` only if it is long), no badge
      sits on top of another badge or a button, and when a row has several badges or `ROUNDS ·`
      buttons they move to their own lines under the name.
      <!-- src: web/src/checklist/ChecklistList.tsx ChecklistRow (name keeps at least 180 px; badges and Rounds buttons wrap) -->
      Fail: any overlap, or a name shrunk to one letter. Take a screenshot and name the row in this
      step's Evidence box.
      > Expected, do not report: a row with many badges can take three lines at half width (name,
      > badges, Rounds buttons). Fewer rows fit on the screen; nothing overlaps.
- [ ] **B3. A finished row at half width.** Choose `simplex_dashboard` in `PROJECT` and look at
      the `dashboard-v1` row.
      Pass: its name, `ROUND 01`, the date and the grey `DONE` badge, none overlapping.
      Fail: an overlap on that row. Take a screenshot.
- [ ] **B4. Full width is as before.** Maximise tab 2's window again.
      Pass: each row on one line where it fits, the badges at the right end of the row, and no
      overlap.
      Fail: an overlap at full width. Take a screenshot.

## C. The Overview's link

- [ ] **C1. The Overview's Checklists link opens on ALL.** In tab 2 click `Overview` in the side
      menu, then the `CHECKLISTS →` link on the Overview.
      Pass: the Checklists list with `ALL` active.
      <!-- src: web/src/screens/OverviewScreen.tsx Checklists link (no show key) -->
      Fail: `PENDING` is active. Paste the address.
- [ ] **C2. The Issues page's CHECKLIST tab opens the pending ones.** Click `Issues` in the side
      menu and note the number on its `CHECKLIST` tab, then click that tab.
      Pass: the Checklists list opens with `PENDING` active, the address ends
      `/checklists?show=pending`, and the `PENDING` count is the number the tab showed.
      <!-- src: web/src/issues/IssuesScreen.tsx Checklist tab link "/checklists?show=pending" (+ "&project=" with one project chosen) -->
      Fail: `ALL` is active, or the counts differ. Paste both numbers.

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
| `simplex-dashboard` | Builds the web app if its code changed, starts the dashboard on 127.0.0.1:4317, opens the browser |

No step spends money or pushes anything.
