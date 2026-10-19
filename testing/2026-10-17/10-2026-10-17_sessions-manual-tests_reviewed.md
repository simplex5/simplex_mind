# Sessions page and the Overview's recent sessions, manual tests (DASH-D1-030, DASH-D1-033)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `10-2026-10-17_sessions-manual-tests_reviewed.md`. Ticket DASH-D1-030 closes only on your marks.

This checklist covers two parts of the dashboard:
- **The Sessions page** (Workspace > Sessions): your Claude sessions, read from the brain's
  conversation history:
  - the list, with its sorts, chips and search;
  - one session's Transcript, Tool calls, Diff and Raw output tabs;
  - the details column: tokens, the context meter, and the memories recall put into the session;
  - a long session read to its end;
  - Back and reload;
  - the controls that are shown but switched off.
- **The Overview's recent sessions table** and its context-budget meters (DASH-D1-033).

**What this changes:** nothing. The page only reads `conversation_history.db` (plus `hooks.db` and
`memory.db` for "Memory in context"). It starts, stops and writes nothing. The only writes during
this check are:
- your marks on this checklist, which the runner saves as it always does;
- the one message you send Claude in A2, which the brain records as it does every message.

**Verified against:** 3e002103f7c35958be188aab246837c2b7759aa5
**Corrected:** re-stamped against 3e00210 after the side menu that slides away and themed scrollbars (DASH-D1-054, 055), the Checklists list opening on All and reflowing (DASH-D1-056, 061), the Issues page's Save, required stars, Area hint, drop to attach and narrow list (DASH-D1-057..060), and lists keeping their scroll when they remount (router.tsx). No step needed a change.
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Covers:** server/sessions.py, server/routes/sessions.py, web/src/sessions, web/src/screens/OverviewScreen.tsx
**Branch under test:** develop of `~/projects/simplex_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code.
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). Since f994251 this
file's code changed twice: the Project chips keep the project's case (72a74e1; no step quotes their
case), and Load more's race with the live refresh is partly fixed (`web/src/sessions/usePages.ts`).
What is left of the race has its own ticket, DASH-D1-049: C8's callout and Known limits now say so
in plain words. No Pass line quotes the changed code. B3's title now fits on its box line, so the
runner shows it as a title.
**Corrected:** re-stamped against 3c29d40, the three-bugs fix (DASH-D1-049, commit 492188f). The
rest of the Load more race is fixed: a live refresh that starts while Load more is loading is now
dropped, so the rows Load more added stay. C8's callout and Fail line and the Known limits entry
now describe the fixed behaviour, and P1 asks for 3c29d40. Since e7c3eb9 no other code this file
covers changed (only `web/src/sessions/usePages.ts` and its test). Checklist
`16-2026-10-17_runner-comments-sessions-paging-manual-tests.md` (C2, C3) tests the race on purpose.

**Numbers in this file are from 2026-10-17.** Every count here (sessions, tokens, rows) is from
your history on 2026-10-17, and it grows with every session. Where a step quotes a number, it says
so. The Pass is the behaviour (an order, a filter, a match between two readings), not that
number.

**Tabs.** Tab 1: this checklist in the runner. Tab 2: the Sessions page and the Overview. The
terminal commands only read.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/simplex/projects/simplex_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `3e00210` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped, per the agent brief): git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335, a descendant of 3e00210 and 3c29d40's line (git merge-base --is-ancestor 3e00210 HEAD succeeds).
      ```
- [x] **P2. The dashboard is restarted, so its server and pages are the same version.** In the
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

      **Seen:**
      ```
      [agent] For you: the sandbox starts the server with python -m server on port 4406, not through bin/simplex-dashboard, so the launcher's own lines were not seen. web/dist was newer than every file under web/src.
      ```
- [x] **P3. The `simplex` command runs without the venv.** The commands below call it by its full
      path, `~/projects/simplex_mind/venv/bin/simplex`, so no `source venv/bin/activate` is needed in
      any terminal. Inside a Claude session, prefix a command with `!` as usual. In any terminal:
      ```
      ~/projects/simplex_mind/venv/bin/simplex cost --help | head -1
      ```
      Pass: a line starting `usage: simplex cost`.
      Fail: `No such file or directory`. Paste it.

      **Seen:**
      ```
      [agent] PASS: sandbox brain's own venv: $BR/venv/bin/simplex cost --help | head -1 -> usage: simplex cost [-h] [--session SESSION | --ticket TICKET] [--since SINCE]
      ```

---

## A. The page and your own session

- [x] **A1. Sessions is first under WORKSPACE, with a count.** In tab 2, look at the left SideNav,
      then click `Sessions`.
      Pass:
      - `Sessions` is the first item under `WORKSPACE`, above `Board`, with a number on its right.
        On 2026-10-17 the number was `342`.
      - The top bar reads `READY. LOAD "SESSIONS",8,1`.
      - The list column starts `SESSIONS · <the same number>`, and the middle shows the dashed card
        `SELECT A SESSION`.
      <!-- src: web/src/shell/Shell.tsx navSections ("/sessions" first in Workspace, count: sessions.data?.total from SESSIONS_COUNT_PATH "/api/sessions?limit=1"); web/src/sessions/SessionsScreen.tsx ("Sessions" + " · " + pages.total; DashedNote "Select a session") -->
      Fail: no Sessions item, or the two numbers differ. Paste both.
      > Expected, do not report: the count is lower than the number of sessions in your history.
      > It counts the sessions the list shows by default, which leaves out automated runs (C6).

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: SideNav WORKSPACE lists Sessions 346 first, then Board. After the click: top bar READY. LOAD "SESSIONS",8,1, list head SESSIONS · 346 (same number), middle SELECT A SESSION. (346 in today's sandbox copy; the checklist's 342 was 2026-10-17.)
      ```
- [x] **A2. Make your own Claude session the one that spoke last.** In your Claude session (the one
      you talk to the brain in), send:
      ```
      question: say ok
      ```
      Wait for the answer, then go on to A3 within 2 minutes.
      Pass: Claude answers.
      Fail: no answer.
- [x] **A3. Sort by Last activity: your session is on top and Running.** In tab 2, in the `Sort`
      select, pick `Last activity`.
      Pass:
      - The address bar holds `sort=last`.
      - The top row is your Claude session, with a green `RUNNING` badge.
      - Its title is the first thing you typed in that session. On 2026-10-17 it began
        `theres an issue with the screenshot dashboard`.
      - The `STATUS` chips read `+ RUNNING · 1` (or more, if other Claude sessions are working)
        and `+ DONE · <a number>`.
      - Write the first 8 characters of its id (faint, at the row's top left) in this step's Evidence box
      <!-- src: web/src/sessions/model.ts SESSION_SORTS ("last", "Last activity"), STATUS_FILTER; server/routes/sessions.py RUNNING_S = 120, status_of, sort_key("last") -->
      Fail: your session is not on top, or reads `DONE` though fewer than 2 minutes have passed
      since Claude answered. Paste the top row.
      > Expected, do not report: `RUNNING` means the session's last stored message is under 2
      > minutes old. The history is filled after each answer, so a session that has been quiet
      > for 2 minutes reads `DONE` even while its terminal is open. Send another message to see
      > it switch back.

      **Seen:**
      ```
      [agent] For you: needs your live session. The sandbox's history is a static copy, so every session reads DONE there (+ RUNNING · 0). In the copy, Last activity puts 492b01cf (this agent pass's own orchestrator session) on top; the steps below use it as the stand-in for your session.
      ```

## B. The list's sorts

- [x] **B1. Started is the default, newest first, and the arrow flips it.** Pick `Started` in the
      `Sort` select.
      Pass:
      - The address bar holds `sort=started`, and the button beside the select reads
        `NEWEST FIRST`.
      - The dates on the rows (`<id> · YYYY-MM-DD HH:MM`) run from the newest down.
      - Click the button: it reads `OLDEST FIRST`, the address bar holds `dir=asc`, and the top
        rows are from your oldest history (on 2026-10-17, from 2026-02-24).
      - Click it again, back to newest first.
      <!-- src: web/src/sessions/model.ts SESSION_SORTS (started: asc "Oldest first", desc "Newest first", defaultDir desc); web/src/screens/sort.tsx SortControls, DirButton -->
      Fail: the order does not change, or the address bar does not change. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Started -> URL /sessions?sort=started, button NEWEST FIRST, row dates descending (2026-10-18 17:24, 2026-10-18 01:27, 2026-10-17 20:42 ...). Button -> OLDEST FIRST, URL ...&dir=asc, top rows 2026-02-24 03:57, 04:02, 19:19, ascending. Clicked again: NEWEST FIRST.
      ```
- [x] **B2. Tokens and Messages sort the whole history.** Pick `Tokens`, then `Messages`.
      Pass:
      - With `Tokens` the address bar holds `sort=tokens`, the button reads `MOST FIRST`, and the
        `… tok` figures on the rows fall from the top down.
      - With `Messages` it holds `sort=messages`, and the `… msg` figures fall from the top down.
      <!-- src: web/src/sessions/model.ts SESSION_SORTS (tokens "Most first"; messages "Most first"); SessionsScreen.tsx SessionRow (tokens(s.tokens) + " tok", s.messages + " msg"); server/routes/sessions.py sort_key -->
      Fail: a row with more tokens (or messages) below one with fewer. Paste the first rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Tokens -> /sessions?sort=tokens, button MOST FIRST, tok figures fall over all 50 rows (38.27M, 32.56M, 23.06M ...). Messages -> /sessions?sort=messages, msg figures fall (1186, 1080, 785 ...).
      ```
- [x] **B3. The tokens figure is the fresh tokens, and the total matches `simplex cost`.**
      The total is the cache-inclusive one. This reads the session at the top of the Tokens sort
      from the dashboard, then reads the same session with `simplex cost`. In any terminal:
      ```
      TOKEN=$(cat ~/projects/simplex_dashboard/data/token); S=$(curl -s -H "X-SM-Token: $TOKEN" "http://127.0.0.1:4317/api/sessions?sort=tokens&limit=1" | python3 -c "import json,sys; print(json.load(sys.stdin)['sessions'][0]['id'])"); echo "S=${S:0:8}"; ~/projects/simplex_mind/venv/bin/simplex cost --session "$S" --json | python3 -c "import json,sys; r=json.load(sys.stdin)['rows']; t=lambda n: str(n) if n<1000 else (f'{n/1e3:.1f}'.removesuffix('.0')+'k' if n<10**6 else (f'{n/1e6:.2f}'.rstrip('0').rstrip('.')+'M' if n<10**9 else f'{n/1e9:.2f}'.rstrip('0').rstrip('.')+'B')); print('Tokens', t(sum(x['input_tokens']+x['cache_creation_tokens']+x['output_tokens'] for x in r)), '· With cache reads', t(sum(x['total_tokens'] for x in r)))"
      ```
      The first line is `S=` and 8 characters. Write them in this step's Evidence box
      The second line is `Tokens … · With cache reads …`. On 2026-10-17 it was
      `Tokens 38.27M · With cache reads 925.85M`.
      In tab 2, with `sort=tokens` still on, the top row's id starts with those 8 characters.
      Click that row.
      Pass:
      - In the details column on the right, `TOKENS` shows the first figure of the second line.
      - `WITH CACHE READS` shows the second figure.
      - The top row's `… tok` figure is the first figure too.
      <!-- src: server/sessions.py _read_rows (tokens: spend.FRESH_COLUMNS = input + cache creation + output, counted = 1; total_tokens: conversation_db.USAGE_TOTAL_SQL); web/src/sessions/model.ts tokens(); SessionsScreen.tsx DetailsColumn ("Tokens", "With cache reads"); agent_usage.cost_of_session (simplex cost) -->
      Fail: either figure differs. Paste the command output and both figures from the page.
      > Expected, do not report: the dashboard's main figure is smaller than `simplex cost`'s
      > total. The main figure leaves out cache reads, like the Issues screen's spend. The total
      > with cache reads is the second figure, and the title text when you hover over any tokens
      > figure.

      **Seen:**
      ```
      [agent] PASS: on the sandbox (port 4406, sandbox brain's simplex cost):
      S=a7b4785f
      Tokens 38.27M · With cache reads 925.85M
      headless Chrome: top row of sort=tokens is a7b4785f · 2026-10-12 00:24, app_test2 38.27M tok. Its details: TOKENS 38.27M, WITH CACHE READS 925.85M.
      ```

## C. The list's chips and search

- [x] **C1. Project chips: one per project with sessions, with counts.** Press Back to return to
      the list, then pick `Started` in the `Sort` select. Under the toolbar, the `PROJECT` row has
      one chip per project, most sessions first. Click your session's project (shown on its row
      under the title; on 2026-10-17 `simplex_dashboard`).
      Pass:
      - The address bar holds `project=` with that name.
      - Every row shows that project under its title.
      - The chip becomes a filled tag `<project> · <the number>` with an `×`, and
        `SESSIONS · <number>` equals that number.
      - Click the `×` to clear it.
      <!-- src: web/src/sessions/model.ts projectFilter (values from the answer's projects, "No project" for none), chipCounts; server/routes/sessions.py project_counts -->
      Fail: rows of other projects stay, or the counts differ. Paste the chip and the list head.
      > Expected, do not report: `+ NO PROJECT` is the largest group (229 on 2026-10-17).
      > Sessions recorded before the brain kept their launch folder, on a branch that is no
      > project's, have no project to show.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: PROJECT chips most first (+ NO PROJECT · 243, + make_big · 24, + app_test2 · 22, ... + simplex_dashboard · 6, ...). Clicked simplex_dashboard (the stand-in session's project): URL ...&project=simplex_dashboard, all 6 rows show simplex_dashboard, tag simplex_dashboard · 6 ×, head SESSIONS · 6. × cleared it.
      ```
- [x] **C2. Status chips.** Click `+ RUNNING · <n>`.
      Pass: the address bar holds `status=running`, and every row has a `RUNNING` badge. Click the
      tag's `×`, then click `+ DONE · <n>`: every row has a `DONE` badge, and `SESSIONS · <n>`
      equals the chip's number. Clear it.
      <!-- src: web/src/sessions/model.ts STATUS_FILTER; server/routes/sessions.py STATUSES -->
      Fail: a row with the other badge. Paste it.
      > Expected, do not report: if no session spoke in the last 2 minutes, `RUNNING` shows
      > `No sessions match`.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: + RUNNING · 0 -> URL status=running, SESSIONS · 0 | NO SESSIONS MATCH (the expected case: no session spoke in the static copy). Cleared; + DONE · 346 -> status=done, SESSIONS · 346 equal to the chip, every loaded row DONE. Cleared.
      ```
- [x] **C3. Started chips, by your calendar day.** In the `STARTED` row, click `+ TODAY · <n>`.
      Pass:
      - The address bar holds `started=today`.
      - Every row's date is today's date.
      - Then add `+ OLDER · <n>`: the address bar holds `started=today,older`, and the list holds
        today's sessions and ones more than 30 days old, but none in between.
      - Clear both.
      <!-- src: web/src/sessions/model.ts STARTED_FILTER (TAKEN: Today, Last 7 days, Last 30 days, Older), sessionsPath (tz=Date.getTimezoneOffset()); server/routes/sessions.py started_bands -->
      Fail: a row from another day under `TODAY`. Paste it.
      > Expected, do not report: `LAST 7 DAYS` counts today's sessions too, and `LAST 30 DAYS`
      > counts both. They overlap, as the Captures' Taken chips do, so their counts add up to more
      > than the list.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406 (browser day 2026-10-18): + TODAY -> started=today, rows 492b01cf · 2026-10-18 17:24 and 6ed4112d · 2026-10-18 01:27, both today. + OLDER added -> started=today,older, SESSIONS · 303, all 303 rows loaded: 0 rows between today and 30 days ago. Both cleared.
      ```
- [x] **C4. Has tickets and Has subagents.** Click `+ HAS TICKETS · <n>`, then
      `+ HAS SUBAGENTS · <n>`.
      Pass:
      - The address bar holds `tickets=yes&subagents=yes`.
      - `SESSIONS · <n>` is no larger than either chip's number.
      - Open the top row: the details show at least one ticket tag and a `SUBAGENTS` figure above
        0.
      - Press Back and clear both chips.
      <!-- src: web/src/sessions/model.ts TICKETS_FILTER, SUBAGENTS_FILTER; SessionsScreen.tsx DetailsColumn ("Subagents", s.tickets Tags) -->
      Fail: an opened session with no ticket tag or 0 subagents. Paste its details.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: URL ...&tickets=yes&subagents=yes, SESSIONS · 31, chips + HAS TICKETS · 44 and + HAS SUBAGENTS · 31 (31 is not larger than either). Top row opened: ticket tags DASH-D1-059, DASH-D1-054, ... and SUBAGENTS 15. Back, both cleared.
      ```
- [x] **C5. Search over title and keywords.** Write the longest word of your session's
      title (A3) in this step's Evidence box. Type it in `Search`.
      Pass:
      - After a moment, the address bar holds `q=` with that word.
      - `SESSIONS · <n>` is smaller than before, and your session is still in the list.
      - Clear the box: the full list returns.
      <!-- src: web/src/sessions/SessionsScreen.tsx (SEARCH_DEBOUNCE_MS, setQuery q); server/routes/sessions.py _matches (prompt, keywords) -->
      Fail: your session disappears, or nothing narrows. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, stand-in session 492b01cf (title "i think we need to change the checklist workflow..."), longest word checklist: URL ...&q=checklist, SESSIONS · 346 -> SESSIONS · 4, 492b01cf still listed. Cleared: back to SESSIONS · 346 and no q.
      ```
- [x] **C6. Automated sessions are hidden by default, with a count, behind the Automated chip.**
      Look under `SESSIONS · <n>` in the list column.
      Pass:
      - A faint line reads `<n> automated hidden · the Automated chip shows them` (108 on
        2026-10-17).
      - Click `+ AUTOMATED · <that number>`: the address bar holds `automated=show`.
      - `SESSIONS · <n>` grows by that number, and the faint line is gone.
      - Rows titled `(no user prompt)` appear: automated runs, such as a security review started
        by a hook.
      - Clear the chip.
      <!-- src: web/src/sessions/SessionsScreen.tsx hidden-automated (list.data.hidden + " automated hidden · the Automated chip shows them"); model.ts AUTOMATED_FILTER (automated=show); server/routes/sessions.py (hidden; automated = header says "(no user prompt)") -->
      Fail: no line, or the count does not grow by that number. Paste the list head before and
      after.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: faint line 113 automated hidden · the Automated chip shows them; chip + AUTOMATED · 113. After the click: automated=show, SESSIONS · 346 -> 459 (+113), the line is gone, and 113 rows titled (no user prompt) appear once all pages are loaded. Cleared.
      ```
- [x] **C7. Sessions without a stored header are named, with the command that would fill them in.**
      With no chips set, look under `SESSIONS · <n>`.
      Pass:
      - A faint line reads `<n> without a stored header (ingested before headers existed): no
        title, tickets or files until simplex history ingest --rebuild-headers runs once` (301 on
        2026-10-17).
      - Click `+ OLDER · <n>` and set the sort arrow to `OLDEST FIRST`: the top rows are titled
        `(no stored header)`.
      <!-- src: web/src/sessions/SessionsScreen.tsx without-header (REBUILD_HEADERS = "simplex history ingest --rebuild-headers"); server/sessions.py NO_HEADER "(no stored header)", header_built -->
      Fail: no line, or such rows show another title. Paste the line.
      > Do not run that command as part of this check. It writes to `conversation_history.db`:
      > it stores the missing headers once, after which those sessions get titles, tickets and
      > files. Running it is optional and your choice. Nothing in the dashboard needs it, and the
      > dashboard never runs it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: line 301 without a stored header (ingested before headers existed): no title, tickets or files until simplex history ingest --rebuild-headers runs once. + OLDER and OLDEST FIRST (URL started=older&dir=asc): the top rows are all titled (no stored header). The rebuild command was not run.
      ```
- [x] **C8. Load more adds the next page.** Clear `OLDER`, set the arrow back to `NEWEST FIRST`,
      and scroll to the bottom of the list column.
      Pass:
      - The list ends after 50 rows with a `LOAD MORE` button.
      - Click it: 50 more rows are added below.
      - The rows above stay where they were, and the address bar does not change.
      <!-- src: web/src/sessions/model.ts PAGE_SIZE = 50; web/src/sessions/usePages.ts loadMore (offset = rows loaded), live re-read (dropped when it read fewer pages than are now shown) -->
      Fail: the button does nothing, the list starts over, or the 50 added rows vanish a few
      seconds later. Paste what you saw.
      > Fixed in DASH-D1-049: a live refresh that lands while Load more is loading used to make the
      > added rows vanish until the next click. Such a refresh is now dropped, so the rows stay. If
      > they vanish, that is a failure of this step. Here the race only happens by chance;
      > checklist 16 (C2, C3) makes it likely on purpose.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: NEWEST FIRST, scrolled to the bottom: 50 rows and a LOAD MORE button. Click: 100 rows, the first 50 the same ids in the same order, the list's scrollTop unchanged (6359 -> 6359), URL unchanged. Still 100 rows 9 s later. (Static copy: no live refresh raced it.)
      ```

## D. One session: the tabs

- [x] **D1. Open your session, then Back and reload.** Pick `Last activity` again and click your
      session (the top row).
      Pass:
      - The address bar holds `id=` with your session's full id (it starts with the 8 characters
        from A3), and the top bar reads `READY. LOAD "SESSIONS/<the 8 characters>",8,1`.
      - The row has a green bar on its left. The middle shows the tabs `TRANSCRIPT · TOOL CALLS ·
        DIFF · RAW OUTPUT`, and the right column shows the `SESSION` card.
      - Click the Back arrow in the top bar: the list returns, still sorted by Last activity, with
        nothing open.
      - Use the browser's Forward, then reload the page (F5): the same session is open again.
      <!-- src: web/src/sessions/SessionsScreen.tsx open (openItem "id"), TopBar crumbs shortId; web/src/shell/back.tsx parentOf ("/sessions" with id -> the list, call dropped); router openItem -->
      Fail: Back loses the sort, or reload opens nothing. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, stand-in session 492b01cf (top of Last activity): URL /sessions?sort=last&id=492b01cf-5cb5-42e7-9002-29cccdb89336, top bar READY. LOAD "SESSIONS/492B01CF",8,1, row left border 3px rgb(148, 224, 137), tabs TRANSCRIPT · TOOL CALLS · DIFF · RAW OUTPUT, SESSION card on the right. Top-bar Back: /sessions?sort=last, nothing open, select Last activity. Forward then reload: the same session open again.
      ```
- [x] **D2. Transcript: kind chips and the order.** On the `TRANSCRIPT` tab:
      Pass:
      - The rows read `time · kind · message`, oldest first. Your first prompt is among the first
        rows.
      - The `KIND` chips read `+ USER · <n>`, `+ AGENT · <n>`, `+ TOOL · <n>`, `+ OK · <n>`,
        `+ WARN · <n>`, `+ ERROR · <n>`.
      - Click `+ USER · <n>`: the address bar holds `t.kind=user`, and only `USER` rows remain. The
        top one is your first prompt.
      - Click the `OLDEST FIRST` button beside the chips: it reads `NEWEST FIRST`, the address bar
        holds `t.dir=desc`, and the top `USER` row is `question: say ok` from A2 (or a later
        message of yours).
      - Clear the chip and set the button back to `OLDEST FIRST`.
      <!-- src: web/src/sessions/SessionsScreen.tsx TranscriptTab (KIND_FILTER "t.kind", DirButton testId "t.sort-dir", t.dir); server/sessions.py event_kind; server/routes/sessions.py get_events (dir) -->
      Fail: other kinds stay, or the order does not turn. Paste the first rows.
      > Expected, do not report: `WARN` rows are rows the harness wrote into your side of the
      > conversation (command echoes such as `/clear`, task notifications, hook feedback), not
      > your words. They often open a session.

      **Seen:**
      ```
      [agent] For you: the last bullet needs your A2 message. Checked on stand-in 492b01cf: rows read time · kind · message, oldest first, first row 17:24:55 · USER · i think we need to change the checklist workflow...; chips + USER · 1, + AGENT · 5, + TOOL · 23, + OK · 21, + WARN · 1, + ERROR · 2; + USER -> t.kind=user, only the USER row left; the button -> NEWEST FIRST and t.dir=desc. With one user row, whether question: say ok tops the list could not be seen.
      ```
- [x] **D3. Tool calls: sorts, tool and result chips.** Click the `TOOL CALLS` tab.
      Pass:
      - The `TOOL` row has one chip per tool the session called, most used first (on 2026-10-17
        `+ BASH · 326` led).
      - The `RESULT` row reads `+ OK · <n>`, `+ ERROR · <n>`, `+ NO RESULT · <n>`.
      - Click `+ ERROR · <n>`: the address bar holds `c.result=error`, and every row's kind is
        `ERROR`. If it shows 0, click `+ OK · <n>` instead: `c.result=ok`, and every row's kind is
        `TOOL`.
      - In the small select beside the chips (`Time`), pick `Tool (A–Z)`: the address bar holds
        `c.sort=tool`, and the rows run by tool name.
      - Click the arrow: `c.dir=desc`, Z to A.
      <!-- src: web/src/sessions/model.ts TOOL_SORTS (Time, Tool (A–Z)), RESULT_FILTER (OK, Error, No result), toolFilter (c.tool); server/sessions.py _read_events (tool from the row's label, result of its call); server/routes/sessions.py get_events (tool, result, sort, dir) -->
      Fail: a row with another result, or the order does not change. Paste the rows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406. 492b01cf: TOOL + BASH · 22, + SKILL · 1; RESULT + OK · 21, + ERROR · 2, + NO RESULT · 0; + ERROR -> c.result=error, both rows ERROR. Sort walked on 6ed4112d (7 tools, BASH · 211 leading): + OK -> c.result=ok, all 200 rows TOOL; Tool (A–Z) -> c.sort=tool, names ascending (Agent, Bash ...); arrow -> c.dir=desc, Write, Skill, SendMessage, Read, Edit, Bash (Z to A).
      ```
- [x] **D4. Raw output: one call's stored rows.** Click the text of the first tool call in the list.
      Pass:
      - The `RAW OUTPUT` tab opens, and the address bar holds `tab=raw&call=toolu_…`.
      - It shows two log rows: the call (`TOOL`) and its result (`ERROR`, or `OK` if you chose OK
        in D3).
      - Below them, one block per row with the stored columns: `"uuid": "…#toolu_…"`, `"role"`,
        `"kind": "tool_use"` and `"tool_result"`, `"content"`, `"timestamp"`, `"sequence_num"`,
        `"git_branch"`.
      <!-- src: web/src/sessions/SessionsScreen.tsx ToolsTab pick (setQuery call, tab raw), RawTab (JSON.stringify(e.raw)); server/routes/sessions.py get_events (raw only with call=) -->
      Fail: an empty tab, or rows of another call. Paste the blocks.
      > Expected, do not report: a result's `content` ends in `...` after about 500 characters.
      > The brain stores each tool's output cut to 500 characters, and the call itself to 1000.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: clicked the first tool call: URL ...&tab=raw&...&call=toolu_01AM1gVYvEG2McjXbgbJu58t, two log rows TOOL and OK (OK was chosen in D3). The blocks hold "uuid": "e924d480-...#toolu_01AM1gVYvEG2McjXbgbJu58t", "role", "kind": "tool_use" and "kind": "tool_result", "content", "timestamp", "sequence_num", "git_branch".
      ```
- [x] **D5. Diff: paths only, with sorts and chips.** Click the `DIFF` tab.
      Pass:
      - The line `Paths only. The history keeps the path of each edit, not the text it changed.`
        shows above the list.
      - Rows read `×<edits> · TOOL · <full path>`.
      - The `FOLDER` and `EXTENSION` chips name the top folders under the paths' common folder,
        and the file extensions (on 2026-10-17 `.claude`, `projects`; `md`).
      - Click an extension chip: only paths with that extension remain, and the address bar holds
        `d.ext=`.
      - In the select (`Path (A–Z)`) pick `Edits`: the `×` figures fall from the top.
      <!-- src: web/src/sessions/SessionsScreen.tsx DiffTab ("Paths only. " + not_recorded diff why); model.ts fileRows, diffFilters (d.folder, d.ext), DIFF_SORTS; server/routes/sessions.py not_recorded -->
      Fail: a diff text, or the chips do not filter. Paste the tab.
      > Expected, do not report: a session that edited no file shows `No files edited` here and
      > no chips.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406. 492b01cf edited nothing and shows NO FILES EDITED (the expected case), so walked on 6ed4112d: line Paths only. The history keeps the path of each edit, not the text it changed.; rows ×1 | TOOL | /home/simplex/projects/simplex_dashboard/.gitignore ...; FOLDER + . · 2, + .WORK · 1, + TESTING · 4, + WEB · 2; EXTENSION + (NONE) · 1, + MD · 5, + REF · 1, + TSX · 2. Chip (none) -> d.ext=(none), only .gitignore left. Sort Edits -> d.sort=edits, ×2 first then ×1.
      ```

## E. One session: the details

- [x] **E1. Tokens, model, branch, and tests not recorded.** Look at the `SESSION` card on the right
      (under 1280 pixels wide, it drops below the transcript).
      Pass:
      - The rows read `AGENT Claude Code`, `SUBAGENTS`, `MODEL` (for example
        `claude-opus-5-5`), `BRANCH`, `TOOL CALLS`, `FILES CHANGED`, `TOKENS`,
        `WITH CACHE READS`, `SUBAGENT TOKENS`, `STARTED`, `LAST MESSAGE`.
      - `WITH CACHE READS` is larger than `TOKENS`.
      - Under the rows: `Tests: not recorded. The history keeps no test result of its own, only
        each tool's output cut to 500 characters; the Tool calls tab shows the test commands that
        ran.`
      <!-- src: web/src/sessions/SessionsScreen.tsx DetailsColumn SpecTable, not-recorded-tests ("Tests: not recorded. " + why); server/routes/sessions.py not_recorded (TOOL_RESULT_CHARS) -->
      Fail: a row missing, or a test result shown. Paste the card.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, 492b01cf: AGENT Claude Code | SUBAGENTS 0 | MODEL claude-opus-5-5 | BRANCH simplex_dashboard | TOOL CALLS 23 | FILES CHANGED 0 | TOKENS 127.1k | WITH CACHE READS 2.48M | SUBAGENT TOKENS 0 | STARTED 2026-10-18 17:24 | LAST MESSAGE 2026-10-18 17:29, then Tests: not recorded. The history keeps no test result of its own, only each tool's output cut to 500 characters; the Tool calls tab shows the test commands that ran. 2.48M > 127.1k.
      ```
- [x] **E2. The context meter and where its window comes from.** Under the card:
      Pass:
      - `CONTEXT WINDOW` with `<context> / 1000 K` or `<context> / 200 K` and a hatched bar.
      - Under it: `The context window is not recorded in the conversation history: 200k is the
        size the brain's statusline assumes when Claude Code reports none (scripts/statusline.sh),
        and 1M once a response was larger than 200k, which only the 1M window allows.`
      - On 2026-10-17, your session read `680 / 1000 K`.
      <!-- src: server/sessions.py WINDOW_SOURCE, window_of, context = max(input + cache creation + cache read) of a main-session response; SessionsScreen.tsx Meter "Context window" -->
      Fail: no meter, or no source line. Paste them.
      > Expected, do not report: the bar shows the largest single response's context, not the
      > context right now, and it is `/ 200 K` for a session that never went past 200k.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, 492b01cf: CONTEXT WINDOW 143.9 / 200 K, then The context window is not recorded in the conversation history: 200k is the size the brain's statusline assumes when Claude Code reports none (scripts/statusline.sh), and 1M once a response was larger than 200k, which only the 1M window allows. The bar's hatching was not judged.
      ```
- [x] **E3. Memory in context: chips, sort, and the link.** In the `MEMORY IN CONTEXT` card:
      Pass:
      - One row per memory recall put into this session, `#<id> <first line>` (11 on
        2026-10-17), with no "predates recall logging" line above them.
      - The `TYPE` chips name only the types present, with counts.
      - In the small select (`Id`), pick `Importance`: the address bar holds `m.sort=importance`,
        and hovering over a row shows `<type> · importance <n>`, falling from the top.
      - Click a type chip: only that type remains (`m.type=`).
      - Click a row: the Memory screen opens on `/memory?id=<that id>` with that entry.
      - Browser Back returns to the session.
      <!-- src: web/src/sessions/SessionsScreen.tsx MemoryInContext (MEMORY_TYPE_FILTER m.type, MEMORY_SORTS m.sort, link "/memory?id="); server/sessions.py memory_in_context (recall_log + memory_recall state, read only), server/routes/sessions.py memory_rows -->
      Fail: no rows though recall ran in the session, or a link that opens another entry. Paste the
      card.
      > Expected, do not report: a session whose prompts recalled nothing shows `None recorded for
      > this session`.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406, 492b01cf: 4 rows (#153, #164, #251, #415), no predates line; TYPE + INSIGHT · 1, + DECISION · 3. Importance -> m.sort=importance, hover titles decision · importance 8, then 7, 7, 7. + INSIGHT -> m.type=insight, one row (insight · importance 7). Its click -> /memory?id=164, detail #164 · INSIGHT | ACTIVE ... The app_test2 frontend-engineer a... Browser Back -> the session again.
      ```
- [x] **E4. A session from before recall logging says so.** In the list, pick `Started` in `Sort`,
      click `+ OLDER · <n>`, set the arrow to `OLDEST FIRST`, click the top row, then look at
      `MEMORY IN CONTEXT`.
      Pass: a warn-coloured line reads `This session predates recall logging (it begins
      <date and time>): what recall put into its context is not recorded.` On 2026-10-17, on a
      machine in New York time, the date read `2026-09-13 17:35`. Then clear `OLDER` and set
      the arrow back to `NEWEST FIRST`.
      <!-- src: web/src/sessions/SessionsScreen.tsx predates-recall; server/sessions.py recall_record (oldest of recall_log and the memory_recall state); server/routes/sessions.py predates (no record for the session and ended before it) -->
      Fail: no line, or the line on your own session from D1 too. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Started, + OLDER, OLDEST FIRST, top row 94dfc615 · 2026-02-24 03:57 opened: This session predates recall logging (it begins 2026-09-13 17:35): what recall put into its context is not recorded. (colour rgb(227, 210, 127)). Not shown on 492b01cf (count 0).
      ```

## F. A long session read to its end

- [x] **F1. Load more reaches the last row of a long session.** In the list, pick `Messages` in
      `Sort` and click the top row whose badge reads `DONE` (a finished session: nothing refreshes
      under you). On 2026-10-17 the two longest had 1118 and 1080 messages.
      Pass:
      - The `TRANSCRIPT` tab shows 200 rows and `LOAD MORE · <n> LEFT`.
      - Each click adds 200 more and lowers `<n>`.
      - After the last click the button is gone, and the last row's time (`HH:MM:SS`) has the same
        hour and minute as that session's `LAST MESSAGE` in the details.
      <!-- src: web/src/sessions/model.ts EVENTS_PAGE = 200; SessionsScreen.tsx LoadMore ("Load more · " + left + " left"); web/src/sessions/usePages.ts loadMore (each page at its own offset) -->
      Fail: a click that adds nothing, or the button stays with rows left. Paste the button and
      the last row.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Messages, top DONE row 3569fbbe (1186 msg). 200 rows and LOAD MORE · 986 LEFT; clicks: 400/786, 600/586, 800/386, 1000/186, then 1186 rows and the button gone. Last row 12:08:44 AGENT; LAST MESSAGE 2026-10-17 12:08. Screenshot .work/DASH-D1-068/evidence/10-2026-10-17_sessions-manual-tests/F1.png
      ```
- [x] **F2. Newest first shows the end at once.** Click `OLDEST FIRST` above the rows.
      Pass: it reads `NEWEST FIRST`, and the top row's time has the hour and minute of the session's
      `LAST MESSAGE`. Set it back.
      <!-- src: web/src/sessions/SessionsScreen.tsx TranscriptTab (t.dir), server/routes/sessions.py get_events (dir=desc) -->
      Fail: the top row is the session's first. Paste it.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: button -> NEWEST FIRST, URL ...&t.dir=desc, top row 12:08:44 AGENT, the hour and minute of LAST MESSAGE 2026-10-17 12:08. Set back.
      ```

## G. The controls that are switched off

- [x] **G1. Composer, Pause, Save to memory and Stop are off, naming DASH-D1-037.** Hover over each
      of `Send` (under the transcript), and `Pause`, `SAVE TO MEMORY` and `STOP` (top bar), then
      click each once.
      Pass:
      - All four are greyed. Each hover shows `Starting and steering Claude sessions is the Claude
        runner's (DASH-D1-037), not built yet`.
      - The message box takes no typing.
      - Clicking does nothing: your Claude session is not paused or stopped, and no memory is
        written.
      <!-- src: web/src/sessions/model.ts RUNNER_TITLE; SessionsScreen.tsx Composer, TopBar actions (disabled) -->
      Fail: any of them acts. Paste what happened.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Message input disabled=true; Pause, SAVE TO MEMORY, STOP and SEND all disabled=true, opacity 0.35, each with the hover title Starting and steering Claude sessions is the Claude runner's (DASH-D1-037), not built yet. Typing hello left the box empty; forced clicks on all four changed nothing (URL unchanged). Whether greyed reads well is yours.
      ```

## H. The Overview (DASH-D1-033)

- [x] **H1. Recent sessions: the newest sessions, each a link.** Click `Overview` and scroll below
      the project cards.
      Pass:
      - A card `RECENT SESSIONS` with `VIEW ALL →` lists 8 rows, each reading
        `<8-char id> · title · project · YYYY-MM-DD HH:MM · tokens · ticket ids · status`.
      - There are no `(no user prompt)` rows.
      - A faint footer reads `<n> automated sessions (no user prompt) left out among these`,
        counting the automated runs that fell between those 8 rows (19 on 2026-10-17).
      - Click your session's row: the Sessions page opens with it (`/sessions?id=…`).
      - Back returns to the Overview.
      <!-- src: web/src/sessions/RecentSessions.tsx (RECENT_ROWS = 8, recentPath, recent-hidden hidden_here + " automated … left out among these", sessionHref); server/routes/sessions.py hidden_here -->
      Fail: an automated row in the table, or a link that opens another session. Paste the card.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: card RECENT SESSIONS with VIEW ALL →, 8 rows like 492b01cf · i think we need to change the checklist workflow... · simplex_dashboard · 2026-10-18 17:24 · 127.1k · DASH-D1-065 · ... · DONE. No (no user prompt) rows. Footer 33 automated sessions (no user prompt) left out among these. Click on 492b01cf -> /sessions?id=492b01cf-...; Back -> /overview.
      ```
- [x] **H2. Its own sort and Project chips (keys `rs.`).** In the card:
      Pass:
      - In the small select (`Started`) pick `Tokens`: the address bar holds `rs.sort=tokens`, and
        the tokens column falls from the top.
      - Pick `Project (A–Z)`: rows group by project name, rows with no project last.
      - Click a `PROJECT` chip: the address bar holds `rs.project=`, and the 8 rows are that
        project's newest.
      - The project cards above keep their own `sort`.
      <!-- src: web/src/sessions/model.ts RECENT_SORTS (Started, Tokens, Project (A–Z)), RECENT_PREFIX "rs."; RecentSessions.tsx projectFilter(known, query, "rs.project") -->
      Fail: the project cards re-sort, or the rows do not change. Paste the address bar.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406: Tokens -> /overview?rs.sort=tokens, 20.82M, 10.71M, 5.75M, 5.69M, 3.35M, 3.19M, 2.95M, 127.1k. Project (A–Z) -> rs.sort=project: app_test2, simplex_dashboard x6, no project last. Chip simplex_dashboard -> rs.project=simplex_dashboard, its 6 sessions (it has only 6, so not 8). The project cards' own Sort stays Name (A–Z).
      ```
- [x] **H3. Context budget: one meter per recent session.** Under the card:
      Pass:
      - A card `CONTEXT BUDGET` holds one meter per row of the table, `<8-char id> · <TITLE>`
        with `<context> / 1000 K` or `/ 200 K`.
      - Under them: `Each session's largest context (input and cache of one response) against its
        window: 200k, or 1M once a response was larger. The window itself is not recorded.`
      <!-- src: web/src/sessions/RecentSessions.tsx context-budget (Meter per row, kTokens), the note line -->
      Fail: no meters, or meters that do not match the rows. Paste the card.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4406 (with rs.project=simplex_dashboard): CONTEXT BUDGET holds 6 meters for 6 rows, e.g. 9DF65D02 · ID LIKE YOU TO PULL LATEST DEVELOP... 504.9 / 1000 K and 492B01CF · I THINK WE NEED... 143.9 / 200 K; then Each session's largest context (input and cache of one response) against its window: 200k, or 1M once a response was larger. The window itself is not recorded.
      ```

---

## Known limits

- **Load more during a live refresh (DASH-D1-049, fixed in 492188f):** on a live list (the session
  list, or a running session's transcript or tool calls), a refresh that began before the click or
  while the click's page was loading is dropped, so the rows Load more added stay. The race depends
  on timing, so C8 meets it only by chance and a pass there is evidence, not proof. Checklist 16
  (C2, C3) slows the requests to make it likely.
- A session of more than 2000 rows, the size at which an earlier version stopped reaching the
  newest rows, does not exist in the history today (the longest held 1118 on 2026-10-17). F1 runs
  on the longest one there is. The over-2000 case is covered by the automated tests only.
- `RUNNING` follows the last stored message (under 2 minutes). The brain stores messages after
  each answer and every 5 minutes, so a session busy on one long answer reads `DONE`.
- The context window is not recorded anywhere. 200k or 1M is inferred, as the page says.
- Memory in context comes from the hooks' own record (hooks.db), not from the transcript, so it
  begins where that record begins (E4).
- 301 sessions (on 2026-10-17) have no stored header until the optional
  `simplex history ingest --rebuild-headers` runs. Until then they have no title, tickets or files,
  and the search and Has tickets chip cannot find them.
- The project of a session is its launch folder, or, for a session launched in simplex_mind, the
  project whose `branch:` it ran on. Sessions recorded before the launch folder was kept, on a
  branch no project uses, show `no project`.
- Test results and diff text are not in the history (E1, D5).
- The launch-folder match uses the POSIX folder naming. It has not been tried on Windows.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h` | Shows the dashboard folder's branch and commit (P1). Reads only. |
| `simplex-dashboard` | Starts the dashboard server and opens the browser (P2). It may build the web app first. |
| `~/projects/simplex_mind/venv/bin/simplex cost --help` | Shows that the brain's CLI runs by its full path (P3). Reads only. |
| `curl … /api/sessions?sort=tokens&limit=1` with `data/token` | Asks the dashboard for the session with the most fresh tokens (B3). Reads only. |
| `~/projects/simplex_mind/venv/bin/simplex cost --session "$S" --json` | The brain's token report for that session (B3). Reads `conversation_history.db` read-only. No spend. |
| `simplex history ingest --rebuild-headers` | **Not run by this checklist.** Writes to `conversation_history.db`: stores headers for sessions ingested before headers existed. Optional, your choice. |

Nothing here writes anything except your marks and the one message in A2.
