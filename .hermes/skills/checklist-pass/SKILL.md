---
name: checklist-pass
description: The agent pass over a manual-test checklist - run every step an agent sensibly can in a sandbox copy, record pass/fail/for-you with evidence, correct stale step text, and put the results into the dashboard checklist runner with simplex checklist marks. Evidence never goes inside the checklist file. Load it right after writing a checklist, or when the user asks for checklists to be run.
---

> **Hermes (develop-hermesTUI):** this is develop's procedure, run with Hermes's tools: a
> `verifier` is `delegate_task` with `tasks: [{"goal": "<TICKET-ID> ...", "agent": "verifier"}]` (`agent` inside the task; a top-level one is refused), and a "real session" is a headless
> Hermes run (below). The sandbox script and the verifier brief are in this folder.

# Checklist pass

After a checklist is written (or when the user asks to run pending ones), the agent walks it before the user does.
The user then reads the agent's marks in the dashboard's checklist runner and does only the steps left for them.

## The user's rules (memory.db; quote, do not reinterpret)

- **USER-M-D1-022 (2026-10-18 and 2026-10-20):** "you do as many of the tasks as what makes sense, and you have me do the tasks that could be multi-step
  or more UI facing ... i read the checklist and your answer and/or evidence. you leave ones blank that require my
  input."
- **USER-M-D1-022, continued:** the evidence lives **only in the runner**, as marks. "strip the agent lines from the files
  it should only be in the checklists made"; "you didnt mark it pass in the actual ui". Never write `[agent] ...`
  text into a checklist `.md`. The commit guard refuses such a line, and `simplex checklist audit` and the session
  digest flag it.
- **USER-M-D1-019:** a step that fails only because its text is out of date is corrected before the user sees it. No re-test
  round is asked of them.
- Plain text in your own words, no em dashes.

## 1. Sandbox (never live data)

Every step that writes (tickets, memory, settings, commits, project files) runs in a copy.
`.hermes/skills/checklist-pass/make_brain_sandbox.sh <K> <brain>/.work/<TICKET-ID>/sandbox` makes `sb<K>/brain`
there: a copy of the brain, its databases copied with SQLite's backup API, a venv wrapper that runs the copy's code,
and `env.sh`. The ticket's own `.work/` folder is private and git-ignored, so no other agent's cleanup wipes it; the
script refuses any other root inside the live brain.
- Source `env.sh` at the start of every Bash call: it puts the wrapper first on PATH, unsets `ANTHROPIC_API_KEY`,
  `SIMPLEX_PROJECT`, `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID` (a step runs as in a plain terminal; one that
  needs a tab sets the last two itself), and cds into the copy.
- The copy is cut off from live data: no `active_project` in its config, the runner port closed, and its
  `dashboard/` (the runner) copied without `data/` (no live token or marks), so `simplex checklist marks` inside a
  sandbox writes only into the copy. Marks are sent from the live brain, after the pass, in section 5.
- The script repoints every project `path:` in the copy's `projects.yaml` into the sandbox and copies each
  project's memory store, tickets.db and ref file there (SIMP-D1-180), so no step reaches a live store. A step
  that needs more of a project (its `simplex.yaml`, `simplex-systems.md`, `testing/`, code) copies that in
  first; the script still warns when the brain sits on a project's branch.
- Never `git push`, `pull` or `fetch` in a copy: its remote is the real GitHub repo.
- Delete the sandboxes when done (`rm -rf <brain>/.work/<TICKET-ID>/sandbox`).
- Dashboard checklists use `dashboard/tools/checklist-pass/make_sandbox.sh` (it adds a dashboard server on its own
  port; macOS and Linux).

## 2. Run the steps

- **Several checklists:** split them over `verifier` agents, one sandbox each, with
  `verifier-brief.md` (this folder) filled in. **One small checklist:** run it yourself.
- **Do:** shell commands, tests, file and database checks, CLI output, hook behaviour, and UI steps whose Pass line
  is readable from the page (headless Chrome).
- **Leave for the user:** looks, physical feel, the user's own desktop or terminal, interactive-only actions such
  as `/clear`, and real subagent launches that would spend at that agent's model.
- **A step for another OS is stale text (checklist-authoring rule 15, user decision 2026-10-29).** A checklist holds
  steps only for the OS it was authored on. Move such a step to Known limits as `Not tested on <OS>: <what it would
  check>` (section 4), never leave it as a box for the user. (SIMP-L3-010 B1: a Windows step in a Linux checklist,
  run on Linux.)
- **A step left for the user sets up its own state (SIMP-D1-139 F6, user decision 2026-10-21).** Everything the pass
  ran happened in the sandbox, not on the user's brain. When a step left for the user needs what an earlier step made
  (a registered project, a ticket, a file, a setting), that step's own command creates it on the live brain first,
  and the cleanup step after it says to run it even when it already shows the agent's mark. Correct the step as in
  section 4 before sending marks. (Checklist 08 of 2026-10-21: B1's `simplex project add` ran only in the sandbox,
  so the user's C1 `simplex project use` said unknown project.)
- **Each step in its own empty shell (checklist-authoring rule 14, user decision 2026-10-23).** Run every step's
  block in a separate `env -i HOME="$HOME" SB="$SB" PATH=/usr/bin:/bin bash --noprofile --norc -c '…'`, with the block's first
  line translated for the sandbox (`cd <brain> && source venv/bin/activate` becomes `source $SB/env.sh`; the
  variables it sets stay as written). Never set a variable outside the block, never run several steps in one shell,
  and never run a first line as written: it goes to the live brain. A step that fails only because it leaned on an
  earlier shell, or on a tool found through your own shell profile, has stale text (section 4). (Checklist 01 of
  2026-10-23: the pass ran every step in one shell with `D` already set, so steps passed that died in the user's
  new terminal.)
- **Steps that need a real agent session:** run Hermes headless from the copy: write the prompt to a file, then
  `hermes chat --query-file <file> --oneshot --accept-hooks --in <copy>` (add `--reasoning low`). Check what the
  session says against the copy's own records.
- **A pass** only when its Pass line came true in this run, after the step's action.

## 3. Record results (a file, never the checklist)

One results file per checklist, in the scratch folder of the ticket doing the pass. Step ids come from the
dashboard's parser, in the live brain's own `dashboard/` folder (SIMP-D2-241):
`venv/bin/python dashboard/tools/checklist-pass/steps.py <checklist>` (Windows: `venv/Scripts/python.exe`). A missing
`dashboard/` means a checkout from before the dashboard moved in: see "When the runner is not available" in section 5.

```json
{"checklist": "<absolute path of the *-manual-tests.md>",
 "steps": {"A1": {"state": "pass", "seen": "[agent] PASS: <what was seen>"},
           "C2": {"state": null, "seen": "[agent] For you: <why, or what was checked>"},
           "C3": {"state": null, "seen": ""}}}
```

- `seen` starts with one of:
  - `[agent] PASS:`, quoting what was seen;
  - `[agent] FAIL (APP BUG):`;
  - `[agent] FAIL (CHECKLIST STALE):`;
  - `[agent] For you:`.
- An empty `seen` with state `null` leaves the step blank.

## 4. Stale text: fix the file, not the evidence

When the code is right but a step's quoted text, count, path or command is out of date:
- correct that step's text in the checklist;
- re-stamp `Verified against`;
- re-check the corrected step;
- record a fixed finding on the step's ticket;
- mark it `[agent] PASS (after the step's stale text was corrected): …` in the results file.
- a corrected step meets the authoring rules like a new one (rule 6): load the `checklist-authoring` skill before the first correction of a pass.

Corrections are the only edits the pass makes to a checklist.

## 5. Put the results into the runner (the pass is not done before this)

```
simplex checklist marks <results.json>            # --dry-run first if unsure
```

- It sends the marks to the live runner with merge, and never over a mark the user made.
- It refuses a checklist file that still holds `[agent]` text.
- It ends `OK <name> (<project>): sent … the runner holds M of S steps marked` (and `and N note(s)` when
  the runner holds notes without a state: this pass's "For you" notes, older ones or the user's). M counts pass
  and fail marks only, as the page does.
- Then check the page itself: headless Chrome on `http://127.0.0.1:4317/checklists/<project>/<date>/<name>`
  (open `/#token=<data/token>` first). Confirm it shows `M OF S MARKED` with the same M.
- Send the marks once the checklist text is final. Editing a step's text afterwards changes its fingerprint, and
  the runner drops that step's mark: send again a results file holding **only the edited steps**. Never re-send a
  whole pass on a checklist the user has started marking: a re-sent agent mark replaces the state the user gave
  that step.

**When the runner is not available** (the user's rule stands: evidence never goes into the checklist, a new file
or the chat instead):
- *Server not answering:* the command writes the marks file directly and says so. Do not start the dashboard
  yourself (`simplex-dashboard` stays in the foreground and opens the user's browser): tell the user the marks are
  saved and ask them to start it with `simplex-dashboard`; check the page once they have.
- *No `dashboard/` folder in the checkout:* stop. Keep the results files in the ticket's
  `.work/` folder, tell the user the pass is ready but the runner is not set up on this machine, and leave the
  checklist parked. Do not hand the user a checklist with evidence pasted anywhere else.

## 6. Hand it to the user

Tell the user, per checklist:
- pass / fail / for-you counts;
- what each "for you" step needs;
- which stale texts were corrected.

The checklist path stays parked on its ticket at `pending_user_verification`. The user's review round is
CLAUDE.md's (record their notes as findings, `simplex checklist complete`, close with their quoted marks).
