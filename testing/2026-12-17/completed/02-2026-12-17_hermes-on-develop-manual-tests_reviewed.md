# Single-branch Hermes integration on develop (retire develop-hermesTUI)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-12-17_hermes-on-develop-manual-tests_reviewed.md`. Ticket SIMP-D1-319 closes only on your marks.

**Verified against:** f5739c58129671235d9fb2715743be865529064a
**Covers:** .gitignore, .hermes/model_map.json, .hermes/agents/, .hermes/skills/, database/file_keep.json, scripts/hermes_setup.py, scripts/hermes_roles.py, src/simplex_cli/cli.py, src/utils/agent_skills/antigravity_agents.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/file_sweep.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/hermes_agents.py, src/utils/agent_skills/hermes_bridge/, src/utils/agent_skills/project_relay/generator.py, README.md, HUMAN_INSTRUCTIONS.md, AGENTS.md, CLAUDE.md, docs/hermes-setup.md, docs/HERMES-GAPS.md
**Branch under test:** feature/SIMP-D1-319-hermes-on-develop (worktree `/home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree`) — this check is only valid on a checkout carrying that branch (a different branch runs different code; switching branches switches which code runs).

## Prerequisites

- [ ] A Linux terminal with the brain's venv available at `/home/simplex/projects/simplex_mind/venv/bin/activate` (prompt starts with `(venv)` after `source /home/simplex/projects/simplex_mind/venv/bin/activate`).
- [ ] In `/home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree`, `git branch --show-current` prints `feature/SIMP-D1-319-hermes-on-develop` and `git rev-parse --short HEAD` prints `f5739c5` (or later on the same branch).

---

## A. Single-branch layout, unified sync, and lint

- [ ] **A1. All three CLI toolboxes coexist and branch-isolation scaffolding is gone.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate
      python -c '
      from pathlib import Path
      root = Path(".")
      present = [p for p in (".claude/settings.json", ".agents/hooks.json", ".hermes/model_map.json", "CLAUDE.md", "AGENTS.md", "docs/hermes-setup.md", "docs/HERMES-GAPS.md") if (root / p).is_file()]
      absent = [p for p in ("scripts/hermes_sync.py", "tests/hermes_skips.py", "tests/test_hermes_sync.py", "tests/test_hermes_skips.py", "tests/test_hermes_push_guard.py", "conftest.py") if (root / p).exists()]
      claude_lines = len((root / "CLAUDE.md").read_text(encoding="utf-8").splitlines())
      print(f"PRESENT={len(present)}/7 ABSENT_LEFT={len(absent)} CLAUDE_LINES={claude_lines}")
      '
      ```
      Pass: `PRESENT=7/7 ABSENT_LEFT=0` and `CLAUDE_LINES=` is over 500 (full rules, not the 16-line stub) <!-- src: CLAUDE.md, .hermes/model_map.json -->.
      Fail: `PRESENT` is less than `7/7`, `ABSENT_LEFT` is nonzero, or `CLAUDE_LINES` is near 16. Paste the output under this box.

- [ ] **A2. `simplex agents sync --check` verifies Antigravity roles, AGENTS overflow chunk, and all 14 Hermes roles together.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate
      TMPDIR=/tmp python src/simplex_cli/cli.py agents sync --check --repo /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree || echo "FAIL exit=$?"
      ```
      Pass: `OK 20 Antigravity brain agent(s) in sync with .claude/agents/ and .agents/model_map.json; 1 overflow rule chunk(s) in sync; 14 Hermes brain agent(s) in sync` <!-- src: src/utils/agent_skills/antigravity_agents.py main -->.
      Fail: prints `MISSING`, `DRIFTED`, `EXTRA`, `HERMES`, or `FAIL exit=`. Paste the output under this box.

- [ ] **A3. `scripts/hermes_roles.py --check` verifies all 14 Hermes roles directly off disk (no `git show`).**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate
      TMPDIR=/tmp python scripts/hermes_roles.py --check --repo /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree || echo "FAIL exit=$?"
      ```
      Pass: `OK 14 Hermes brain agent(s) in sync with .claude/agents/ and .hermes/model_map.json` <!-- src: src/utils/agent_skills/hermes_agents.py main -->.
      Fail: prints `MISSING`, `DRIFTED`, `EXTRA`, `ERROR`, or `FAIL exit=`. Paste the output under this box.

- [ ] **A4. Ruff lint and focused Hermes + multi-CLI tests pass with 0 failures.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate && export PATH="$HOME/.local/bin:$PATH"
      TMPDIR=/tmp ruff check src tests scripts || echo "FAIL ruff"
      TMPDIR=/tmp pytest tests/test_hermes_roles.py tests/test_hermes_doctor.py tests/test_hermes_setup.py tests/test_hermes_git_commit.py tests/test_hermes_wiring.py tests/test_antigravity_agents.py tests/test_project_generator.py tests/test_cli.py tests/test_commit_guard.py tests/test_doctor.py || echo "FAIL pytest"
      ```
      Pass: `All checks passed!` followed by `744 passed in` (or `743 passed, 1 skipped` if `hermes` CLI is not installed on PATH) with `0 failed` <!-- src: pyproject.toml, tests/test_hermes_*.py -->.
      Fail: any lint error, any failed test, or `FAIL ruff` / `FAIL pytest`. Paste the summary line under this box.
      Expected — do not report: prefixing `TMPDIR=/tmp` is required when running pytest from inside a Hermes terminal because Hermes sets `TMPDIR` under `$HOME` (`docs/HERMES-GAPS.md`).

---

## B. Optional doctor checks, isolated `hermes_setup.py`, and project generation

- [ ] **B1. `doctor` treats Hermes as optional when `$HERMES_HOME` is unwired (keeps Claude and Antigravity checks running).**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate
      D=$(mktemp -d /tmp/simp-d1-319-b1.XXXXXX)
      HERMES_HOME="$D/empty-hermes" python src/utils/agent_skills/doctor.py --root /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree --status | grep -E '^\s*(hermes|hooks|agy hooks|relay): OK ' || echo "FAIL exit=$?"
      python -c 'import shutil, sys; shutil.rmtree(sys.argv[1])' "$D"
      ```
      Pass: output prints `OK` lines for `hooks:`, `relay:`, `agy hooks:`, and `hermes: OK — not wired (optional)` <!-- src: src/utils/agent_skills/doctor.py main, src/utils/agent_skills/hermes_bridge/doctor_checks.py check_hermes -->.
      Fail: `hermes:` is missing or prints `WARN`/`FAIL`, or `hooks:` / `relay:` is missing. Paste the lines under this box.

- [ ] **B2. `scripts/hermes_setup.py --apply` wires an isolated `HERMES_HOME` cleanly, `doctor` reports all 5 Hermes checks OK (no DB links or sync cron), and `--remove` restores it cleanly.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate && export PATH="$HOME/.local/bin:$PATH"
      D=$(mktemp -d /tmp/simp-d1-319-b2.XXXXXX)
      mkdir -p "$D/home"
      python -c 'import pathlib, sys; pathlib.Path(sys.argv[1]).write_text("_config_version: 59\nplugins:\n  enabled: []\n", encoding="utf-8")' "$D/home/config.yaml"
      python scripts/hermes_setup.py --repo /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree --hermes-home "$D/home" --apply || echo "FAIL apply"
      echo "=== DOCTOR AFTER APPLY ==="
      HERMES_HOME="$D/home" python src/utils/agent_skills/doctor.py --root /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree --status | grep -E '^\s*hermes' || echo "FAIL doctor-apply"
      python scripts/hermes_setup.py --repo /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree --hermes-home "$D/home" --remove || echo "FAIL remove"
      echo "=== DOCTOR AFTER REMOVE ==="
      HERMES_HOME="$D/home" python src/utils/agent_skills/doctor.py --root /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree --status | grep -E '^\s*hermes' || echo "FAIL doctor-remove"
      python -c 'import shutil, sys; shutil.rmtree(sys.argv[1])' "$D"
      ```
      Pass: `DOCTOR AFTER APPLY` shows 5 `OK` lines (`hermes hooks: OK`, `hermes relay: OK`, `hermes settings: OK`, `hermes plugin: OK`, `hermes widget: OK`) with no `hermes links` or `hermes_sync` lines; `DOCTOR AFTER REMOVE` shows `hermes: OK — not wired (optional)` <!-- src: scripts/hermes_setup.py main, src/utils/agent_skills/hermes_bridge/doctor_checks.py check_hermes -->.
      Fail: any `FAIL apply` / `FAIL remove`, any `[WARN]`/`[FAIL]` on the 5 Hermes lines after `--apply`, or Hermes still reported wired after `--remove`. Paste the output under this box.
      Expected — do not report: `WARN hermes changed other keys itself while writing` may print if Hermes migrates unrelated bundled plugins on first write; setup still succeeds and keeps all brain keys intact.

- [ ] **B3. `project_relay/generator.py` emits and cleans `.hermes/agents/<proj>--*` and `.hermes/skills/<proj>--*`, and `cli.py` does not double-count skills.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree && source /home/simplex/projects/simplex_mind/venv/bin/activate
      TMPDIR=/tmp pytest tests/test_project_generator.py -k "hermes" && TMPDIR=/tmp pytest tests/test_cli.py -k "skill" || echo "FAIL exit=$?"
      ```
      Pass: both pytest runs print `passed in` with `0 failed` <!-- src: tests/test_project_generator.py, tests/test_cli.py -->.
      Fail: any test fails or `0 passed`. Paste the output under this box.

---

## C. Plain-word documentation review and cutover approval (your review)

- [ ] **C1. Plain-word wording in `README.md`, `HUMAN_INSTRUCTIONS.md`, and `docs/hermes-setup.md` reads clearly and matches how you want single-branch Hermes described on `develop`.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree
      git show c3f6cb7 -- README.md HUMAN_INSTRUCTIONS.md | head -n 140
      head -n 60 docs/hermes-setup.md
      ```
      Pass: the "Why does an AI need a brain?" TL;DR, technical overview, and comparison in `README.md`, the multi-CLI `HUMAN_INSTRUCTIONS.md`, and the human quick start in `docs/hermes-setup.md` read in plain everyday words with no stale `develop-hermesTUI` setup instructions.
      Fail: wording feels overly jargony, inaccurate, or still pushes a separate Hermes branch. Note what you want changed under this box.

- [ ] **C2. Approve merging `feature/SIMP-D1-319-hermes-on-develop` into `develop` and cutting over `~/.hermes/config.yaml` to `/home/simplex/projects/simplex_mind`.**
      ```bash
      cd /home/simplex/projects/simplex_mind/.work/SIMP-D1-319/tree
      git log --oneline e83405c..HEAD
      ```
      Pass: commit list shows the 4 reviewed commits (`b549295`..`f5739c5`) cleanly on top of `develop` (`e83405c`), and you are ready for the merge into `develop` plus running `venv/bin/python scripts/hermes_setup.py --apply` from `/home/simplex/projects/simplex_mind` (followed by restarting Hermes from `/home/simplex/projects/simplex_mind`).
      Fail: you want edits on the feature branch before merging into `develop`. Note any requested edits under this box.

---

## Known limits

- Not tested on Windows: `scripts/hermes_setup.py --apply` symlink/junction fallback and `hermes_ingest.py` `%LOCALAPPDATA%\hermes` discovery on native Windows (D2).
- Not tested on macOS: `scripts/hermes_setup.py --apply` and `simplex doctor` on macOS (L3).
- Live `~/.hermes/config.yaml` cutover from `/home/simplex/projects/simplex_mind-hermes` to `/home/simplex/projects/simplex_mind` and retiring/removing the old `simplex_mind-hermes` worktree happen only after you confirm C2 and start a fresh Hermes session in `/home/simplex/projects/simplex_mind`.
- Three non-blocking minor items from `final-review.md` remain for optional later polish: stale `develop-hermesTUI` header notes in `.hermes/skills/*/SKILL.md`, stale docstrings in `tests/test_hermes_{delegate,guards}.py`, and `scripts/hermes_setup.py:417-420` `--remove` edge case on unbootstrapped `HERMES_HOME`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source /home/simplex/projects/simplex_mind/venv/bin/activate` | Puts the brain's Python, `pytest`, `ruff`, and `simplex` on PATH (no spend) |
| `TMPDIR=/tmp python src/simplex_cli/cli.py agents sync --check --repo ...` | Checks Antigravity roles, AGENTS overflow chunk, and Hermes roles are in sync (read-only, no spend) |
| `TMPDIR=/tmp python scripts/hermes_roles.py --check --repo ...` | Checks all 14 `.hermes/agents/*.md` roles match `.claude/agents/` + `.hermes/model_map.json` (read-only, no spend) |
| `TMPDIR=/tmp ruff check src tests scripts` | Runs lint across source, tests, and scripts (read-only, no spend) |
| `TMPDIR=/tmp pytest ...` | Runs focused unit/integration tests (isolated temp DBs and `HERMES_HOME`, no spend) |
| `HERMES_HOME=... python src/utils/agent_skills/doctor.py --root ... --status` | Runs health checks against an isolated `HERMES_HOME` (read-only, no spend) |
| `python scripts/hermes_setup.py --repo ... --hermes-home ... --apply \| --remove` | Wires or unwires Hermes hooks, plugin, and widget in the named `HERMES_HOME` (writes only inside temp `$D/home`, no spend) |

Nothing here writes to live `~/.hermes/` or live databases.
