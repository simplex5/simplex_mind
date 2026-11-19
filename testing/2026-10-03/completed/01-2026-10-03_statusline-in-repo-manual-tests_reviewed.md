# Statusline in repo — manual tests (SIMP-D2-143)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: scripts/statusline.sh has been the tracked reference copy since 2026-10-03 and later statusline work built on it; the per-type DONE and AWAITING rows are still in it and on screen every day; the agent pass marked 8 of 11. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-03_statusline-in-repo-manual-tests_reviewed.md`. Ticket SIMP-D2-143 closes only on your marks.

**Verified against:** 4615ac402ed4e79e57d9413661750f811f84fe05; steps A1, C1 corrected on 2026-10-19 against 0b1b8e2 for later code (SIMP-L3-047); PRE3 and C1 corrected on 2026-11-17 against cdc2b95 (SIMP-D2-214)
**Covers:** scripts/statusline.sh, CLAUDE.md, src/utils/agent_skills/manifest.md, tests/test_statusline.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: your statusline script (`~/.claude/statusline.sh`, with the SIMP-D2-141
per-type ticket rows) was never in the repo. A copy now lives at `scripts/statusline.sh`
on develop and is pushed to origin. Master was not touched.

Correction 2026-10-03 (SIMP-D2-144): an automated security review of the new file found
two problems that were already in the script. Both copies are fixed: the login token no
longer appears in the process list during the usage fetch, and numbers read back from
cache files are checked before use (on Linux/macOS the caches also moved out of the
shared `/tmp`). Nothing looks different on screen. C1 and D2 cover it.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `4615ac4` or later (`git merge-base --is-ancestor 4615ac4 HEAD && echo carried` prints `carried`).

---

## A. The script is on origin/develop, and only there

- [ ] **A1. origin/develop carries the script and origin/master does not.**
      ```
      git fetch origin && echo "develop=$(git ls-tree origin/develop scripts/statusline.sh | grep -c .) master=$(git ls-tree origin/master scripts/statusline.sh | grep -c .)"
      ```
      Pass: `develop=1 master=1`. (On 2026-10-03 it was `master=0`; the script has reached master
      since, with the develop merges.)
      Fail: `develop=0 …` (the push did not happen).
      Paste the line under this box.

- [ ] **A2. It is stored as an executable file.**
      ```
      git ls-tree origin/develop scripts/statusline.sh
      ```
      Pass: the line starts with `100755 blob`.
      Fail: `100644 blob` (not executable) or no output. Paste the line under this box.

- [ ] **A3. The copy on origin is byte-for-byte your live statusline.**
      ```
      git show origin/develop:scripts/statusline.sh | cmp - ~/.claude/statusline.sh && echo IDENTICAL
      ```
      Pass: `IDENTICAL`.
      Fail: a `cmp:` line (`differ: byte …` or `EOF on -`) and no `IDENTICAL`. Paste it
      under this box.
      Expected — do not report: if you edit `~/.claude/statusline.sh` after 2026-10-03
      this step reports a difference. That is the two copies drifting, not a broken push.

## B. The docs say where the script lives

- [ ] **B1. CLAUDE.md names the script as the one user-config exception. Read the wording.**
      ```
      grep -c "the statusline script is the one exception" CLAUDE.md
      grep -o "User-preference config lives outside the repo.*" CLAUDE.md
      ```
      Pass: the first command prints `1`; the second prints the sentence below, and you
      are happy with it as a standing rule:
      ```
      User-preference config lives outside the repo in `~/.claude/`; the statusline script is the one exception — the repo carries the reference copy at `scripts/statusline.sh`, the live copy Claude Code runs is `~/.claude/statusline.sh`, and an edit to either is copied to the other (SIMP-D2-143, user decision 2026-10-03).
      ```
      <!-- src: CLAUDE.md "Guardrails — Learned Behaviors" -->
      Fail: `0`, or wording you want changed — write the change under this box.

- [ ] **B2. The tool manifest lists the script with its install command.**
      ```
      grep -c "^| Statusline | " src/utils/agent_skills/manifest.md
      ```
      Pass: `1`. <!-- src: src/utils/agent_skills/manifest.md Core Tools table -->
      Fail: `0`.

## C. The test runs

- [ ] **C1. The statusline test passes.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && CLAUDE_CODE_GIT_BASH_PATH="F:/Program Files/Git/bin/bash.exe" python -m pytest tests/test_statusline.py
      ```
      Pass: the last line starts with `21 passed, 1 skipped in`. <!-- src: tests/test_statusline.py, 22 tests; the skip is the Windows symlink test -->
      Fail: `file or directory not found`, any `failed`, or `4 passed, 18 skipped` (no
      Git Bash was found: the test looks in `CLAUDE_CODE_GIT_BASH_PATH`, then beside `git`, and on
      this machine the first `git` on PATH has no `bash.exe` beside it, so the block sets the
      variable to your Git install's `bin/bash.exe`). Paste the last line under this box.

## D. The statusline itself (closes SIMP-D2-141)

- [ ] **D1. The live statusline shows done and awaiting counts by ticket type, aligned.**
      This step is in a Claude Code window, not Git Bash: open a Claude session in
      `H:/projects/simplex_mind` on `develop` and look at the bottom of the window.
      Pass: under the `TICKETS` row there is a `✓  DONE` row and a `⏳ AWAITING YOU` row,
      each with a total and then counts labelled `feat`, `bug`, `impr`, `task`, `docs`,
      and the numbers of the two rows line up in columns.
      <!-- src: scripts/statusline.sh "Line 8: Tickets" block and type_breakdown -->
      Fail: either row is missing, shows one number only, or the columns do not line up.
      Describe or screenshot what you see under this box.
      Expected — do not report: the `AWAITING YOU` row is absent when nothing is waiting
      on you, and the `DONE` row is absent when the project has no closed tickets; the
      script prints each row only when its total is above zero.

- [ ] **D2. The usage fetch still works after the token fix (SIMP-D2-144).**
      Run this in Git Bash while a Claude Code session is open, at least a minute after
      that session last printed something (the statusline refreshes usage at most once
      every 60 seconds).
      ```
      C="$(cygpath -u "$LOCALAPPDATA")/Temp/claude-statusline-usage-cache.json"; echo "fresh=$(find "$C" -newer ~/.claude/statusline.sh | grep -c .) usage=$(grep -c '"five_hour"' "$C")"
      ```
      Pass: `fresh=1 usage=1` — the usage cache was written after the fixed script was
      installed, and it holds usage data. In the Claude window the `BLOCK` and `WEEK`
      rows show a bar and a percentage. <!-- src: scripts/statusline.sh "OAuth usage API" block, CACHE_FILE -->
      Fail: `fresh=0` (the fixed script has not fetched yet — wait a minute with a
      session open and rerun; still `0` is a failure) or `usage=0` (the fetch returned
      an error instead of usage). Paste the line under this box.
      Expected — do not report: `fresh=0` right after you edit or re-copy
      `~/.claude/statusline.sh`; the check compares the cache's time with the script's.

---

## Known limits

- Nothing here installs the script on another machine. On a second machine the install
  is `cp scripts/statusline.sh ~/.claude/statusline.sh` plus a `statusLine` command of
  `bash ~/.claude/statusline.sh` in `~/.claude/settings.json`; that is untested.
- The two copies are kept in step by hand. No tool or hook copies an edit from one to
  the other or warns when they differ; A3 only proves they matched on 2026-10-03.
- The test checks that the script parses, has Unix line endings, sends the token on
  stdin and guards numbers before arithmetic. It never runs the whole script, so it
  does not prove the statusline renders correctly — D1 does that, by eye.
- The Linux/macOS cache move (`~/.cache/claude-statusline/`) was only exercised on this
  Windows machine with a faked `uname`; it has not run on a real Mac or Linux box. On
  those systems the ELAPSED counter restarts once after the update.
- `claude_session_state.json` still goes to the shared `/tmp` on Linux/macOS because
  `track_tokens.py` reads it there. Other users of such a machine can read it (model,
  folder, token counts, cost — no credentials).
- AGENTS.md still says "User-preference config lives outside the repo." with no
  exception, and SETUP-WINDOWS.md / PRIVACY.md do not mention the script. They were not
  edited.
- The script reaches master at the next develop-to-master merge. A1's `master=0` is
  true today only.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this terminal window |
| `git fetch origin` | Downloads the current state of origin; changes no local branch or file |
| `git ls-tree origin/develop scripts/statusline.sh` | Shows the file's entry (mode and blob id) on origin/develop; read-only |
| `git show origin/develop:scripts/statusline.sh` | Prints the file as stored on origin/develop; read-only |
| `cmp - ~/.claude/statusline.sh` | Compares the piped file with your live statusline byte for byte; silent when equal |
| `grep -c` / `grep -o` | Counts or prints matching lines; read-only |
| `find FILE -newer OTHER` | Prints FILE only if it was modified after OTHER; read-only |
| `cygpath -u "$LOCALAPPDATA"` | Converts the Windows temp-folder path to the form Git Bash uses; read-only |
| `python -m pytest tests/test_statusline.py` | Runs the 22 statusline tests (`CLAUDE_CODE_GIT_BASH_PATH` names Git Bash for them); static checks and a small bash probe in a temp folder, no network, no spend |

Nothing here writes anything except `git fetch`, which updates the local record of origin.
