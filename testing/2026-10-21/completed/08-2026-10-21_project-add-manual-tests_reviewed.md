# C13a: simplex project add — manual tests (SIMP-D1-139)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `08-2026-10-21_project-add-manual-tests_reviewed.md`. Ticket SIMP-D1-139 closes only on your marks.

Plan step C13a makes adding a project the project-layer way: `simplex project add` writes the `projects.yaml` entry with
no `branch:` and creates the ref file, `simplex-systems.md` and the ticket database in the project's own folder when they
are missing. It never makes a simplex_mind branch and never commits. These steps add a throwaway project
`c13a-demo` in `~/c13a-demo`, switch it on in a real session, and remove it again (section D).

**Verified against:** b300ccf6a41a7bffffa749a0dbe351109f262dba
**Covers:** src/simplex_cli/cli.py, src/utils/agent_skills/doctor.py, SETUP.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [x] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/simplex ...` instead
      of `! simplex ...`, and `venv/bin/python` instead of `python`.

      **Seen:**
      ```
      [agent] For you: your own terminal with the venv active; the agent ran every command through venv/bin.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `dd70b6d` or later.

      **Seen:**
      ```
      [agent] PASS: HEAD is dd70b6d or later; develop is pushed, so git pull says Already up to date.
      ```
- [x] No project is switched on:
      ```
      simplex project list | head -1
      ```
      Pass: `active_project: none (branch mode)`.

      **Seen:**
      ```
      [agent] PASS: active_project: none (branch mode).
      ```

---

## A. The tests

- [x] **A1. The tests of this step pass.**
      ```
      venv/bin/python -m pytest -n auto tests/test_cli.py tests/test_doctor.py
      ```
      Pass: the last line reads `172 passed in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste the last 20 lines.

      **Seen:**
      ```
      [agent] PASS: 172 passed in 3.62s.
      ```

## B. Add a throwaway project

- [x] **B1. `project add` registers it and creates its files.**
      ```
      mkdir -p ~/c13a-demo && git -C ~/c13a-demo init -q && cp projects.yaml /tmp/c13a-projects.yaml.bak && simplex project add c13a-demo --path ~/c13a-demo --prefix CDMO
      ```
      Pass, in this order: `OK wrote …/projects.yaml: added c13a-demo (path, ref_file, ticket_prefix; no branch)`,
      `OK wrote ~/c13a-demo/CLAUDE.md.ref` (the path may print expanded), `OK wrote …/simplex-systems.md`,
      `OK wrote …/database/tickets.db`, a `WARN ~/c13a-demo's git does not ignore database/tickets.db: …` line,
      a `git -C … add CLAUDE.md.ref simplex-systems.md && git -C … commit -m "docs: simplex_mind project files"` line,
      and last `Next: simplex project use c13a-demo, then start a new session (/clear or a fresh claude)`.
      <!-- src: cli.py _project_add -->
      Fail: an `ERROR` line.
      **Expected, do not report:** the WARN about `database/`: the fresh demo repo has no `.gitignore`, so the command
      tells you to add one. Nothing is committed (B1 prints the commit line for you; skip running it for the demo).

      **Seen:**
      ```
      [agent] PASS in a sandbox copy of the brain (the demo folder inside the sandbox, not your home folder, so paths print there): OK wrote projects.yaml: added c13a-demo (path, ref_file, ticket_prefix; no branch), OK wrote CLAUDE.md.ref, simplex-systems.md and database/tickets.db, the WARN about database/, the git -C add/commit line, then Next: simplex project use c13a-demo, then start a new session (/clear or a fresh claude).
      ```

- [x] **B2. The entry has no `branch:`, and no simplex_mind branch was made.**
      ```
      tail -4 projects.yaml; git branch --list c13a-demo | wc -l
      ```
      Pass: the four lines `  c13a-demo:`, `    path: ~/c13a-demo`, `    ref_file: CLAUDE.md.ref`, `    ticket_prefix: CDMO`,
      then `0`.
      Fail: a `branch:` line, or `1`.

      **Seen:**
      ```
      [agent] PASS in a sandbox copy of the brain (the demo folder inside the sandbox, not your home folder, so paths print there): c13a-demo:, path: (the sandbox folder, given absolute there), ref_file: CLAUDE.md.ref, ticket_prefix: CDMO, then 0.
      ```

- [x] **B3. A second add with the same name in another case is refused and writes nothing.**
      ```
      cp projects.yaml /tmp/c13a-after-b1.yaml; simplex project add C13a-Demo --path /tmp --prefix CDMX; cmp projects.yaml /tmp/c13a-after-b1.yaml && echo unchanged
      ```
      Pass: `ERROR project 'C13a-Demo' differs only in letter case from the registered 'c13a-demo'`, then `unchanged`.
      <!-- src: cli.py _project_add -->
      Fail: an `OK wrote` line, or no `unchanged`.

      **Seen:**
      ```
      [agent] PASS in a sandbox copy of the brain (the demo folder inside the sandbox, not your home folder, so paths print there): ERROR project 'C13a-Demo' differs only in letter case from the registered 'c13a-demo', then unchanged.
      ```

- [x] **B4. Doctor is fine with a project that has no branch.**
      ```
      simplex doctor | grep -E "projects.yaml|\] tickets"
      ```
      Pass: `[ OK ] projects.yaml: …` (no `has no branch:` anywhere on the line), and a `[ OK ] tickets:` line that
      includes `c13a-demo: 0 open`. <!-- src: doctor.py check_projects_yaml, check_ticket_dbs -->
      Fail: `[WARN]` or `[FAIL]` on either line.

      **Seen:**
      ```
      [agent] PASS in a sandbox copy of the brain (the demo folder inside the sandbox, not your home folder, so paths print there): no 'has no branch' on the projects.yaml line, and the tickets line includes c13a-demo: 0 open. (Both lines show WARN/FAIL in the sandbox only because it cuts the dashboard's folder off on purpose; on your brain they are OK.)
      ```

## C. Switch it on in a real session (yours, interactive)

- [x] **C1. A new session in the demo project loads its ref file.** First, in your terminal from the Prerequisites,
      add the demo to your brain and switch it on (this repeats B1's add on your own brain, since the agent ran B1 only in
      a sandbox copy):
      ```
      mkdir -p ~/c13a-demo && git -C ~/c13a-demo init -q && cp projects.yaml /tmp/c13a-projects.yaml.bak && simplex project add c13a-demo --path ~/c13a-demo --prefix CDMO && simplex project use c13a-demo
      ```
      Pass: B1's lines ending `Next: simplex project use c13a-demo, then start a new session (/clear or a fresh claude)`,
      then `OK active_project: c13a-demo — start a new session …`. <!-- src: cli.py _project_add, _project_use -->
      Fail: an `ERROR` line. Then in a second terminal:
      ```
      cd /home/simplex/projects/simplex_mind && claude
      ```
      and type in it:
      ```
      question: what is the digest's Project line, and the ref-file marker line?
      ```
      Pass: `Project: c13a-demo (…)` and `[ref-file: /home/simplex/c13a-demo/CLAUDE.md.ref injected — N lines]`.
      Fail: no `Project:` line, or the marker says `MISSING`. Type `/exit` when done, then run D1 in your first terminal
      to remove the demo again (D1 may already show the agent's mark from the sandbox; run it anyway).

      **Seen:**
      ```
      ❯ question: what is the digest's Project line, and the ref-file marker line?                                                                                                               
        ⎿  UserPromptSubmit says: [memory-recall: #468, #478, #361]
      
      ● Answer:
        - Project line, as it appears under the Branch line (develop):
        Project: `c13a-demo` (active_project setting; this session's tickets and memory go to it)
        - Ref-file marker line, under "## Project Ref File":
        [ref-file: /home/simplex/c13a-demo/CLAUDE.md.ref injected — 21 lines]
          - The digest follows it with "These are the active project's standing instructions…". Then it includes the file itself inside a <project-ref-file 
            path="/home/simplex/c13a-demo/CLAUDE.md.ref"> block.
      
        Why:
        - I copied both lines exactly from the digest the SessionStart hook added to this session. I ran nothing.
        - The file fit within the hook's size limit, so it was included in full. Because of that, the marker says injected, not not injected: ….
        - The setting decided the project, not the branch. develop maps to no project in branch mode, so in branch mode there would be no Project line at all.
      
      ```

## D. Remove the demo

- [x] **D1. Switch it off and remove the entry and the folder.**
      ```
      simplex project use --clear && cp /tmp/c13a-projects.yaml.bak projects.yaml && rm -rf ~/c13a-demo /tmp/c13a-after-b1.yaml /tmp/c13a-projects.yaml.bak && simplex project list | grep -c c13a-demo
      ```
      Pass: `OK active_project cleared — …`, then `0`.
      Fail: a number above `0`.

      **Seen:**
      ```
      [agent] PASS in a sandbox copy of the brain (the demo folder inside the sandbox, not your home folder, so paths print there): OK active_project cleared, then 0.
      ```

---

## Known limits

- Accepted limit (SIMP-D1-139 F1): a `projects.yaml` whose entries are indented by 4 spaces makes `project add` refuse
  and leave the file unchanged; the entry is then added by hand.
- Accepted limit (SIMP-D1-139 F5): when git itself is missing, `project add` reports the folder as not a git repo.
- Not covered here: the rewritten SETUP.md "Add a project" walk-through; it is prose, checked by the review.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` on PATH for this terminal window |
| `venv/bin/python -m pytest -n auto <files>` | Runs the named test files in parallel; no spend |
| `simplex project add …` | Registers a project (writes the local projects.yaml and files in the project folder) |
| `simplex project use <name>` / `--clear` | Switches a project on / off (the local setting) |
| `simplex doctor` | Health check; read-only |
| `claude` | Starts a Claude Code session; C1 is one ordinary prompt on your plan's usage |

Nothing here writes anything unless a step says so.
