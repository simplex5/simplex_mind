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

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `7cd189f` or later.

---

## A. The recall hook (fed exactly the way Claude Code feeds it)

Each step uses its own fresh session id (`chk-…-<seconds>`), so the per-piece cooldown from
one step never leaks into the next. The hook prints nothing when it does not fire, so every
step also reads the hook's own log row from `database/hooks.db` for that session id — a missing
row fails loudly with `TypeError`.

- [ ] **A0. Rebuild the index from the two live pieces.**
      ```
      simplex subconscious index
      ```
      Pass: `Indexed 2 pieces from H:\projects\simplex_mind\subconscious` then a `-> …subconscious_index.json (23 KB)` line. <!-- src: subconscious_index.py build_index -->
      Fail: `Indexed 10 pieces` or `Indexed 5 pieces` (archived pieces still being read), or a traceback.

- [ ] **A1. A review request fires both review pieces, and the log names the keywords that matched.**
      ```
      SID=chk-a1-$(date +%s); echo "{\"prompt\": \"can you review the digest wording for me please\", \"session_id\": \"$SID\"}" | py src/utils/agent_skills/subconscious/subconscious_recall.py | cut -c1-73; echo; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: two lines — `{"systemMessage": "[subconscious: risk-triage, attack-your-conclusion]",` and `fired risk-triage[can you review|you review],attack-your-conclusion[can you review|you review]`. <!-- src: subconscious_recall.py main() systemMessage + _done("fired", …) reason -->
      Fail: an empty first line, or a second line other than `fired …`, or `TypeError: … NoneType` (the hook never logged — it did not run).

- [ ] **A2. Words that only *contain* a trigger no longer fire ("different" is not "diff", "reviewer" is not "review").**
      ```
      SID=chk-a2-$(date +%s); echo "{\"prompt\": \"we are working on a different branch and the reviewer agent checklist is done\", \"session_id\": \"$SID\"}" | py src/utils/agent_skills/subconscious/subconscious_recall.py; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: exactly one line, `skipped no-match`. <!-- src: subconscious_recall.py main() _done("skipped", "no-match"); matched_keywords whole-word -->
      Fail: a `{"systemMessage": …` line (a piece fired), or `TypeError: … NoneType`.

- [ ] **A3. A background agent's report is skipped even when it contains a trigger phrase.**
      ```
      SID=chk-a3-$(date +%s); printf '{"prompt": "<task-notification><task-id>abc123</task-id><summary>Agent finished</summary><result>can you review the audit</result></task-notification>", "session_id": "%s"}' "$SID" | py src/utils/agent_skills/subconscious/subconscious_recall.py; python -c "import sqlite3,sys; c=sqlite3.connect('database/hooks.db'); print(*c.execute('select outcome, reason from hook_events where hook=? and session_id=?', ('subconscious_recall', sys.argv[1])).fetchone())" "$SID"
      ```
      Pass: exactly one line, `skipped task-notification`. <!-- src: subconscious_recall.py main() is_task_notification branch -->
      Fail: a `{"systemMessage": …` line, or `skipped no-match` (the notification was treated as your words).

---

## B. The miss audit (read-only — no model call)

- [ ] **B1. Dry run: counts and the current score, with no spend.**
      ```
      simplex subconscious audit --dry-run
      ```
      Pass: four lines — `eligible prompts: 691; labelled: 691; unlabelled: 0` (numbers may be higher if you have typed new prompts since; `unlabelled` is then above 0), `model calls needed: 0 (batches of 40); this run would make 0 (cap 5)`, `current triggers vs existing labels: review_request recall 0.55 precision 0.70 (29 labelled); always-on rules: correction 82, bug_report 70`, `DRY RUN — no model call, nothing written.` <!-- src: subconscious_audit.py run(dry_run=True), _metrics_line -->
      Fail: a traceback, or no `always-on rules:` part.

- [ ] **B2. The report shows corrections and bug reports as always-on rules, and scores the review triggers.**
      ```
      simplex subconscious audit --report --limit 2
      ```
      Pass: the table contains `| correction | 82 | always-on rule, no piece | - | - | - | - |`, `| bug_report | 70 | always-on rule, no piece | - | - | - | - |` and `| review_request | 29 | 16 | 0.55 | 23 | 16 | 0.7 |`, followed by `MISSES (a moment with pieces happened, none of them fired): 13` and `FALSE FIRES (a piece fired for a different moment): 7` with two example lines each, and `keep-or-retire review due: 2026-10-11`. <!-- src: subconscious_audit.py report() -->
      Fail: a `bug_report` row with numbers instead of `always-on rule`, or a traceback.
      Expected — do not report: some example lines look mislabelled (e.g. your own "i'd like you to review things one by one" labelled `none`). The labels come from a model and carry some noise; see Known limits.

---

## C. Where the audit reminds you (while one candidate is queued)

These steps need the queued candidate `#2` that section E resolves — run C before E.

- [ ] **C1. Doctor reports the audit instead of autotune.**
      ```
      simplex doctor | grep -E "subconscious|autotune|RESULT"
      ```
      Pass: `[ OK ] subconscious: index built and fresh`, `[ OK ] subconscious audit: last run 2026-09-27, 691 prompts labelled, 1 trigger candidates pending review`, then a `RESULT: HEALTHY` line — and no line containing `autotune`. <!-- src: doctor.py check_subconscious, check_subconscious_audit -->
      Fail: any `autotune` line, `[FAIL] subconscious audit`, or `[WARN] subconscious: index stale`.

- [ ] **C2. The session digest carries the audit lines.**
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

---

## D. The weekly scheduled task (PowerShell)

- [ ] **D1. The autotune task is gone and the audit task is registered.**
      ```
      Get-ScheduledTask -TaskName 'SimplexMind-*' | Select-Object TaskName, State
      ```
      Pass: exactly three rows — `SimplexMind-Ingest`, `SimplexMind-MemorySweep`, `SimplexMind-SubconsciousAudit`, each `Ready`. <!-- src: setup_windows_tasks.ps1 -->
      Fail: a `SimplexMind-Autotune` row, or no `SimplexMind-SubconsciousAudit` row.

- [ ] **D2. The task already ran once from Task Scheduler and reached Claude.** (I triggered it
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

- [ ] **E1. Reject candidate #2.**
      ```
      simplex subconscious audit --reject 2
      ```
      Pass: `REJECT #2 add review_request: "check all the reviewed tests"`. <!-- src: subconscious_audit.py resolve_many -->
      Fail: `ERROR: not in pending queue: #2`.
      (If you would rather add it, run `simplex subconscious audit --approve 2` instead: Pass is
      `APPROVE #2 add review_request: "check all the reviewed tests"` followed by an `Indexed 2 pieces` line.)

- [ ] **E2. The queue is empty and the digest stopped asking.** (Before E1 this printed `1`.)
      ```
      simplex subconscious audit --review; simplex digest | grep -c "PENDING SUBCONSCIOUS"
      ```
      Pass: `No pending trigger candidates.` then `0`. <!-- src: subconscious_audit.py review(); session_digest.py _get_subconscious_status -->
      Fail: the candidate still listed, or `1`.

---

## F. Always-on rules and the test suite

- [ ] **F1. The correction / bug-report rules are in all three instruction files.**
      ```
      grep -c "Moments that change the answer" CLAUDE.md AGENTS.md AGENT_PROTOCOL.md
      ```
      Pass: `CLAUDE.md:1`, `AGENTS.md:1`, `AGENT_PROTOCOL.md:1`.
      Fail: any `:0`.

- [ ] **F2. The full suite is green.**
      ```
      pytest 2>&1 | tail -1
      ```
      Pass: `465 passed in ` followed by a time. <!-- src: 465 collected on develop at 7cd189f -->
      Fail: any `failed` or `error` count. Do not add `-q` (pyproject already carries it; a second one hides this line).

---

## G. Optional — a real weekly run on demand (spends up to 5 model calls)

Only new prompts cost anything: everything before 2026-09-27 19:24 is already labelled. Skip
this section if you'd rather wait for Sunday 04:00.

- [ ] **G1. Trigger the scheduled task and see it write a fresh journal line.**
      ```
      $before = (Get-Content H:\projects\simplex_mind\logs\subconscious_audit.log).Count; Start-ScheduledTask -TaskName 'SimplexMind-SubconsciousAudit'; Start-Sleep -Seconds 90; Get-Content H:\projects\simplex_mind\logs\subconscious_audit.log | Select-Object -Skip $before
      ```
      Pass: at least one new line, dated now, containing `labelled` and `call(s)` — e.g. `labelled 12 new prompt(s) in 1 call(s), 0 left; …`. <!-- src: subconscious_audit.py run() journal(summary) -->
      Fail: no new line after 90 seconds (re-run the last `Get-Content …` once more before reporting), or a line starting `ERROR` — paste it.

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
