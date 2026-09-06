# Round 3 — duplicate hints (SIMP-D2-083) and cleaner session views (SIMP-D2-084)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file back.
Both tickets sit at pending_user_verification and close on your marks.

**Verified against:** develop b94fb3c (2026-09-06)
**Covers:** src/utils/agent_skills/memory/distiller.py, src/utils/agent_skills/conversation/conversation_db.py, src/utils/agent_skills/conversation/conversation_read.py

## Prerequisites

- [ ] Git Bash in the repo with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `b94fb3c` or later.
      (Your earlier `git pull` error is gone; the develop branch now tracks origin/develop.)

---

## A. Session views no longer show harness rows (SIMP-D2-084)

Uses the session you distilled last night. No spend.

- [ ] **A1. Outline lists only your own prompts.**
      ```
      py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id 013dbc1a
      ```
      Pass: the outline heading says `## Outline — 11 user prompt(s)` (it said 16 before), and
      no outline line starts with `<local-command-caveat>`, `<command-name>`, `<bash-input>`,
      `<bash-stdout>` or `You can continue now`.
      Fail: any of those tags appear as an outline line.

- [ ] **A2. Keywords describe the session, not the tooling.** In the same output, the
      `Keywords:` line no longer contains `command`, `local`, `bash`, `caveat`, `args`,
      `stdout`, `messages` or `name`.
      Pass: none of those eight words present.

- [ ] **A3. Nothing was deleted.** The `Messages:` count in the `Period:` line is still in the
      hundreds (rows are only hidden from the views, never removed).

---

## B. Duplicate hints are honest (SIMP-D2-083)

Spends one model call (one session).

- [ ] **B1. Distil the next session.**
      ```
      simplex distill --limit 1
      ```
      Pass: a `DISTILLED <id> ...` line and its candidate lines.
      If it says `No undistilled sessions match`, run
      `simplex distill --session-id 81701234-7ea` instead (a small older session).

- [ ] **B2. Read the hints.** For every candidate line that ends with
      `(near-duplicate of #N (P% overlap): <snippet>)`, the snippet must obviously be about the
      same fact as the candidate. Candidates about something new must carry no hint at all.
      Pass: no hint points at an unrelated entry. Expect most candidates to have no hint.
      Fail: a hint whose snippet is about a different topic. Paste that line under this box.

- [ ] **B3. Resolve the queue** exactly as in round 2 (`simplex distill --review`, then
      `--approve` / `--reject` by id). Pass: `simplex distill --review` afterwards prints
      `No pending memory candidates.`
      Your KEEP / DROP list and why (one line each):

---

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <id>` | Header, keywords, summary and outline for one session; `--full` prints every stored row including hidden harness rows |
| `simplex distill --limit 1` | Distils the next quiet session (one model call) |
| `simplex distill --session-id <uuid-prefix>` | Distils one named session, ignoring the quiet/size gates |
| `simplex distill --review` | Lists pending candidates with ids and duplicate hints |
| `simplex distill --approve ID... --reject ID...` | Applies your decisions; refuses everything if any id is wrong |
