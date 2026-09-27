---
name: checkable-pieces
summary: Decompose into independently checkable claims so failures localize; fix interfaces first.
moment: bug_report
keywords:
  - there's a bug
  - found a bug
  - a bug where
  - bug where
  - bug with
  - not working
  - doesn't work
  - isn't working
  - stopped working
  - still broken
  - still happening
  - bug is back
  - didn't fix
  - did not fix
  - not fixed
  - issue with
  - issues with
  - problem with
  - problem where
  - there's a problem
  - there's an issue
  - is broken
  - are broken
  - it crashes
  - crashing
source: retired OPERATING_MANUAL.md — "2. Break the problem into independently checkable pieces"; moment-keyed 2026-09-27 (SIMP-D2-130)
---

## Break the problem into independently checkable pieces

You are seeing this because the user just reported a bug. Before touching code, split the symptom into claims you can check one at a time, upstream first.

Decomposition isn't about making the work smaller. It's about making the errors findable.

### Procedure

1. The unit of decomposition is the **checkable claim**, not the "step." A piece is well-formed when you can state what evidence would confirm it *without reference to the other pieces*. "Parse the config, then apply it" is two pieces only if you can inspect the parsed form directly; if the only test is running the whole thing, you haven't decomposed — you've narrated.
2. For each piece, write down three things: the **claim** (what must be true), the **check** (what observation confirms it), and the **dependencies** (which pieces it assumes). If you can't name the check, the piece is not a piece.
3. Order the checks so failures localize. Verify upstream facts before downstream logic — "is the input actually shaped the way we think?" comes before any reasoning about the transform. Most wasted debugging is downstream effort on an upstream lie.
4. Prefer pieces whose failure modes are distinguishable. If two pieces would fail with identical symptoms, either merge them or find the probe that separates them — otherwise a failure gives you no address.
5. Fix the **interfaces** between pieces first: what exactly crosses each boundary, in what shape, with what invariants. When every piece passes and the whole still fails, the bug lives in a seam — re-derive the interfaces; don't re-run the pieces harder.
6. Keep a ledger: pieces checked, pieces pending. The pending list is not bookkeeping — it is your risk inventory: check first the pending pieces whose failure would be silent.

### Example

"The nightly export is corrupt."

Decompose along the pipeline into claims: (a) *source rows are well-formed at read time* — check by sampling the query output directly; (b) *the transform preserves row count and encoding* — check by pushing a 10-row fixture through the transform alone; (c) *the writer flushes completely* — check the file's size against expected and inspect its tail.

Run (a) first: the sampled source rows are already mangled. Done — the corruption is upstream of everything you own, localized in one check, and you never opened the writer. Without the decomposition, the move would have been "re-run the whole pipeline with more logging and stare at the output" — which exercises all three claims at once and attributes evidence to none of them.

### Prevents

The monolithic investigation: every test exercises everything, no observation can be pinned to a claim, and the session ends with "I changed the retry logic and it started working" — a fix you can't explain, which means a bug you haven't found, which means it's coming back on a weekend.
