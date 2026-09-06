# Review summary — 2026-09-05

User-facing digest of returned checklists. Not state: the queue lives in the ticket DB.

## 01-2026-09-05_backlog-sweep-round1-manual-tests.md — 2026-09-05 (migrated from database/reports)

**Result:** Item 2 (git_commit allowlist, SIMP-D2-050) passed on screenshots 3 and 4. Item 1 (digest count, SIMP-D2-058) showed `Open: 50` because the animal-town branch did not yet carry the fix — deferred to after the merge. Item 3 (distiller) failed with a hidden `Not logged in` error — fixed under SIMP-D2-082. The report itself lacked the venv activation step and the source of the session id — both drove SIMP-D2-080.

**Tickets:**
- SIMP-D2-080 — Adopt the animal-town review-round workflow for simplex_mind: every user-facing change ships with a step-by-step checkbox checklist the user vets before the ticket closes
- SIMP-D2-081 — git_commit.py reports 'Commit failed' when the only remaining files are untracked (git says 'nothing added to commit')
- SIMP-D2-082 — distiller: claude -p call fails with terminal_reason api_error and the real error text is hidden by the 300-char truncation

## 02-2026-09-05_backlog-sweep-round2-manual-tests.md — 2026-09-06 (migrated from database/reports)

**Result:** All of section A passed after the 10pm limit reset: first live distil (session 013dbc1a, 1049-char summary, 6 candidates), review, approve 3 (memory #306–#308) / reject 3, summary visible in get-session, queue empty. SIMP-D2-082 closed on this evidence. Two defects surfaced from the evidence.

**Tickets:**
- SIMP-D2-083 — distiller dup_hint flags almost every candidate as a near-duplicate - keyword-only hybrid_search normalises the top score to 1.0
- SIMP-D2-084 — conversation views: exclude harness-injected user rows (<local-command-*>, <command-name>, <bash-input>, <bash-stdout>, <task-notification>) from the outline, header and keywords
