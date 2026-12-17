---
name: checklist-authoring
description: The Checklist Authoring Protocol - the 16 rules every manual-test checklist step is written by (header block, prerequisites, one runnable command per step with Pass and Fail lines, quoted output cited from code, a Pass line false before the action, steps that run alone in a fresh terminal, one OS per checklist, the reporter's own scenario for a user-reported bug). Load it before writing or correcting any step of a *-manual-tests.md file, right after simplex checklist new. An agent with no Skill tool reads this file whole instead.
---

# Checklist Authoring Protocol (MANDATORY)

> **Hermes (develop-hermesTUI):** develop's rules, word for word, copied from
> `.claude/skills/checklist-authoring/SKILL.md` (SIMP-D1-247). A checklist for this branch is run
> in Hermes, so a step's command is typed in the terminal, not at a Claude Code prompt.

One copy for every agent: CLAUDE.md and AGENTS.md point here. The rule numbers are cited elsewhere
(the scaffold, the checklist-pass skill, tests, memories): a new rule goes at the end, and no rule
is ever renumbered. After the last step is written, the agent pass follows (the `checklist-pass`
skill, `.hermes/skills/checklist-pass/SKILL.md` on this branch).

Adapted from PROJECT_ANIMAL_TOWN's protocol (born from an audit where ~80% of checklist
defects were wrong at authoring time) plus the brain's own lessons from 2026-09-05. A
checklist is built from the **repo's current state**, never from ticket notes or design
intent, and names the exact command for every step. Every claim needs a source.

1. **Header block.** `**Verified against:** <HEAD sha>` (append `(dirty)` when the
   implementation is uncommitted), `**Covers:** <code paths its claims depend on>`, and
   `**Branch under test:** <branch>` with the sentence that the check is only valid on a
   checkout carrying that code — switching to a project branch also switches which code
   runs (the SIMP-D2-058 lesson). Any later edit re-stamps Verified against.
2. **Prerequisites block, always.** venv activation for the tester's OS. On macOS/Linux:
   `source venv/bin/activate`, and inside an agent session the venv is not active: a command
   typed at a Claude Code prompt is `! venv/bin/simplex …`, and any other agent spells out
   `venv/bin/simplex …`. On Windows: `source venv/Scripts/activate` in Git Bash,
   `venv\Scripts\Activate.ps1` in PowerShell, `! venv/Scripts/simplex.exe …` at a Claude Code
   prompt (`venv/Scripts/simplex.exe …` for any other agent). Add the branch
   check and `git pull`. `simplex checklist new` scaffolds the block for the platform it runs
   on (SIMP-L3-004).
3. **Every step is one `- [ ]`** with the exact command in a fenced block, a **Pass:** line
   quoting the expected output, a **Fail:** line, and where any id or value comes from
   ("the id is the first token of the DISTILLED line in A2 — write it here: ____").
   **Every fenced command is copy-paste-runnable as written.** Never put an angle-bracket
   placeholder (`<N>`, `<id>`) inside a command — bash reads `<N>` as a redirect and the
   step dies (`bash: N: No such file or directory`, round 07 of 2026-09-06, SIMP-D2-096).
   A value minted by one step is captured in that same command and saved to a file in the
   checklist's work folder
   (`N=$(simplex … | sed -n 's/^OK … ID \([0-9]*\).*/\1/p'); echo "$N" > "$D/N"; echo "N=$N"`);
   a later step reads it back in its own first line (`N=$(cat "$D/N")`), never from a shell
   variable an earlier step set (rule 14). The "write it here" blank is for the reviewer's
   record, not for substitution.
4. **Quoted output comes from code**, cited `<!-- src: File.py symbol -->` beside it — never
   from memory of what the tool used to print.
5. **Expected-but-looks-like-a-bug callouts**: correct behaviour that resembles a failure
   gets an explicit "expected — do not report" line with one sentence of why. Never for a state
   that lasts only until a later timer run or user action: that is a step with the date it must
   happen by, and the hand-over says the same (SIMP-D1-214; alpaca TBOT-D1-191, where five live
   drones kept "no sell date: expected" until two days before their sale was due).
6. **Corrections are held to the same standard** and re-stamp Verified against.
7. **Dev-command appendix**: every command used, one line each, spend called out (a model
   call, a push) — the tester must never have to discover a command.
8. **Known limits** named at the end, so they are not mistaken for covered.
9. **Every checkbox ships unchecked (`- [ ]`).** Completed checklists carry the *user's*
   ticks — copying them claims work was tested that never was.
10. **A Pass line must be false before the action and true only after it.** Trace both
    states when authoring. Round 13 C5 checked `--dry-run | grep -c "QUEUE #M"` → `0`, which is
    also `0` while #M is still pending, so the step passed without the user ever resolving it;
    the check that distinguishes was `--review | grep -c "#M"` → `0` (SIMP-D2-105).
11. **Never add `-q` to a pytest command.** `pyproject.toml` `addopts` already carries `-q`; a
    second `-q` suppresses the `N passed in …` summary and leaves only dots, so the quoted
    Pass line never appears (round 13 A1). Quote the `N passed in` line as printed.
12. **A step's precondition must survive until the user reaches it.** Trace which earlier
    step, or which action the session takes when it hands over the checklist, consumes the
    state a later step reads. Round 18 rendered the retire proposal and let the user decide
    it in the delivery turn; that emptied the queue A1/A2 depended on, so A1 ran on the fail
    branch and A2 died with `IndexError` (SIMP-D2-110). Put read-only proofs before the
    consuming action, or capture what the step needs before anything can consume it.
13. **Evidence checks are anchored to the run and fail loudly.** A query that proves an action
    happened must key on a value the round itself minted (an id, the session id, a timestamp
    captured in an earlier step) and must FAIL when the action did not happen — `count >= 1`,
    never just "no bad row". Round 15 (SIMP-D2-107): B7 grepped JSON that echoes the query
    string, so `grep -c` could never be 0; C2 read "the latest ticket_gate event", which was
    the authoring session's own Write, so the step passed while the user's Write never ran.
    Never chain `cmd; echo exit=$?` — the `;` makes echo's exit code the one reported; use
    `cmd || echo "FAIL exit=$?"` or check the output. When grepping tool output, grep the
    content field, not the whole JSON. A step that runs inside the agent session says so at
    the step itself, not only in the section header — the user ran section C in Git Bash.
14. **Every step runs on its own in a fresh terminal.** The tester runs steps in whatever
    terminal is open, often a new window, so each fenced command sets everything it uses in
    its own first line: `cd` into the repo, the venv activation for the tester's OS (rule 2),
    and every variable (folders such as `D`, ids read back from their file per rule 3). Never
    set a variable once in the prerequisites or a section intro for later steps to use, and
    write `rm -rf "${D:?}"` so an empty variable fails instead of running. Use tools the
    checkout guarantees (the venv's Python for a database copy, not a `sqlite3` binary). The
    agent pass runs every block in an empty shell started outside the repo
    (`env -i HOME=$HOME PATH=/usr/bin:/bin bash --noprofile --norc -c '<block>'`; in a
    sandbox the first line's `cd` and venv point at the copy, see the checklist-pass skill),
    which also catches a tool found only through the author's shell profile. Round 01 of 2026-10-23
    (SIMP-D1-161 F11): `D` and `S`, set once above the steps, were empty in the user's
    terminal, so A1 died with `mkdir: missing operand` and A5 read `/addr.db`.
15. **A checklist holds steps only for the OS it is authored on** (the platform `simplex checklist
    new` scaffolds for; the prerequisites block names it). A step that could run only on another OS
    (a Windows command checked from Linux, a macOS path) is never a checkbox: it goes under Known
    limits as `Not tested on <OS>: <what it would check>`, and a test on that OS gets its own
    checklist made there. The agent pass treats an other-OS step it finds as stale text (the
    checklist-pass skill). Round 01 of 2026-10-29 (SIMP-L3-010 F8, user decision 2026-10-29,
    SIMP-L3-014): B1, a Windows-only step, sat in a Linux checklist as an ordinary box, and the user
    ran it on Linux (`Error: Directory not found`).
16. **A user-reported bug's checklist repeats the reporter's own scenario** (SIMP-D1-228): one step,
    in their words, before the other steps for that ticket, with Pass = the symptom is gone. It is
    never replaced by a step that checks the mechanism found. When the agent pass cannot run it, it
    is left for the user. The closure guard closes on the user's marks and cannot see which steps
    they are on, so every box can be ticked while the symptom lives (the 2026-08-11 incident: both
    halves verified in controlled fixtures, the user's symptom untouched).
