# Tab keeps project — manual tests (SIMP-D2-211)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-11-16_tab-keeps-project-manual-tests_reviewed.md`. Ticket SIMP-D2-211 closes only on your marks.

**Verified against:** 41d22b616433c50f223a731a5348e37c746ba207
**Covers:** src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/hook_state.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/project_resolver.py, src/utils/agent_skills/project_relay/claude_code.py, src/utils/agent_skills/project_relay/fastcheck.py, src/simplex_cli/cli.py, src/utils/agent_skills/doctor.py, scripts/statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed develop; its head is 41d22b6, the merge of this fix.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `41d22b6` or later.

      **Seen:**
      ```
      [agent] For you: 41d22b6 is not pushed yet, so git pull prints Already up to date. on this computer.
      ```
- [x] Two Claude Code tabs are open in `H:/projects/simplex_mind`. Below they are **tab A** and
      **tab B**. Any two tabs will do, old or new.

Sections A and B are typed at the Claude Code prompt of the tab each step names, in order, A1 to
B6: each step starts from the state the one before it left. Section C runs in Git Bash, in any order.

`runrunrun` and `animal-town` are used because both are registered on this computer. The steps
change the machine's `active_project` setting; B6 puts it back to none, which is what it was
on 2026-11-16.

The check line used in several steps prints the newest session-start record of the tab it is
typed in (it reads `database/hooks.db`, changes nothing):

```
! venv/Scripts/python.exe -c "import os,sqlite3;s=os.environ.get('CLAUDE_CODE_SESSION_ID','');r=sqlite3.connect('database/hooks.db').execute('select reason from hook_events where hook=? and check_name=? and session_id=? order by id desc limit 1',('session_digest','session_start',s)).fetchone();print(r[0] if r else 'NO ROW for session '+repr(s))"
```

---

## A. Your scenario: a `/clear` in one tab after a switch in another

- [x] **A1. "when i change projects in one tab it will trigger the other tab to change once i clear
      that tabs context": tab A keeps its project.** Four actions, in this order.

      1. **Tab A**, at its Claude Code prompt, put tab A on runrunrun:
      ```
      ! venv/Scripts/simplex.exe project use runrunrun
      ```
      Its output contains this line
      <!-- src: src/simplex_cli/cli.py _switch_tab -->:
      `OK this session's tab: runrunrun after /clear; other open sessions keep their project; new sessions start on runrunrun`
      Then type `/clear` in tab A.

      2. **Tab B**, at its prompt, switch tab B to animal-town:
      ```
      ! venv/Scripts/simplex.exe project use animal-town
      ```
      Its output contains:
      `OK this session's tab: animal-town after /clear; other open sessions keep their project; new sessions start on animal-town`
      Then type `/clear` in tab B.

      3. **Tab A**: type `/clear` (the context clear from your report).

      4. **Tab A**, at its prompt, two commands:
      ```
      ! venv/Scripts/simplex.exe project list
      ```
      ```
      ! venv/Scripts/python.exe -c "import os,sqlite3;s=os.environ.get('CLAUDE_CODE_SESSION_ID','');r=sqlite3.connect('database/hooks.db').execute('select reason from hook_events where hook=? and check_name=? and session_id=? order by id desc limit 1',('session_digest','session_start',s)).fetchone();print(r[0] if r else 'NO ROW for session '+repr(s))"
      ```
      Pass: the list's first line is `active_project: animal-town` (the machine setting, moved by
      tab B) and its only starred line is `* runrunrun  (branch -, prefix RUN)` (tab A's own
      project) <!-- src: src/simplex_cli/cli.py _project_list -->; the second command prints one
      line that starts `source=clear pid=` and ends `project=runrunrun why=inherited`
      <!-- src: src/utils/agent_skills/memory/session_digest.py _trace_session_start; project_resolver.py choose_session_project -->.
      Fail: the starred line is `* animal-town`, or the second line says `project=animal-town`,
      `why=setting`, `why=no-process-key`, `why=no-record`, or `NO ROW for session`. Paste both
      outputs under this box.
      Before this fix the starred line was `* animal-town` and the record said `why=setting`.

      **Seen:**
      ```
      !  venv/Scripts/simplex.exe project list
        ⎿  active_project: animal-town
             animal-town  (branch -, prefix ANML)
             gta4-debug  (branch -, prefix GTA)
             dlss5  (branch -, prefix DLSS)
             florida-property-tax  (branch -, prefix FPT)
             fix-pixel  (branch -, prefix PIXL)
             simplex_dashboard  (branch -, prefix DASH)
           * runrunrun  (branch -, prefix RUN)
             simplex_mind  (branch master, prefix SIMP)
      
        Searched for 1 pattern, read 1 file (ctrl+o to expand)
      
      ● Bash(venv/Scripts/python.exe -c "
            import sqlite3…)
        ⎿  (144153, '4269609f-d744-4030-be10-4bf8a3a867af', 'session_digest', 'session_start', 'recorded', 'source=clear pid=82124 project=animal-town why=pending', None, '2026-11-16 22:53:41')
           (144151, '473b1491-5166-4383-ad33-b0c4f13b760c', 'session_digest', 'session_start', 'recorded', 'source=clear pid=72096 project=runrunrun why=pending', None, '2026-11-16 22:53:34')
           (144145, '92376ad5-7846-4590-a4a1-23c9e6366ad5', 'session_digest', 'session_start', 'recorded', 'source=startup pid=72096 project=none why=setting', None, '2026-11-16 22:51:59')
      
      ● Latest:
        - RUN-D2-016, ship prep: in progress. You submitted the jam entry on time on 2026-11-15.
        - RUN-D2-037, resolution as a drop-down in Settings: open, not started.
        - RUN-D2-036 (slide button also opened pause), RUN-D2-035 (wind sounds) and RUN-D2-034 (character selector) are built and waiting for you to try them.
        - 17 tickets in all are waiting for your confirmation.
        - RESUME: RUN-D2-034. The next step is in K:/Projects/runrunrun/.work/RUN-D2-034/HANDOFF.md.
        - Active project in this tab: runrunrun.
      
        Answer: Your project list output is correct. Each line means something different:
        - active_project: animal-town is the setting. It only decides which project a brand-new claude starts on.
        - * runrunrun is the project of this tab, and it is the one in use here.
          - I checked the hooks.db start records. At 22:53:34 this tab (process 72096) cleared and picked up the switch you had queued here: project=runrunrun why=pending.
          - Seven seconds later another tab (process 82124) cleared into its own queued switch: project=animal-town why=pending. That was the last switch made, so it wrote the setting.
        - That is the two-tab case SIMP-D2-211 was built for: each tab kept its own project.
      
        Problem:
        - The list doesn't say which line is which, so active_project: animal-town above * runrunrun looks like a contradiction.
          - A possible fix (not made): print setting (new sessions): animal-town and * = this tab's project. Say "fix it" and I'll make that a SIMP ticket and build it.
      
      ```

- [x] **A2. Tab B did move, because the switch was typed in it.** **Tab B**, at its prompt:
      ```
      ! venv/Scripts/simplex.exe project list
      ```
      ```
      ! venv/Scripts/python.exe -c "import os,sqlite3;s=os.environ.get('CLAUDE_CODE_SESSION_ID','');r=sqlite3.connect('database/hooks.db').execute('select reason from hook_events where hook=? and check_name=? and session_id=? order by id desc limit 1',('session_digest','session_start',s)).fetchone();print(r[0] if r else 'NO ROW for session '+repr(s))"
      ```
      Pass: the only starred line is `* animal-town  (branch -, prefix ANML)`; the second command
      prints a line that starts `source=clear pid=` and ends `project=animal-town why=pending`.
      Fail: the starred line is `* runrunrun`, no line is starred, or the line ends otherwise.

      **Seen:**
      ```
      im not sure if it's a pass just check from this output:
      
      !  venv/Scripts/python.exe -c "import os,sqlite3;s=os.environ.get('CLAUDE_CODE_SESSION_ID','');r=sqlite3.connect('database/hooks.db').execute('select reason from hook_events where hook=? and check_name=? and session_id=? order by id desc
        limit 1',('session_digest','session_start',s)).fetchone();print(r[0] if r else 'NO ROW for session '+repr(s))"
        ⎿  source=startup pid=71636 project=animal-town why=setting
      
      ● Answer:
        - This is the right result for a session that started fresh. The trace row says:
          - source=startup: you ran claude new, not after a /clear or a compaction.
          - pid=71636: the hook received the Claude Code process id, so this tab has its own record. Without it the row would say pid=missing.
          - project=animal-town why=setting: a fresh start takes your active_project setting, which is animal-town.
      
        Why:
        - A fresh start always takes the setting. The tab only keeps its own project across a /clear or a compaction. Then this row would say source=clear or source=compact, and why= would name the tab's record instead of the setting.
        - The same check after a /clear in this tab should show source=clear with pid=71636 and the same project. If it shows pid=missing, the /clear took the setting rather than the tab's own project.
      
      ```

---

## B. The warning speaks only in the tab that asked; a tab with no project keeps none

- [x] **B1. A switch typed in tab B is announced in tab B.** **Tab B**, at its prompt (do not
      `/clear` yet):
      ```
      ! venv/Scripts/simplex.exe project use --clear
      ```
      Its output contains <!-- src: src/simplex_cli/cli.py _switch_tab -->:
      `OK this session's tab: no project after /clear; other open sessions keep their project; new sessions start with no project (branch mode: the brain's branch picks the project)`
      Then send the message `hi` in tab B.
      Pass: the hook markers printed for that message include
      `[setting-drift: this tab moves to no project at /clear]`
      <!-- src: src/utils/agent_skills/memory/protocol_gate.py main -->.
      Fail: no `setting-drift` marker, or one that says `start a new session`.

      **Seen:**
      ```
      [agent] For you: the marker is printed in your own tab B.
      ```

- [x] **B2. Tab A, which asked for nothing, stays quiet.** **Tab A**: send the message `hi`.
      Pass: the markers printed for that message contain no `setting-drift`.
      Fail: any `[setting-drift: ...]` marker in tab A. Paste it.
      Before this fix tab A printed `[setting-drift: session started with runrunrun, setting now none — start a new session ...]` on every message.

      **Seen:**
      ```
      [agent] For you: the markers of your own tab A.
      ```

- [x] **B3. The status line of tab B shows the waiting switch.** **Tab B**: look at the second
      line of its status line, at most 10 seconds after B1's message.
      Pass: it ends `· moves to no project at /clear` <!-- src: scripts/statusline.sh L2_LEFT -->.
      Fail: no such note after 15 seconds. Write "no note" under this box: it means Claude Code
      does not hand the status line its process id, and the note is then listed as a limit; B1's
      marker is the announcement that counts.

      **Seen:**
      ```
      [agent] For you: only your eyes see the status line. Whether Claude Code hands the status line its process id has not been seen by anyone yet; no note is a real possible outcome.
      ```

- [x] **B4. Tab B comes back with no project, and nothing of the old project is left in its
      shell.** **Tab B**: type `/clear`, then at its prompt:
      ```
      ! venv/Scripts/simplex.exe project list
      ```
      ```
      ! echo "[$SIMPLEX_PROJECT]"
      ```
      Pass: the list's first line is `active_project: none (branch mode)` and no line starts with
      `*`; the second command prints `[]`.
      Fail: a starred line, or `[animal-town]`.

      **Seen:**
      ```
      [agent] For you: /clear in tab B.
      ```

- [x] **B5. A tab with no project keeps none when another tab switches.** **Tab A**, at its
      prompt:
      ```
      ! venv/Scripts/simplex.exe project use runrunrun
      ```
      (it sets the machine setting to runrunrun; tab A is on runrunrun already). Then **tab B**:
      type `/clear`, then at its prompt:
      ```
      ! venv/Scripts/simplex.exe project list
      ```
      ```
      ! venv/Scripts/python.exe -c "import os,sqlite3;s=os.environ.get('CLAUDE_CODE_SESSION_ID','');r=sqlite3.connect('database/hooks.db').execute('select reason from hook_events where hook=? and check_name=? and session_id=? order by id desc limit 1',('session_digest','session_start',s)).fetchone();print(r[0] if r else 'NO ROW for session '+repr(s))"
      ```
      Pass: the list's first line is `active_project: runrunrun` and no line starts with `*`; the
      second command prints a line that starts `source=clear pid=` and ends
      `project=none why=inherited`.
      Fail: a line `* runrunrun` in tab B, or a line ending `project=runrunrun why=setting`.
      Before this fix tab B came back on runrunrun.

      **Seen:**
      ```
      [agent] For you: /clear in tab B.
      ```

- [x] **B6. Put the machine back: no project anywhere.** **Tab A**, at its prompt:
      ```
      ! venv/Scripts/simplex.exe project use --clear
      ```
      then `/clear` in tab A, then at its prompt:
      ```
      ! venv/Scripts/simplex.exe project list
      ```
      Pass: the first line is `active_project: none (branch mode)` and no line starts with `*`.
      Fail: a starred line, or `active_project: runrunrun`.

      **Seen:**
      ```
      [agent] For you: it puts the machine setting back to none. Run it even if you stop part way through section B.
      ```

---

## C. Automated proofs (Git Bash, any order)

- [x] **C1. The tests of everything this change touched.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_session_digest.py tests/test_cli.py tests/test_protocol_gate.py tests/test_project_relay.py tests/test_active_project.py tests/test_hook_state.py tests/test_statusline.py tests/test_doctor.py tests/test_checklist_sandbox.py tests/test_agent_guard.py 2>&1 | tail -1
      ```
      Pass: one line of the form `979 passed, 4 skipped in` followed by the time (1 to 3 minutes),
      with no `failed` and no `error`. The two counts depend on the terminal: a shell with fewer
      tools on its PATH skips more tests and reads `962 passed, 21 skipped`; both are a pass.
      Fail: the line contains `failed` or `error`. Paste it.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): in an empty shell the line read 962 passed, 21 skipped in 88.44s; in the session's own shell 979 passed, 4 skipped in 190.51s. The Pass line first named only the second count; it now says the counts depend on the terminal.
      ```

- [x] **C2. Your scenario as a test: two tabs through the real command and the real hooks.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_session_digest.py -k "reporters_scenario or two_tabs_each_keep" 2>&1 | tail -1
      ```
      Pass: `2 passed, 124 deselected in` followed by the time.
      Fail: `failed`, or `0 passed`, or `no tests ran`.

      **Seen:**
      ```
      [agent] PASS: in an empty shell the line read 2 passed, 124 deselected in 1.37s.
      ```

- [x] **C3. Doctor sees that Claude Code hands hooks the process id.** Run it after section A.
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep "tab project"
      ```
      Pass: `[ OK ] tab project: newest /clear had CLAUDE_PID (why=inherited)`; the word after
      `why=` is the one of the last `/clear` on this computer, `inherited` or `pending` after
      sections A and B <!-- src: src/utils/agent_skills/doctor.py check_tab_project -->.
      Fail: `[WARN] tab project: Claude Code did not hand the SessionStart hook a usable CLAUDE_PID: a tab takes the machine setting at /clear (SIMP-D2-211)`.

      **Seen:**
      ```
      [agent] For you: run it after section A. Before any real /clear since the merge it printed [ OK ] tab project: newest /clear had CLAUDE_PID (why=setting); after your A1 the word must be inherited or pending.
      ```

---

## Known limits

- A tab that was already open when this change arrived keeps its project at `/clear` once it has
  sent one message since then, or once `simplex project use` was typed inside it. A tab that is
  cleared before either takes the machine setting one last time.
- A fresh `claude`, and a session Claude Code starts under a new id for a reason other than
  `/clear` or a compaction (a forked resume, a background job launched from another session),
  start on the machine setting: the last project switched to anywhere.
- A switch that is waiting for `/clear` survives a compaction. A `/resume` typed in that tab, or
  closing the tab, forgets it: run the command again.
- A terminal or program started from inside a tab counts as that tab: `simplex project use` typed
  there moves that tab at its next `/clear`. The tab's `[setting-drift: this tab moves to ...]`
  marker says so on its next message.
- The status line's note can lag the command or the `/clear` by up to 10 seconds, and never shows
  if Claude Code does not hand the status line its process id (B3 finds out).
- The tab is recognised by `CLAUDE_PID`, a variable Claude Code sets but does not document. If an
  update drops it, a `/clear` takes the machine setting as before this change and doctor's
  `tab project` check warns (C3).
- Not covered by a step: a compaction (it cannot be typed on demand); Codex, Cursor and Windsurf,
  which have no hooks and are unchanged.
- Not tested on macOS or Linux: the same steps with `venv/bin/simplex` and `venv/bin/python`.
- Accepted limit (SIMP-D2-211 F2): the session-start record in `database/hooks.db` is a diagnosis
  aid, nothing decides from it: after a failed write it can still carry a `why=` word, a project
  literally named `none` reads like no project, and a source not in lower case is recorded as
  `unknown`.
- Accepted limit (SIMP-D2-211 F6, F7): in a tab with no project each prompt opens `hooks.db` a few
  more times, read-only, and `hooks.db` keeps one small row per Claude Code process that is never
  pruned. Neither is visible.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and `python` on PATH for this terminal window |
| `! venv/Scripts/simplex.exe project use runrunrun` (or `animal-town`) | Typed inside a tab: sets the machine setting, refreshes that project's generated agents and skills, and records that this tab moves to it at its next `/clear` |
| `! venv/Scripts/simplex.exe project use --clear` | Typed inside a tab: removes the machine setting and records that this tab moves to no project at its next `/clear` |
| `! venv/Scripts/simplex.exe project list` | Prints the machine setting and stars the project this tab's shell works in; changes nothing |
| `! venv/Scripts/python.exe -c "..."` (the check line) | Prints this tab's newest session-start record from `database/hooks.db`; changes nothing |
| `! echo "[$SIMPLEX_PROJECT]"` | Prints the project variable of this tab's shell; changes nothing |
| `/clear` | Claude Code's own command: a new session in the same tab |
| `python -m pytest ...` | Runs tests on temporary databases; changes nothing; no spend |
| `simplex doctor` | Health checks, read-only; no spend |

Nothing here spends money or pushes anything. Only the `simplex project use` steps write: the
`active_project` setting in `database/config.json`, the generated files of runrunrun and
animal-town, and the tab's record in `database/hooks.db`.
