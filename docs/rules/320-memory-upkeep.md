# 320 Memory upkeep: distiller, bench, recall eval, retire sweep, committed databases, MEMORY.md

Rule file 320 of the index in CLAUDE.md. Read it whole before the work it covers.

**Distiller (manual, SIMP-D2-046):** `simplex distill` runs a headless `claude -p` pass over
quiet, undistilled sessions and writes a prose session summary plus memory CANDIDATES to a
pending queue — nothing reaches memory.db until the user approves (`--review`, then
`--approve <id>` / `--reject <id>`). The digest and protocol gate surface `PENDING MEMORY
CANDIDATES`; propose them to the user, never approve on your own. Never run it unattended.

**Bench (manual, SIMP-D2-126):** `simplex bench` spends money on every run except `--dry-run`,
`--self-test` and `--list-tasks`; run it only when the user asks. Capped by `--budget-usd` per
run and `--total-budget-usd` per matrix. On Windows it hands its child session
`CLAUDE_CODE_GIT_BASH_PATH` (from the environment, or `bin/bash.exe` beside `git` on PATH) and
refuses to spend when no Git Bash is found (SIMP-D2-137).

**Recall eval (manual, SIMP-D1-155):** `simplex memory eval judge` spends money: one headless
`claude -p` call per sampled message, model and effort always named, capped by `--per-call-usd`
per call and `--budget-usd` per run (default 10); run it only when the user asks. `--dry-run`
prints the cost estimate and calls nothing; `sample`, `pool` and `report` make no model call.
Everything it writes (copies of the user's messages, pools, judge runs, the report page) goes to
`database/memory/eval/`, gitignored and never cleaned automatically (PRIVACY.md).

**Retire sweep (weekly cron, SIMP-D2-102):** `memory/memory_sweep.py` compiles a proposal of
entries to retire from deterministic rules only — pending-wording entries whose cited tickets
are all closed, older near-duplicates, events older than 45 days at importance ≤ 8; preferences
are never proposed — into a pending queue. When the digest shows `PENDING RETIRE CANDIDATES`
(the protocol gate re-surfaces it once per session), run `simplex memory sweep --review --json`,
render the **proposal table** below, and resolve with `--approve`/`--reject <id|all>`. Nothing
is retired until the user approves; retiring is soft (the row stays, `is_active = 0`) and
`simplex memory restore <ID> --reason "..."` reverses it. Retirement is a conversation, never
a chore and never automatic (user decision 2026-09-06).

**Proposal table (MANDATORY format — SIMP-D2-109, user decision 2026-09-06).** Every proposal
that asks the user for a decision is rendered as exactly this block — never as prose grouped
by rule, which the user could not follow:

```
RETIRE PROPOSAL — 13 candidates (sweep 2026-09-07)

| id  | type     | date       | rule          | summary                                          | rec    | why                          |
|-----|----------|------------|---------------|--------------------------------------------------|--------|------------------------------|
| 333 | decision | 2026-09-06 | closed-ticket | Retirement is a conversation; weekly sweep only proposes | keep   | standing policy, not pending |
| 17  | event    | 2026-07-19 | closed-ticket | Animal Town progress note, 5 tickets on 07-19    | retire | tickets carry it             |
| 14  | event    | 2026-07-19 | stale-event   | Animal Town GitHub backup went live              | retire | 50 days old, in git          |

Run: simplex memory sweep --approve 17 14 --reject 333
Reply with ids to flip, or "run it".
```

- Always the table, even for one candidate. Nothing around it but the title line, the `Run:`
  line and the reply line.
- `summary` is one plain-English line (≤ 12 words) written from the FULL entry in the
  `--json` `content` field — never a truncation of the content.
- `rec` is `keep` or `retire`; `why` ≤ 8 words. Start from the tool's `default_rec` /
  `default_why` and override after reading the entry — the override is what `why` explains.
- Rows sort `keep` first, then rule rank (closed-ticket, duplicate-of, stale-event), then id.

**Projects that commit their databases (SIMP-D1-180):** a projects.yaml entry with
`commit_db: true` keeps its `database/tickets.db` and `database/memory.db` in its own git repo.
`simplex project db setup <name>` shows the changes, `--apply` makes them on this computer
(.gitignore, .gitattributes `merge=simplex-db`, the merge driver, a pre-commit checkpoint, a
post-commit index realign, post-merge integrity checks); run it again on each computer after
cloning. The merge driver combines both computers' rows by id on pull: no edit is lost, both
computers end the same, and on any failure git keeps this computer's copy and reports a conflict.
Pull with `simplex project db pull <name>` (it refuses while a database has unflushed or
uncommitted changes; `--commit` commits just the two databases first). A commit of only the
databases needs `git add database/tickets.db database/memory.db` first. Only the user switches a
project on and pushes.

**Direct MEMORY.md edits** (for curated, human-readable notes):
- Use Read + Edit tools on `database/memory/MEMORY.md`.
- Keep it under ~200 lines; content beyond that is truncated from context.
- Organise by topic, not chronologically. Remove outdated entries promptly.
