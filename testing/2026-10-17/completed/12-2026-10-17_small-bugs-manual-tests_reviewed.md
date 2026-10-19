# Small bugs: the Issues toolbar, checklist paths, Project chip case, the Captures label, manual tests (DASH-D1-043, DASH-D1-044, DASH-D1-045, DASH-D1-047)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `12-2026-10-17_small-bugs-manual-tests_reviewed.md`. Tickets DASH-D1-043, DASH-D1-044,
DASH-D1-045 and DASH-D1-047 close on your marks.

This checklist covers four small fixes:
- **DASH-D1-043:** the Issues sort and filter toolbar took about 340 pixels of height. Its chip
  groups now fold behind a `FILTERS` button, and the chips you set stay in sight as removable tags,
  each with its group's name in capitals, as the open groups write it.
- **DASH-D1-045:** Project chips read `SIMPLEX_MIND` in capitals. They now keep the project's own
  case on every screen with Project chips: Issues, Verify, Captures, Rounds, Sessions and the
  Overview, Notes, and Docs & notes.
- **DASH-D1-044:** a checklist's path in the runner and after Send back could differ from the
  Checklists list's. It shows only on a project whose `testing/` folder is reached through a
  symlink. The Board and Rounds now give a ticket's checklist path the same way. Section C checks
  whether you have such a project; on 2026-10-17 you had none, so its test is skipped.
- **DASH-D1-047:** a capture card's issue select cut a long issue label after 56 characters by
  UTF-16 units, so an emoji at the cut could show as half a character. It now cuts on whole
  characters. Section D checks whether any of your issues has an emoji in its title; on
  2026-10-17 none had, so its test is skipped.

**What this changes:** nothing. Every step only reads and clicks chips. The only writes are your
marks on this checklist, which the runner saves as it always does.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against db7a099 after 492188f, which changes nothing these steps read. A5's note now names DASH-D1-043 report F4, the implementer report's limit; the ticket's own findings stop at F1. P1 asks for db7a099.
**Covers:** web/src/issues/IssuesScreen.tsx, web/src/screens/filters.tsx, server/routes/checklists.py, server/routes/checklist_write.py, server/routes/tickets.py, web/src/issues/model.ts, web/src/verify/model.ts, web/src/captures/model.ts, web/src/rounds/model.ts, web/src/sessions/model.ts, web/src/notes/model.ts, web/src/docs/model.ts
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). The removable
tags now write the group's name in capitals (DASH-D1-043 F1): A3 to A5 quote `STATUS:` and
`PROJECT:`, and the known limit is gone. The Board and Rounds now take a ticket's checklist path
from the folder as registered (DASH-D1-044 F1): C1 names it, and the known limit is gone. The new
section D covers DASH-D1-047 (a skip, with the reason), and this file is recorded on that ticket.
C1's title now fits on its box line, so the runner shows it as a title. Earlier: re-stamped against 2302e49 (since 33030f9 only CLAUDE.md.ref and Needs review's Scope chips changed, none of this file's code); earlier against 33030f9. DASH-D1-045 now also covers the Notes page (merged with
the fix, ec8daaf) and the Docs & notes page (33030f9): B6 and the new B7 check them, and the Docs
line is gone from Known limits.

**Tabs.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them; the point of section B is the few that are not in capitals.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped by design): branch develop, `git log -1 --format=%h` -> f572335, later than 3e00210 (3e00210 2026-10-17 23:37, f572335 2026-10-18 13:37, on the same develop line).
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/<user>-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.
      > If you have just finished checklist 11, its H4 already restarted the dashboard on this
      > build. Restart it again anyway: it costs a few seconds.

      **Seen:**
      ```
      [agent] For you: the sandbox started its server with `python -m server --port 4405`, not bin/<user>-dashboard, so the launcher's `running on ...` line was not seen. web/dist was not older than any web/src file.
      ```

---

## A. The Issues toolbar (DASH-D1-043, tab 2)

These steps set the window's width with Chrome's device toolbar. In tab 2, press F12 to open
DevTools, then Ctrl+Shift+M. In the bar above the page, choose `Responsive` and type the width and
height. The first time you paste into the DevTools Console, Chrome asks you to type
`allow pasting` first.

- [x] **A1. At 1440 pixels wide, the toolbar is one row.** Click `Issues` in the SideNav. Set the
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

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x1000 viewport, sandbox port 4405, /review/issues: toolbar text `SORT | Date reported ... | NEWEST FIRST | FILTERS | 179 OF 179 ISSUES · BUGS YOU REPORTED` (the count's ` · BUGS YOU REPORTED` suffix came with cd5124f); every control's top within 231-236 px, so one row; no STATUS group shown; `Math.round(...issues-toolbar...getBoundingClientRect().height)` -> 84. Screenshot .work/DASH-D1-068/evidence/12-2026-10-17_small-bugs-manual-tests/A1.png
      ```
- [ ] **A2. FILTERS opens and closes the chip groups.** Click `FILTERS`.
      Pass:
      - A row of groups opens under the toolbar: `STATUS`, `SEVERITY`, `AREA`, `PROJECT`,
        `HAS SCREENSHOT`, `CIRCLING`.
      - Click `FILTERS` again: the groups close, and the toolbar is one row again.
      <!-- src: web/src/issues/IssuesScreen.tsx (onClick setFiltering toggle, aria-expanded, title "Hide the filters" / "Filter the issues"); web/src/issues/model.ts issueFilters (Status, Severity, Area, Project, Has screenshot, Circling) -->
      Fail: the groups do not open, or do not close. Say which.
      > Expected, do not report: `AREA` may hold no chips. Its chips are the areas your issues
      > name, and issues written outside the dashboard have none.

      **Seen:**
      ```
      [agent] FAIL (CHECKLIST STALE): the open row has seven groups, not the six the step lists. It holds STATUS, SEVERITY, AREA, PROJECT, ORIGIN (`+ REPORTED BY YOU`, `+ NO ORIGIN RECORDED`), HAS SCREENSHOT and CIRCLING. ORIGIN came with cd5124f (2026-10-18, DASH-D1-009), after the checklist's db7a099 stamp. The behaviour matched: FILTERS opens the groups (aria-expanded true, toolbar 259 px) and FILTERS again closes them (aria-expanded false, 84 px, one row).
      ```
- [x] **A3. Set chips show as removable tags while the groups are closed.** Click `FILTERS`. In
      `STATUS` click `+ IN PROGRESS`, in `PROJECT` click `+ <user>_mind`, then click `FILTERS` to
      close the groups.
      Pass:
      - The button reads `FILTERS · 2`.
      - Beside it, two tags with an `×` each: `STATUS: In progress` and `PROJECT: <user>_mind`.
        The group's name is in capitals, as in the open groups; the value keeps its own case.
      - The address holds `status=in_progress` and `project=<user>_mind`.
      - Every row in the list has an `IN PROGRESS` badge and a `SIMP-` id (on 2026-10-17, one row:
        `SIMP-D1-074`).
      <!-- src: web/src/screens/filters.tsx ChosenTags (Tag per chosen value, the group's v.label + ": " in a span data-tag-group with textTransform uppercase, then the value, keepOwnCase for a project; removeLabel "Remove " + chipName), chosenCount; web/src/issues/IssuesScreen.tsx Filters button text; issues/model.ts STATUS_LABEL in_progress "In progress" -->
      Fail: no tags beside the button, a count other than 2, or a tag reading `Status: In progress`
      with the group's name in mixed case (the page before the slice 3 branch fix). Paste the
      toolbar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x1000, sandbox port 4405: + IN PROGRESS, + <user>_mind, FILTERS closed -> button `FILTERS · 2`; tags rendered `STATUS: In progress ×` and `PROJECT: <user>_mind ×` (group span text-transform uppercase, value own case); URL ?status=in_progress&project=<user>_mind; list `1 OF 179 ISSUES`, the one row `SIMP-D1-074 MAJOR IN PROGRESS Pixel 6 Pro stuck at Android Recovery...`. Screenshot A3.png.
      ```
- [x] **A4. Removing a tag removes the filter.** Click the `×` of `STATUS: In progress`.
      Pass:
      - The tag is gone, and the button reads `FILTERS · 1`.
      - The address no longer holds `status=`, and still holds `project=<user>_mind`.
      - The list now holds every <user>_mind issue, whatever its status.
      <!-- src: web/src/screens/filters.tsx ChosenTags onRemove flipChip (toggledValue, setQuery) -->
      Fail: the tag stays, or the list does not change. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x1000, sandbox port 4405: x on `STATUS: In progress` -> button `FILTERS · 1`; URL ?project=<user>_mind (no status=); list `23 OF 179 ISSUES` with mixed statuses (IN PROGRESS, DONE, WON'T FIX, ...).
      ```
- [x] **A5. Reload keeps the filter; the groups start closed.** Press F5.
      Pass:
      - After the reload, the `PROJECT: <user>_mind` tag is still beside `FILTERS · 1`, and the list
        is the same.
      - Click `FILTERS`: in the open `PROJECT` group, `<user>_mind` is a filled tag. While the groups
        are open, no tags are shown beside the button, so none is shown twice.
      - Click `FILTERS` to close the groups again.
      <!-- src: web/src/issues/IssuesScreen.tsx ({!filtering && set > 0 && ChosenTags}); web/src/screens/filters.tsx FilterRow (a chosen value is a Tag); the chips write the URL with replaceState -->
      Fail: the filter is lost on reload, or the same tag shows twice. Paste the address.
      > Expected, do not report: the groups are closed after the reload even if they were open.
      > Whether they are open is kept in the page, not in the address. Only the chips you set are in
      > the address (DASH-D1-043 report F4, a limit).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x1000, sandbox port 4405: after reload URL ?project=<user>_mind; toolbar `FILTERS · 1 | PROJECT: <user>_mind × | CLEAR ALL | 23 OF 179 ISSUES`; groups closed (aria-expanded false). FILTERS opened: 0 tags beside the button, and the PROJECT group holds <user>_mind as a tag with `Remove Project <user>_mind`. Closed again.
      ```
- [x] **A6. At 1100 pixels wide, with two chips set, the toolbar is at most two rows.** Set the
      device toolbar to 1100 × 900. Open `FILTERS`, click `+ IN PROGRESS` again, and close
      `FILTERS`. Run the Console line from A1 again.
      Pass:
      - The sort select, the direction button, `FILTERS · 2` with its two tags, and the count take one
        or two rows.
      - The Console prints a number under 140 (127 in the implementer's Chrome with four chips set).
      - Then clear both tags with their `×`, and press Ctrl+Shift+M to leave the device toolbar.
      <!-- src: web/src/issues/IssuesScreen.tsx (tags box flex "1 1 280px": under 280 px left they move to a second row) -->
      Fail: three rows or more, or a number of 140 or more. Paste the number.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1100x900 viewport, sandbox port 4405: + IN PROGRESS again, FILTERS closed -> toolbar `FILTERS · 2 | STATUS: In progress × | PROJECT: <user>_mind × | CLEAR ALL | 1 OF 179 ISSUES`; control tops span 214-244 px (two rows at most); height -> 127 (under 140). Both tags then cleared (URL /review/issues). Screenshot A6.png. Note: a viewport setting, not DevTools' device toolbar.
      ```

## B. Project chips keep the project's own case (DASH-D1-045, tab 2)

Before this fix, every Project chip read in capitals: `+ SIMPLEX_MIND`, `+ APP_TEST2`. Now the
project names read as they are registered (all of yours are lowercase), while the group labels and
every other chip stay in capitals.

- [x] **B1. Issues.** Click `Issues` and then `FILTERS`.
      Pass: the `PROJECT` group reads `+ <user>_mind`, `+ app_test2` and your other projects in
      lowercase. The label `PROJECT` and the `STATUS` chips (`+ OPEN`, `+ IN PROGRESS`) are in
      capitals. Close `FILTERS`.
      <!-- src: web/src/issues/model.ts issueFilters (Project: projectValues(names)); web/src/screens/filters.tsx projectValues (ownCase: true), FilterRow shown (ownCase -> keepOwnCase) -->
      Fail: `+ SIMPLEX_MIND` in capitals. Paste the group.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Issues > FILTERS: 20 PROJECT chips, none with a capital (`+ <user>_mind`, `+ app_test2`, ...); STATUS chips `+ OPEN`, `+ IN PROGRESS`, ... in capitals.
      ```
- [x] **B2. Verify.** Click `Verify` in the SideNav. In the `FIXED · WAITING FOR YOU` head, click
      the filter button (the funnel icon beside the sort). Then do the same in the
      `FAILED STEPS TO RE-RUN` head.
      Pass: in both, the `PROJECT` chips read in lowercase (`+ <user>_mind`). In the first, the
      `SEVERITY` chips (`+ BLOCKER`, `+ MAJOR`) are in capitals.
      <!-- src: web/src/verify/model.ts queueFilters (Project: projectValues, Severity), stepFilters (steps.project: projectValues); web/src/verify/VerifyScreen.tsx QueueHead (filter button opens FilterRow) -->
      Fail: a project chip in capitals. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Verify: buttons `Filter fixed issues` and `Filter failed steps` (title `Filter this queue`) both opened; 40 PROJECT chips across both, none with a capital (`+ <user>_mind`, ...); SEVERITY `+ BLOCKER, + MAJOR, + MINOR, + POLISH`. Screenshot B2.png.
      ```
- [x] **B3. Captures.** Click `Captures`, then the `FILTERS` button in its banner.
      Pass: the `PROJECT` group's chips read in lowercase (`+ <user>_mind · <n>`). The `SOURCE` and
      `TICKET STATUS` chips are in capitals.
      <!-- src: web/src/captures/model.ts captureFilters (project: projectValues(names), via "Source", status "Ticket status") -->
      Fail: a project chip in capitals. Paste it.
      > Expected, do not report: right after a load the `PROJECT` group may show a waiting line in
      > place of its chips. It waits for the issues list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Captures > FILTERS: 20 PROJECT chips, none with a capital (`+ <user>_mind · 0`, ...); SOURCE `+ WATCHED FOLDER · 4, + PASTED · 2, + DROPPED · 3, + DUPLICATE · 2` and TICKET `+ OPEN · 0, + IN PROGRESS · 0, ...` in capitals. No capture was deleted or duplicated.
      ```
- [x] **B4. Rounds.** Click `Rounds` in the SideNav.
      Pass: in the left column, under `TICKETS · <n>` and its sort, the `PROJECT` chips read in
      lowercase. Click a ticket: above its round cards, the `PROJECT` chips read in lowercase too, and
      the `RESULT` chips (`+ HAS FAILURES`, `+ ALL PASSED`) are in capitals.
      <!-- src: web/src/rounds/model.ts pickerFilters (picker.project: projectValues), roundFilters (repo: projectValues; result "Has failures", "All passed") -->
      Fail: a project chip in capitals. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Rounds: picker PROJECT chips `+ app_test2 · 21, + capitalisman · 1, + florida_property_tax · 7, + <user>_dashboard · 48, + <user>_mind · 57` (lowercase); after clicking SIMP-D2-099 the round PROJECT chip is lowercase as well; RESULT `+ HAS FAILURES · 0, + ALL PASSED · 1` in capitals. Screenshot B4.png.
      ```
- [x] **B5. Sessions, and the Overview's recent sessions.** Click `Sessions`. Then click `Overview`
      and look at the `RECENT SESSIONS` card.
      Pass:
      - On Sessions, the `PROJECT` row's chips read in lowercase (`+ <user>_dashboard · <n>`).
      - `+ NO PROJECT · <n>` stays in capitals, like the `STATUS` chips.
      - In `RECENT SESSIONS`, its `PROJECT` chips read in lowercase too.
      <!-- src: web/src/sessions/model.ts projectFilter (ownCase: p.name !== null; "No project" not own case); web/src/sessions/RecentSessions.tsx (projectFilter(known, query, "rs.project")) -->
      Fail: a project chip in capitals, or `no project` in lowercase. Paste the row.
      > Expected, do not report: `NO PROJECT` is not a project's name, so it follows the capitals
      > (DASH-D1-045 report F5).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405: Sessions PROJECT row 16 chips, project ones lowercase (`+ make_big · 24`, ...; `+ <user>_dashboard` present), `+ NO PROJECT · 243` in capitals; STATUS `+ RUNNING · 0, + DONE · 346` in capitals. Overview (RECENT SESSIONS card): the same 16 PROJECT chips, project names lowercase, `+ NO PROJECT · 243` in capitals.
      ```
- [x] **B6. Notes.** Click `Notes` in the SideNav.
      Pass: the `PROJECT` group starts with a filled `All` tag (lit while no project is chosen), then
      your projects in lowercase (`+ <user>_mind`). The `PINNED` and `PROMOTED` chips
      (`+ PINNED`, `+ TO ISSUE`) are in capitals.
      <!-- src: web/src/notes/model.ts projectFilter (projectValues(projects), all: "All"), PINNED_FILTER, PROMOTED_FILTER -->
      Fail: a project chip in capitals. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Notes: an `All` tag (span.spx-tag) leads the PROJECT group, then 20 project chips, none with a capital (`+ <user>_mind`, ...); PINNED `+ PINNED, + NOT PINNED` and PROMOTED `+ TO ISSUE, + TO MEMORY, + NOT PROMOTED` in capitals. Whether `All` looks filled was not judged.
      ```
- [x] **B7. Docs & notes.** Click `Docs & notes` in the SideNav.
      Pass: the `PROJECT` chips read in lowercase (`+ <user>_mind`, `+ app_test2`). The `GROUP`
      chips (`+ SPECS`, `+ RECORDS`) and the `ATTACHED` chips (`+ TO AN ISSUE`, `+ NOT ATTACHED`)
      are in capitals.
      <!-- src: web/src/docs/model.ts docFilters (Project: projectValues(names); Group DOC_GROUPS headings; Attached "To an issue", "Not attached") -->
      Fail: `+ SIMPLEX_MIND` in capitals (the page before 33030f9). Paste the chips.
      > Expected, do not report: the `ATTACHED` group can read `Waiting for the issues` for a moment
      > after a load.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4405, Docs & notes: 13 PROJECT chips, none with a capital (`+ <user>_mind, + app_test2, ...`); GROUP `+ SPECS, + NOTES, + RECORDS, + SESSION LOGS` and ATTACHED `+ TO AN ISSUE, + NOT ATTACHED` in capitals.
      ```

## C. A checklist's path through a symlinked folder (DASH-D1-044, terminal)

The fix makes the runner and Send back give a checklist's path in the same form as the Checklists
list: relative to the project folder as you registered it. The two could only differ when a
project's `testing/` folder really lies outside the project's own folder, through a symlink
(DASH-D1-044 F1: a project registered through a symlink alone never made them differ). This step
checks whether you have such a project.

- [x] **C1. No project or testing folder is reached through a symlink: the test is skipped.**
      In any terminal:
      ```
      ~/projects/<user>_mind/venv/bin/python -c "import os, yaml; y = yaml.safe_load(open(os.path.expanduser('~/projects/<user>_mind/projects.yaml'))); rows = [('<user>_mind', '~/projects/<user>_mind', None)] + [(n, c['path'], c.get('testing_dir')) for n, c in y['projects'].items()]; home = lambda p: os.path.abspath(os.path.expanduser(p)); link = [n for n, p, t in rows if os.path.realpath(home(p)) != home(p)]; tests = [(n, os.path.join(home(p), t or 'testing'), home(p)) for n, p, t in rows]; out = [n for n, d, r in tests if os.path.isdir(d) and not (os.path.realpath(d) + '/').startswith(os.path.realpath(r) + '/')]; print('projects registered through a symlink:', len(link), link); print('testing folders outside their project:', len(out), out)"
      ```
      Pass: `projects registered through a symlink: 0 []` and
      `testing folders outside their project: 0 []`, as on 2026-10-17. There is then nothing on
      this machine for the fix to change, and DASH-D1-044 rests on its automated tests (a project
      and a testing folder reached through symlinks: the list, the file route and Send back all
      give the same `testing/…` path, and so do the Board's and Rounds' ticket routes).
      <!-- src: server/routes/checklists.py as_registered, get_checklist path_rel, recorded_checklists (the joined path resolved again); server/routes/checklist_write.py (path_rel of the 200 and both 409s); server/routes/tickets.py checklist_location (path_rel(as_registered(project, found.resolve()), project folder)); server/tests/test_checklist_write.py (project-link, project-and-testing-link); server/tests/test_rounds.py (a ticket's path_rel through a symlinked testing tree) -->
      Fail: a count above 0. Paste both lines. Then a check on that project is worth writing, and the
      ticket is not closed on this skip.

      **Seen:**
      ```
      [agent] PASS: the step's python, run read-only on the live ~/projects/<user>_mind/projects.yaml (and on the sandbox's) ->
      projects registered through a symlink: 0 []
      testing folders outside their project: 0 []
      ```

## D. A capture card's issue label is cut on whole characters (DASH-D1-047, terminal)

A capture card's assign select names each issue `<ID> · <title>`, cut with `…` after 56
characters so the list stays narrow. The old cut counted UTF-16 units, so an emoji (two units)
right at the cut showed as half a character, a box or a question mark. Seeing the fix needs an
issue whose label is longer than 56 characters with an emoji at the cut. This step checks whether
any of your issues has an emoji in its title at all.

- [x] **D1. No issue title holds an emoji, so the label test is skipped.** In any terminal (it
      reads every registered project's tickets database, read-only):
      ```
      ~/projects/<user>_mind/venv/bin/python -c "import os, sqlite3, yaml; y = yaml.safe_load(open(os.path.expanduser('~/projects/<user>_mind/projects.yaml'))); dbs = [os.path.expanduser(p) + '/database/tickets.db' for p in ['~/projects/<user>_mind'] + [c['path'] for c in y['projects'].values()]]; rows = [(i, t) for d in dbs if os.path.isfile(d) for i, t in sqlite3.connect('file:' + d + '?mode=ro', uri=True).execute(\"SELECT id, title FROM tickets WHERE ticket_type = 'bug' AND origin = 'user_report' AND status != 'merged'\") if any(ord(ch) > 0xFFFF for ch in t or '')]; print('issues with a two-unit character (most emoji) in the title:', len(rows), [i for i, t in rows])"
      ```
      Pass: `issues with a two-unit character (most emoji) in the title: 0 []`, as on 2026-10-17.
      No label on this machine can be cut in half, and DASH-D1-047 rests on its automated test (an
      emoji at the cut is kept whole and the label is 56 characters).
      <!-- src: web/src/captures/model.ts issueLabel (Array.from(full): cut on code points, ISSUE_LABEL_MAX 56), assignChoices (UNFIXED issues of every project, and the issue holding the capture), UNFIXED; web/src/captures/captures.test.tsx (DASH-D1-047 case); server/routes/issues.py is_issue (a bug with origin user_report) -->
      Fail: a count above 0. Paste the line. Then the label can be looked at on a capture card's
      select (the ids listed are the issues to look for), and the ticket is not closed on this skip.
      > Expected, do not report: an emoji such as a check mark that is one UTF-16 unit is not
      > counted. Such an emoji was never cut in half.

      **Seen:**
      ```
      [agent] PASS: the step's python, opening every registered tickets.db read-only from the live projects.yaml (and the sandbox's) ->
      issues with a two-unit character (most emoji) in the title: 0 []
      ```

---

## Known limits

Fixed in the slice 3 branch fix (DASH-D1-048), once open on the tickets:
- **DASH-D1-043 F1:** the tags beside `FILTERS` wrote the group's name in mixed case
  (`Status: In progress`); they now write it in capitals, as the open groups do (A3).
- **DASH-D1-044 F1:** the Board and Rounds took a ticket's checklist path from a route
  (`server/routes/tickets.py`) that computed it the old way; it now gives the path as the
  Checklists list does. Nothing on this machine shows the difference (C1).

Not covered here:
- **DASH-D1-044 itself** is not exercised by hand on this machine (C1).
- **DASH-D1-047 itself** is not exercised by hand on this machine (D1). The cut counts whole
  characters (code points), not what the eye sees as one: a flag or a joined emoji (a family) is
  several characters, and can still be cut between its parts.
- Whether the filter groups are open is not kept in the address (A5): a reload or Back closes them.
- With many chips set at 1100 pixels, the tags can take more than two rows. The design promises one
  row with none set at 1440, and two at 1100 for a few chips.
- Widths other than 1440 and 1100, and other browsers than Chrome.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `<user>-dashboard` | Starts the dashboard server and opens the browser (P2). It may build the web app first. |
| `Math.round(document.querySelector(…).getBoundingClientRect().height)` | In the DevTools Console: the Issues toolbar's height in pixels (A1, A6). Reads only. |
| `~/projects/<user>_mind/venv/bin/python -c "import os, yaml; …"` | Lists projects and testing folders reached through a symlink, from `projects.yaml` (C1). Reads only. |
| `~/projects/<user>_mind/venv/bin/python -c "import os, sqlite3, yaml; …"` | Counts the issues whose title holds a two-unit character (most emoji), in every registered tickets database opened read-only (D1). Reads only. |

Nothing here writes anything except your marks. No step spends money.
