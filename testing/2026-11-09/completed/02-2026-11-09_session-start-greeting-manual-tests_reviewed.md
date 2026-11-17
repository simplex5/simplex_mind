# Session start greeting — manual tests (SIMP-D1-217)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: left were the terminal prerequisites and A1 (the terminal greets you with the latest tickets), which the user has met at every session start since 2026-11-09 (inferred: the agent cannot see the terminal); the agent pass marked 6 of 10. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-11-09_session-start-greeting-manual-tests_reviewed.md`. Ticket SIMP-D1-217 closes only on your marks.

**Verified against:** d734c48086a94ecc433e2bb660d427d34fbcf8df
**Covers:** src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/tickets/ticket_db.py, CLAUDE.md, AGENTS.md, AGENT_PROTOCOL.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: at session start the terminal now shows your 5 most recently updated active
tickets with a one-line brief each (it used to show only the `[ref-file: …]` line), the digest
carries the same rows as a `## Latest tickets` section, the agent's first reply opens with
them, and no instruction file orders `memory_read.py` or `ticket_list.py` at session start.

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `d734c48` or later.

---

## A. What you see when a session starts (Claude Code, this computer)

- [ ] **A1. The terminal greets you with your latest tickets.**
      In a terminal, start a fresh session (or type `/clear` in a running one):
      ```
      cd /home/simplex/projects/simplex_mind && claude
      ```
      Pass: before you type anything, the terminal shows a block that starts
      `Latest tickets (simplex_mind):`, then up to 5 numbered rows such as
      `  1. SIMP-D1-217 · waiting on you · Session start: tickets do not show up for the user; greet…`,
      most with an indented brief line under them, then
      `Waiting on you: N to confirm — simplex ticket list --status pending_user_verification`,
      a `RESUME: …` line if a hand-over is waiting, and last the line
      `[ref-file: none — branch develop, no active project]`.
      <!-- src: session_digest.py _latest_lines, _greeting; main (--hook systemMessage) -->
      Fail: only the `[ref-file: …]` line shows, or the block is cut short (write down how many
      lines you saw: ____). Paste what you saw under this box.

- [ ] **A2. The agent's first reply opens with the greeting, even when your first message is a task.**
      In the session from A1, type this as your first message:
      ```
      what branch is simplex_mind on?
      ```
      Pass: the reply starts with a **Latest:** heading naming the same tickets as A1, one line
      each on where it stands and how many wait on you, and only then answers the question
      (`develop`).
      <!-- src: CLAUDE.md Session Start Protocol step 3 "Greet the user — the first reply of every session" -->
      Fail: the reply answers the question with no greeting, or the greeting comes after the answer.

---

## B. The greeting's content (any terminal)

- [ ] **B1. The 5 rows are the 5 most recently updated active tickets, and the waiting count is right.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && echo '{}' | python src/utils/agent_skills/memory/session_digest.py --hook | python -c "import json,re,sys; m=json.load(sys.stdin)['systemMessage']; print('greeting:', ' '.join(re.findall(r'^  \d\. (\S+)', m, re.M))); print([l for l in m.splitlines() if l.startswith('Waiting')]); print('last:', m.splitlines()[-1])" && python -c "import sqlite3; c=sqlite3.connect('file:database/tickets.db?mode=ro', uri=True); print('database:', ' '.join(r[0] for r in c.execute(\"SELECT id FROM tickets WHERE status IN ('open','in_progress','blocked','pending_user_verification') AND ticket_type != 'consideration' ORDER BY updated_at DESC, id DESC LIMIT 5\"))); print('waiting in database:', c.execute(\"SELECT COUNT(*) FROM tickets WHERE status='pending_user_verification' AND ticket_type != 'consideration'\").fetchone()[0])"
      ```
      Pass: the `greeting:` line and the `database:` line list the same 5 ids in the same order;
      the `Waiting on you: N` number equals `waiting in database:`; the `last:` line is
      `last: [ref-file: none — branch develop, no active project]`.
      <!-- src: session_digest.py _get_latest_tickets (four statuses, considerations left out, updated_at newest first), _greeting (marker last) -->
      Fail: the two id lists differ, the counts differ, or the last line is not the marker.
      The `echo '{}'` gives the hook an empty payload, so it records nothing.

- [ ] **B2. The digest carries the same rows as a `## Latest tickets` section, above `## Tickets`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex digest | grep -n "^## "
      ```
      Pass: the first heading line is `…:## Latest tickets (simplex_mind)` and the next is
      `…:## Tickets`.
      <!-- src: session_digest.py _compose ("0. Latest tickets") -->
      Fail: no `## Latest tickets` line, or it comes after `## Tickets`.

- [ ] **B3. The brief rules: a tool's automatic note is skipped, a person's newest note is shown.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -m pytest tests/test_session_digest.py
      ```
      Pass: the last line reads `101 passed in` followed by the time.
      <!-- src: tests/test_session_digest.py (SIMP-D1-217 tests: brief skips AUTO_NOTE_PREFIXES, falls back to the description, every note-writing tool's prefix is in the list) -->
      Fail: any `failed` or `error` in the last line. Paste it under this box.

---

## C. Session-start rules in the instruction files

- [ ] **C1. No instruction file orders the memory dump or the ticket listing at session start any more.**
      ```
      cd /home/simplex/projects/simplex_mind && grep -c -e "Load at session start" -e "load memories via" -e 'run `ticket_list.py --status open`' CLAUDE.md AGENTS.md AGENT_PROTOCOL.md
      ```
      Pass: `CLAUDE.md:0`, `AGENTS.md:0`, `AGENT_PROTOCOL.md:0`.
      Fail: any count above 0 (before this change: CLAUDE.md 3, AGENTS.md 3, AGENT_PROTOCOL.md 2).

- [ ] **C2. Step 3 of the Session Start Protocol is now the greeting, in both instruction files.**
      ```
      cd /home/simplex/projects/simplex_mind && grep -n "Greet the user" CLAUDE.md AGENTS.md
      ```
      Pass: one line from each file, both reading `3. **Greet the user — the first reply of every session:**`.
      Fail: a file is missing, or the old `3. **Report readiness:**` is still there.

---

## Known limits

- Accepted limit (SIMP-D1-217 F4): a fix-cycle note written by memory_post_run.py (only in projects that run it) can still show as a ticket's brief line in the greeting.
- Not tested on Windows or macOS: the greeting is the same code on every OS, but how Claude Code's terminal shows a 13-line SessionStart message there is not checked.
- A2 is a check of the agent's behaviour: one session that greets proves the rule is read, not that every session will follow it.
- The greeting with an active project (setting mode) is covered by the tests in B3 only, not by a live step.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `claude` | Starts a Claude Code session (A1, A2); the reply in A2 is a model call on your plan |
| `echo '{}' \| python src/utils/agent_skills/memory/session_digest.py --hook` | Prints the SessionStart hook's JSON; an empty payload records nothing |
| `python -c "import sqlite3 …"` | Reads tickets.db read-only (`mode=ro`) |
| `simplex digest` | Prints the session digest |
| `python -m pytest tests/test_session_digest.py` | Runs the digest's tests on temporary databases |
| `grep -c` / `grep -n` | Counts / shows lines in the instruction files |

Nothing here writes anything unless a step says so.
