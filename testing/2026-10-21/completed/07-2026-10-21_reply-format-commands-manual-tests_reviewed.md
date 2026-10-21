# Reply format: commands in every task item — manual tests (SIMP-D1-133)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `07-2026-10-21_reply-format-commands-manual-tests_reviewed.md`. Ticket SIMP-D1-133 closes only on your marks.

What changed: the reply format rule in CLAUDE.md and AGENTS.md gains one bullet. An item that asks you to do something a
command does carries that exact command, ready to paste, as a sub-bullet (a fenced block when it is long).

**Verified against:** 240b82c1b41eeb32f0743de6ff9cb7b1aa533837
**Covers:** CLAUDE.md, AGENTS.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] For you: your own terminal with the venv active; the agent ran every command through venv/bin.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `240b82c` or later.

      **Seen:**
      ```
      [agent] PASS: HEAD is 240b82c or later; develop is pushed with the checklist, so git pull says Already up to date.
      ```

---

## A. The bullet is in both instruction files

- [x] **A1. CLAUDE.md and AGENTS.md each carry the new bullet once.**
      ```
      grep -c "carries that exact command, ready" CLAUDE.md AGENTS.md
      ```
      Pass: `CLAUDE.md:1` and `AGENTS.md:1`.
      Fail: either file prints `0` (an older checkout: run `git pull`).

      **Seen:**
      ```
      [agent] PASS: CLAUDE.md:1 and AGENTS.md:1.
      ```

## B. A new session gives the command with each task

This step runs in a **new Claude Code session**, since a session reads CLAUDE.md when it starts. Type `/clear` in your
current session, or start `claude` in a second terminal in `/home/simplex/projects/simplex_mind`.

- [x] **B1. Every item for you carries its command.** In the new session, type:
      ```
      question: the Shop Smart rebuild branch and the dashboard's develop are unpushed; what do I do to push both, and what do I check first?
      ```
      Pass: the reply is in outline form, and every item for you carries its exact command under it: a check (for
      example `git -C /home/simplex/projects/app_test2 status -sb`) and the push itself, such as
      `cd /home/simplex/projects/app_test2 && git push origin feature/SHOP-D1-274-pantry-rebuild`, and the same two for
      `/home/simplex/projects/simplex_dashboard` on `develop`.
      Fail: an item says what to do ("push the branch") with no command.
      **Expected, do not report:** the session runs no push itself; a question only answers.

      **Seen:**
      ```
      [agent] For you: the format is yours to judge. What the agent saw in a headless session (haiku) in a sandbox copy: every push item carried its exact command (git -C ~/projects/app_test2 push origin feature/SHOP-D1-274-pantry-rebuild, git -C ~/projects/simplex_dashboard push origin develop) with success and failure sub-bullets; its Check first items were facts it had checked itself, without the commands for you to repeat them, and one (read the brain's two commits) had no command. Your session runs Opus.
      ```

---

## Known limits

- The rule lives only in the instruction text; no hook checks that a reply carries the commands.
- The AGENTS.md copy is not tested here with Codex, Cursor or Windsurf; A1 only shows the text is there.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `grep -c … CLAUDE.md AGENTS.md` | Counts the new bullet in each file; writes nothing |
| `claude` | Starts a Claude Code session; B1 is one ordinary prompt on your plan's usage |

Nothing here writes anything unless a step says so.
