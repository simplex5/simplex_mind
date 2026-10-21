# Manifest timeout limit and skill folders — manual tests (SIMP-D2-182)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-10-21_manifest-timeout-limit-and-skill-folders-manual-tests_reviewed.md`. Ticket SIMP-D2-182 closes only on your marks.

**Verified against:** 97db99fed3450c5050093576d61b2ad1ccd3690f
**Covers:** src/utils/agent_skills/project_relay/core.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/project_relay/generator.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

Two fixes found at plan step C11 (SIMP-D2-182, SIMP-D2-184):
- **The timeout limit.** A project manifest whose `timeout:` values for one event add up to more than Claude Code's
  limit for that event, minus 5 s, is now refused by the relay's manifest check. That refusal reaches
  `simplex project use`, doctor and the relay. Before, such a manifest was accepted, and Claude Code then
  stopped the whole relay without a message.
- **Skill folders.** A folder in `~/.claude/skills/` counts as a skill only when it holds a `SKILL.md`. Doctor
  stopped listing `synced`, which is Claude's own account-wide skill sync folder. The checks that a manifest's
  `requires:` skills are installed use the same rule.

## Prerequisites

- [x] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside a Claude session the venv is not
      active: use `! venv/Scripts/simplex.exe ...` instead of `! simplex ...`.

      **Seen:**
      ```
      [agent] PASS: live D2 Git Bash, source venv/Scripts/activate set VIRTUAL_ENV=H:\projects\simplex_mind\venv and simplex resolves to the venv.
      ```
- [x] `git branch --show-current` prints `develop`.

      **Seen:**
      ```
      [agent] PASS: live checkout, git branch --show-current printed develop.
      ```
- [x] `git pull` prints `Already up to date.` or fast-forwards to `97db99f` or later.

      **Seen:**
      ```
      [agent] PASS: live checkout, git pull fast-forwarded to 7d4be7d (later than the step's commit); after that 'Your branch is up to date with origin/develop'.
      ```

---

## A. The timeout limit

- [x] **A1. The tests for the changed code pass.**
      ```
      python -m pytest tests/test_project_relay.py tests/test_doctor.py tests/test_project_generator.py
      ```
      Pass: `243 passed in …`
      Fail: any `failed`; paste the summary line.

      **Seen:**
      ```
      [agent] PASS: live brain at 97db99f: 243 passed in 31.72s
      ```

- [x] **A2. A manifest over the limit is refused, and one exactly at it is accepted.** This builds a throwaway
      manifest in a temp folder and deletes the folder afterwards; nothing in the brain or any project changes.
      ```
      D=$(mktemp -d) && echo "print()" > "$D/a.py" && python -c "
      import sys; sys.path.insert(0, 'src/utils/agent_skills'); from pathlib import Path; from project_relay import core
      m = {'version': 1, 'hooks': {'stop': [{'id': 'slow', 'script': 'a.py', 'timeout': 170}, {'id': 'lint', 'script': 'a.py', 'timeout': 10}]}}
      try: core.validate(m, Path(sys.argv[1])); print('accepted')
      except core.ManifestError as e: print('ManifestError:', e)
      m['hooks']['stop'][1]['timeout'] = 5; core.validate(m, Path(sys.argv[1])); print('175 accepted')
      " "$D"; rm -rf "$D"
      ```
      Pass, two lines:
      `ManifestError: hooks.stop: timeouts add up to 180 s (slow 170, lint 10); the limit for stop is 175 s (Claude Code's 180 s minus 5)` <!-- src: project_relay/core.py _check_event_timeouts -->
      `175 accepted`
      Fail: `accepted` on the first line (the limit is not checked), or a Traceback on the second.

      **Seen:**
      ```
      [agent] PASS: ManifestError: hooks.stop: timeouts add up to 180 s (slow 170, lint 10); the limit for stop is 175 s (Claude Code's 180 s minus 5) / 175 accepted
      ```

- [x] **A3. The Unity project's manifest still passes (its compile check uses 170 s on stop).**
      ```
      python -c "import sys; sys.path.insert(0, 'src/utils/agent_skills'); import project_resolver as r; from project_relay import manifest; s = manifest.load(r.get_project('animal-town')); print('ok', sorted((e, [c.timeout for c in cs]) for e, cs in s.hooks.hooks.items()))"
      ```
      Pass: `ok [('session_start', [5.0]), ('stop', [170.0]), ('subagent_stop', [170.0])]`
      Fail: a `ManifestError` naming a limit.

      **Seen:**
      ```
      [agent] PASS: ok [('session_start', [5.0]), ('stop', [170.0]), ('subagent_stop', [170.0])]
      ```

---

## B. Skill folders

- [x] **B1. Doctor no longer lists `synced`.**
      ```
      simplex doctor | grep machine-level
      ```
      Pass: `[ OK ] machine-level content: 1 item(s) to decide at migration (plan step C13): MCP servers UnityMCP` <!-- src: doctor.py check_machine_content -->
      Fail: `skills synced` in the line.

      **Seen:**
      ```
      [agent] PASS: [ OK ] machine-level content: 1 item(s) to decide at migration (plan step C13): MCP servers UnityMCP
      ```

- [x] **B2. The `synced` folder is still there, so B1 shows the filter working (not a missing folder).**
      ```
      ls ~/.claude/skills/synced | head -2; ls ~/.claude/skills/synced/SKILL.md
      ```
      Pass: one or two long folder names (letters, digits and dashes), then
      `ls: cannot access '/c/Users/<user>/.claude/skills/synced/SKILL.md': No such file or directory`.
      Fail: `No such file or directory` on the first command (no `synced` folder on this machine: B1 then proves
      nothing; note it here).

      **Seen:**
      ```
      [agent] PASS: e36606a4-..._9799fdf0-..., f3f46bc5-..._7782cc48-...; ls: cannot access '/c/Users/<user>/.claude/skills/synced/SKILL.md': No such file or directory
      ```

---

## Known limits

- **The required-skill rule is covered by tests only.** A1 runs them. Showing it live would mean taking a
  `SKILL.md` away from one of your installed skills.
- **Several hanging commands.** When several commands on one event all hang until their own timeouts, the relay's
  time to stop each one (up to about 2 s on Windows) can push the hook past Claude Code's limit. Claude Code then
  stops the relay without a marker. One or two hanging commands stay inside the 5 s margin (SIMP-D2-182 F2).
- **Commands with a `tools:` filter.** On `before_tool` and `after_tool` they count toward the sum even when they
  would not run on the same tool call. This errs on the safe side.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and the venv's `python` on PATH for this terminal window |
| `python -m pytest tests/…` | The tests for the changed code; read-only |
| `python -c "… core.validate …"` | Checks a throwaway manifest in a temp folder, which is then deleted |
| `python -c "… manifest.load …"` | Reads the Unity project's manifest; read-only |
| `simplex doctor` | Brain health check; read-only |

Nothing here writes anything unless a step says so.
