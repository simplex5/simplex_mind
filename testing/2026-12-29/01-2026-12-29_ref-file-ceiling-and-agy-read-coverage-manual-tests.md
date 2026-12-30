# Ref file ceiling and agy read coverage — manual tests (SIMP-D1-343)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-29_ref-file-ceiling-and-agy-read-coverage-manual-tests_reviewed.md`. Ticket SIMP-D1-343 closes only on your marks.

**Verified against:** 5fe6893e08a46e5d3eacac3f5af64ebf962c334d
**Covers:** src/utils/agent_skills/evidence_capture.py,src/utils/agent_skills/antigravity_hooks.py,src/utils/agent_skills/doctor.py,src/simplex_cli/cli.py,docs/rules/120-projects.md
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python ...`.
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `5fe6893e` or later.

---

## A. Automated and isolated checks

- [ ] **A1. Focused pytest suite and ruff pass for all changed modules.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && pytest tests/test_evidence_capture.py tests/test_antigravity_hooks.py tests/test_doctor.py tests/test_cli.py && ruff check src tests
      ```
      Pass: Output contains `459 passed in` and ends with `All checks passed!` <!-- src: tests/test_evidence_capture.py, tests/test_antigravity_hooks.py, tests/test_doctor.py, tests/test_cli.py -->.
      Fail: Any test fails, fewer than 459 pass, or `ruff` reports lint errors. Paste the failing output under this box.

- [ ] **A2. `simplex doctor` runs the new `ref file sizes` check on this checkout.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex doctor | grep -F "ref file sizes:"
      ```
      Pass: Prints a line starting `[ OK ] ref file sizes:` and containing `all within 46,080 B / 800 lines` (or `[WARN] ref file sizes:` if you intentionally added an oversized ref file) <!-- src: src/utils/agent_skills/doctor.py check_ref_file_size -->.
      Fail: Prints nothing (check missing) or prints a traceback / `[FAIL]`. Paste the output under this box.

- [ ] **A3. `doctor.check_ref_file_size` warns when a registered project's `ref_file` exceeds 46,080 B or 800 lines (isolated temp directory).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import tempfile
      from pathlib import Path
      import sys
      sys.path.insert(0, "src/utils/agent_skills")
      import doctor
      with tempfile.TemporaryDirectory() as td:
          root = Path(td)
          proj = root / "bigproj"
          proj.mkdir()
          (proj / "AGENTS.md.ref").write_bytes(b"a" * 46081)
          (root / "projects.yaml").write_text(f"machine: D1\nprojects:\n  bigproj:\n    path: {proj}\n    ref_file: AGENTS.md.ref\n    ticket_prefix: BIG\n", encoding="utf-8")
          res = doctor.check_ref_file_size(root)
          assert res["level"] == doctor.WARN, res
          assert "bigproj (AGENTS.md.ref: 46,081 B / 1 lines)" in res["detail"], res
          assert "docs/code-map.md" in res["remedy"], res
          print("PASS:", res["level"], res["detail"])
      '
      ```
      Pass: Prints `PASS: warn bigproj (AGENTS.md.ref: 46,081 B / 1 lines)` <!-- src: src/utils/agent_skills/doctor.py check_ref_file_size -->.
      Fail: AssertionError or prints `OK` for a 46,081-byte ref file. Paste the output under this box.

- [ ] **A4. `simplex project add` ref template and `docs/rules/120-projects.md` carry the 46,080 B / 800-line ceiling and `docs/code-map.md` split guidance.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      from pathlib import Path
      import sys
      sys.path.insert(0, "src")
      from simplex_cli import cli
      tpl = cli._REF_TEMPLATE.format(name="demo", path="/tmp/demo", prefix="DEM", branch="main")
      rule = Path("docs/rules/120-projects.md").read_text(encoding="utf-8")
      assert tpl.startswith("# demo: project reference\n\n")
      assert "46,080" in tpl and "800 lines" in tpl and "docs/code-map.md" in tpl
      assert "46,080" in rule and "800 lines" in rule and "docs/code-map.md" in rule and "ref file sizes" in rule
      print("PASS: template and rule 120 both carry ceiling and docs/code-map.md guidance")
      '
      ```
      Pass: Prints `PASS: template and rule 120 both carry ceiling and docs/code-map.md guidance` <!-- src: src/simplex_cli/cli.py _REF_TEMPLATE, docs/rules/120-projects.md -->.
      Fail: AssertionError because ceiling or `docs/code-map.md` guidance is missing. Paste the output under this box.

- [ ] **A5. Antigravity `PostToolUse` `read_file` rejects an oversized parameterless read and clears `REF_FILE_HOOK` only after chunked continuation covers the full file (isolated temp `hooks.db`).**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import sqlite3, tempfile
      from pathlib import Path
      import sys
      sys.path.insert(0, "src/utils/agent_skills")
      import antigravity_hooks as agy_hooks
      import evidence_capture
      from memory import hook_state
      with tempfile.TemporaryDirectory() as td:
          tmp = Path(td)
          hook_state.DB_PATH = tmp / "hooks.db"
          ref = tmp / "AGENTS.md.ref"
          # 60,000 bytes across 600 lines (exceeds 46,080 B cap, under 800 L cap)
          ref.write_text(("x" * 99 + "\n") * 600, encoding="utf-8")
          sid = "check-a5"
          hook_state.set_state(hook_state.REF_FILE_HOOK, sid, {"mode": "read", "path": ref.as_posix(), "lines": 600, "read_at": None})
          # Capture child script payload via real PostToolUse enrichment + evidence_capture.main
          orig_run = agy_hooks._run_script
          import io, json
          def inline_run(script_rel, stdin_payload, *a, **kw):
              if script_rel == "evidence_capture.py":
                  orig_stdin = sys.stdin
                  try:
                      sys.stdin = type("S", (), {"buffer": io.BytesIO(json.dumps(stdin_payload).encode())})()
                      evidence_capture._HOOK_INPUT = None
                      evidence_capture.main()
                  finally:
                      sys.stdin = orig_stdin
              return {}
          agy_hooks._run_script = inline_run
          try:
              # Chunk 1: parameterless read (capped at 46,080 B) -> must NOT clear REF_FILE_HOOK
              agy_hooks.handle_event("PostToolUse", {"conversationId": sid, "cwd": str(tmp), "toolCall": {"name": "read_file", "args": {"Path": str(ref)}}, "result": "Partial read (lines 1-600 of 600). Showing bytes 0-46080 of 60000 in this line range, truncated at the 46080-byte limit."})
              st1 = hook_state.get_state(hook_state.REF_FILE_HOOK, sid)
              con = sqlite3.connect(hook_state.DB_PATH)
              cov1 = con.execute("SELECT hook FROM hook_session_state WHERE session_id = ? AND hook LIKE ?", (sid, "read_coverage:%")).fetchall()
              con.close()
              assert st1["read_at"] is None and len(cov1) == 1, (st1, cov1)
              # Chunk 2: ByteOffset=46080 -> completes [0, 60000) -> clears REF_FILE_HOOK and deletes coverage row
              agy_hooks.handle_event("PostToolUse", {"conversationId": sid, "cwd": str(tmp), "toolCall": {"name": "read_file", "args": {"Path": str(ref), "ByteOffset": 46080}}, "result": "Showing lines 461-600 of 600\n"})
              st2 = hook_state.get_state(hook_state.REF_FILE_HOOK, sid)
              con = sqlite3.connect(hook_state.DB_PATH)
              cov2 = con.execute("SELECT hook FROM hook_session_state WHERE session_id = ? AND hook LIKE ?", (sid, "read_coverage:%")).fetchall()
              con.close()
              assert st2["read_at"] is not None and len(cov2) == 0, (st2, cov2)
              print("PASS: chunk1 unread (cov=1) -> chunk2 cleared (read_at=" + st2["read_at"] + ", cov=0)")
          finally:
              agy_hooks._run_script = orig_run
      '
      ```
      Pass: Prints `PASS: chunk1 unread (cov=1) -> chunk2 cleared (read_at=<UTC timestamp>, cov=0)` <!-- src: src/utils/agent_skills/antigravity_hooks.py _handle_post_tool_use, src/utils/agent_skills/evidence_capture.py _covers_whole_file -->.
      Fail: AssertionError because chunk 1 falsely marked `read_at`, or chunk 2 failed to clear `REF_FILE_HOOK` / delete its `read_coverage:` row. Paste the output under this box.

---

## B. Live check (for you)

- [ ] **B1. Review the new `ref file sizes` doctor output and rule 120 wording.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex doctor | grep -F "ref file sizes:"
      ```
      Also skim `docs/rules/120-projects.md` under `## Ref files` to confirm the 46,080 B / 800-line ceiling and `docs/code-map.md` guidance match what you want across future projects.
      Pass: `simplex doctor` reports `[ OK ] ref file sizes:` for your registered projects and the rule 120 wording matches your intent <!-- src: src/utils/agent_skills/doctor.py check_ref_file_size, docs/rules/120-projects.md -->.
      Fail: Unexpected warning on a project you expected to pass, or rule wording needs adjustment. Paste notes under this box.

---

## Known limits

- Not tested on Windows or macOS: this checklist was authored and verified on Linux; Windows (`venv/Scripts/activate`) and macOS checks require checklists authored on those OSes.
- `rule_guard.py` `deny_reason()` still tells agents to read rule files with "no offset or limit" (accepted limit: all 14 rule files under `docs/rules/` are currently under 10 KB / 150 lines, far below the 46,080 B / 800-line cap).
- Pre-existing `tests/test_hermes_roles.py` failures (2 tests when generated `<project>--*` role files exist) are tracked separately under `SIMP-D1-342` and are not covered by A1.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window (no spend) |
| `pytest tests/test_evidence_capture.py tests/test_antigravity_hooks.py tests/test_doctor.py tests/test_cli.py` | Runs the 459 focused unit and end-to-end tests for SIMP-D1-343 (no spend) |
| `ruff check src tests` | Lints `src/` and `tests/` (no spend) |
| `simplex doctor` | Runs all 44 brain health checks including `ref file sizes` (no spend) |

Nothing here writes anything unless a step says so.
