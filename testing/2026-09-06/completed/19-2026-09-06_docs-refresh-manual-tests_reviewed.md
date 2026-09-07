# Docs refresh — manual tests (SIMP-D2-111)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `19-2026-09-06_docs-refresh-manual-tests_reviewed.md`. Ticket SIMP-D2-111 closes only on your marks.

**Verified against:** 32d0b07e8ce1fff6f89cf0ccec46da12c13200a0
**Covers:** README.md,SETUP.md,SETUP-WINDOWS.md,HUMAN_INSTRUCTIONS.md,AGENT_PROTOCOL.md,AGENTS.md,CLAUDE.md,PRIVACY.md,database/ARCHITECTURE.md,database/memory/systems.md,database/memory/MEMORY.md,src/utils/agent_skills/manifest.md,src/utils/agent_skills/init.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Every step below is read-only. Nothing writes to any database or file.

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `32d0b07` or later.

---

## A. The docs say what the code does

Each step compares a doc claim against the code that makes it true. Both greps run in one
command so the two numbers sit side by side.

- [ x] **A1. Doctor check count: SETUP-WINDOWS.md says 16, doctor runs 16.**
      ```
      echo "doc=$(grep -c '16 read-only' SETUP-WINDOWS.md) code=$(python src/utils/agent_skills/doctor.py --json | python -c 'import json,sys; print(len(json.load(sys.stdin)["results"]))')"
      ```
      Pass: `doc=1 code=16` <!-- src: doctor.py CHECKS (16 entries), main() --json -> {"healthy", "results"} -->
      Fail: `doc=0` (the wording is gone) or `code=` anything but 16. Paste the line under this box.
      Note: `python` here is the venv interpreter; the venv must be active (Prerequisites).
evideence:
$ echo "doc=$(grep -c '16 read-only' SETUP-WINDOWS.md) code=$(python src/utils/agent_skills/doctor.py --json | python -c 'import json,sys; print(len(json.load(sys.stdin)["results"]))')"
doc=1 code=16
(venv)

- [ x] **A2. Every `simplex memory` subcommand the CLI has is named in the AGENTS.md CLI section.**
      ```
      simplex --help | sed -n 's/^  simplex memory \([a-z]*\).*/\1/p' | while read c; do printf '%s ' "$c"; grep -qE "simplex memory [a-z|]*\b$c\b" AGENTS.md && echo ok || echo MISSING; done
      ```
      Pass: eight lines, each `<name> ok` — `explain ok`, `read ok`, `restore ok`, `retire ok`, `search ok`, `sweep ok`, `sync ok`, `write ok` (alphabetical, from `--help`). <!-- src: simplex_cli/cli.py COMMANDS ("memory", ...) 8 entries; AGENTS.md "## simplex CLI" -->
      Fail: any `MISSING`, or fewer than eight lines. Paste the output under this box.
evidence:
$ simplex --help | sed -n 's/^  simplex memory \([a-z]*\).*/\1/p' | while read c; do printf '%s ' "$c"; grep -qE "simplex memory [a-z|]*\b$c\b" AGENTS.md && echo ok || echo MISSING; done
explain ok
read ok
restore ok
retire ok
search ok
sweep ok
sync ok
write ok
(venv)

- [ x] **A3. Ticket-gate scope: CLAUDE.md, SETUP.md and ARCHITECTURE.md name the parked status; the gate queries it.**
      ```
      echo "docs=$(grep -l 'open/in_progress/pending_user_verification' CLAUDE.md SETUP.md database/ARCHITECTURE.md database/memory/systems.md | wc -l) code=$(grep -c "pending_user_verification" src/utils/agent_skills/tickets/pretooluse_gate.py)"
      ```
      Pass: `docs=4 code=` followed by a number ≥ 1. <!-- src: pretooluse_gate.py status tuple (SIMP-D2-099) -->
      Fail: `docs=` less than 4 (a doc still says `open/in_progress`), or `code=0`.
evidence:
$ echo "docs=$(grep -l 'open/in_progress/pending_user_verification' CLAUDE.md SETUP.md database/ARCHITECTURE.md database/memory/systems.md | wc -l) code=$(grep -c "pending_user_verification" src/utils/agent_skills/tickets/pretooluse_gate.py)"
docs=4 code=5
(venv)

- [ x] **A4. Ticket schema reference: AGENT_PROTOCOL.md lists every status the DB accepts.**
      ```
      for s in open in_progress blocked pending_user_verification done wont_fix; do printf '%s ' "$s"; grep -q "\`$s\`" AGENT_PROTOCOL.md && grep -q "'$s'" src/utils/agent_skills/tickets/ticket_db.py && echo ok || echo MISSING; done
      ```
      Pass: six lines ending in `ok`. <!-- src: ticket_db.py status CHECK constraint (migration 2); AGENT_PROTOCOL.md "## 6. Schema Reference" -->
      Fail: `pending_user_verification MISSING` is the regression this step guards.
evidence:
$ for s in open in_progress blocked pending_user_verification done wont_fix; do printf '%s ' "$s"; grep -q "\`$s\`" AGENT_PROTOCOL.md && grep -q "'$s'" src/utils/agent_skills/tickets/ticket_db.py && echo ok || echo MISSING; done
open ok
in_progress ok
blocked ok
pending_user_verification ok
done ok
wont_fix ok
(venv)

- [ x] **A5. Memory hygiene commands exist and are documented where an agent would look.**
      ```
      for c in retire restore sweep; do printf '%s ' "$c"; test -f src/utils/agent_skills/memory/memory_$c.py && grep -q "simplex memory $c" README.md && grep -q "memory_$c" database/ARCHITECTURE.md && echo ok || echo MISSING; done
      ```
      Pass: `retire ok`, `restore ok`, `sweep ok`. <!-- src: memory/memory_retire.py, memory_restore.py, memory_sweep.py exist; README "### Memory"; ARCHITECTURE §1 Writers -->
      Fail: any `MISSING`.
evidence:
$ for c in retire restore sweep; do printf '%s ' "$c"; test -f src/utils/agent_skills/memory/memory_$c.py && grep -q "simplex memory $c" README.md && grep -q "memory_$c" database/ARCHITECTURE.md && echo ok || echo MISSING; done
retire ok
restore ok
sweep ok
(venv)

- [ x] **A6. Checklist Authoring Protocol item 13 is in both instruction files and cites its ticket.**
      ```
      grep -c '^13\. \*\*Evidence checks are anchored to the run' CLAUDE.md AGENTS.md; grep -c 'SIMP-D2-107' CLAUDE.md AGENTS.md
      ```
      Pass: four lines — `CLAUDE.md:1`, `AGENTS.md:1`, then `CLAUDE.md:1`, `AGENTS.md:1`. <!-- src: CLAUDE.md / AGENTS.md "## Checklist Authoring Protocol" item 13 -->
      Fail: any `:0`.
evid:
$ grep -c '^13\. \*\*Evidence checks are anchored to the run' CLAUDE.md AGENTS.md; grep -c 'SIMP-D2-107' CLAUDE.md AGENTS.md
CLAUDE.md:1
AGENTS.md:1
CLAUDE.md:1
AGENTS.md:1
(venv)

- [ x] **A7. Response Summary block carries the Checklist line in every copy of the template.**
      ```
      grep -c '^\*\*Checklist:\*\*' CLAUDE.md AGENTS.md AGENT_PROTOCOL.md SETUP.md
      ```
      Pass: `CLAUDE.md:1`, `AGENTS.md:1`, `AGENT_PROTOCOL.md:1`, `SETUP.md:1`. <!-- src: the four "Response Summary" blocks -->
      Fail: any `:0` — that file's template drifted from CLAUDE.md.
ev:
$ grep -c '^\*\*Checklist:\*\*' CLAUDE.md AGENTS.md AGENT_PROTOCOL.md SETUP.md
CLAUDE.md:1
AGENTS.md:1
AGENT_PROTOCOL.md:1
SETUP.md:1
(venv)

- [ x] **A8. ARCHITECTURE.md section numbers resolve: the intro's § references exist as headings.**
      ```
      for n in 5 6 7 8 9; do printf '§%s ' "$n"; grep -q "^## $n\. " database/ARCHITECTURE.md && echo ok || echo MISSING; done; grep -o 'config.json. (§[0-9]' database/ARCHITECTURE.md | head -1
      ```
      Pass: `§5 ok` … `§9 ok` (five lines) then `` config.json` (§8 ``. <!-- src: ARCHITECTURE.md intro paragraph + headings ## 5.–## 9. -->
      Fail: `§9 MISSING` (the sweep-state section is absent) or `(§7` (the old wrong pointer). Expected — do not report: the `head -1` line has no closing parenthesis; `grep -o` cuts at the digit.
ev:
$ for n in 5 6 7 8 9; do printf '§%s ' "$n"; grep -q "^## $n\. " database/ARCHITECTURE.md && echo ok || echo MISSING; done; grep -o 'config.json. (§[0-9]' database/ARCHITECTURE.md | head -1
§5 ok
§6 ok
§7 ok
§8 ok
§9 ok
config.json` (§8
(venv)

## B. Nothing that reads these files broke

- [ x] **B1. The session digest still renders the Active Systems line from systems.md.**
      ```
      simplex digest | grep -c 'simplex_mind brain (prefix SIMP)'
      ```
      Pass: `1`. <!-- src: session_digest.py "## Active Systems" reads systems.md "### simplex_mind brain (prefix SIMP)" -->
      Fail: `0`, or an `UNAVAILABLE` line in `simplex digest` output.
ev:
$ simplex digest | grep -c 'simplex_mind brain (prefix SIMP)'
1
(venv)

- [x ] **B2. The digest lists this checklist under AWAITING YOUR CONFIRMATION.**
      ```
      simplex digest | grep -c '19-2026-09-06_docs-refresh-manual-tests.md'
      ```
      Pass: `1`. <!-- src: session_digest.py AWAITING YOUR CONFIRMATION section prints the ticket's checklist path (SIMP-D2-080) -->
      Fail: `0` — SIMP-D2-111 is not parked at `pending_user_verification` or the path was not recorded.
ev:
$ simplex digest | grep -c '19-2026-09-06_docs-refresh-manual-tests.md'
1
(venv)

- [ x] **B3. The test suite still passes (init.py's MEMORY.md template changed).**
      ```
      pytest 2>&1 | tail -1
      ```
      Pass: a line ending `passed in …s` with no `failed` — `414 passed` at authoring. <!-- src: pytest run on 32d0b07 -->
      Fail: any `failed` or `error`.
ev:
$ pytest 2>&1 | tail -1
414 passed in 25.52s
(venv)

- [x ] **B4. Doctor is still HEALTHY.**
      ```
      simplex doctor | tail -1
      ```
      Pass: a line starting `RESULT: HEALTHY` — at authoring it read `RESULT: HEALTHY with 1 warning(s)`. <!-- src: doctor.py main() final line -->
      Fail: `RESULT: DEGRADED` — paste the `[FAIL]` line.
      Expected — do not report: `[WARN] hook events: 4 degraded outcome(s) in the last 7 days`.
      Those are four `ticket_gate` `NameError` rows from 2026-09-05 21:50, fixed the same
      evening; the warning ages out of the 7-day window on 2026-09-12.
ev:
$ simplex doctor | tail -1
RESULT: HEALTHY with 1 warning(s)
(venv)

## C. Spot-read (judgement, not grep)

- [x ] **C1. Open README.md "What's included" and read the new Memory hygiene bullet.** It should
      describe supersede/retire/restore, the duplicate guard and the weekly sweep in one bullet
      without contradicting the Memory bullet above it. Note anything misleading under this box.

- [ x] **C2. Open AGENTS.md "Memory Protocol" and find the RETIRE PROPOSAL table.** It must be the
      same block as CLAUDE.md's (columns `id | type | date | rule | summary | rec | why`, one
      `Run:` line, one reply line). Note any difference under this box.

---

## Known limits

- This round proves the docs name the current commands, statuses and counts. It does not
  prove every sentence in every doc is true — prose that references no code symbol was
  reviewed by reading, not by a check.
- `.claude/agents/*.md` (subagent definitions) were not part of this refresh.
- Ruff reports 4 errors in the untracked `.hermes_scratch_*.py` files at the repo root; they
  are not tracked and not part of this change.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex --help` | Prints the CLI command table (read-only) |
| `simplex digest` | Renders the session-start digest (read-only) |
| `simplex doctor` / `python src/utils/agent_skills/doctor.py --json` | 16 read-only health checks; `--json` for the machine block |
| `pytest` | Hermetic test suite, ~30 s, never touches the real DBs |
| `grep -c … <files>` | Counts matching lines per file; `file:N` per file when more than one file is given |

Nothing here writes anything.
