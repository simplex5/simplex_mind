# Ticket findings, merge, subject groups and epics, bug work order (SIMP-D2-155)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: findings, merge, subject groups and epics are in daily use (Animal Town has 7 epics and 56 grouped bugs); question J1 is answered by that use, J2 by the Modes decision of 2026-11-16, J4 is moot since the project branches were archived; J3 (folding 35 old split Animal Town tickets back) was not taken; the agent pass marked 31 of 39. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-10-07_ticket-findings-groups-manual-tests_reviewed.md`. SIMP-D2-155 closes
only on your marks; section J holds four questions only you can answer.

**Verified against:** 77a845ebbb7f3499e39643b06d10202a334518ac; steps H5 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047); P1, P2, H1, H2, H4, H5 corrected on 2026-11-17 against cdc2b95 (SIMP-D2-214)
**Covers:** src/utils/agent_skills/tickets/ticket_db.py, src/utils/agent_skills/tickets/ticket_update.py, src/utils/agent_skills/tickets/ticket_create.py, src/utils/agent_skills/tickets/ticket_read.py, src/utils/agent_skills/tickets/ticket_list.py, src/utils/agent_skills/tickets/ticket_merge.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/checklist_new.py, src/utils/agent_skills/doctor.py, src/simplex_cli/cli.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code). Since the project-layer migration the brain stays
on `develop` and section H names Animal Town with `--target animal-town` (or
`SIMPLEX_PROJECT=animal-town` for the digest), because a plain terminal follows the project
setting, whichever project that is today.

**What this round does and does not touch.** Sections A to G create, change, merge and close
tickets — in a throwaway sandbox, never in your real ticket databases. The sandbox is a copy
of the committed tool code in `%TEMP%\sx155` with its own empty ticket database and the
ticket prefix `DEMO`. Inside it the command is spelled `sx` instead of `simplex`: same
program, same code, but it can only reach the sandbox. Section H runs the real `simplex`
against your real tickets and only reads. Step I1 proves no real database gained a ticket.

## Prerequisites

Plain Git Bash window, not PowerShell (the commands use bash variables) and not inside a
Claude session. Every block starts with `. /tmp/sx155/env.sh`, which puts the venv's
`simplex` on PATH, defines `sx` and reloads the ticket ids earlier steps saved, so a new
window is fine at any point.

- [ ] **P1.** Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with
      `(venv)`), on the branch that carries the code:
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      git branch --show-current
      git cat-file -e HEAD:src/utils/agent_skills/tickets/ticket_merge.py && echo "merge tool present"
      ```
      Pass: `develop`, then `merge tool present`.
      Fail: another branch name, or no `merge tool present` line. Paste it and stop.
      PowerShell activates with `venv\Scripts\Activate.ps1`. Inside a Claude session the venv
      is not active: `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] **P2.** Build the sandbox. Running this again at any time wipes it and starts clean
      (then begin again at A1).
      ```
      rm -rf /tmp/sx155 && mkdir -p /tmp/sx155
      git -C /h/projects/simplex_mind archive HEAD src | tar -x -C /tmp/sx155
      git init -q -b demo /tmp/sx155 && git -C /tmp/sx155 config core.fsmonitor false
      printf '%s\n' 'machine: D2' 'projects:' '  demo:' "    path: $(cygpath -m /tmp/sx155)" '    ticket_prefix: DEMO' '    branch: demo' > /tmp/sx155/projects.yaml
      printf '%s\n' 'SB=/tmp/sx155' 'PY=/h/projects/simplex_mind/venv/Scripts/python.exe' 'export PATH="/h/projects/simplex_mind/venv/Scripts:$PATH"' 'sx() { "$PY" "$SB/src/simplex_cli/__main__.py" "$@"; }' 'touch "$SB/ids"; . "$SB/ids"' > /tmp/sx155/env.sh
      printf '%s\n' 'import sqlite3' 'for name, root in (("SIMP", "H:/projects/simplex_mind"), ("ANML", "H:/projects/PROJECT_ANIMAL_TOWN"), ("GTA", "H:/projects/gta4_debug"), ("DLSS", "H:/projects/DLSS5"), ("FPT", "H:/projects/florida_property_tax")):' '    d = sqlite3.connect("file:" + root + "/database/tickets.db?mode=ro", uri=True)' '    print(name, "tickets", d.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], "| next number", d.execute("SELECT next_num FROM ticket_counter").fetchone()[0], "| DEMO rows", d.execute("SELECT COUNT(*) FROM tickets WHERE id LIKE ?", ("DEMO-%",)).fetchone()[0])' > /tmp/sx155/livecount.py
      . /tmp/sx155/env.sh
      sx project list
      "$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); import project_resolver as p; print('sx keeps tickets in', p.get_ticket_db_path())" "$SB/src/utils/agent_skills"
      ```
      Pass: among the lines (two header lines, `active_project: ...` and `* = this tab's project: ...`,
      print first) —
      `* demo  (branch demo, prefix DEMO)`
      `  simplex_mind  (branch master, prefix SIMP)`
      `sx keeps tickets in C:\Users\<user>\AppData\Local\Temp\sx155\database\tickets.db`
      <!-- src: cli.py _project_list; project_resolver.py get_ticket_db_path -->
      Fail: a project other than `demo` and `simplex_mind` in the list, or a tickets path
      outside `Temp\sx155`. Paste it and stop — do not run section A.

      **Expected, do not report:** the `simplex_mind` line. Every copy of the tools lists
      itself under that name; in the sandbox it points at the sandbox's own folder, the
      same `Temp\sx155\database\tickets.db`.
- [ ] **P3.** Write down what your real ticket databases hold now (read-only), for I1:
      ```
      . /tmp/sx155/env.sh
      "$PY" "$SB/livecount.py" | tee "$SB/live_before.txt"
      ```
      Pass: five lines shaped `SIMP tickets 156 | next number 157 | DEMO rows 0`, one each
      for SIMP, ANML, GTA, DLSS and FPT, every one ending `DEMO rows 0`.
      Fail: a traceback, or a `DEMO rows` number above 0. Paste it and stop.
      Write the ANML line here: ____

**Expected, do not report (whole round):**
- Run without the `| grep ...` on the end, every `OK` line is followed by a block of JSON.
  That is the machine-readable copy of the ticket; the filters here only hide it.
- A line starting `ERROR` ends that command with exit code 1. In sections A to G every
  `ERROR` quoted in a Pass line is the tool correctly refusing.
- No `git pull` this round: the code under test is what is committed on this machine.

---

## A. What is found while working a ticket is recorded on that ticket

- [ ] **A1. A ticket is created with a subject group and an epic.** The epic is itself a
      ticket.
      ```
      . /tmp/sx155/env.sh
      E=$(sx ticket create --type task --title "Demo epic: mob combat" | sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p'); echo "E=$E" | tee -a "$SB/ids"
      A=$(sx ticket create --type bug --origin agent_found --title "Demo: chase stalls on slopes" --subject mob-combat --epic "$E" | sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p'); echo "A=$A" | tee -a "$SB/ids"
      sx ticket read --id "$A" | grep -E "^(  DEMO|Subject:|Epic:)"
      ```
      Pass: `E=DEMO-D2-001`, `A=DEMO-D2-002`, then
      `  DEMO-D2-002  [BUG]  OPEN  priority:medium`
      `Subject:  mob-combat`
      `Epic:     DEMO-D2-001`
      <!-- src: ticket_create.py main; ticket_read.py format_ticket -->
      Fail: `E=` or `A=` with nothing after it, or no `Subject:` / `Epic:` line. Paste the output.
- [ ] **A2. Two findings are recorded on the ticket and show up in the read and in the list.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$A" --finding "Chase also stalls on stairs" --finding "Slopes over 40 degrees still stall" --found-by reviewer | grep -E "^(OK|ERROR|WARN)"
      sx ticket read --id "$A" | grep -A2 "^Findings"
      sx ticket list
      ```
      Pass: `OK DEMO-D2-002 finding F1 added (open)`, `OK DEMO-D2-002 finding F2 added (open)`,
      `OK DEMO-D2-002 updated`; then
      `Findings (2 open / 2):`
      `  F1  open  [reviewer] Chase also stalls on stairs`
      `  F2  open  [reviewer] Slopes over 40 degrees still stall`
      and in the table the `DEMO-D2-002` row has `2/2` under `Find` and `mob-combat` under
      `Subject`.
      <!-- src: ticket_update.py main; ticket_read.py format_findings; ticket_list.py format_table -->
      Fail: no `Findings` line, or an empty `Find` cell on that row. Paste the output.
- [ ] **A3. The ticket cannot be parked or closed while a finding is open — and a finding
      recorded in the same command as a refused status change is kept.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$A" --status pending_user_verification
      sx ticket update --id "$A" --finding "Mob also shoves the player while chasing a villager" --found-by verifier --status done
      sx ticket read --id "$A" | grep -E "^(  DEMO|Findings)"
      ```
      Pass: the first command prints
      `ERROR [closure-guard] DEMO-D2-002 has 2 open finding(s) — 'pending_user_verification' is denied until each one is resolved (SIMP-D2-155):`
      then one line per finding (`  F1 [reviewer] Chase also stalls on stairs`, `  F2 [reviewer] …`) and
      `Exits, per finding: --resolve-finding N --as fixed | --resolve-finding N --as accepted_limit --finding-note "<the limit, as the user will be told>" | --promote-finding N (an entirely new bug: its own ticket, not worked right away).`
      The second prints `OK DEMO-D2-002 finding F3 added (open)` and then the same refusal
      for `'done'`, now with `3 open finding(s)`. The third prints
      `  DEMO-D2-002  [BUG]  OPEN  priority:medium`
      `Findings (3 open / 3):`
      <!-- src: ticket_db.py _closure_guard (rule 3); ticket_update.py main -->
      Fail: either status change answers `OK DEMO-D2-002 updated`, the status line is not
      `OPEN`, or the count is not `3 open / 3`. Paste the output.

      **Expected, do not report:** F3 exists although its command ended in `ERROR`. Findings
      are written first and stand on their own, so a refused status change never loses one.
- [ ] **A4. Two of the three exits: fixed, and accepted as a known limit (which needs its
      reason).**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$A" --resolve-finding 1 --as fixed | grep -E "^(OK|ERROR)"
      sx ticket update --id "$A" --resolve-finding 2 --as accepted_limit
      sx ticket update --id "$A" --resolve-finding 2 --as accepted_limit --finding-note "Slopes steeper than 40 degrees are out of scope for this fix" | grep -E "^(OK|ERROR)"
      ```
      Pass, in this order:
      `OK DEMO-D2-002 finding F1 open -> fixed`
      `OK DEMO-D2-002 updated`
      `ERROR --as accepted_limit needs --finding-note: the reason is the record (state the limit the way the user will be told it)`
      `OK DEMO-D2-002 finding F2 open -> accepted_limit`
      `OK DEMO-D2-002 updated`
      <!-- src: ticket_db.py resolve_finding; ticket_update.py main -->
      Fail: the command without `--finding-note` answers `OK`. Paste the output.
- [ ] **A5. The third exit: an entirely new bug becomes its own open ticket, in the same
      subject group and epic.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$A" --promote-finding 3 | grep -E "^(OK|ERROR)" | tee "$SB/promote.txt"
      N=$(sed -n 's/.*promoted -> \(DEMO-[A-Z0-9]*-[0-9]*\) .*/\1/p' "$SB/promote.txt"); echo "N=$N" | tee -a "$SB/ids"
      sx ticket read --id "$N" | grep -E "^(  DEMO|Subject:|Epic:|Split from:)"
      ```
      Pass:
      `OK DEMO-D2-002 finding F3 promoted -> DEMO-D2-003 (new open bug, recorded — not worked right away)`
      `OK DEMO-D2-002 updated`
      `N=DEMO-D2-003`
      `  DEMO-D2-003  [BUG]  OPEN  priority:medium`
      `Subject:  mob-combat`
      `Epic:     DEMO-D2-001`
      `Split from: DEMO-D2-002`
      <!-- src: ticket_db.py promote_finding; ticket_update.py main; ticket_read.py format_ticket -->
      Fail: `N=` with nothing after it, a status other than `OPEN`, or a missing
      `Subject:` / `Epic:` line. Paste the output.
- [ ] **A6. With every finding given an outcome, the same park that A3 refused goes through.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$A" --status pending_user_verification | grep -E "^(OK|ERROR)"
      sx ticket read --id "$A" | grep -E "^  DEMO"
      sx ticket read --id "$A" | grep -A3 "^Findings"
      ```
      Pass:
      `OK DEMO-D2-002 updated`
      `  DEMO-D2-002  [BUG]  PENDING_USER_VERIFICATION  priority:medium`
      `Findings (0 open / 3):`
      `  F1  fixed           [reviewer] Chase also stalls on stairs`
      `  F2  accepted_limit  [reviewer] Slopes over 40 degrees still stall — Slopes steeper than 40 degrees are out of scope for this fix`
      `  F3  moved           [verifier] -> DEMO-D2-003 Mob also shoves the player while chasing a villager`
      <!-- src: ticket_db.py _closure_guard; ticket_read.py format_findings -->
      Fail: an `ERROR [closure-guard]` line, or a status other than
      `PENDING_USER_VERIFICATION`. Paste the output.

## B. A new ticket split off another prints the "is this really a new bug?" test

- [ ] **B1.**
      ```
      . /tmp/sx155/env.sh
      sx ticket create --type bug --origin agent_found --split-from "$A" --title "Demo: mob idles after its target dies" | grep -E "^(OK|ERROR|WARN|NOTE)" | tee "$SB/split.txt"
      S=$(sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p' "$SB/split.txt"); echo "S=$S" | tee -a "$SB/ids"
      ```
      Pass:
      `NOTE --split-from DEMO-D2-002: a new ticket is for an ENTIRELY NEW bug found while working DEMO-D2-002 — it is recorded and not worked right away. If this is part of DEMO-D2-002's own work (a side measurement, a neighbouring case, a limit of the fix), it is a finding on that ticket instead: ticket_update.py --id DEMO-D2-002 --finding "..."`
      `NOTE inherited from DEMO-D2-002: subject mob-combat, epic DEMO-D2-001 — override with --subject / --epic`
      `OK DEMO-D2-004 created`
      `S=DEMO-D2-004`
      <!-- src: ticket_create.py main -->
      Fail: no line starting `NOTE --split-from`. Paste the output.

      **Expected, do not report:** the ticket is created anyway. The note is advice the agent
      reads before deciding; it never blocks.

## C. Bugs are listed in the order they are worked: highest priority first, oldest first

- [ ] **C1. Five bugs created in a scrambled order come back sorted.**
      ```
      . /tmp/sx155/env.sh
      i=0; for p in low high critical medium high; do i=$((i+1)); id=$(sx ticket create --type bug --origin agent_found --priority $p --title "Demo order $i: created as $p" | sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p'); echo "O$i=$id" | tee -a "$SB/ids"; done
      sx ticket list --next 0
      sx ticket list --next 3
      ```
      Pass: `O1=DEMO-D2-005` to `O5=DEMO-D2-009`; then
      `NEXT 7 of 7 open bug ticket(s) — critical > high > medium > low, oldest first`
      with the rows in exactly this order (id, priority):
      `DEMO-D2-007 critical`, `DEMO-D2-006 high`, `DEMO-D2-009 high`, `DEMO-D2-003 medium`,
      `DEMO-D2-004 medium`, `DEMO-D2-008 medium`, `DEMO-D2-005 low`, and `7 of 7 ticket(s) shown`;
      then `NEXT 3 of 7 open bug ticket(s) — critical > high > medium > low, oldest first`
      with only the first three of those rows and `3 of 7 ticket(s) shown`.
      <!-- src: ticket_list.py main (ORDER_TEXT); ticket_db.py list_tickets (ORDER BY) -->
      Fail: any other row order, or `DEMO-D2-001` / `DEMO-D2-002` in the list. Paste the output.

      **Expected, do not report:** `DEMO-D2-002` is missing (it is parked, not open) and so
      is `DEMO-D2-001` (a task, not a bug). `--next` lists open bugs only.

## D. Subject groups and epics

- [ ] **D1. A subject and an epic are set on an existing ticket, then cleared.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$O2" --subject ui --epic "$E" | grep -E "^(OK|ERROR)"
      sx ticket read --id "$O2" | grep -E "^(Subject|Epic):"
      sx ticket update --id "$O2" --subject none --epic none | grep -E "^(OK|ERROR)"
      sx ticket read --id "$O2" | grep -cE "^(Subject|Epic):"
      sx ticket update --id "$O2" --subject ui | grep -E "^(OK|ERROR)"
      sx ticket update --id "$O5" --subject ui | grep -E "^(OK|ERROR)"
      ```
      Pass:
      `OK DEMO-D2-006 updated`
      `Subject:  ui`
      `Epic:     DEMO-D2-001`
      `OK DEMO-D2-006 updated`
      `0`
      `OK DEMO-D2-006 updated`
      `OK DEMO-D2-009 updated`
      <!-- src: ticket_db.py update_ticket, _norm_subject, _check_epic; ticket_read.py format_ticket -->
      Fail: a number other than `0` on the fifth line (the clear did not take), or an
      `ERROR`. Paste the output.
- [ ] **D2. Listing one subject, and one epic.**
      ```
      . /tmp/sx155/env.sh
      sx ticket list --all --subject mob-combat
      sx ticket list --all --epic "$E"
      ```
      Pass: both tables hold the same three rows — `DEMO-D2-002` (pending_user_verification),
      `DEMO-D2-003`, `DEMO-D2-004` — and both end `3 of 3 ticket(s) shown`.
      <!-- src: ticket_db.py list_tickets (subject / epic filters) -->
      Fail: `DEMO-D2-006` in the second table (its epic was cleared in D1), or a different
      count. Paste the output.
- [ ] **D3. Bugs grouped by subject.**
      ```
      . /tmp/sx155/env.sh
      sx ticket list --group-by subject --type bug
      ```
      Pass: three blocks in this order, each a header line followed by its open rows —
      `== mob-combat — 3 ticket(s): 2 open, 1 pending_user_verification ==` (rows 003, 004)
      `== ui — 2 ticket(s): 2 open ==` (rows 006, 009)
      `== (no subject) — 3 ticket(s): 3 open ==` (rows 007, 008, 005)
      and the last line `7 of 7 ticket(s) shown in 3 group(s) by subject`.
      <!-- src: ticket_list.py format_groups; ticket_db.py group_tickets -->
      Fail: a missing group, or different counts. Paste the output.

      **Expected, do not report:** the `mob-combat` header counts 3 tickets but shows 2 rows.
      The header counts every status in the group; the rows are the open ones.
- [ ] **D4. Tickets grouped by epic, the one-row-per-epic view, and the epic's own page.**
      ```
      . /tmp/sx155/env.sh
      sx ticket list --group-by epic | grep -E "^==|shown in"
      sx ticket list --epics
      sx ticket read --id "$E" | grep "^Epic of:"
      ```
      Pass:
      `== DEMO-D2-001 Demo epic: mob combat [open] — 3 ticket(s): 2 open, 1 pending_user_verification ==`
      `== (no epic) — 6 ticket(s): 6 open ==`
      `8 of 8 ticket(s) shown in 2 group(s) by epic`
      then a table whose header is
      `Epic         Status  Linked  open  prog  blk  pend  done  wont  F.open  Title`
      with one row `DEMO-D2-001  open    3       2     0     0    1     0     0     0       Demo epic: mob combat`
      and `1 epic(s)`; then
      `Epic of:  3 ticket(s) — 2 open, 1 pending_user_verification`
      <!-- src: ticket_list.py format_groups, format_epics; ticket_db.py epic_summary; ticket_read.py format_ticket -->
      Fail: `0 epic(s)`, or no `Epic of:` line. Paste the output.

## E. Folding one ticket into another, and taking it back out

- [ ] **E1. The preview says what would happen and changes nothing.**
      ```
      . /tmp/sx155/env.sh
      sx ticket merge "$S" --into "$A" --dry-run
      sx ticket list --status merged | grep "ticket(s) shown"
      ```
      Pass:
      `DRY RUN — would merge DEMO-D2-004 into DEMO-D2-002 as finding F4 (open)`
      `  DEMO-D2-004 was open; it becomes merged and keeps its text`
      `  NOTE DEMO-D2-002 is parked at pending_user_verification and now carries open finding(s) — it cannot close until they are resolved; move it back to in_progress if work resumes`
      `Nothing was changed.`
      `0 of 0 ticket(s) shown`
      <!-- src: ticket_merge.py main; ticket_db.py merge_ticket -->
      Fail: a first line starting `OK`, or a last line other than `0 of 0 ticket(s) shown`.
      Paste the output.
- [ ] **E2. The merge: the folded ticket becomes a pointer, its text becomes a finding on the
      other ticket, and plain listings stop showing it.**
      ```
      . /tmp/sx155/env.sh
      sx ticket merge "$S" --into "$A" --reason "same chase stall, found while fixing it" | sed '/^{/,$d'
      sx ticket read --id "$S" | sed -n '1,3p'
      sx ticket read --id "$A" | grep "^  F4"
      sx ticket list --all | grep -E "^($A|$S) |ticket\(s\)|OPEN FINDINGS"
      ```
      Pass:
      `OK DEMO-D2-004 merged into DEMO-D2-002 as finding F4 (open)`
      `  DEMO-D2-004 was open; it becomes merged and keeps its text`
      `  NOTE DEMO-D2-002 is parked at pending_user_verification and now carries open finding(s) — …`
      then `MERGED into DEMO-D2-002 (finding F4)`, a line of `=`, and
      `  DEMO-D2-004  [BUG]  MERGED  priority:medium`;
      then `  F4  open            [was open] [merged DEMO-D2-004] Demo: mob idles after its target dies`;
      then one table row for `DEMO-D2-002` with `1/4!` under `Find` and no row for
      `DEMO-D2-004`, followed by
      `8 of 8 ticket(s) shown`
      `+1 merged ticket(s) hidden — --include-merged or --status merged`
      `!! OPEN FINDINGS behind a closed-looking status: DEMO-D2-002 (1 open, pending_user_verification) !!`
      <!-- src: ticket_merge.py main; ticket_read.py format_ticket, format_findings; ticket_list.py main, findings_footer -->
      Fail: no `MERGED into` first line, a `DEMO-D2-004` row in the table, or no `+1 merged`
      line. Paste the output.

      **Expected, do not report:** the `!!` line and the `!` after `1/4`. A parked ticket
      that gains an open finding is exactly what that warning is for; in real use the
      ticket would go back to `in_progress`.
- [ ] **E3. What a merge refuses.**
      ```
      . /tmp/sx155/env.sh
      sx ticket merge "$A" --into "$A"
      sx ticket merge "$S" --into "$N"
      sx ticket update --id "$S" --status done
      ```
      Pass:
      `ERROR DEMO-D2-002 cannot be merged into itself`
      `ERROR DEMO-D2-004 is already merged into DEMO-D2-002`
      `ERROR DEMO-D2-004 is merged into DEMO-D2-002 — its status no longer changes; work DEMO-D2-002 instead`
      <!-- src: ticket_db.py merge_ticket, update_ticket -->
      Fail: any of the three answers `OK`. Paste the output.
- [ ] **E4. `--undo` makes it its own ticket again; the finding stays as a record.**
      ```
      . /tmp/sx155/env.sh
      sx ticket merge "$S" --undo | sed '/^{/,$d'
      sx ticket read --id "$S" | sed -n '1,2p'
      sx ticket read --id "$A" | grep "^  F4"
      sx ticket list --status merged | grep "ticket(s) shown"
      ```
      Pass:
      `OK un-merged DEMO-D2-004 from DEMO-D2-002 (finding F4): status back to open`
      then a line of `=` and `  DEMO-D2-004  [BUG]  OPEN  priority:medium`;
      then `  F4  moved           [was open] -> DEMO-D2-004 [merged DEMO-D2-004] Demo: mob idles after its target dies — un-merged (was open): DEMO-D2-004 is its own ticket again.`;
      then `0 of 0 ticket(s) shown`.
      <!-- src: ticket_merge.py main; ticket_db.py unmerge_ticket -->
      Fail: `MERGED into` still the first line of the read, or a last line other than
      `0 of 0 ticket(s) shown`. Paste the output.

## F. The rules that only you can lift still hold — merging is not a way round them

- [ ] **F1. A bug you reported cannot be closed without your words (rule 1).**
      ```
      . /tmp/sx155/env.sh
      U=$(sx ticket create --type bug --origin user_report --title "Demo: reported by the user, health bar hidden" | sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p'); echo "U=$U" | tee -a "$SB/ids"
      sx ticket update --id "$U" --status done
      sx ticket read --id "$U" | grep -E "^  DEMO"
      ```
      Pass:
      `U=DEMO-D2-010`
      `ERROR [closure-guard] DEMO-D2-010 is a user-reported bug — the user is the only oracle for 'the symptom is gone'. Set --status pending_user_verification and ask the user to test; 'done' requires --user-confirmed "<the user's verbatim confirmation>".`
      `  DEMO-D2-010  [BUG]  OPEN  priority:medium`
      <!-- src: ticket_db.py _closure_guard (rule 1) -->
      Fail: `OK DEMO-D2-010 updated`, or a status other than `OPEN`. Paste the output.
- [ ] **F2. Folding that bug into an agent-found ticket carries the rule along.** Before the
      merge `DEMO-D2-008` could be closed by the agent alone; after it, it cannot.
      ```
      . /tmp/sx155/env.sh
      sx ticket merge "$U" --into "$O4" --reason "same health bar code" | sed '/^{/,$d'
      sx ticket update --id "$O4" --resolve-finding 1 --as fixed --status done
      sx ticket read --id "$O4" | grep -E "^(  DEMO|Carries)"
      ```
      Pass:
      `OK DEMO-D2-010 merged into DEMO-D2-008 as finding F1 (open)`
      `  DEMO-D2-010 was open; it becomes merged and keeps its text`
      `  NOTE closing DEMO-D2-008 now needs --user-confirmed: it carries user-reported DEMO-D2-010, not yet confirmed by the user`
      `OK DEMO-D2-008 finding F1 open -> fixed`
      `ERROR [closure-guard] DEMO-D2-008 carries user-reported bug(s) merged into it (DEMO-D2-010) — the user is the only oracle for 'the symptom is gone'. Set --status pending_user_verification and ask the user to test; 'done' requires --user-confirmed "<the user's verbatim confirmation>".`
      `  DEMO-D2-008  [BUG]  OPEN  priority:medium`
      `Carries user report(s): DEMO-D2-010 — closing needs the user's confirmation (SIMP-D2-155)`
      <!-- src: ticket_db.py merge_ticket, _carried_user_reports, _closure_guard; ticket_read.py format_ticket -->
      Fail: `OK DEMO-D2-008 updated`, or a status of `DONE`. Paste the output.
- [ ] **F3. With the user's words it closes, and the words are kept on the ticket.**
      ```
      . /tmp/sx155/env.sh
      sx ticket update --id "$O4" --status done --user-confirmed "sandbox demo: the health bar shows again" | grep -E "^(OK|ERROR)"
      sx ticket read --id "$O4" | grep -E "^  DEMO|^\[.*CLOSURE CONFIRMED"
      ```
      Pass:
      `OK DEMO-D2-008 updated`
      `  DEMO-D2-008  [BUG]  DONE  priority:medium`
      `[2026-10-07 16:42:51] CLOSURE CONFIRMED BY USER (verbatim): "sandbox demo: the health bar shows again"`
      (the stamp is when you ran it, in UTC).
      <!-- src: ticket_db.py update_ticket -->
      Fail: an `ERROR`, or no `CLOSURE CONFIRMED` line. Paste the output.

## G. A user-facing ticket still needs its checklist, and the checklist lists the accepted limits

- [ ] **G1. A user-facing ticket cannot be parked without a checklist (rule 2).**
      ```
      . /tmp/sx155/env.sh
      W=$(sx ticket create --type feature --user-facing --title "Demo: new status line" | sed -n 's/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p'); echo "W=$W" | tee -a "$SB/ids"
      sx ticket update --id "$W" --finding "Line wraps on windows narrower than 80 columns" --found-by implementer --resolve-finding 1 --as accepted_limit --finding-note "Narrow windows are not supported" | grep -E "^(OK|ERROR)"
      sx ticket update --id "$W" --status pending_user_verification
      sx ticket read --id "$W" | grep -E "^  DEMO"
      ```
      Pass:
      `W=DEMO-D2-011`
      `OK DEMO-D2-011 finding F1 added (open)`
      `OK DEMO-D2-011 finding F1 open -> accepted_limit`
      `OK DEMO-D2-011 updated`
      `ERROR [closure-guard] DEMO-D2-011 is user-facing — it ships with a checkbox checklist the user runs (SIMP-D2-080). Write it first (simplex checklist new --feature <slug> --ticket DEMO-D2-011 --covers <paths>), then park with --checklist testing/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification.`
      `  DEMO-D2-011  [FEATURE]  OPEN  priority:medium`
      <!-- src: ticket_db.py _closure_guard (rule 2); ticket_update.py main -->
      Fail: the park answers `OK`, or the status is not `OPEN`. Paste the output.
- [ ] **G2. The scaffolded checklist opens its Known limits with the ticket's accepted
      limit, and with it recorded the park goes through.** The file is written inside the
      sandbox.
      ```
      . /tmp/sx155/env.sh
      sx checklist new --feature demo-limits --ticket "$W" --covers src/demo.py | grep -E "^(OK|ERROR)"
      grep -h "Accepted limit" "$SB"/testing/*/*demo-limits-manual-tests.md
      sx ticket update --id "$W" --status pending_user_verification | grep -E "^(OK|ERROR)"
      sx ticket read --id "$W" | grep -E "^(  DEMO|Checklist:)"
      ls /h/projects/simplex_mind/testing/*/*demo-limits* 2>/dev/null | wc -l
      ```
      Pass (the date in the path is today's):
      `OK testing/2026-10-07/01-2026-10-07_demo-limits-manual-tests.md created and recorded on DEMO-D2-011`
      `- Accepted limit (DEMO-D2-011 F1): Line wraps on windows narrower than 80 columns — Narrow windows are not supported`
      `OK DEMO-D2-011 updated`
      `  DEMO-D2-011  [FEATURE]  PENDING_USER_VERIFICATION  priority:medium`
      `Checklist: testing/2026-10-07/01-2026-10-07_demo-limits-manual-tests.md`
      `0`
      <!-- src: checklist_new.py main, accepted_limits; ticket_db.py _closure_guard -->
      Fail: no `Accepted limit` line, an `ERROR [closure-guard]` on the park, or a last
      line other than `0` (a file landed in the real checkout). Paste the output.

## H. The same views on your real tickets — read-only

Every command in this section is the real `simplex` and only reads. The numbers are from
2026-10-07 and move as tickets are worked; the shape is what counts.

- [ ] **H1. The ten Animal Town bugs to work next.** Read-only.
      ```
      . /tmp/sx155/env.sh
      simplex ticket list --next 10 --target animal-town
      ```
      Pass: first line `NEXT 10 of 61 open bug ticket(s) — critical > high > medium > low, oldest first`
      (your total may differ), ten `ANML-` rows, and reading down the `Priority` column it
      never goes back up: every `critical` before every `high`, every `high` before every
      `medium`.
      <!-- src: ticket_list.py main -->
      Fail: a `medium` row above a `high` row, or a row whose `Status` is not `open`. Paste
      the output.
- [ ] **H2. Your open bugs by subject group, and the epics.** Read-only.
      ```
      . /tmp/sx155/env.sh
      simplex ticket list --group-by subject --type bug --target animal-town | grep -E "^==|shown in"
      simplex ticket list --epics --target animal-town
      ```
      Pass: one `== … ==` line per group that has an open bug — on 2026-10-07
      `== economy — 1 ticket(s): 1 open ==`,
      `== mob-combat — 3 ticket(s): 1 open, 1 in_progress, 1 pending_user_verification; 1 open finding(s) ==`,
      `== world-ui — 2 ticket(s): 1 open, 1 pending_user_verification ==` and a last, large
      `== (no subject) — … ==` — then `61 of 61 ticket(s) shown in 4 group(s) by subject`;
      then one row per epic and `N epic(s)` (7 on 2026-11-17; it read `0 epic(s)` on 2026-10-07).
      <!-- src: ticket_list.py format_groups, format_epics -->
      Fail: an `ERROR`, or a traceback. Paste the output.

      **Expected, do not report:** the groups and counts differ from the 2026-10-07 example above;
      on 2026-11-17 the list read `56 of 56 ticket(s) shown in 12 group(s) by subject`.
- [ ] **H3. Findings on two real tickets.** Read-only. The filter keeps the first eight
      words of each line.
      ```
      . /tmp/sx155/env.sh
      simplex ticket read --id ANML-D2-976 | grep -E "^Findings|^  F[0-9]" | awk '{print $1, $2, $3, $4, $5, $6, $7, $8}'
      simplex ticket read --id ANML-D2-957 | grep -E "^Findings|^  F[0-9]" | awk '{print $1, $2, $3, $4, $5, $6, $7, $8}'
      ```
      Pass: for 976 `Findings (0 open / 6):` and six lines `F1` to `F6`, five of them
      `accepted_limit [verifier] …` and `F5 moved [verifier] -> ANML-D2-992 …`; for 957
      `Findings (1 open / 1):` and `F1 open [verifier] Base LizardWarrior still pushes the`
      (957's finding may have been resolved since — then it reads `0 open / 1`).
      <!-- src: ticket_read.py format_findings -->
      Fail: no `Findings` line for either ticket. Paste the output.
- [ ] **H4. The session digest counts open bugs by subject and open findings.** Read-only.
      ```
      . /tmp/sx155/env.sh
      SIMPLEX_PROJECT=animal-town simplex digest | grep -E "^Open bugs by subject|^Open findings|behind a closed-looking"
      ```
      Pass: a line `Open bugs by subject: economy 1 · mob-combat 1 · world-ui 1 · ungrouped 58`
      and a line `Open findings: 8 on 6 ticket(s) — ANML-D2-982 (2), ANML-D2-987 (2), ANML-D2-957 (1), ANML-D2-962 (1), ANML-D2-980 (1), +1 more`
      (numbers from 2026-10-07; on 2026-11-17 the second line read `Open findings: 25 on 18 ticket(s) — ... +13 more`).
      The counts on the first line add up to the total H1 printed.
      `SIMPLEX_PROJECT=animal-town` in front of the command makes that one command read Animal Town;
      nothing stays set afterwards.
      <!-- src: session_digest.py _bug_subject_line, _findings_lines -->
      Fail: neither line. Paste the output.
- [ ] **H5. `simplex doctor` reports which ticket databases are on the new structure.**
      Read-only.
      ```
      . /tmp/sx155/env.sh
      simplex doctor | grep -A1 "closure-guard"
      ```
      Pass:
      `[ OK ] closure-guard: v7 schema (origin, user_facing/checklist, findings/groups/merged, consideration type, size, fast_base): brain, animal-town, ...`
      naming every registered project; a project not yet opened by the new code instead shows
      `[WARN] ...; awaiting migration: <names>` and a `-> any ticket operation on that project migrates it (runs on connect)` line.
      (Written as `v4 schema` with a WARN on 2026-10-07; a17828c made it v5 on 2026-10-09; size and fast_base made it v7.)
      <!-- src: doctor.py check_closure_guard -->
      Fail: `animal-town` or `brain` after `awaiting migration:`, or a `[FAIL]`. Paste the lines.

      **Expected, do not report:** the `[WARN]`. The three other projects' databases have not
      been opened by the new code yet; each upgrades itself the first time it is.

## I. Nothing real was touched, and the sandbox goes away

- [ ] **I1. Your real ticket databases hold exactly what they held in P3.** Read-only.
      ```
      . /tmp/sx155/env.sh
      "$PY" "$SB/livecount.py" > "$SB/live_after.txt"
      "$PY" -c "import sqlite3, sys; d = sqlite3.connect(sys.argv[1]); print('sandbox tickets', d.execute('SELECT COUNT(*) FROM tickets').fetchone()[0])" "$SB/database/tickets.db"
      diff "$SB/live_before.txt" "$SB/live_after.txt" && echo "LIVE UNCHANGED"
      ```
      Pass: `sandbox tickets 11` (more only if you ran a creating step twice), then
      `LIVE UNCHANGED`.
      Fail: `sandbox tickets 0`, or lines starting `<` and `>` instead of `LIVE UNCHANGED`.
      Paste them.

      **Expected, do not report:** if you, or a Claude session, created a real ticket while
      this round was running, that project's two numbers each went up by exactly that many
      and `DEMO rows` is still `0`. Say so under the box; it is not this round's doing.
- [ ] **I2. Remove the sandbox.** Paste any output you still want to keep first.
      ```
      rm -rf /tmp/sx155; ls -d /tmp/sx155 2>/dev/null || echo "sandbox removed"
      ```
      Pass: `sandbox removed`.
      Fail: `/tmp/sx155` (the folder is still there), usually after `Device or resource
      busy` — a window is still inside the folder; close it and run the line again.

## J. Your decisions — tick one box per question, or write your own answer

- [ ] **J1a.** You wrote "tie them into epochs". I read that as **epics** (a ticket that
      other tickets are tied to, as in D4). That is right.
- [ ] **J1b.** No, I meant something else: ____
- [ ] **J2a.** A bug ticket that has had other tickets or findings combined into it gets a
      written checklist like this one before it closes ("resolved through the normal
      checklist manner").
- [ ] **J2b.** The 2026-08-22 preference stands: batches of bug fixes get no manual
      checklist — the evidence goes on the ticket and the ticket is parked for my word.
- [ ] **J2c.** Something else: ____
- [ ] **J3a.** Fold the 35 Animal Town tickets that were split off other tickets between
      2026-10-05 and 2026-10-07 back into their parents with `simplex ticket merge` (each
      one reversible with `--undo`, as in E4). Show me the list of pairs first.
- [ ] **J3b.** Leave the existing tickets as they are; the rule applies from now on only.
- [ ] **J4.** The code is on `develop`, `master` and `animal-town`. Also merge it into these
      project branches (`dlss5`, `gta4-debug`, `florida-property-tax`): ____

---

## Dev-command appendix

No command in this round spends money, pushes, commits, or writes to a real ticket database.
`sx` writes only inside `%TEMP%\sx155`.

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `git branch --show-current`, `git cat-file -e HEAD:…` | Read-only branch and file checks |
| `git archive HEAD src \| tar -x -C /tmp/sx155` | Copies the committed tool code into the sandbox; only reads the repository |
| `git init -q -b demo /tmp/sx155`, `git -C /tmp/sx155 config core.fsmonitor false` | Makes the sandbox its own empty repository on branch `demo` — the branch is what selects the `demo` project there — with git's background file watcher off |
| `printf … > /tmp/sx155/projects.yaml`, `env.sh`, `livecount.py` | Writes the sandbox's project list, the per-block setup line and the read-only counter |
| `. /tmp/sx155/env.sh` | Defines `sx`, puts the venv on PATH, reloads the saved ticket ids |
| `python livecount.py` | Counts tickets in the five real databases, each opened read-only |
| `sx project list` | Lists the projects the sandbox knows (read-only) |
| `sx ticket create …` | Creates a sandbox ticket (`--type`, `--origin`, `--priority`, `--subject`, `--epic`, `--split-from`, `--user-facing`) |
| `sx ticket update --id ID …` | Changes a sandbox ticket: `--finding` / `--found-by`, `--resolve-finding N --as STATE` / `--finding-note`, `--promote-finding N`, `--status`, `--subject`, `--epic`, `--user-confirmed` |
| `sx ticket read --id ID` | Prints one sandbox ticket (read-only) |
| `sx ticket list …` | Lists sandbox tickets (read-only): `--next N`, `--all`, `--status merged`, `--subject`, `--epic`, `--group-by subject` / `epic`, `--epics`, `--type` |
| `sx ticket merge CHILD --into PARENT [--dry-run] [--reason …]` | Folds one sandbox ticket into another; `--dry-run` changes nothing |
| `sx ticket merge CHILD --undo` | Reverses that merge |
| `sx checklist new --feature SLUG --ticket ID --covers PATH` | Writes a checklist scaffold inside the sandbox and records it on the sandbox ticket |
| `simplex ticket list --next 10`, `--group-by subject --type bug`, `--epics` | Real tickets, read-only |
| `simplex ticket read --id ANML-D2-976` | One real ticket, read-only |
| `simplex digest` | Prints the session-start digest; read-only |
| `simplex doctor` | Health checks; opens every database read-only |
| `grep`, `sed`, `awk`, `tee`, `diff`, `ls`, `wc` | Filter or compare what a command printed; `tee` saves a copy inside the sandbox |
| `rm -rf /tmp/sx155` | Deletes the sandbox |

## Known limits — not covered by this round

- **A branch without this code ignores the new rule.** The ticket databases are shared by
  every branch. Old code reading an upgraded database works, but it does not see findings,
  lets a ticket with an open finding be parked or closed, and lists merged tickets as
  ordinary rows. `dlss5`, `gta4-debug` and `florida-property-tax` are such branches (J4).
- **`AGENT_PROTOCOL.md` and `README.md` still describe the old rule** (every side discovery
  becomes its own ticket). `CLAUDE.md`, `AGENTS.md` and the four agent definitions that
  handle tickets (implementer, verifier, reviewer, scribe) carry the new rule.
- **Whether agents follow the rule is not tested here.** This round proves the tool: where a
  finding goes, what the guard refuses, how a merge behaves. That an agent records a finding
  instead of minting a ticket shows only in real sessions.
- **Two sessions writing the same ticket at once** is not exercised by hand (the automated
  tests cover the numbering).
- **The upgrade of an old database to the new structure** is not repeated here; it ran on
  the real SIMP and Animal Town databases on 2026-10-07 (991 Animal Town tickets, statuses
  identical to the backup) and has not yet run on the other three (H5).
- **`--all-projects` views are not run**, on purpose: against real data they would open,
  and so upgrade, the three databases H5 lists as waiting.
- **Other refusals and inheritances of a merge** — two different databases, a ticket that is
  an epic, an unfinished ticket into a closed one, the parent taking the child's higher
  priority or user-facing flag — are covered by the automated tests only.
- **The automated test suite is not run in this round** (660 passed, 11 skipped when the
  code was merged into `animal-town`).
