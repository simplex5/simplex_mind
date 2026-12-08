# Review summary — 2026-10-19

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-10-19_captures-issues-verify-retest-manual-tests.md — 2026-10-19 02:43

**Result:** Waived by the user ('i don't care about retesting but just archive i guess'): not run, no box ticked. 8 steps carry the agent's own passing checks (A1, A2, B1, C1, C2, D1, E1, F1); A3 dictation deferred to DASH-D1-069.

**Tickets:**
- DASH-D1-010 — P7 Verify: the re-test queue and before/after compare (side by side, slider), auto-picked after-screenshot, Verified and Still broken through the ticket, spend and session history per issue (README §2b, §1b; ARCHITECTURE §5b)
- DASH-D1-019 — Issues page: sort (date reported, last updated, severity, spend) and filters by variables (status, severity, area, project, has screenshot, circling), kept in the address
- DASH-D1-065 — Filter profiles: save a list's filter and sort combination under a name and re-apply it in one click, like Jira saved filters
- DASH-D1-034 — Memory: Needs review tab (Correct / Fix it / Wrong) and a New memory dialog, mapped onto the brain's memory writes (hand-off README §7, ARCHITECTURE §5b)
- DASH-D1-029 — Notes page as the design hand-off specifies (per-project scratchpad, pin, Make issue, Save to memory), with sort by date and the standing-rule filters
- DASH-D1-043 — Implementer (6b): the sort and filter toolbar takes about 400 px of height in a 1000 px tall window
- DASH-D1-031 — Rounds page as the design hand-off specifies (a ticket's manual-test rounds, pass/fail trend, step history, carried-over failures), with sort by date and the standing-rule filters

## 02-2026-10-19_other-computers-add-finding-manual-tests.md — 2026-10-19 03:55

**Result:** All 6 ticked by the user on the agent's evidence: B1-B2 (Add finding) run in a sandbox; A1-A4 (install) a Linux dry run on D1 in a throwaway home from a fresh GitHub clone. Windows (Git Bash) and macOS installs not yet run on a real machine.

**Tickets:**
- DASH-D1-070 — Run the dashboard on the other computers: Windows, macOS, Linux (fast path: own private repo, one command)
- DASH-D1-009 — P6 issues: the issue editor with pins, expected/actual, repro steps with dictation, attached docs, packet with templates, Copy and Send (a bug ticket, R-D16), batch send, Log issue with screenshot from a failed checklist step (README §1, §1b, §2; DATA_MODEL)

