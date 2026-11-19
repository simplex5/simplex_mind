# Review summary — 2026-10-15

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 02-2026-10-15_recall-measure-manual-tests.md — 2026-10-15 17:10

**Result:** Recall measurement: all 9 test steps passed (A1-A2 recall log, B1-B2 baffle miss and replay in the cad pool, C1-C3 refusals, D1-D2 automatic miss on duplicate writes); prerequisite boxes left unticked, branch develop and 77cbfb7 confirmed by the orchestrator

**Tickets:**
- SIMP-L3-030 — Memory tree piece 1: measure recall (recall_log, recall_misses, simplex memory miss, explain --eval)

## 03-2026-10-15_memory-tree-store-manual-tests.md — 2026-10-15 17:59

**Result:** Memory tree store: all 19 boxes ticked - prerequisite, live upgrade lost nothing (A1-A5), contexts, sibling and depth refusals, filing #163, project isolation, --path filing and suggestions, bad-path refusal, retire dropping words, real #163 untouched, copy removed

**Tickets:**
- SIMP-L3-031 — Memory tree piece 2: tree store (migration v6, simplex memory tree commands, memory_write --path)

## 04-2026-10-15_memory-tree-backfill-manual-tests.md — 2026-10-15 18:45

**Result:** Memory tree backfill: all 16 boxes passed - live load lost nothing (entries identical to the pre-load backup, every active memory linked, 185 backfill links, #163 under cad/main-panels, integrity clean); in a throwaway copy draft placed 185 of 185, raw draft and a broken file refused with every problem listed, dry run wrote nothing, apply backed up first, re-run added nothing, draft refused on a loaded tree, a later memory listed as unplaced

**Tickets:**
- SIMP-L3-032 — Memory tree piece 3: backfill (simplex memory tree draft / apply)

## 01-2026-10-15_scratch-folder-in-repo-manual-tests.md — 2026-11-17 04:10

**Result:** Closed as outdated on the user's word, not reviewed step by step: the agent pass marked all 12 steps pass and none is left for the user; papers in <repo>/.work/<TICKET-ID>/ have been in daily use since October (every delegated ticket's briefs and reports live there).

**Tickets:**
- SIMP-D1-088 — Scratch folder moves inside each repo: <repo>/.work/<TICKET-ID>/, git-ignored, instead of ~/.simplex-work

