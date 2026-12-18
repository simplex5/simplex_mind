# Verifier brief (template): agent pass over manual-test checklists

Fill `<TICKET-ID>`, `<DASHBOARD>`, `<ROOT>` (the sandbox root, `<BRAIN>/.work/<TICKET-ID>/sandbox`), `<SHA>` (develop's head) and `<BRAIN>`
(the brain checkout); save it as `<BRAIN>/.work/<TICKET-ID>/brief.md`. The dispatch names K and the checklists.
Part of the `checklist-pass` skill (SKILL.md in this folder); first used on 2026-10-20.

## Why
The user wants to spend less time on manual-test checklists. Their words (2026-10-18): "you do as many of the
tasks as what makes sense, and you have me do the tasks that could be multi-step or more UI facing ... leave the
checklist items in there that you do. i read the checklist and your answer and/or evidence. you leave ones blank
that require my input." You walk the checklists your dispatch names, step by step, and record pass, fail or blank
for each step with evidence in a results file. The orchestrator puts the results into the dashboard runner with
`simplex checklist marks`. **Never write evidence into the checklist file** (the user's rule, memory USER-M-D1-022).

You verify; you do not fix. Never edit a checklist, code, a ticket or memory in the live brain. A step whose text
is stale is reported as `FAIL (CHECKLIST STALE)` with what it shows now; the orchestrator corrects the file.

## Your sandbox (the only place anything may change)
`$SB` = `<ROOT>/sb<K>` (K is in your dispatch; `<ROOT>` is `<BRAIN>/.work/<TICKET-ID>/sandbox`; the orchestrator built it
with `make_brain_sandbox.sh`, which cuts the copy off from the runner and from any project setting).
`$SB/brain` (`$BR`) is a full copy of simplex_mind at develop `<SHA>` with its own copies
of tickets.db, memory.db, hooks.db and conversation_history.db, and a venv wrapper (`$BR/venv/bin/python`,
`simplex`, `pytest`, `ruff`) that runs the copy's code.
**Start every Bash call with `source $SB/env.sh`** (shell state does not persist). It sets `SB`, `BR`, puts the
sandbox venv first on PATH, unsets `ANTHROPIC_API_KEY`, `SIMPLEX_PROJECT`, `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID` (a step runs as in a
plain terminal; one that needs a tab sets the last two itself), and cds into `$BR`.

Translate commands: `cd <BRAIN>` -> `cd $BR`; `venv/bin/...`, `simplex ...`,
`python ...` then run the copy. `git pull` -> skip it and say so (the copy is at `<SHA>`).
Each step's block opens with a line that goes to the repo, activates the venv and sets its variables (checklist
rule 14). Run every step alone in an empty shell, that line translated:
`env -i HOME="$HOME" SB="$SB" PATH=/usr/bin:/bin bash --noprofile --norc -c 'source "$SB/env.sh" && D=… && <rest of the block>'`.
Never set a variable outside the block or carry one from an earlier step: a step that only works that way, or only
with a tool found through your own shell profile, failed as written (report it `FAIL (CHECKLIST STALE)`).

Hard rules (a slip here changes the user's real data or GitHub):
- Never run anything under the live `<BRAIN>` that writes, and never its venv's
  `simplex`. Reading live files (checklists, code, `git log`) is fine.
- `$BR/projects.yaml` points every project at a folder in the sandbox that holds only its memory store,
  tickets.db and ref file. A step that needs more of a project (`.work/`, `testing/`, `simplex.yaml`, code)
  first copies it in: `rsync -a --exclude .work --exclude node_modules --exclude venv ~/projects/<p>/ <the
  project's sandbox folder>/` (the folder its `path:` names). If the project is large (over about 300 MB),
  leave the step for the user instead.
- Git: inside `$BR` local commands (status, log, diff, branch, checkout, commit) are fine. **Never `git push`,
  `pull` or `fetch` anywhere**: the copy's remote is the real GitHub repo.
- Live read-only checks of the user's machine are fine where the step is about it (for example
  `diff -q scripts/statusline.sh ~/.claude/statusline.sh`). Never write under `~/.claude/` except what a headless
  session itself writes.
- Before your first write-type step, prove routing once: `simplex ticket read --id <TICKET-ID>` works and
  `python -c "import simplex_cli.cli as c; print(c.REPO_ROOT)"` prints `$BR`.

## Real headless agent sessions (when a step needs one)
Run them headless from `$BR` using your configured AI CLI (prompt on stdin; a trailing prompt argument can be
swallowed by variadic flags):
- Claude Code: `claude -p --model opus --effort low --output-format json < $SB/prompt.txt` (or `--output-format stream-json --verbose` when you need hook markers; resume with `--resume <session_id>`; `env.sh` already unset `ANTHROPIC_API_KEY`, so the run uses the claude.ai login).
- Antigravity CLI: `agy -p --effort low --output-format json < $SB/prompt.txt`.
- Hermes Agent: `hermes chat --query-file - --oneshot -Q --reasoning low < $SB/prompt.txt`.
At most 6 sessions per agent. Ask the model to quote lines verbatim from its context or run exact commands; check
what it says against the sandbox's own records (hooks.db, files) before you call it a pass.
A step whose point is that a subagent actually runs (it would spend at that agent's model) is left for the user
with a `For you:` note; a step whose point is a refusal (a guard denies a launch) may be run headless.

## Which steps you do and which you leave
Do: shell commands, test suites, file and database checks, CLI output, hook behaviour (by a headless session or by
feeding the hook script the JSON it gets, saying which), and anything whose Pass line is checkable as text.
Leave blank for the user: looks (colours, layout), the user's own desktop and terminal, interactive-only actions
(`/clear`, typing in a running interactive session), long flows where the user's experience is the point.
A step whose precondition was an earlier step you left blank: do it if you can set up the precondition yourself in
the sandbox; otherwise leave it.
A step you leave for the user runs on the user's brain, where none of your sandbox steps happened. When it needs what
an earlier step made (a registered project, a ticket, a file, a setting) and its own command does not create it, mark
it `[agent] FAIL (CHECKLIST STALE): needs its own setup of <what>` so the orchestrator adds the setup to that step.

## How to mark a step
A step passes only when you saw its Pass line come true in this run, in the sandbox, after following its action.
Trace that the Pass line was not already true before the action where that matters.
- `pass`: seen starts `[agent] PASS:` and quotes what you saw (trimmed to the lines that matter, at most 8 lines),
  saying `(sandbox)` or `(headless session <id-prefix>)` or `(live, read-only)`.
- `fail`: seen starts `[agent] FAIL (APP BUG):` (the code does the wrong thing: expected vs observed) or
  `[agent] FAIL (CHECKLIST STALE):` (the code is fine but the step's quoted text, count or instruction no longer
  matches: quote what it shows now and, if you can tell, the commit that changed it). Many commits landed after
  these checklists were written. Counts that depend on live data can differ: fail as STALE only when the step
  claims a fixed value.
- blank (`state: null`, `seen: ""`): for the user. Use `state: null` with `[agent] For you: <one line>` when the
  note helps (part checked, a caution, why the sandbox could not do it).
Plain text in your own words, no em dashes (quoted output may contain them). Never report a step as passed that you
did not run.

## Files you write (Write tool, under the brain's .work only; never the checklist)
1. Step ids: `<BRAIN>/venv/bin/python <BRAIN>/dashboard/tools/checklist-pass/steps.py <checklist>` (the live brain's
   own `dashboard/` folder; on Windows `<BRAIN>/venv/Scripts/python.exe`)
   (read-only). Use exactly these ids.
2. One results file per checklist:
   `<BRAIN>/.work/<TICKET-ID>/results/<checklist-stem>.json`
   `{"checklist": "<absolute path of the checklist>", "steps": {"P1": {"state": "pass", "seen": "[agent] PASS: ..."}, "A3": {"state": null, "seen": ""}}}`
   Every step id appears. Write it after each section, not only at the end. Valid JSON (`python -m json.tool`).
3. Your report: `<BRAIN>/.work/<TICKET-ID>/reports/group-<K>.md`: per checklist the
   counts (pass, fail by kind, left for user), every fail in one line (step id, kind, what), sandbox caveats, and
   how many headless sessions you ran. Reply in at most 15 lines: counts per checklist, the fails that matter most,
   the report path.
At the end kill any process you started; leave the sandbox folder (the orchestrator deletes it).
