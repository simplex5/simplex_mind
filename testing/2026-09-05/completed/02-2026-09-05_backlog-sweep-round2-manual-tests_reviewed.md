# Backlog sweep — round 2 manual checks

Mark each box `[x]` when the step passed, or write what you saw under it. Send the file
back (or tell me the step numbers) and I will create tickets from anything that failed
and close the passing ones.

**Verified against:** develop e44679f (2026-09-05)
**Covers:** src/utils/agent_skills/memory/distiller.py, src/utils/agent_skills/conversation/conversation_read.py, src/utils/agent_skills/memory/session_digest.py

## Prerequisites

- [ x] Open Git Bash in the repo and activate the venv (once per terminal window). The prompt
      must start with `(venv)`:
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
- [x] You are on the develop branch. `git branch --show-current` prints `develop`.
- [x] It is after 10pm (America/New_York). Your account's session limit has reset. Before that,
      section A will fail with `You've hit your session limit`, and that failure means nothing.
      there's a new feature to use weekly limit go past the 5 hour
- [ ] Pull the fix: `git pull` prints `Already up to date.` or fast-forwards to `e44679f` or later.
what hapened:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ git pull
There is no tracking information for the current branch.
Please specify which branch you want to merge with.
See git-pull(1) for details.

    git pull <remote> <branch>

If you wish to set tracking information for this branch you can do so with:

    git branch --set-upstream-to=origin/<branch> develop

(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

---

## A. Distiller first live run (SIMP-D2-082, then SIMP-D2-046 follow-up)

Spends one model call on one past session. Nothing reaches memory.db until step A5.

- [ x] **A1. Dry run.**
      ```
      simplex distill --dry-run --limit 1
      ```
      Pass: one line starting `DRY RUN <id> [branch] ...: N transcript chars, model claude-sonnet-5 — nothing called`.
      If instead it says `No undistilled sessions match`, skip to section B and tell me.
evidence: 
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex distill --dry-run --limit 1
DRY RUN be8692a6-ce7 [develop] in the context of the simplex_mind repo which branch have be: 60048 transcript chars, model claude-sonnet-5 — nothing called
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)

- [ x] **A2. Real run.** Takes 20 to 90 seconds.
      ```
      simplex distill --limit 1
      ```
      Pass: a line `DISTILLED <id> [branch] ...: summary N chars, K candidate(s) queued`, followed by
      one indented line per candidate (8-character id, type, importance, scope, text).
      Fail: a line starting `ERROR`. It now prints the real reason after `claude exited 1 (...)`.
      Paste that line under this box.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex distill --limit 1
DISTILLED 013dbc1a-0e5 [develop] what tickets are active and are they still relevant to the c: summary 1049 chars, 6 candidate(s) queued
  30588f72  [decision imp 9 scope global] User requested that going forward, every simplex_mind change affecting user-facing features (CLI commands, dig  (near-duplicate of #305)
  6fdccdc9  [insight imp 7 scope global] In simplex_mind, brain-level fixes (e.g. session_digest changes) cannot be verified by switching to a project   (near-duplicate of #243)
  b4b9ab1d  [fact imp 6 scope global] simplex_mind's `simplex` CLI is installed via `pip install -e .` into venv/Scripts/simplex.exe and is not on t  (near-duplicate of #2)
  a0a8e53b  [fact imp 6 scope global] The simplex_mind distiller's headless `claude -p --bare` calls failed with a misleading 'Not logged in' error   (near-duplicate of #236)
  33825f18  [fact imp 4 scope global] User's Claude account session limit resets at 10pm America/New_York; headless `claude -p` calls (used by simpl  (near-duplicate of #67)
  9b953cbb  [preference imp 7 scope global] User prefers ticket-audit and multi-ticket-decision responses formatted as a single table (ticket | status | v  (near-duplicate of #262)
6 candidate(s) pending — review with --review, resolve with --approve/--reject <id>
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)


- [x ] **A3. Write down the session id.** Copy the first 8 characters after `DISTILLED` here: 013dbc1a
      `________`  (example: `be8692a6`). Step A6 needs it.
after 10pm
- [ x] **A4. Review the queue.**
      ```
      simplex distill --review
      ```
      Pass: `K pending memory candidate(s):` with the same K as A2, each as
      `<id>  [type imp N scope <project> session <id>]` and the proposed fact on the next line.
      Under this box, mark each candidate id as KEEP or DROP. Keep only durable, declarative facts
      (decisions, preferences, project facts). Drop instructions, status updates, commit
      references, and anything already known. `near-duplicate of #N` usually means DROP.

user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex distill --review
6 pending memory candidate(s):
  30588f72  [decision imp 9 scope global session 013dbc1a]  near-duplicate of #305
      User requested that going forward, every simplex_mind change affecting user-facing features (CLI commands, digest output, hook markers, reports) must be vetted by the user via a step-by-step checkbox checklist before the related ticket
closes, mirroring the animal-town review-round workflow; tracked as ticket SIMP-D2-080.
  6fdccdc9  [insight imp 7 scope global session 013dbc1a]  near-duplicate of #243
      In simplex_mind, brain-level fixes (e.g. session_digest changes) cannot be verified by switching to a project branch like animal-town, because checking out a different branch also switches which version of the code runs; verification mu
st happen after code merges to the branch being tested (develop -> master -> project branch).
  b4b9ab1d  [fact imp 6 scope global session 013dbc1a]  near-duplicate of #2
      simplex_mind's `simplex` CLI is installed via `pip install -e .` into venv/Scripts/simplex.exe and is not on the system PATH; it requires `source venv/Scripts/activate` (Git Bash) or `venv\Scripts\Activate.ps1` (PowerShell) per terminal
 window before use, while standalone `py ...` script invocations need no activation.
  a0a8e53b  [fact imp 6 scope global session 013dbc1a]  near-duplicate of #236
      The simplex_mind distiller's headless `claude -p --bare` calls failed with a misleading 'Not logged in' error because `--bare` mode skips login state; fixed by removing `--bare`, running in an empty temp cwd to avoid triggering project
hooks, and surfacing the envelope's actual result/terminal_reason instead of a truncated error slice (SIMP-D2-082).
  33825f18  [fact imp 4 scope global session 013dbc1a]  near-duplicate of #67
      User's Claude account session limit resets at 10pm America/New_York; headless `claude -p` calls (used by simplex_mind's distiller) fail with an API error until the reset.
  9b953cbb  [preference imp 7 scope global session 013dbc1a]  near-duplicate of #262
      User prefers ticket-audit and multi-ticket-decision responses formatted as a single table (ticket | status | verdict) rather than separated into per-ticket paragraphs.

Resolve with --approve <id> [...] and/or --reject <id> [...]
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)

- [x ] **A5. Apply your decisions.** Put the KEEP ids after `--approve` and the DROP ids after
      `--reject`; either list may be omitted if empty:
      ```
      simplex distill --approve <id> <id> --reject <id>
      ```
      Pass: one `APPROVE <id> -> memory #N` per kept id and one `REJECT <id>` per dropped id.
      Fail: any `ERROR: not in pending queue` (typo in an id — nothing is applied, fix and rerun).
evidence: 
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex distill --approve 6fdccdc9 b4b9ab1d 9b953cbb --reject 30588f72 a0a8e53b 33825f18
APPROVE 6fdccdc9 -> memory #306
APPROVE b4b9ab1d -> memory #307
APPROVE 9b953cbb -> memory #308
REJECT 30588f72
REJECT a0a8e53b
REJECT 33825f18
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **A6. Summary landed on the session.** Use the id from A3:
      ```
      py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id 013dbc1a
      ```
      Pass: the top block shows `Summary (distiller):` followed by a paragraph, then
      `## Outline — N user prompt(s) of M messages`.
      Fail: no `Summary` line, or `Session not found`.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id 013dbc1a
=== Session: close-53-63-im-iterative-babbage ===
ID:       013dbc1a-0e53-4f1c-a75b-0b358a04ebd6
Branch:   develop
Period:   2026-09-05 22:16 -> 2026-09-06 05:25 | Messages: 304
Header:   what tickets are active and are they still relevant to the current state of simplex_mind · tickets: SIMP-D2-062, SIMP-D2-032, ANML-D2-533, SIMP-D2-053, SIMP-D2-069, SIMP-D2-070, SIMP-D2-063, ANML-D2-557, ANML-D2-566, ANML-D2-575, SI
MP-D2-058, SIMP-D2-068 · edited: close-53-63-im-iterative-babbage.md, phase0.sh, test_git_commit.py, commit_phase1.sh, patch_phase2.py, tests_phase2.py, commit_phase2.sh, patch_phase34.py, conversation_read.py, test_conversation_read.py, test
_memory_sync.py, tests_phase34.py, checklist_audit.py, test_checklist_audit.py, patch_phase5.py
Keywords: command, local, bash, caveat, user, step, simplex_mind, messages, name, message, args, stdout, commands, plan, check, implement, needs, simplex, simp-d2-062, simp-d2-032

Summary (distiller):
The user asked for a full audit of active SIMP tickets against simplex_mind's current code state; the assistant checked all 22 non-closed tickets against develop/master and reported findings in table form. The user then decided fates for each
 ticket (close, implement, keep open, elaborate, defer) and the assistant executed a large backlog-sweep plan across multiple phases, closing SIMP-D2-053 and SIMP-D2-063, implementing over a dozen tickets, and producing manual-verification re
ports for the user to check off. Along the way the assistant discovered and fixed a distiller bug (SIMP-D2-082, `--bare` flag caused false 'Not logged in' errors) and created new tickets (SIMP-D2-080, 081) including a user-requested process t
icket to require checkbox-style user verification for all user-facing brain changes going forward. Open items left for the user: confirm SIMP-D2-058 digest fix after the develop→master→animal-town merge, retest the distiller after the Claude
session limit resets at 10pm, and work through the round-2 manual-test checklist.

## Outline — 16 user prompt(s) of 304 messages. Expand: --around <uuid-prefix>, filter: --query "...", everything: --full

#0000  a015bf6a  22:16:15  what tickets are active and are they still relevant to the current state of simplex_mind
#0020  dc57650a  22:21:35  show all the tickets in a table that your'e talking about dont' seperate topics into paragraphs
#0022  04dda911  22:31:22  <local-command-caveat>Caveat: The messages below were generated by the user while running local commands. DO NOT respon…
#0023  48b47c1d  22:31:22  <command-name>/plan</command-name> <command-message>plan</command-message> <command-args></command-args>
#0024  10dccaff  22:31:22  <local-command-stdout>Enabled plan mode</local-command-stdout>
#0025  662f47c6  22:31:27  close 53, 63, im not sure how to check 58, implement 62, 61, 67, 76, 50, 30, 43 (we need to discuss this one though), 4…
#0229  4fabcbb7  23:20:14  <command-name>/low-priority</command-name> <command-message>low-priority</command-message> <command-args></command-args>
#0230  31167508  23:20:14  <local-command-caveat>Caveat: The messages below were generated by the user while running local commands. DO NOT respon…
#0231  51c26131  23:20:14  You can continue now. Continue the task you were working on when the usage limit was reached; do not repeat work that i…
#0243  6bed2355  23:29:37  can you create a one off report document that elaborates on these things you're askin gme to do in a step by step very …
#0252  ef5257c7  23:56:29  am i supposed to be able to run these simplex bash commands in terminal? look at this screenshot H:\projects\simplex_mi…
#0260  cd5e52fb  00:11:49  check H:\projects\simplex_mind\database\reports\2026-09-05_backlog-sweep-user-actions_reviewed.md also going forward i …
#0289  d8fe6469  00:49:27  item 2 passed, close 05, but make a new report if you're asking me to check things and put a clear checkbox for me to m…
#0295  d2d1d71a  00:55:09  <bash-input>simplex distill limit 1</bash-input>
#0296  d3f4e758  00:55:09  <bash-stdout></bash-stdout><bash-stderr>/usr/bin/bash: line 1: simplex: command not found </bash-stderr>
#0300  e9c54bb2  05:25:05  step a5 in teh round2 manual tests what do you mean by approve ids and reject ids? im not done yet don't review the doc…
(venv)

- [ x] **A7. Approved facts are in memory.db** (skip if you approved nothing):
      ```
      simplex memory search --query "<a few words from one approved fact>"
      ```
      Pass: the approved entry appears in the results.

- [ x] **A8. Nothing pending.** `simplex distill --review` prints `No pending memory candidates.`

Your verdict on candidate quality (one line): ____________________________________________

---

## B. Digest reminder line (only if A5 left candidates pending — otherwise skip)

- [ ] **B1.** `simplex digest` shows a `## Memory Candidates` section with
      `PENDING MEMORY CANDIDATES: N`. If you approved or rejected everything in A5, this section
      is absent and that is correct.

---

## C. Deferred — do NOT run yet

- [ x] **C1. SIMP-D2-058 digest count on animal-town.** Waits for the develop -> master ->
      animal-town merge; the animal-town branch still runs the old digest. I will hand you a new
      checklist item when the merge is done. Leave unchecked.

---
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex digest
# Session Digest — 2026-09-06 01:31
Branch: `develop`

## Tickets
Open: 8
  HIGH: SIMP-D2-080 — Adopt the animal-town review-round workflow for simplex_mind: every user-facing change ships with a step-by-step checkbox checklist the user vets before the ticket closes
AWAITING YOUR CONFIRMATION (user-reported fixes — please test):
  SIMP-D2-058 — session_digest under-reports open-ticket count - prints capped row count (50) instead of total (193)
  SIMP-D2-082 — distiller: claude -p call fails with terminal_reason api_error and the real error text is hidden by the 300-char truncation

## Recent Decisions (14d)
- [2026-09-06] USER DECISION 2026-09-05: simplex_mind adopts the animal-town review-round workflow. Every change that affects a user-facing feature of the brain (CLI commands, digest output, hook markers, reports) must be vetted by the user t
hrough a step-by-step checkbox checklist (exact commands, expected output, pass/fail) before its ticket closes; the user annotates, tickets come from the annotations, checklist moves to completed/. Ticket SIMP-D2-080 holds the design points;
user said do nothing about it yet beyond the ticket. Triggered by the 2026-09-05 backlog-sweep report review: the 058 check ran old code on the animal-town branch (brain fixes cannot be verified on a project branch before the merge), the venv
 activation step was missing, and step 3.5 did not say where the session id comes from.
- [2026-09-05] DECISIONS 2026-09-05 (SIMP backlog audit on develop, plan close-53-63-im-iterative-babbage.md): SIMP-D2-053 and 063 closed (both on master). User chose to implement 062 (inject the FULL project ref-file content at SessionStart
with a [ref-file: ... injected] marker, not a demand), 061 branch-drift guard, 067, 076, 050, 030, 044, 049, 032, 041, 042, 046 and a reshaped 043: per-session header + keyword list + outline/--around/--query views in conversation_read, full
transcripts still stored; the prose summary paragraph comes from the 046 distiller pass (manual simplex distill, zero unattended spend); a per-prompt session-recall hook is ticketed separately for later. Parked by user: 018 (substitution dete
ctor fired 3x in 6 weeks, cheap fix holds), 028 and 045 (trigger-described). Kept open...

## Active Systems
- **simplex_mind brain (prefix SIMP)**: 5-min cron ingest Claude Code JSONL transcripts into `database/conversation_history.db`

## Recent Commits
- e44679f fix: distiller runs claude -p without --bare (bare mode skips login state -> 'Not logged in'), in an empty temp cwd so no project hooks fire, and surfaces the envelope's result/terminal_reason instead of a 300-char slice (SIMP-D2-08
2)
- b25fe19 docs: backlog sweep - manifest rows (checklist_audit, evidence_capture, verification_stop, distiller, digest/gate/ticket-gate/push-guard/git_commit/memory_sync/conversation updates), systems.md protocol-layer + conversation/distille
r entries, ARCHITECTURE conversation v4 / hooks evidence / distiller state, AGENTS.md + CLAUDE.md history views and distiller notes (SIMP-D2-032, 041, 042, 043, 044, 046, 049, 050, 061, 062, 076)
- f029be7 improvement: conversation_ingest --rebuild-headers backfills sessions.header/keywords for sessions ingested before migration 4; ingest tests isolated from the real DB (SIMP-D2-043)
- 9366881 feat: memory distiller phase 1 (simplex distill, manual) - headless claude -p --bare over quiet undistilled sessions writes sessions.summary and queues memory CANDIDATES to distiller_state.json with near-duplicate hints; --review/--
approve/--reject validated together; approved entries carry provenance=distiller and the session's project scope; digest + protocol_gate surface the queue (SIMP-D2-046)
- 120a442 fix: evidence_capture pass heuristics match the measured Bash payload (no exit code; pytest -q progress line counts as a pass); doctor hook test lists the two new hooks (SIMP-D2-042)

## Subconscious
Autotune last run: 2026-08-30 — run over 457 prompts: 10 queued for review, 0 already pending
SUBCONSCIOUS INDEX STALE — pieces/keywords edited after last build; run subconscious_index.py to refresh

## Project Ref File
No active project on branch `develop` — brain tools only (SIMP tickets).

(venv)

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal (Git Bash). PowerShell: `venv\Scripts\Activate.ps1` |
| `simplex distill --dry-run --limit N` | Picks up to N quiet, undistilled sessions and reports transcript sizes; calls nothing |
| `simplex distill --limit N` | Distils N sessions for real (one model call each); writes the summary, queues candidates |
| `simplex distill --review` | Lists pending candidates with ids |
| `simplex distill --approve ID... --reject ID...` | Writes kept candidates to memory.db, discards dropped ones; refuses everything if any id is wrong |
| `simplex distill --session-id <uuid>` | Distils one specific session, ignoring the quiet/size gates |
| `py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <id>` | Header, summary, outline for one session (`--full` for everything) |
| `simplex memory search --query "..."` | Keyword + semantic search over memory.db |
| `simplex digest` | The session-start digest, printed on demand |

Every command here is safe to rerun. The only spend is A2 (one model call).
