# Reply outline format — manual tests (SIMP-D1-133)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `06-2026-10-21_reply-outline-format-manual-tests_reviewed.md`. Ticket SIMP-D1-133 closes only on your marks.

What changed: CLAUDE.md and AGENTS.md now say every reply is an outline. Each reply has bold group headings (for example
**Done:** / **Next:** / **Yours:**) with one-line bullets under them. An item that needs explaining gets the explanation
as an indented sub-bullet, and replies have no prose paragraphs. The Response Summary footer is unchanged.

**Verified against:** c956ddf1bdd35ebda40aeaa6272ed02471ef34f0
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
- [x] `git pull` prints `Already up to date.` or fast-forwards to `c956ddf` or later.

      **Seen:**
      ```
      [agent] PASS: HEAD is c956ddf or later; develop is pushed with the checklist, so git pull says Already up to date.
      ```

---

## A. The rule is in both instruction files

- [x] **A1. CLAUDE.md and AGENTS.md each carry the rule once.**
      ```
      grep -c "### Reply format (always on, SIMP-D1-133" CLAUDE.md AGENTS.md
      ```
      Pass: `CLAUDE.md:1` and `AGENTS.md:1`.
      Fail: either file prints `0` (an older checkout: run `git pull`).

      **Seen:**
      ```
      [agent] PASS: CLAUDE.md:1 and AGENTS.md:1.
      ```

## B. A new session replies in the outline format

These steps run in a **new Claude Code session**, since a session reads CLAUDE.md when it starts. Type `/clear` in your
current session, or start `claude` in a second terminal in `/home/simplex/projects/simplex_mind`.

- [x] **B1. A status question gets headings and bullets.** In the new session, type:
      ```
      question: what is the state of ticket SIMP-D1-131 and what is left on the project layer update?
      ```
      Pass: the reply opens with a bold heading. Every line under a heading is a bullet, any explanation is an indented
      sub-bullet, and the reply has no paragraph of prose. The Response Summary footer (**Branch:** … **Commands:**)
      is still at the end.
      Fail: one or more prose paragraphs, or the footer is missing.

      **Seen:**
      ```
      [agent] For you: the format is yours to judge. What the agent saw in a headless session (haiku) in a sandbox copy carrying c956ddf: a bold Answer line, then Done / Next / Yours / Notes headings with one-line bullets, no prose paragraph, and the footer at the end.
      ```

- [x] **B2. An explanation question puts the explanation in sub-bullets.** In the same session, type:
      ```
      question: how does the agent guard decide whether a session may launch an agent named app_test2--security-auditor?
      ```
      Pass: the explanation is an outline. Each rule is a bullet, and the detail of a rule sits as an indented
      sub-bullet under it, not as a paragraph.
      Fail: the reply explains in paragraphs.

      **Seen:**
      ```
      [agent] For you: the format is yours to judge. What the agent saw in the same kind of headless session (haiku): an Answer line, steps as bullets with the stamp rules as indented sub-bullets, Why and Provenance as bullet lists; one slip, a closing 'What would show this wrong' that was a short paragraph under its bold label. Your session runs Opus.
      ```

---

## Known limits

- The rule lives only in the instruction text; no hook checks a reply's shape. A long session can drift from it, and
  CLAUDE.md is the only reminder.
- Subagents' replies to the main session are not covered; they follow their own brief format (15 lines at most).
- The AGENTS.md copy is not tested here with Codex, Cursor or Windsurf; A1 only shows the text is there.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `grep -c … CLAUDE.md AGENTS.md` | Counts the rule's heading in each file; writes nothing |
| `claude` | Starts a Claude Code session; B1 and B2 are two ordinary prompts on your plan's usage |

Nothing here writes anything unless a step says so.
