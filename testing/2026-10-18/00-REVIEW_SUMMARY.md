# Review summary — 2026-10-18

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-10-18_captures-names-memory-filters-manual-tests.md — 2026-10-18 01:51

**Result:** 11 of 11 passed: capture cards show whole names and the Oldest first swap checked by them; Memory filters narrow on real rows (search rule) and a reload keeps them, first row #362; closed DASH-D1-014, 018, 021

**Tickets:**
- (none)

## 04-2026-10-18_board-profiles-manual-tests.md — 2026-10-19 02:18

**Result:** 12 of 13 passed (11 by the agent pass, confirmed by the user's ticks; P2 the user's restart). A7 open: stale (Critical already chosen after A6); corrected as B1 of the 2026-10-19 re-test checklist 01.

**Tickets:**
- DASH-D1-065 — Filter profiles: save a list's filter and sort combination under a name and re-apply it in one click, like Jira saved filters

## 03-2026-10-18_clear-all-saves-codespans-manual-tests.md — 2026-10-19 02:18

**Result:** All 14 steps passed: 13 by the agent pass (DASH-D1-068) confirmed by the user's ticks, P2 the user's restart.

**Tickets:**
- DASH-D1-051 — Checklist runner: a double-backtick code span renders as broken pieces (web/src/checklist/parse.ts:100 clInline)
- DASH-D1-052 — The web build warns 'Some chunks are larger than 500 kB' (present at 35e1067 and before)
- DASH-D1-062 — Save buttons outside new issues stay greyed with no stated requirement (Notes Save note and Save, the watched-folder Save, memory review Save correction)
- DASH-D1-064 — Clear all filters: one button on every list's filter row removes every chosen filter at once
- DASH-D1-066 — Rounds: every simplex_mind ticket's row reads '[object Object] · N rounds' instead of its project name

## 02-2026-10-18_issues-reported-bugs-manual-tests.md — 2026-10-19 02:18

**Result:** All 9 steps passed: 8 by the agent pass (DASH-D1-068) confirmed by the user's ticks, P2 the user's restart. DASH-D1-009 stays in progress for its open finding F29.

**Tickets:**
- DASH-D1-009 — P6 issues: the issue editor with pins, expected/actual, repro steps with dictation, attached docs, packet with templates, Copy and Send (a bug ticket, R-D16), batch send, Log issue with screenshot from a failed checklist step (README §1, §1b, §2; DATA_MODEL)

