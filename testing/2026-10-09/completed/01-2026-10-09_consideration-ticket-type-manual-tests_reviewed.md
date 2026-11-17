# The "consideration" ticket type and the relevance test (SIMP-D2-157)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: the consideration type and the relevance test are in daily use (SIMP 1, ANML 3 considerations); question H2 was done since (ARCHITECTURE.md and SETUP.md name the type), H3 is kept as SIMP-D2-217; the agent pass marked 23 of 26. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-09_consideration-ticket-type-manual-tests_reviewed.md`. SIMP-D2-157
closes only on your marks; section H holds four questions only you can answer.

**Verified against:** 239114bfe2f2d99d7bee780675f7dbde75dc7211; steps P3, E1, F2 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047); re-pointed on 2026-11-17 at develop cdc2b95, where the feature now lives (P1, P2, P3, E1, F1, F2, F3, G1, H1 corrected, H4 moved to Known limits; SIMP-D2-214)
**Covers:** src/utils/agent_skills/tickets/ticket_db.py, src/utils/agent_skills/tickets/ticket_create.py, src/utils/agent_skills/tickets/ticket_update.py, src/utils/agent_skills/tickets/ticket_list.py, src/utils/agent_skills/tickets/ticket_migrate.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/doctor.py, scripts/statusline.sh, CLAUDE.md, AGENTS.md, AGENT_PROTOCOL.md, .claude/agents/gameplay-implementer.md, .claude/agents/playtest-verifier.md, .claude/agents/code-reviewer.md
**Branch under test:** develop — this check is only valid on a checkout that carries the code
(a different branch runs different code). The feature was merged; `develop` and `master` both
carry it. The old side folder `H:/projects/simplex_mind_wt157` holds the branch from before the
history rewrite and is no longer used here.

**What this round does and does not touch.** Sections A to D create and change tickets — in a
throwaway sandbox, never in your real ticket databases. The sandbox is a copy of the
committed tool code in `%TEMP%\sx157` with its own empty ticket database and the ticket
prefix `DEMO`. Inside it the command is spelled `sx` instead of `simplex`: same program, new
code, but it can only reach the sandbox. Section E upgrades *copies* of your two real ticket
databases. Step G1 proves the real ones were not changed.

One thing outside the sandbox was changed on 2026-10-09 at your request: your live statusline
(`~/.claude/statusline.sh`) is already the new version. The old one is kept beside it as
`statusline.sh.bak-2026-10-09`. Step F3 checks it.

## Prerequisites

Plain Git Bash window, not PowerShell (the commands use bash variables) and not inside a
Claude session. Every block starts with `. /tmp/sx157/env.sh`, which defines `sx` and reloads
the ticket ids earlier steps saved, so a new window is fine at any point.

- [ ] **P1.** Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with
      `(venv)`), on the branch that carries the code:
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      git branch --show-current
      git show HEAD:src/utils/agent_skills/tickets/ticket_db.py | grep -c "^VALID_TYPES.*consideration"
      ```
      Pass: `develop`, then `1`.
      Fail: another branch name, or `0`. Paste it and stop.
      PowerShell activates with `venv\Scripts\Activate.ps1`. Inside a Claude session the venv
      is not active: `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] **P2.** Build the sandbox. Running this again at any time wipes it and starts clean
      (then begin again at A1).
      ```
      rm -rf /tmp/sx157 && mkdir -p /tmp/sx157/copies /tmp/sx157/home/<user>
      git -C /h/projects/simplex_mind archive HEAD src | tar -x -C /tmp/sx157
      git -C /h/projects/simplex_mind show HEAD:scripts/statusline.sh > /tmp/sx157/statusline.sh
      git init -q -b demo /tmp/sx157 && git -C /tmp/sx157 config core.fsmonitor false
      printf '%s\n' 'machine: D2' 'projects:' '  demo:' "    path: $(cygpath -m /tmp/sx157)" '    ticket_prefix: DEMO' '    branch: demo' > /tmp/sx157/projects.yaml
      printf '%s\n' 'SB=/tmp/sx157' 'PY=/h/projects/simplex_mind/venv/Scripts/python.exe' 'export PATH="/h/projects/simplex_mind/venv/Scripts:$PATH"' 'sx() { "$PY" "$SB/src/simplex_cli/__main__.py" "$@"; }' 'newid() { sed -n "s/^OK \(DEMO-[A-Z0-9]*-[0-9]*\) created.*/\1/p"; }' 'touch "$SB/ids"; . "$SB/ids"' > /tmp/sx157/env.sh
      printf '%s\n' 'import sqlite3, sys' 'REAL = (("SIMP", "H:/projects/simplex_mind"), ("ANML", "H:/projects/PROJECT_ANIMAL_TOWN"))' 'def snap(path):' '    d = sqlite3.connect("file:" + path + "?mode=ro", uri=True)' '    r = (d.execute("PRAGMA user_version").fetchone()[0], d.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], d.execute("SELECT COUNT(*) FROM ticket_findings").fetchone()[0], d.execute("SELECT COUNT(*) FROM tickets WHERE ticket_type = ?", ("consideration",)).fetchone()[0], d.execute("SELECT COUNT(*) FROM tickets WHERE id LIKE ?", ("DEMO-%",)).fetchone()[0])' '    d.close()' '    return r' 'if sys.argv[1] == "live":' '    for name, root in REAL:' '        v, t, f, c, demo = snap(root + "/database/tickets.db")' '        print(name, "version", v, "| tickets", t, "| findings", f, "| considerations", c, "| DEMO rows", demo)' 'else:' '    sb = sys.argv[2]' '    sys.path.insert(0, sb + "/src/utils/agent_skills/tickets")' '    import ticket_db' '    for name, root in REAL:' '        copy = sb + "/copies/" + name + ".db"' '        src = sqlite3.connect("file:" + root + "/database/tickets.db?mode=ro", uri=True)' '        dst = sqlite3.connect(copy)' '        src.backup(dst)' '        src.close()' '        dst.close()' '        before = snap(copy)' '        ticket_db.get_connection(db_path=copy).close()' '        after = snap(copy)' '        kept = "yes" if before[1:3] == after[1:3] else "NO"' '        print(name, "copy: version", before[0], "->", after[0], "| tickets", before[1], "->", after[1], "| findings", before[2], "->", after[2], "| rows kept:", kept)' > /tmp/sx157/proof.py
      . /tmp/sx157/env.sh
      sx project list
      "$PY" -c "import sys; sys.path.insert(0, sys.argv[1]); import project_resolver as p; print('sx keeps tickets in', p.get_ticket_db_path())" "$SB/src/utils/agent_skills"
      ```
      Pass: among the lines (two header lines, `active_project: ...` and `* = this tab's project: ...`,
      print first) —
      `* demo  (branch demo, prefix DEMO)`
      `  simplex_mind  (branch master, prefix SIMP)`
      `sx keeps tickets in C:\Users\<user>\AppData\Local\Temp\sx157\database\tickets.db`
      <!-- src: cli.py _project_list; project_resolver.py get_ticket_db_path -->
      Fail: a project other than `demo` and `simplex_mind` in the list, or a tickets path
      outside `Temp\sx157`. Paste it and stop — do not run section A.

      **Expected, do not report:** the `simplex_mind` line. Every copy of the tools lists
      itself under that name; in the sandbox it points at the sandbox's own folder, the
      same `Temp\sx157\database\tickets.db`.
- [ ] **P3.** Write down what your real ticket databases hold now (read-only), for G1:
      ```
      . /tmp/sx157/env.sh
      "$PY" "$SB/proof.py" live | tee "$SB/live_before.txt"
      ```
      Pass: two lines shaped
      `SIMP version 7 | tickets 214 | findings 241 | considerations 1 | DEMO rows 0`
      `ANML version 7 | tickets 1015 | findings 306 | considerations 3 | DEMO rows 0`
      (2026-11-17): the numbers will be whatever your databases hold today, `version 7` on
      both, and both lines must end `DEMO rows 0`. Real considerations exist since the type
      went live, so `considerations` is above 0.
      Fail: a traceback, or a number above 0 after `DEMO rows`.
      Paste it and stop.
      Write the ANML line here: ____

**Expected, do not report (whole round):**
- Run without the `| grep ...` on the end, every `OK` line is followed by a block of JSON.
  That is the machine-readable copy of the ticket; the filters here only hide it.
- A line starting `ERROR` ends that command with exit code 1. In sections A to C every
  `ERROR` quoted in a Pass line is the tool correctly refusing.
- No `git pull` this round: the code under test is what is committed on this machine.

---

## A. A consideration is its own kind of ticket, and it must name its placeholder

- [ ] **A1. Without a subject it is refused.**
      ```
      . /tmp/sx157/env.sh
      sx ticket create --type consideration --title "Demo: tall monsters clip through low overhangs" | grep -E "^(OK|ERROR)"
      ```
      Pass: one line starting
      `ERROR A consideration needs --subject naming the placeholder content it depends on, e.g. --subject placeholder-mobs.`
      <!-- src: ticket_db.py consideration_subject_error -->
      Fail: an `OK ... created` line.
- [ ] **A2. With a subject it is created, and reads as a consideration.**
      ```
      . /tmp/sx157/env.sh
      C=$(sx ticket create --type consideration --origin agent_found --subject placeholder-mobs --title "Demo: tall monsters clip through low overhangs" | newid); echo "C=$C" | tee -a "$SB/ids"
      sx ticket read --id "$C" | grep -E "^(  DEMO|Subject:)"
      ```
      Pass: `C=DEMO-D2-001`, then
      `  DEMO-D2-001  [CONSIDERATION]  OPEN  priority:medium`
      `Subject:  placeholder-mobs`
      Fail: `C=` with nothing after it, or `[BUG]` in the second line.

## B. Considerations stay out of the bug work order

- [ ] **B1. The "bugs to work next" list shows the bug and not the consideration.**
      ```
      . /tmp/sx157/env.sh
      B=$(sx ticket create --type bug --origin agent_found --title "Demo: wall placed underground reads VALID" | newid); echo "B=$B" | tee -a "$SB/ids"
      sx ticket list --next 10 | grep -E "^(NEXT|DEMO)"
      ```
      Pass: `B=DEMO-D2-002`, then
      `NEXT 1 of 1 open bug ticket(s) — critical > high > medium > low, oldest first`
      and one `DEMO-D2-002  bug` row. No `DEMO-D2-001` row.
      <!-- src: ticket_list.py main (--next) -->
      Fail: a `DEMO-D2-001` row, or `NEXT 2 of 2`.
- [ ] **B2. Asking for the considerations of one placeholder finds it.** This is the list
      to pull up when that placeholder is replaced.
      ```
      . /tmp/sx157/env.sh
      sx ticket list --type consideration --subject placeholder-mobs | grep -E "^DEMO|shown"
      ```
      Pass: one row starting `DEMO-D2-001  consideration  open` with `placeholder-mobs` in
      it, then `1 of 1 ticket(s) shown`.
      Fail: `0 of 0 ticket(s) shown`, or an `ERROR` line.

## C. Turning an existing ticket into a consideration

- [ ] **C1. A bug with no subject cannot become a consideration.**
      ```
      . /tmp/sx157/env.sh
      R=$(sx ticket create --type bug --origin agent_found --title "Demo: mob bodies overlap in packs" | newid); echo "R=$R" | tee -a "$SB/ids"
      sx ticket update --id "$R" --type consideration | grep -E "^(OK|ERROR)"
      sx ticket read --id "$R" | grep -E "^  DEMO"
      ```
      Pass: `R=DEMO-D2-003`, then a line starting
      `ERROR DEMO-D2-003 has no subject — a consideration needs --subject naming the placeholder content it depends on`,
      then `  DEMO-D2-003  [BUG]  OPEN  priority:medium` (still a bug).
      <!-- src: ticket_db.py consideration_subject_error, update_ticket -->
      Fail: `OK DEMO-D2-003 re-typed`, or `[CONSIDERATION]` in the last line.
- [ ] **C2. With a subject it is re-typed, and the ticket records it.**
      ```
      . /tmp/sx157/env.sh
      sx ticket update --id "$R" --type consideration --subject placeholder-mobs | grep -E "^(OK|ERROR)"
      sx ticket read --id "$R" | grep -E "^(  DEMO|Subject:|\[.*Re-typed)"
      ```
      Pass: `OK DEMO-D2-003 re-typed bug -> consideration`, `OK DEMO-D2-003 updated`, then
      `  DEMO-D2-003  [CONSIDERATION]  OPEN  priority:medium`
      `Subject:  placeholder-mobs`
      and a note line ending `Re-typed bug -> consideration` (its timestamp is today's).
      <!-- src: ticket_update.py main; ticket_db.py update_ticket -->
      Fail: an `ERROR` line, or `[BUG]`.
- [ ] **C3. A bug YOU reported cannot be re-typed without your words.**
      ```
      . /tmp/sx157/env.sh
      U=$(sx ticket create --type bug --origin user_report --title "Demo: hut label hidden behind the scenery" | newid); echo "U=$U" | tee -a "$SB/ids"
      sx ticket update --id "$U" --type consideration --subject placeholder-scene | grep -E "^(OK|ERROR)"
      sx ticket read --id "$U" | grep -E "^  DEMO"
      ```
      Pass: `U=DEMO-D2-004`, then
      `ERROR [closure-guard] DEMO-D2-004 is a user-reported bug — the user's symptom is a bug until they say otherwise. Re-typing it to 'consideration' requires --user-confirmed "<the user's words>" (SIMP-D2-157).`
      then `  DEMO-D2-004  [BUG]  OPEN  priority:medium` (still a bug).
      <!-- src: ticket_db.py _retype_guard -->
      Fail: `OK DEMO-D2-004 re-typed`.
- [ ] **C4. With your words it goes through, and they are kept on the ticket.**
      ```
      . /tmp/sx157/env.sh
      sx ticket update --id "$U" --type consideration --subject placeholder-scene --user-confirmed "not a bug, it only happens in the test scene" | grep -E "^(OK|ERROR)"
      sx ticket read --id "$U" | grep -E "^(  DEMO|\[.*(Re-typed|RE-TYPE))"
      ```
      Pass: `OK DEMO-D2-004 re-typed bug -> consideration`, `OK DEMO-D2-004 updated`, then
      `  DEMO-D2-004  [CONSIDERATION]  OPEN  priority:medium`
      a note ending `Re-typed bug -> consideration`
      and a note ending `RE-TYPE CONFIRMED BY USER (verbatim): "not a bug, it only happens in the test scene"`.
      <!-- src: ticket_db.py update_ticket -->
      Fail: an `ERROR` line, or no `RE-TYPE CONFIRMED BY USER` note.
- [ ] **C5. A consideration cannot lose its subject.**
      ```
      . /tmp/sx157/env.sh
      sx ticket update --id "$C" --subject none | grep -E "^(OK|ERROR)"
      sx ticket read --id "$C" | grep -E "^Subject:"
      ```
      Pass: a line starting
      `ERROR DEMO-D2-001 is a consideration — its subject names the placeholder content it depends on and cannot be cleared`,
      then `Subject:  placeholder-mobs` (unchanged).
      <!-- src: ticket_db.py update_ticket -->
      Fail: `OK DEMO-D2-001 updated`, or no `Subject:` line.
- [ ] **C6. A ticket that was merged into another cannot be re-typed.**
      ```
      . /tmp/sx157/env.sh
      M1=$(sx ticket create --type task --title "Demo: parent task" | newid); echo "M1=$M1" | tee -a "$SB/ids"
      M2=$(sx ticket create --type task --title "Demo: child task" | newid); echo "M2=$M2" | tee -a "$SB/ids"
      sx ticket merge "$M2" --into "$M1" | grep -E "^(OK|ERROR)"
      sx ticket update --id "$M2" --type bug | grep -E "^(OK|ERROR)"
      ```
      Pass: `M1=DEMO-D2-005`, `M2=DEMO-D2-006`, then
      `OK DEMO-D2-006 merged into DEMO-D2-005 as finding F1 (open)`
      `ERROR DEMO-D2-006 is merged into DEMO-D2-005 — its type no longer changes; work DEMO-D2-005 instead`
      <!-- src: ticket_merge.py main; ticket_db.py update_ticket -->
      Fail: `OK DEMO-D2-006 re-typed`.

## D. The session digest and the statusline count considerations apart from open work

- [ ] **D1. Considerations are left out of `Open:` and listed on their own line.** The
      sandbox now holds one open bug, one open task and three considerations.
      ```
      . /tmp/sx157/env.sh
      sx digest 2>/dev/null | grep -E "^(Open|Considerations)"
      ```
      Pass:
      `Open: 2`
      `Open bugs by subject: ungrouped 1`
      `Considerations: 3 (placeholder-mobs 2 · placeholder-scene 1)`
      `Open findings: 1 on 1 ticket(s) — DEMO-D2-005 (1)`
      <!-- src: session_digest.py _get_open_tickets, _considerations_line, _bug_subject_line -->
      Fail: `Open: 5`, or no `Considerations:` line.

      **Expected, do not report:** the `Open findings` line. It comes from the merge in C6.
- [ ] **D2. The statusline shows the same split.** The command runs the new statusline
      script against the sandbox, with its scratch files pointed into the sandbox so your
      real statusline's state is not touched.
      ```
      . /tmp/sx157/env.sh
      rm -f "$SB/home/<user>/claude-tickets-cache-sx157.txt"
      printf '{"workspace":{"current_dir":"%s"},"model":{"display_name":"Demo"}}' "$(cygpath -m "$SB")" | HOME="$SB/home" LOCALAPPDATA="$(cygpath -w "$SB/home")" bash "$SB/statusline.sh" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep -E "TICKETS|DONE|AWAITING"
      ```
      Pass: `TICKETS  sx157  2 active   C:0  H:0  M:2  L:0   ·  3 considerations`
      <!-- src: statusline.sh ticket summary QUERY, L8_LINE -->
      Fail: `5 active`, or no `considerations` on the line.
- [ ] **D3. Re-typed back to a bug, the ticket returns to the open count.**
      ```
      . /tmp/sx157/env.sh
      sx ticket update --id "$R" --type bug | grep -E "^(OK|ERROR)"
      sx digest 2>/dev/null | grep -E "^(Open:|Considerations)"
      ```
      Pass: `OK DEMO-D2-003 re-typed consideration -> bug`, `OK DEMO-D2-003 updated`, then
      `Open: 3`
      `Considerations: 2 (placeholder-mobs 1 · placeholder-scene 1)`
      Fail: `Open: 2` again, or `Considerations: 3`.
- [ ] **D4. The statusline follows.**
      ```
      . /tmp/sx157/env.sh
      rm -f "$SB/home/<user>/claude-tickets-cache-sx157.txt"
      printf '{"workspace":{"current_dir":"%s"},"model":{"display_name":"Demo"}}' "$(cygpath -m "$SB")" | HOME="$SB/home" LOCALAPPDATA="$(cygpath -w "$SB/home")" bash "$SB/statusline.sh" 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep -E "TICKETS|DONE|AWAITING"
      ```
      Pass: `TICKETS  sx157  3 active   C:0  H:0  M:3  L:0   ·  2 considerations`
      Fail: `2 active` or `3 considerations` again.

## E. Your real tickets survive the upgrade — proven on copies

The new type changes how the ticket table is defined, so each ticket database is rebuilt
once the first time the new code opens it. This step makes a copy of each of your two real
databases inside the sandbox and upgrades the copies.

- [ ] **E1.**
      ```
      . /tmp/sx157/env.sh
      "$PY" "$SB/proof.py" migrate "$SB"
      ```
      Pass: two lines shaped
      `SIMP copy: version 7 -> 7 | tickets 214 -> 214 | findings 241 -> 241 | rows kept: yes`
      `ANML copy: version 7 -> 7 | tickets 1015 -> 1015 | findings 306 -> 306 | rows kept: yes`
      (`7 -> 7` because the real databases were upgraded long ago, to version 5 by this
      feature and on to 7 since; the 4 -> 5 upgrade itself is covered by the migration tests in F2.)
      — your numbers may differ from these; on each line the number before and after each
      arrow must match, and both lines must end `rows kept: yes`.
      <!-- src: ticket_db.py _migration_5_consideration_type, get_connection -->
      Fail: `rows kept: NO`, a traceback, or a version other than 7 after the arrow.

## F. Health check and the automated tests

- [ ] **F1. The health check names the new schema level.**
      ```
      . /tmp/sx157/env.sh
      sx doctor 2>/dev/null | grep "closure-guard"
      ```
      Pass:
      `[ OK ] closure-guard: v7 schema (origin, user_facing/checklist, findings/groups/merged, consideration type, size, fast_base): brain, demo`
      <!-- src: doctor.py check_closure_guard -->
      Fail: `[WARN]` on that line, or `v4 schema`.
- [ ] **F2. The ticket tests pass on the new code.** Takes about 20 seconds.
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python -m pytest tests/test_ticket_db.py tests/test_ticket_list.py tests/test_ticket_findings.py tests/test_closure_guard.py tests/test_session_digest.py
      ```
      Pass: the last line reads `312 passed in` followed by a time (183 when this was written; tests were added since; 312 on develop at cdc2b95).
      Fail: any `failed` or `error` in the last line.
- [ ] **F3. Your live statusline is the new version.**
      ```
      diff <(git -C /h/projects/simplex_mind show develop:scripts/statusline.sh) ~/.claude/statusline.sh && echo "live statusline is the new version"
      ls ~/.claude/statusline.sh.bak-2026-10-09
      ```
      Pass: `live statusline is the new version`, then the backup's path.
      Fail: lines starting `<` or `>`, or `No such file` for the backup.

      **Expected, do not report:** the live statusline has moved on since this feature (it is
      develop's copy, compared here); the backup from 2026-10-09 is the one from before it.

## G. Nothing real was touched, and the sandbox goes away

- [ ] **G1. Your real ticket databases are exactly as they were in P3.**
      ```
      . /tmp/sx157/env.sh
      "$PY" "$SB/proof.py" live | diff - "$SB/live_before.txt" && echo "real ticket databases unchanged"
      ```
      Pass: one line, `real ticket databases unchanged`.
      Fail: lines starting `<` or `>`. Paste them.

      **Expected, do not report:** if a Claude session created or closed a real ticket
      between P3 and now, a ticket number differs. `version 7` and `DEMO rows 0` must still be
      on both lines.
- [ ] **G2. Remove the sandbox.**
      ```
      rm -rf /tmp/sx157 && ls /tmp/sx157 2>/dev/null | wc -l
      ```
      Pass: `0`.

## H. Your decisions — tick one box per question, or write your own answer

- [ ] **H1. Read the rule the agents will follow.**
      ```
      git -C /h/projects/simplex_mind show develop:CLAUDE.md | grep -A 19 "The relevance test comes first"
      ```
      It prints the paragraph that now sits ahead of the new-bug test: a bug, placeholder-only,
      or a consideration.
      - [ ] It says what I meant.
      - [ ] Change it: ____
- [ ] **H2. Two more documents list the ticket types** and were not changed, because they
      are outside this ticket: `database/ARCHITECTURE.md` (the schema description) and
      `SETUP.md` (the prefix table and the command cheatsheet).
      - [ ] Update both to include `consideration` and `consider:`.
      - [ ] Leave them.
- [ ] **H3. One place still counts considerations as open tickets:** the health check's
      `tickets:` line. The session digest and the statusline leave them out.
      - [ ] Leave it counting everything.
      - [ ] Make it match the digest and the statusline.

## Dev-command appendix

Every command this round uses. None spends money, none pushes, none reaches a real ticket
database for writing.

| Command | What it does |
|---|---|
| `sx ticket create --type consideration --subject <slug> --title "..."` | Creates a consideration in the sandbox <!-- src: ticket_create.py main --> |
| `sx ticket create --type bug --origin <who> --title "..."` | Creates a sandbox bug <!-- src: ticket_create.py main --> |
| `sx ticket read --id <ID>` | Prints one sandbox ticket <!-- src: ticket_read.py main --> |
| `sx ticket list --next 10` | The open bugs to work next, sandbox <!-- src: ticket_list.py main --> |
| `sx ticket list --type consideration --subject <slug>` | Considerations waiting on one placeholder <!-- src: ticket_list.py main --> |
| `sx ticket update --id <ID> --type <type> [--subject <slug>] [--user-confirmed "..."]` | Re-types a sandbox ticket <!-- src: ticket_update.py main --> |
| `sx ticket update --id <ID> --subject none` | Tries to clear a subject <!-- src: ticket_update.py main --> |
| `sx ticket merge <CHILD> --into <PARENT>` | Folds one sandbox ticket into another <!-- src: ticket_merge.py main --> |
| `sx digest` | Prints the session digest for the sandbox <!-- src: session_digest.py generate_digest --> |
| `sx doctor` | Health check of the sandbox <!-- src: doctor.py main --> |
| `printf '{...}' \| HOME=... LOCALAPPDATA=... bash "$SB/statusline.sh"` | Renders the new statusline for the sandbox; its scratch files go to `$SB/home/<user>` |
| `diff <(git ... show develop:scripts/statusline.sh) ~/.claude/statusline.sh` | Compares your live statusline with the committed one, read-only |
| `"$PY" "$SB/proof.py" live` | Reads your two real ticket databases, read-only |
| `"$PY" "$SB/proof.py" migrate "$SB"` | Copies them into the sandbox (read-only on the real files) and upgrades the copies |
| `python -m pytest tests/...` | Runs the automated ticket tests against temporary databases |
| `git branch / show / archive` | Reads the brain's committed code |

## Known limits — not covered by this round

- **Merging is done.** The feature is on `develop` and `master`, and every real ticket database
  was upgraded the first time the new code opened it (E1 shows the upgrade on copies). The old
  merge question (H4: which project branches) is gone: the brain's project branches were archived
  by the project-layer migration.
- **The health check's `tickets:` line** still counts open considerations (question H3).
- **The live statusline also picked up two older repo changes it had missed** (a macOS
  credentials fix and leaving merged tickets out of the active count). They were in the repo
  copy since early October and never copied to the live file.
- **A branch still on the old code** counts considerations in `Open:` on a database the new
  code has already upgraded, and cannot create or filter them. It reads, updates and closes
  them normally.
- **`sx ticket list --next 10 --type consideration`** lists considerations when the type is
  asked for by name; only the default is bugs-only.
- **A consideration created without `--origin` and later re-typed to a bug** is treated as a
  bug you reported: closing it, or re-typing it again, needs your words. The protocol text
  tells agents to pass `--origin agent_found` so this does not happen to theirs.
- **`consider:` is a convention in the instructions**, like the other prefixes. No code reads it.
- **`AGENT_PROTOCOL.md` does not yet describe findings, merging or subject groups** from the
  previous ticket-system change. That gap is older than this ticket and is recorded separately.
- **The agent instruction changes are text.** Whether agents now file fewer placeholder bugs
  shows only over the next work sessions; no step here can prove it.
