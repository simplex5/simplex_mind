# 320 Memory upkeep: distiller, bench, recall eval, retire sweep, committed databases, MEMORY.md

Rule file 320 of the index in AGENTS.md / CLAUDE.md. Read it whole before the work it covers.

## Tools that spend money

Run each only when the user asks.

- **`simplex distill`** runs a headless LLM pass (configurable via `--backend auto|claude|agy|hermes|codex`,
  `SIMPLEX_HEADLESS_BACKEND`, or `headless_backend` in `database/config.json`) over quiet sessions not yet distilled. It writes
  a prose summary of each and memory CANDIDATES to a pending queue; nothing reaches memory.db until the
  user approves (`--review`, then `--approve <id>` / `--reject <id>`). When the digest or the protocol
  gate shows `PENDING MEMORY CANDIDATES`, propose them to the user; never approve them yourself. Never
  run it unattended.
- **`simplex bench`** spends on every run except `--dry-run`, `--self-test` and `--list-tasks`. It is
  capped by `--budget-usd` per run and `--total-budget-usd` per matrix. On Windows it hands its child
  session `CLAUDE_CODE_GIT_BASH_PATH` (from the environment, or `bin/bash.exe` beside `git` on PATH) and
  refuses to spend when it finds no Git Bash.
- **`simplex memory eval judge`** makes one headless LLM call per sampled message (configurable via `--backend`,
  `SIMPLEX_HEADLESS_BACKEND`, or `headless_backend` in `database/config.json`), model and effort
  always named, capped by `--per-call-usd` per call and `--budget-usd` per run (default 10). `--dry-run`
  prints the estimate and calls nothing; `sample`, `pool` and `report` make no model call. Everything it
  writes (copies of the user's messages, pools, judge runs, the report page) goes to
  `database/memory/eval/`: git-ignored, never cleaned automatically (PRIVACY.md).
- **`simplex files summarize`** runs headless LLM summarization over selected files in
  `database/file_index.db` via `headless_llm.py` (`--backend auto|claude|agy|hermes|codex`,
  `SIMPLEX_HEADLESS_BACKEND`, or `headless_backend` in `database/config.json`), storing richer LLM
  summaries and semantic tags that survive incremental syncs until a file's content hash changes. It is
  strictly manual/on-demand (never run by hooks or cron); `--dry-run` previews eligible files without
  calling a model or mutating the DB, and `--limit` caps files per run (default 10). `simplex files
  sync`, `query`, and `tag` are local and free.

## Retire sweep

- A weekly job (`memory/memory_sweep.py`) proposes entries to retire, by fixed rules only: wording that
  marks pending work whose cited tickets are all closed, older near-duplicates, and events older than 45
  days at importance 8 or less. Preferences are never proposed.
- The same weekly job then runs the file sweep, which queues files nothing uses: rule 640.
- When the digest shows `PENDING RETIRE CANDIDATES` (the protocol gate repeats it once per session), run
  `simplex memory sweep --review --json`, show the proposal table below, and resolve with
  `--approve` / `--reject <id|all>` on the user's answer.
- Nothing is retired until the user approves. Retiring is soft (the row stays, `is_active = 0`);
  `simplex memory restore <ID> --reason "..."` reverses it. Retirement is a conversation, never a chore
  and never automatic.

**Proposal table (MANDATORY format).** Every proposal that asks the user to decide is exactly this
block, never prose grouped by rule:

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

- Always the table, even for one candidate. Nothing around it but the title line, the `Run:` line and
  the reply line.
- `summary`: one plain line of 12 words or fewer, written from the FULL entry (the `--json` `content`
  field), never a cut of it.
- `rec` is `keep` or `retire`; `why` is 8 words or fewer. Start from the tool's `default_rec` and
  `default_why`, then override after reading the entry; `why` explains the override.
- Rows: `keep` first, then by rule (closed-ticket, duplicate-of, stale-event), then by id.

## Projects that commit their databases

- A projects.yaml entry with `commit_db: true` keeps its `database/tickets.db` and `database/memory.db`
  in its own git repo.
- `simplex project db setup <name>` shows the changes; `--apply` makes them on this computer (.gitignore,
  .gitattributes `merge=simplex-db`, the merge driver, a pre-commit checkpoint, a post-commit index
  realign, post-merge integrity checks). Run it again on each computer after cloning.
- The merge driver combines both computers' rows by id on a pull: no edit is lost and both end the same.
  On any failure git keeps this computer's copy and reports a conflict.
- Pull with `simplex project db pull <name>`. It refuses while a database has unflushed or uncommitted
  changes; `--commit` commits just the two databases first. A commit of only the databases needs
  `git add database/tickets.db database/memory.db` first.
- Only the user switches a project to `commit_db` and pushes it.

## MEMORY.md

- Edit `database/memory/MEMORY.md` directly with Read and Edit, for curated notes people read.
- Keep it under about 200 lines; more is cut from context. Order it by topic, not by date. Remove
  outdated lines promptly.
