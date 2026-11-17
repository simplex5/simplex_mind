# Fast mode — manual tests (SIMP-D1-208)

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D1-254).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete." Agent ruling: fast mode is being retired (SIMP-D2-208) after the Modes decision of 2026-11-16, so its live steps C1 and C2 test a feature on its way out; the agent pass marked 12 of 16. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-06_fast-mode-manual-tests_reviewed.md`. Ticket SIMP-D1-208 closes only on your marks.

**Verified against:** cf3d19ce25ed9b4eadd2046bdb8c000e87520229 (dirty)
**Covers:** src/utils/agent_skills/tickets/ticket_db.py, src/utils/agent_skills/tickets/ticket_update.py, src/utils/agent_skills/tickets/ticket_create.py, src/utils/agent_skills/tickets/ticket_read.py, src/utils/agent_skills/tickets/ticket_list.py, src/utils/agent_skills/tickets/ticket_merge.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/agent_guard.py, .claude/agents/prototyper.md, .claude/agents/project-prototyper.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Sections A and B run in a sandbox copy of the brain (`.work/SIMP-D1-208/check/sb1`): every ticket
they create lives in the copy's databases, never in your live ones. Section C is one real fast
build in a Claude session.

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `cf3d19c` or later.

---

## A. The fast mark on a ticket (sandbox)

- [ ] **A1. Make the sandbox.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && bash .claude/skills/checklist-pass/make_brain_sandbox.sh 1 "$D" && test -f "$D/sb1/env.sh" && echo SANDBOX-READY
      ```
      Pass: the last line is `SANDBOX-READY`.
      Fail: a line starting `ERROR`, or no `SANDBOX-READY`. Paste it under this box.

- [ ] **A2. A ticket created with `--fast` carries the mark.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && B=$(git rev-parse --short=7 HEAD) && echo "$B" > "$D/B" && N=$(python src/utils/agent_skills/tickets/ticket_create.py --target simplex_mind --type feature --priority low --title "Checklist fast test" --fast "$B" | sed -n 's/.*"id": "\(SIMP-[A-Z0-9]*-[0-9]*\)".*/\1/p' | head -1) && echo "$N" > "$D/N" && echo "N=$N B=$B" && python src/utils/agent_skills/tickets/ticket_read.py --id "$N" | grep -E "^Fast:|Fast build: unchecked since"
      ```
      Pass: `N=SIMP-…` and `B=` a 7-character commit id, then a line `Fast:     unchecked since <B>` <!-- src: ticket_read.py format_ticket "Fast:     unchecked since" -->
      and a note line containing `Fast build: unchecked since <B>` <!-- src: ticket_db.py create_ticket _note_sql 'Fast build: unchecked since' -->.
      Fail: `N=` empty, or no `Fast:` line. Write N here: ____

- [ ] **A3. `done` is refused while the mark is set.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && python src/utils/agent_skills/tickets/ticket_update.py --id "$N" --status done; python src/utils/agent_skills/tickets/ticket_read.py --id "$N" | grep -o "\[FEATURE\]  [A-Z_]*"
      ```
      Pass: `ERROR [closure-guard] <N> is a fast build, unchecked since <B> — 'done' is denied while the fast mark is set (SIMP-D1-208). Exits: harden it (--size M or L, review, fix, then --fast none) | drop it (--status wont_fix).` <!-- src: ticket_db.py _closure_guard rule 4 -->
      then `[FEATURE]  OPEN` (the status in ticket_read's header line) <!-- src: ticket_read.py format_ticket header -->.
      Fail: an `OK` line, or `[FEATURE]  DONE`.

- [ ] **A4. Size S is refused while the mark is set.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && python src/utils/agent_skills/tickets/ticket_update.py --id "$N" --size S
      ```
      Pass: `ERROR <N>: size S refused — a fast build is hardened at M or L, never S (review, fix, then --fast none): give --size M or --size L` <!-- src: ticket_db.py update_ticket FAST_SIZE_ERROR -->
      Fail: an `OK` line.

- [ ] **A5. `ticket list --fast` and the `F` mark show it.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && python src/utils/agent_skills/tickets/ticket_list.py --target simplex_mind --fast | grep "$N"
      ```
      Pass: one row with the id N and an `F` in the `Sz` column <!-- src: ticket_list.py format row 'F' if fast_base -->.
      Fail: no row.

- [ ] **A6. The digest shows a `FAST (unchecked)` line naming it.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && python src/utils/agent_skills/memory/session_digest.py | grep "FAST (unchecked)" | grep -c "$N"
      ```
      Pass: `1` (the line reads `FAST (unchecked): <count> — <ids>` <!-- src: session_digest.py _fast_line -->).
      Fail: `0`.
      Expected — do not report: a line `no transcript directory resolves for the simplex_mind repo (…/sb1/brain) …` may print first. The sandbox copy has no Claude Code transcripts of its own; your live brain does.

- [ ] **A7. A fast ticket cannot be merged into a ticket sized S.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && P=$(python src/utils/agent_skills/tickets/ticket_create.py --target simplex_mind --type task --priority low --size S --title "Checklist S parent" | sed -n 's/.*"id": "\(SIMP-[A-Z0-9]*-[0-9]*\)".*/\1/p' | head -1) && echo "P=$P" && python src/utils/agent_skills/tickets/ticket_merge.py "$N" --into "$P" --dry-run
      ```
      Pass: `P=SIMP-…`, then an error naming P: `<P> is sized S and <N> is a fast build, unchecked since <B> — a fast build is hardened at M or L, never S, so …` <!-- src: ticket_db.py merge_ticket S-parent refusal -->
      Fail: a merge preview with no refusal.

## B. The prototyper's launch guard (sandbox)

- [ ] **B1. A prototyper launch on a ticket with no fast mark is refused.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && U=$(python src/utils/agent_skills/tickets/ticket_create.py --target simplex_mind --type feature --priority low --title "Checklist unmarked" | sed -n 's/.*"id": "\(SIMP-[A-Z0-9]*-[0-9]*\)".*/\1/p' | head -1) && echo "U=$U" && printf '{"session_id":"checklist-b1","tool_name":"Agent","tool_input":{"subagent_type":"prototyper","description":"%s try","prompt":"x"}}' "$U" | python src/utils/agent_skills/agent_guard.py | grep -o '"permissionDecision": "deny"\|has no fast mark'
      ```
      Pass: `U=SIMP-…`, then `"permissionDecision": "deny"` and `has no fast mark` <!-- src: agent_guard.py decide_fast fast-unset, _deny -->.
      Fail: no output after the `U=` line (the launch was allowed).

- [ ] **B2. The same launch on the marked ticket is allowed.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && OUT=$(printf '{"session_id":"checklist-b2","tool_name":"Agent","tool_input":{"subagent_type":"prototyper","description":"%s try","prompt":"x"}}' "$N" | python src/utils/agent_skills/agent_guard.py) && echo "out=[$OUT]"
      ```
      Pass: `out=[]` (an allowed launch prints nothing).
      Fail: `out=[{… "deny" …}]`.

- [ ] **B3. Clearing the mark lets the ticket close.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && source "$D/sb1/env.sh" && N=$(cat "$D/N") && python src/utils/agent_skills/tickets/ticket_update.py --id "$N" --fast none --note "checklist: hardened" && python src/utils/agent_skills/tickets/ticket_update.py --id "$N" --status done | head -1 && python src/utils/agent_skills/tickets/ticket_read.py --id "$N" | grep -cE "^Fast:"
      ```
      Pass: the second command's first line is `OK …`, and the last line is `0` (no `Fast:` line any more; a note `Fast mark cleared (was <B>)` is on the ticket).
      Fail: an `ERROR [closure-guard]` line, or `1`.

## C. One real fast build (in a Claude session, for you; spends one Opus-medium agent run)

- [ ] **C1. `fast:` builds on its own branch in a worktree, and your checkout does not move.**
      In a Claude session in simplex_mind (on `develop`), type:
      ```
      fast: add a line "fast mode works" to the end of the output of simplex status
      ```
      When it says the build is ready, run in a terminal:
      ```
      cd /home/simplex/projects/simplex_mind && git branch --show-current && git worktree list | grep "/.work/" && git branch --list "fast/*"
      ```
      Pass: `develop`, then one worktree line ending `[fast/SIMP-…-…]` under `simplex_mind/.work/SIMP-…/tree`, then that branch. The ticket it named starts with `SIMP-` (write it here: ____).
      Fail: a branch other than `develop` on the first line, no worktree line, or a ticket id with another prefix.
      Expected — do not report: the session's verify-gate line about edits without a passing test may appear; fast mode runs no tests on purpose.

- [ ] **C2. "drop it" removes the worktree and branch and closes the ticket.**
      In the same Claude session, type `drop it`. Then run:
      ```
      cd /home/simplex/projects/simplex_mind && git worktree list | grep -c "/.work/" ; git branch --list "fast/*" | grep -c fast
      ```
      Pass: `0` and `0`, and the session reports the ticket closed `wont_fix`.
      Fail: either count is `1`.

## Z. Clean up

- [ ] **Z1. Remove the sandbox.**
      ```
      cd /home/simplex/projects/simplex_mind && D=/home/simplex/projects/simplex_mind/.work/SIMP-D1-208/check && rm -rf "${D:?}" && test ! -e "$D" && echo REMOVED
      ```
      Pass: `REMOVED`.

---

## Known limits

- Accepted limit (SIMP-D1-208 F5, F6): undoing a merge in an unusual order (the child's fast mark cleared first, or two tickets marked with the same commit) can leave a fast mark on a ticket, or clear one; the ticket then cannot close done until the mark is set or cleared by hand with `ticket_update --fast`.
- Accepted limit (SIMP-D1-208 F8): the agent office page shows the two prototyper agents with its plain fallback look and their raw name; changing that needs a rebuild of the office page.
- Accepted limit (SIMP-D1-208 F20): in default permission mode (not bypass), the project prototyper's read of the project's instructions file from the main project folder may ask you for permission, because only `.work/` folders are pre-allowed; it never happens when the file is committed to the project.
- Open as its own ticket (SIMP-D1-210): a reviewer or verifier's Write tool can reach the fast code under `.work/<ID>/tree`, because the guard allows report writes anywhere under `.work/`.
- Not covered here: the hardening ("keep it") path end to end — review, fix rounds and merge of a fast build. It is the existing review machinery run on a fast diff, and needs a real kept build to try.
- Not covered here: a fast build in a project repo (`project-prototyper`); C1 uses the brain.
- Not tested on Windows or macOS.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `bash .claude/skills/checklist-pass/make_brain_sandbox.sh 1 <dir>` | Copies the brain and its databases into `<dir>/sb1`; only reads the live ones |
| `source <dir>/sb1/env.sh` | Points this shell at the copy (its PATH, its folder) |
| `ticket_create.py … --fast <sha>` | Creates a ticket with a fast mark (sandbox) |
| `ticket_update.py --id … --status done / --size S / --fast none` | Tries the refusals, clears the mark (sandbox) |
| `ticket_list.py --fast` | Lists tickets with a fast mark |
| `session_digest.py` | Prints the session digest |
| `ticket_merge.py CHILD --into PARENT --dry-run` | Previews a merge; changes nothing |
| `agent_guard.py` with a JSON launch on stdin | Asks the launch guard what it would decide (sandbox) |
| `fast: …` in a Claude session | A real fast build: **spends one Opus-medium agent run** |
| `git worktree list`, `git branch --list "fast/*"` | Read-only checks of the fast worktree and branch |

Nothing here writes anything outside the sandbox, except section C, which creates and then drops one real fast ticket, worktree and branch.
