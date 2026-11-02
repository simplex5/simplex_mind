# Hand-over: converting another machine to the split memory (from machine D1, 2026-11-02)

This file carries work from D1 to every other machine (L1, L3, D2). Tickets, memory and conversation
history stay on each machine and are never pushed, so everything a machine needs is written here. It
quotes no memory contents. Delete this file once every machine has converted.

## What arrived on develop

| Change | D1 ticket | What a machine has to do |
|---|---|---|
| Memory split: one memory store per scope (each project's `<project>/database/memory.db`, `database/memory.db` for simplex_mind, `database/memory/you.db` for `you`), text memory ids `<PREFIX>-M-<MACHINE>-NNN`, `simplex memory split`, `commit_db` projects | SIMP-D1-180, SIMP-D1-183 | **the steps below, once per machine** |
| Old vs new recall comparison tools (`simplex memory eval merge`, recall timing, `simplex hooks timing`) | SIMP-D1-188 | nothing |
| scribe, verifier and researcher agents on Haiku 5.5 high (were Opus low, high, medium) | SIMP-D1-195 | nothing; new sessions pick it up |
| Statusline shows the effort level (from L3) | SIMP-L3-015 | copy the reference script, step 9 |

D1 converted on 2026-11-01: 14 stores, 717 memories, counts equal to the archived file; doctor reports
every store OK at schema v8. A comparison on 150 real messages showed no loss in recall quality and about
0.1 s more per prompt.

## What happens on its own after the pull

- The first session start migrates this machine's combined file `database/memory/memory.db` to schema v8:
  v7 gives every memory a text id, v8 replaces the `global` scope with `you` and `simplex_mind`. A backup
  of the file is taken before v7.
- v7 needs this machine's id: the top-level `machine:` key in `projects.yaml`. Without it the migration
  refuses before touching anything.
- After that everything works on the combined file as before. Nothing is split until step 6 is run.

## The conversion, one step at a time

Run each step in the simplex_mind checkout with the venv (macOS/Linux `venv/bin/simplex`; Windows Git Bash
`venv/Scripts/simplex.exe`). Close every other Claude Code session on this machine first: a session that
writes a memory during step 6 makes it stop (safely; run it again).

1. **Pull develop.**
   ```bash
   cd ~/projects/simplex_mind && git checkout develop && git pull
   ```
   No new Python packages were added.

2. **Start one Claude session and close it**, so the hooks run the v7 and v8 migrations. Then check:
   ```bash
   venv/bin/simplex doctor
   ```
   Pass: no `[FAIL]` line about memory. A `machine id` refusal means `projects.yaml` lacks `machine:`.

3. **Make sure every project that has memories has its folder here.** The split refuses when a registered
   project with memories has no folder, and names it. Clone the missing project to the path in
   `projects.yaml`, or ask the user what to do with that project's memories. Do not delete its entry.

4. **Back up.**
   ```bash
   venv/bin/simplex backup
   ```

5. **Dry run.**
   ```bash
   venv/bin/simplex memory split
   ```
   Pass: exit 0, every check OK, a list of the stores it would write and of the git repositories that would
   show a new `database/memory.db`. Nothing at a live path changes.
   - **Repositories that would show the new file:** a project whose `.gitignore` does not cover
     `database/` will show `database/memory.db` as untracked (on D1: make_big and LocalAIVtuber2). Never
     commit it unasked. Tell the user which repositories they are; adding `database/` to that project's
     `.gitignore` is the user's call (still open on D1).

6. **Convert.**
   ```bash
   venv/bin/simplex memory split --apply
   ```
   Pass: exit 0 and a counts check equal to the archive. The old file moves to
   `database/memory/archive/<UTC>-memory.db`; nothing is deleted. A failure before the move rolls back and
   leaves the combined layout in place.

7. **Check.**
   ```bash
   venv/bin/simplex doctor
   ```
   Pass: every memory store OK at schema v8.

8. **commit_db projects:** none is switched on yet. If a project later opts in (`commit_db: true` in
   `projects.yaml`), run `simplex project db setup <name>` then `--apply` on each machine after cloning;
   a machine that converts after the other's store arrived by git merges into it (built in).

9. **Statusline (L3's change):** the reference copy changed. Copy it to the live one:
   ```bash
   cp scripts/statusline.sh ~/.claude/statusline.sh
   ```
   On Windows, D2's Git Bash port (SIMP-D1-053) is separate; compare before copying.

## Known open items (from D1)

- **The dashboard is not on the split yet.** Its support is on simplex_dashboard branch
  `feature/DASH-D1-075-memory-split` (reviewed, 31 of 31 checklist steps ticked by the user) but not merged
  into its develop. The dashboard on develop reads the old combined file, which is empty after step 6, so
  its memory pages show nothing. Run the dashboard from that branch, or wait for the merge.
- Project repositories not ignoring `database/` (step 5).
- After the split each store has its own id counter: the next memory written on this machine in project X
  gets `<X-prefix>-M-<MACHINE>-NNN`. Old numbers (`471`, `#471`) still resolve on the machine that wrote
  them.
