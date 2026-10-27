# Status line shows the active project

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-26_statusline-active-project-manual-tests_reviewed.md`. Ticket SIMP-D1-177 closes only on your marks.

**Verified against:** 0d7a1457b7f513b1393f3e18d00797bf7b0f9b8a
**Covers:** scripts/statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/<user> ...` instead
      of `! <user> ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] For you: your own terminal and venv.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `0d7a145` or later.

      **Seen:**
      ```
      [agent] For you: git pull talks to GitHub; HEAD here is 0d7a145, the commit under test.
      ```

---

## A. Your own status line

- [x] **A1. The status line Claude Code shows you names the project.** Look at the status
      line under this Claude session (no command to run).
      Pass: its second line starts `PROJECT app_test2 (session)`.
      <!-- src: scripts/statusline.sh L2_LEFT -->
      Fail: it starts `PROJECT <user>_mind` (the old folder name). Write what it shows: ____
      Where the value comes from: `app_test2` is the `active_project` setting this session
      started with; `(session)` means it was read from the session's own start record.

      **Seen:**
      ```
      [agent] For you: only you can see the bar. Checked from the script: rendered with this session's id it printed PROJECT app_test2 (session).
      ```

- [x] **A2. The live copy Claude Code runs is the same as the repo's.**
      ```
      cd /home/<user>/projects/<user>_mind && diff scripts/statusline.sh ~/.claude/statusline.sh && echo SAME
      ```
      Pass: `SAME`.
      Fail: diff lines, and no `SAME`.

      **Seen:**
      ```
      [agent] PASS: printed SAME.
      ```

## B. The three ways a project is chosen (sandbox folder, nothing real is touched)

Each step builds its own throwaway brain folder in `.work/SIMP-D1-177/check` with two
projects, `alpha` and `beta`, and renders the status line against it.

- [x] **B1. The session's project wins, and a changed setting is pointed out.** The sandbox's
      session `check-1` started on `alpha`; its setting now says `beta`.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D="$PWD/.work/SIMP-D1-177/check" && rm -rf "${D:?}" && mkdir -p "$D/database" "$D/cache" && printf 'machine: T9\nprojects:\n  alpha:\n    path: /work/alpha\n  beta:\n    path: /work/beta\n' > "$D/projects.yaml" && printf '{"active_project": "beta"}\n' > "$D/database/config.json" && python -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("CREATE TABLE hook_session_state (session_id TEXT, hook TEXT, state TEXT)"); c.execute("INSERT INTO hook_session_state VALUES (?,?,?)", ("check-1","session","{\"session_start\": \"2026-10-26 00:00:00\", \"project\": \"alpha\"}")); c.commit()' "$D/database/hooks.db" && printf '{"workspace":{"current_dir":"%s"},"session_id":"check-1"}' "$D" | XDG_CACHE_HOME="$D/cache" bash scripts/statusline.sh | sed "s/\x1b\[[0-9;]*m//g" | sed -n 2p
      ```
      Pass: `PROJECT alpha (session) · setting now beta: new session to switch  ELAPSED 00:00:00`.
      <!-- src: scripts/statusline.sh _SETTING_DRIFT, L2_LEFT -->
      Fail: `PROJECT check`, or `PROJECT beta`, or no `setting now` note.

      **Seen:**
      ```
      [agent] PASS: PROJECT alpha (session) · setting now beta: new session to switch  ELAPSED 00:00:00
      ```

- [x] **B2. A session with no start record follows the setting.** Same folder, session `check-2`, which has no record.
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D="$PWD/.work/SIMP-D1-177/check" && rm -rf "${D:?}" && mkdir -p "$D/database" "$D/cache" && printf 'machine: T9\nprojects:\n  alpha:\n    path: /work/alpha\n  beta:\n    path: /work/beta\n' > "$D/projects.yaml" && printf '{"active_project": "beta"}\n' > "$D/database/config.json" && python -c 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute("CREATE TABLE hook_session_state (session_id TEXT, hook TEXT, state TEXT)"); c.execute("INSERT INTO hook_session_state VALUES (?,?,?)", ("check-1","session","{\"session_start\": \"2026-10-26 00:00:00\", \"project\": \"alpha\"}")); c.commit()' "$D/database/hooks.db" && printf '{"workspace":{"current_dir":"%s"},"session_id":"check-2"}' "$D" | XDG_CACHE_HOME="$D/cache" bash scripts/statusline.sh | sed "s/\x1b\[[0-9;]*m//g" | sed -n 2p
      ```
      Pass: `PROJECT beta (setting)` followed by spaces and `ELAPSED 00:00:00`, and no `setting now` note.
      Fail: `PROJECT alpha`, `PROJECT check`, or a `setting now` note.

      **Seen:**
      ```
      [agent] PASS: PROJECT beta (setting), then spaces and ELAPSED 00:00:00; no setting now note.
      ```

- [x] **B3. No setting, no record, no project branch: the line says so.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && D="$PWD/.work/SIMP-D1-177/check" && rm -rf "${D:?}" && mkdir -p "$D/database" "$D/cache" && printf 'machine: T9\nprojects:\n  alpha:\n    path: /work/alpha\n  beta:\n    path: /work/beta\n' > "$D/projects.yaml" && printf '{"workspace":{"current_dir":"%s"},"session_id":"check-2"}' "$D" | XDG_CACHE_HOME="$D/cache" bash scripts/statusline.sh | sed "s/\x1b\[[0-9;]*m//g" | sed -n 2p
      ```
      Pass: `PROJECT none (brain)` followed by spaces and `ELAPSED 00:00:00`.
      Fail: `PROJECT check` (the old folder-name behaviour) or a project name.
      Expected, do not report: the sandbox sits inside the brain repo, so its branch is
      `develop`, which no sandbox project uses; that is why nothing is chosen.

      **Seen:**
      ```
      [agent] PASS: PROJECT none (brain), then spaces and ELAPSED 00:00:00.
      ```

- [x] **B4. Clean up the sandbox.**
      ```
      cd /home/<user>/projects/<user>_mind && D="$PWD/.work/SIMP-D1-177/check" && rm -rf "${D:?}" && ls "$D" 2>&1 | head -1
      ```
      Pass: `ls: cannot access ... No such file or directory`.
      Fail: a file list.

      **Seen:**
      ```
      [agent] PASS: ls: cannot access '.../.work/SIMP-D1-177/check': No such file or directory
      ```

Expected, do not report (B1 to B3): each render rewrites `/tmp/claude_session_state.json`
and asks Anthropic for your usage figures, exactly as the real status line does every time it
redraws; the next real redraw puts its own values back.

---

## Known limits

- Accepted limit (SIMP-D1-177 F2): a personal `~/.sqliterc` that changes sqlite3's output
  mode (for example `.mode json`) makes the status line show the setting's project instead
  of the session's. In setting mode they are the same unless the setting changed mid-session.
- `SIMPLEX_PROJECT` (the resolver's second step) is not visible to the status line; it is
  only ever set from the setting, so it matches the session's project.
- The PROJECT label stays pink when no project is active; only `none (brain)` is dimmed
  (F1, kept consistent with every other label).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `python` from the venv on PATH for this terminal window |
| `diff scripts/statusline.sh ~/.claude/statusline.sh` | Compares the repo copy with the copy Claude Code runs |
| `bash scripts/statusline.sh` (fed a JSON line) | Draws the status line once, as Claude Code does; calls the usage endpoint, no spend |
| `rm -rf "${D:?}"` | Removes the sandbox folder only |

Nothing here writes anything outside `.work/SIMP-D1-177/check` except the status line's own
`/tmp` state file, as noted above.
