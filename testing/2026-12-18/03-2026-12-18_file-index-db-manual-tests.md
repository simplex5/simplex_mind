# File index db — manual tests (SIMP-D1-326)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-12-18_file-index-db-manual-tests_reviewed.md`. Ticket SIMP-D1-326 closes only on your marks.

**Verified against:** 3ac70a808a12f7c81fedcaf0f9e4cb6fcbf3c2c9
**Covers:** src/utils/agent_skills/file_index.py, src/utils/agent_skills/repo_consistency.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/git_commit.py, src/utils/agent_skills/doctor.py, src/utils/agent_skills/rule_guard.py, src/simplex_cli/cli.py, docs/repo_consistency.yaml
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python ...` (at a Claude Code prompt, prefix with `! `).
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `3ac70a8` or later.

---

## A. Per-file index DB, queries, self-healing, hooks, and doctor

- [ ] **A1. Incremental sync builds `database/file_index.db` and `simplex doctor` reports `file index` and `db integrity` OK.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files sync && simplex doctor | grep -E "file index|db integrity"
      ```
      Pass: first line starts with `File index synced: ` (`<!-- src: file_index.py _cmd_sync -->`), followed by `[ OK ] file index:` (`<!-- src: doctor.py check_file_index -->`) and `[ OK ] db integrity:` (`<!-- src: doctor.py check_db_integrity -->`).
      Fail: sync exits non-zero, `file index` prints `[WARN]` or `[FAIL]`, or `db integrity` prints `[FAIL]`. Paste the output under this box.

- [ ] **A2. Critical-tag query `claude-ref` finds `tests/fixtures/readiness-project/CLAUDE.md.ref` (filename-only match).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files query --tag claude-ref --no-sync | grep -F "tests/fixtures/readiness-project/CLAUDE.md.ref"
      ```
      Pass: prints `tests/fixtures/readiness-project/CLAUDE.md.ref  [tests | auto]  tags: claude,claude-ref` (`<!-- src: file_index.py _cmd_query -->`).
      Fail: empty output or non-zero exit from `grep`. Paste the output under this box.

- [ ] **A3. Manual tags survive `simplex files sync --force` and remove cleanly (isolated temp DB).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-326/check-a3
      rm -rf "${D:?}" && mkdir -p "$D"
      simplex files sync --db "$D/idx.db" >/dev/null
      BEFORE=$(simplex files query --tag checklist-smoke --no-sync --db "$D/idx.db" | grep -c "^README.md  ")
      simplex files tag README.md --add checklist-smoke --db "$D/idx.db" >/dev/null
      simplex files sync --force --db "$D/idx.db" >/dev/null
      AFTER_SYNC=$(simplex files query --tag checklist-smoke --no-sync --db "$D/idx.db" | grep -c "^README.md  ")
      simplex files tag README.md --remove checklist-smoke --db "$D/idx.db" >/dev/null
      AFTER_REMOVE=$(simplex files query --tag checklist-smoke --no-sync --db "$D/idx.db" | grep -c "^README.md  ")
      rm -rf "${D:?}"
      echo "BEFORE=$BEFORE AFTER_SYNC=$AFTER_SYNC AFTER_REMOVE=$AFTER_REMOVE"
      ```
      Pass: prints `BEFORE=0 AFTER_SYNC=1 AFTER_REMOVE=0` (`<!-- src: file_index.py _cmd_query -->`, `<!-- src: file_index.py _cmd_tag -->`).
      Fail: `AFTER_SYNC` is `0` (manual tag wiped by force sync) or `AFTER_REMOVE` is non-zero. Paste the line under this box.

- [ ] **A4. `simplex files summarize --dry-run` previews eligible files with zero spend and does not create a missing DB.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-326/check-a4
      rm -rf "${D:?}" && mkdir -p "$D"
      OUT=$(simplex files summarize --role brain-cli --limit 2 --dry-run --db "$D/dry.db")
      EXISTS=$([ -e "$D/dry.db" ] && echo yes || echo no)
      rm -rf "${D:?}"
      printf '%s\nDB_EXISTS_AFTER=%s\n' "$OUT" "$EXISTS"
      ```
      Pass: prints `Dry run: 2 file(s) would be summarized (0 already llm-summarized skipped)` (`<!-- src: file_index.py _cmd_summarize -->`), lists 2 files under `src/simplex_cli/`, and ends with `DB_EXISTS_AFTER=no`.
      Fail: prints an error, selects 0 files, or prints `DB_EXISTS_AFTER=yes`. Paste the output under this box.

- [ ] **A5. Corrupt `database/file_index.db` self-heals on `simplex files sync` (isolated temp DB).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && D=.work/SIMP-D1-326/check-a5
      rm -rf "${D:?}" && mkdir -p "$D"
      printf 'not a sqlite database' > "$D/corrupt.db"
      BEFORE=$(python -c "import sys; from pathlib import Path; sys.path.insert(0, 'src/utils/agent_skills'); import file_index; print(file_index.index_health(Path('.'), db_path=Path('$D/corrupt.db'))['status'])")
      SYNC_LINE=$(simplex files sync --db "$D/corrupt.db")
      AFTER=$(python -c "import sys; from pathlib import Path; sys.path.insert(0, 'src/utils/agent_skills'); import file_index; print(file_index.index_health(Path('.'), db_path=Path('$D/corrupt.db'))['status'])")
      rm -rf "${D:?}"
      printf 'BEFORE=%s\n%s\nAFTER=%s\n' "$BEFORE" "$SYNC_LINE" "$AFTER"
      ```
      Pass: prints `BEFORE=stale`, a line starting with `File index synced: `, and `AFTER=ok` (`<!-- src: file_index.py index_health -->`, `<!-- src: file_index.py _cmd_sync -->`).
      Fail: crashes with a SQLite traceback or `AFTER` is not `ok`. Paste the output under this box.

- [ ] **A6. SessionStart hook (`session_digest.py --hook`) refreshes `database/file_index.db` fail-open and emits valid hook JSON.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      python -c "import json, subprocess, sys; from pathlib import Path; sys.path.insert(0, 'src/utils/agent_skills'); import file_index; r = subprocess.run([sys.executable, 'src/utils/agent_skills/memory/session_digest.py', '--hook'], input=json.dumps({'session_id': 'checklist-a6', 'source': 'startup'}), text=True, capture_output=True, check=True); env = json.loads(r.stdout); ev = env['hookSpecificOutput']['hookEventName']; st = file_index.index_health(Path('.'))['status']; print(f'HOOK_JSON=ok EVENT={ev} DB_STATUS={st}')"
      ```
      Pass: prints `HOOK_JSON=ok EVENT=SessionStart DB_STATUS=ok` (`<!-- src: session_digest.py main -->`, `<!-- src: file_index.py index_health -->`).
      Fail: non-zero exit, invalid JSON stdout, or `DB_STATUS` is not `ok`. Paste the output under this box.

- [ ] **A7. Focused automated test suite passes for file index, doctor, hooks, commit audit, rule guard, and agent sync.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      TMPDIR=/tmp pytest -n auto tests/test_file_index.py tests/test_doctor.py tests/test_session_digest.py tests/test_git_commit.py tests/test_rule_guard.py tests/test_repo_consistency.py tests/test_antigravity_agents.py
      ```
      Pass: exits 0 and ends with `555 passed in ` (or more) with no failures (`<!-- src: tests/test_file_index.py -->`).
      Fail: any failed or errored test. Paste the summary line under this box.

---

## B. On-demand LLM summarization (manual spend)

- [ ] **B1. Live `simplex files summarize` calls your configured headless CLI backend on one file and stores an `llm` summary (SPENDS MONEY).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate
      simplex files summarize --path src/simplex_cli/cli.py --limit 1 && simplex files query --summary-source llm --no-sync | grep -F "src/simplex_cli/cli.py"
      ```
      Pass: prints `Summarized 1/1 file(s) via ` (`<!-- src: file_index.py _cmd_summarize -->`) followed by a line starting with `src/simplex_cli/cli.py  [brain-cli | llm]` (`<!-- src: file_index.py _cmd_query -->`).
      Fail: `0/1 file(s)` summarized, backend error, or `cli.py` still shows `[brain-cli | auto]`. Paste the output under this box.
      Expected — do not report: this step calls your configured headless CLI (`claude`, `agy`, `hermes`, or `codex`) once for a single file and spends a small amount of model tokens; skip or mark if you do not want to spend tokens right now.

---

## Known limits

- Not tested on Windows: `venv/Scripts/activate`, Git Bash / PowerShell command paths, and Windows file-lock unlink behavior during corrupt-DB self-heal.
- Not tested on macOS: macOS shell paths and `simplex ci` local status reporting on macOS.
- Accepted limit from Piece 1 review (`tests/conftest.py:64-71`): dotted `utils.agent_skills.file_index` import is only patched in `conftest.py` if already imported (0 dotted imports exist in the repo).
- Accepted limit from final review (`file_index.py:364-374, 607-619`): `critical_terms` regexes with hex/unicode/octal uppercase escapes (`\x41`, `\u0041`) under `ignore_case: true` or leading `]` in `[...]` inside top-level alternations are not normalized by the fast prefilter (0 of 23 current `critical_terms` entries use them).

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window |
| `simplex files sync [--force] [--json]` | Builds or incrementally refreshes local `database/file_index.db` (zero spend) |
| `simplex files query [--tag TAG ...] [--role ROLE] [--search TEXT] [--no-sync]` | Queries indexed files, summaries, and tags (zero spend) |
| `simplex files tag <path> [--add TAG ...] [--remove TAG ...]` | Adds or removes persistent manual tags on an indexed file (zero spend) |
| `simplex files summarize [--path ...] [--role ...] [--limit N] [--dry-run]` | On-demand headless LLM summarization (**SPENDS MONEY** without `--dry-run`; rule 320) |
| `simplex doctor` | Runs all 42 brain health checks including `file index` and `db integrity` (zero spend) |

Nothing here modifies tracked git files; `simplex files sync` / `summarize` only update local gitignored `database/file_index.db`.
