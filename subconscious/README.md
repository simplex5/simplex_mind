# Subconscious Library

Reasoning-philosophy "pieces" injected into context automatically when a user
prompt matches — philosophy costs context only when relevant. This directory is
the canonical library; it ships with the brain repo so the feature works on any
machine after one index rebuild.

## How it flows

1. Live pieces are the top-level `*.md` files here (see format below). Retired
   pieces sit in `archive/` — the indexer reads only top-level `subconscious/*.md`.
2. The indexer builds a self-contained index:
   ```bash
   python3 src/utils/agent_skills/subconscious/subconscious_index.py   # or: simplex subconscious index
   ```
   → writes `database/memory/subconscious_index.json` (gitignored, machine-local).
   It still stores embeddings — the manual miner uses them; recall does not.
3. A `UserPromptSubmit` hook (`subconscious_recall.py`) matches each prompt
   against the index's keywords only (no embedding rescue) and injects at most
   2 pieces, each at most once per 30 eligible prompts (a fired piece re-arms
   after the cooldown instead of staying silent for the rest of a long session).
   Task notifications are skipped (SIMP-D2-020); a fire logs the matched keywords
   per piece in the hooks.db reason, e.g. `risk-triage[can you review]`.
   Always fails open.

## Which pieces are live, and why (SIMP-D2-130)

Every piece is keyed to a **moment** — the kind of prompt it serves. Only two are
live, both `moment: review_request`: `risk-triage` and `attack-your-conclusion`,
with triggers chosen from data ("can you review", "want you to review", "audit",
"sanity check", …). The other 8 pieces are in `archive/`.

The first miss audit (691 real prompts) found the user almost never phrases a
correction (82) or a bug report (70) the same way twice, so keywords cannot catch
those moments — they are handled by always-on rules in CLAUDE.md instead.
Review requests are phrased consistently. On those 691 prompts the old triggers
fired on 315 (46%) at 0.11–0.25 precision; the new review triggers measure
recall 0.55, precision 0.70.

The embedding rescue was removed: bge-small scored every reasoning-flavoured
prompt 0.60–0.69 against every piece, so the 0.70 floor rescued ~1 prompt a week
and cost ~1.1 s per no-match prompt.

## Piece format

```markdown
---
name: <slug>
summary: <one line>
moment: <correction | bug_report | review_request>
keywords:
  - <generic trigger phrase>
source: <provenance note>
---

<prose body — the philosophy itself>
```

`name` is required; `moment` names what the piece serves and what the audit
scores it against; `keywords` is the generic default layer — see below.

## Keywords are two layers: generic defaults here, personal phrasing local

- **Frontmatter `keywords:` (committed)** — generic starter triggers anyone
  would say. They make the feature work on any fresh machine, out of the box.
  Keep them universal: one person's speech patterns do not belong in this repo.
- **Local overlay (gitignored, like `projects.yaml`)** — personal phrasing,
  merged on top at index build:

  ```
  database/memory/subconscious_keywords.json
  {"<piece-name>": ["trigger phrase", "-default phrase", ...], ...}
  ```

  A leading `-` suppresses that committed default for the piece. Audit approvals
  write this file (additions as `"phrase"`, removals as `"-phrase"`) and rebuild
  the index.

Keywords match on whole-word boundaries only (prefix matching fired "diff" on
"different"); hyphens/underscores are equivalent to spaces. A piece with no
keywords never fires.

## Miss audit (weekly)

`subconscious_audit.py` (`simplex subconscious audit`) measures the triggers
against the user's real prompts in `database/conversation_history.db` (same
eligibility as the recall hook: no slash commands, short confirmations or
background-task notifications; transcript artifacts filtered). It labels each
not-yet-labelled prompt with a headless `claude -p` call (the distiller's runner)
as `correction | bug_report | review_request | none` plus the signalling phrase,
caches labels by message uuid (each prompt paid for once), scores the live
triggers per moment (recall + precision), and **queues** add/remove trigger
proposals. **Nothing is applied without approval.**

Proposals: add = a missed prompt's signal phrase with support ≥ 2 prompts across
≥ 2 sessions and label precision ≥ 0.6 (≤ 5 words), applied to every piece of that
moment; remove = a keyword with ≥ 3 fires at precision ≤ 0.4. The queue is capped
at 10; a candidate unreviewed for 28 days moves to `expired`, and candidates the
library has moved past are dropped (STALE/GONE).

Unattended spend is capped at 5 model calls per weekly run (~200 prompts,
batches of 40); the rest carries to the next run — a deliberate, documented
exception to the distiller's never-unattended rule (user decision 2026-09-27).
The first full-history run is manual:

```bash
simplex subconscious audit --dry-run        # counts, no model call
simplex subconscious audit --max-calls 30
simplex subconscious audit --report         # per-moment recall/precision + example misses/false fires
simplex subconscious audit --review --json  # pending proposals (default_rec/default_why for the proposal table)
simplex subconscious audit --approve <id|all>   # or --reject <id|all>
simplex subconscious audit --review-done    # clears the 2-week keep-or-retire review flag
```

State (`database/memory/subconscious_audit_state.json`) and the journal
(`logs/subconscious_audit.log`) are machine-local and gitignored; the session
digest surfaces pending candidates, failures and the review date. Schedule:
Sunday 04:00 — Windows task `SimplexMind-SubconsciousAudit`
(`scripts/setup_windows_tasks.ps1`), elsewhere cron:

```
0 4 * * 0 <repo>/venv/bin/python <repo>/src/utils/agent_skills/subconscious/subconscious_audit.py >> <repo>/logs/subconscious_audit.cron.log 2>&1
```

Known limit (SIMP-D2-131, open): cron's minimal PATH may not find `claude`; put
its directory on the crontab's PATH or labelling fails (surfaced as
`SUBCONSCIOUS AUDIT FAILED`).

The audit replaced the keyword autotune, which mined candidate phrases by
statistics alone.

## Growth loop

When a session produces a durable reasoning lesson — a failure worth preventing
or an approach worth repeating — write it as a new piece here with its `moment:`,
re-run the indexer, and commit. Give it keywords only if its moment is phrased
consistently enough for the audit to measure.

`src/utils/agent_skills/subconscious/subconscious_mine.py` remains a manual
research tool: it mines conversation history against the index for trigger
gaps and candidate groups. Mining reports quote verbatim prompts — keep them
out of anything committed (`logs/` is gitignored).
