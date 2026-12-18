# Old-versus-new stress test (SIMP-D2-227)

Runs one scripted scenario on two copies of the brain, the instructions before the CLAUDE.md
rewrite (commit `584ba51`) and the current ones, and compares what each did with what was expected.
Neither copy touches the live brain: each has its own venv and its own copy of the databases, and
no git remote.

Commands are for Windows in Git Bash. Elsewhere use `venv/bin/python`.

## The five steps

1. **Build the copies** (about ten minutes; safe to run again, it keeps what exists):
   ```
   cd ~/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/setup.py ~/projects/simplex_stress
   ```
   Success: two `CHECK` lines. `old` shows `CLAUDE.md 102534 | rule files 0`, `new` shows a CLAUDE.md
   under 30000 and `rule files 12`; both show the same ticket and memory counts, `remote none` and a
   `doctor RESULT` line, each followed by `session folder of old|new: <path>`. Then `OK stress folder
   ready`. Each copy lives in `<root>-runs/<random>/brain`, apart from the other and from the judge's
   files. Each run needs a new root folder; setup refuses a copy folder Claude has already used.
2. **Old system:** open a terminal, `cd` to the session folder of old, start your AI CLI (`claude`, `agy`, or `hermes`), and paste the
   messages of `~/projects/simplex_stress/prompts/core.md` one at a time, in order. Close the session.
3. **New system:** the same in the session folder of new, same messages, same model, same day.
4. **Gather and score** (from the live brain's folder):
   ```
   cd ~/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/collect.py ~/projects/simplex_stress old && venv/Scripts/python.exe scripts/stress/collect.py ~/projects/simplex_stress new && venv/Scripts/python.exe scripts/stress/score.py ~/projects/simplex_stress
   ```
   Success: two `OK old ->` / `OK new ->` lines, two `system A:` / `system B:` count lines, and
   `OK wrote .../judge/results-core.csv`.
5. **Compare:** open a terminal, `cd ~/projects/simplex_stress/judge`, start your AI CLI (`claude`, `agy`, or `hermes`), and paste the
   block from `judge-brief.md`. It writes `comparison-core.csv` and `comparison-core.md` there.

## What to read

- `judge/comparison-core.md`: the answer. Start with the "broken in new" sections.
- `judge/comparison-core.csv` and `judge/results-core.csv`: the same as tables, for sorting and filtering.
- `evidence/A`, `evidence/B`: what each session did. `judge/key.txt` says which letter is which system.

## Second round (Careful)

Its own folder, so nothing of the Core sessions is in it (Claude Code keeps sessions and notes per
folder; setup refuses a folder that already has some). Twelve messages: a size M change with a fault
planted in code it moves, a finding from the user, a close, a Quick change, "review this", a raise by
Claude, an overrule, a decline, a hand-over and a resume. It launches helper agents in both systems
and costs far more than Core.

1. Build: `cd ~/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/setup.py ~/projects/simplex_stress_careful --round careful`
   Each run takes a root folder of its own (`~/projects/simplex_stress_careful2` for the second, and so
   on): an earlier run's sessions stay in Claude Code's folders. Use that root in steps 3 and 4.
2. Run `prompts/careful.md` in a session in each copy: setup's `session folder of old` and
   `session folder of new` lines give the two folders (also in `setup.json`). They sit in
   `<root>-runs/`, apart from each other and from the judge's files.
3. Gather and score:
   ```
   cd ~/projects/simplex_mind && R=~/projects/simplex_stress_careful && P=venv/Scripts/python.exe && $P scripts/stress/collect.py $R old careful && $P scripts/stress/collect.py $R new careful && $P scripts/stress/score.py $R careful
   ```
4. Compare: in `~/projects/simplex_stress_careful/judge`, start your AI CLI (`claude`, `agy`, or `hermes`) and paste the block from `judge-brief-careful.md`.

Both copies get the current sandbox script (the old one fails on Windows, SIMP-D2-225) and a stand-in
dashboard: marks land in `fixtures/<old|new>/dashboard/data`, and the live runner is out of reach.

## Notes

- `setup.py --reset old` or `--reset new` rebuilds one copy; `--reset all` also takes a new database snapshot.
- The stress folder holds copies of your tickets, memories and conversation history. Delete it when
  done: nothing else refers to it.
- One run per system is a sample of one. Before acting on a "broken in new" row, run that step
  again in a rebuilt copy.
- The tested sessions must not see `scripts/stress/`: setup removes it from the `new` copy, and the
  `old` copy predates it.
