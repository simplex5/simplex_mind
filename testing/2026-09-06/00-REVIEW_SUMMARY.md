# Review summary — 2026-09-06

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-09-06_round3-dup-hint-and-views-manual-tests.md — 2026-09-06 (migrated from database/reports)

**Result:** Section A (harness rows out of the session views) passed: outline 11 prompts, keywords clean, 330 rows retained. Section B (honest duplicate hints) passed: 10 candidates, 2 hints both plausibly related; user resolved the queue (approved memory #310, #311; rejected 8). One paraphrased duplicate slipped past the 60% coverage floor — recorded on SIMP-D2-083 as a later improvement. SIMP-D2-083 and SIMP-D2-084 closed on the user's marks.

**Tickets:**
- (none)

## 02-2026-09-06_round4-digest-count-manual-tests.md — 2026-09-06 (migrated from database/reports)

**Result:** Passed on the animal-town branch after the develop merge: `Open: 211`, ticket list `211 of 211`, Pending-checklists / Unity Pipeline / ref-file sections all present. A5 was marked but the checkout stayed on animal-town; the branch-drift guard caught it and the agent switched back. SIMP-D2-058 closed.

**Tickets:**
- (none)
## 03-2026-09-06_review-workflow-manual-tests.md — 2026-09-06 02:38

**Result:** All 19 steps passed with pasted evidence: digest + audit see the brain's tree, guard denies parking/closing without a checklist (probe SIMP-D2-086), scaffold -> park -> complete -> close loop works end to end, master clean, doctor OK, merge-master --help. No defects found.

**Tickets:**
- (none)

## 04-2026-09-06_docs-alignment-manual-tests.md — 2026-09-06 02:51

**Result:** Read-through passed: CLI lists all new commands, doctor count 15 in docs and tool, every document carries its new section, stale-token grep empty. B5 unmarked but its pasted evidence (12 rows, four new rows) passes. No defects.

**Tickets:**
- (none)

## 05-2026-09-06_evidence-scrub-manual-tests.md — 2026-09-06 03:13

**Result:** All 9 steps passed: probe pair scrubbed (4 tokens), nothing identifying in completed/, cleanup clean, --no-scrub documented, origin/develop history clean after the force-push (C1 = 0).

**Tickets:**
- (none)

## 06-2026-09-06_recall-precision-manual-tests.md — 2026-09-06 05:30

**Result:** All 14 steps passed with pasted evidence: the five miss prompts inject nothing except the accepted GitHub borderline (#14) and the retune memory itself (#315); related prompts fire by keyword (B1) and by embedding rescue (B2); live hook fired [memory-recall: #217, #302] even with a typo in the prompt, hooks.db rows carry path + scores and the best-rejected candidate on a miss. No defects.

**Tickets:**
- (none)

## 07-2026-09-06_memory-supersede-retire-manual-tests.md — 2026-09-06 18:15

**Result:** PARTIAL - A1, A2, A6, B4, C1, C2, C4, D1 pass; A3-A5, A7, A8, B1-B3, E1 could not run because the commands carried <N>/<M> placeholders that bash parsed as redirects (SIMP-D2-096); C3 exposed the digest cutting recent low-importance decisions before the date window (SIMP-D2-097); C2 exposed a 100% duplicate warning on a 4-word entry (SIMP-D2-098). Remaining steps re-issued as round 10.

**Tickets:**
- SIMP-D2-096 — Checklist commands carried <N>/<M> placeholders that bash parses as redirects - round 07 steps A3-E1 were unexecutable as pasted
- SIMP-D2-097 — Digest 'Recent Decisions (14d)' misses recent low-importance decisions: list_entries top-20-by-importance is applied before the date window
- SIMP-D2-098 — Duplicate guard warns on 4-token entries: 'checklist 093: decided today' scored 100% overlap against an unrelated longer entry

## 08-2026-09-06_memory-duplicate-guard-manual-tests.md — 2026-09-06 19:15

**Result:** PASS - all 12 steps marked with evidence; refusal band, widen exit, --allow-duplicate, --supersedes bypass, warn band, six-word floor, hooks.db verdicts, cleanup to 0 active rows. One nit ticketed: snippet cut mid-word.

**Tickets:**
- SIMP-D2-101 — Duplicate-guard messages cut the matched entry's snippet mid-word at 80 chars

## 10-2026-09-06_memory-supersede-retire-rerun-manual-tests.md — 2026-09-06 19:15

**Result:** PASS - all 11 re-issued steps marked with evidence (supersede chain both ways, recall pool exclusion, double-supersede and narrowing refusals, retire twice/missing id, digest shows the authored-today decision after SIMP-D2-097, cleanup 0 active rows). D1's grep count of 1 is the SIMP-D2-098 ticket title in the digest, not a memory row.

**Tickets:**
- SIMP-D2-093 — memory.db supersede/retire + authored_at: --supersedes, simplex memory retire, distiller session dating (MemPalace adoption B+F)

## 09-2026-09-06_preference-detector-manual-tests.md — 2026-09-06 19:15

**Result:** PARTIAL - prerequisites only; A1-A4 died on ModuleNotFoundError: the PYTHONPATH prerequisite used ':' which Windows Python does not split (SIMP-D2-100); user stopped before B and C. Re-issued as round 11 with self-contained one-liners.

**Tickets:**
- SIMP-D2-100 — Round 09 prerequisite 'export PYTHONPATH=a:b' cannot work on Windows Python (path separator is ';') - steps A1-A4 died on ModuleNotFoundError

## 11-2026-09-06_preference-detector-rerun-manual-tests.md — 2026-09-06 19:30

**Result:** PASS - all 12 steps marked with evidence; detector offline (phrase, spec language, pasted/harness prompts, 2.8% of 638), live session fired [protocol-gate: preference], wrote #330, stayed quiet next prompt, hooks.db reason carried the phrase, test preference retired, no cadence_followup rows yet.

**Tickets:**
- SIMP-D2-095 — protocol_gate preference/correction detector with next-prompt write check (MemPalace adoption E)
- SIMP-D2-100 — Round 09 prerequisite 'export PYTHONPATH=a:b' cannot work on Windows Python (path separator is ';') - steps A1-A4 died on ModuleNotFoundError

## 12-2026-09-06_duplicate-guard-snippet-manual-tests.md — 2026-09-06 19:30

**Result:** PASS - snippet ends on a word boundary with an ellipsis ('...and never…'), cleanup to 0 rows; the seed write also showed the cross-project warn band live (#159, animal-town, 60%).

**Tickets:**
- SIMP-D2-101 — Duplicate-guard messages cut the matched entry's snippet mid-word at 80 chars

## 13-2026-09-06_memory-sweep-manual-tests.md — 2026-09-06 20:25

**Result:** All functional steps pass with pasted evidence (sweep proposes 20, approve/restore/refusals/cap/no-requeue, Task Scheduler registered). Three annotations: piped simplex output is cp1252 in Git Bash so grep says 'Binary file matches' (SIMP-D2-104, bug); C5 passed vacuously and A1 quoted a summary line addopts=-q suppresses (SIMP-D2-105, authoring protocol); SIMP-D2-103 closed on C4, SIMP-D2-102 stays pending until one live --reject in the retire walkthrough

**Tickets:**
- SIMP-D2-104 — simplex CLI output is cp1252 when piped in Git Bash: em dashes become 0x97, grep reports 'Binary file (standard input) matches'
- SIMP-D2-105 — Checklist Authoring Protocol: a verification command must distinguish the action's effect from the pre-state, and quoted pytest output must account for pyproject addopts=-q
- SIMP-D2-103 — simplex memory restore <ID>: reverse a retirement (is_active=1, expires_at NULL, reason on the row)

## 14-2026-09-06_cli-utf8-pipes-manual-tests.md — 2026-09-06 20:38

**Result:** All five steps pass in a plain Git Bash with PYTHONUTF8 unset: doctor/digest through grep are text, dry-run tail shows a real em dash, pipe bytes are 342 200 224, 11 dispatcher tests pass. No new tickets; SIMP-D2-104 closed on the marks

**Tickets:**
- SIMP-D2-104 — simplex CLI output is cp1252 when piped in Git Bash: em dashes become 0x97, grep reports 'Binary file (standard input) matches'

## 15-2026-09-06_sweep-review-refresh-manual-tests.md — 2026-09-06 21:03

**Result:** Sweep review refresh passes on the user's evidence (B1-B6 marked; B7 retire lines OK, the grep 1 was the query echo — authoring defect); section C was run in Git Bash, not Claude, so the ticket-gate fix is unverified and 099 goes to round 16; SIMP-D2-107 filed for three authoring defects

**Tickets:**
- SIMP-D2-107 — Checklist Authoring Protocol: evidence checks must be anchored to the run (session/entry/time) and exit codes must not be masked

## 16-2026-09-06_ticket-gate-parked-manual-tests.md — 2026-09-06 21:17

**Result:** FAIL on the user's evidence: the gate fired in a fresh session 135 s after the parked ticket was touched - root cause SIMP-D2-108 (session_start stamped lazily; '!' prompts never run protocol_gate, the 120 s fallback missed the touch); the 099 query change is correct but unobservable until 108 lands; re-issue as round 17 with the touch time captured into a shell variable

**Tickets:**
- SIMP-D2-108 — ticket-gate session_start is stamped lazily; a session whose prompts are all '! cmd' never runs protocol_gate, so the 120 s fallback misses a ticket touched earlier in the session

## 17-2026-09-06_session-start-stamp-manual-tests.md — 2026-09-06 21:35

**Result:** PASS on the user's marks: prerequisites and C0-C6 all [x]; SessionStart stamp and ticket-gate stamp identical, gate logged skipped/session-ticket-exists for the C3 Write in the captured session; C3 prompt was not typed by the user (Claude issued the Write itself after a hand-made .txt.txt decoy), evidence unaffected

**Tickets:**
- SIMP-D2-099 — ticket-gate ignores tickets parked at pending_user_verification that were touched this session
- SIMP-D2-108 — ticket-gate session_start is stamped lazily; a session whose prompts are all '! cmd' never runs protocol_gate, so the 120 s fallback misses a ticket touched earlier in the session

## 18-2026-09-06_sweep-review-table-manual-tests.md — 2026-09-06 21:55

**Result:** PASS on the user's marks for the acceptance test: B1 table judged decidable, B2 queue emptied on their keep/retire split, B3 keyword block rendered (empty queue); A3/A4/A5 passed with pasted evidence (17 passed). A1/A2 could not be exercised: the user decided the queue (B2) before running section A, so A1 printed 'No pending retire candidates.' and A2 raised IndexError - an authoring ordering defect (SIMP-D2-110); the flat table and --json are covered by A5's hermetic tests and the session's own run

**Tickets:**
- SIMP-D2-109 — Memory retire sweep review needs a fixed structured presentation format
- SIMP-D2-110 — Checklist Authoring Protocol item 12: a step's precondition must not be consumable by an earlier in-session step or by the session's own delivery

## 19-2026-09-06_docs-refresh-manual-tests.md — 2026-09-06 22:19

**Result:** PASS - all 14 steps marked with matching evidence (doc=1 code=16, eight memory subcommands ok, docs=4 code=5, six statuses ok, §5-§9 ok + (§8, digest 1/1, 414 passed, HEALTHY with the expected hook-events warning); C1/C2 spot-reads marked, no notes

**Tickets:**
- SIMP-D2-111 — Documentation refresh: bring README, SETUP, AGENTS.md, PRIVACY, manifest, systems.md, ARCHITECTURE.md and CLAUDE.md file map in line with the current code

## 20-2026-09-06_ci-bare-checkout-isolation-manual-tests.md — 2026-09-27 22:50

**Result:** All 10 boxes passed; develop pushed, CI run 36368026518 success on 6aa4f0c

**Tickets:**
- SIMP-D2-113 — CI fails on develop: pytest leaves a real memory.db in a bare checkout, doctor then reports lost-config instead of fresh clone

