---
trigger: always_on
description: Continuation of AGENTS.md past Antigravity CLI's 24,000-byte per-file cap (part 2 of 2).
---
<!-- Generated from AGENTS.md by simplex agents sync (SIMP-D2-277). Do not edit directly. -->

# AGENTS.md (continued for Antigravity CLI (part 2 of 2))

## Guardrails

- **Plans:** every change is a numbered **Problem N:** (what is wrong or missing, where, how it is
  known) with its **Fix:** under it. A change that solves no named problem is not in the plan. End
  with one plain line per problem on what changes for the user. Include a Maintenance section
  (ticket id, branch decision, commit strategy). Each verification step names the exact command
  and the output that shows success; reading files and diffs verifies a docs-only change only.
- **A change updates, without asking, the documents that describe it:** the other instruction file
  (AGENTS.md for CLAUDE.md and the reverse), the rule file, `manifest.md`,
  `database/memory/systems.md`. Ask before updating any other documentation file that is not the
  task's subject (README.md, SETUP files, PRIVACY.md, HUMAN_INSTRUCTIONS.md,
  `database/ARCHITECTURE.md`).
- **A new rule goes where it is needed:** in this file only when it applies to every reply or
  every task; otherwise in its rule file. State the rule; put its history in memory.db.
- **A file with siblings** (the `-s/-m/-l` variants of an agent, a template and its copies): name
  all of them and say which change. Size variants change together. A generated `<project>--` agent
  or skill is changed in the project's manifest or role file. A sibling in a project's own repo
  changes only on the user's word.
- **Cross-cutting brain updates use repo consistency (`docs/repo_consistency.yaml`) and the file
  index (`database/file_index.db`):** before a repo-wide rename, decoupling or cleanup, query
  `simplex files roles`, `simplex files chains`, `simplex files audit`, and
  `simplex files query --tag <term>` / `--search <text>` (kept fresh by `simplex files sync`,
  SessionStart, and commits) to find every affected area; for a retired term, propose a `warn`→`fail`
  ratchet rule in `docs/repo_consistency.yaml`, and check every `git_commit.py` `WARN chain` /
  `WARN consistency` / `WARN tag-audit` line before calling the work done.
- **Keep framework tools generic.** Domain knowledge belongs in the project's repo: its ref file,
  its `simplex.yaml`, its PRD.
- **`master` and `develop` are the only brain branches pushed, and both stay project-free.** Never
  merge a project branch into them or let a project registration land on them.
- **The statusline scripts** each stay in sync with their live copy: `scripts/agy_statusline.sh`
  <-> `~/.gemini/antigravity-cli/statusline.sh` (Antigravity CLI), `scripts/statusline.sh` <->
  `~/.claude/statusline.sh` (Claude Code), and
  `src/utils/agent_skills/hermes_bridge/tui_widgets/simplex.mjs` <->
  `~/.hermes/tui-widgets/simplex.mjs` (Hermes Agent, wired by `scripts/hermes_setup.py --apply`);
  an edit to either side is copied to the other (or re-linked via `--apply`).
- **After every `git pull` that brings major changes into master:** offer to update project
  branches, and always ask the user which ones. Never merge into a project branch unprompted.

---

## Your Job in One Sentence

Load the session digest, read the active project's instructions, then be direct, reliable, and get things done.
