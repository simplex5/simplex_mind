# Hand-over: how manual-test checklists are run (agent pass + the user's review)

Superseded since the dashboard moved into simplex_mind (SIMP-D2-241): passes use the brain's checklist-pass skill;
the checklists are in the brain's `testing/`. Kept as a record.

Written 2026-10-19 on D1 for any other session or computer. It describes how the sessions of
2026-10-18 and 2026-10-19 ran simplex_dashboard's checklists, so the next session works the same
way.

**Updated 2026-10-20: the procedure now lives in the brain.** SIMP-D1-110 built it in for every
session and every project. The brain's `checklist-pass` skill (`simplex_mind/.claude/skills/checklist-pass/`)
is the procedure; CLAUDE.md and AGENTS.md rule 4 require it; `simplex checklist marks <results.json>`
puts a pass's results into the runner for any project's checklist. Follow the skill. This file
stays as the dashboard-specific detail the skill points to: the dashboard sandbox
(`tools/checklist-pass/make_sandbox.sh`, which adds a dashboard copy and a server), what an agent
can check on the dashboard's pages, and the known problems below.

## The user's rules (memory.db; quote them, do not reinterpret)

- **#471 (replaces #438), the workflow.** After a checklist is made, the agent performs the steps
  it sensibly can and marks them pass or fail with its evidence; the user does the multi-step and
  UI-facing steps. Steps needing the user are left blank. The evidence lives **only in the
  runner's marks**, never as `[agent]` text in the checklist `.md`: the brain's commit guard
  refuses such a line, and `simplex checklist audit` and the session digest flag one.
  User: "you do as many of the tasks as what makes sense, and you have me do the tasks that could be
  multi-step or more UI facing"; "you didnt mark it pass in the actual ui"; "strip the agent lines
  from the files it hsould only be in teh checklists made."
- **#446, no re-test rounds for stale text.** When a step fails only because its text is out of
  date (the app is right), the user does not want a separate re-test round. "i don't care about
  retesting but just archive i guess."
- **#447 / R-D51, failures go to the step's ticket.** A problem found while running a checklist is a
  finding on the ticket that step refers to, never a new ticket. In the runner this is now
  **Add finding with screenshot** (DASH-D1-009 F29).
- **#378** the user starts things with one plain command; **#449** the user works on simplex_mind
  `develop` only (master is a backup).
- Write plain text, no em dashes.

## 1. The agent pass (before the user sees a checklist)

1. **Never on live data.** Every step that writes (tickets, memory, notes, captures, profiles,
   Board drags, deletes) runs in a sandbox. Build one per agent:
   `tools/checklist-pass/make_sandbox.sh <K>` makes `$SBROOT/sb<K>/` with a copy of simplex_mind
   (its databases copied with SQLite's backup API), a copy of the dashboard with its own `data/`,
   its own watched screenshot folder, and `env.sh`. **Source `env.sh` in every Bash call** (shell
   state does not persist): it points `SIMPLEX_MIND_ROOT` and `PYTHONPATH` at the copy and puts
   sandbox `python`, `simplex` and `simplex-dashboard` first on PATH. The sandbox server runs on
   port 4400+K with `XDG_DATA_HOME` set inside the sandbox.
   Proven on 2026-10-18: a ticket created in a sandbox never reached the live database.
2. **Split the checklists across agents** (`playtest-verifier` worked; 7 in parallel, one sandbox
   each), with the brief `tools/checklist-pass/verifier-brief-template.md` filled in. Steps that
   only read (opening pages, filter clicks that change only the address) can be checked on the
   user's live dashboard; anything that writes cannot.
3. **What an agent does vs leaves.** Does: shell commands, tests, files and databases, API calls
   (`curl -H "X-SM-Token: $TOK"`), and UI steps whose Pass line is checkable from the page (text,
   counts, URL keys, enabled/disabled, a toast, a ticket's status) with Playwright and headless
   Chrome (Chrome for Testing for the capture extension). Leaves blank: looks (colour, theme,
   alignment), physical feel (drag, hover, scrollbars, which headless Chrome hides), the user's
   desktop (PrtSc, xdg-open, microphone, window snapping, their own Chrome), and restarting their
   own `simplex-dashboard` (every checklist's P2).
4. **How a step is marked.** A result file per checklist, step ids from
   `tools/checklist-pass/steps.py <checklist>`. Evidence text starts with one of
   `[agent] PASS:` (quote what was seen), `[agent] FAIL (APP BUG):`, `[agent] FAIL (CHECKLIST
   STALE):` (app right, text wrong: quote what it shows now), or `[agent] For you:` (a note on a
   step left to the user). A pass only when the Pass line came true in this run.
5. **Stale text is fixed before the user sees it.** Lesson of 2026-10-19: all 8 fails across the 18
   checklists of the first pass were stale text, none an app bug; sending them back cost the user a re-test round
   they then waived (#446). Correct the step's text (re-stamp `Verified against`), re-check it,
   and record the stale finding on its ticket as fixed.
6. **Put the results where the user reads them:** `simplex checklist marks <results.json>` (from
   simplex_mind) writes them into the runner's marks (`data/marks/`) with each step's fingerprint,
   through the live server's `PUT .../marks` with `merge` when it answers (else the file directly).
   It never touches a step the user already marked, refuses a checklist file that holds `[agent]`
   text, and ends with the count the page shows. The results file is the only place the evidence
   is written; the checklist file gets only stale-text corrections. The older
   `tools/checklist-pass/apply_marks.py` still works for this repo's own checklists.
7. **Check the user's server is current.** On 2026-10-19 the user's server had been running since
   before most of the fixes under test while their P2 "restart" was ticked
   (`ps -o lstart= -p $(pgrep -f "python -m server")` against the newest merge time).

## 2. The user's review round (they send `reviewed: <path>`)

In this order, per checklist:
1. Read their marks and any text they wrote (a box left unticked, a note in the runner that is not `[agent]`).
   Their note is a finding on the ticket the step belongs to (`ticket_update --finding ... --found-by
   user`), or a new ticket only if it is an entirely new bug.
2. Find the checklist's tickets: those whose `checklist` field names the file
   (`SELECT id,status,origin FROM tickets WHERE checklist LIKE '%<name>%'`, read-only) plus the ids
   in its title; map sections to tickets from the headings.
3. Before closing, check for Log issue/Add finding results from the round (a finding on the step's
   ticket; older runs made `B7 failed: ...` tickets with how_discovered "reported by the user in
   the dashboard").
4. End every open finding on a ticket (fixed / accepted_limit with the user-facing note /
   promoted); the closure guard refuses otherwise.
5. `simplex checklist complete <checklist> --result "<one line>" --tickets <IDs>` (moves the pair to
   `completed/`, adds the summary line), then close each ticket whose steps were all ticked with
   `--status done --checklist <completed path> --user-confirmed "reviewed: <their path> -- <N> boxes [x]"`.
   A ticket whose step stayed open waits; a ticket on a waiver quotes the waiver.
6. Commit `testing/` in the dashboard repo and push develop (the repo is private on GitHub,
   simplex5/simplex_dashboard; pushing it is allowed).
7. A step the user left open because its text was stale: correct it, pre-check it, and put it in one
   re-test checklist only if the user wants one (they did not on 2026-10-19).

## Known problems (do not be surprised by them)

- **SIMP-D1-109 (open, user-reported, high):** `simplex checklist complete` scrubs the OS username
  out of the whole checklist pair. On D1 the username is `simplex`, so every `simplex_mind`,
  `simplex-dashboard` and path became `<user>_mind`, `<user>-dashboard`. All 50 completed dashboard
  checklists carry it; the originals are in git history before each filing commit. Until it is
  fixed, file with `--no-scrub` on a machine whose username appears inside product names, after
  checking the pasted evidence holds nothing private.
- `simplex ticket list --query` searches titles, not ids: prove routing with `ticket read --id`.
- `pkill -f "... --port N"` kills the calling shell; stop a sandbox server with `fuser -k N/tcp`.
- A sandbox records a ticket's checklist path as it is in the live database; an absolute live path
  does not match the sandbox's folder, so the Add finding candidates can differ there. Point it at
  the sandbox path (`ticket_update --checklist $DS/testing/...` inside the sandbox) before checking.
- The scratch folder is on the home disk; this machine had under 5 GB free, about 180 MB per
  sandbox. Delete sandboxes when done.

## Where the record is

- The first full pass: DASH-D1-068 (notes, agent ids, results); its papers in
  `.work/DASH-D1-068/` on D1 (git-ignored, D1 only).
- The workflow change for the brain: SIMP-D1-108 (epic) and SIMP-D1-110 (this integration, built
  2026-10-20; its checklist is `simplex_mind/testing/2026-10-20/02-2026-10-20_checklist-agent-pass-manual-tests.md`).
- Memories #471 (replaces #438), #439, #446, #447, #448, #450 and #472 hold the rules and rulings above.
