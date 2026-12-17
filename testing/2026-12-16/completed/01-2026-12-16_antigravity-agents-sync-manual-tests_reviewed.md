> Waived by the user on 2026-12-17: "we'll skip the checklist" / "a". No box ticked; A1-A5 passed in automated pass (runner marks recorded) and live subagent delegation was dogfooded via implementer-m and code-reviewer-m during SIMP-D2-276.

# Antigravity agents sync - manual tests (SIMP-D2-272)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-16_antigravity-agents-sync-manual-tests_reviewed.md`. Ticket SIMP-D2-272 closes only on your marks.

**Verified against:** dfd16fbc5546e8928809d0705d6e13729bec2497
**Covers:** src/utils/agent_skills/antigravity_agents.py, src/utils/agent_skills/project_relay/generator.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/doctor.py, src/simplex_cli/cli.py, .agents/model_map.json
**Branch under test:** develop - this check is only valid on a checkout that carries the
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `dfd16fb` or later.

---

## A. Sync CLI, tiers, guards and tests

- [ ] **A1. Antigravity agent generator and guard tests pass.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && pytest tests/test_antigravity_agents.py tests/test_commit_guard.py tests/test_doctor.py tests/test_project_generator.py
      ```
      Pass: final summary prints `passed in` with `0` failures (10 tests in `test_antigravity_agents.py` plus commit guard, doctor, and project generator tests). <!-- src: tests/test_antigravity_agents.py -->
      Fail: any `FAILED` or `ERROR` line. Paste the failure block under this box.

- [ ] **A2. `simplex agents sync --check` confirms all 20 brain roles match `.claude/agents/` and `.agents/model_map.json`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && simplex agents sync --check
      ```
      Pass: prints `OK 20 Antigravity brain agent(s) in sync with .claude/agents/ and .agents/model_map.json` and exits 0. <!-- src: src/utils/agent_skills/antigravity_agents.py main -->
      Fail: prints `MISSING`, `DRIFTED`, `EXTRA`, or `ERROR`, or exits non-zero.

- [ ] **A3. Drift detection fails before `simplex agents sync` and passes after (runs in a disposable temp copy, never touches live files).**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-272/check-drift && rm -rf "${D:?}" && mkdir -p "$D/.claude" "$D/.agents" && cp -r .claude/agents "$D/.claude/agents" && cp .agents/model_map.json "$D/.agents/model_map.json" && cp -r .agents/agents "$D/.agents/agents" && rm -f "$D/.agents/agents/scribe.md" && (simplex agents sync --check --repo "$D" && echo "UNEXPECTED_PASS" || echo "BEFORE:DRIFT_DETECTED") && simplex agents sync --repo "$D" && simplex agents sync --check --repo "$D" && rm -rf "${D:?}"
      ```
      Pass: prints `MISSING (1): scribe.md`, `BEFORE:DRIFT_DETECTED`, `OK synced 20 Antigravity brain agent(s) to .agents/agents/ (written: 1, unchanged: 19, removed: 0)`, and `OK 20 Antigravity brain agent(s) in sync with .claude/agents/ and .agents/model_map.json`. <!-- src: src/utils/agent_skills/antigravity_agents.py main -->
      Fail: prints `UNEXPECTED_PASS`, fails to restore `scribe.md`, or leaves `$D` behind.

- [ ] **A4. Spot-check that generated brain roles carry your saved tiers.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && python - <<'PY'
      import pathlib, yaml
      checks = {
          ".agents/agents/implementer-l.md": "inherit",
          ".agents/agents/implementer-m.md": "flash",
          ".agents/agents/implementer-s.md": "flash_lite",
          ".agents/agents/scribe.md": "flash_lite",
          ".agents/agents/<host>.md": "inherit",
      }
      for rel, want in checks.items():
          head = pathlib.Path(rel).read_text(encoding="utf-8").split("\n---\n", 1)[0].removeprefix("---\n")
          got = yaml.safe_load(head)["model"]
          print(f"{rel} -> {got}")
          assert got == want, f"{rel}: got {got!r}, want {want!r}"
      print("ALL_MATCH")
      PY
      ```
      Pass: prints each role with its expected tier (`implementer-l` `inherit`, `implementer-m` `flash`, `implementer-s` `flash_lite`, `scribe` `flash_lite`, `<host>` `inherit`) followed by `ALL_MATCH`. <!-- src: .agents/model_map.json -->
      Fail: `AssertionError` or wrong tier printed.

- [ ] **A5. Doctor confirms all 8 generated path patterns (including `.agents/agents/*--*.md` and `.agents/model_map.local.json`) are ignored by `.gitignore`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && simplex doctor | grep "generated paths ignored"
      ```
      Pass: prints `[ OK ] generated paths ignored: 8 generated path patterns ignored by .gitignore`. <!-- src: src/utils/agent_skills/doctor.py check_generated_ignored -->
      Fail: prints `[WARN]` or `[FAIL]`, or reports fewer than `8`.

---

## B. Live Antigravity CLI check (for you)

- [ ] **B1. Confirm your generated `.agents/agents/*.md` subagents are usable in a fresh Antigravity CLI session.**
      In a fresh `agy` session opened in `H:\projects\simplex_mind`, ask Antigravity to run a quick read-only delegation to `scribe` or `implementer-s` (or check `/agents` while a subagent runs), and confirm it launches without hanging on tool validation and uses the expected model tier (`flash_lite` = Gemini 3.5 Flash-Lite for `scribe`/`implementer-s`, `flash` = Gemini 4 Hydrogen High for `implementer-m`, `inherit` = your `/model` for `implementer-l`).
      Pass: delegated subagent starts, runs tools cleanly without hanging, and completes on the configured tier.
      Fail: subagent fails to resolve by name, hangs on an unmapped tool, or runs on the wrong tier.
      Expected (do not report): running `agy agents` from the shell prints nothing for these roles because `mainAgent: false` keeps them subagent-only (not top-level session agents).

---

## Known limits

- Not tested on macOS or Linux: this checklist was authored and run on Windows (D2); cross-OS CI is verified by `simplex ci` and unit tests (`tests/test_antigravity_agents.py`).
- Antigravity `.agents/agents/*.md` frontmatter only accepts tier tokens (`inherit`, `flash`, `flash_lite`, `pro`) and has no `effort:` field; pinning exact Gemini 4 model+effort IDs per worker is only possible in `/swarm` or headless `agy -p --model <id>`.
- Local `<project>--<role>` overrides live in git-ignored `.agents/model_map.local.json` per machine, so fresh clones fall back to `.agents/model_map.json`'s `project_default_rules` until local overrides are set there.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and `pytest` on PATH for this Git Bash window (no spend) |
| `simplex agents sync [--check]` | Regenerates `.agents/agents/*.md` brain roles from `.claude/agents/*.md` + `.agents/model_map.json`; `--check` verifies without writing (no spend) |
| `simplex doctor` | Runs the 51 brain health checks including `.gitignore` coverage for generated paths (no spend) |
| `pytest tests/test_antigravity_agents.py ...` | Runs the unit and repo-sync tests (no spend) |
| Fresh `agy` session subagent test (B1) | Spawns one real Antigravity subagent (spends minimal Antigravity quota) |

Nothing here writes anything unless a step says so.
