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

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `aeb42e1` or later.

---

## A. The digest and the audit see the brain's own checklists

- [ ] **A1. The digest names this checklist next to the waiting ticket.**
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

- [ ] **A2. The auditor runs on develop without a project.**
      ```
      simplex checklist audit
      ```
      Pass: first line `Checklist audit — simplex_mind (H:/projects/simplex_mind/testing)`,
      then `pending: 1`, and this file listed with `no commits since aeb42e106e` (or
      `N commit(s) since aeb42e106e` if commits landed after the scaffold — expected, do not report).
      <!-- src: checklist_audit.py render -->
      Fail: `ERROR: no active project`.

---

## B. The ticket tool enforces the rule (throwaway ticket)

- [ ] **B1. Create a throwaway user-facing ticket.**
      ```
      simplex ticket create --type task --title "throwaway: review workflow probe" --user-facing
      ```
      Pass: `OK SIMP-D2-0NN created`. Write the id here: `SIMP-D2-____`
      <!-- src: tickets/ticket_create.py main -->
      Where the value comes from: the `OK ... created` line.

- [ ] **B2. Parking without a checklist is denied.** Use the id from B1:
      ```
      simplex ticket update --id SIMP-D2-0NN --status pending_user_verification
      ```
      Pass: the output starts `ERROR [closure-guard] SIMP-D2-0NN is user-facing — it ships with a
      checkbox checklist the user runs (SIMP-D2-080).` and names `simplex checklist new`.
      <!-- src: tickets/ticket_db.py _closure_guard -->
      Fail: `SIMP-D2-0NN updated`.

- [ ] **B3. Closing without a checklist is denied even with a confirmation.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status done --user-confirmed "probe"
      ```
      Pass: `ERROR [closure-guard] SIMP-D2-0NN is user-facing and has no checklist recorded — ...`
      Fail: `SIMP-D2-0NN updated`.

- [ ] **B4. The list marks it user-facing.**
      ```
      simplex ticket list --query "throwaway"
      ```
      Pass: the row for SIMP-D2-0NN shows `*` in the `UF` column.
      <!-- src: tickets/ticket_list.py format_table -->

---

## C. Scaffold, park, complete, close (the whole loop on the throwaway ticket)

- [ ] **C1. Scaffold a checklist for it.**
      ```
      simplex checklist new --feature probe --ticket SIMP-D2-0NN --covers README.md
      ```
      Pass: `OK testing/2026-09-06/04-2026-09-06_probe-manual-tests.md created and recorded on SIMP-D2-0NN`
      (the number is `04` because 01–03 exist today; if you run this on a later day the
      folder date and number differ — expected). Write the path here: `____________`
      <!-- src: checklist_new.py main -->

- [ ] **C2. The file has the header the auditor needs.**
      ```
      head -8 testing/2026-09-06/04-2026-09-06_probe-manual-tests.md
      ```
      Pass: lines `**Verified against:** <40-char sha>`, `**Covers:** README.md`,
      `**Branch under test:** develop — ...`.

- [ ] **C3. Parking now succeeds.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status pending_user_verification
      ```
      Pass: `OK SIMP-D2-0NN updated` and the JSON shows `"status": "pending_user_verification"`
      and `"checklist": "testing/2026-09-06/04-2026-09-06_probe-manual-tests.md"`.

- [ ] **C4. Completing without a reviewed twin is refused.**
      ```
      simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe"
      ```
      Pass: `ERROR no reviewed twin: 04-2026-09-06_probe-manual-tests_reviewed.md — ...`
      <!-- src: checklist_complete.py complete -->

- [ ] **C5. Make the twin, then complete.**
      ```
      cp testing/2026-09-06/04-2026-09-06_probe-manual-tests.md testing/2026-09-06/04-2026-09-06_probe-manual-tests_reviewed.md
      simplex checklist complete testing/2026-09-06/04-2026-09-06_probe-manual-tests.md --result "probe round, all pass" --tickets SIMP-D2-0NN
      ```
      Pass: `OK summary updated: .../testing/2026-09-06/00-REVIEW_SUMMARY.md` and two
      `moved -> .../completed/04-...` lines. `ls testing/2026-09-06/completed/` now shows both
      `04-` files, and `tail -6 testing/2026-09-06/00-REVIEW_SUMMARY.md` ends with a block
      `## 04-2026-09-06_probe-manual-tests.md — ...` containing `- SIMP-D2-0NN — throwaway: review workflow probe`.

- [ ] **C6. Closing with your marks succeeds.**
      ```
      simplex ticket update --id SIMP-D2-0NN --status done --user-confirmed "[x] probe"
      ```
      Pass: `OK SIMP-D2-0NN updated`, status `done`, and the notes end with
      `CLOSURE CONFIRMED BY USER (verbatim): "[x] probe"`.

- [ ] **C7. Clean up the probe** (removes the two probe files and the summary block; the
      ticket stays as history — expected):
      ```
      rm testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests.md testing/2026-09-06/completed/04-2026-09-06_probe-manual-tests_reviewed.md
      git checkout -- testing/2026-09-06/00-REVIEW_SUMMARY.md
      git status --short
      ```
      Pass: `git status --short` prints nothing (tree clean).
      Fail: anything listed — paste it; I will clean up.

---

## D. master never carries testing/ (read-only checks)

- [ ] **D1. master is clean today.**
      ```
      git ls-tree -d master testing
      ```
      Pass: no output at all.
      <!-- src: push_guard.py _master_carries_develop_only -->

- [ ] **D2. doctor agrees.**
      ```
      simplex doctor
      ```
      Pass: a line `[ OK ] master develop-only: master carries no develop-only dirs` and the line
      `[ OK ] closure-guard: v3 schema (origin + user_facing/checklist): brain, animal-town, gta4-debug, dlss5, florida-property-tax`.
      <!-- src: doctor.py check_master_develop_only, check_closure_guard -->
      Expected — do not report: `[WARN] hook events: N degraded outcome(s)` (old rows from
      2026-09-05, ageing out). `RESULT: HEALTHY with N warning(s)` is a pass.

- [ ] **D3. The merge helper explains itself.**
      ```
      py src/utils/agent_skills/git_commit.py merge-master --help
      ```
      Pass: usage text mentioning `--skip-tests` and `Merge develop into master, stripping
      develop-only dirs (testing/)`. Nothing is merged by `--help`.

---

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
