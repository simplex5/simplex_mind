# Review-round workflow for the brain — manual tests (SIMP-D2-080)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-09-06_review-workflow-manual-tests_reviewed.md`. Ticket SIMP-D2-080 closes only on your marks.

**Verified against:** aeb42e106e3aaa7d137e4c9c9f9201cd67c8c5af
**Covers:** src/utils/agent_skills/tickets/ticket_db.py, src/utils/agent_skills/checklist_new.py, src/utils/agent_skills/checklist_complete.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/push_guard.py, src/utils/agent_skills/memory/session_digest.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

This checklist was scaffolded by the tool it tests (`simplex checklist new`), so section A
also proves the scaffold. Sections B and C create and then delete one throwaway ticket
(`SIMP-D2-0NN`, whatever number it gets) — that is expected and harmless.

## Prerequisites

- [ x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ x] `git branch --show-current` prints `develop`.
- [x ] `git pull` prints `Already up to date.` or fast-forwards to `aeb42e1` or later.

---

## A. The digest and the audit see the brain's own checklists

- [x ] **A1. The digest names this checklist next to the waiting ticket.**
      ```
      simplex digest
      ```
      Pass: under `AWAITING YOUR CONFIRMATION` there is a line
      `SIMP-D2-080 — Adopt the animal-town review-round workflow ... — checklist: testing/2026-09-06/03-2026-09-06_review-workflow-manual-tests.md`
      <!-- src: memory/session_digest.py generate_digest -->
      and, right after the AWAITING block, `Pending checklists: 1 — 0 cite closed tickets, 0 have commits since verification (checklist_audit.py)`
      <!-- src: checklist_audit.py digest_line -->
      (the second number may be higher if commits landed after the scaffold — expected, do not report).
      Fail: no `checklist:` suffix, or `Pending checklists:` missing on develop.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex digest
# Session Digest — 2026-09-06 02:22
Branch: `develop`

## Tickets
Open: 6
AWAITING YOUR CONFIRMATION (user-reported fixes — please test):
  SIMP-D2-080 — Adopt the animal-town review-round workflow for simplex_mind: every user-facing change ships with a step-by-step checkbox checklist the user vets before the ticket closes — checklist: testing/2026-09-06/03-2026-09-06_review-wo
rkflow-manual-tests.md
Pending checklists: 1 — 0 cite closed tickets, 1 have commits since verification (checklist_audit.py)

## Recent Decisions (14d)
- [2026-09-06] SHIPPED 2026-09-06 (SIMP-D2-080, user-mandated): simplex_mind runs the animal-town review-round workflow on itself. A change is user-facing when it alters anything the user runs, reads or sees (simplex commands/output, digest,
hook markers, reports, README/SETUP, ticket/memory CLI). Such tickets carry a set-only user_facing flag; the closure guard (rule 2, ticket_db) denies pending_user_verification until a checklist path is recorded and denies done/wont_fix withou
t checklist + the user's quoted marks. Checklists live in testing/<date>/NN-<date>_<slug>-manual-tests.md, scaffolded by 'simplex checklist new' (Verified-against/Covers/Branch-under-test header, venv prerequisites, step template, appendix),
closed by 'simplex checklist complete' (00-REVIEW_SUMMARY + move to completed/). testi...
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
- 3e25c0a feat: checklist_new counts completed/ when picking the next NN; merge-master carries its own description; round-5 dogfood checklist for the review workflow itself, scaffolded by the new tool (SIMP-D2-080)
- aeb42e1 docs: brain adopts the review-round workflow - CLAUDE.md/AGENTS.md gain the MANDATORY user-facing-checklist rule and the Checklist Authoring Protocol, closure guard rule 2, merge-master, checklist new/complete; manifest, systems.md,
 ARCHITECTURE ticket columns v3; rounds 1-4 migrated into testing/<date>/completed/ with per-day 00-REVIEW_SUMMARY (SIMP-D2-080)
- dc2c1d7 feat: testing/ is develop-only - git_commit.py merge-master strips it from the merge commit (and treats git's 'nothing added to commit' as clean, SIMP-D2-081); push_guard denies pushing a master that carries it; doctor warns; eviden
ce screenshots gitignored; tests for the whole review workflow (SIMP-D2-080, SIMP-D2-081)
- 1f381c3 feat: simplex checklist new (scaffold with Verified-against/Covers/Branch-under-test header, prerequisites, step template, appendix; records the path on the ticket) and simplex checklist complete (requires the _reviewed twin, append
s 00-REVIEW_SUMMARY, moves the pair into completed/); checklist audit + digest fall back to the brain's own testing/ on develop; AWAITING line names the checklist (SIMP-D2-080)
- 3dd752c feat: ticket schema v3 - user_facing (set-only) + checklist path; closure guard rule 2 denies pending_user_verification without a recorded checklist and done/wont_fix without checklist + user marks on user-facing tickets; --user-fac
ing/--checklist CLI flags, UF column, ticket_read lines; doctor closure check reads v3 (SIMP-D2-080)

## Subconscious
Autotune last run: 2026-08-30 — run over 457 prompts: 10 queued for review, 0 already pending

## Project Ref File
No active project on branch `develop` — brain tools only (SIMP tickets).

(venv)

- [ x] **A2. The auditor runs on develop without a project.**
      ```
      simplex checklist audit
      ```
      Pass: first line `Checklist audit — simplex_mind (H:/projects/simplex_mind/testing)`,
      then `pending: 1`, and this file listed with `no commits since aeb42e106e` (or
      `N commit(s) since aeb42e106e` if commits landed after the scaffold — expected, do not report).
      <!-- src: checklist_audit.py render -->
      Fail: `ERROR: no active project`.

---
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex checklist audit
Checklist audit — simplex_mind (H:/projects/simplex_mind/testing)
  pending: 1   citing closed tickets: 0   commits since verification: 1   header errors: 0

- H:/projects/simplex_mind/testing/2026-09-06/03-2026-09-06_review-workflow-manual-tests.md
    1 commit(s) since aeb42e106e (6 covered path(s)):
      3e25c0a feat: checklist_new counts completed/ when picking the next NN; merge-master carries its own description; round-5 dogfood checklist for the review workflow itself, scaffolded by the new tool (SIMP-D2-080)
    SIMP-D2-080    pending_user_verification L1: # Review-round workflow for the brain — manual tests (SIMP-D2-080)
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

## B. The ticket tool enforces the rule (throwaway ticket)

- [x ] **B1. Create a throwaway user-facing ticket.**
      ```
      simplex ticket create --type task --title "throwaway: review workflow probe" --user-facing
      ```
      Pass: `OK SIMP-D2-0NN created`. Write the id here: `SIMP-D2-____`
      <!-- src: tickets/ticket_create.py main -->
      Where the value comes from: the `OK ... created` line.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex ticket create --type task --title "throwaway: review workflow probe" --user-facing
OK SIMP-D2-086 created
{
  "success": true,
  "id": "SIMP-D2-086",
  "ticket": {
    "id": "SIMP-D2-086",
    "ticket_type": "task",
    "status": "open",
    "priority": "medium",
    "title": "throwaway: review workflow probe",
    "description": "",
    "project": "global",
    "how_discovered": "manually logged",
    "created_at": "2026-09-06 06:24:43",
    "updated_at": "2026-09-06 06:24:43",
    "resolved_at": null,
    "notes": null,
    "origin": null,
    "split_from": null,
    "user_facing": 1,
    "checklist": null
  }
}
(venv)
<user>@ne
- [x ] **B2. Parking without a checklist is denied.** Use the id from B1:
      ```
      simplex ticket update --id SIMP-D2-0NN --status pending_user_verification
      ```
      Pass: the output starts `ERROR [closure-guard] SIMP-D2-0NN is user-facing — it ships with a
      checkbox checklist the user runs (SIMP-D2-080).` and names `simplex checklist new`.
      <!-- src: tickets/ticket_db.py _closure_guard -->
      Fail: `SIMP-D2-0NN updated`.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex ticket update --id SIMP-D2-086 --status pending_user_verification
ERROR [closure-guard] SIMP-D2-086 is user-facing — it ships with a checkbox checklist the user runs (SIMP-D2-080). Write it first (simplex checklist new --feature <slug> --ticket SIMP-D2-086 --covers <paths>), then park with --checklist testi
ng/<date>/NN-<date>_<slug>-manual-tests.md --status pending_user_verification.
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **B3. Closing without a checklist is denied even with a confirmation.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status done --user-confirmed "probe"
      ```
      Pass: `ERROR [closure-guard] SIMP-D2-0NN is user-facing and has no checklist recorded — ...`
      Fail: `SIMP-D2-0NN updated`.
evidence: 
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex ticket update --id SIMP-D2-086 --status done --user-confirmed "probe"
ERROR [closure-guard] SIMP-D2-086 is user-facing and has no checklist recorded — the user's checklist marks are the only acceptance (SIMP-D2-080). Write the checklist, park at pending_user_verification, and close only with --user-confirmed qu
oting their marks.
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **B4. The list marks it user-facing.**
      ```
      simplex ticket list --query "throwaway"
      ```
      Pass: the row for SIMP-D2-0NN shows `*` in the `UF` column.
      <!-- src: tickets/ticket_list.py format_table -->

---
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex ticket list --query "throwaway"
ID           Type  Status  Priority  Origin  UF  Project  Title
-----------  ----  ------  --------  ------  --  -------  --------------------------------
SIMP-D2-086  task  open    medium            *   global   throwaway: review workflow probe

1 of 1 ticket(s) shown
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

## C. Scaffold, park, complete, close (the whole loop on the throwaway ticket)

- [ x] **C1. Scaffold a checklist for it.**
      ```
      simplex checklist new --feature probe --ticket SIMP-D2-0NN --covers README.md
      ```
      Pass: `OK testing/2026-09-06/04-2026-09-06_probe-manual-tests.md created and recorded on SIMP-D2-0NN`
      (the number is `04` because 01–03 exist today; if you run this on a later day the
      folder date and number differ — expected). Write the path here: `____________`
      <!-- src: checklist_new.py main -->
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex checklist new --feature probe --ticket SIMP-D2-086 --covers README.md
OK testing/2026-09-06/04-2026-09-06_probe-manual-tests.md created and recorded on SIMP-D2-086
Next: replace the template step(s) from the repo's current state, then park the ticket:
  ticket_update.py --id SIMP-D2-086 --status pending_user_verification
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **C2. The file has the header the auditor needs.**
      ```
      head -8 testing/2026-09-06/04-2026-09-06_probe-manual-tests.md
      ```
      Pass: lines `**Verified against:** <40-char sha>`, `**Covers:** README.md`,
      `**Branch under test:** develop — ...`.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ head -8 testing/2026-09-06/04-2026-09-06_probe-manual-tests.md
# Probe — manual tests (SIMP-D2-086)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-09-06_probe-manual-tests_reviewed.md`. Ticket SIMP-D2-086 closes only on your marks.

**Verified against:** 3e25c0ab420300e43a7fcce5b01ed99a88cdde16
**Covers:** README.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **C3. Parking now succeeds.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status pending_user_verification
      ```
      Pass: `OK SIMP-D2-0NN updated` and the JSON shows `"status": "pending_user_verification"`
      and `"checklist": "testing/2026-09-06/04-2026-09-06_probe-manual-tests.md"`.
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex ticket update --id SIMP-D2-086 --status pending_user_verification
OK SIMP-D2-086 updated
{
  "success": true,
  "id": "SIMP-D2-086",
  "ticket": {
    "id": "SIMP-D2-086",
    "ticket_type": "task",
    "status": "pending_user_verification",
    "priority": "medium",
    "title": "throwaway: review workflow probe",
    "description": "",
    "project": "global",
    "how_discovered": "manually logged",
    "created_at": "2026-09-06 06:24:43",
    "updated_at": "2026-09-06 06:30:21",
    "resolved_at": null,
    "notes": null,
    "origin": null,
    "split_from": null,
    "user_facing": 1,
    "checklist": "testing/2026-09-06/04-2026-09-06_probe-manual-tests.md"
  }
}
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [x ] **C4. Completing without a reviewed twin is refused.**
      ```
      simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe"
      ```
      Pass: `ERROR no reviewed twin: 04-2026-09-06_probe-manual-tests_reviewed.md — ...`
      <!-- src: checklist_complete.py complete -->
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe"
ERROR no reviewed twin: 04-2026-09-06_probe-manual-tests_reviewed.md — the user returns the annotated copy under that name; a round is not complete without it
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [X ] **C5. Make the twin, then complete.**
      ```
      cp testing/2026-09-06/04-2026-09-06_probe-manual-tests.md testing/2026-09-06/04-2026-09-06_probe-manual-tests_reviewed.md
      simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe round, all pass" --tickets SIMP-D2-0NN
      ```
      Pass: `OK summary updated: .../testing/2026-09-06/00-REVIEW_SUMMARY.md` and two
      `moved -> .../completed/04-...` lines. `ls testing/2026-09-06/completed/` now shows both
      `04-` files, and `tail -6 testing/2026-09-06/00-REVIEW_SUMMARY.md` ends with a block
      `## 04-2026-09-06_probe-manual-tests.md — ...` containing `- SIMP-D2-0NN — throwaway: review workflow probe`.
EVIDENCE:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe round, all pass" --tickets SIMP-D2-086
OK summary updated: H:/projects/simplex_mind/testing/2026-09-06/00-REVIEW_SUMMARY.md
   moved -> H:/projects/simplex_mind/testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests.md
   moved -> H:/projects/simplex_mind/testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests_reviewed.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$

- [ x] **C6. Closing with your marks succeeds.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status done --user-confirmed "[x] probe"
      ```
      Pass: `OK SIMP-D2-0NN updated`, status `done`, and the notes end with
      `CLOSURE CONFIRMED BY USER (verbatim): "[x] probe"`.
evidence:
$ simplex ticket update --id SIMP-D2-086 --status done --user-confirmed "[x] probe"
OK SIMP-D2-086 updated
{
  "success": true,
  "id": "SIMP-D2-086",
  "ticket": {
    "id": "SIMP-D2-086",
    "ticket_type": "task",
    "status": "done",
    "priority": "medium",
    "title": "throwaway: review workflow probe",
    "description": "",
    "project": "global",
    "how_discovered": "manually logged",
    "created_at": "2026-09-06 06:24:43",
    "updated_at": "2026-09-06 06:33:41",
    "resolved_at": "2026-09-06 06:33:41",
    "notes": "[2026-09-06 06:33:41] CLOSURE CONFIRMED BY USER (verbatim): \"[x] probe\"",
    "origin": null,
    "split_from": null,
    "user_facing": 1,
    "checklist": "testing/2026-09-06/04-2026-09-06_probe-manual-tests.md"
  }
}
(venv)

- [x ] **C7. Clean up the probe** (removes the two probe files and the summary block; the
      ticket stays as history — expected):
      ```
      rm testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests.md testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests_reviewed.md
      git checkout -- testing/2026-09-06/00-REVIEW_SUMMARY.md
      git status --short
      ```
      Pass: `git status --short` prints nothing (tree clean).
      Fail: anything listed — paste it; I will clean up.

---
evidence:
user@host MINGW64 /h/projects/simplex_mind (develop)
$ rm testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests.md testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests_reviewed.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ git checkout -- testing/2026-09-06/00-REVIEW_SUMMARY.md
(venv)
user@host MINGW64 /h/projects/simplex_mind (develop)
$ git status --short
(venv)

## D. master never carries testing/ (read-only checks)

- [ x] **D1. master is clean today.**
      ```
      git ls-tree -d master testing
      ```
      Pass: no output at all.
      <!-- src: push_guard.py _master_carries_develop_only -->
evidence:
$ git ls-tree -d master testing
(venv)

- [x ] **D2. doctor agrees.**
      ```
      simplex doctor
      ```
      Pass: a line `[ OK ] master develop-only: master carries no develop-only dirs` and the line
      `[ OK ] closure-guard: v3 schema (origin + user_facing/checklist): brain, animal-town, gta4-debug, dlss5, florida-property-tax`.
      <!-- src: doctor.py check_master_develop_only, check_closure_guard -->
      Expected — do not report: `[WARN] hook events: N degraded outcome(s)` (old rows from
      2026-09-05, ageing out). `RESULT: HEALTHY with N warning(s)` is a pass.
evidence:
$ simplex doctor
simplex_mind doctor — 15 checks
[ OK ] onboarding: complete
[ OK ] projects.yaml: 4 project(s), machine D2
[ OK ] tickets: brain: 6 open; animal-town: 211 open; gta4-debug: 0 open; dlss5: 1 open; florida-property-tax: 4 open
[ OK ] closure-guard: v3 schema (origin + user_facing/checklist): brain, animal-town, gta4-debug, dlss5, florida-property-tax
[ OK ] memory: 312 entries, last write 2026-09-06
[ OK ] history: 111 sessions, 11442 messages
[ OK ] subconscious: index built and fresh
[ OK ] autotune: last run 2026-08-30
[ OK ] venv: deps match requirements.txt pins
[ OK ] hooks: digest, recall, gate, memory-recall, ingest, ticket-gate, push-guard, evidence-capture, verify-gate registered
[WARN] hook events: 4 degraded outcome(s) in the last 7 days; last event 2026-09-06 06:33:41
       -> inspect: SELECT * FROM hook_events WHERE outcome='degraded' ORDER BY id DESC
[ OK ] db integrity: 4 database(s): FKs + integrity clean
[ OK ] git identity: simplex5 <dev@simplex5.com>
[ OK ] branch: develop — no active project (brain/SIMP mode)
[ OK ] master develop-only: master carries no develop-only dirs

RESULT: HEALTHY with 1 warning(s)
(venv)

- [x ] **D3. The merge helper explains itself.**
      ```
      py src/utils/agent_skills/git_commit.py merge-master --help
      ```
      Pass: usage text mentioning `--skip-tests` and `Merge develop into master, stripping
      develop-only dirs (testing/)`. Nothing is merged by `--help`.

---
evidence:
$ py src/utils/agent_skills/git_commit.py merge-master --help
usage: git_commit.py merge-master [-h] [-m MESSAGE] [--skip-tests]

Merge develop into master, stripping develop-only dirs (testing/): runs pytest first, --no-ff --no-commit merge, git rm of the dirs, commit, back to develop (SIMP-D2-080).

options:
  -h, --help            show this help message and exit
  -m MESSAGE, --message MESSAGE
                        Merge commit message
  --skip-tests          Do not run pytest first
(venv)

## Known limits

- The real develop→master merge (`merge-master` without `--help`) is not exercised here; it
  runs when you say "merge develop to master". Its strip behaviour is covered by the unit test
  `test_merge_master_strips_testing_and_returns_to_develop`.
- The push-guard denial for a dirty master is unit-tested only (`test_push_guard_denies_master_that_carries_testing`); no real push is attempted.
- Whether a change counts as user-facing is still my judgment at ticket creation; the tool
  cannot infer it. If you see a change that should have carried a checklist and did not,
  that is the failure to report.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` on PATH for this terminal window |
| `simplex digest` | Prints the session-start digest on demand (no spend) |
| `simplex checklist audit` | Lists pending checklists for the active project, or the brain on develop/master |
| `simplex ticket create --type task --title "..." --user-facing` | Creates a ticket flagged user-facing (set-only flag) |
| `simplex ticket update --id ID --status ... [--user-confirmed "..."] [--checklist path]` | Status change; the closure guard denies the transitions this checklist probes |
| `simplex ticket list --query "..."` | Substring search over titles/descriptions, all statuses; `UF` column = user-facing |
| `simplex checklist new --feature <slug> --ticket ID --covers <paths>` | Scaffolds `testing/<today>/NN-<today>_<slug>-manual-tests.md` and records it on the ticket |
| `simplex checklist complete <path> --result "..." --tickets ID...` | Appends to the day's `00-REVIEW_SUMMARY.md`, moves checklist + `_reviewed` into `completed/` |
| `git ls-tree -d master testing` | Shows whether master's tree contains `testing/` (empty = clean) |
| `simplex doctor` | 15 health checks, exit 1 when degraded |
| `py src/utils/agent_skills/git_commit.py merge-master --help` | Usage only; the real command merges develop into master and strips `testing/` |

No step spends model tokens. B1 creates one throwaway ticket that stays in the DB as `done`.
