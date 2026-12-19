# First-time init hardening and ARCHITECTURE.md v7 — manual tests (SIMP-D2-287)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `04-2026-12-18_first-time-init-hardening-manual-tests_reviewed.md`. Ticket SIMP-D2-287 closes only on your marks.

**Verified against:** 928580b5e2b2b764e06429118251e9ebb6257df4
**Covers:** .agents/hooks.json,src/utils/agent_skills/local_ci.py,.github/workflows/ci.yml,src/utils/agent_skills/doctor.py,database/ARCHITECTURE.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] Git Bash in `H:/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /h/projects/simplex_mind
      source venv/Scripts/activate
      ```
      PowerShell: `venv\Scripts\Activate.ps1`. Inside an agent session the venv is not
      active: use `venv/Scripts/simplex.exe ...` instead of `simplex ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `928580b` or later.

---

## A. Automated tests, lint, doctor, agent sync, and ARCHITECTURE.md

- [ ] **A1. Focused test suite covering Antigravity hooks, local CI, and doctor passes.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_antigravity_hooks.py tests/test_local_ci.py tests/test_doctor.py
      ```
      Pass: final summary line reports `passed` with `0 failed` (no errors, e.g. `254 passed in ...`). <!-- src: tests/test_antigravity_hooks.py test_repo_agents_hooks_json_bare_clone_live_shell; tests/test_local_ci.py test_clone_env_and_bootstrap_isolate_hermes_home; tests/test_doctor.py test_agy_config_states -->
      Fail: any `FAILED` or `ERROR` line. Paste the failing test name under this box.

- [ ] **A2. Ruff lint and `.github/workflows/ci.yml` YAML parse cleanly.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      ruff check . && python -c "import yaml, pathlib; data = yaml.safe_load(pathlib.Path('.github/workflows/ci.yml').read_text(encoding='utf-8')); print('ci.yml jobs:', sorted(data['jobs'].keys()))"
      ```
      Pass: prints `All checks passed!` and `ci.yml jobs: ['bootstrap', 'test']`. <!-- src: .github/workflows/ci.yml jobs -->
      Fail: any ruff violation or YAML parse error. Paste the output under this box.

- [ ] **A3. `simplex doctor` reports both `agy hooks` and the new `agy config` check as `[ OK ]`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex doctor | grep -E "agy hooks:|agy config:"
      ```
      Pass: prints both lines:
      `[ OK ] agy hooks: SessionStart, PreInvocation, PreToolUse, PostToolUse, Stop registered via antigravity_hooks.py` <!-- src: src/utils/agent_skills/doctor.py check_agy_hooks -->
      `[ OK ] agy config: .agents/skills.json (.claude/skills);` followed by `N overflow rule chunk(s)` (1 on `928580b`, or current chunk count) <!-- src: src/utils/agent_skills/doctor.py check_agy_config -->
      Fail: either line is missing, `[WARN]`, or `[FAIL]`. Paste the lines under this box.

- [ ] **A4. `simplex agents sync --check` confirms all Antigravity and Hermes brain agents and overflow rules are in sync.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex agents sync --check
      ```
      Pass: exits 0 and prints `OK 20 Antigravity brain agent(s) in sync with .claude/agents/ and .agents/model_map.json;` with `N overflow rule chunk(s) in sync; 14 Hermes brain agent(s) in sync`. <!-- src: src/utils/agent_skills/antigravity_agents.py main -->
      Fail: exits non-zero or prints `DRIFT` / `ERROR`. Paste the output under this box.

- [ ] **A5. `database/ARCHITECTURE.md` documents hooks.db table 7 (`memory_audit_reviews`), `MEMORY_AUDIT_HOOK`, `memory/memory_audit.py`, and `memory/memory_set_importance.py`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "import pathlib; t = pathlib.Path('database/ARCHITECTURE.md').read_text(encoding='utf-8'); missing = [k for k in ('memory_audit_reviews', 'MEMORY_AUDIT_HOOK', 'memory/memory_audit.py', 'memory_set_importance.py') if k not in t]; print('OK all 4 documented' if not missing else f'MISSING: {missing}')"
      ```
      Pass: prints `OK all 4 documented`. <!-- src: database/ARCHITECTURE.md section 4 -->
      Fail: prints `MISSING: ...`. Paste the output under this box.

---

## B. Live fresh-clone bare hook fallback and isolated bootstrap (Windows)

- [ ] **B1. Live `local_ci.step_fresh_clone` on a bare clone of HEAD verifies `.agents/hooks.json` falls back to system Python without `venv/` and emits `ONBOARDING INCOMPLETE`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "import pathlib, sys, tempfile; sys.path.insert(0, 'src/utils/agent_skills'); import local_ci; repo = pathlib.Path('.').resolve(); sha = local_ci.resolve_sha(repo, 'HEAD'); tmp = pathlib.Path(tempfile.mkdtemp(prefix='chk287-fresh-')).resolve(); clone = local_ci.clone_at(repo, sha, tmp / 'brain'); r = local_ci.step_fresh_clone({'clone': clone, 'env': local_ci._clone_env(clone), 'tmp': tmp, 'repo_root': repo, 'sha': sha}); print(f'fresh_clone ok={r.ok} detail={r.detail!r}'); local_ci._remove_tree(tmp); sys.exit(0 if r.ok else 1)"
      ```
      Pass: exits 0 and prints `fresh_clone ok=True detail=''`. <!-- src: src/utils/agent_skills/local_ci.py step_fresh_clone -->
      Fail: exits 1 or prints `fresh_clone ok=False` with a failure detail. Paste the output under this box.

- [ ] **B2. Live `local_ci.step_bootstrap` on a temp clone of HEAD isolates `HERMES_HOME`, runs `bootstrap.sh` twice, verifies `.agents/hooks.json` venv resolution + `Session Digest` + `simplex agents sync --check`, and passes `readiness_check.sh`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -c "import pathlib, sys, tempfile; sys.path.insert(0, 'src/utils/agent_skills'); import local_ci; repo = pathlib.Path('.').resolve(); sha = local_ci.resolve_sha(repo, 'HEAD'); tmp = pathlib.Path(tempfile.mkdtemp(prefix='chk287-boot-')).resolve(); r = local_ci.step_bootstrap({'clone': tmp / 'brain', 'env': {}, 'tmp': tmp, 'repo_root': repo, 'sha': sha, 'bootstrap': True}); hits = [ln.strip() for ln in r.output.splitlines() if any(k in ln for k in ('[ OK ] agy config:', '[ OK ] hermes:', 'READINESS:'))]; print(f'bootstrap ok={r.ok} detail={r.detail!r}'); print('\n'.join(hits[-4:])); local_ci._remove_tree(tmp); sys.exit(0 if r.ok else 1)"
      ```
      Expected — do not report: takes ~1 to 2 minutes because it creates a fresh venv and runs `bootstrap.sh` twice (reusing cached pip wheels and fastembed model).
      Pass: exits 0, prints `bootstrap ok=True detail=''`, `[ OK ] agy config: .agents/skills.json (.claude/skills); 1 overflow rule chunk(s)`, `[ OK ] hermes: not wired (optional)`, and `READINESS: PASS`. <!-- src: src/utils/agent_skills/local_ci.py step_bootstrap; scripts/readiness_check.sh -->
      Fail: exits 1 or prints `bootstrap ok=False` or `READINESS: FAIL`. Paste the output under this box.

---

## C. Sign-off (for you)

- [ ] **C1. Confirm `database/ARCHITECTURE.md` hooks.db v7 updates (`0de6494`) and first-time-init hardening (`928580b`) meet your expectations.**
      Review the agent's marks on A1–B2 in the dashboard checklist runner (and spot-check `git show 0de6494 --stat` and `git show 928580b --stat` if desired).
      Pass: all four audit findings (F1–F4) and the `ARCHITECTURE.md` update look complete and ready to close `SIMP-D2-287`.
      Fail: any gap or doc detail you want adjusted. Write what to change under this box.

---

## Known limits

- Not tested on macOS/Linux: the POSIX `sh -c` arms of `.agents/hooks.json` (`../venv/bin/python`, `python3`, `python`), `local_ci.step_bootstrap` POSIX path, and `setup_cron.sh --print` were unit-tested with mocks on Windows and require a live macOS/Linux run (`simplex ci --bootstrap` or GitHub Actions `workflow_dispatch` on `.github/workflows/ci.yml`) to verify natively.
- Not tested via GitHub Actions cloud runner: `.github/workflows/ci.yml` YAML was syntax-checked and mirrors `local_ci.py`, but `workflow_dispatch` was not triggered on GitHub (manual-only billed workflow).
- Not tested in a live interactive `agy` launch inside a bare clone: B1 exercises the exact `.agents/hooks.json` `SessionStart` shell command via `cmd /c` from `.agents/` on a real bare clone and confirms valid protojson containing `ONBOARDING INCOMPLETE`, which is the exact contract `agy` consumes.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex`, `pytest`, and `ruff` on PATH for this Git Bash window |
| `python -m pytest tests/test_antigravity_hooks.py tests/test_local_ci.py tests/test_doctor.py` | Runs focused regression tests (no spend) |
| `ruff check .` | Runs lint across the repository (no spend) |
| `simplex doctor` | Runs all 42+ health checks including `agy hooks` and `agy config` (no spend) |
| `simplex agents sync --check` | Verifies `.agents/` and `.hermes/` agent definitions and overflow rules match sources (no spend) |
| `simplex ci --bootstrap` | Full local CI including fresh clone, ruff, pytest, bootstrap x2, and readiness check (no model spend; posts commit status to GitHub if pushed) |

Nothing here writes anything unless a step says so.
