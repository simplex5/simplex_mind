# Unity compile stale verdict — manual tests (SIMP-D2-118)
why am i doing animal town tests in simplex_mind?

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-07_unity-compile-stale-verdict-manual-tests_reviewed.md`. Ticket SIMP-D2-118 closes only on your marks.

**Verified against:** e789bc60c081b295bdb2b00be0b1c9edd9f9528c
**Covers:** src/utils/agent_skills/unity_compile_check.py, tests/test_unity_compile_check.py
**Branch under test:** animal-town — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before). The hook
lives on `animal-town` only; `develop`/`master` do not carry it.

What changed: the Stop/SubagentStop compile hook used to print `[unity-compile: clean …]` as
soon as `recompile_status` said `completed` or `up_to_date`. The Pipeline package's `recompile`
reads `EditorApplication.isCompiling` on the same tick as its `AssetDatabase.Refresh()`, so
`up_to_date` can describe the build that predates your edit. The hook now also requires the
newest `Library/ScriptAssemblies/*.dll` to be at least as new as the newest modified `.cs`;
while it is older it waits up to 30 s (re-issuing `recompile` every 5 polls) and then prints a
distinct `[unity-compile: stale … NOT verified …]` marker instead of `clean`.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
      **Section B must run in ONE Git Bash window** — B1 sets shell variables (`SID`, `P`)
      that every later step reads.
- [x ] `git branch --show-current` prints `animal-town`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `e789bc6` or later.
- [ x] The Unity editor has PROJECT_ANIMAL_TOWN open, in edit mode (not playing):
      ```
      unity command editor_status
      ```
      Pass: the Result column contains `"status":"ready"` and `"playMode":"stopped"`.
      <!-- src: com.unity.pipeline EditorStatusCommand; the hook defers with
           "[unity-compile: deferred — editor in play mode" while playMode != stopped -->
      Fail: `No Unity Editor instances found` — open the project in the Hub first.

---

## A. Automated proof (pytest, no editor needed)

- [ x] **A1. The hook's full test file passes, including the seven SIMP-D2-118 fixtures.**
      ```
      pytest tests/test_unity_compile_check.py
      ```
      Pass: last line `21 passed in …s`. <!-- src: tests/test_unity_compile_check.py — 14 pre-existing + 7 new -->
      Fail: any `FAILED tests/test_unity_compile_check.py::…` line. Paste the summary line under this box.
      evidence: 
      <user>@<host> MINGW64 /h/projects/simplex_mind (develop)
      $ git checkout animal-town
      Switched to branch 'animal-town'
      (venv)
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ pytest tests/test_unity_compile_check.py
      .....................                                                                                                                                                                                                                      [100%]
      21 passed in 3.34s
      (venv)
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $

- [x ] **A2. The stale-specific fixtures exist and pass (up_to_date + older DLL is NOT clean;
      editor rebuild inside the window → clean; late failed compile → errors; stale marker
      never blocks; a stale set is re-judged on a later stop once the DLL is fresh).**
      ```
      pytest tests/test_unity_compile_check.py -k stale
      ```
      Pass: `5 passed, 16 deselected in …s`.
      <!-- src: tests/test_unity_compile_check.py test_up_to_date_with_stale_dll_is_not_clean,
           test_stale_dll_becomes_clean_when_editor_rebuilds, test_stale_dll_then_failed_compile_reports_errors,
           test_decide_stale_is_distinct_marker_no_block, test_main_stale_verdict_is_rejudged_once_dll_is_fresh -->
      Fail: fewer than 5 selected, or any FAILED line.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ pytest tests/test_unity_compile_check.py -k stale
      .....                                                                                                                                                                                                                                      [100%]
      5 passed, 16 deselected in 3.69s
      (venv)
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $

---

## B. Live editor — the two halves of the verdict (Git Bash, one window, ~2 minutes)

Every hook run below is the exact way the harness runs it (a JSON Stop payload on stdin
through the `py` launcher). The session id `SID` minted in B1 is what B6 keys on.

- [ ] **B0. No other modified/untracked `.cs` in the project, so the hook's count reads `1`.**
      ```
      git -C /h/projects/PROJECT_ANIMAL_TOWN ls-files -m -o --exclude-standard -- '*.cs' | wc -l
      ```
      Pass: `0`.
      Expected-but-looks-like-a-bug: if this prints N > 0 (someone left edited scripts), every
      `K .cs changed` below reads `N+1` instead of `1` — that is the hook counting correctly,
      do not report; write N here: ____
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ git -C /h/projects/PROJECT_ANIMAL_TOWN ls-files -m -o --exclude-standard -- '*.cs' | wc -l
      5
      (venv)
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $

- [ x] **B1. Mint a session id and write a throwaway probe script; the DLL still predates it.**
      ```
      SID=simp118-$(date +%s); echo "SID=$SID"
      P=/h/projects/PROJECT_ANIMAL_TOWN/Assets/Core/Simp118Probe.cs
      printf '// SIMP-D2-118 probe - delete me\npublic static class Simp118Probe { public const int Marker = 1; }\n' > "$P"
      ls -la --time-style=+%H:%M:%S "$P" /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      ```
      Pass: two lines; the probe's time is LATER than `Assembly-CSharp.dll`'s time (the editor has
      not compiled it yet). Write them here — probe: ____ DLL: ____ SID: ____
      Fail: `No such file or directory` (the `Assets/Core` folder is the project's own script
      root and exists on `main`; check the project checkout).
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ SID=simp118-$(date +%s); echo "SID=$SID"
            P=/h/projects/PROJECT_ANIMAL_TOWN/Assets/Core/Simp118Probe.cs
            printf '// SIMP-D2-118 probe - delete me\npublic static class Simp118Probe { public const int Marker = 1; }\n' > "$P"
            ls -la --time-style=+%H:%M:%S "$P" /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      SID=simp118-1790561493
      -rw-r--r-- 1 <user> 197121     99 22:11:33 /h/projects/PROJECT_ANIMAL_TOWN/Assets/Core/Simp118Probe.cs
      -rwxr-xr-x 1 <user> 197121 997376 17:24:26 /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll*
      (venv)

- [x ] **B2. Clean verdict, corroborated: the hook recompiles and the DLL becomes newer than the probe.**
      ```
      echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
      ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      ```
      Pass: after 8–12 s (measured 8.3 s and 11.2 s on 2026-09-07) exactly one JSON line
      `{"systemMessage": "[unity-compile: clean \u2014 N s, 1 .cs changed]"}`
      <!-- src: unity_compile_check.py decide, outcome clean --> and the DLL time is now LATER
      than the probe time from B1. Write the DLL time here: ____
      Expected-but-looks-like-a-bug: `\u2014` is JSON's escape of the em dash in the marker —
      the terminal renders it as `—`; do not report.
      Fail: a `stale` marker here, `skipped — Pipeline server unreachable`, or the DLL time
      unchanged from B1.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
            ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      {"systemMessage": "[unity-compile: clean \u2014 10.6 s, 6 .cs changed]"}
      -rwxr-xr-x 1 <user> 197121 997376 22:12:22 /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll*
      (venv)

- [x ] **B3. Stale verdict: a content-free touch makes the source newer than the DLL, Unity
      compiles nothing (it hashes script content), and the hook refuses to call it clean.**
      ```
      sleep 2; touch "$P"; ls -la --time-style=+%H:%M:%S "$P"
      echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
      ```
      Pass: after ~30–35 s (the hook waits its full window — measured 34 s) exactly one JSON line
      beginning
      `{"systemMessage": "[unity-compile: stale \u2014 recompile_status said up_to_date but the newest ScriptAssemblies DLL (HH:MM:SS) predates the last .cs write (HH:MM:SS) after NN s; NOT verified \u2014 run `unity command recompile`, poll `recompile_status`, and confirm the DLL mtime is newer]"}`
      <!-- src: unity_compile_check.py decide, outcome stale --> where the first time equals the
      DLL time you wrote in B2 and the second equals the probe time printed by this step's `ls`.
      The word `clean` must NOT appear.
      Expected-but-looks-like-a-bug: this stale verdict is correct — no DLL was produced, and the
      hook cannot tell a no-op touch from an edit the editor has not noticed yet; that is the
      whole point of the ticket. Do not report the 30 s wait either: it is the bounded window.
      Fail: a `clean` marker, or a `stale` marker whose two times are not the B2/B3 times.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ sleep 2; touch "$P"; ls -la --time-style=+%H:%M:%S "$P"
            echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
      -rw-r--r-- 1 <user> 197121 99 22:13:50 /h/projects/PROJECT_ANIMAL_TOWN/Assets/Core/Simp118Probe.cs
      {"systemMessage": "[unity-compile: stale \u2014 recompile_status said up_to_date but the newest ScriptAssemblies DLL (22:12:22) predates the last .cs write (22:13:50) after 32 s; NOT verified \u2014 run `unity command recompile`, poll `recomp
      ile_status`, and confirm the DLL mtime is newer]"}
      (venv)

- [ x] **B4. An unchanged stale set is NOT re-polled on the next stop (no second 30 s wait).**
      ```
      time (echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py)
      ```
      Pass: no JSON line at all, and `real` under 5 s. <!-- src: unity_compile_check.py main —
           same fingerprint + last_outcome stale + DLL still older → _done("skipped", "no-cs-change") -->
      Fail: another `stale` marker after ~30 s, or any `clean` marker.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ time (echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py)

      real    0m0.258s
      user    0m0.000s
      sys     0m0.015s
      (venv)

- [ x] **B5. A real edit clears the stale state: new content → recompile → corroborated clean.**
      ```
      printf '// SIMP-D2-118 probe - delete me\npublic static class Simp118Probe { public const int Marker = 2; }\n' > "$P"
      echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
      ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      ```
      Pass: one `{"systemMessage": "[unity-compile: clean \u2014 N s, 1 .cs changed]"}` line and
      the DLL time is LATER than the probe time from B3. Write the DLL time here: ____
      Fail: a `stale` marker (the editor did not pick up a genuine content change — report with
      both times), or the DLL time equal to B2's.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ printf '// SIMP-D2-118 probe - delete me\npublic static class Simp118Probe { public const int Marker = 2; }\n' > "$P"
            echo '{"hook_event_name":"Stop","session_id":"'$SID'"}' | py src/utils/agent_skills/unity_compile_check.py
            ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      {"systemMessage": "[unity-compile: clean \u2014 3.1 s, 6 .cs changed]"}
      -rwxr-xr-x 1 <user> 197121 997376 22:15:58 /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll*
      (venv)

- [x ] **B6. Evidence anchored to this run: hooks.db holds exactly the four verdicts B2–B5 logged
      under your `SID`, in order.**
      ```
      py -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); rows=c.execute('select outcome,reason from hook_events where hook=\"unity_compile_check\" and session_id=? order by id',(sys.argv[1],)).fetchall(); print(rows); print('OUTCOMES', [r[0] for r in rows])" $SID
      ```
      Pass: last line `OUTCOMES ['clean', 'stale', 'skipped', 'clean']`.
      <!-- src: unity_compile_check.py main _done → hook_state.log_event(HOOK, session_id, "invocation", outcome, reason) -->
      The `stale` row's reason lists the statuses the hook saw while waiting (`up_to_date,…`).
      Fail: `OUTCOMES []` (wrong SID or wrong working directory — run from `/h/projects/simplex_mind`),
      a missing `'stale'`, or fewer than four entries.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ py -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); rows=c.execute('select outcome,reason from hook_events where hook=\"unity_compile_check\" and session_id=? order by id',(sys.argv[1],)).fetchall(); print(rows); print('OUTCOMES', [r[0] for r in rows])" $SID
      [('clean', 'compiling,compiling,compiling,compiling,compiling,completed'), ('stale', 'up_to_date,up_to_date,up_to_date,up_to_date,up_to_date,up_to_date'), ('skipped', 'no-cs-change'), ('clean', 'compiling,compiling,completed')]
      OUTCOMES ['clean', 'stale', 'skipped', 'clean']
      (venv)

- [ ] **B7. Cleanup: remove the probe and let the editor rebuild without it.**
      ```
      rm -f "$P" "$P.meta"
      unity command recompile
      sleep 12
      unity command recompile_status
      ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
      git -C /h/projects/PROJECT_ANIMAL_TOWN status --short | grep -c Simp118
      ```
      Pass: `recompile` answers `{"status":"compiling","message":"Recompilation started. Poll recompile_status until completed."}`,
      `recompile_status` answers `{"status":"completed","failed":false,"errors":[]}`,
      <!-- src: com.unity.pipeline RecompileCommand.Recompile / RecompileStatus --> the DLL time
      is LATER than the time you wrote in B5, and the last line is `0`.
      Expected-but-looks-like-a-bug: `grep -c` prints `0` and exits 1 when nothing matches —
      the `0` is the pass, do not report the exit code. If `recompile` answers `up_to_date`
      instead of `compiling`, that is the very race this ticket is about (the editor noticed the
      deletion a tick later): wait 20 s, re-run the `ls` line, and pass on the DLL time alone.
      Fail: the DLL time unchanged after the extra wait, or a count other than `0`.
      evidence:
      <user>@<host> MINGW64 /h/projects/simplex_mind (animal-town)
      $ rm -f "$P" "$P.meta"
            unity command recompile
            sleep 12
            unity command recompile_status
            ls -la --time-style=+%H:%M:%S /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll
            git -C /h/projects/PROJECT_ANIMAL_TOWN status --short | grep -c Simp118
      Error: Multiple Unity Editors are running with Pipeline servers:

      1. PROJECT_ANIMAL_TOWN (localhost:7801) - H:\projects\PROJECT_ANIMAL_TOWN
      2. PROJECT_ANIMAL_TOWN_digger (localhost:7803) - H:\projects\PROJECT_ANIMAL_TOWN_digger

      Pass --project-path <path> with one of the project paths listed above to choose one, or run the command from inside one of those project directories.
      Code: AMBIGUOUS_EDITOR

      For more details:
      - Run unity logs to view recent activity.
      - Log file: C:\Users\<user>\AppData\Roaming\UnityHub\logs\cli-log.json
      - Re-run with --verbose for full error details.
      Error: Multiple Unity Editors are running with Pipeline servers:

      1. PROJECT_ANIMAL_TOWN (localhost:7801) - H:\projects\PROJECT_ANIMAL_TOWN
      2. PROJECT_ANIMAL_TOWN_digger (localhost:7803) - H:\projects\PROJECT_ANIMAL_TOWN_digger

      Pass --project-path <path> with one of the project paths listed above to choose one, or run the command from inside one of those project directories.
      Code: AMBIGUOUS_EDITOR

      For more details:
      - Run unity logs to view recent activity.
      - Log file: C:\Users\<user>\AppData\Roaming\UnityHub\logs\cli-log.json
      - Re-run with --verbose for full error details.
      -rwxr-xr-x 1 <user> 197121 997376 22:15:58 /h/projects/PROJECT_ANIMAL_TOWN/Library/ScriptAssemblies/Assembly-CSharp.dll*
      0
      (venv)

---
## Known limits

- The original race (editor answers `up_to_date`, then notices the file ~15 s later and rebuilds
  inside the window → `clean`) cannot be forced by hand; it is covered only by the fixture
  `test_stale_dll_becomes_clean_when_editor_rebuilds`. B3 reproduces the *stale* branch
  deterministically instead (a touch the editor never compiles).
- A compile that fails late inside the stale window (→ the errors block) is fixture-only
  (`test_stale_dll_then_failed_compile_reports_errors`).
- Re-judging a stale set on a later stop after the editor rebuilt on its own is fixture-only
  (`test_main_stale_verdict_is_rejudged_once_dll_is_fresh`); B5 exercises the ordinary
  "new content → new fingerprint" path instead.
- By design, a tool that rewrites a `.cs` with identical content (Write with unchanged text)
  now costs one 30 s wait and a `stale` marker at the next stop; it is not a defect.
- The `stale` marker never blocks the stop; only compiler errors do (unchanged behaviour).
- `testing/` is not tracked on `animal-town`; this checklist is a local file recorded on the
  ticket, not a commit.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex`/`pytest` on PATH for this terminal window |
| `unity command editor_status` | Pipeline CLI: editor ready/compiling/playMode; read-only |
| `git -C … ls-files -m -o --exclude-standard -- '*.cs'` | The modified/untracked `.cs` set the hook fingerprints; read-only |
| `pytest tests/test_unity_compile_check.py [-k stale]` | The hook's contract tests (hermetic, tmp DBs) |
| `echo '{…Stop…}' \| py src/utils/agent_skills/unity_compile_check.py` | Runs the Stop hook exactly as the harness does; triggers a real editor recompile (domain reload) and writes one row to `database/hooks.db` |
| `touch "$P"` | Bumps the probe's mtime without changing content |
| `time ( … )` | Prints how long the hook run took (`real`) |
| `py -c "import sqlite3 …" $SID` | Reads this run's rows from `database/hooks.db`; read-only |
| `unity command recompile` / `recompile_status` | Pipeline CLI: force a recompile (domain reload) / read its last status |
| `rm -f "$P" "$P.meta"` | Deletes the probe and its Unity meta file |

No model calls and no pushes anywhere in this checklist. Each hook run and `unity command
recompile` reloads the editor's script domain (a few seconds of editor stall).
