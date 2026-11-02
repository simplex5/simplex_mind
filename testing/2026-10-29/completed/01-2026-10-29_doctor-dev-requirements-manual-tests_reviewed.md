# Doctor dev requirements — manual tests (SIMP-L3-010)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-10-29_doctor-dev-requirements-manual-tests_reviewed.md`. Ticket SIMP-L3-010 closes only on your marks.

**Verified against:** db9038bb0074a1ba61c3f56a4dc2385542c10f41
**Covers:** src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/local_ci.py, src/utils/agent_skills/pip_guard.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

What changed: `<user> doctor` (and the session digest) now check `requirements-dev.txt` as well
as `requirements.txt`. A venv without `ruff` used to show `[ OK ] venv`; now it shows a WARN with
the one install command. Section A fakes a venv without ruff in a throw-away copy, so your real
venv is never touched.

## Prerequisites

- [x] A terminal in `/home/<user>/Projects/<user>_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/<user>/Projects/<user>_mind
      source venv/bin/activate
      ```
      Inside a Claude session the venv is not active: use `! venv/bin/<user> ...` instead
      of `! <user> ...`, and `venv/bin/python` instead of `python`.
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: git branch --show-current printed develop
      ```
- [x] `git log --oneline -1` starts with `db9038b` or a later commit (the fix is committed but not
      pushed yet, so `git pull` alone does not bring it to another machine).

      **Seen:**
      ```
      [agent] PASS: git log --oneline -1 starts with 8ba17a0, a later commit than db9038b
      ```

---

## A. A venv without ruff (Linux/macOS; a throw-away copy)

- [x] **A1. Your real venv passes, and the OK line names both files.**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate
      <user> doctor | grep "venv:"
      ```
      Pass: `[ OK ] venv: deps match requirements.txt and requirements-dev.txt` <!-- src: doctor.py check_venv -->
      Fail: `[ OK ] venv: deps match requirements.txt pins` (the old code is running), or a `[WARN] venv:` line. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: [ OK ] venv: deps match requirements.txt and requirements-dev.txt
      ```

- [x] **A2. Build the throw-away copy: a clone of HEAD whose venv metadata lists every package except ruff.**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-L3-010/check
      rm -rf "${D:?}" && mkdir -p "$D" && git clone -q . "$D/repo"
      S="$D/repo/venv/lib/$(basename venv/lib/python3*)/site-packages"; mkdir -p "$S"
      for f in venv/lib/python3*/site-packages/*.dist-info; do case "$(basename "$f")" in ruff-*) ;; *) ln -s "$PWD/$f" "$S/" ;; esac; done
      echo "dist-info linked: $(ls "$S" | wc -l)"; echo "ruff linked: $(ls "$S" | grep -c '^ruff-')"
      ```
      Pass: `dist-info linked:` followed by a number above 10, and `ruff linked: 0`.
      Fail: an error from `git clone` or `ln`, or `ruff linked: 1`.
      The copy is only links to package metadata (that is all the check reads); nothing is installed or removed.

      **Seen:**
      ```
      [agent] PASS: dist-info linked: 37 / ruff linked: 0
      ```

- [x] **A3. Doctor in the copy warns about ruff and names the one install command.**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-L3-010/check
      python "$D/repo/src/utils/agent_skills/doctor.py" | grep -A1 "venv:"
      ```
      Pass, both lines: <!-- src: session_digest.py _check_venv_drift, venv_install_command; doctor.py check_venv, main -->
      ```
      [WARN] venv: DEP MISSING in venv: ruff (requirements-dev.txt)
             -> venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .
      ```
      Fail: `[ OK ] venv:`, or `No such file or directory` (A2 was not run).
      Expected — do not report: the copy's full doctor output has other WARN/FAIL lines (it is an
      uninitialized clone with no databases); the `grep` shows only the venv line. A line starting
      `no transcript directory resolves for the <user>_mind repo (…/check/repo)` may also print
      above it (in A4 and A5 too): the copy sits in a folder Claude Code never ran in, and that
      message goes past the `grep`.

      **Seen:**
      ```
      [agent] PASS: [WARN] venv: DEP MISSING in venv: ruff (requirements-dev.txt) / -> venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .
      ```

- [x] **A4. The session digest of the copy shows the same missing tool, with the command.**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-L3-010/check
      python "$D/repo/src/utils/agent_skills/memory/session_digest.py" | grep "^DEP MISSING"
      ```
      Pass: `DEP MISSING in venv: ruff (requirements-dev.txt); run venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .` <!-- src: session_digest.py _check_venv_drift -->
      Fail: no output.
      Expected — do not report: the copy's digest also says `ONBOARDING INCOMPLETE` (a fresh clone); the `grep` hides it.

      **Seen:**
      ```
      [agent] PASS: DEP MISSING in venv: ruff (requirements-dev.txt); run venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .
      ```

- [x] **A5. Putting ruff back turns the copy's venv line OK again.**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate && D=.work/SIMP-L3-010/check
      S=$(ls -d "$D"/repo/venv/lib/python3*/site-packages); for f in venv/lib/python3*/site-packages/ruff-*.dist-info; do ln -sf "$PWD/$f" "$S/"; done
      python "$D/repo/src/utils/agent_skills/doctor.py" | grep "venv:"
      ```
      Pass: `[ OK ] venv: deps match requirements.txt and requirements-dev.txt`
      Fail: the `[WARN] venv: DEP MISSING … ruff` line from A3 is still there.

      **Seen:**
      ```
      [agent] PASS: [ OK ] venv: deps match requirements.txt and requirements-dev.txt
      ```

- [x] **A6. The tests for the parts not shown above pass (`<user> ci` naming the command when ruff is missing, the pip guard's refusal text, `>=` lines, environment markers).**
      ```
      cd /home/<user>/Projects/<user>_mind && source venv/bin/activate
      python -m pytest tests/test_local_ci.py tests/test_pip_guard.py tests/test_doctor.py tests/test_session_digest.py -k "ruff_step or deny_text_names or venv_drift_names or venv_ok_names or dev_tool or pin_mismatch or bare_name or install_command_names or environment_marker"
      ```
      Pass: `14 passed, 458 deselected in` followed by a time.
      Fail: any `failed` or `error` in the last line. Paste it under this box.

      **Seen:**
      ```
      [agent] PASS: 14 passed, 458 deselected in 0.58s
      ```

- [x] **A7. Remove the throw-away copy.**
      ```
      cd /home/<user>/Projects/<user>_mind && D=.work/SIMP-L3-010/check
      rm -rf "${D:?}" && ls "$D" 2>&1 | head -1
      ```
      Pass: `ls: cannot access '.work/SIMP-L3-010/check': No such file or directory`
      Fail: a file listing.

      **Seen:**
      ```
      [agent] PASS: ls: cannot access '.work/SIMP-L3-010/check': No such file or directory
      ```

---

## B. Windows (only on a Windows machine with a <user>_mind checkout)

- [ ] **B1. The Windows form of the install command runs in Git Bash.** This is the one part
      tested only on Linux. It needs no new code on that machine: the command is the same text doctor now prints.
      ```
      cd ~/Projects/<user>_mind && venv/Scripts/python.exe -m pip install -r requirements.txt -r requirements-dev.txt -e .
      ```
      (Change the `cd` path if your Windows checkout lives elsewhere.)
      Pass: ends with `Successfully installed …` or only `Requirement already satisfied` lines, and no `ERROR:` line.
      Fail: `bash: venvScriptspython.exe: command not found` or any `ERROR:` line. Paste it under this box.
      If you have no Windows machine at hand, write "skipped — no Windows" under the box.

      **Seen:**
      ```
      [agent] For you: needs a Windsimplex_mind develop ? ❯ cd ~/Projects/<user>_mind && venv/Scripts/python.exe -m pip install -r requirements.txt -r requirements-dev.txt -e .
      zoxide: you are already in the only match
      Error: Directory not foundows machine with Git Bash; only Linux was available here
      ```

---

## Known limits

- Accepted limit (SIMP-L3-010 F2): <user> doctor's venv check reads the venv of the checkout it runs from; pointing it at another folder does not change which venv is checked.
- Accepted limit (SIMP-L3-010 F3): on Windows the 'ruff not installed' line of `<user> ci` may be cut at 140 characters on GitHub's commit status; the terminal and the `database/ci/` record keep the whole text.
- `>=` lines are checked for presence only: an installed version below the minimum is not reported.
- `<user> ci`'s "ruff not installed" message and the pip guard's refusal text are covered by A6's tests only, not shown live.
- The Windows command in `cmd.exe` is not supported (cmd reads `/` as a switch); Git Bash and PowerShell are.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `<user>` and the venv's `python` on PATH for this terminal window |
| `<user> doctor` | Health checks; read-only |
| `git clone -q . <dir>` | Copies the committed repo into the throw-away folder; no network |
| `python <copy>/src/utils/agent_skills/doctor.py` | Runs the copy's doctor against the copy's fake venv; read-only for your real checkout |
| `python <copy>/src/utils/agent_skills/memory/session_digest.py` | Prints the copy's digest; creates empty databases inside the copy only |
| `python -m pytest … -k …` | Runs the named tests; no spend |
| `venv/Scripts/python.exe -m pip install …` (B1) | Installs/updates the brain's packages on Windows; downloads from PyPI if anything is missing |

Nothing here writes outside `.work/SIMP-L3-010/check` except B1's install into the Windows venv.
