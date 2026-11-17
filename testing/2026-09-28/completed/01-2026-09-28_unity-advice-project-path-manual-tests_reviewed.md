# Unity compile advice names the project

> **Closed as outdated, not reviewed step by step (2026-11-17, SIMP-D2-214).** The user's words: "some of these checklists may be outdated that were made in the past can you review them and make sure they're relevant and if they aren't just close the tickets and mark the checklists complete". Agent ruling: the --project-path advice has run in the Unity project's compile check since September and moved into the project's repo with the project layer; the agent pass marked 3 of 5, the rest needed both Unity editors open. No box below was ticked by the user; the agent pass's marks stay in the dashboard runner.

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-09-28_unity-advice-project-path-manual-tests_reviewed.md`. Ticket SIMP-D2-138 closes only on your marks.

**Verified against:** PROJECT_ANIMAL_TOWN at f557f84 (corrected on 2026-11-17, SIMP-D2-214: the hook moved
from the brain's animal-town branch into the Unity project's repo in the project-layer migration; the brain's
`animal-town` branch is archived as `archive/animal-town`)
**Covers:** PROJECT_ANIMAL_TOWN Tools/simplex/unity_compile_check.py, Tools/simplex/tests/test_unity_compile_check.py
**Branch under test:** the Unity project's checked-out branch (`main` on 2026-11-17). The hook now lives in
`H:/projects/PROJECT_ANIMAL_TOWN/Tools/simplex/`, and the project's `simplex.yaml` runs it. simplex_mind stays on
`develop`: do not check out `animal-town` (it no longer exists as a local branch).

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
      PowerShell: `venv\Scripts\Activate.ps1`.
- [ ] The hook is in the Unity project and its manifest runs it:
      ```
      cd /h/projects/PROJECT_ANIMAL_TOWN && grep -c "script: Tools/simplex/unity_compile_check.py" simplex.yaml
      ```
      Pass: `2` (the stop hook and the subagent-stop hook).
      Fail: `0`, or `grep: simplex.yaml: No such file or directory`.

---

## A. The advice text

- [ ] **A1. The stale-verdict advice carries `--project-path`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && cd /h/projects/PROJECT_ANIMAL_TOWN/Tools/simplex && python -B -c "import sys; sys.path.insert(0,'.'); import unity_compile_check as u; from pathlib import Path; print(u.decide({'outcome':'stale','elapsed':31.0,'errors':[],'src_mtime':1000.0,'dll_mtime':900.0}, False, 1, Path('H:/projects/PROJECT_ANIMAL_TOWN'))['marker'])"
      ```
      Pass: one line ending in `NOT verified — run `unity command recompile --project-path "H:/projects/PROJECT_ANIMAL_TOWN"`, poll `recompile_status`, and confirm the DLL mtime is newer]`. <!-- src: Tools/simplex/unity_compile_check.py decide (pp) -->
      Fail: `KeyError: 'marker'`, or a line with no `--project-path`.
      **Expected, do not report:** the times in the line (e.g. `19:15:00`) are fake inputs from this command, not your editor.
      The `—` dashes can show as odd characters in Git Bash; the `--project-path` text is what counts.

- [ ] **A2. The advised command works with both editors open.** Open (or keep open) both the
      `PROJECT_ANIMAL_TOWN` and `PROJECT_ANIMAL_TOWN_digger` editors, then:
      ```
      unity command recompile_status --project-path "H:/projects/PROJECT_ANIMAL_TOWN"
      ```
      Pass: a two-line table whose second line starts `recompile_status	true	{"status":`.
      Fail: `Code: AMBIGUOUS_EDITOR` or `No Unity Editor instances found` (main editor not open).
      This step does not prove the change; it proves the advice now given actually works.

- [ ] **A3. The hook's tests pass.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && cd /h/projects/PROJECT_ANIMAL_TOWN/Tools/simplex && PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/test_unity_compile_check.py -p no:cacheprovider
      ```
      Pass: the last line reads `===== 39 passed in ... =====` (the project's pytest prints the count between `=` bars). <!-- src: Tools/simplex/tests/test_unity_compile_check.py -->
      Fail: any `failed` or `error` in the last line.

---

## Known limits

- The live stale verdict (a real out-of-date build) is not re-created here; the SIMP-D2-118
  round did that on 2026-09-27, and only the advice text changed.
- The `--project-path` advice landed in the project repo at eac7807 and is unchanged in what A1 checks since.

## Dev command appendix

| Command | What it does |
|---|---|
| `grep -c "script: Tools/simplex/unity_compile_check.py" simplex.yaml` | Counts the manifest's hook entries for the compile check; read-only |
| `python -B -c "… unity_compile_check …"` | Prints the hook's stale message for fake inputs; reads and writes nothing (`-B`: no `__pycache__`) |
| `unity command recompile_status --project-path "…"` | Asks that project's open editor for its compile status; read-only |
| `PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/test_unity_compile_check.py -p no:cacheprovider` | The hook's tests in their temp folders; writes no cache into the project; no spend |

Nothing here writes anything. No model calls, no pushes.
