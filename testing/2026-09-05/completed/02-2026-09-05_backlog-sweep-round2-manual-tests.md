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

- [ ] **A5. Apply your decisions.** Put the KEEP ids after `--approve` and the DROP ids after
      `--reject`; either list may be omitted if empty:
      ```
      simplex distill --approve <id> <id> --reject <id>
      ```
      Pass: one `APPROVE <id> -> memory #N` per kept id and one `REJECT <id>` per dropped id.
      Fail: any `ERROR: not in pending queue` (typo in an id — nothing is applied, fix and rerun).

- [ ] **A6. Summary landed on the session.** Use the id from A3:
      ```
      py src/utils/agent_skills/conversation/conversation_read.py --action get-session --session-id <id-from-A3>
      ```
      Pass: the top block shows `Summary (distiller):` followed by a paragraph, then
      `## Outline — N user prompt(s) of M messages`.
      Fail: no `Summary` line, or `Session not found`.

- [ ] **A7. Approved facts are in memory.db** (skip if you approved nothing):
      ```
      simplex memory search --query "<a few words from one approved fact>"
      ```
      Pass: the approved entry appears in the results.

- [ ] **A8. Nothing pending.** `simplex distill --review` prints `No pending memory candidates.`

Your verdict on candidate quality (one line): ____________________________________________

---

## B. Digest reminder line (only if A5 left candidates pending — otherwise skip)

- [ ] **B1.** `simplex digest` shows a `## Memory Candidates` section with
      `PENDING MEMORY CANDIDATES: N`. If you approved or rejected everything in A5, this section
      is absent and that is correct.

---

## C. Deferred — do NOT run yet

- [ ] **C1. SIMP-D2-058 digest count on animal-town.** Waits for the develop -> master ->
      animal-town merge; the animal-town branch still runs the old digest. I will hand you a new
      checklist item when the merge is done. Leave unchecked.

---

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
