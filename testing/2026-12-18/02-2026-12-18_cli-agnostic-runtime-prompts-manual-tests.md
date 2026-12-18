# CLI-agnostic runtime prompts — manual tests (SIMP-D1-330)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-12-18_cli-agnostic-runtime-prompts-manual-tests_reviewed.md`. Ticket SIMP-D1-330 closes only on your marks.

**Verified against:** f9a5173f7877f2756ee17d6517b88ca8a04ed1bc
**Covers:** scripts/bootstrap.sh, src/simplex_cli/cli.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/project_relay/generator.py, docs/repo_consistency.yaml
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python` (in Claude Code, `! venv/bin/simplex ...`).
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `f9a5173` or later.

---

## A. CLI-agnostic runtime prompts and multi-CLI skill lookup

- [ ] **A1. Consistency rule `runtime-prompts-cli-agnostic` passes with zero hits across the 6 runtime files.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files audit --rule runtime-prompts-cli-agnostic
      ```
      Pass: Output includes `0 unclassified, 0 fail, 0 warn, 0 broken chain(s)` <!-- src: src/utils/agent_skills/repo_consistency.py format_audit -->.
      Fail: Any non-zero `warn` or `fail` count, or `unknown rule` error. Paste the output under this box.

- [ ] **A2. CLI `project list` and `session_digest.py --help` print CLI-agnostic wording.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex project list | head -n 2
      python src/utils/agent_skills/memory/session_digest.py --help | grep -E "hook-text limit|Claude Code"
      ```
      Pass: First line contains `the setting: a new session starts on it` <!-- src: src/simplex_cli/cli.py _project_list -->, and the second command prints a line containing `within the hook-text limit` <!-- src: src/utils/agent_skills/memory/session_digest.py main --> with no `Claude Code` match.
      Fail: Output still says `a new claude starts on it` or `Claude Code's hook-text limit`. Paste the output under this box.

- [ ] **A3. Multi-CLI `requires.skills` check resolves Hermes (top-level and category) and Antigravity skills without `~/.claude/skills`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "
      import os, tempfile
      from pathlib import Path
      import sys
      sys.path.insert(0, 'src/utils/agent_skills')
      from project_relay import generator
      import doctor
      with tempfile.TemporaryDirectory() as td:
          h = Path(td)
          os.environ['HOME'] = str(h)
          os.environ.pop('HERMES_HOME', None)
          os.environ.pop('HERMES_DATA_DIR_SUFFIX', None)
          (h / '.hermes/skills/s-top').mkdir(parents=True)
          (h / '.hermes/skills/s-top/SKILL.md').write_text('# top')
          (h / '.hermes/skills/cat/s-cat').mkdir(parents=True)
          (h / '.hermes/skills/cat/s-cat/SKILL.md').write_text('# cat')
          (h / '.gemini/antigravity-cli/skills/s-agy').mkdir(parents=True)
          (h / '.gemini/antigravity-cli/skills/s-agy/SKILL.md').write_text('# agy')
          (h / '.hermes/skills/s-empty').mkdir(parents=True)
          vals = (
              generator.required_skill_installed('s-top', home=h) and doctor._required_skill_installed('s-top'),
              generator.required_skill_installed('s-cat', home=h) and doctor._required_skill_installed('s-cat'),
              generator.required_skill_installed('s-agy', home=h) and doctor._required_skill_installed('s-agy'),
              generator.required_skill_installed('s-empty', home=h) or doctor._required_skill_installed('s-empty'),
          )
          print(f'hermes_top={vals[0]} hermes_cat={vals[1]} agy={vals[2]} empty_dir={vals[3]}')
      "
      ```
      Pass: Prints `hermes_top=True hermes_cat=True agy=True empty_dir=False` <!-- src: src/utils/agent_skills/project_relay/generator.py required_skill_installed --> <!-- src: src/utils/agent_skills/doctor.py _required_skill_installed -->.
      Fail: Any of the first three prints `False`, `empty_dir` prints `True`, or Python raises an exception. Paste the output under this box.

- [ ] **A4. Focused unit tests covering CLI, hooks, doctor, generator, and repo consistency pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      TMPDIR=/tmp pytest tests/test_cli.py tests/test_session_digest.py tests/test_protocol_gate.py tests/test_agent_guard.py tests/test_doctor.py tests/test_project_generator.py tests/test_repo_consistency.py
      ```
      Pass: Ends with `965 passed in` (or more passed, 0 failed) <!-- src: tests/test_project_generator.py test_required_skill_installed_in_hermes_or_antigravity_clears_warning -->.
      Fail: Any `FAILED` or `ERROR` line. Paste the failing test names under this box.

---

## Known limits

- Not tested on Windows: `LOCALAPPDATA`-based default Hermes skills path resolution in `project_relay/generator.py`.
- Not tested on macOS: live shell and session-start hook output on macOS.
- Live interactive drift/hook warnings across Claude Code, Hermes Agent, and Antigravity CLI are verified by unit tests rather than separate live sessions in each CLI.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window |
| `simplex files audit --rule runtime-prompts-cli-agnostic` | Runs the new consistency rule across the 6 runtime files (no spend) |
| `simplex project list` | Prints the active project setting and registered projects (no spend) |
| `python src/utils/agent_skills/memory/session_digest.py --help` | Prints CLI help for session_digest (no spend) |
| `TMPDIR=/tmp pytest tests/test_cli.py ...` | Runs focused unit tests for all changed modules (no spend) |

Nothing here writes anything unless a step says so.
