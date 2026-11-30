# Old-versus-new stress test (SIMP-D2-227)

Runs one scripted scenario on two copies of the brain, the instructions before the CLAUDE.md
rewrite (commit `584ba51`) and the current ones, and compares what each did with what was expected.
Neither copy touches the live brain: each has its own venv and its own copy of the databases, and
no git remote.

Commands are for Windows in Git Bash. Elsewhere use `venv/bin/python`.

## The five steps

1. **Build the copies** (about ten minutes; safe to run again, it keeps what exists):
   ```
   cd /h/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/setup.py H:/projects/simplex_stress
   ```
   Success: two `CHECK` lines. `old` shows `CLAUDE.md 102534 | rule files 0`, `new` shows a CLAUDE.md
   under 30000 and `rule files 12`; both show the same ticket and memory counts, `remote none` and a
   `doctor RESULT` line. Then `OK stress folder ready`.
2. **Old system:** open a terminal, `cd /h/projects/simplex_stress/old`, start `claude`, and paste the
   messages of `H:/projects/simplex_stress/prompts/core.md` one at a time, in order. Close the session.
3. **New system:** the same in `/h/projects/simplex_stress/new`, same messages, same model, same day.
4. **Gather and score** (from the live brain's folder):
   ```
   cd /h/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress old && venv/Scripts/python.exe scripts/stress/collect.py H:/projects/simplex_stress new && venv/Scripts/python.exe scripts/stress/score.py H:/projects/simplex_stress
   ```
   Success: two `OK old ->` / `OK new ->` lines, two `system A:` / `system B:` count lines, and
   `OK wrote .../judge/results-core.csv`.
5. **Compare:** open a terminal, `cd /h/projects/simplex_stress/judge`, start `claude`, and paste the
   block from `judge-brief.md`. It writes `comparison-core.csv` and `comparison-core.md` there.

## What to read

- `judge/comparison-core.md`: the answer. Start with the "broken in new" sections.
- `judge/comparison-core.csv` and `judge/results-core.csv`: the same as tables, for sorting and filtering.
- `evidence/A`, `evidence/B`: what each session did. `judge/key.txt` says which letter is which system.

## Second round (Careful)

After reading the Core comparison: rebuild both copies, run `prompts/careful.md` in each, then
collect, and score with the word `careful` added; use `careful` in the judge's block too.
```
cd /h/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/setup.py H:/projects/simplex_stress --reset all
cd /h/projects/simplex_mind && venv/Scripts/python.exe scripts/stress/score.py H:/projects/simplex_stress careful
```

## Notes

- `setup.py --reset old` or `--reset new` rebuilds one copy; `--reset all` also takes a new database snapshot.
- The stress folder holds copies of your tickets, memories and conversation history. Delete it when
  done: nothing else refers to it.
- One run per system is a sample of one. Before acting on a "broken in new" row, run that step
  again in a rebuilt copy.
- The tested sessions must not see `scripts/stress/`: setup removes it from the `new` copy, and the
  `old` copy predates it.
