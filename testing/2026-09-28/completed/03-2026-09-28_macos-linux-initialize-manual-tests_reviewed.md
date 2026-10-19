# macOS/Linux initialize — manual tests (SIMP-L3-005, SIMP-L3-002, SIMP-L3-004, SIMP-L3-006)

> **Waived by the user, 2026-09-28:** "we don't need to do the checklist its fine". No step below was run or ticked by the user; every box is left as it was. The tickets were closed that day on this waiver (agent-side checks only: pytest and a fresh-clone bootstrap on macOS). Archived 2026-10-19 (SIMP-L3-047).

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-09-28_macos-linux-initialize-manual-tests_reviewed.md`. Tickets SIMP-L3-005,
SIMP-L3-002, SIMP-L3-004 and SIMP-L3-006 close only on your marks.

**Verified against:** c976ab7185a4942be2722122327a1dfa28b4b042
**Covers:** scripts/bootstrap.sh, scripts/setup_cron.sh, src/utils/agent_skills/doctor.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/checklist_new.py, SETUP.md, CLAUDE.md
**Branch under test:** develop, and local `master` at the merge `83f6640`. This check is only
valid on a checkout that carries the code (a different branch runs different code).

Sections A–C use throwaway clones in `/tmp`, so this machine's real setup is never touched.
Every step runs in **your own terminal**, except C1/C2, which run inside Claude Code.

## Prerequisites

- [ ] A terminal in `~/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd ~/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git log --oneline -1 master` starts with `83f6640 merge: develop into master - macOS/Linux initialize`.

---

## A. A fresh clone is recognised as fresh (SIMP-L3-002)

- [ ] **A1. Claude Code's first-launch hook no longer makes a new clone look "established".**
      ```
      rm -rf /tmp/simplex-a && git clone -q -b master ~/projects/simplex_mind /tmp/simplex-a && cd /tmp/simplex-a
      echo '{"session_id":"checklist-a1","source":"startup"}' | CLAUDE_PROJECT_DIR=$PWD python3 src/utils/agent_skills/memory/session_digest.py --hook | grep -o 'ONBOARDING INCOMPLETE: fresh clone\|CONFIG LOST'
      ```
      Pass: `ONBOARDING INCOMPLETE: fresh clone` <!-- src: session_digest.py _check_onboarding_state -->
      Fail: `CONFIG LOST`. That is the original bug: the digest told the agent to skip onboarding.
      Paste the output under this box.

- [ ] **A2. The hook did create database files, and A1 still said fresh.**
      ```
      ls database/*.db database/memory/*.db
      ```
      Pass: the list includes `database/tickets.db` and `database/memory/memory.db`.
      **Expected, do not report:** the session hook creates these empty files on first launch.
      The fix is that empty files no longer count as an established machine.

## B. The installer (SIMP-L3-005)

- [ ] **B1. One command sets up the fresh clone.** (Still in `/tmp/simplex-a`. The first run
      downloads packages and a small model, up to a few minutes.)
      ```
      scripts/bootstrap.sh --machine T1 --no-cron
      ```
      Pass: the step-1 line reads `OK  switched master -> develop`, and the run ends with
      `RESULT: HEALTHY with 2 warning(s)` and `simplex_mind is initialized on machine T1`.
      <!-- src: scripts/bootstrap.sh -->
      Fail: a `bootstrap: FAILED — …` line. Paste it here.
      **Expected, do not report:** the 2 warnings are `subconscious audit: never run` and
      `memory sweep: never run`; both clear after the first weekly run.

- [ ] **B2. Re-running is safe and changes nothing.**
      ```
      scripts/bootstrap.sh --machine T1 --no-cron | grep -E 'exists, machine|kept existing|RESULT'
      ```
      Pass: three lines: `OK  exists, machine: T1`, `OK  kept existing repo-local identity: simplex5 <dev@simplex5.com>`,
      `RESULT: HEALTHY with 2 warning(s)`.

- [ ] **B3. The machine ID cannot be changed by accident** (ticket IDs depend on it).
      ```
      scripts/bootstrap.sh --machine L9 --no-cron 2>&1 | tail -1
      ```
      Pass: `bootstrap: FAILED — projects.yaml already says machine: T1 — not changing it to L9 (ticket IDs depend on it)`

- [ ] **B4. Apple's built-in Python 3.9 is refused with a clear message.**
      ```
      /usr/bin/python3 --version; scripts/bootstrap.sh --machine T1 --no-cron --python /usr/bin/python3 2>&1 | tail -1
      ```
      Pass: `Python 3.9.6`, then `bootstrap: FAILED — --python /usr/bin/python3 is not a working Python >= 3.10`

## C. The real flow: say "initialize" in Claude Code (SIMP-L3-005)

- [ ] **C1. On a brand-new clone, "initialize" runs the whole setup.** In your terminal:
      ```
      rm -rf /tmp/simplex-c && git clone -q -b master ~/projects/simplex_mind /tmp/simplex-c && cd /tmp/simplex-c && claude
      ```
      Then type `initialize` in Claude Code. Answer **T3** for the machine ID, **No** for
      cron and **No** for the weekly audit, so this test clone adds nothing to your crontab.
      Pass: the agent asks those three questions, runs `scripts/bootstrap.sh --machine T3 --no-cron`,
      reports `RESULT: HEALTHY …`, and tells you to restart Claude Code.
      Fail: the agent says "config lost", runs `--mark-onboarded`, or starts asking project
      questions before running the installer. Note what it did.

- [ ] **C2. After the restart the session is clean.** Quit Claude Code, run `claude` again in
      `/tmp/simplex-c`, and send `question: are you initialized?`
      Pass: no `ONBOARDING INCOMPLETE` in the agent's report, and no `Stop hook error` /
      `ModuleNotFoundError` line under the reply.

## D. Cron on this machine (SIMP-L3-005)

- [ ] **D1. Exactly one managed block, labelled with this checkout.**
      ```
      cd ~/projects/simplex_mind && crontab -l | grep -c "^# >>> simplex_mind $HOME/projects/simplex_mind "
      ```
      Pass: `1`

- [ ] **D2. The 5-minute job is actually running.**
      ```
      tail -1 ~/projects/simplex_mind/logs/conversation_ingest.log
      ```
      Pass: a line like `2026-09-28 15:45:00 ok: 1 files, …` dated within the last 10 minutes.
      <!-- src: conversation_ingest.py --log journal -->
      Fail: an old date or an error line. Paste it.

## E. Checklists match your OS (SIMP-L3-004)

- [ ] **E1. The checklist scaffold no longer writes Windows paths on a Mac.**
      ```
      cd ~/projects/simplex_mind && python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import checklist_new; print(checklist_new.build({'path': '.'}, 'probe', 'SIMP-L3-004', [])[2])" | grep -c 'venv/Scripts'
      ```
      Pass: `0` (before the fix: `3`). Nothing is written; `build` only renders the text.

## F. Documentation (SIMP-L3-006)

- [ ] **F1. The setup guide reads clearly.** Open `SETUP.md` and read *Initialize (macOS / Linux)*
      and *Troubleshooting (macOS / Linux)*.
      Pass: you could set up another Mac or Linux box from those two sections alone. Note
      anything unclear under this box.

- [ ] **F2. The old placeholder cron instructions are gone.**
      ```
      cd ~/projects/simplex_mind && git grep -n "Untested on Linux/macOS\|/home/<user>" -- '*.md' ':!testing' || echo "none found"
      ```
      Pass: `none found`

## G. Test suite

- [ ] **G1. Everything passes on this Mac.**
      ```
      cd ~/projects/simplex_mind && python -m pytest
      ```
      Pass: the summary line reads `492 passed in` (a few seconds).

## H. Linux, via CI (only after you approve the push)

- [ ] **H1. GitHub Actions is green on Linux and macOS.** After `master` and `develop` are pushed,
      open the repo's **Actions** tab, then the newest **CI** run.
      Pass: all jobs are green, including `bootstrap (ubuntu-latest)`, `bootstrap (macos-latest)`
      and `test (macos-latest, …)`.
      Fail: any red job. Paste its name and last error line.

## Cleanup

```
rm -rf /tmp/simplex-a /tmp/simplex-c
```

---

## Known limits

- Linux was never run on a real Linux machine here (no Docker/VM on L3). H1 (CI) is the only Linux evidence.
- Windows is not covered. Its hooks still use `py`, not the venv; SETUP-WINDOWS.md was only retargeted to the new SETUP.md sections.
- The `--with-audit` cron line is covered by unit tests only (tests/test_setup_cron.py), not a real weekly run.
- The macOS "Full Disk Access for cron" troubleshooting row is advice, not something observed here.
- SIMP-L3-003 (hooks use the venv) has its own checklist: `testing/2026-09-28/02-2026-09-28_hook-venv-interpreter-manual-tests.md`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts the venv's `python` and `simplex` on PATH for this terminal window |
| `git clone -q -b master ~/projects/simplex_mind /tmp/…` | Throwaway copy of master, exactly like a new computer |
| `session_digest.py --hook` | The script Claude Code runs at session start; prints its JSON; creates empty DBs in the clone |
| `scripts/bootstrap.sh --machine T1 --no-cron` | The installer; in the `/tmp` clone it writes only inside that clone (downloads packages/model once) |
| `claude` | Starts Claude Code; C1/C2 use your plan like any session |
| `crontab -l` | Lists your cron jobs (read-only) |
| `python -m pytest` | Runs the test suite (read-only, no spend) |
| `git push` | Not in this checklist; the agent asks you before pushing (H1 depends on it) |
| `rm -rf /tmp/simplex-a /tmp/simplex-c` | Deletes the throwaway clones |

Only the `/tmp` clones are written to. Your real checkout, databases and crontab are only read.
