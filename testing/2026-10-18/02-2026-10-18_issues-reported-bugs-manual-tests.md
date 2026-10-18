# Issues page: every bug you reported

This covers your report that "only 10 issues load when i select the issues page" (DASH-D1-009
F30) and your choice of option 1: the page lists the bugs you reported by the brain's own rule,
which also counts the bugs written before tickets recorded an origin, says so on its count line,
and gets an Origin filter. It also covers the speed fix the review asked for: the list reads every
issue's spend in one pass (F31). Run it in the dashboard's checklist runner and press Send back, or
mark this file by hand and send it back as `02-2026-10-18_issues-reported-bugs-manual-tests_reviewed.md`.
DASH-D1-009 closes only on your marks (and after its other open finding, the Log issue change).

Every step only reads. Nothing creates, saves or moves an issue or ticket; the only thing that
changes is the page's address. In B1, do not type in the editor and do not press Save.

**Verified against:** d5410fe
**Covers:** server/routes/issues.py, server/spend.py, server/routes/tickets.py, web/src/issues/IssuesScreen.tsx, web/src/issues/model.ts, web/src/screens/boardDrag.tsx
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.

**Two tabs.** Keep this checklist open in the runner in your first tab and mark it there. Do every
step in a **second tab**, so A5's reload does not reload the runner.

## Prerequisites

The dashboard has no venv of its own; nothing has to be activated. The repository has no remote,
so there is nothing to pull.

- [ ] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/simplex/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `d5410fe` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.
- [ ] **P2. The dashboard is restarted, so it runs the new server code.** In the terminal where
      `simplex-dashboard` runs, press Ctrl-C, then start it again:
      ```
      simplex-dashboard
      ```
      Pass: possibly `building the web app` first, then
      `simplex-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the
      browser opens the dashboard.
      <!-- src: bin/simplex-dashboard say "building the web app"; say "running on $BASE, press Ctrl-C to stop" -->
      Fail: `already running on http://127.0.0.1:4317` (the old server is still up: stop it in
      its own terminal first), or an error. Paste the output.
- [ ] **P3. A second tab.** Open a new browser tab, paste this into its address bar and press Enter:
      ```
      http://127.0.0.1:4317/overview
      ```
      Pass: the Overview, with `SERVER LINKED` in the side bar's footer.
      Fail: `NOT LINKED`. Paste the footer text.

---

## A. The list: every bug you reported, and the Origin chips

The counts are the ones when this was written (2026-10-18): 10 bugs marked reported by you, 169
with no origin recorded. A bug you report from now on raises them.

- [ ] **A1. The list loads all of them, quickly.** Click `Issues` in the side bar.
      Pass: within a few seconds the line above the list reads
      `179 OF 179 ISSUES · BUGS YOU REPORTED` (or a higher number), where it read 10 before; the
      rows include ids of other projects such as `VTUB-D1-…` and `MBIG-…`, not only `DASH-`;
      each row ends with `Nk tokens · N sessions`.
      <!-- src: web/src/issues/IssuesScreen.tsx count line `of … issues · bugs you reported`, IssueRow kTokens + plural(sessions, "session"); server/routes/issues.py is_issue (ticket_db._is_user_reported) -->
      Fail: the line reads `10 OF 10`, or the list takes more than about 10 seconds to appear.
      Paste the line.
      > Expected, do not report: most of the new rows are old and `DONE`. The list shows every
      > status, as it did before.
- [ ] **A2. Only the old ones.** Click `FILTERS` (above the list), then in the ORIGIN group click
      `+ NO ORIGIN RECORDED`.
      Pass: the address ends `/review/issues?origin=none`; the line reads
      `169 OF 179 ISSUES · BUGS YOU REPORTED`; the Filters button reads `FILTERS · 1`.
      <!-- src: web/src/issues/model.ts ISSUE_FILTERS origin (ORIGIN_VALUES reported, none) -->
      Fail: the address does not change, or the count stays 179. Paste the line.
- [ ] **A3. Both values (OR).** Click `+ REPORTED BY YOU` as well.
      Pass: the address ends `?origin=reported,none`; the line reads `179 OF 179`; the Filters
      button reads `FILTERS · 2`.
      Fail: the count drops instead. Paste the address.
- [ ] **A4. Only the ones marked as yours.** Press `×` on the `No origin recorded` tag.
      Pass: the address ends `?origin=reported`; the line reads `10 OF 179 ISSUES · BUGS YOU
      REPORTED`, and every row id is one of the ten you had before.
      Fail: another count. Paste the line.
- [ ] **A5. A reload keeps it.** Press F5.
      Pass: the same address, and the line still reads `10 OF 179`.
      Fail: back to 179 of 179. Paste the address.

## B. An old bug opens with its text

- [ ] **B1. An old bug from before origins were recorded.** Paste this into the second tab's
      address bar and press Enter (read only: do not type and do not press Save):
      ```
      http://127.0.0.1:4317/review/issues?id=VTUB-D1-072
      ```
      Pass: the editor opens on VTUB-D1-072, `Settings apply storm: every settings write
      re-dispatches ALL settings synchronously…`; its old description shows in the `Actual`
      box, starting `server.py:1138-1141 update_settings merges one key then apply_settings`.
      <!-- src: server/routes/issues.py issue_view (free text that is not a stored write-up reads as Actual); web/src/issues/IssueEditor.tsx TextArea label "Actual" -->
      Fail: `not an issue`, an empty editor, or the text missing. Paste what you saw.
      > Expected, do not report: Expected and Area are empty. The old ticket was written before
      > the issue form existed, so its whole text sits in Actual.

---

## Known limits

- The list's spend figures come from a one-pass read; an issue's own spend panel reads it
  exactly. A ticket id written in lower case or with spaces in a session is found by the panel
  only, so the list can read slightly lower (on the live history: 1 ticket of 352, by 0.3%).
- Dragging an old (no-origin) bug out of Awaiting you on the Board now asks Still broken, as it
  does for the bugs marked yours. Not walked here, because a drop changes a ticket; covered by tests.
- Agent-found bugs stay off this page (your option 1); they are on the Board.
- Log issue on a failed checklist step still creates a new ticket instead of a finding on the
  step's ticket (DASH-D1-009 F29, your rule of 2026-10-18); not built yet.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current`, `git log -1 --format=%h` | P1: shows the branch and commit under test; writes nothing |
| `simplex-dashboard` | P2: builds the web app if its code changed, starts the server on 127.0.0.1:4317, opens the browser |
| Ctrl-C in the `simplex-dashboard` terminal | P2: stops the running server |

Nothing here writes anything, and no step spends money.
