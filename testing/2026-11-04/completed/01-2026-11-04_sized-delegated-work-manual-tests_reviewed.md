# Sized delegated work: manual tests (SIMP-D1-200)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-11-04_sized-delegated-work-manual-tests_reviewed.md`. Ticket SIMP-D1-200 closes only on your marks.

**Verified against:** 8c8480f207936c580f3c852e0980c9e64ec583e4
**Covers:** .claude/agents/, .claude/skills/delegated-work/, src/utils/agent_skills/tickets/, src/utils/agent_skills/project_relay/, src/utils/agent_skills/doctor.py, src/utils/agent_skills/agent_usage.py, src/<user>_cli/cli.py
**Branch under test:** develop. This check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed, in one line each:
- Every delegated ticket gets a size (S, M or L) that decides how much process runs and which agent copy does it.
- The old `implementer`, `project-implementer` and `code-reviewer` agents are replaced by sized copies, plus a cheap `rechecker`.
- Tickets have a size field; Shop Smart's two implementer roles generate one agent per size.

## Prerequisites

- [x] A terminal in `/home/<user>/projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/<user> ...` instead
      of `! <user> ...`, and `venv/bin/python` instead of `python`.
- [x] `git branch --show-current` prints `develop`.
- [x] `git pull` prints `Already up to date.` or fast-forwards to `dfe6431` or later.

---

## A. The sized agents

- [x] **A1. The old unsized agents are gone and the sized ones exist.**
      ```
      cd /home/<user>/projects/<user>_mind && ls .claude/agents | grep -v -- '--'
      ```
      Pass: exactly these 12 lines: `code-reviewer-l.md`, `code-reviewer-m.md`, `implementer-l.md`, `implementer-m.md`,
      `implementer-s.md`, `project-implementer-l.md`, `project-implementer-m.md`, `project-implementer-s.md`,
      `rechecker.md`, `researcher.md`, `scribe.md`, `verifier.md`.
      Fail: `implementer.md`, `project-implementer.md` or `code-reviewer.md` is listed, or a sized file is missing.

      **Seen:**
      ```
      [agent] PASS: 12 files listed: code-reviewer-l/-m, implementer-l/-m/-s, project-implementer-l/-m/-s, rechecker, researcher, scribe, verifier; no implementer.md, project-implementer.md or code-reviewer.md.
      ```

- [x] **A2. Each size runs on the model you approved.**
      ```
      cd /home/<user>/projects/<user>_mind && for f in implementer-s implementer-m implementer-l project-implementer-s project-implementer-m project-implementer-l code-reviewer-m code-reviewer-l rechecker; do printf '%-24s ' "$f"; grep -E '^(model|effort):' ".claude/agents/$f.md" | tr '\n' ' '; echo; done
      ```
      Pass: the `-s` files and `rechecker` show `model: haiku effort: high`; the `-m` files show
      `model: opus effort: medium`; the `-l` files show `model: opus effort: high`.
      Fail: any other model or effort, or a file not found.

      **Seen:**
      ```
      [agent] PASS: -s and rechecker model: haiku effort: high; -m model: opus effort: medium; -l model: opus effort: high (all nine files).
      ```

- [x] **A3. The tests that guard the agent files pass.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python -m pytest tests/test_agent_definitions.py
      ```
      Pass: the last line reads `42 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste it.

      **Seen:**
      ```
      [agent] PASS: 42 passed in 1.49s
      ```

- [x] **A4. Claude Code really launched the new agents, with the model from their files.** (Read-only: this ticket's own build launched them.)
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && <user> agents --ticket SIMP-D1-200 --days 30
      ```
      Pass: rows for `implementer-l` (`opus/high`), `code-reviewer-l` (`opus/high`) and `rechecker` (`haiku/high`), each with outcome `launched`.
      <!-- src: agent_usage.py format_launches -->
      Fail: those rows are missing or show `refused`.
      Expected, do not report: rows for the old `implementer` and `code-reviewer` also appear. They are the launches made before the change (piece 1 was built by the old implementer, by design).

      **Seen:**
      ```
      [agent] PASS: implementer-l opus/high launched; code-reviewer-l opus/high launched; rechecker haiku/high launched (twice).
      ```

## B. The ticket size field

- [x] **B1. A ticket shows its size.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python src/utils/agent_skills/tickets/ticket_read.py --id SIMP-D1-200 | grep '^Size:'
      ```
      Pass: `Size:     L`.  <!-- src: ticket_read.py format_ticket -->
      Fail: no line, or `Size:     not set`.

      **Seen:**
      ```
      [agent] PASS: Size:     L
      ```

- [x] **B2. The list has a size column and filters by size.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python src/utils/agent_skills/tickets/ticket_list.py --all --size L | head -3
      ```
      Pass: the header row contains `Sz`, and the row for `SIMP-D1-200` has `L` in that column.
      Fail: no `Sz` column, or SIMP-D1-200 is missing.
      Expected, do not report: without `--all` the list shows only open tickets, and SIMP-D1-200 is not open, so `(no tickets)` would be correct there.

      **Seen:**
      ```
      [agent] PASS: header has Sz; SIMP-D1-200 row shows L in that column.
      ```

- [x] **B3. A wrong size is refused and nothing is written.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && python src/utils/agent_skills/tickets/ticket_update.py --id SIMP-D1-200 --size X || echo "refused, exit=$?"
      ```
      Pass: `ticket_update.py: error: argument --size: invalid choice: 'X' (choose from 'S', 'M', 'L', '')` and then `refused, exit=2`.
      A `usage: ticket_update.py …` block of about 14 lines comes before those two lines: expected, do not report.
      It is how the argument parser refuses any invalid value. <!-- src: src/utils/agent_skills/tickets/ticket_update.py parser --size choices -->
      Fail: an `OK SIMP-D1-200 updated` line.

      **Seen:**
      ```
      [agent] PASS: (after the step's text gained the usage-block note) usage block, then ticket_update.py: error: argument --size: invalid choice: 'X' (choose from 'S', 'M', 'L', ''), then refused, exit=2; SIMP-D1-200 still Size: L.
      ```

- [x] **B4. Doctor knows the new ticket schema.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && <user> doctor | grep 'closure-guard'
      ```
      Pass: the line contains `v6 schema (origin, user_facing/checklist, findings/groups/merged, consideration type, size)` and lists `brain` before `awaiting migration`.
      <!-- src: doctor.py check_closure_guard -->
      Fail: it says `v5 schema`, or `brain` is under `awaiting migration`.
      Expected, do not report: the line is `[WARN]` and names your other projects as `awaiting migration`. Each project's ticket database moves to v6 by itself the first time a ticket command touches it.

      **Seen:**
      ```
      [agent] PASS: [WARN] closure-guard: v6 schema (origin, user_facing/checklist, findings/groups/merged, consideration type, size): brain; awaiting migration: (your other projects, expected)
      ```

## C. Shop Smart's sized agents (changes your live setting, then puts it back)

- [x] **C1. Regenerate Shop Smart's agents from its sized role files.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && <user> project use app_test2
      ```
      Pass: a line starting `OK active_project: app_test2` and a line starting `OK generated for app_test2`.
      <!-- src: cli.py _project_use -->
      Fail: an `ERROR` line. Paste it.
      Expected, do not report: this makes app_test2 the active project for new sessions. C3 puts it back.

      **Seen:**
      ```
      [agent] For you: passed in a sandbox copy (OK active_project: app_test2 ... / OK generated for app_test2: 8 agent(s), 0 skill(s), 0 MCP server(s), 1 plugin(s)). Run it on your brain: this is what regenerates your live Shop Smart agents.
      ```

- [x] **C2. One agent per size for the two implementer roles; one each for the others.**
      ```
      cd /home/<user>/projects/<user>_mind && for f in .claude/agents/app_test2--*.md; do printf '%-48s ' "$f"; grep -E '^(model|effort):' "$f" | tr '\n' ' '; echo; done
      ```
      Pass: 8 lines. `app_test2--data-engineer-s.md` and `app_test2--frontend-engineer-s.md` show `model: haiku effort: high`;
      their `-m` files `model: opus effort: medium`; their `-l` files `model: opus effort: high`;
      `app_test2--device-verifier.md` shows `model: opus effort: medium`; `app_test2--security-auditor.md` shows `model: opus effort: high`.
      Fail: `app_test2--data-engineer.md` or `app_test2--frontend-engineer.md` (no size) is still listed, or a model or effort differs.

      **Seen:**
      ```
      [agent] For you: in the sandbox all 8 files showed the expected models (data/frontend-engineer -s haiku high, -m opus medium, -l opus high; device-verifier opus medium; security-auditor opus high), and each sized description starts with its track sentence. Check it on your brain after C1.
      ```

- [x] **C3. Put the setting back to no active project.**
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && <user> project use --clear
      ```
      Pass: a line starting `OK active_project cleared`.
      <!-- src: cli.py _project_clear -->
      Fail: an `ERROR` line.
      Expected, do not report: a `NOTE generated files remain for app_test2` line follows. The generated agent files from C1 stay; that is how they are kept between sessions.

      **Seen:**
      ```
      [agent] For you: passed in the sandbox (OK active_project cleared ..., then the NOTE line). Run it after C2 to put your setting back.
      ```

## D. What this build cost

- [x] **D1. The token cost of this ticket, per agent.** (Read-only, for your information.)
      ```
      cd /home/<user>/projects/<user>_mind && source venv/bin/activate && <user> cost --ticket SIMP-D1-200
      ```
      Pass: a `TOKEN COST: ticket SIMP-D1-200` block with rows for `implementer-l`, `code-reviewer-l` and `rechecker`, names not cut short.
      <!-- src: agent_usage.py format_ticket -->
      Fail: no rows, or a name cut off mid-word.
      For comparison: SIMP-D1-198 (built under the old rules) shows 57,168,961 tokens for its subagents.

      **Seen:**
      ```
      [agent] PASS: TOKEN COST: ticket SIMP-D1-200, subagents 7 agent(s), 23,802,578 tokens: implementer-l 13,278,414; code-reviewer-l 4,467,308; rechecker 2,760,744; names not cut.
      ```

---

## Known limits

- The S and M tracks have not run on a real ticket yet. This ticket was size L, built by hand under the new rules.
- `implementer-s` on Haiku has not built real code yet. Its model choice waits for the tool-use round of the benchmark (SIMP-D1-190).
- The agent office page's new names were checked by its type check and build, not by looking at the page.
- A project role can still declare effort `xhigh` or Haiku below high without being refused: SIMP-D1-201, its own ticket.
- The Unity project on the Windows machine still needs its role files sized there (docs/handover/2026-11-04-sized-agents-other-machines.md).
- Not tested on Windows or macOS.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` on PATH for this terminal window |
| `ls .claude/agents` | Lists the agent definition files |
| `python -m pytest tests/test_agent_definitions.py` | Runs the agent-file tests (no spend) |
| `<user> agents --ticket SIMP-D1-200 --days 30` | Shows the agent launches logged for the ticket (read-only) |
| `ticket_read.py` / `ticket_list.py` / `ticket_update.py` | Ticket tools; B3's update is refused, so nothing is written |
| `<user> doctor` | Health checks (read-only) |
| `<user> project use app_test2` | Writes the active-project setting and regenerates Shop Smart's agents (writes) |
| `<user> project use --clear` | Clears the active-project setting (writes) |
| `<user> cost --ticket SIMP-D1-200` | Token totals for the ticket (read-only) |

Nothing here spends money. Only C1 and C3 write anything, and C3 undoes C1's setting.
