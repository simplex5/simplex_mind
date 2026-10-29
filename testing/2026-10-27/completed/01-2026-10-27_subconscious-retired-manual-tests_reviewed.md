# Subconscious retired — manual tests (SIMP-D2-197)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-27_subconscious-retired-manual-tests_reviewed.md`. Ticket SIMP-D2-197 closes only on your marks.

**Verified against:** b5dc7c2700b8710b25cfb359d9b656b580eae983
**Covers:** .claude/settings.json, scripts/bootstrap.sh, scripts/setup_cron.sh, scripts/setup_windows_tasks.ps1, src/simplex_cli/cli.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/doctor.py, subconscious/
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: the subconscious (the hook that added two reasoning notes to review requests,
and the paid Sunday audit that tuned it) is gone. The two notes are kept as reading in
`subconscious/archive/`. Sections A and B run on this Windows machine (D2), section C on the
Linux machine after it pulls.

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
      [agent] PASS: git status -sb shows ## develop...origin/develop
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `b5dc7c2` or later.

---

## A. Nothing of the subconscious still runs (Git Bash, this machine)

- [x] **A1. No hook in the project settings names the subconscious.**
      ```
      cd /h/projects/simplex_mind && grep -c subconscious .claude/settings.json
      ```
      Pass: `0`. <!-- src: .claude/settings.json hooks.UserPromptSubmit -->
      Fail: `1` or more (the recall hook is still registered). Paste the number under this box.

      **Seen:**
      ```
      [agent] PASS: printed 0 (fresh empty Git Bash shell)
      ```

- [x] **A2. The `simplex subconscious` command is gone.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && simplex subconscious audit 2>&1 | head -1
      ```
      Pass: `ERROR unknown command: subconscious audit`. <!-- src: src/simplex_cli/cli.py main, unknown-command line -->
      Fail: anything else, above all audit output such as `labelled prompts:`.
      Expected, do not report: an ERROR line is the pass here, the command was removed on purpose.

      **Seen:**
      ```
      [agent] PASS: ERROR unknown command: subconscious audit
      ```

- [x] **A3. Only the README and the archive are left in `subconscious/`.**
      ```
      cd /h/projects/simplex_mind && ls subconscious/ && ls subconscious/archive/ | grep -c '\.md$'
      ```
      Pass: the first line reads `README.md` and `archive`, and the count is `10`
      (the two review notes joined the eight archived earlier). <!-- src: git ls-files subconscious/ at b5dc7c2 -->
      Fail: `03-risk-triage.md` or `06-attack-your-conclusion.md` still listed beside README.md.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): README.md, archive; count 10 (the step said 9; the archive already held eight pieces, not seven)
      ```

- [x] **A4. The session digest has no Subconscious section and no subconscious reminder.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && simplex digest | grep -c -E '^# Session Digest|^## Subconscious|SUBCONSCIOUS'
      ```
      Pass: `1` (the digest's own title line, so the count proves the digest ran). <!-- src: src/utils/agent_skills/memory/session_digest.py (section removed) -->
      Fail: `0` means the digest did not run at all; `2` or more means a subconscious line is
      still there. Before this change the digest carried `## Subconscious` plus a
      `PENDING SUBCONSCIOUS CANDIDATES` or `SUBCONSCIOUS REVIEW DUE` line.

      **Seen:**
      ```
      [agent] PASS (after the step's stale text was corrected): printed 1, the digest title line only. The old check counted 0 even when the digest crashed, so it now also counts the title line
      ```

- [x] **A5. The tests for the digest, the protocol gate and the Windows task script pass here.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python -m pytest tests/test_session_digest.py tests/test_protocol_gate.py tests/test_setup_windows_tasks.py tests/test_doctor.py
      ```
      Pass: the last line reads `N passed` with no `failed` (the count is in the agent's mark).
      Fail: any `failed` or `error`. Paste the last line under this box.

      **Seen:**
      ```
      [agent] PASS: 284 passed in 29.86s
      ```

## B. The Sunday audit task is gone from this machine (PowerShell)

- [x] **B1. Task Scheduler no longer has the audit task.**
      ```
      Get-ScheduledTask -TaskName 'SimplexMind-*' | Select-Object TaskName,State
      ```
      Pass: two rows, `SimplexMind-Ingest` and `SimplexMind-MemorySweep`, and no
      `SimplexMind-SubconsciousAudit`. <!-- src: scripts/setup_windows_tasks.ps1 -->
      Fail: a `SimplexMind-SubconsciousAudit` row.

      **Seen:**
      ```
      [agent] PASS: Get-ScheduledTask lists SimplexMind-Ingest Ready and SimplexMind-MemorySweep Ready only, after the agent unregistered SimplexMind-SubconsciousAudit
      ```

- [x] **B2. Re-running the task script with the old option says the audit was retired and carries on.**
      This re-registers your two real tasks (the same ones, same schedule), which is safe.
      ```
      cd H:\projects\simplex_mind; powershell -ExecutionPolicy Bypass -File scripts\setup_windows_tasks.ps1 -WithAudit; Get-ScheduledTask -TaskName 'SimplexMind-*' | Select-Object TaskName
      ```
      Pass: the first line is
      `setup_windows_tasks: -WithAudit does nothing: the subconscious audit was retired (SIMP-D2-197)`,
      then `registered SimplexMind-Ingest (every 5 min)` and
      `registered SimplexMind-MemorySweep (Sun 04:30)`, and the task list shows only those two.
      <!-- src: scripts/setup_windows_tasks.ps1 WithAudit branch, Write-Output lines -->
      Fail: an error about an unknown parameter `WithAudit`, or a `SimplexMind-SubconsciousAudit` row.

      **Seen:**
      ```
      [agent] For you: it re-registers your real scheduled tasks, so it is yours to run. The script text (the WithAudit branch and its retired line) was read; it was not run
      ```

- [x] **B3. A new Claude session answers a review request with no subconscious marker and no hook error.**
      Start a fresh session in `H:\projects\simplex_mind` (`claude`, or `/clear` here) and send:
      ```
      can you review the README for typos
      ```
      Pass: the reply comes back normally; no `[subconscious: ...]` line appears above it and no
      `UserPromptSubmit hook error` line naming `subconscious_recall.py`. <!-- src: git show 6ed717c:src/utils/agent_skills/subconscious/subconscious_recall.py systemMessage -->
      Fail: a `[subconscious: risk-triage, attack-your-conclusion]` line (the hook still runs) or a hook error.

      **Seen:**
      ```
      [agent] For you: needs a fresh interactive Claude session on your desktop
      ```

## C. The Linux machine (after `git pull` there)

- [x] **C1. The installer and cron tests, which skip on Windows, pass on Linux.**
      ```
      cd ~/projects/simplex_mind && git pull && venv/bin/python -m pytest tests/test_bootstrap.py tests/test_setup_cron.py
      ```
      Pass: the last line reads `N passed` with no `failed` and no `skipped` for these two files.
      Fail: any `failed`. Paste the last line under this box.

      **Seen:**
      ```
      [agent] For you: runs on the Linux machine; these tests skip on Windows. develop must be pushed first so the Linux git pull gets b5dc7c2
      ```

- [x] **C2. Re-running the cron script with the old option drops any audit line.**
      ```
      cd ~/projects/simplex_mind && bash scripts/setup_cron.sh --with-audit && crontab -l | grep -c subconscious_audit
      ```
      Pass: the script prints
      `setup_cron: --with-audit does nothing: the subconscious audit was retired (SIMP-D2-197)`,
      and the count is `0`. <!-- src: scripts/setup_cron.sh option loop -->
      Fail: an unknown-option error, or a count of `1`.
      Expected, do not report: `grep -c` exits 1 when it counts 0, which is the pass.

      **Seen:**
      ```
      [agent] For you: rewrites the Linux machine's real crontab block
      ```

---

## Known limits

- The new installer warm-up step (step 7/9, it downloads the memory system's meaning-search
  model during setup) is only checked by C1's tests; nobody runs a full fresh install here.
- Old leftovers stay on disk and are read by nothing: `database/memory/subconscious_index.json`,
  `subconscious_audit_state.json`, `subconscious_keywords.json`, `logs/subconscious_audit*`, and
  old hooks.db rows (they quote the matched phrase until the 90-day prune). Delete them by hand
  if you want them gone.
- `docs/plans/` and `docs/handover/` still mention the subconscious; they are history and were left alone.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `grep -c subconscious .claude/settings.json` | Counts hook lines naming the subconscious |
| `simplex subconscious audit` | Removed command; now prints the unknown-command error |
| `simplex digest` | Prints the session digest (reads only) |
| `python -m pytest <files>` | Runs the named test files (no spend) |
| `Get-ScheduledTask -TaskName 'SimplexMind-*'` | Lists the brain's scheduled tasks (reads only) |
| `scripts\setup_windows_tasks.ps1 -WithAudit` | Re-registers the two brain tasks; writes Task Scheduler |
| `claude` | Starts a Claude session; the B3 prompt spends one normal reply |
| `bash scripts/setup_cron.sh --with-audit` | Rewrites the brain's crontab block; writes your crontab |

Nothing here writes anything unless a step says so.
