# Small bugs: the Issues toolbar, checklist paths, Project chip case, manual tests (DASH-D1-043, DASH-D1-044, DASH-D1-045)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `12-2026-10-17_small-bugs-manual-tests_reviewed.md`. Tickets DASH-D1-043, DASH-D1-044 and
DASH-D1-045 close on your marks.

This checklist covers three small fixes:
- **DASH-D1-043:** the Issues sort and filter toolbar took about 340 pixels of height. Its chip
  groups now fold behind a `FILTERS` button, and the chips you set stay in sight as removable tags.
- **DASH-D1-045:** Project chips read `SIMPLEX_MIND` in capitals. They now keep the project's own
  case on every screen with Project chips: Issues, Verify, Captures, Rounds, Sessions and the
  Overview, Notes, and Docs & notes.
- **DASH-D1-044:** a checklist's path in the runner and after Send back could differ from the
  Checklists list's. It shows only on a project whose `testing/` folder is reached through a
  symlink. Section C checks whether you have one; on 2026-10-17 you had none, so its test is
  skipped.

**What this changes:** nothing. Every step only reads and clicks chips. The only writes are your
marks on this checklist, which the runner saves as it always does.

**Verified against:** 2302e49bf6fa1da92937379082ff7b1b46514dd2
**Covers:** web/src/issues/IssuesScreen.tsx, web/src/screens/filters.tsx, server/routes/checklists.py, server/routes/checklist_write.py, web/src/issues/model.ts, web/src/verify/model.ts, web/src/captures/model.ts, web/src/rounds/model.ts, web/src/sessions/model.ts, web/src/notes/model.ts, web/src/docs/model.ts
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against 2302e49 (since 33030f9 only CLAUDE.md.ref and Needs review's Scope chips changed, none of this file's code); earlier against 33030f9. DASH-D1-045 now also covers the Notes page (merged with
the fix, ec8daaf) and the Docs & notes page (33030f9): B6 and the new B7 check them, and the Docs
line is gone from Known limits.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them; the point of section B is the few that are not in capitals.

## Prerequisites

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/simplex/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `2302e49` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [ ] **P2. The dashboard is restarted, so its server and pages are the same version.** In the
      terminal where `simplex-dashboard` runs, press Ctrl-C, then start it again:
      ```
      simplex-dashboard
      ```
      Pass: possibly `simplex-dashboard: building the web app` first, then
      `simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/simplex-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `simplex-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.
      > If you have just finished checklist 11, its H4 already restarted the dashboard on this
      > build. Restart it again anyway: it costs a few seconds.

---

## A. The Issues toolbar (DASH-D1-043, tab 2)

These steps set the window's width with Chrome's device toolbar. In tab 2, press F12 to open
DevTools, then Ctrl+Shift+M. In the bar above the page, choose `Responsive` and type the width and
height. The first time you paste into the DevTools Console, Chrome asks you to type
`allow pasting` first.

- [ ] **A1. At 1440 pixels wide, the toolbar is one row.** Click `Issues` in the SideNav. Set the
      device toolbar to 1440 × 1000. Then, in the DevTools `Console` tab, run:
      ```
      Math.round(document.querySelector('[data-testid="issues-toolbar"]').getBoundingClientRect().height)
      ```
      Pass:
      - Under the tabs, one row holds the `SORT` select, its direction button (`NEWEST FIRST`),
        a `FILTERS` button and the count `<n> OF <n> ISSUES`.
      - No chip groups are shown.
      - The Console prints a number under 100 (84 in the implementer's Chrome).
      <!-- src: web/src/issues/IssuesScreen.tsx issues-toolbar (SortControls, the Filters button "Filters" + (set ? " · " + set : ""), ChosenTags only while closed and set, list.length + " of " + all.length + " issues", FilterRow only while filtering); useState filtering false -->
      Fail: the `STATUS`, `SEVERITY` and `PROJECT` chip groups show without a click (the old
      toolbar, about 340), or a number of 100 or more. Paste the number.
      > Expected, do not report: a line under the toolbar saying spend cannot be read adds a second
      > row. It shows only while the brain refuses the spend figures.
- [ ] **A2. FILTERS opens and closes the chip groups.** Click `FILTERS`.
      Pass:
      - A row of groups opens under the toolbar: `STATUS`, `SEVERITY`, `AREA`, `PROJECT`,
        `HAS SCREENSHOT`, `CIRCLING`.
      - Click `FILTERS` again: the groups close, and the toolbar is one row again.
      <!-- src: web/src/issues/IssuesScreen.tsx (onClick setFiltering toggle, aria-expanded, title "Hide the filters" / "Filter the issues"); web/src/issues/model.ts issueFilters (Status, Severity, Area, Project, Has screenshot, Circling) -->
      Fail: the groups do not open, or do not close. Say which.
      > Expected, do not report: `AREA` may hold no chips. Its chips are the areas your issues
      > name, and issues written outside the dashboard have none.
- [ ] **A3. Set chips show as removable tags while the groups are closed.** Click `FILTERS`. In
      `STATUS` click `+ IN PROGRESS`, in `PROJECT` click `+ simplex_mind`, then click `FILTERS` to
      close the groups.
      Pass:
      - The button reads `FILTERS · 2`.
      - Beside it, two tags with an `×` each: `Status: In progress` and `Project: simplex_mind`.
      - The address holds `status=in_progress` and `project=simplex_mind`.
      - Every row in the list has an `IN PROGRESS` badge and a `SIMP-` id (on 2026-10-17, one row:
        `SIMP-D1-074`).
      <!-- src: web/src/screens/filters.tsx ChosenTags (Tag per chosen value, v.label + ": " + label, removeLabel "Remove " + chipName), chosenCount; web/src/issues/IssuesScreen.tsx Filters button text; issues/model.ts STATUS_LABEL in_progress "In progress" -->
      Fail: no tags beside the button, or a count other than 2. Paste the toolbar.
      > Known limit, do not report: the tags write the group's name in mixed case (`Status:`), while
      > the open groups write it in capitals (`STATUS`). Recorded on DASH-D1-043 as F1, for the
      > slice 3 branch review.
- [ ] **A4. Removing a tag removes the filter.** Click the `×` of `Status: In progress`.
      Pass:
      - The tag is gone, and the button reads `FILTERS · 1`.
      - The address no longer holds `status=`, and still holds `project=simplex_mind`.
      - The list now holds every simplex_mind issue, whatever its status.
      <!-- src: web/src/screens/filters.tsx ChosenTags onRemove flipChip (toggledValue, setQuery) -->
      Fail: the tag stays, or the list does not change. Paste the address.
- [ ] **A5. Reload keeps the filter; the groups start closed.** Press F5.
      Pass:
      - After the reload, the `Project: simplex_mind` tag is still beside `FILTERS · 1`, and the list
        is the same.
      - Click `FILTERS`: in the open `PROJECT` group, `simplex_mind` is a filled tag. While the groups
        are open, no tags are shown beside the button, so none is shown twice.
      - Click `FILTERS` to close the groups again.
      <!-- src: web/src/issues/IssuesScreen.tsx ({!filtering && set > 0 && ChosenTags}); web/src/screens/filters.tsx FilterRow (a chosen value is a Tag); the chips write the URL with replaceState -->
      Fail: the filter is lost on reload, or the same tag shows twice. Paste the address.
      > Expected, do not report: the groups are closed after the reload even if they were open.
      > Whether they are open is kept in the page, not in the address. Only the chips you set are in
      > the address (DASH-D1-043 F4, a limit).
- [ ] **A6. At 1100 pixels wide, with two chips set, the toolbar is at most two rows.** Set the
      device toolbar to 1100 × 900. Open `FILTERS`, click `+ IN PROGRESS` again, and close
      `FILTERS`. Run the Console line from A1 again.
      Pass:
      - The sort select, the direction button, `FILTERS · 2` with its two tags, and the count take one
        or two rows.
      - The Console prints a number under 140 (127 in the implementer's Chrome with four chips set).
      - Then clear both tags with their `×`, and press Ctrl+Shift+M to leave the device toolbar.
      <!-- src: web/src/issues/IssuesScreen.tsx (tags box flex "1 1 280px": under 280 px left they move to a second row) -->
      Fail: three rows or more, or a number of 140 or more. Paste the number.

## B. Project chips keep the project's own case (DASH-D1-045, tab 2)

Before this fix, every Project chip read in capitals: `+ SIMPLEX_MIND`, `+ APP_TEST2`. Now the
project names read as they are registered (all of yours are lowercase), while the group labels and
every other chip stay in capitals.

- [ ] **B1. Issues.** Click `Issues` and then `FILTERS`.
      Pass: the `PROJECT` group reads `+ simplex_mind`, `+ app_test2` and your other projects in
      lowercase. The label `PROJECT` and the `STATUS` chips (`+ OPEN`, `+ IN PROGRESS`) are in
      capitals. Close `FILTERS`.
      <!-- src: web/src/issues/model.ts issueFilters (Project: projectValues(names)); web/src/screens/filters.tsx projectValues (ownCase: true), FilterRow shown (ownCase -> keepOwnCase) -->
      Fail: `+ SIMPLEX_MIND` in capitals. Paste the group.
- [ ] **B2. Verify.** Click `Verify` in the SideNav. In the `FIXED · WAITING FOR YOU` head, click
      the filter button (the funnel icon beside the sort). Then do the same in the
      `FAILED STEPS TO RE-RUN` head.
      Pass: in both, the `PROJECT` chips read in lowercase (`+ simplex_mind`). In the first, the
      `SEVERITY` chips (`+ BLOCKER`, `+ MAJOR`) are in capitals.
      <!-- src: web/src/verify/model.ts queueFilters (Project: projectValues, Severity), stepFilters (steps.project: projectValues); web/src/verify/VerifyScreen.tsx QueueHead (filter button opens FilterRow) -->
      Fail: a project chip in capitals. Paste it.
- [ ] **B3. Captures.** Click `Captures`, then the `FILTERS` button in its banner.
      Pass: the `PROJECT` group's chips read in lowercase (`+ simplex_mind · <n>`). The `SOURCE` and
      `TICKET STATUS` chips are in capitals.
      <!-- src: web/src/captures/model.ts captureFilters (project: projectValues(names), via "Source", status "Ticket status") -->
      Fail: a project chip in capitals. Paste it.
      > Expected, do not report: right after a load the `PROJECT` group may show a waiting line in
      > place of its chips. It waits for the issues list.
- [ ] **B4. Rounds.** Click `Rounds` in the SideNav.
      Pass: in the left column, under `TICKETS · <n>` and its sort, the `PROJECT` chips read in
      lowercase. Click a ticket: above its round cards, the `PROJECT` chips read in lowercase too, and
      the `RESULT` chips (`+ HAS FAILURES`, `+ ALL PASSED`) are in capitals.
      <!-- src: web/src/rounds/model.ts pickerFilters (picker.project: projectValues), roundFilters (repo: projectValues; result "Has failures", "All passed") -->
      Fail: a project chip in capitals. Paste it.
- [ ] **B5. Sessions, and the Overview's recent sessions.** Click `Sessions`. Then click `Overview`
      and look at the `RECENT SESSIONS` card.
      Pass:
      - On Sessions, the `PROJECT` row's chips read in lowercase (`+ simplex_dashboard · <n>`).
      - `+ NO PROJECT · <n>` stays in capitals, like the `STATUS` chips.
      - In `RECENT SESSIONS`, its `PROJECT` chips read in lowercase too.
      <!-- src: web/src/sessions/model.ts projectFilter (ownCase: p.name !== null; "No project" not own case); web/src/sessions/RecentSessions.tsx (projectFilter(known, query, "rs.project")) -->
      Fail: a project chip in capitals, or `no project` in lowercase. Paste the row.
      > Expected, do not report: `NO PROJECT` is not a project's name, so it follows the capitals
      > (DASH-D1-045 report F5).
- [ ] **B6. Notes.** Click `Notes` in the SideNav.
      Pass: the `PROJECT` group starts with a filled `All` tag (lit while no project is chosen), then
      your projects in lowercase (`+ simplex_mind`). The `PINNED` and `PROMOTED` chips
      (`+ PINNED`, `+ TO ISSUE`) are in capitals.
      <!-- src: web/src/notes/model.ts projectFilter (projectValues(projects), all: "All"), PINNED_FILTER, PROMOTED_FILTER -->
      Fail: a project chip in capitals. Paste it.
- [ ] **B7. Docs & notes.** Click `Docs & notes` in the SideNav.
      Pass: the `PROJECT` chips read in lowercase (`+ simplex_mind`, `+ app_test2`). The `GROUP`
      chips (`+ SPECS`, `+ RECORDS`) and the `ATTACHED` chips (`+ TO AN ISSUE`, `+ NOT ATTACHED`)
      are in capitals.
      <!-- src: web/src/docs/model.ts docFilters (Project: projectValues(names); Group DOC_GROUPS headings; Attached "To an issue", "Not attached") -->
      Fail: `+ SIMPLEX_MIND` in capitals (the page before 33030f9). Paste the chips.
      > Expected, do not report: the `ATTACHED` group can read `Waiting for the issues` for a moment
      > after a load.

## C. A checklist's path through a symlinked folder (DASH-D1-044, terminal)

The fix makes the runner and Send back give a checklist's path in the same form as the Checklists
list: relative to the project folder as you registered it. The two could only differ when a
project's `testing/` folder really lies outside the project's own folder, through a symlink
(DASH-D1-044 F1: a project registered through a symlink alone never made them differ). This step
checks whether you have such a project.

- [ ] **C1. No project or testing folder is reached through a symlink, so the path test is
      skipped.** In any terminal:
      ```
      ~/projects/simplex_mind/venv/bin/python -c "import os, yaml; y = yaml.safe_load(open(os.path.expanduser('~/projects/simplex_mind/projects.yaml'))); rows = [('simplex_mind', '~/projects/simplex_mind', None)] + [(n, c['path'], c.get('testing_dir')) for n, c in y['projects'].items()]; home = lambda p: os.path.abspath(os.path.expanduser(p)); link = [n for n, p, t in rows if os.path.realpath(home(p)) != home(p)]; tests = [(n, os.path.join(home(p), t or 'testing'), home(p)) for n, p, t in rows]; out = [n for n, d, r in tests if os.path.isdir(d) and not (os.path.realpath(d) + '/').startswith(os.path.realpath(r) + '/')]; print('projects registered through a symlink:', len(link), link); print('testing folders outside their project:', len(out), out)"
      ```
      Pass: `projects registered through a symlink: 0 []` and
      `testing folders outside their project: 0 []`, as on 2026-10-17. There is then nothing on
      this machine for the fix to change, and DASH-D1-044 rests on its automated test (a project
      and a testing folder reached through symlinks, the list, the file route and Send back all
      giving the same `testing/…` path).
      <!-- src: server/routes/checklists.py as_registered, get_checklist path_rel; server/routes/checklist_write.py (path_rel of the 200 and both 409s); server/tests/test_checklist_write.py (project-link, project-and-testing-link) -->
      Fail: a count above 0. Paste both lines. Then a check on that project is worth writing, and the
      ticket is not closed on this skip.

---

## Known limits

Recorded on the tickets and carried to the slice 3 branch review:
- **DASH-D1-043 F1 (Minor):** the tags beside `FILTERS` write the group's name in mixed case
  (`Status: In progress`), while the open groups write it in capitals (A3).
- **DASH-D1-044 F1:** the Board and Rounds take a ticket's checklist path from another route
  (`server/routes/tickets.py`), which still computes it the old way. Through a symlinked testing
  folder, the path they show would be the full real path. The links still open the right checklist.
  Nothing on this machine shows it (C1).

Not covered here:
- **DASH-D1-044 itself** is not exercised by hand on this machine (C1).
- Whether the filter groups are open is not kept in the address (A5): a reload or Back closes them.
- With many chips set at 1100 pixels, the tags can take more than two rows. The design promises one
  row with none set at 1440, and two at 1100 for a few chips.
- Widths other than 1440 and 1100, and other browsers than Chrome.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `simplex-dashboard` | Starts the dashboard server and opens the browser (P2). It may build the web app first. |
| `Math.round(document.querySelector(…).getBoundingClientRect().height)` | In the DevTools Console: the Issues toolbar's height in pixels (A1, A6). Reads only. |
| `~/projects/simplex_mind/venv/bin/python -c "import os, yaml; …"` | Lists projects and testing folders reached through a symlink, from `projects.yaml` (C1). Reads only. |

Nothing here writes anything except your marks. No step spends money.
