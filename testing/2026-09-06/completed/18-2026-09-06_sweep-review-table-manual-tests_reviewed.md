# Sweep review table — manual tests (SIMP-D2-109)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `18-2026-09-06_sweep-review-table-manual-tests_reviewed.md`. Ticket SIMP-D2-109 closes only on your marks.

**Verified against:** fbf3a2f0569ba426239f471e896381525a48a29b
**Covers:** src/utils/agent_skills/memory/memory_sweep.py, CLAUDE.md, src/utils/agent_skills/manifest.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What this round proves: (1) `simplex memory sweep --review` prints one flat table instead of
prose grouped by rule; (2) `--review --json` hands the session the full entry text plus a
default recommendation; (3) the session renders the MANDATORY proposal table from CLAUDE.md
(columns id / type / date / rule / summary / rec / why, keep rows first) and you can decide
the 13 pending candidates from it. Section B is the readability judgement — your mark there
is the real acceptance test.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `fbf3a2f` or later.

---

## A. The tool, in Git Bash

- [x ] **A1. `--review` is one flat table with no rule headings.**
      ```
      simplex memory sweep --review | sed -n '1,2p' | cut -c1-60; simplex memory sweep --review | grep -c "closed-ticket ("
      ```
      Pass: three lines — `13 pending retire candidate(s):`, a header row starting
      `| id  | type     | date       | rule          | reason`, then `0` (no `closed-ticket (5):`
      heading anywhere).
      <!-- src: memory_sweep.review -> _table(headers=["id","type","date","rule","reason","snippet"]) -->
      Fail: a `closed-ticket (5):` line (old grouped output, count `1`) or `No pending retire
      candidates.` (the queue was resolved before this round — do section B first next time).
      Expected — do not report: the table is wide (the reason and snippet columns are long);
      it wraps in a narrow terminal. The snippet column is for the tool's own output only —
      the session's table in section B carries a real summary instead.
evidence:
i confirmed with you what retires so nothing showed up
$ simplex memory sweep --review | sed -n '1,2p' | cut -c1-60; simplex memory sweep --review | grep -c "closed-ticket"
No pending retire candidates.
0
(venv)

- [ ] **A2. `--review --json` carries the full content and a default recommendation.**
      ```
      simplex memory sweep --review --json | python -c "import json,sys;d=json.load(sys.stdin);c=[x for x in d['pending'] if x['id']==333][0];print(c['id'],c['type'],c['default_rec'],'|',c['default_why'],'|',len(c['content'])>len(c['snippet']))"
      ```
      Pass: `333 decision keep | standing decision, not pending work | True`.
      <!-- src: memory_sweep.DEFAULT_RECS[("closed-ticket","decision")]; _full_content -->
      Fail: `IndexError` (#333 is no longer pending — it was resolved earlier; pick any id from
      A1's table and rerun with that id in place of 333), or `retire` for a decision, or
      `False` (content is still the snippet).
evidence:
$ simplex memory sweep --review --json | python -c "import json,sys;d=json.load(sys.stdin);c=[x for x in d['pending'] if x['id']==333][0];print(c['id'],c['type'],c['default_rec'],'|',c['default_why'],'|',len(c['content'])>len(c['snippet']))"
Traceback (most recent call last):
  File "<string>", line 1, in <module>
IndexError: list index out of range
(venv)

- [ x] **A3. `--json` without `--review` is refused.**
      ```
      simplex memory sweep --json; echo "exit=$?"
      ```
      Pass: last line `exit=2`, preceded by `error: --json is only valid with --review`.
      <!-- src: memory_sweep.main -> ap.error(...) ; argparse exits 2 -->
      Fail: `exit=0` or the JSON block printed.
evidence:
$ simplex memory sweep --json; echo "exit=$?"
usage: simplex memory sweep [-h] [--dry-run] [--review] [--json] [--approve ID|all [ID|all ...]] [--reject ID|all [ID|all ...]]
simplex memory sweep: error: --json is only valid with --review
exit=2
(venv)

- [ x] **A4. CLAUDE.md carries the locked format.**
      ```
      grep -c "MANDATORY format — SIMP-D2-109" CLAUDE.md; grep -c "| id  | type     | date       | rule          | summary" CLAUDE.md
      ```
      Pass: `1` then `1`.
      <!-- src: CLAUDE.md Memory Protocol, "Proposal table (MANDATORY format — SIMP-D2-109 ...)" block -->
      Fail: `0` on either line.
evidence:
$ grep -c "MANDATORY format — SIMP-D2-109" CLAUDE.md; grep -c "| id  | type     | date       | rule          | summary" CLAUDE.md
1
1
(venv)

- [ x] **A5. Test suite.**
      ```
      python -m pytest tests/test_memory_sweep.py
      ```
      Pass: the summary line `17 passed in …s`.
      <!-- src: tests/test_memory_sweep.py — 15 existing + test_review_prints_flat_table + test_review_json_carries_full_content_and_default_rec -->
      Fail: any `FAILED` line. Paste it under this box.

---
evidence:
$ python -m pytest tests/test_memory_sweep.py
.................                                                                                                                                                                                                                          [100%]
17 passed in 1.57s
(venv)

## B. The proposal table, inside Claude (the acceptance test)

- [ x] **B1. The session renders the locked table for the real queue.** Type this to Claude:
      `question: show me the retire proposal`
      Pass: Claude's reply is exactly the block from CLAUDE.md — a title line
      `RETIRE PROPOSAL — 13 candidates (sweep 2026-09-07)`, one table whose header is
      `| id | type | date | rule | summary | rec | why |`, `keep` rows on top, a single
      `Run: simplex memory sweep --approve … --reject …` line and `Reply with ids to flip, or "run it".`
      No prose above or below. Every `summary` cell is a sentence about the entry, not the
      start of its text cut off with `…`.
      <!-- src: CLAUDE.md "Proposal table (MANDATORY format — SIMP-D2-109)" -->
      Fail: rule headings, paragraphs of explanation, a truncated `…` summary, or more than one
      command line. Paste what Claude printed under this box.
      **Your judgement is the pass:** could you decide from the table alone? If not, write what
      was missing or unclear here: ____

- [x ] **B2. Decide from the table.** Reply to Claude with `run it`, or the ids you want flipped
      (e.g. `flip 14 303`). Then, in the Claude prompt:
      ```
      ! venv/Scripts/simplex.exe memory sweep --review
      ```
      Pass: `No pending retire candidates.` — every id was either approved (retired, soft) or
      rejected (never re-proposed under that rule).
      <!-- src: memory_sweep.review -> "No pending retire candidates."; resolve_many removes both approved and rejected ids from pending -->
      Fail: rows still listed (Claude did not run the command, or it errored — paste its output).
      Expected — do not report: `simplex memory restore <id> --reason "..."` reverses any
      approval; nothing is deleted.

- [ x] **B3. Same block for the keyword candidates.** Type this to Claude:
      `question: show me the keyword proposal`
      Pass: a title line `KEYWORD PROPOSAL — 10 candidates`, one table with header
      `| piece | phrase | support | sessions | precision | rec | why |`, a single
      `Run: python3 src/utils/agent_skills/subconscious/subconscious_autotune.py --approve piece:"phrase" …`
      line and the reply line — nothing else. Deciding these is optional in this round.
      <!-- src: CLAUDE.md Subconscious "Autotune (weekly cron)" paragraph -> same MANDATORY block, autotune columns; count from the session digest "10 queued for review" -->
      Fail: prose, or the retire columns reused for keywords.

---

## Known limits

- Row sorting inside the `keep` group and the ≤ 12-word summary length are protocol rules,
  not code — only your reading in B1 checks them.
- `duplicate-of` candidates are not in the current queue, so that rule's default
  (`retire`, "newer entry covers it") is covered by the hermetic tests only.
- The autotune tool's own `--review` output is unchanged; only the session's rendering is new.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex memory sweep --review` | Read-only: the flat candidate table (A1, B2) |
| `simplex memory sweep --review --json` | Read-only: same plus full content and default rec/why (A2) |
| `simplex memory sweep --json` | Refused on purpose, exit 2 (A3) |
| `grep -c … CLAUDE.md` | Read-only: proves the MANDATORY block is in the protocol (A4) |
| `python -m pytest tests/test_memory_sweep.py` | Hermetic tests on a temp DB (A5) |
| `question: show me the retire proposal` / `… keyword proposal` | One model turn each; the session runs `--review --json` (retire) or autotune `--review` (keywords) and renders the table (B1, B3) |
| `run it` / `flip <ids>` | One model turn; Claude runs `simplex memory sweep --approve … --reject …` — the only step that writes (soft retire, reversible) |

Nothing here writes anything except B2, which retires the ids you approve (reversible with
`simplex memory restore`).
