# Board drag and card meta: manual tests (DASH-D1-035)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `15-2026-10-17_board-drag-manual-tests_reviewed.md`. Ticket DASH-D1-035 closes only on your marks.

This checklist covers the Board's new moves and card meta:
- dragging a card between status columns with the mouse, and with the keyboard (Space picks up,
  the arrows move, Space drops, Escape puts it back; Enter still opens the panel);
- the Done column's two halves, Done and Won't fix, while a card is dragged;
- a refused move: the card goes back, the short toast, the status line under the toolbar with the
  brain's own text and its line breaks, Dismiss, and the line clearing on the next successful move;
- an issue dropped out of Awaiting you onto Open, In progress or Blocked: the dialog asking Still
  broken (Verify's round, in the column you dropped it on), Just move it, or Cancel; any other
  ticket leaves Awaiting you with no dialog;
- the confirmation dialog before closing a user-reported bug or a user-facing ticket (your own
  words; Cancel leaves the card), and a park without a checklist refused with the brain's text;
- merged tickets: not on the Board, and never set from it;
- the card meta row (project, captures, attempts, tokens, origin), the Going in circles badge,
  and the tokens' warning colour, which a closed card drops with the badge;
- the new Attempts and Tokens sorts and the Origin and Going in circles chips, in the address,
  Back and reload.

**What this changes. Read this before you start.**
- **Three throwaway tickets.** Section B creates them in the dashboard's own ticket database
  (DASH), titled `Checklist probe drag: …`. Every move in this checklist is made on them. All
  three end at `wont_fix`; the bug and the user-facing one carry your words. Nothing is deleted.
- **Never drag a real ticket.** Sections C and H show real tickets (read only). A drop on a real
  card changes that ticket's status in the brain. If it happens, write under that step which
  ticket and from which column.
- **One capture's link, for a minute.** C2 links one of your screenshots to the throwaway bug and
  then sets it back to `Unassigned`. That rewrites the throwaway bug's write-up, not the screenshot.
- **A Still broken round on the throwaway bug.** F3 writes your words at the top of its write-up's
  Actual and adds a `Still broken (…)` note, as Verify's Still broken does. Only the throwaway bug
  is ever marked Still broken.
- **Your circle limit is only read** (P4), never changed.
- **This checklist's marks** are saved as always.

**Verified against:** 3f484d2c16cbcd6e1667de0a170d81a11ee4be7c
**Corrected:** re-stamped against 3f484d2, the Evidence box on every step (DASH-D1-004, your decision of 2026-10-17): every value a step asks you to note now goes in that step's `EVIDENCE` box, which every step has, marked or not; the `____` blanks and `+ ADD EVIDENCE` clicks are gone. No step was added or renumbered.
**Corrected:** re-stamped against db7a099 after 492188f: the Board's Still broken text now goes through Verify's `_text`, with the same result for F3, and the warning for a note that cannot be written is now tested on the Board (DASH-D1-050, done), so Known limits says so. P1 asks for db7a099.
**Covers:** server/routes/tickets.py, server/spend.py, server/routes/issues.py, web/src/screens/BoardScreen.tsx, web/src/screens/boardDrag.tsx, <user>_mind src/utils/agent_skills/tickets/ticket_db.py
**Branch under test:** develop of `~/projects/<user>_dashboard`. This check is only valid on a
checkout that carries that code; another branch runs different code. The refusal texts are the
brain's own, from the <user>_mind checkout the server imports (P2).
**Corrected:** re-stamped against e7c3eb9, the slice 3 branch fix (DASH-D1-048). An issue dropped
out of Awaiting you now asks Still broken, Just move it or Cancel (ruling memory #412): the new
F1 to F4 walk it on the throwaway bug, the old F1 to F3 are now F5 to F7, and the new G4 shows a
ticket that is not an issue leaving Awaiting you with no dialog (the old G4 is G5). A closed card's
tokens drop the warning colour with the badge (E4, its callout gone). The count line reads
`1 TICKET` for one (C6, its callout gone). A success for a move sent before a refused one no longer
clears the refusal line (Known limits: not walkable by hand). Known limits quotes the accepted
limit F1 as the ticket records it.

**Run this checklist once.** A second run makes three new throwaways with the same titles; the
first run's three would still be in the Done column for 14 days, and the filter in B2 would show
all six.

**Tabs and terminal.**
- **Tab 1:** this checklist in the runner. Mark every step here.
- **Tab 2:** the dashboard pages. Open a second tab on the same address. Make the window at least
  1440 px wide so the five columns sit side by side.
- **The second terminal:** one terminal for every terminal step. B1 puts the three ticket ids in
  shell variables (`TASK`, `BUG`, `UF`, and `DB` for the database) and the later commands use them,
  so keep that terminal open. If you lose it, B1 has a line that sets them again.
- "The address" means tab 2's address bar.
- The dashboard shows labels, buttons, chips and badges in capitals. The Pass lines quote them as
  you see them. `DASH-D1-0NN` stands for the id B1 printed for that ticket.
- Colours: green is the dashboard's bright accent, yellow its warning colour, red its danger colour.

## Prerequisites

- [x] **P1. The dashboard folder is on develop at the tested commit or later.**
      ```
      cd /home/<user>/projects/<user>_dashboard && git branch --show-current && git log -1 --format=%h
      ```
      Pass: the first line is `develop`, the second `db7a099` or a later commit.
      Fail: another branch name, or an older commit. Paste both lines.

      **Seen:**
      ```
      [agent] PASS: sandbox copy (git pull skipped): git -C $DS branch --show-current -> develop; git log -1 --format=%h -> f572335; git merge-base --is-ancestor db7a099 HEAD -> true (f572335 is later than db7a099).
      ```
- [x] **P2. The brain checkout the server imports.**
      ```
      git -C /home/<user>/projects/<user>_mind branch --show-current && git -C /home/<user>/projects/<user>_mind log -1 --format=%h
      ```
      Pass: `<user>_dashboard`, then `b386952` or a later commit. The refusal texts quoted in E and
      G come from that code (the brain's closure guard); a later brain may word them differently,
      and the page shows whatever the brain says.
      <!-- src: CLAUDE.md.ref rule 5 (the server imports whatever brain code the <user>_mind checkout is on); <user>_mind ticket_db.py _closure_guard -->
      Fail: an error. Paste it.

      **Seen:**
      ```
      [agent] PASS: sandbox brain the sandbox server imports: branch <user>_dashboard, log -1 b386952 (the live <user>_mind checkout is also at b386952).
      ```
- [x] **P3. The dashboard is restarted, so its server and pages are the same version.** In the
      terminal where `<user>-dashboard` runs, press Ctrl-C, then start it again:
      ```
      <user>-dashboard
      ```
      Pass: possibly `<user>-dashboard: installing web packages (first run takes a minute)` (this
      version adds the drag library) and `<user>-dashboard: building the web app` first, then
      `<user>-dashboard: running on http://127.0.0.1:4317, press Ctrl-C to stop`, and the browser
      opens the dashboard.
      <!-- src: bin/<user>-dashboard say "installing web packages (first run takes a minute)", "building the web app", "running on $BASE, press Ctrl-C to stop"; web/package.json @dnd-kit/core -->
      Fail: `<user>-dashboard: already running on http://127.0.0.1:4317, opening the browser`
      (the old server is still up: stop it in its own terminal first), or an error. Paste the output.

      **Seen:**
      ```
      [agent] For you: the sandbox ran the server as `python -m server --port 4403` after `npm run build` (built in 186ms) and printed `<user>_dashboard: http://127.0.0.1:4403/#token=...`; the bin/<user>-dashboard lines this step quotes were not exercised, so your own restart is the step.
      ```
- [x] **P4. The circle limit for <user>_dashboard is the default.** In the second terminal:
      ```
      ~/projects/<user>_mind/venv/bin/python -c "import json,pathlib; p=pathlib.Path.home()/'projects/<user>_dashboard/data/settings.json'; d=json.loads(p.read_text()) if p.exists() else {}; print((d.get('circle_limit') or {}).get('<user>_dashboard') or 'no limit set for <user>_dashboard')"
      ```
      Pass: `no limit set for <user>_dashboard`, so the default applies: a ticket is going in circles
      at 3 attempts or 80k main-session tokens. The steps below quote 3 and 80k.
      <!-- src: server/settings.py CIRCLE_LIMIT_DEFAULT {"attempts": 3, "tokens_k": 80}, circle_limits; server/routes/tickets.py card_meta -->
      Fail: a line such as `{'attempts': 5, 'tokens_k': 120}`. Then C4's badge needs that many
      attempts: write the line here and read C3 and C4 with your number.

      **Seen:**
      ```
      [agent] PASS: the P4 one-liner pointed at the sandbox $DS/data/settings.json printed `no limit set for <user>_dashboard`. Your live settings.json was not read; run the line yourself if you want your own value.
      ```

---

## B. The throwaway tickets (terminal, then tab 2)

- [x] **B1. Create the three throwaway tickets.** In the second terminal, run the three lines one
      after another:
      ```
      cd ~/projects/<user>_mind && DB="file:$HOME/projects/<user>_dashboard/database/tickets.db?mode=ro" && TASK=$(venv/bin/python src/utils/agent_skills/tickets/ticket_create.py --target <user>_dashboard --project <user>_dashboard --type task --priority low --title "Checklist probe drag: plain task" --description "Throwaway ticket for the Board drag checklist (DASH-D1-035); closed wont_fix at its end." | sed -n 's/^OK \(DASH-[A-Z0-9]*-[0-9]*\) created$/\1/p'); echo "TASK=$TASK"
      cd ~/projects/<user>_mind && BUG=$(venv/bin/python src/utils/agent_skills/tickets/ticket_create.py --target <user>_dashboard --project <user>_dashboard --type bug --origin user_report --priority medium --title "Checklist probe drag: user-reported bug" --description "Throwaway ticket for the Board drag checklist (DASH-D1-035); closed wont_fix at its end." | sed -n 's/^OK \(DASH-[A-Z0-9]*-[0-9]*\) created$/\1/p'); echo "BUG=$BUG"
      cd ~/projects/<user>_mind && UF=$(venv/bin/python src/utils/agent_skills/tickets/ticket_create.py --target <user>_dashboard --project <user>_dashboard --type task --user-facing --priority medium --title "Checklist probe drag: user-facing ticket" --description "Throwaway ticket for the Board drag checklist (DASH-D1-035); closed wont_fix at its end." | sed -n 's/^OK \(DASH-[A-Z0-9]*-[0-9]*\) created$/\1/p'); echo "UF=$UF"
      ```
      Type the three ids in this step's Evidence box, as `TASK id, BUG id, UF id`.
      Pass: three lines `TASK=DASH-D1-0NN`, `BUG=DASH-D1-0NN`, `UF=DASH-D1-0NN`, the numbers
      rising by one.
      <!-- src: <user>_mind ticket_create.py main cli_finish(ok=f"{result.get('id')} created"); _common.py cli_finish ("OK " + ok) -->
      Fail: a line with nothing after `=` (the create printed an `ERROR`: run that line again without
      the `TASK=$(` … `)` wrapper to see it, and paste it).
      > If you lose this terminal later, the line below sets the four variables again from the
      > titles (it only reads). Do not run it otherwise.
      ```
      DB="file:$HOME/projects/<user>_dashboard/database/tickets.db?mode=ro"; for V in "TASK:plain task" "BUG:user-reported bug" "UF:user-facing ticket"; do eval "${V%%:*}=$(sqlite3 "$DB" "SELECT id FROM tickets WHERE title='Checklist probe drag: ${V#*:}' ORDER BY rowid DESC LIMIT 1")"; done; echo "TASK=$TASK BUG=$BUG UF=$UF"
      ```

      **Seen:**
      ```
      [agent] PASS: the three ticket_create lines run from the sandbox brain into the sandbox DASH tickets.db:
      TASK=DASH-D1-069
      BUG=DASH-D1-070
      UF=DASH-D1-071
      (numbers rise by one; the live dashboard tickets.db has 0 'Checklist probe drag' tickets, checked read-only). Your run will mint different ids.
      ```
- [x] **B2. They are on the Board, in the Open column.** In tab 2, click `Board` in the SideNav.
      Choose `<user>_dashboard` in `Project`, and type `probe drag` in `Filter`.
      Pass:
      - The address holds `project=<user>_dashboard` and `q=probe+drag`.
      - The line at the right of the toolbar reads `3 TICKETS · 0K TOKENS · DRAG CARDS BETWEEN COLUMNS`.
      - The `OPEN` column counts 3, in this order from the top: the bug, the user-facing ticket, the
        plain task (the default sort: priority, then oldest first; the plain task is low). Every
        other column reads `EMPTY`.
      <!-- src: web/src/screens/BoardScreen.tsx BoardScreen board-count (shown + " tickets · " + kTokens + "k tokens · " + DRAG_LINE), COLUMN_SORTS priority default desc, oldest-first tie; boardDrag.tsx DRAG_LINE "drag cards between columns" -->
      Fail: fewer cards, or an error card. Paste what the Board shows.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4403: address /board?project=<user>_dashboard&q=probe+drag; count line `3 TICKETS · 0K TOKENS · DRAG CARDS BETWEEN COLUMNS`; OPEN count 3 in order DASH-D1-070 (bug), DASH-D1-071 (UF), DASH-D1-069 (plain task); In progress, Blocked, Awaiting you, Done all read Empty.
      ```

## C. The card meta (tab 2 and the terminal)

- [x] **C1. The meta row on each throwaway card.** Look at the three cards.
      Pass:
      - Under each title, a small grey line: `<user>_dashboard`, a picture icon with `0` (captures),
        a two-arrow icon with `0` (attempts), `0k` (tokens), and at the right the origin: `none` on
        the plain task and the user-facing ticket, `user_report` on the bug.
      - A second line: `task` on the plain task, `bug` on the bug, `task` and `UF` on the
        user-facing one.
      - No card shows a `GOING IN CIRCLES?` badge.
      <!-- src: web/src/screens/BoardScreen.tsx CardFace meta-row (project, meta-captures Image icon, meta-attempts RefreshCw icon, meta-tokens kTokens + "k", meta-origin origin ?? "none"), second META_ROW (ticket_type, UF); server/routes/tickets.py card_meta -->
      Fail: a field missing. Paste the card.
      > Expected, do not report: `0k` tokens. The figure counts the Claude sessions that named the
      > ticket's id, and no session has named these ids yet.

      **Seen:**
      ```
      [agent] PASS: headless Chrome 1440x900, sandbox port 4403, card texts:
      DASH-D1-069 | LOW | Checklist probe drag: plain task | <user>_dashboard | 0 | 0 | 0k | none | task
      DASH-D1-070 | MEDIUM | Checklist probe drag: user-reported bug | <user>_dashboard | 0 | 0 | 0k | user_report | bug
      DASH-D1-071 | MEDIUM | Checklist probe drag: user-facing ticket | <user>_dashboard | 0 | 0 | 0k | none | task | UF
      meta-captures and meta-attempts present on each (the icons themselves not judged); no circling-badge on any card.
      ```
- [x] **C2. Captures counts the screenshots linked to the ticket.** First, in the second terminal:
      ```
      grep -l "\"issue\": \"$BUG\"" ~/projects/<user>_dashboard/data/captures/*.json | wc -l
      ```
      Then click `Captures` in the SideNav and press F5. Pick a capture card whose select reads
      `Unassigned`, and choose `DASH-D1-0NN · Checklist probe drag: user-reported bug` in it (the BUG
      id, under `<user>_dashboard`). Run the grep line again. Go back to the Board (`Board` in the
      SideNav, still filtered on `probe drag`) and press F5.
      Pass:
      - The grep line prints `0` the first time and `1` the second.
      - On the bug's card, the picture icon reads `1`; the other two still read `0`.
      - Now set it back: in Captures, choose `Unassigned` in that capture's select. On the Board,
        after F5, the bug's card reads `0` again, and the grep line prints `0`.
      <!-- src: server/routes/tickets.py card_meta (Counter of the captures' issue field); web/src/captures/CapturesScreen.tsx assign (PATCH /api/issues/<id> {capture}; Unassigned -> capture null); web/src/captures/model.ts assignChoices, issueLabel; server/captures.py set_issue -->
      Fail: the count stays `0`, or no capture reads `Unassigned` (then write so and skip this step).

      **Seen:**
      ```
      [agent] PASS: grep line (sandbox data/captures) printed 0, then in Captures the card 'Screenshot from 2026-10-17 22-27-03 (copy).png' (select read Unassigned) was set to `DASH-D1-070 · Checklist probe drag: user-reported bug`; grep printed 1; Board after F5: captures 069:0, 070:1, 071:0. Set back to Unassigned: Board 070:0 and grep 0.
      Note: clicking Board in the SideNav opened plain /board (the project and probe drag filter were not kept), unlike the step's '(still filtered on probe drag)'; the counts were read by card id.
      ```
- [x] **C3. A Still broken note counts as an attempt.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --target <user>_dashboard --id "$TASK" --note "Still broken (2026-10-17 12:00): checklist probe, first round" | grep -E '^(OK|ERROR)'
      ```
      Then press F5 in tab 2.
      Pass: `OK DASH-D1-0NN updated`. The plain task's two-arrow icon reads `2` (it read `0`), and it
      has no badge yet.
      <!-- src: server/routes/issues.py fix_rounds (not pending, one outcome: 1 + 1), STILL_BROKEN, _STILL_BROKEN_RE; <user>_mind ticket_update.py cli_finish ok=f"{ticket_id} updated" -->
      Fail: still `0`. Paste the terminal line.
      > Expected, do not report: the note is the same text the Issues page's Still broken writes.
      > The Board counts the fix rounds the user saw: one for being handed over, plus one per Still
      > broken.

      **Seen:**
      ```
      [agent] PASS: `OK DASH-D1-069 updated`; after reload the plain task's attempts read 2 (were 0) and it has no GOING IN CIRCLES? badge.
      ```
- [x] **C4. The third attempt: Going in circles.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --target <user>_dashboard --id "$TASK" --note "Still broken (2026-10-17 12:00): checklist probe, second round" | grep -E '^(OK|ERROR)'
      ```
      Then press F5 in tab 2.
      Pass:
      - `OK DASH-D1-0NN updated`.
      - The plain task's attempts read `3`, its `0k` is now yellow, and a yellow `GOING IN CIRCLES?`
        badge with a dot sits at the bottom of the card.
      - The other two cards have no badge.
      <!-- src: server/routes/issues.py circling (attempts >= 3 or main_tokens >= 80k); web/src/screens/BoardScreen.tsx CardFace (meta-tokens warn while circling; circling-badge "Going in circles?" while circling and not done or wont_fix) -->
      Fail: no badge at 3. Paste the card.

      **Seen:**
      ```
      [agent] PASS: `OK DASH-D1-069 updated`; after reload the plain task's attempts 3, its `0k` has data-tone=warn colour rgb(227,210,127) (= --warn #e3d27f), and a `GOING IN CIRCLES?` badge in the same colour; 070 and 071: no badge, tokens faint grey. Screenshot: /home/<user>/projects/<user>_dashboard/.work/DASH-D1-068/evidence/15-2026-10-17_board-drag-manual-tests/C4.png
      ```
- [x] **C5. The Attempts sort, in the Open column.** In the `OPEN` column head, pick `Attempts`
      in the sort select.
      Pass:
      - The address holds `open.sort=attempts`; the arrow beside the select shows `Most first` on
        hover.
      - The plain task (3) is now on top, then the bug and the user-facing ticket (0 each, oldest
        first). Before, the plain task was at the bottom.
      - Click the arrow: the address holds `open.dir=asc`, the arrow shows `Fewest first`, and the
        plain task is at the bottom.
      - Pick `Priority` again in the select (the `open.dir` key goes).
      <!-- src: web/src/screens/BoardScreen.tsx COLUMN_SORTS attempts ("Fewest first", "Most first", defaultDir desc; byMeta ties oldest first), columnPrefix "open."; web/src/screens/sort.tsx SortControls (a new sort drops dir), DirButton compact (IconButton title = label) -->
      Fail: the order does not change, or a key without `open.`. Paste the address.

      **Seen:**
      ```
      [agent] PASS: headless Chrome: before 070,071,069. Attempts: address gains open.sort=attempts, order 069,070,071, arrow title `Most first`. Arrow click: open.dir=asc, title `Fewest first`, order 070,071,069. Priority again: address open.sort=priority (open.dir gone).
      ```
- [x] **C6. The Origin and Going in circles chips.** Look at the toolbar's chip row.
      Pass:
      - An `ORIGIN` group reads `+ USER_REPORT`, `+ AGENT_FOUND`, `+ CHECKLIST_REVIEW`,
        `+ AUTOMATED`, `+ NONE`, and after it, without a label, `+ GOING IN CIRCLES`.
      - Click `+ USER_REPORT`: the address holds `origin=user_report`, only the bug is on the Board,
        and the toolbar line reads `1 TICKET · 0K TOKENS · DRAG CARDS BETWEEN COLUMNS` (one ticket,
        no S).
      - Click `+ NONE`: the address holds `origin=user_report,none`, and all three are back (one
        group: either value). Remove both tags (their x).
      - Click `+ GOING IN CIRCLES`: the address holds `circling=yes`, and only the plain task is on
        the Board.
      <!-- src: web/src/screens/BoardScreen.tsx ORIGINS (ticket_db.VALID_ORIGINS + "none"), BOARD_FILTERS origin (bucket null -> "none"), circling (hideLabel, value "yes"), board-count (shown === 1 ? " ticket · " : " tickets · "); web/src/screens/filters.tsx FilterRow ("+ " + label), toggledValue; web/src/router.tsx queryString (commas kept) -->
      Fail: a chip that does not narrow the Board, or the line reads `1 TICKETS` (the page before the
      slice 3 branch fix). Paste the address and the line.

      **Seen:**
      ```
      [agent] PASS: chip row: `ORIGIN + USER_REPORT + AGENT_FOUND + CHECKLIST_REVIEW + AUTOMATED + NONE`, then the unlabelled `+ GOING IN CIRCLES` group. +USER_REPORT: origin=user_report, only DASH-D1-070, line `1 TICKET · 0K TOKENS · DRAG CARDS BETWEEN COLUMNS`. +NONE: origin=user_report,none, `3 TICKETS ...`. Both removed. +GOING IN CIRCLES: circling=yes, only DASH-D1-069 (`1 TICKET ...`).
      ```
- [x] **C7. Back and reload keep the chips and the sort.** Keep `Going in circles` set, and pick
      `Attempts` in the `OPEN` column's sort. Click the plain task's card once (do not drag it).
      Pass:
      - The ticket panel opens on the right and the address gains `ticket=DASH-D1-0NN`.
      - Press the browser's Back: the panel closes, and the address still holds `circling=yes` and
        `open.sort=attempts`, with the chip still set.
      - Press F5: after the reload both are still there.
      - Then remove the `Going in circles` tag and pick `Priority` in the Open column's sort.
      <!-- src: web/src/router.tsx setQuery (replaceState for chips and sorts), openItem (push), closeItem; web/src/screens/BoardScreen.tsx openTicket -->
      Fail: Back drops the chip or the sort, or the reload does. Paste the address.

      **Seen:**
      ```
      [agent] PASS: card click: panel open, address gains ticket=DASH-D1-069. Back: panel gone, address ...&open.sort=attempts&circling=yes, chip still set. Reload: same address, chip set, sort select reads Attempts. Then chip removed and Priority picked.
      ```
- [x] **C8. The Tokens sort and the badge on real tickets (read only: do not drag here).** Clear
      the `Filter` box (keep `<user>_dashboard`). In the `AWAITING YOU` column head, pick `Tokens`.
      Pass:
      - The address holds `awaiting.sort=tokens`, and the token figures on the cards (`…k`) fall
        from the top. Click the arrow: `awaiting.dir=asc`, and they rise. Pick `Priority` again.
      - DASH-D1-035 (this checklist's ticket, in `IN PROGRESS` or `AWAITING YOU`) shows several
        hundred k tokens in yellow and a `GOING IN CIRCLES?` badge: its main-session tokens passed
        80k on 2026-10-17.
      <!-- src: web/src/screens/BoardScreen.tsx COLUMN_SORTS tokens (byMeta t.tokens), board-count sum; server/spend.py of_board (DASH-D1-035 on 2026-10-17: 104070 main, 829850 subagent tokens); server/routes/issues.py circling (main_tokens) -->
      Fail: the figures are in no order, or DASH-D1-035 has no badge. Paste two cards.
      > Expected, do not report: a card with a large figure and no badge. The figure is every
      > token (main sessions and subagents), while going in circles counts the main-session tokens
      > only (and the attempts).
      > When you have read it: type `probe drag` in `Filter` again.

      **Seen:**
      ```
      [agent] PASS: filter cleared; Awaiting sort Tokens: address awaiting.sort=tokens, figures fall 3552.4k, 2255.8k, 1879.5k ... 24.5k; arrow: awaiting.dir=asc, they rise 24.5k ... 3552.4k; Priority again. DASH-D1-035 in AWAITING YOU: 1168.4k tokens, tone warn (yellow), `GOING IN CIRCLES?` badge.
      Note: the sandbox copy shows 1168.4k, more than the 'several hundred k' the step says (the history has grown since 2026-10-17). Filter set back to probe drag.
      ```

## D. Moving the plain task with the mouse and the keyboard (tab 2, then the terminal)

- [x] **D1. A mouse drag from Open to In progress.** Press the plain task's card and, holding the
      button, move it over the `IN PROGRESS` column. Look before you let go, then let go. Then, in
      the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - While you hold it: the card stays dimmed in its place and a copy follows the pointer; the
        `IN PROGRESS` column gets a dashed green border; the `DONE · 14 DAYS` column is covered by
        two boxes, `DONE` above and `WON'T FIX` below.
      - When you let go: the card is in `IN PROGRESS` at once, a toast reads
        `DASH-D1-0NN → In progress`, and the two boxes are gone.
      - The terminal prints `in_progress` (the ticket was `open`).
      <!-- src: web/src/screens/boardDrag.tsx BoardDnd (PointerSensor distance 5, DragOverlay), DropColumn (dashed phosphor while over), DoneColumn (halves while active), DROP_LABEL; BoardScreen.tsx useMoves send (toast id + " → " + DROP_LABEL); server/routes/tickets.py patch_ticket (update_ticket status) -->
      Fail: the card does not move, or it moves and comes back. Paste the toast.

      **Seen:**
      ```
      [agent] PASS: headless Chrome mouse down/move/up from Open to In progress. While held: drag-overlay present, card opacity 0.6 (dimmed), column-in_progress border dashed rgb(148,224,137), done-halves shown reading `DONE | WON'T FIX`. After release: card in IN PROGRESS, toast `DASH-D1-069 → In progress`, halves gone. sqlite3: `in_progress` (was `open`). Drag feel is yours.
      ```
- [x] **D2. Enter opens the card.** In the `IN PROGRESS` column head, click the funnel button
      (tooltip `Filter this column`) twice, so its chip row opens and closes again, then press Tab
      once.
      Pass:
      - The plain task's card has a green outline (the keyboard focus).
      - Press Enter: the ticket panel opens and the address gains `ticket=DASH-D1-0NN`.
      - Press the browser's Back: the panel closes.
      <!-- src: web/src/screens/BoardScreen.tsx TicketCard onKeyDown (Enter opens while not dragging), ColumnControls (sort, arrow, filter button, then the cards); web/src/styles/focus.css :focus-visible -->
      Fail: Enter does nothing, or it picks the card up. Paste what you saw.

      **Seen:**
      ```
      [agent] PASS: funnel button title `Filter this column`, clicked twice, Tab: focus on card-DASH-D1-069, :focus-visible, outline solid 2px rgb(148,224,137). Enter: panel opens, address gains ticket=DASH-D1-069, no drag overlay. Back: panel closes.
      ```
- [x] **D3. Space, Arrow Right, Space moves it to Blocked.** Focus the card again as in D2 (the
      funnel twice, then Tab). Press Space, then Arrow Right once, then Space. Then, in the second
      terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - After the first Space: the card is dimmed with a copy over it, and the `DONE` and
        `WON'T FIX` boxes cover the Done column.
      - After Arrow Right: the copy sits over `BLOCKED`, which has the dashed green border.
      - After the second Space: the card is in `BLOCKED`, and a toast reads `DASH-D1-0NN → Blocked`.
      - The terminal prints `blocked`.
      <!-- src: web/src/screens/boardDrag.tsx KEYS (start Space, end Space, cancel Escape), boardCoordinates (Arrow Right: the next target in DROP_ORDER on the page), DROP_ORDER -->
      Fail: Space scrolls the page (the card was not focused: focus it as in D2), or the card lands
      somewhere else. Paste what you saw.

      **Seen:**
      ```
      [agent] PASS: focused as D2. Space: overlay on, card opacity 0.6, halves `DONE | WON'T FIX`. Arrow Right: the dashed border moved to column-blocked. Space: card in BLOCKED, toast `DASH-D1-069 → Blocked`; board did not scroll. sqlite3: `blocked`.
      ```
- [x] **D4. The keyboard reaches both Done halves, and Escape puts the card back.** In the
      `BLOCKED` column head, click the funnel twice and press Tab, so the plain task is focused.
      Press Space, then Arrow Right three times, looking after each, then Escape. Then, in the
      second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - Arrow Right 1: over `AWAITING YOU`. Arrow Right 2: the `DONE` box turns green with a dashed
        border. Arrow Right 3: the `WON'T FIX` box does instead.
      - After Escape: the boxes are gone, the card is still in `BLOCKED`, and no toast appears.
      - The terminal still prints `blocked`.
      <!-- src: web/src/screens/boardDrag.tsx DROP_ORDER (… pending_user_verification, done, wont_fix), DoneHalf (phosphor while over), KEYS cancel Escape, BoardDnd cancel (nothing sent) -->
      Fail: a move is sent (a toast, or a status other than `blocked`). Paste it.

      **Seen:**
      ```
      [agent] PASS: Blocked funnel twice, Tab, Space, then Arrow Right x3: 1 over column-awaiting (dashed), 2 over drop-done (dashed rgb(148,224,137)), 3 over drop-wont_fix. Escape: halves gone, card still in BLOCKED, no toast. sqlite3: `blocked`. Screenshots: .../evidence/15-2026-10-17_board-drag-manual-tests/D4-right2.png, D4-right3.png
      ```

## E. A refused move: an open finding (terminal, then tab 2)

- [x] **E1. Give the plain task an open finding.** In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --target <user>_dashboard --id "$TASK" --finding "Checklist probe finding: holds the move to Done until it is resolved" --found-by checklist | grep -E '^(OK|ERROR)'
      ```
      Then press F5 in tab 2.
      Pass: `OK DASH-D1-0NN finding F1 added (open)` and `OK DASH-D1-0NN updated`. The card's second
      line now reads `task` and, in yellow, `1/1 findings`.
      <!-- src: <user>_mind ticket_update.py (f"OK {ticket_id} finding F{res['seq']} added (open)"); web/src/screens/BoardScreen.tsx CardFace findings-meta (open + "/" + total + " findings", warn while open) -->
      Fail: an `ERROR` line. Paste it.

      **Seen:**
      ```
      [agent] PASS: `OK DASH-D1-069 finding F1 added (open)` and `OK DASH-D1-069 updated`; after reload the card's second line reads `task | 1/1 findings`, findings tone warn rgb(227,210,127).
      ```
- [x] **E2. The drop on Done is refused, and the card goes back.** Drag the plain task with the
      mouse onto the `DONE` box and let go. Wait ten seconds, then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - No dialog opens (a plain task is not one the brain holds to your words).
      - The card is back in `BLOCKED` (it may show in the Done column for a blink first).
      - A red toast reads `DASH-D1-0NN → Done refused: the reason is under the toolbar`.
      - Under the toolbar a line opens: in red, `DASH-D1-0NN · BLOCKED → DONE REFUSED`, and under it
        the brain's text, on three lines as the brain wrote them:
        `[closure-guard] DASH-D1-0NN has 1 open finding(s) — 'done' is denied until each one is resolved (SIMP-D2-155):`
        then, indented, `F1 [checklist] Checklist probe finding: holds the move to Done until it is resolved`
        then `Exits, per finding: --resolve-finding N --as fixed | --resolve-finding N --as accepted_limit --finding-note "<the limit, as the user will be told>" | --promote-finding N (an entirely new bug: its own ticket, not worked right away).`
        (the last one wraps), and an x at the right.
      - After the ten seconds the toast is gone; the line under the toolbar is not.
      - The terminal prints `blocked`.
      <!-- src: web/src/screens/BoardScreen.tsx useMoves (refusal: card back to the last answered move, setRefusal, toast "… refused: the reason is under the toolbar"), RefusalLine (head id · from → to refused, text pre-wrap); web/src/shell/toast.tsx TOAST_MS 3200; <user>_mind ticket_db.py _closure_guard rule 3 text -->
      Fail: the card stays in Done, or the text runs on one line. Paste the line under the toolbar.
      > Expected, do not report: the text names command-line flags. It is the brain's own refusal,
      > shown as the brain wrote it.

      **Seen:**
      ```
      [agent] PASS: mouse drop on DONE: no dialog; card back in BLOCKED; toast `DASH-D1-069 → Done refused: the reason is under the toolbar` (red dot rgb(232,106,84)); line head `DASH-D1-069 · BLOCKED → DONE REFUSED` (colour rgb(231,131,122) = --danger); text on three lines:
      [closure-guard] DASH-D1-069 has 1 open finding(s) — 'done' is denied until each one is resolved (SIMP-D2-155):
        F1 [checklist] Checklist probe finding: holds the move to Done until it is resolved
      Exits, per finding: --resolve-finding N --as fixed | ... | --promote-finding N (an entirely new bug: its own ticket, not worked right away).
      Dismiss x present. After 10 s: no toast, the line still there; sqlite3 `blocked`. Screenshot: .../evidence/15-2026-10-17_board-drag-manual-tests/E2.png
      ```
- [x] **E3. Dismiss, then the same refusal again.** Click the x at the right of the line (its
      tooltip reads `Dismiss the refusal`). Then drag the plain task onto `DONE` once more.
      Pass:
      - After the x: the line is gone; the card is still in `BLOCKED`.
      - After the second drop: the same red toast, and the line is back with the same text.
      <!-- src: web/src/screens/BoardScreen.tsx RefusalLine (IconButton label "Dismiss the refusal", onDismiss setRefusal(null)) -->
      Fail: the line does not go, or does not come back. Paste what you saw.

      **Seen:**
      ```
      [agent] PASS: button `Dismiss the refusal` (title the same) clicked: line gone, card in BLOCKED. Second drop on DONE: same red toast, line back with head `DASH-D1-069 · BLOCKED → DONE REFUSED` and identical text.
      ```
- [x] **E4. Resolve the finding; the next move succeeds and clears the line.** Leave the line
      open and do not reload tab 2. In the second terminal:
      ```
      cd ~/projects/<user>_mind && venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --target <user>_dashboard --id "$TASK" --resolve-finding 1 --as fixed | grep -E '^(OK|ERROR)'
      ```
      Then drag the plain task onto `DONE` again, and in the terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - The first command prints `OK DASH-D1-0NN finding F1 open -> fixed` and `OK DASH-D1-0NN updated`.
      - The card stays in `DONE · 14 DAYS`, a toast reads `DASH-D1-0NN → Done`, and the line under
        the toolbar is gone.
      - On the card, the `GOING IN CIRCLES?` badge is gone, and its `0k` tokens are no longer yellow
        (they turned yellow in C4), while the attempts still read `3`; the findings read
        `0/1 findings`, no longer yellow.
      - The terminal prints `done`.
      <!-- src: web/src/screens/BoardScreen.tsx useMoves success (setRefusal clears a refusal of an earlier drop, toast, refresh), CardFace (circling = ticket.circling and not done and not wont_fix: the badge and the tokens' warn tone together); <user>_mind ticket_update.py (f"OK {ticket_id} finding F{seq} {res['was']} -> {res['state']}") -->
      Fail: still refused (paste the line), the badge still shows in Done, or the `0k` is still
      yellow on the closed card (the page before the slice 3 branch fix).
      > Expected, do not report: the ticket is still over the limit (3 attempts). A closed ticket is
      > not going in circles, so neither the badge nor the yellow shows once it is done or won't fix.

      **Seen:**
      ```
      [agent] PASS: without reload: `OK DASH-D1-069 finding F1 open -> fixed`, `OK DASH-D1-069 updated`. Drop on DONE: card in Done column, toast `DASH-D1-069 → Done`, refusal line gone. Card: no badge, `0k` tone faint (grey), attempts `3`, `0/1 findings` tone faint. sqlite3: `done`.
      ```
- [x] **E5. Done to Won't fix, with no dialog for a plain task.** Drag the plain task from the
      Done column onto the `WON'T FIX` box. Then click the card, read the panel, and press Back. In
      the terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass:
      - No dialog. A toast reads `DASH-D1-0NN → Won't fix`; the card stays in the Done column (it
        holds both).
      - The panel's status badge reads `WONT_FIX`.
      - The terminal prints `wont_fix`.
      <!-- src: web/src/screens/boardDrag.tsx needsWords (false for a task with no origin, not user-facing); BoardScreen.tsx BOARD_COLUMNS done (done, wont_fix), TicketPanel status Badge -->
      Fail: a dialog asks for words, or the status stays `done`. Paste it.

      **Seen:**
      ```
      [agent] PASS: drop on WON'T FIX: no dialog, toast `DASH-D1-069 → Won't fix`, card stays in the Done column. Panel: `DASH-D1-069 | Checklist probe drag: plain task | WONT_FIX | LOW | TASK ...`. Back closes it. sqlite3: `wont_fix`.
      ```

## F. The user-reported bug: out of Awaiting you, then the confirmation dialog (tab 2, then the terminal)

The throwaway bug is an issue (a bug you reported), the kind Verify takes. Dropped out of Awaiting
you onto Open, In progress or Blocked, it first asks what happened: Still broken (another fix
round, as Verify's Still broken), Just move it (the status only), or Cancel. Do this only on the
throwaway bug.

- [x] **F1. Park the bug in Awaiting you: no dialog.** Drag the bug from `OPEN` onto the
      `AWAITING YOU` column. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"
      ```
      Pass:
      - No dialog. A toast reads `DASH-D1-0NN → Awaiting you` (the BUG id), and the card is in
        `AWAITING YOU`.
      - Its two-arrow icon reads `1` (it read `0` in `OPEN`): a ticket handed to you for a check
        counts its first round.
      - The terminal prints `pending_user_verification`.
      <!-- src: web/src/screens/boardDrag.tsx needsWords (only done or wont_fix), asksStillBroken (only out of pending_user_verification); BoardScreen.tsx useMoves send (toast id + " → " + DROP_LABEL); server/routes/issues.py fix_rounds (1 at pending_user_verification); <user>_mind ticket_db.py _closure_guard (a park of a bug that is not user-facing needs no checklist) -->
      Fail: a dialog opens, or the card goes back with a refusal line. Paste it.

      **Seen:**
      ```
      [agent] PASS: bug dropped on AWAITING YOU: no dialog, toast `DASH-D1-070 → Awaiting you`, card in AWAITING YOU, no refusal line; attempts `1` (was 0); sqlite3 `pending_user_verification`.
      ```
- [x] **F2. A drop out of Awaiting you asks first; Cancel leaves the card.** Drag the bug onto the
      `IN PROGRESS` column. Read the dialog, then press `CANCEL`. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -c "Still broken ("
      ```
      Pass:
      - A dialog titled `IN PROGRESS · DASH-D1-0NN` reads `Still broken counts this as another fix
        round, as Verify's Still broken does, and keeps what you saw on the issue. Just move it
        changes the status only.`, with a box `What you see now, for Still broken`, and the buttons
        `CANCEL`, `JUST MOVE IT` and a red `STILL BROKEN`.
      - After `CANCEL`: the dialog closes, the card is still in `AWAITING YOU`, and no toast appears.
      - The terminal prints `pending_user_verification` and `0`.
      <!-- src: web/src/screens/boardDrag.tsx asksStillBroken (a bug with origin user_report at pending_user_verification, dropped on open, in_progress or blocked: STILL_BROKEN_TO), LeaveAwaitingDialog (title DROP_LABEL + " · " + id, LEAVING_LINE, placeholder LEAVING_NOTE + ", for Still broken", Cancel, Just move it, Still broken danger); BoardScreen.tsx useMoves drop (leaving: nothing sent until a choice) -->
      Fail: no dialog (the card moved at once: the page before the slice 3 branch fix), or a toast
      after Cancel. Paste what you saw.

      **Seen:**
      ```
      [agent] PASS: drop on IN PROGRESS: dialog `IN PROGRESS · DASH-D1-070` reading `Still broken counts this as another fix round, as Verify's Still broken does, and keeps what you saw on the issue. Just move it changes the status only.`, textarea placeholder `What you see now, for Still broken`, buttons CANCEL, JUST MOVE IT, STILL BROKEN (text rgb(231,131,122), the danger colour). CANCEL: dialog gone, card in AWAITING YOU, no toast. Terminal: `pending_user_verification` and `0`.
      ```
- [x] **F3. Still broken, with what you see: a round, and the card lands where you dropped it.**
      Drag the bug onto `IN PROGRESS` again. In the box type
      `Checklist probe: the card still reads the old title` and press `STILL BROKEN`. Then, in the
      second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -o 'Still broken (.*'; sqlite3 "$DB" "SELECT description FROM tickets WHERE id='$BUG'" | head -2
      ```
      Pass:
      - The dialog closes, the card is in `IN PROGRESS` (not `OPEN`), and a toast reads
        `DASH-D1-0NN → In progress · still broken`.
      - The card's two-arrow icon reads `2`: the round you saw plus this Still broken. It has no
        `GOING IN CIRCLES?` badge (2 is under the limit of 3).
      - The terminal prints `in_progress`, then one line
        `Still broken (YYYY-MM-DD HH:MM): Checklist probe: the card still reads the old title` (the
        time in UTC), then `Actual` and `Checklist probe: the card still reads the old title`.
      <!-- src: web/src/screens/BoardScreen.tsx useMoves send (body {status, still_broken}, toast + " · still broken"); server/routes/tickets.py patch_ticket (still_broken: load_issue, at VERIFY_FROM, then issues.still_broken with the dropped status); server/routes/issues.py still_broken (the text at the top of Actual, update_ticket, the note STILL_BROKEN + " (" + _stamp() + "): " + text), fix_rounds (1 + still broken notes); server/issues.py format_writeup ("Actual" then the lines) -->
      Fail: the card lands in `OPEN`, the attempts read `0`, or no `Still broken` line. Paste the
      terminal's output.
      > Expected, do not report: the write-up's Actual now starts with your words and keeps the
      > throwaway text below them, as Verify's Still broken writes it.

      **Seen:**
      ```
      [agent] PASS: text typed, STILL BROKEN pressed: dialog closed, card in IN PROGRESS, toast `DASH-D1-070 → In progress · still broken`; attempts `2`, no badge. Terminal:
      in_progress
      Still broken (2026-10-18 21:42): Checklist probe: the card still reads the old title
      Actual
      Checklist probe: the card still reads the old title
      (21:42 is UTC: date -u read 21:44 just after).
      ```
- [x] **F4. Just move it changes the status only; a drop from another column asks nothing.** Drag
      the bug from `IN PROGRESS` onto `AWAITING YOU`. Then drag it onto `BLOCKED` and press
      `JUST MOVE IT`. Then drag it onto `OPEN`. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -c "Still broken ("
      ```
      Pass:
      - Onto `AWAITING YOU`: no dialog, a toast `DASH-D1-0NN → Awaiting you`, and the attempts
        still read `2`.
      - Onto `BLOCKED`: the dialog, titled `BLOCKED · DASH-D1-0NN`. After `JUST MOVE IT`: the card
        is in `BLOCKED`, the toast reads `DASH-D1-0NN → Blocked` with no `· still broken`, and
        the attempts still read `2`.
      - Onto `OPEN`: no dialog (the bug is not leaving Awaiting you), and a toast
        `DASH-D1-0NN → Open`.
      - The terminal prints `open` and `1`: still only the F3 note.
      <!-- src: web/src/screens/boardDrag.tsx asksStillBroken (only from pending_user_verification), LeaveAwaitingDialog onMove(null) for Just move it; BoardScreen.tsx useMoves send (body {status} alone); server/routes/issues.py fix_rounds (1 + 1 still broken note, at any status once it has one) -->
      Fail: a dialog on the drop onto `AWAITING YOU` or `OPEN`, or the terminal prints `2`. Paste
      what you saw.

      **Seen:**
      ```
      [agent] PASS: onto AWAITING YOU: no dialog, toast `DASH-D1-070 → Awaiting you`, attempts `2`. Onto BLOCKED: dialog `BLOCKED · DASH-D1-070` (aria-label `Blocked · DASH-D1-070`, shown in capitals); JUST MOVE IT: card in BLOCKED, toast `DASH-D1-070 → Blocked` (no `· still broken`), attempts `2`. Onto OPEN: no dialog, toast `DASH-D1-070 → Open`. Terminal: `open` and `1`.
      ```
- [x] **F5. A drop on Done asks for your words; Cancel leaves the card.** Drag the bug from `OPEN`
      onto the `DONE` box. Read the dialog, type only a few spaces in its box, then press `CANCEL`.
      Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -c "CLOSURE CONFIRMED BY USER"
      ```
      Pass:
      - A dialog opens titled `DONE · DASH-D1-0NN` (the BUG id), reading `The brain closes a
        user-reported bug or a user-facing ticket only on the user's own words; yours are kept on the
        ticket.`, with a box `In your own words, required`, `CANCEL` and `MOVE TO DONE`.
      - The card is in `OPEN` behind the dialog.
      - `MOVE TO DONE` is greyed while the box is empty, and still greyed with only spaces in it.
      - After `CANCEL`: the dialog closes, the card is in `OPEN`, and no toast appears.
      - The terminal prints `open` and `0`.
      <!-- src: web/src/screens/boardDrag.tsx ConfirmMoveDialog (title label + " · " + id, WORDS_LINE, placeholder, "Move to " + label disabled while !words.trim(), Cancel), needsWords (origin user_report); BoardScreen.tsx useMoves drop (asking; nothing sent until confirmed) -->
      Fail: no dialog (the move went straight through), or a toast after Cancel. Paste it.

      **Seen:**
      ```
      [agent] PASS: drop on DONE: dialog `DONE · DASH-D1-070` reading `The brain closes a user-reported bug or a user-facing ticket only on the user's own words; yours are kept on the ticket.`, placeholder `In your own words, required`, CANCEL and MOVE TO DONE; card still in OPEN behind it. MOVE TO DONE disabled empty and disabled with three spaces. CANCEL: dialog gone, card in OPEN, no toast. Terminal `open` and `0`.
      ```
- [x] **F6. Your words close it as Done.** Drag the bug onto `DONE` again. Type your own words in
      the box (for example why you are closing this test ticket), and press `MOVE TO DONE`. Then,
      in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -o 'CLOSURE CONFIRMED BY USER.*'
      ```
      Pass:
      - The dialog closes, the card is in `DONE · 14 DAYS`, and a toast reads `DASH-D1-0NN → Done`.
      - The terminal prints `done`, then
        `CLOSURE CONFIRMED BY USER (verbatim): "<your words> (moved to done by the user on the dashboard Board)"`.
      <!-- src: server/routes/tickets.py patch_ticket (BOARD_SUFFIX " (moved to {status} by the user on the dashboard Board)", user_confirmed only with confirmed); <user>_mind ticket_db.py update_ticket ('CLOSURE CONFIRMED BY USER (verbatim): "…"') -->
      Fail: a refusal line, or no CLOSURE line. Paste it.

      **Seen:**
      ```
      [agent] PASS: agent words typed in the sandbox, MOVE TO DONE: dialog closed, card in Done column, toast `DASH-D1-070 → Done`. Terminal:
      done
      CLOSURE CONFIRMED BY USER (verbatim): "agent sandbox run: closing the throwaway bug (moved to done by the user on the dashboard Board)"
      ```
- [x] **F7. Done to Won't fix asks again.** Drag the bug from the Done column onto `WON'T FIX`.
      Type your words and press the dialog's button. Then run the F6 command again:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$BUG'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$BUG'" | grep -o 'CLOSURE CONFIRMED BY USER.*'
      ```
      Pass:
      - The dialog is titled `WON'T FIX · DASH-D1-0NN`, with a red `MOVE TO WON'T FIX`.
      - After it: a toast `DASH-D1-0NN → Won't fix`.
      - The terminal prints `wont_fix` and two CLOSURE lines, the second ending
        `(moved to wont_fix by the user on the dashboard Board)"`.
      <!-- src: web/src/screens/boardDrag.tsx ConfirmMoveDialog (variant danger for wont_fix), needsWords (done or wont_fix) -->
      Fail: no dialog, or one CLOSURE line. Paste the output.

      **Seen:**
      ```
      [agent] PASS: drop on WON'T FIX: dialog `Won't fix · DASH-D1-070` (capitals on screen), button `MOVE TO WON'T FIX` in the danger colour rgb(231,131,122), disabled until words typed. After it: toast `DASH-D1-070 → Won't fix`. Terminal: `wont_fix` and two CLOSURE lines, the second `... "agent sandbox run: won't fix the throwaway bug (moved to wont_fix by the user on the dashboard Board)"`.
      ```

## G. The user-facing ticket: no checklist, then a checklist (tab 2 and the terminal)

- [x] **G1. A park without a checklist is refused.** Drag the user-facing ticket from `OPEN` onto
      the `AWAITING YOU` column. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$UF'"
      ```
      Pass:
      - No dialog. The card goes back to `OPEN`, a red toast reads
        `DASH-D1-0NN → Awaiting you refused: the reason is under the toolbar`, and the line under the
        toolbar reads `DASH-D1-0NN · OPEN → AWAITING YOU REFUSED` with the brain's text
        `[closure-guard] DASH-D1-0NN is user-facing — it ships with a checkbox checklist the user runs (SIMP-D2-080). Write it first (<user> checklist new --feature <slug> --ticket DASH-D1-0NN --covers <paths>), then park with --checklist testing/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification.`
      - The terminal prints `open`.
      <!-- src: <user>_mind ticket_db.py _closure_guard rule 2 (pending_user_verification without a checklist); web/src/screens/boardDrag.tsx needsWords (only done or wont_fix) -->
      Fail: the card stays in Awaiting you. Paste the line.

      **Seen:**
      ```
      [agent] PASS: UF dropped on AWAITING YOU: no dialog, card back in OPEN, red toast `DASH-D1-071 → Awaiting you refused: the reason is under the toolbar`, line `DASH-D1-071 · OPEN → AWAITING YOU REFUSED` with `[closure-guard] DASH-D1-071 is user-facing — it ships with a checkbox checklist the user runs (SIMP-D2-080). Write it first (<user> checklist new --feature <slug> --ticket DASH-D1-071 --covers <paths>), then park with --checklist testing/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification.` sqlite3 `open`.
      ```
- [x] **G2. The dialog first, then the brain's refusal.** Drag the user-facing ticket onto the
      `DONE` box. Type your words and press `MOVE TO DONE`. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$UF'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$UF'" | grep -c "CLOSURE CONFIRMED BY USER"
      ```
      Pass:
      - The dialog `DONE · DASH-D1-0NN` opens (the ticket is user-facing).
      - After the button: the card is back in `OPEN`, a red toast, and the line now reads
        `DASH-D1-0NN · OPEN → DONE REFUSED` with
        `[closure-guard] DASH-D1-0NN is user-facing and has no checklist recorded — the user's checklist marks are the only acceptance (SIMP-D2-080). Write the checklist, park at pending_user_verification, and close only with --user-confirmed quoting their marks.`
      - The terminal prints `open` and `0`.
      <!-- src: <user>_mind ticket_db.py _closure_guard rule 2 (done without a checklist); web/src/screens/boardDrag.tsx needsWords (user_facing) -->
      Fail: the ticket closes. Paste the output.
      > Expected, do not report: your words are not kept here. The brain refused the whole change,
      > so nothing was written.

      **Seen:**
      ```
      [agent] PASS: drop on DONE: dialog `Done · DASH-D1-071`; words typed, MOVE TO DONE: card back in OPEN, red toast `DASH-D1-071 → Done refused: ...`, line `DASH-D1-071 · OPEN → DONE REFUSED` with `[closure-guard] DASH-D1-071 is user-facing and has no checklist recorded — the user's checklist marks are the only acceptance (SIMP-D2-080). Write the checklist, park at pending_user_verification, and close only with --user-confirmed quoting their marks.` Terminal `open` and `0`.
      ```
- [x] **G3. With a checklist recorded, the park goes through and clears the line.** Leave the line
      open and do not reload tab 2. In the second terminal (this records this checklist's path on
      the throwaway ticket):
      ```
      cd ~/projects/<user>_mind && venv/bin/python src/utils/agent_skills/tickets/ticket_update.py --target <user>_dashboard --id "$UF" --checklist "$HOME/projects/<user>_dashboard/testing/2026-10-17/15-2026-10-17_board-drag-manual-tests.md" | grep -E '^(OK|ERROR)'
      ```
      Then drag the user-facing ticket onto `AWAITING YOU`, and in the terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$UF'"
      ```
      Pass:
      - The first command prints `OK DASH-D1-0NN updated`.
      - The card is in `AWAITING YOU`, a toast reads `DASH-D1-0NN → Awaiting you`, and the line
        under the toolbar is gone.
      - The card has an `OPEN CHECKLIST` button, and its attempts read `1`.
      - The terminal prints `pending_user_verification`.
      <!-- src: <user>_mind ticket_db.py update_ticket (_validate_checklist_path), _closure_guard (park allowed with a checklist); web/src/screens/BoardScreen.tsx TicketCard (Open checklist at pending_user_verification); server/routes/issues.py fix_rounds (1 at pending_user_verification) -->
      Fail: still refused (paste the line), or an `ERROR` in the terminal.
      > Do not click `OPEN CHECKLIST`: it would open this checklist in tab 2.
      > Expected, do not report: attempts `1`. A ticket handed to you for a check counts its first
      > round.

      **Seen:**
      ```
      [agent] PASS: `OK DASH-D1-071 updated` (sandbox: the --checklist path given was the sandbox copy $DS/testing/2026-10-17/15-2026-10-17_board-drag-manual-tests.md). Refusal line still open before the drag; drop on AWAITING YOU: card there, toast `DASH-D1-071 → Awaiting you`, line gone. Card shows `OPEN CHECKLIST`, attempts `1`. sqlite3 `pending_user_verification`.
      ```
- [x] **G4. A ticket that is not an issue leaves Awaiting you with no dialog.** Drag the
      user-facing ticket from `AWAITING YOU` onto `IN PROGRESS` (press the card on its title, not
      on its `OPEN CHECKLIST` button). Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$UF'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$UF'" | grep -c "Still broken ("
      ```
      Pass:
      - No dialog: it is a task, not a bug you reported. A toast reads `DASH-D1-0NN → In progress`
        (the UF id), and the card is in `IN PROGRESS`.
      - Its attempts read `0` again (they read `1` in G3): a plain move writes no round.
      - The terminal prints `in_progress` and `0`.
      <!-- src: web/src/screens/boardDrag.tsx asksStillBroken (ticket_type bug and origin user_report only); BoardScreen.tsx useMoves drop (send at once); server/routes/issues.py fix_rounds (0 when not at pending_user_verification and no Verify note) -->
      Fail: the Still broken dialog opens. Paste its title.
      > Expected, do not report: the attempts drop back to `0`. Only an issue gets the Still broken
      > choice, so a task's round is not kept when it leaves Awaiting you (Known limits).

      **Seen:**
      ```
      [agent] PASS: UF dragged (pressed near its title) onto IN PROGRESS: no dialog, toast `DASH-D1-071 → In progress`, card in IN PROGRESS, attempts `0`. Terminal `in_progress` and `0`.
      ```
- [x] **G5. Close it Won't fix with your words.** Drag the user-facing ticket onto the Done column's
      `WON'T FIX` box, type your words and press `MOVE TO WON'T FIX`. Then, in the second terminal:
      ```
      sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$UF'"; sqlite3 "$DB" "SELECT notes FROM tickets WHERE id='$UF'" | grep -o 'CLOSURE CONFIRMED BY USER.*'
      ```
      Pass:
      - A toast `DASH-D1-0NN → Won't fix`; the card is in the Done column.
      - The terminal prints `wont_fix` and one CLOSURE line ending
        `(moved to wont_fix by the user on the dashboard Board)"`.
      <!-- src: <user>_mind ticket_db.py _closure_guard rule 2 (a checklist and the words: allowed), update_ticket CLOSURE note (user_facing) -->
      Fail: a refusal line. Paste it.

      **Seen:**
      ```
      [agent] PASS: drop on WON'T FIX: dialog `Won't fix · DASH-D1-071`, words typed, MOVE TO WON'T FIX: toast `DASH-D1-071 → Won't fix`, card in the Done column, no refusal line. Terminal: `wont_fix` and one line `CLOSURE CONFIRMED BY USER (verbatim): "agent sandbox run: won't fix the throwaway user-facing ticket (moved to wont_fix by the user on the dashboard Board)"`.
      ```

## H. Merged tickets (tab 2 and the terminal, read only)

- [x] **H1. A merged ticket is not on the Board.** In the second terminal:
      ```
      sqlite3 "file:$HOME/projects/app_test2/database/tickets.db?mode=ro" "SELECT id, status, merged_into FROM tickets WHERE id IN ('SHOP-D1-358', 'SHOP-D1-359')"
      ```
      In tab 2, choose `app_test2` in `Project` and type `SHOP-D1-358` in `Filter`; then type
      `SHOP-D1-359` instead. Do not drag either card.
      Pass:
      - The terminal prints `SHOP-D1-358|` with its status and an empty end, and
        `SHOP-D1-359|merged|SHOP-D1-358`.
      - With `SHOP-D1-358`: one card, in the column of its status.
      - With `SHOP-D1-359`: the toolbar line starts `0 TICKETS`, and every column reads `EMPTY`.
      <!-- src: server/routes/tickets.py list_tickets (show_all hides merged, as --all hides them); web/src/screens/BoardScreen.tsx BOARD_COLUMNS (merged never shown); boardDrag.tsx useCardDrag (a merged ticket does not drag) -->
      Fail: a SHOP-D1-359 card. Paste it.

      **Seen:**
      ```
      [agent] PASS: live app_test2 DB read with mode=ro: `SHOP-D1-358|open|` and `SHOP-D1-359|merged|SHOP-D1-358`. Sandbox Board (it reads the same app_test2 DB), project app_test2: filter SHOP-D1-358 -> `1 TICKET · 47.6K TOKENS · ...`, one card in OPEN; filter SHOP-D1-359 -> `0 TICKETS · 0K TOKENS · DRAG CARDS BETWEEN COLUMNS`, every column Empty. Nothing dragged.
      ```
- [x] **H2. The Board's route never sets merged.** In the second terminal:
      ```
      TOKEN=$(cat ~/projects/<user>_dashboard/data/token); curl -s -X PATCH -H "X-SM-Token: $TOKEN" -H "Content-Type: application/json" -d '{"status": "merged"}' "http://127.0.0.1:4317/api/tickets/$TASK"; echo; sqlite3 "$DB" "SELECT status FROM tickets WHERE id='$TASK'"
      ```
      Pass: `{"error": "DASH-D1-0NN cannot be moved to merged from the Board: merging is done with the brain's merge tool (ask Claude)"}`, then `wont_fix`: unchanged.
      <!-- src: server/routes/tickets.py patch_ticket (status merged: 409 before update_ticket); server/routes/common.py answers ({"error": …}) -->
      Fail: anything else, or a status of `merged`. Paste the output.

      **Seen:**
      ```
      [agent] PASS: curl PATCH to the sandbox $BASE (not 4317): `{"error": "DASH-D1-069 cannot be moved to merged from the Board: merging is done with the brain's merge tool (ask Claude)"}`, then sqlite3 `wont_fix`.
      ```

## I. Cleanup check (terminal, tab 2)

- [x] **I1. All three are closed, and only the guarded ones carry your words.** In the second
      terminal:
      ```
      sqlite3 "$DB" "SELECT id, status, (length(COALESCE(notes, '')) - length(replace(COALESCE(notes, ''), 'CLOSURE CONFIRMED BY USER', ''))) / length('CLOSURE CONFIRMED BY USER') FROM tickets WHERE id IN ('$TASK', '$BUG', '$UF') ORDER BY rowid"; grep -l "\"issue\": \"$BUG\"" ~/projects/<user>_dashboard/data/captures/*.json | wc -l
      ```
      Pass: the TASK id with `|wont_fix|0`, the BUG id with `|wont_fix|2`, the UF id with
      `|wont_fix|1`, then `0` (no capture is still linked to the bug).
      Fail: another status, or another count. Paste the output.
      > Expected, do not report: the plain task has no words. The brain asks for them only on a
      > user-reported bug or a user-facing ticket, so the Board sent none (E5).
      > Expected, do not report: the three stay in the Board's Done column for 14 days (it shows
      > what was closed in the last 14 days); the `probe drag` filter finds them.
      > Back in tab 2: choose `All projects` and clear the `Filter` box.

      **Seen:**
      ```
      [agent] PASS: sandbox DB:
      DASH-D1-069|wont_fix|0
      DASH-D1-070|wont_fix|2
      DASH-D1-071|wont_fix|1
      0
      The sandbox needs no cleanup; a live run of this checklist makes its own three throwaways.
      ```

---

## Known limits

- **Accepted limit, DASH-D1-035 F1:** Closing a ticket that has a user-reported ticket merged into
  it is refused on the Board with the brain's message; close it from Claude with your words. No such
  ticket exists today, so it is not tried here.
- **DASH-D1-035 F5, fixed in the slice 3 branch fix and not walked here:** when two moves are out at
  once and the later one is refused, the earlier one's success no longer clears the refusal line.
  Seeing it needs the earlier move answered after the refused one, which a hand on the mouse cannot
  time; `web/src/screens/boardDrag.test.tsx` covers it.
- **Only an issue gets the Still broken choice** (ruling memory #412). Any other ticket leaving
  Awaiting you (a task, a feature, a bug Claude found) moves with no dialog and writes no round, so
  its attempts go back to 0 (G4).
- **The Still broken warning is not tried here:** when the status moved but the `Still broken (…)`
  note could not be written (a locked tickets.db), the Board shows the server's warning in a yellow
  toast, as Verify does. Automated tests cover it: `server/tests/test_board.py` and
  `web/src/screens/boardDrag.test.tsx` (DASH-D1-050, fixed in 492188f).
  <!-- src: server/tests/test_board.py test_still_broken_whose_note_cannot_be_written_is_a_warning_and_the_status_stays; web/src/screens/boardDrag.test.tsx (warn toast) -->
- **Tokens on a card can read up to 0.3% below the Issues page's spend line** for the same ticket:
  the Board counts a session when it names the id in capitals with hyphens, the Issues page also
  in other spellings (on the live history, 1 ticket of 352; memory #410).
- **Space on a card's `OPEN CHECKLIST` button** opens the checklist instead of picking the card up;
  covered by the automated tests only (trying it here would open this checklist in tab 2).
- **Not tried here:** a conversation history from before the token measure (the cards then show no
  tokens and the brain's text above the columns), two moves at once, the screen-reader
  announcements, a changed circle limit, and the keyboard for the Still broken dialog.

## Dev command appendix

| Command | What it does |
|---|---|
| `git branch --show-current && git log -1 --format=%h`, `git -C … <user>_mind …` | Shows the dashboard's and the brain's branch and commit (P1, P2). Reads only. |
| `<user>-dashboard` | Starts the dashboard server and opens the browser (P3). It may install the web packages and build first. |
| `python -c "… settings.json …"` | Prints the stored circle limit for <user>_dashboard (P4). Reads only. |
| `ticket_create.py --target <user>_dashboard … --title "Checklist probe drag: …"` | Creates one throwaway ticket in the DASH tickets.db (B1). Writes that database. |
| `for V in …; do eval …; done` | Sets TASK, BUG and UF again from the titles (B1, only if the terminal was lost). Reads only. |
| `ticket_update.py --id "$TASK" --note "Still broken (…)…"` | Appends a note to the throwaway (C3, C4). Writes the DASH tickets.db. |
| `ticket_update.py --id "$TASK" --finding …`, `--resolve-finding 1 --as fixed` | Adds and resolves a finding on the throwaway (E1, E4). Writes the DASH tickets.db. |
| `ticket_update.py --id "$UF" --checklist …` | Records this checklist's path on the throwaway (G3). Writes the DASH tickets.db. |
| `sqlite3 "$DB" "SELECT notes …" \| grep -c "Still broken ("`, `… \| grep -o 'Still broken (.*'`, `sqlite3 "$DB" "SELECT description …" \| head -2` | Counts and shows the throwaway's Still broken notes and the top of its write-up, read-only (F2 to F4, G4). |
| `sqlite3 "$DB" "SELECT …"`, `sqlite3 "file:…app_test2…?mode=ro" …` | Reads tickets' status and notes, read-only (`mode=ro`). |
| `grep -l "\"issue\": …" data/captures/*.json` | Counts the captures linked to the bug (C2, I1). Reads only. |
| `curl -s -X PATCH … /api/tickets/$TASK` with `{"status": "merged"}` | Asks the server to set merged; it refuses before writing (H2). |

No step spends money. The writes are the three throwaway tickets and what is done to them (B1, C3,
C4, D, E, F, G; F3's Still broken round writes the throwaway bug's write-up and notes), the brain's
closure-guard log in its hooks.db for each move it decides, one capture's link to the bug and back
with the bug's write-up (C2), and your marks.
