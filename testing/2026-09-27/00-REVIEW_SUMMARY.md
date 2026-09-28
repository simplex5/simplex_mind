# Review summary — 2026-09-27

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-09-27_subconscious-redesign-manual-tests.md — 2026-09-27 20:14

**Result:** All steps pass (C3 by pasted evidence); candidate #2 rejected; G1 live scheduled run labelled 1 prompt; note -> Linux/macOS scheduler parity

**Tickets:**
- SIMP-D2-131 — Linux/macOS scheduler parity: installer for the weekly/5-min jobs, and claude CLI resolvable under cron's minimal PATH

## 02-2026-09-27_memory-recall-tuning-manual-tests.md — 2026-09-27 21:45

**Result:** All 8 boxes passed (prereqs, A1, B1-B3, C1); no annotations; C1 row chk-c1-1790559873 logged skipped harness-prompt

**Tickets:**
- SIMP-D2-133 — memory_recall hook audit: measure whether its per-prompt injections actually help

## 03-2026-09-27_digest-audit-declined-manual-tests.md — 2026-09-27 23:16

**Result:** D1 ticked: SIMP-D2-132 declined (reason blank; the user's words 'none of this sounds worth it. leave it alone' are quoted in the form)

**Tickets:**
- SIMP-D2-132 — Session digest audit: 48 KB (~12k tokens) injected every session - trim to what earns its place

## 04-2026-09-27_bench-git-bash-and-unity-project-path-manual-tests.md — 2026-09-27 23:16

**Result:** All 6 boxes passed; A3 from a plain terminal: score 100%, no ERROR, report errors 0, transcript has Bash ($0.32). Cosmetic: A3's grep also matched the report table header

**Tickets:**
- SIMP-D2-137 — simplex bench run from a plain terminal drops the scribe's Bash tool - child session cannot find Git Bash on F:
- SIMP-D2-126 — simplex bench: sandboxed subagent model/effort benchmark (first use: scribe Opus 5.5 low vs Sonnet 5 xhigh)

## 05-2026-09-27_digest-awaiting-more-line-manual-tests.md — 2026-09-27 23:41

**Result:** Prereqs, A1, A2 marked [x]; first A3 printed True (checklist defect: matched memory #495 under Recent Decisions); corrected A3 rerun by the user in chat: 'develop ticket section more-lines: 0'

**Tickets:**
- SIMP-D2-135 — Digest AWAITING YOUR CONFIRMATION list silently capped at 50 rows - animal-town has 116, no truncation line

## 06-2026-09-27_docs-sweep-manual-tests.md — 2026-09-28 00:03

**Result:** D1 ticked: user approved the docs sweep as a whole without a line-by-line review

**Tickets:**
- SIMP-D2-139 — Docs sweep: bring every simplex_mind doc in line with develop after the 2026-09-27 maintenance pass

