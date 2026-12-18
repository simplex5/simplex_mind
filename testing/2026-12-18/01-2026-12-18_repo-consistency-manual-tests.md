# Repo consistency — manual tests (SIMP-D1-325)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-18_repo-consistency-manual-tests_reviewed.md`. Ticket SIMP-D1-325 closes only on your marks.

**Verified against:** 21d70afba3309a06bde58f64f9ca8b4aef2935b4
**Covers:** docs/repo_consistency.yaml, src/utils/agent_skills/repo_consistency.py, src/simplex_cli/cli.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/file_sweep.py
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `21d70af` or later.

---

## A. Automated checks, CLI queries, doctor, and non-blocking commit warnings

- [ ] **A1. Focused test suite and ruff pass with zero errors.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      pytest tests/test_repo_consistency.py tests/test_file_sweep.py tests/test_doctor.py tests/test_cli.py tests/test_git_commit.py tests/test_hermes_doctor.py && ruff check .
      ```
      Pass: pytest ends with `passed in` (at least 467 passed, 0 failed) and ruff prints `All checks passed!`. <!-- src: tests/test_repo_consistency.py test_repo_all_tracked_files_classified -->
      Fail: any failed test or ruff lint error. Paste the failing output under this box.

- [ ] **A2. Every tracked file classifies into a role (`simplex files roles`).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files roles --unclassified && simplex files roles --counts | tail -n 1
      ```
      Pass: first line prints `0 unclassified tracked files` and last line matches `Total: ... across 29 role(s); 0 unclassified`. <!-- src: src/utils/agent_skills/repo_consistency.py _cmd_roles -->
      Fail: any unclassified file path listed or a non-zero exit code. Paste the lines under this box.

- [ ] **A3. File-chain query flags a missing partner and clears when both partners are given (`simplex files chains`).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files chains --for AGENTS.md && echo "---" && simplex files chains --for AGENTS.md CLAUDE.md
      ```
      Pass: above `---` prints `[MISSING] instruction-mirrors:` with `missing:  CLAUDE.md`; below `---` prints `[OK] instruction-mirrors:` with no `missing:` line. <!-- src: src/utils/agent_skills/repo_consistency.py _cmd_chains -->
      Fail: missing `[MISSING]` above `---`, missing `[OK]` below `---`, or a `missing:` line still shown when both files are passed. Paste the output under this box.

- [ ] **A4. Full repo consistency audit passes with 0 fail hits and surfaces the `office/src/` warn ratchet (`simplex files audit`).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files audit || echo "FAIL exit=$?"
      ```
      Pass: first line prints `Repo consistency audit: ... tracked files, 0 unclassified, 0 fail, 5 warn, 0 broken chain(s)` followed by 5 `[WARN] office-ui-cli-agnostic` lines in `office/src/`, and no `FAIL exit=` line appears. <!-- src: src/utils/agent_skills/repo_consistency.py _cmd_audit -->
      Expected (do not report): the 5 `[WARN] office-ui-cli-agnostic` lines in `office/src/` are intentional — `office-ui-cli-agnostic` is an active migration ratchet left at `warn` severity until Agent Office is scrubbed in its own ticket.
      Fail: non-zero exit (`FAIL exit=1`), any `[FAIL]` line, any `[UNCLASSIFIED]` line, or any `[BROKEN CHAIN]` line. Paste the output under this box.

- [ ] **A5. `simplex doctor` runs `check_repo_consistency` and reports healthy.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex doctor | grep -E "repo consistency|RESULT:"
      ```
      Pass: prints `[WARN] repo consistency: 5 warn violation(s): office-ui-cli-agnostic (...)` and `RESULT: HEALTHY with ... warning(s)` (no `DEGRADED` or `[FAIL] repo consistency`). <!-- src: src/utils/agent_skills/doctor.py check_repo_consistency -->
      Expected (do not report): `[WARN]` on `repo consistency` reflects the 5 intentional `office-ui-cli-agnostic` warn hits from A4.
      Fail: `[FAIL] repo consistency`, `RESULT: DEGRADED`, or no `repo consistency` line at all. Paste the output under this box.

- [ ] **A6. `git_commit.py commit` warns on a missed file chain and an added consistency-rule line without blocking the commit (isolated temp repo).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c 'import subprocess, sys, tempfile; from pathlib import Path; from types import SimpleNamespace; sys.path.insert(0, "src/utils/agent_skills"); import git_commit; tmp = tempfile.TemporaryDirectory(); root = Path(tmp.name).resolve(); subprocess.run(["git", "init", "-q"], cwd=root, check=True); subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True); subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True); (root / "docs").mkdir(parents=True, exist_ok=True); (root / "docs" / "repo_consistency.yaml").write_text("version: 1\nroles:\n  - name: brain-instructions\n    audience: internal\n    patterns: [AGENTS.md, CLAUDE.md]\n    description: instructions\n  - name: config\n    audience: internal\n    patterns: [docs/repo_consistency.yaml]\n    description: config\noverrides: {}\nrules:\n  - id: no-subconscious-refs\n    description: retired term\n    severity: fail\n    pattern: \"\\\\bsubconscious\\\\b\"\n    ignore_case: true\n    roles: [brain-instructions]\nchains:\n  - id: instruction-mirrors\n    description: mirror\n    when_changed: [AGENTS.md]\n    check_also: [CLAUDE.md]\n    symmetric: true\n", encoding="utf-8"); (root / "AGENTS.md").write_text("# agents\n", encoding="utf-8"); (root / "CLAUDE.md").write_text("# claude\n", encoding="utf-8"); subprocess.run(["git", "add", "-A"], cwd=root, check=True); subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=root, check=True); (root / "AGENTS.md").write_text("# agents\nsubconscious leftover\n", encoding="utf-8"); git_commit._PROJECT_ROOT = root; git_commit._file_gate = lambda added: []; git_commit.cmd_commit(SimpleNamespace(message="probe commit", paths=["AGENTS.md"])); log = subprocess.run(["git", "log", "-1", "--pretty=%s"], cwd=root, capture_output=True, text=True, check=True).stdout.strip(); print(f"LAST_COMMIT={log}"); tmp.cleanup()'
      ```
      Pass: output prints `[git_commit] WARN chain (instruction-mirrors): AGENTS.md changed without partner(s): CLAUDE.md`, `[git_commit] WARN consistency (no-subconscious-refs, fail): AGENTS.md:2 - retired term`, `[git_commit] Committed:`, and `LAST_COMMIT=probe commit`. <!-- src: src/utils/agent_skills/git_commit.py _consistency_warnings -->
      Fail: command exits non-zero, either `WARN` line is missing, or `LAST_COMMIT=probe commit` does not appear. Paste the output under this box.

---

## B. Review the initial configuration (for you)

- [ ] **B1. Review `docs/repo_consistency.yaml` roles, rules, and 8 file chains.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files chains && echo "---" && simplex files roles --counts
      ```
      Pass: the 29 role buckets, 3 rules (`no-subconscious-refs`, `dashboard-ui-cli-agnostic`, `office-ui-cli-agnostic`), and 8 file chains match how you want `simplex_mind` tracked (note any rules or chains you want added or changed under this box). <!-- src: docs/repo_consistency.yaml chains -->
      Fail: a role bucket, rule scope, or file chain looks wrong or missing for your workflow. Write what to change under this box.

---

## Known limits

- Accepted limit (SIMP-D1-325 F6): Minor 2 (`repo_consistency.py:635-651`): `_make_prefilter` runs on raw text before comment stripping when `skip_comments=True`, so a future multi-token rule split by an inline block comment (`foo/*c*/bar`) would be skipped; keeps `doctor_stop` fast and no current rule uses comment-split tokens.
- Not tested on Windows: cross-platform `git ls-files` path normalization and CRLF checkout behavior on native Windows / Git Bash (covered by unit test `test_scan_rules_crlf_dollar_anchor` on Linux, not live Windows CI yet).
- Not tested on macOS: live `simplex ci` run on macOS.
- `office/src/` still carries 5 `Claude` UI strings surfaced as `warn` hits by `office-ui-cli-agnostic`; scrubbing Agent Office is separate work.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window (no spend) |
| `simplex files roles --counts` | Lists tracked file counts by role and audience (no spend) |
| `simplex files roles --unclassified` | Lists any tracked files matching no role rule (no spend) |
| `simplex files chains --for <paths>` | Checks which file chains are triggered or missing partners for given paths (no spend) |
| `simplex files audit` | Runs full role, consistency-rule, and broken-chain audit; exit 1 on fail/unclassified (no spend) |
| `simplex doctor` | Runs all 41 brain health checks including `repo consistency` (no spend) |

Nothing here writes anything to the live repo; A6 writes only inside a temporary folder created by `tempfile.TemporaryDirectory()` and deletes it before exiting.
