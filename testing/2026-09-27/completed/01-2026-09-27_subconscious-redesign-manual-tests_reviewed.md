# Subconscious redesign — manual tests (SIMP-D2-130)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-27_subconscious-redesign-manual-tests_reviewed.md`. Ticket SIMP-D2-130 closes only on your marks.

**Verified against:** 7cd189f3a43d9f84da7d0c296651184fa3e29bcb
**Covers:** src/utils/agent_skills/subconscious/subconscious_recall.py, src/utils/agent_skills/subconscious/subconscious_audit.py, src/utils/agent_skills/subconscious/subconscious_index.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/doctor.py, scripts/setup_windows_tasks.ps1, subconscious/, CLAUDE.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).
`animal-town` does NOT carry the redesign yet (only the notification-skip fix) — run every
step with simplex_mind on `develop`.

What changed: the subconscious hook now fires only on review requests ("can you review",
"audit", "sanity check" …) and injects the two review pieces; it matches whole words only and
no longer loads an embedding model. Corrections and bug reports are handled by always-on rules
in CLAUDE.md instead (your wording for those is never the same twice — measured on 691 of your
prompts). Autotune is gone; a weekly **miss audit** labels your new prompts with Claude
(at most 5 calls a week), scores the triggers, and queues trigger changes for your approval.

Sections A, B, D, E, F and G run in Git Bash. Step C3 runs inside a Claude session — it says
so at the step.

## Prerequisites

- [x ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [x ] `git branch --show-current` prints `develop`.
- [ x] `git pull` prints `Already up to date.` or fast-forwards to `7cd189f` or later.

---

## A. The recall hook (fed exactly the way Claude Code feeds it)

Each step uses its own fresh session id (`chk-…-<seconds>`), so the per-piece cooldown from
one step never leaks into the next. The hook prints nothing when it does not fire, so every
step also reads the hook's own log row from `database/hooks.db` for that session id — a missing
row fails loudly with `TypeError`.

- [x ] **A0. Rebuild the index from the two live pieces.**
      ```
      simplex subconscious index
      ```
      Pass: `Indexed 2 pieces from H:\projects\simplex_mind\subconscious` then a `-> …subconscious_index.json (23 KB)` line. <!-- src: subconscious_index.py build_index -->
      Fail: `Indexed 10 pieces` or `Indexed 5 pieces` (archived pieces still being read), or a traceback.

- [x ] **A1. A review request fires both review pieces, and the log names the keywords that matched.**
      ```
      SID=chk-a1-$(date +%s); echo "{\"prompt\": \"can you review the digest wording for me please\", \"session_id\": \"$SID\"}" | py src/utils/agent_skills/subconscious/subconscious_recall.py | cut -c1-73; echo; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: two lines — `{"systemMessage": "[subconscious: risk-triage, attack-your-conclusion]",` and `fired risk-triage[can you review|you review],attack-your-conclusion[can you review|you review]`. <!-- src: subconscious_recall.py main() systemMessage + _done("fired", …) reason -->
      Fail: an empty first line, or a second line other than `fired …`, or `TypeError: … NoneType` (the hook never logged — it did not run).

- [ x] **A2. Words that only *contain* a trigger no longer fire ("different" is not "diff", "reviewer" is not "review").**
      ```
      SID=chk-a2-$(date +%s); echo "{\"prompt\": \"we are working on a different branch and the reviewer agent checklist is done\", \"session_id\": \"$SID\"}" | py src/utils/agent_skills/subconscious/subconscious_recall.py; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: exactly one line, `skipped no-match`. <!-- src: subconscious_recall.py main() _done("skipped", "no-match"); matched_keywords whole-word -->
      Fail: a `{"systemMessage": …` line (a piece fired), or `TypeError: … NoneType`.

- [x ] **A3. A background agent's report is skipped even when it contains a trigger phrase.**
      ```
      SID=chk-a3-$(date +%s); printf '{"prompt": "<task-notification><task-id>abc123</task-id><summary>Agent finished</summary><result>can you review the audit</result></task-notification>", "session_id": "%s"}' "$SID" | py src/utils/agent_skills/subconscious/subconscious_recall.py; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: exactly one line, `skipped task-notification`. <!-- src: subconscious_recall.py main() is_task_notification branch -->
      Fail: a `{"systemMessage": …` line, or `skipped no-match` (the notification was treated as your words).

---

## B. The miss audit (read-only — no model call)

- [ x] **B1. Dry run: counts and the current score, with no spend.**
      ```
      simplex subconscious audit --dry-run
      ```
      Pass: four lines — `eligible prompts: 691; labelled: 691; unlabelled: 0` (numbers may be higher if you have typed new prompts since; `unlabelled` is then above 0), `model calls needed: 0 (batches of 40); this run would make 0 (cap 5)`, `current triggers vs existing labels: review_request recall 0.55 precision 0.70 (29 labelled); always-on rules: correction 82, bug_report 70`, `DRY RUN — no model call, nothing written.` <!-- src: subconscious_audit.py run(dry_run=True), _metrics_line -->
      Fail: a traceback, or no `always-on rules:` part.

- [ x] **B2. The report shows corrections and bug reports as always-on rules, and scores the review triggers.**
      ```
      simplex subconscious audit --report --limit 2
      ```
      Pass: the table contains `| correction | 82 | always-on rule, no piece | - | - | - | - |`, `| bug_report | 70 | always-on rule, no piece | - | - | - | - |` and `| review_request | 29 | 16 | 0.55 | 23 | 16 | 0.7 |`, followed by `MISSES (a moment with pieces happened, none of them fired): 13` and `FALSE FIRES (a piece fired for a different moment): 7` with two example lines each, and `keep-or-retire review due: 2026-10-11`. <!-- src: subconscious_audit.py report() -->
      Fail: a `bug_report` row with numbers instead of `always-on rule`, or a traceback.
      Expected — do not report: some example lines look mislabelled (e.g. your own "i'd like you to review things one by one" labelled `none`). The labels come from a model and carry some noise; see Known limits.

---

## C. Where the audit reminds you (while one candidate is queued)

These steps need the queued candidate `#2` that section E resolves — run C before E.

- [x ] **C1. Doctor reports the audit instead of autotune.**
      ```
      simplex doctor | grep -E "subconscious|autotune|RESULT"
      ```
      Pass: `[ OK ] subconscious: index built and fresh`, `[ OK ] subconscious audit: last run 2026-09-27, 691 prompts labelled, 1 trigger candidates pending review`, then a `RESULT: HEALTHY` line — and no line containing `autotune`. <!-- src: doctor.py check_subconscious, check_subconscious_audit -->
      Fail: any `autotune` line, `[FAIL] subconscious audit`, or `[WARN] subconscious: index stale`.

- [x ] **C2. The session digest carries the audit lines.**
      ```
      simplex digest | sed -n '/^## Subconscious/,/^$/p'
      ```
      Pass: `## Subconscious`, then `Subconscious audit last run: 2026-09-27 — labelled 1 new prompt(s) in 1 call(s), 0 left; 0 queued, 1 pending; review_request recall 0.55 precision 0.70 (29 labelled); always-on rules: correction 82, bug_report 70`, then `PENDING SUBCONSCIOUS CANDIDATES: 1 — render the proposal table for the user (simplex subconscious audit --review --json, then --approve/--reject <id|all>)`. <!-- src: session_digest.py _get_subconscious_status -->
      Fail: `PENDING KEYWORD CANDIDATES` or `Autotune last run` (old code), or no section.

- [ ] **C3. (inside a Claude session) The protocol gate re-surfaces the queue once per session.**
      In a Claude session on simplex_mind `develop`, run `/clear`, then type any prompt of five
      or more words (e.g. `what tickets are open on simplex right now`).
      Pass: the terminal shows a `[protocol-gate: …]` marker line whose list includes `subconscious_audit` for that first prompt, and a second prompt's marker (if any) no longer includes it. <!-- src: protocol_gate.py check_subconscious_audit (once per session) + marker -->
      Fail: `[protocol-gate: autotune]`, or no `subconscious_audit` marker while candidate #2 is still queued.
      evidence: 
      ❯ what tickets are open on simplex right now
  ⎿  UserPromptSubmit says: [protocol-gate: subconscious_audit]

● PowerShell(py src/utils/agent_skills/tickets/ticket_list.py --status open --limit 0; py src/utils/agent_skills/tickets/ticket_list.py --status in_progress --limit 0; py sr…)
  ⎿  ID           Type         Status  Priority  Origin       UF  Project       Title
     -----------  -----------  ------  --------  -----------  --  ------------  ------------------------------------------------------------
     SIMP-D2-129  bug          open    high      agent_found      simplex_mind  Tests spawn orphaned git fsmonitor daemons - 1,406 accumulat
     … +19 lines (ctrl+o to expand)

● PowerShell(venv\Scripts\simplex.exe subconscious audit --review --json)
  ⎿  {
       "audit_date": "2026-09-27T23:24:38.647921+00:00",
       "metrics": {
     … +45 lines (ctrl+o to expand)

● There are 10 open SIMP tickets on the brain (develop branch, so no project is active). One of them is high priority.

  ┌─────────────┬────────┬─────────────┬─────────────────────────────────────────────────────────────────────────────────┐
  │     ID      │  Pri   │    Type     │                                      Title                                      │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-129 │ high   │ bug         │ Tests spawn orphaned git fsmonitor daemons (1,406 of them, 5.3 GB, on D2)       │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-064 │ medium │ improvement │ push_guard enforcement only works in Claude Code; other runtimes aren't covered │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-018 │ low    │ improvement │ Phase 2: bridge that moves harness auto-memory into memory.db                   │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-028 │ low    │ feature     │ Full bootstrap state machine (deferred)                                         │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-045 │ low    │ task        │ Backlog: legacy-DB repair migration                                             │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-065 │ low    │ improvement │ unity_cli_guard.py: hook that blocks destructive unity commands                 │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-078 │ low    │ feature     │ session_recall.py: prompt hook that points at relevant past sessions            │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-114 │ low    │ improvement │ checklist_new.py template has an invalid \( escape sequence                     │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-119 │ low    │ task        │ Unity-specific content sitting on develop/master                                │
  ├─────────────┼────────┼─────────────┼─────────────────────────────────────────────────────────────────────────────────┤
  │ SIMP-D2-122 │ low    │ improvement │ pretooluse_gate: touching a SIMP ticket from a project branch                   │
  └─────────────┴────────┴─────────────┴─────────────────────────────────────────────────────────────────────────────────┘

  Also not closed:
  - Blocked (1): SIMP-D2-060. This is about making the Hermes TUI a first-class agent runtime.
  - Waiting on your checklist marks (8): SIMP-D2-020, 113, 130, 118, 123, 126, 116 and 128. These are fixed, but each one needs you to run its checklist before it can close.

  ---

  The weekly audit also queued one keyword for the subconscious hook, and it needs your decision:

  TRIGGER PROPOSAL — 1 candidate (audit 2026-09-27)

  ┌─────┬────────┬────────────────┬──────────────────────────────┬─────────┬──────────┬───────────┬────────┬───────────────────────────────────────────┐
  │ id  │ action │     moment     │            phrase            │ support │ sessions │ precision │  rec   │                    why                    │
  ├─────┼────────┼────────────────┼──────────────────────────────┼─────────┼──────────┼───────────┼────────┼───────────────────────────────────────────┤
  │ 2   │ add    │ review_request │ check all the reviewed tests │ 3       │ 2        │ 1.0       │ reject │ checklist round, already a fixed protocol │
  └─────┴────────┴────────────────┴──────────────────────────────┴─────────┴──────────┴───────────┴────────┴───────────────────────────────────────────┘

  Run: simplex subconscious audit --reject 2
  Reply with ids to flip, or "run it".

  What this means: the audit wants that phrase to start loading the "review carefully" reasoning notes. I'd say no. When you say it, you're handing back checklists you've marked, and CLAUDE.md already has fixed steps for that. It isn't a
  request to audit code, and a phrase this specific (seen 3 times) won't help much.


---

## D. The weekly scheduled task (PowerShell)

- [ x] **D1. The autotune task is gone and the audit task is registered.**
      ```
      Get-ScheduledTask -TaskName 'SimplexMind-*' | Select-Object TaskName, State
      ```
      Pass: exactly three rows — `SimplexMind-Ingest`, `SimplexMind-MemorySweep`, `SimplexMind-SubconsciousAudit`, each `Ready`. <!-- src: setup_windows_tasks.ps1 -->
      Fail: a `SimplexMind-Autotune` row, or no `SimplexMind-SubconsciousAudit` row.

- [x ] **D2. The task already ran once from Task Scheduler and reached Claude.** (I triggered it
      at 19:24 local on 2026-09-27 after removing one label, so it had to make a real call.)
      ```
      Get-ScheduledTaskInfo -TaskName 'SimplexMind-SubconsciousAudit' | Select-Object LastRunTime, LastTaskResult; Get-Content H:\projects\simplex_mind\logs\subconscious_audit.log | Select-String 'labelled 1 new prompt'
      ```
      Pass: `LastTaskResult` is `0`, and the log shows a line beginning `[2026-09-27T23:24:38` … `labelled 1 new prompt(s) in 1 call(s), 0 left`. <!-- src: subconscious_audit.py run() journal(summary) -->
      Fail: `LastTaskResult` other than `0`, or no such log line.
      Expected — do not report: `LastRunTime` shows `9/27/2026 7:24:24 PM` (local time) while the log shows `23:24` (UTC). Same moment.

---

## E. Decide the queued trigger candidate

The first audit queued one proposal. My recommendation is **reject**: "check all the reviewed
tests" is you handing back your own checklist round, not asking for a review, so the
review-risk pieces don't fit it.

- [ x] **E1. Reject candidate #2.**
      ```
      simplex subconscious audit --reject 2
      ```
      Pass: `REJECT #2 add review_request: "check all the reviewed tests"`. <!-- src: subconscious_audit.py resolve_many -->
      Fail: `ERROR: not in pending queue: #2`.
      (If you would rather add it, run `simplex subconscious audit --approve 2` instead: Pass is
      `APPROVE #2 add review_request: "check all the reviewed tests"` followed by an `Indexed 2 pieces` line.)

- [x ] **E2. The queue is empty and the digest stopped asking.** (Before E1 this printed `1`.)
      ```
      simplex subconscious audit --review; simplex digest | grep -c "PENDING SUBCONSCIOUS"
      ```
      Pass: `No pending trigger candidates.` then `0`. <!-- src: subconscious_audit.py review(); session_digest.py _get_subconscious_status -->
      Fail: the candidate still listed, or `1`.

---

## F. Always-on rules and the test suite

- [x ] **F1. The correction / bug-report rules are in all three instruction files.**
      ```
      grep -c "Moments that change the answer" CLAUDE.md AGENTS.md AGENT_PROTOCOL.md
      ```
      Pass: `CLAUDE.md:1`, `AGENTS.md:1`, `AGENT_PROTOCOL.md:1`.
      Fail: any `:0`.

- [x ] **F2. The full suite is green.**
      ```
      pytest 2>&1 | tail -1
      ```
      Pass: `465 passed in ` followed by a time. <!-- src: 465 collected on develop at 7cd189f -->
      Fail: any `failed` or `error` count. Do not add `-q` (pyproject already carries it; a second one hides this line).

---

## G. Optional — a real weekly run on demand (spends up to 5 model calls)

Only new prompts cost anything: everything before 2026-09-27 19:24 is already labelled. Skip
this section if you'd rather wait for Sunday 04:00.

- [x ] **G1. Trigger the scheduled task and see it write a fresh journal line.**
      ```
      $before = (Get-Content H:\projects\simplex_mind\logs\subconscious_audit.log).Count; Start-ScheduledTask -TaskName 'SimplexMind-SubconsciousAudit'; Start-Sleep -Seconds 90; Get-Content H:\projects\simplex_mind\logs\subconscious_audit.log | Select-Object -Skip $before
      ```
      Pass: at least one new line, dated now, containing `labelled` and `call(s)` — e.g. `labelled 12 new prompt(s) in 1 call(s), 0 left; …`. <!-- src: subconscious_audit.py run() journal(summary) -->
      Fail: no new line after 90 seconds (re-run the last `Get-Content …` once more before reporting), or a line starting `ERROR` — paste it.
      evidence:
      [2026-09-27T23:07:40.984484+00:00] QUEUE #1 remove review_request: "review" support=4 sessions=3 precision=0.25
[2026-09-27T23:07:40.985486+00:00] labelled 40 new prompt(s) in 1 call(s), 651 left; 1 queued, 1 pending; correction recall 0.00 precision - (2 labelled); bug_report recall 0.00 precision - (6 labelled); review_request recall 0.25 precision 0.25 (4 labelled)
[2026-09-27T23:08:12.600700+00:00] labelled 40 new prompt(s) in 1 call(s), 651 left; 0 queued, 0 pending; correction recall 0.00 precision - (2 labelled); bug_report recall 0.00 precision - (7 labelled); review_request recall 1.00 precision 0.50 (2 labelled)
[2026-09-27T23:11:35.501171+00:00] QUEUE #1 remove review_request: "review" support=47 sessions=34 precision=0.34
[2026-09-27T23:11:35.501697+00:00] QUEUE #2 add review_request: "check all the reviewed tests" support=3 sessions=2 precision=1.0
[2026-09-27T23:11:35.501697+00:00] QUEUE #3 remove correction: "incorrect" support=3 sessions=2 precision=0.33
[2026-09-27T23:11:35.505232+00:00] labelled 651 new prompt(s) in 17 call(s), 0 left; 3 queued, 3 pending; correction recall 0.16 precision 0.87 (82 labelled); bug_report recall 0.16 precision 0.79 (70 labelled); review_request recall 0.59 precision 0.31 (29 labelled)
[2026-09-27T23:20:19.569611+00:00] STALE #1 remove review_request: "review" — library moved on
[2026-09-27T23:20:19.570602+00:00] STALE #3 remove correction: "incorrect" — library moved on
[2026-09-27T23:24:38.651926+00:00] labelled 1 new prompt(s) in 1 call(s), 0 left; 0 queued, 1 pending; review_request recall 0.55 precision 0.70 (29 labelled); always-on rules: correction 82, bug_report 70
[2026-09-27T23:58:17.039473+00:00] REJECT #2 add review_request: "check all the reviewed tests"
[2026-09-28T00:09:09.049964+00:00] labelled 1 new prompt(s) in 1 call(s), 0 left; 0 queued, 0 pending; review_request recall 0.55 precision 0.70 (29 labelled); always-on rules: correction 82, bug_report 70
---

## Known limits

- **Whether the always-on rules change how I answer is not checkable here.** That is what the
  keep-or-retire review is for: the digest shows `SUBCONSCIOUS REVIEW DUE` on 2026-10-11.
- **Labels come from a model and carry noise** (see B2). The recall/precision numbers are
  indicative, not exact.
- **`animal-town` still runs the old library** (with the notification-skip fix only) until this
  work goes develop → master → animal-town. While simplex_mind has `animal-town` checked out,
  the Sunday task finds no `subconscious_audit.py` on disk and does not run — no digest line
  will say so on that branch.
- Nothing here exercises Linux/macOS cron; only the Windows scheduled task is covered.
      notes: we need to make this compatible for linux and macos
## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv `python` on PATH for this terminal window |
| `simplex subconscious index` | Rebuilds the piece index from top-level `subconscious/*.md` + your overlay |
| `py src/utils/agent_skills/subconscious/subconscious_recall.py` | The hook itself; reads one JSON prompt on stdin, the way Claude Code runs it |
| `simplex subconscious audit --dry-run` | Counts prompts and model calls needed; **no spend**, writes nothing |
| `simplex subconscious audit --report --limit N` | Recall/precision per moment + N example misses and false fires |
| `simplex subconscious audit --review [--json]` | Lists queued trigger candidates |
| `simplex subconscious audit --approve/--reject <id\|all>` | Resolves candidates; approve writes your local overlay and rebuilds the index |
| `simplex subconscious audit` | A real run — **spends up to 5 `claude -p` calls** on unlabelled prompts |
| `simplex subconscious audit --review-done` | Clears the keep-or-retire review flag once you've decided |
| `simplex doctor` / `simplex digest` | Health checks / the session-start digest |
| `Get-ScheduledTask`, `Get-ScheduledTaskInfo`, `Start-ScheduledTask` | PowerShell: inspect or trigger the weekly task (Start **spends**, as above) |
| `pytest` | Full test suite (fake model; no spend) |

Nothing here writes anything unless a step says so: A1–A3 add log rows to `hooks.db`, E1
changes the audit queue, G1 labels new prompts.
