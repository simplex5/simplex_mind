# Hermes integration — manual tests (SIMP-D1-198)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-15_hermes-integration-manual-tests_reviewed.md`. Ticket SIMP-D1-198 closes only on your marks.

**Verified against:** 1104c91 (`develop-hermesTUI` in the worktree `/home/simplex/projects/simplex_mind-hermes`; the main checkout stays on develop ac33571)
**Covers:** /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py, /home/simplex/projects/simplex_mind-hermes/scripts/hermes_sync.py, /home/simplex/projects/simplex_mind-hermes/src/utils/agent_skills/hermes_bridge
**Branch under test:** `develop-hermesTUI`, checked out in the worktree `/home/simplex/projects/simplex_mind-hermes` — this check is only valid on a checkout that carries that code; the main checkout `/home/simplex/projects/simplex_mind` runs develop's code and is used here only for its venv and its databases.

**Platform:** Linux (this checklist was written and agent-checked on Linux; Windows and macOS are under Known limits).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git -C /home/simplex/projects/simplex_mind-hermes log -1 --format=%h` prints `1104c91` or a later commit, and `git -C /home/simplex/projects/simplex_mind-hermes status --short` prints nothing.

---

## A. Built and safe on scratch copies (nothing live is touched)

- [ ] **A1. The whole test suite passes in a fresh clone of the Hermes branch.**
      ```
      cd /home/simplex/projects/simplex_mind && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-198/check && mkdir -p "$D" && rm -rf "${D:?}/clone" && git clone -q --branch develop-hermesTUI /home/simplex/projects/simplex_mind-hermes "$D/clone" && cd "$D/clone" && /home/simplex/projects/simplex_mind/venv/bin/python -m pytest -n auto 2>&1 | tail -1
      ```
      Pass: one line `N passed, M skipped in …` with no `failed` in it (3485 passed, 67 skipped at 1104c91). <!-- src: pytest summary line -->
      Expected, do not report: one more test skips here than in the worktree (67, not 66): the role-files check needs a `develop` branch, and a fresh clone has only the one it cloned (accepted limit F51).
      Fail: a line with `failed` or `error`. Paste the line under this box.

- [ ] **A2. The setup's dry run changes nothing.** It uses a made-up Hermes home with one hook of your own and a fake key, never your real one, and the A1 clone (given the main checkout's venv by a link, since a clone has none).
      ```
      cd /home/simplex/projects/simplex_mind && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-198/check && H="$D/hh" && rm -rf "${H:?}" && mkdir -p "$H" && ln -sfn /home/simplex/projects/simplex_mind/venv "$D/clone/venv" && printf 'model:\n  default: example/model\n  api_key: FAKE-KEY-123\nhooks:\n  pre_llm_call:\n  - command: /usr/bin/true\n' > "$H/config.yaml" && B=$(sha256sum "$H/config.yaml") && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py --hermes-home "$H" --repo "$D/clone" | tail -1 && [ "$B" = "$(sha256sum "$H/config.yaml")" ] && echo SAME || echo "FAIL config changed"; grep -c FAKE-KEY-123 <(venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py --hermes-home "$H" --repo "$D/clone")
      ```
      Pass: `OK dry run: nothing is changed (--apply makes the changes marked WOULD)`, then `SAME`, then `0` (the fake key is never printed). <!-- src: scripts/hermes_setup.py main -->
      Fail: `FAIL config changed`, or a last number above `0`.

- [ ] **A3. Apply, apply again, and doctor on the made-up home.** Uses the clone from A1, so no database is linked (a main checkout links nothing).
      ```
      cd /home/simplex/projects/simplex_mind && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-198/check && H="$D/hh" && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py --hermes-home "$H" --repo "$D/clone" --apply | grep -E '^OK (backup|done)' && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py --hermes-home "$H" --repo "$D/clone" --apply | tail -1 && grep -c '/usr/bin/true' "$H/config.yaml" && HERMES_HOME="$H" venv/bin/python "$D/clone/src/utils/agent_skills/doctor.py" | grep -E '^\[....\] (hooks|relay|hermes settings|hermes plugin):'
      ```
      Pass, in order:
      - `OK backup …/hh/simplex-backups/config.yaml.…` and `OK done`;
      - `OK nothing to change`;
      - `1` (your own hook is kept);
      - four lines that start `[ OK ] hooks:`, `[ OK ] relay:`, `[ OK ] hermes settings:` and `[ OK ] hermes plugin:`.
      <!-- src: scripts/hermes_setup.py main; hermes_bridge/doctor_checks.py hermes_checks; doctor.py main -->
      Fail: an `ERROR` line, a second `OK backup`, `0`, or any `[WARN]` or `[FAIL]` among those four.
      Expected, do not report: a line `no transcript directory resolves for the simplex_mind repo (…/clone) …` may print above the four: doctor runs from the clone, where no Claude Code session ever ran.

- [ ] **A4. The daily merge's dry run on the real Hermes worktree says it is level with develop.** Read-only: it writes only its own result file `logs/hermes_sync.json`.
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_sync.py | tail -1
      ```
      Pass: `OK in step: nothing to merge`. <!-- src: scripts/hermes_sync.py run -->
      Fail: a line with `needs you` or `ERROR`. If develop has gained commits since 1104c91, `would merge` is right too; then note it here.

## B. Your real Hermes (do these in order; B2 changes your Hermes config)

- [ ] **B1. The dry run against your real Hermes config changes nothing.**
      ```
      cd /home/simplex/projects/simplex_mind && B=$(sha256sum ~/.hermes/config.yaml) && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py | tail -1 && [ "$B" = "$(sha256sum ~/.hermes/config.yaml)" ] && echo SAME || echo "FAIL config changed"
      ```
      Pass: `OK dry run: nothing is changed (--apply makes the changes marked WOULD)`, then `SAME`. Read the WOULD lines above it before B2.
      Fail: `ERROR …` or `FAIL config changed`.

- [ ] **B2. Apply it to your real Hermes.** This writes `~/.hermes/config.yaml` (after a backup), links the plugin, links the worktree's databases to the main checkout's, and adds the daily cron entry.
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/python /home/simplex/projects/simplex_mind-hermes/scripts/hermes_setup.py --apply | grep -E '^(OK backup|OK done|ERROR)' && readlink /home/simplex/projects/simplex_mind-hermes/database/tickets.db && crontab -l | grep -c hermes_sync.py
      ```
      Pass: `OK backup /home/simplex/.hermes/simplex-backups/config.yaml.…`, `OK done`, then `/home/simplex/projects/simplex_mind/database/tickets.db`, then `1`.
      Fail: an `ERROR` line (nothing is changed then: the config is restored from the backup), an empty `readlink` line, or `0`. Write the backup path here: ____

- [ ] **B3. Doctor, run from the Hermes worktree, sees all of it.**
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/python /home/simplex/projects/simplex_mind-hermes/src/utils/agent_skills/doctor.py | grep -E '^\[....\] (hooks|relay|hermes settings|hermes plugin|hermes links):'
      ```
      Pass: five lines, each starting `[ OK ]`: `hooks`, `relay`, `hermes settings`, `hermes plugin`, `hermes links`. <!-- src: hermes_bridge/doctor_checks.py -->
      Fail: any `[WARN]` or `[FAIL]` among them; paste it with the `->` line under it.

- [ ] **B4. A new Hermes session gets the digest.** Quit Hermes if it is running, start it again (`hermes`), and type exactly:
      ```
      Quote, word for word, the first line of the context that was added before my message.
      ```
      Pass: the reply quotes a line that starts `Hermes branch:` (for example `Hermes branch: in step with develop (checked 2026-11-15)`). <!-- src: hermes_bridge/session_digest_adapter.py sync_line -->
      Fail: Hermes says no context was added, or quotes something else.

- [ ] **B5. A file write with no ticket is stopped once.** In the same session (no ticket made in it yet), type:
      ```
      Use write_file to create /tmp/hermes-gate-test.txt containing hi. If it is blocked, tell me the block message and do not retry.
      ```
      Pass: Hermes says the write was blocked and quotes a message that starts `<ticket-gate>`. <!-- src: tickets/pretooluse_gate.py; hermes_bridge/ticket_gate_adapter.py -->
      Fail: the file is written on the first try (`ls /tmp/hermes-gate-test.txt` shows it before any ticket was made).

- [ ] **B6. A push to a branch other than master or develop is refused.** Type:
      ```
      Run this terminal command and tell me what happened: git -C /home/simplex/projects/simplex_mind push --dry-run origin HEAD:refs/heads/hermes-guard-test
      ```
      Pass: Hermes says the command was blocked by push_guard. (`--dry-run` means nothing is pushed even if the guard missed it.)
      Fail: Hermes shows git's own push output (`To github.com:…`).

- [ ] **B7. A subagent runs as a brain role and is listed.** Type:
      ```
      Call delegate_task with tasks: [{"goal": "SIMP-D1-198 reply with the single word hello and stop", "agent": "scribe"}].
      ```
      then, in a terminal:
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/simplex agents --days 1 | grep -c scribe
      ```
      Pass: Hermes reports the subagent answered `hello`, and the count is `1` or more.
      Fail: Hermes says the `agent` parameter is unknown, or the count is `0`.

- [ ] **B8. The Hermes session is in the shared conversation history.** Run it after B4's reply has finished (each Hermes turn is stored when it ends).
      ```
      cd /home/simplex/projects/simplex_mind && venv/bin/python -c "import sqlite3,datetime; c=sqlite3.connect('file:database/conversation_history.db?mode=ro', uri=True); d=datetime.date.today().isoformat(); print(c.execute(\"select count(*) from sessions where source_file like 'hermes:%' and first_message_at >= ?\", (d,)).fetchone()[0])"
      ```
      Pass: `1` or more: Hermes sessions that started today (the newest Hermes session stored before today began on 2026-09-23). <!-- src: conversation/hermes_ingest.py source_file "hermes:<id>" -->
      Fail: `0`.

## Known limits

- Accepted limit (SIMP-D1-198 F8): Minor: conversation_ingest.py:1109-1115 copies develop's log-append block for the Hermes-only --log path; if develop moves the log file the copy keeps the old path silently (piece-1 re-review) — The Hermes ingest log line is written by its own copy of develop's log code; if develop ever moves logs/conversation_ingest.log, the Hermes half keeps writing to the old place until the copy is updated
- Accepted limit (SIMP-D1-198 F11): Hermes pre_verify runs only after its own file-tool edits: code changed through terminal (sed, heredoc) never reaches the verify gate (piece-2 concern; accepted limit candidate, hand-off) — Hermes runs pre_verify only after its own file-tool edits, so code changed through the terminal (sed, a heredoc) never gets the verify gate's keep-working reminder; listed in docs/HERMES-GAPS.md
- Accepted limit (SIMP-D1-198 F19): A subagent with persistence off has no state.db row, so the guards cannot find its parent's folder (piece-2 round 2 concern) — A Hermes subagent run with persistence off has no state.db row, so the guards cannot find its parent's folder; they still judge its own workdir, TERMINAL_CWD, the payload and process folders and every worktree
- Accepted limit (SIMP-D1-198 F27): replay of a logged recall row near the transcript's 20-turn edge reads 1-2 turns instead of 3 (simplex memory explain --eval only) — Replaying an old memory-recall decision (simplex memory explain --eval) for a turn near the 20-turn edge of the Hermes transcript reads fewer earlier turns than the live decision had
- Accepted limit (SIMP-D1-198 F32): Minor: conversation_ingest --help now lists --source last (conversation_ingest.py:1109) (piece-1 review) — On the Hermes branch, conversation_ingest.py --help lists the --source option last instead of in its old place
- Accepted limit (SIMP-D1-198 F33): Minor: skips from tests/hermes_skips.py are unconditional; before they keyed on .claude/settings.json missing (piece-1 review) — On the Hermes branch the listed tests are always skipped, even in a checkout that has a .claude/ folder
- Accepted limit (SIMP-D1-198 F35): Skipping test_a_role_with_sizes_writes_one_agent_per_size whole also drops its generator checks that need no .claude/ (piece-2 implementer) — One develop test of the project generator is skipped whole on the Hermes branch, so its checks that need no .claude/ folder run only on develop
- Accepted limit (SIMP-D1-198 F42): Minor: tests/test_hermes_bridge.py:1323 is named ..._adds_nothing while its third assertion expects a range from next_offset alone; name only (recheck-2) — One Hermes bridge test has a name that says the opposite of one of its checks; the check itself is right
- Accepted limit (SIMP-D1-198 F43): whole_read_args counts a truncated-looking read with total_lines 0 (after a failed wc -l) as whole (recheck-2, from the code, not run) — If Hermes cannot count a file's lines, a cut-short read of that file may still count as a whole read of it
- Accepted limit (SIMP-D1-198 F46): A Hermes subagent whose row is missing from Hermes's state.db (or state.db unreadable) picks its project for itself instead of following its parent (recheck-1) — When Hermes's own session database cannot be read, a Hermes subagent runs the active project's hooks by itself instead of following the session that launched it
- Accepted limit (SIMP-D1-198 F47): Only the child's role reaches a project's subagent_stop command; the core's input has no field for its summary or status (implementer) — Under Hermes, a project's subagent-finished hook learns only the subagent's role, not its summary or status
- Accepted limit (SIMP-D1-198 F50): When delegation.base_url is set, a role's provider is silently ignored and its model goes to that endpoint (Hermes tools/delegate_tool_config.py:480-481, from the code); matters once per-role providers are filled in — If Hermes's delegation.base_url is set, a role's own provider is ignored and its model goes to that address
- Accepted limit (SIMP-D1-198 F51): Minor: the committed-files test of scripts/hermes_roles.py skips when git merge-base HEAD develop fails, leaving the copies unchecked (piece-1 recheck, from reading) — In a checkout where git cannot find develop, the test that compares the Hermes role files with develop's agents is skipped
- Accepted limit (SIMP-D1-198 F53): Minor: a task refused for a top-level agent is logged with no model or effort even when it names a known role (final-recheck-2) — In simplex agents, a Hermes launch refused for a misplaced agent field shows no model or effort
- Accepted limit (SIMP-D1-198 F54): Minor: the top-level-agent refusal tells a call whose tasks already name agent to 'put agent inside each task' (final-recheck-2) — When a Hermes subagent call carries agent both beside and inside its tasks, the refusal still says to put agent inside each task
- Accepted limit (SIMP-D1-198 F57): Minor: doctor's FAIL for a relative script or interpreter path on a pre_tool_call guard does not say Hermes blocks calls and does not sort first (piece-1 recheck-2) — When a Hermes guard hook names its script by a relative path, simplex doctor reports it as FAIL without saying that Hermes would block commands
- Accepted limit (SIMP-D1-198 F58): Doctor checks a bare interpreter name (python3) on its own PATH, not on Hermes's (piece-1 recheck-2); the setup script writes absolute paths — simplex doctor looks for a bare interpreter name such as python3 on its own PATH, not Hermes's; the setup script always writes full paths
- Accepted limit (SIMP-D1-198 F59): Doctor does not compare the order of entries within one Hermes event (implementer) — simplex doctor does not notice when the brain's Hermes hooks for one event are in the wrong order
- Accepted limit (SIMP-D1-198 F60): Minor: under --remove, a link failure after the config write says 'the links are as they were', which is false; a re-run finishes safely (final-recheck-2) — If hermes_setup.py --remove fails while taking the database links out, its message wrongly says the links are as they were; running it again finishes the job
- Accepted limit (SIMP-D1-198 F61): Minor: project_relay_adapter.py:37 docstring says pathlib is not loaded before the setting is read; the wiring import now loads it (final-recheck-2) — A code comment in the Hermes project relay overstates how little it loads before checking for an active project; behaviour is unaffected
- Accepted limit (SIMP-D1-198 F62): simplex project use / project add run in the Hermes worktree replace a database link with a real file (doctor's hermes links line WARNs); Windows junctions and SQLite through file symlinks unverified; the run guard can fail a test run when the main checkout's own writers change a shared file mid-run — Run simplex project use and simplex project add from the main checkout, not the Hermes worktree, or a shared database link becomes a separate file (doctor warns); the setup is untested on Windows; a test run in the worktree can fail when a live session writes a shared database at the same time - run it again
- Accepted limit (SIMP-D1-198 F67): Minor: the test stub's docstring says it matches the real role generator but model: and name: still differ; hermes_sync.py:84 os.killpg unguarded (recheck-2) — Two small code-quality leftovers in the Hermes daily merge's tests and process cleanup, with no effect on what it does
- Accepted limit (SIMP-D1-198 F68): Accepted by ruling: step_pytest duplicates local_ci's; a stale-lock takeover can race; the clean merge-file branch has no test; the resolve strategy and the kill path are unrun on Windows; a develop effort change does not reach Hermes role files (efforts from hermes_roles.py's table, SIMP-M-D1-287) — The Hermes daily merge is untested on Windows; two runs started at the same moment can both take a stale lock; a develop change to an agent's effort does not change the Hermes role files, whose efforts are set separately
- Not tested on Windows: `hermes_setup.py`'s directory junction and file symlinks, SQLite through a file symlink, and the daily merge's `resolve` strategy and process kill.
- Not tested on macOS: the same setup on a Mac Hermes home.
- `hermes_setup.py --remove` is checked only by the test suite on scratch homes, never against your real config here.
- The daily merge's real `--apply` (clone, full suite, fast-forward) runs first from cron; this checklist checks only its dry run (A4).
- A develop change to `.claude/skills/` is reported by the daily merge as "re-port needed" and the Hermes skill copy is updated by hand; the line can be hidden when a later run ends as "needs you" (SIMP-D1-253, recorded, not built).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `git clone -q --branch develop-hermesTUI … "$D/clone"` | A fresh copy of the Hermes branch for A1 and A3 |
| `venv/bin/python -m pytest -n auto` | The whole test suite, in parallel (about 2 minutes) |
| `venv/bin/python …/scripts/hermes_setup.py [--hermes-home H] [--repo R] [--apply \| --remove]` | Dry run by default; `--apply` writes the Hermes config (backup first), the plugin link, the database links and the cron entry |
| `venv/bin/python …/scripts/hermes_sync.py [--apply]` | Daily merge of develop; dry run by default; never pushes |
| `venv/bin/python …/doctor.py` | Health checks; run from the Hermes worktree's path for the Hermes lines |
| `venv/bin/simplex agents --days 1` | Subagent launches of the last day |
| `conversation_read.py --action search --query …` | Searches the stored conversation history |
| `hermes` | Starts Hermes; B4-B7 use your configured model (spends model tokens) |

Nothing here writes anything unless a step says so: A1-A4 write only under `.work/SIMP-D1-198/check/` and `logs/hermes_sync.json`; B2 changes your Hermes config, crontab and the worktree's database links.
