# Antigravity exact models — manual tests (SIMP-D1-337)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-26_antigravity-exact-models-manual-tests_reviewed.md`. Ticket SIMP-D1-337 closes only on your marks.

**Verified against:** ce40afd995532377e1129ead5f7f4018d872cbed
**Covers:** src/utils/agent_skills/antigravity_agents.py, src/utils/agent_skills/antigravity_hooks.py, .agents/model_map.json, .agents/agents/
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python ...`
      (`! venv/bin/simplex ...` at a Claude Code prompt).
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `ce40afd` or later.

---

## A. Sync, model map, and generated `.agents/agents/*.md`

- [ ] **A1. `simplex agents sync --check` reports all Antigravity, overflow, and Hermes files in sync.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex agents sync --check
      ```
      Pass: prints `OK 20 Antigravity brain agent(s) in sync with .claude/agents/ and .agents/model_map.json; 2 overflow rule chunk(s) in sync; 14 Hermes brain agent(s) in sync` and exits 0 <!-- src: src/utils/agent_skills/antigravity_agents.py main -->.
      Fail: exits non-zero or reports `MISSING`, `DRIFTED`, or `EXTRA`. Paste the output under this box.

- [ ] **A2. Every committed brain role in `.agents/model_map.json` and `.agents/agents/*.md` matches the 2026-12-26 exact-model lineup with frontmatter `model:` omitted and `[Antigravity Model: ...]` in `description`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "
      import json, pathlib, yaml
      mm = json.loads(pathlib.Path('.agents/model_map.json').read_text(encoding='utf-8'))
      roles = mm['brain_roles']
      assert len(roles) == 20, len(roles)
      assert roles['implementer-l'] == 'Gemini Neon (High)'
      assert roles['project-implementer-l'] == 'Gemini Neon (High)'
      assert roles['code-reviewer-l'] == 'Gemini Neon (Medium)'
      assert roles['agent-smith'] == 'Gemini Neon (XHigh)'
      assert roles['neo'] == 'Gemini Neon (XHigh)'
      assert roles['neo-low'] == 'Gemini Neon (Low)'
      helium_roles = [k for k, v in roles.items() if v == 'Gemini Helium (High)']
      assert len(helium_roles) == 14, helium_roles
      assert all('Hydrogen' not in v for v in roles.values())
      assert all('Hydrogen' not in v for v in mm['project_default_rules'].values())
      for name, pinned in roles.items():
          text = pathlib.Path(f'.agents/agents/{name}.md').read_text(encoding='utf-8')
          meta = yaml.safe_load(text.split('\n---\n', 1)[0].removeprefix('---\n'))
          assert 'model' not in meta, f'{name} still sets model:'
          assert meta['description'].endswith(f'[Antigravity Model: {pinned}]'), name
      print('PASS_LINEUP_AND_FRONTMATTER count=20 helium=14')
      "
      ```
      Pass: prints `PASS_LINEUP_AND_FRONTMATTER count=20 helium=14` <!-- src: src/utils/agent_skills/antigravity_agents.py render_from_claude_bytes -->.
      Fail: raises `AssertionError` or prints anything else. Paste the traceback under this box.

---

## B. PreToolUse guard enforcement and automated tests

- [ ] **B1. `antigravity_hooks.py PreToolUse` denies missing/mismatched `Model` on an exact-pinned role and allows the exact configured `Model`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "
      import json, os, subprocess, sys
      def run(args):
          payload = {'conversationId': 'checklist-b1', 'cwd': os.getcwd(), 'toolCall': {'name': 'invoke_subagent', 'args': args}}
          p = subprocess.run([sys.executable, 'src/utils/agent_skills/antigravity_hooks.py', 'PreToolUse'], input=json.dumps(payload), text=True, capture_output=True, check=True)
          return json.loads(p.stdout)
      r_miss = run({'TypeName': 'Explore', 'Role': 'Check', 'Prompt': 'Reply ok'})
      r_bad = run({'TypeName': 'Explore', 'Role': 'Check', 'Prompt': 'Reply ok', 'Model': 'Gemini Neon (XHigh)'})
      r_ok = run({'TypeName': 'Explore', 'Role': 'Check', 'Prompt': 'Reply ok', 'Model': 'Gemini Helium (High)'})
      assert r_miss['decision'] == 'deny' and \"requires Model='Gemini Helium (High)'\" in r_miss['reason'], r_miss
      assert r_bad['decision'] == 'deny' and \"got 'Gemini Neon (XHigh)'\" in r_bad['reason'], r_bad
      assert r_ok['decision'] == 'allow', r_ok
      print('PASS_PRETOOLUSE_GUARD miss=deny bad=deny exact=allow')
      "
      ```
      Pass: prints `PASS_PRETOOLUSE_GUARD miss=deny bad=deny exact=allow` <!-- src: src/utils/agent_skills/antigravity_hooks.py _check_pinned_invoke_model -->.
      Fail: raises `AssertionError` or exits non-zero. Paste the output under this box.

- [ ] **B2. Focused Antigravity agent and hook test suites pass with zero failures.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      pytest tests/test_antigravity_agents.py tests/test_antigravity_hooks.py
      ```
      Pass: final summary line shows `passed in` (48 passed, 0 failed) <!-- src: tests/test_antigravity_agents.py test_repo_antigravity_brain_agents_are_in_sync_and_valid -->.
      Fail: any test fails or errors. Paste the summary lines under this box.

---

## C. Live Antigravity CLI fresh-session check

- [ ] **C1. In a fresh Antigravity CLI (`agy`) session in `/home/simplex/projects/simplex_mind`, invoking `Explore` runs on `gemini-helium-high` (not Hydrogen).**
      1. Start a fresh `agy` session in `/home/simplex/projects/simplex_mind` (an already-running session cached the pre-change `.agents/agents/*.md` files at startup and must not be used for this step).
      2. Ask the session: `Invoke Explore (Prompt: 'Reply with a single word: ok. Do not call any tools.') and give me its transcript path.`
      3. In a terminal, inspect the logged model on the returned transcript path (or check the newest subagent transcript with the command below):
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "
      import pathlib, re
      logs = sorted(pathlib.Path.home().glob('.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl'), key=lambda p: p.stat().st_mtime, reverse=True)
      for p in logs[:5]:
          models = sorted(set(re.findall(r'\"model\":\"([^\"]+)\"', p.read_text(encoding='utf-8', errors='replace'))))
          print(p.parents[2].name, models)
      "
      ```
      Pass: the spawned `Explore` subagent conversation prints `['gemini-helium-high']` (no `gemini-4-hydrogen` model), and the main session passed `Model="Gemini Helium (High)"` without being blocked by the PreToolUse hook.
      Fail: `Explore` ran on `gemini-4-hydrogen-*` or the parent session's model, or the hook blocked a valid launch. Paste the printed conversation ID and model line under this box.
      Expected — do not report: an `agy` session that was already open before `ce40afd` will still hold the old `model: flash` frontmatter in memory until you start a new session.

---

## Known limits

- Not tested on Windows: `.agents/hooks.json` Windows venv/fallback path (`venv\Scripts\python.exe` / `py`) and CRLF overflow rule chunk checks were verified via Linux unit tests (`tests/test_antigravity_agents.py`, `tests/test_antigravity_hooks.py`), not interactively on a Windows host.
- Live `agy` runs for all 20 roles (including manual-only `agent-smith` / `neo` on `Gemini Neon (XHigh)`) are not each invoked individually in this checklist; C1 verifies the end-to-end omitted-frontmatter + `invoke_subagent` `Model` path on `Explore` (`gemini-helium-high`), and A2 + B1 + B2 cover all 20 roles deterministically.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex`, `python`, and `pytest` on PATH for this terminal window |
| `simplex agents sync --check` | Verifies `.agents/agents/*.md`, `.agents/rules/agents-overflow*.md`, and `.hermes/agents/*.md` match source files (no spend) |
| `pytest tests/test_antigravity_agents.py tests/test_antigravity_hooks.py` | Runs the Antigravity agent generator and hook adapter unit/CI tests (no spend) |
| `agy` (C1) | Interactive Antigravity CLI session spawning one `Explore` subagent on `Gemini Helium (High)` (spends one small subagent turn) |

Nothing here writes anything unless a step says so.
