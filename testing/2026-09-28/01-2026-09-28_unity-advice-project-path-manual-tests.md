# Unity compile advice names the project

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-28_unity-advice-project-path-manual-tests_reviewed.md`. Ticket SIMP-D2-138 closes only on your marks.

**Verified against:** animal-town at 5f79307 (the merge step corrected on 2026-10-20 against animal-town at 56393c3) — every command below was run as pasted on 2026-09-27
before this fix was parked, and the fix is unchanged since (same commit 21285d1, now merged).
**Covers:** src/utils/agent_skills/unity_compile_check.py
**Branch under test:** animal-town — the Unity compile hook lives on that branch only (your
2026-09-07 decision). The file you are reading sits on develop with the other brain checklists;
open it from there, run the steps with simplex_mind on `animal-town`.

What changed: when Animal Town's compile check can't confirm a build, it tells me to run
`unity command recompile`. With your main editor and the digger editor both open, that bare
command fails (`AMBIGUOUS_EDITOR`). The advice now includes
`--project-path "H:/projects/PROJECT_ANIMAL_TOWN"`, which works with both open.

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      [agent] For you: this is your Windows Git Bash in H:/projects/simplex_mind; the agent ran the rest in a Linux sandbox copy of the brain instead.
- [ ] Switch to animal-town (this also switches which code runs):
      ```
      git checkout animal-town && git branch --show-current
      ```
      Pass: the last line is `animal-town`.
      Fail: `error: Your local changes … would be overwritten` — commit or stash them first.
      [agent] PASS: `git checkout animal-town` made a local branch from origin/animal-town (56393c3, the same ref as the live checkout's origin/animal-town); `git branch --show-current` prints `animal-town` (sandbox)
- [ ] The merge is there:
      ```
      git log --oneline -1; git merge-base --is-ancestor 5f79307 HEAD && echo "fix 5f79307 is in this branch"
      ```
      Pass: the last line is `fix 5f79307 is in this branch` (the first line is the branch tip, which later merges move past 5f79307).
      [agent] PASS (after the agent corrected this step's stale text on 2026-10-20; the output below matches the corrected Pass line): the corrected command printed `56393c3 merge: develop into animal-town ...` then `fix 5f79307 is in this branch` (sandbox, re-run by the orchestrator). Before the fix: `git log --oneline -1` prints `56393c3 merge: develop into animal-town - consideration ticket type and the relevance test, ... (SIMP-D2-157, SIMP-D2-156)`, which is later than 5f79307 but does not contain SIMP-D2-138. The merge is there: `git merge-base --is-ancestor 5f79307 HEAD` succeeds, and 46 commits sit on top of it. The Pass line holds only while 5f79307 is the tip (sandbox)

---

## A. The advice text

- [ ] **A1. The stale-verdict advice carries `--project-path`.**
      ```
      python -c "import sys; sys.path.insert(0,'src/utils/agent_skills'); import unity_compile_check as u; from pathlib import Path; print(u.decide({'outcome':'stale','elapsed':31.0,'errors':[],'src_mtime':1000.0,'dll_mtime':900.0}, False, 1, Path('H:/projects/PROJECT_ANIMAL_TOWN'))['systemMessage'])"
      ```
      Pass: one line ending in `NOT verified — run `unity command recompile --project-path "H:/projects/PROJECT_ANIMAL_TOWN"`, poll `recompile_status`, and confirm the DLL mtime is newer]`. <!-- src: unity_compile_check.py decide (pp) -->
      Fail: `TypeError: decide() got an unexpected keyword argument 'project'` (old code — not on animal-town), or no `--project-path`.
      **Expected — do not report:** the times in the line (e.g. `19:15:00`) are fake inputs from this command, not your editor.
      [agent] PASS: one line, `[unity-compile: stale — recompile_status said ? but the newest ScriptAssemblies DLL (19:15:00) predates the last .cs write (19:16:40) after 31 s; NOT verified — run `unity command recompile --project-path "H:/projects/PROJECT_ANIMAL_TOWN"`, poll `recompile_status`, and confirm the DLL mtime is newer]` (sandbox, animal-town 56393c3). Before the fix, at 5f79307^1, `decide(result, stop_hook_active, changed)` takes no project argument, so this command could not pass there.

- [ ] **A2. The advised command works with both editors open.** Open (or keep open) both the
      `PROJECT_ANIMAL_TOWN` and `PROJECT_ANIMAL_TOWN_digger` editors, then:
      ```
      unity command recompile_status --project-path "H:/projects/PROJECT_ANIMAL_TOWN"
      ```
      Pass: a two-line table whose second line starts `recompile_status	true	{"status":`.
      Fail: `Code: AMBIGUOUS_EDITOR` or `No Unity Editor instances found` (main editor not open).
      This step does not prove the change; it proves the advice now given actually works.
      [agent] For you: needs both Unity editors open on the Windows machine; the agent has no running editor.

- [ ] **A3. The hook's tests pass, including the new one.**
      ```
      python -m pytest tests/test_unity_compile_check.py
      ```
      Pass: the last line starts with `22 passed in`.
      Fail: any `failed`, or `21 passed`.
      [agent] PASS: `22 passed in 1.73s` (sandbox, animal-town 56393c3)

---

## Known limits

- The live stale verdict (a real out-of-date build) is not re-created here; the SIMP-D2-118
  round did that on 2026-09-27, and only the advice text changed.
- You can stay on `animal-town` afterwards — it now carries everything from develop.

## Dev command appendix

| Command | What it does |
|---|---|
| `git checkout animal-town` | Branch switch |
| `python -c "… unity_compile_check …"` | Prints the hook's stale message for fake inputs; reads and writes nothing |
| `unity command recompile_status --project-path "…"` | Asks that project's open editor for its compile status; read-only |
| `python -m pytest tests/test_unity_compile_check.py` | The hook's tests; no spend |

Nothing here writes anything. No model calls, no pushes.
