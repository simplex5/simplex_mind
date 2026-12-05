# Side menu that slides away, and scrollbars in the theme, manual tests (DASH-D1-054, DASH-D1-055)

Run it in the dashboard's checklist runner and press Send back, or mark this file by hand and send it
back as `17-2026-10-17_sidemenu-scrollbars-manual-tests_reviewed.md`. DASH-D1-054 and DASH-D1-055
close only on your marks.

This covers two of your requests:
- **DASH-D1-054.** A button slides the side menu (Review, Workspace, Projects) off to the left, and
  brings it back. The dashboard remembers your choice in this browser.
- **DASH-D1-055.** Every scrollbar is drawn in the dashboard's colours (square, purple, phosphor
  green under the pointer) instead of the browser's grey one.

**What this changes.** Your marks on this checklist, which the runner saves as always, and one
setting in this browser's storage (whether the menu is hidden). Nothing else is written.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Covers:** web/src/components/app/SideNav.tsx, web/src/components/app/SideNav.css, web/src/shell/Shell.tsx, web/src/styles/scrollbar.css, web/src/styles/styles.css
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

The dashboard shows labels and buttons in capitals. The Pass lines quote them as you see them.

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
      [agent] PASS: sandbox copy: git -C $DS branch --show-current -> develop; log -1 -> f572335; git merge-base --is-ancestor 3e00210 HEAD -> true.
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
      [agent] For you: the sandbox server was started as `python -m server --port 4403` on a fresh `npm run build`; the bin/<user>-dashboard lines this step quotes were not exercised, so your own restart is the step.
      ```
- [x] **P3. This checklist in the new pages.** A tab opened before P2 runs the old pages until it is
      reloaded. Paste this into the address bar and press Enter (or press F5 if it is already there):
      ```
      http://127.0.0.1:4317/checklists/<user>_dashboard/2026-10-17/17-2026-10-17_sidemenu-scrollbars-manual-tests.md
      ```
      Pass: this checklist, and at the right end of the side menu's top row, after `SIMPLEX_MIND`, a
      small button with a panel icon.
      <!-- src: web/src/components/app/SideNav.tsx spx-sidenav__toggle (PanelLeftClose while open) -->
      Fail: no button beside `SIMPLEX_MIND`. Press F5 once more; if it is still missing, paste what
      the top row shows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4403, /checklists/<user>_dashboard/2026-10-17/17-2026-10-17_sidemenu-scrollbars-manual-tests.md: the checklist (h1 `SIDE MENU THAT SLIDES AWAY, AND SCROLLBARS IN THE THEME, MANUAL TESTS (DASH-D1-054, DASH-D1-055)`), side menu top row `S | SIMPLEX_MIND`, and one .spx-sidenav__toggle button at x=204 (right of the SIMPLEX_MIND brand, x 64 to 189). Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/17-2026-10-17_sidemenu-scrollbars-manual-tests/A1-shown.png
      ```

## A. The side menu slides away and comes back (DASH-D1-054)

- [x] **A1. The button names what it does.** Rest the mouse on the button right of `SIMPLEX_MIND`.
      Pass: a tooltip `Hide the menu`.
      <!-- src: web/src/components/app/SideNav.tsx hint = collapsed ? "Show the menu" : "Hide the menu" (title) -->
      Fail: no tooltip, or other words. Paste them.

      **Seen:**
      ```
      [agent] PASS: the toggle's title (the tooltip text) is `Hide the menu`, aria-expanded true. Whether the tooltip pops up on hover was not watched.
      ```
- [x] **A2. Hide it.** Click that button.
      Pass: the side menu slides off to the left. A thin strip (about 40 px) stays at the left edge
      with only the button in it, and this checklist widens to fill the space.
      <!-- src: web/src/components/app/SideNav.css spx-sidenav--collapsed; web/src/shell/Shell.tsx collapsed -->
      Fail: the menu stays, disappears with no button left, or the page does not widen. Say which.

      **Seen:**
      ```
      [agent] PASS: click: nav gets class spx-sidenav--collapsed, width 232 px -> 40 px, no menu text visible, toggle stays (now x=12); the content's left edge 244 -> 52 px, width 1184 -> 1376 px. localStorage sm.sidenav.collapsed = 1. Screenshot: .../evidence/17-2026-10-17_sidemenu-scrollbars-manual-tests/A2-hidden.png. The slide motion is yours to watch.
      ```
- [x] **A3. The strip's button brings it back.** Rest the mouse on the button in the strip, then
      click it.
      Pass: the tooltip reads `Show the menu`; after the click the full menu slides back in.
      Fail: other words, or the menu does not come back. Say which.

      **Seen:**
      ```
      [agent] PASS: the strip's toggle title reads `Show the menu`; click: nav back to 232 px with `SIMPLEX_MIND | Overview | REVIEW` visible, content left 244 px.
      ```
- [x] **A4. Hidden stays hidden across a reload.** Click the button to hide the menu again, then
      press F5.
      Pass: after the reload the menu is still hidden, with only the strip and its button.
      <!-- src: web/src/shell/Shell.tsx NAV_COLLAPSED_KEY "sm.sidenav.collapsed" (localStorage, "1" is hidden) -->
      Fail: the menu is back after the reload.

      **Seen:**
      ```
      [agent] PASS: hidden again, F5: after the reload the nav is still collapsed (40 px, no menu text), localStorage `1`.
      ```
- [x] **A5. Hidden stays hidden on another screen.** With the menu hidden, paste this into the
      address bar and press Enter:
      ```
      http://127.0.0.1:4317/board
      ```
      Pass: the Board, with the menu still hidden and the board using the full width. Then press the
      browser's Back button to return here.
      Fail: the menu is back on the Board. Paste the address.

      **Seen:**
      ```
      [agent] PASS: /board: nav collapsed (40 px), the board area x=52 width 1376 (full width). Back returned to the checklist address.
      ```
- [x] **A6. The keyboard works it.** Click once on an empty part of this checklist's heading, then
      press Tab until the strip's button shows a green outline (it may take several presses; Shift+Tab
      goes backwards). Press Enter.
      Pass: the button shows a 2 px green outline drawn just inside its edge, and Enter brings the
      menu back. Press Space on the same button: the menu hides; press Space again: it returns.
      <!-- src: web/src/components/app/SideNav.css .spx-sidenav__toggle:focus-visible (2px var(--focus-ring), offset -2px); SideNav.tsx native <button> with aria-expanded -->
      Fail: no outline, or Enter or Space does nothing. Say which.

      **Seen:**
      ```
      [agent] PASS: with the menu hidden, after a click on the heading the toggle took 23 Shift+Tab presses (48 Tab presses) to reach. Focused: :focus-visible, outline solid 2px rgb(148,224,137) (= --focus-ring #94e089), outline-offset -2px. Enter: menu shown (ls 0). Space: hidden (ls 1). Space: shown (ls 0). Screenshot: .../evidence/17-2026-10-17_sidemenu-scrollbars-manual-tests/A6-focus.png
      Note: 'several presses' is about 23 backwards from the heading; Shift+Tab is the quicker way.
      ```
- [x] **A7. Leave it shown.** Make sure the menu is shown before you go on.
      Pass: the full menu is on the left.
      Fail: it cannot be brought back. Say what you see.

      **Seen:**
      ```
      [agent] PASS: after A6 the nav is shown (not collapsed), localStorage `0`.
      ```

## B. Scrollbars in the theme (DASH-D1-055)

- [x] **B1. This checklist's scrollbar.** Look at the scrollbar on the right of this checklist.
      Pass: a square purple bar (no rounded ends, no arrow buttons) on the dark page colour; under
      the mouse pointer it turns phosphor green.
      <!-- src: web/src/styles/scrollbar.css ::-webkit-scrollbar-thumb var(--border-default), :hover var(--phosphor), track var(--surface-page) -->
      Fail: a grey or white browser scrollbar, rounded ends, or arrows. Take a screenshot and name
      it in this step's Evidence box.

      **Seen:**
      ```
      [agent] For you: the CSS applies: the page has the global rules `::-webkit-scrollbar { background: var(--surface-page); width: 10px; height: 10px }`, `::-webkit-scrollbar-thumb { background: var(--border-default) }`, `:hover { background: var(--phosphor) }`, tokens --border-default #6c5eb5 (purple), --phosphor #94e089, --surface-page #17191e; no element sets scrollbar-width or scrollbar-color (both `auto`) that would override them in Chrome 121+. Headless Chrome hides scrollbars, so the look and the hover were not seen.
      ```
- [x] **B2. The side menu's scrollbar.** The project list in the side menu scrolls when the window
      is short. Make the window shorter until the side menu shows a scrollbar, or look at it if it
      already does.
      Pass: the same square purple bar as B1, green under the pointer.
      Fail: a grey or white browser scrollbar. Take a screenshot.

      **Seen:**
      ```
      [agent] For you: the side menu body (.spx-sidenav__body) is a scrolling area under the same global rules (scrollbar-width auto) at 1440x420; the look was not seen in headless Chrome.
      ```
- [x] **B3. A list's scrollbar.** Click `Memory` in the side menu.
      Pass: the list of memories on the left has the same purple bar, green under the pointer.
      Then press Back to return here.
      Fail: a browser scrollbar on the memory list. Take a screenshot.

      **Seen:**
      ```
      [agent] For you: on /memory the memory-list is a scrolling area under the same global rules; the look was not seen in headless Chrome.
      ```
- [x] **B4. The tab rows still hide theirs.** Click `Issues` in the side menu. Look under the row of
      tabs (`ISSUES`, `CHECKLIST`, `VERIFY`, `CAPTURES`, `DOCS`).
      Pass: no scrollbar under the tab row. That row hides its scrollbar on purpose, as before.
      Then press Back to return here.
      <!-- src: web/src/issues/IssuesScreen.tsx tab row scrollbarWidth "none" (inline, unchanged) -->
      Fail: a scrollbar strip under the tabs. Take a screenshot.

      **Seen:**
      ```
      [agent] PASS: /review/issues: the tab row `ISSUES 180 CHECKLIST 119 VERIFY 5 CAPTURES 11 DOCS 222` has scrollbar-width none (inline), overflow-x auto, and offsetHeight - clientHeight = 0 (no strip); at 600 px wide the row overflows and still has a 0 px strip.
      ```

---

## Known limits

- The dashboard has one colour scheme (dark). The scrollbar uses its colour tokens, so it would
  follow a light scheme if one is ever added; there is none to check today.
- Firefox draws a thin scrollbar in the same colours through its own setting, without the square
  shape and green hover. Only Chrome was checked.
- The menu choice is kept per browser. Another browser, or a private window, starts with the menu
  shown.
- The keyboard check (A6) is done by you; the automated tests check that the toggle is a real
  button, not the Enter key itself (DASH-D1-054 F1).

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | Shows the branch and commit under test; writes nothing |
| `<user>-dashboard` | Builds the web app if its code changed, starts the dashboard on 127.0.0.1:4317, opens the browser |

No step spends money or pushes anything.
