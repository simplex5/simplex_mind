# Hermes write boundary guard — manual tests (SIMP-D1-344)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `02-2026-12-29_hermes-write-boundary-guard-manual-tests_reviewed.md`. Ticket SIMP-D1-344 closes only on your marks.

**Verified against:** cbd76eac1edb590a63d95f94cace64b4b1d0be0d
**Covers:** src/utils/agent_skills/hermes_bridge/write_boundary_adapter.py,src/utils/agent_skills/hermes_bridge/bridge.py,src/utils/agent_skills/hermes_bridge/guard_calls.py,src/utils/agent_skills/hermes_bridge/session_digest_adapter.py,src/utils/agent_skills/hermes_bridge/wiring.py,src/utils/agent_skills/hermes_agents.py,docs/HERMES-GAPS.md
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `cbd76eac` or later.

---

## A. Automated and isolated checks

- [ ] **A1. Focused Hermes guard/wiring/doctor/setup pytest suite and ruff pass.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && pytest tests/test_hermes_write_boundary.py tests/test_hermes_guards.py tests/test_hermes_wiring.py tests/test_hermes_bridge.py tests/test_hermes_doctor.py tests/test_hermes_setup.py && ruff check src tests
      ```
      Pass: Output contains `463 passed in` (or `462 passed, 1 skipped in` when `node` is not on `PATH`) and ends with `All checks passed!` <!-- src: tests/test_hermes_write_boundary.py, tests/test_hermes_guards.py, tests/test_hermes_wiring.py, tests/test_hermes_bridge.py, tests/test_hermes_doctor.py, tests/test_hermes_setup.py -->.
      Fail: Any test fails, fewer than 462 pass, or `ruff` reports lint errors. Paste the failing output under this box.

- [ ] **A2. `simplex doctor` reports `hermes hooks` OK with 20 entries including `write-boundary`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex doctor | grep -F "hermes hooks:"
      ```
      Pass: Prints a line starting `[ OK ] hermes hooks: 20 entries as wiring.py lists them:` and containing `write-boundary` <!-- src: src/utils/agent_skills/hermes_bridge/wiring.py HOOKS, src/utils/agent_skills/hermes_bridge/doctor_checks.py check_hermes -->.
      Fail: Prints `[FAIL] hermes hooks:` (run `venv/bin/python scripts/hermes_setup.py --apply` first if not yet applied on this machine) or omits `write-boundary`. Paste the output under this box.

- [ ] **A3. Isolated `write_boundary_adapter` blocks a delegated `code-reviewer-m` child writing outside `.work/` (including spoofed `workdir`) and allows writes inside `.work/`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import contextlib, io, json, os, sqlite3, sys, tempfile
      from pathlib import Path
      sys.path.insert(0, "src/utils/agent_skills/hermes_bridge")
      import bridge, write_boundary_adapter
      with tempfile.TemporaryDirectory() as td:
          tmp = Path(td)
          old_db = bridge.hook_state.DB_PATH
          old_home = os.environ.get("HERMES_HOME")
          bridge.hook_state.DB_PATH = tmp / "hooks.db"
          hhome = tmp / "hermes"
          hhome.mkdir()
          os.environ["HERMES_HOME"] = str(hhome)
          con = sqlite3.connect(hhome / "state.db")
          con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
          con.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT)")
          con.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", ("child-a3", "subagent", "parent-a3", str(tmp)))
          con.execute("INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)", ("child-a3", "user", "CONTEXT:\n[role: code-reviewer-m]\nReview"))
          con.commit()
          con.close()
          def call(args):
              payload = {"hook_event_name": "pre_tool_call", "tool_name": "write_file", "tool_input": args, "session_id": "child-a3", "cwd": str(tmp)}
              orig = sys.stdin
              buf = io.StringIO()
              try:
                  sys.stdin = type("S", (), {"buffer": io.BytesIO(json.dumps(payload).encode())})()
                  with contextlib.redirect_stdout(buf):
                      write_boundary_adapter.main()
              finally:
                  sys.stdin = orig
              txt = buf.getvalue().strip()
              return json.loads(txt) if txt else None
          try:
              work_dir = Path.cwd() / ".work" / "SIMP-D1-344"
              bad = call({"path": "evil.py", "workdir": str(work_dir), "content": "x"})
              good = call({"path": str(work_dir / "check-a3.md"), "content": "ok"})
              assert bad and bad["action"] == "block" and "outside-scratch" in bad["message"], bad
              assert good is None, good
              print("PASS: spoofed-workdir write blocked; .work write allowed")
          finally:
              bridge.hook_state.DB_PATH = old_db
              if old_home is None:
                  os.environ.pop("HERMES_HOME", None)
              else:
                  os.environ["HERMES_HOME"] = old_home
      '
      ```
      Pass: Prints `PASS: spoofed-workdir write blocked; .work write allowed` <!-- src: src/utils/agent_skills/hermes_bridge/write_boundary_adapter.py guard_call -->.
      Fail: AssertionError because the spoofed write was allowed or the `.work/` write was blocked. Paste the output under this box.

- [ ] **A4. Synced `.hermes/agents/*.md` bodies no longer mark scratch-folder write-boundary sentences `(Claude Code only)`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      from pathlib import Path
      for name in ("code-reviewer-m", "code-reviewer-l", "rechecker", "researcher", "verifier"):
          text = (Path(".hermes/agents") / f"{name}.md").read_text(encoding="utf-8")
          for line in text.splitlines():
              if "outside" in line and "scratch" in line:
                  assert "(Claude Code only)" not in line, (name, line)
      assert "`NotebookEdit` is withheld too (Claude Code only)." in Path(".hermes/agents/verifier.md").read_text(encoding="utf-8")
      assert "you have no Skill tool (Claude Code only)" in Path(".hermes/agents/scribe.md").read_text(encoding="utf-8")
      print("PASS: Hermes read-only role bodies reflect active write-boundary guard")
      '
      ```
      Pass: Prints `PASS: Hermes read-only role bodies reflect active write-boundary guard` <!-- src: src/utils/agent_skills/hermes_agents.py SENTENCES -->.
      Fail: AssertionError because a stale `(Claude Code only)` tag remains on a scratch-folder line or a Claude-only tag was removed. Paste the output under this box.

---

## B. Live check and cross-machine step (for you)

- [ ] **B1. Confirm `hermes hooks` on this machine and note the cross-machine apply step.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && simplex doctor | grep -F "hermes hooks:"
      ```
      Note: `~/.hermes/config.yaml` on this machine (D1) has already been updated via `venv/bin/python scripts/hermes_setup.py --apply`. On any other machine with Hermes wired, run `venv/bin/python scripts/hermes_setup.py --apply` after pulling `develop`.
      Pass: Prints `[ OK ] hermes hooks: 20 entries as wiring.py lists them:` including `write-boundary` <!-- src: src/utils/agent_skills/hermes_bridge/doctor_checks.py check_hermes -->.
      Fail: Reports `[FAIL]` or fewer than 20 entries. Paste the output under this box.

---

## Known limits

- Not tested on Windows or macOS: this checklist was authored and verified on Linux; Windows (`venv/Scripts/activate`) and macOS checks require checklists authored on those OSes.
- `write_boundary_adapter.py` enforces `write_file` and `patch` only (matching Claude Code's documented guardrail boundary); `terminal`/`execute_code` writes, `Skill` rules, and Claude Code's report-filename (`report*`/`summary*`...) restrictions remain unguarded on Hermes (`docs/HERMES-GAPS.md`).
- Live end-to-end Hermes TUI subagent delegation (`hermes` spawning `code-reviewer-m`) was not executed during the agent pass (verified via isolated hook replay in A3 and 24 hermetic unit/integration tests in A1).
- Pre-existing `tests/test_hermes_roles.py` failures (2 tests when generated `<project>--*` role files exist) remain tracked under `SIMP-D1-342`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window (no spend) |
| `pytest tests/test_hermes_write_boundary.py tests/test_hermes_guards.py tests/test_hermes_wiring.py tests/test_hermes_bridge.py tests/test_hermes_doctor.py tests/test_hermes_setup.py` | Runs the 463 focused Hermes bridge/guard/wiring/doctor/setup tests (no spend) |
| `ruff check src tests` | Lints `src/` and `tests/` (no spend) |
| `simplex doctor` | Runs all 44 brain health checks including `hermes hooks` (no spend) |
| `venv/bin/python scripts/hermes_setup.py --apply` | Registers the 20 Hermes hooks in `~/.hermes/config.yaml` on any machine with Hermes wired (already run on D1; no spend) |

Nothing here writes anything unless a step says so.
