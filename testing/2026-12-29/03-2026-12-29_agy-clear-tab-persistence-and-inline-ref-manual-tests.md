# Antigravity CLI /clear tab persistence & inline AGENTS.md.ref — manual tests (SIMP-D1-348)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-12-29_agy-clear-tab-persistence-and-inline-ref-manual-tests_reviewed.md`. Ticket SIMP-D1-348 closes only on your marks.

**Verified against:** ae78e380bf7615a30f55b91bfeb477320611be14
**Covers:** src/utils/agent_skills/memory/hook_state.py,src/utils/agent_skills/memory/session_digest.py,src/utils/agent_skills/antigravity_hooks.py,src/utils/agent_skills/memory/protocol_gate.py,src/utils/agent_skills/doctor.py,src/utils/agent_skills/agy_trinity.py,src/utils/agent_skills/_common.py,scripts/agy_statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries commit `ae78e380` (merged in `fb239ab6`).

## Prerequisites

- [ ] A Linux terminal with the brain's venv active (prompt starts with `(venv)`):
      ```
      cd ~/projects/simplex_mind
      source ~/projects/simplex_mind/venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `~/projects/simplex_mind/venv/bin/simplex ...` and `~/projects/simplex_mind/venv/bin/python ...`.
- [ ] `git -C ~/projects/simplex_mind branch --show-current` prints `develop` (or `improvement/SIMP-D1-348-agy-clear-persist` before merge).
- [ ] `git -C ~/projects/simplex_mind rev-parse --short HEAD` prints `ae78e380` (or a later commit containing it).

---

## A. Automated checks (sandbox / isolated temp DB)

- [ ] **A1. Focused pytest suite passes for all SIMP-D1-348 modules.**
      ```
      cd ~/projects/simplex_mind && source ~/projects/simplex_mind/venv/bin/activate && pytest -n auto tests/test_hook_state.py tests/test_antigravity_hooks.py tests/test_agy_trinity.py tests/test_agy_statusline.py tests/test_protocol_gate.py tests/test_doctor.py tests/test_antigravity_agents.py tests/test_agent_definitions.py
      ```
      Pass: Output ends with `passed in` (0 failed, 0 errors). <!-- src: pytest summary line -->
      Fail: Any `FAILED` or `ERROR` line. Paste the failing test name under this box.

- [ ] **A2. `agy_tab` persists project across `/clear`, updates on `PreInvocation` (`/resume`), and isolates subagents and mismatched invocations.**
      ```
      cd ~/projects/simplex_mind && source ~/projects/simplex_mind/venv/bin/activate && python -c '
      import json, os, tempfile
      from pathlib import Path
      from unittest.mock import patch
      import sys
      sys.path.insert(0, "src/utils/agent_skills")
      from memory import hook_state, session_digest
      import antigravity_hooks as ah

      with tempfile.TemporaryDirectory() as td:
          db = Path(td) / "hooks.db"
          with patch.object(hook_state, "DB_PATH", db), \
               patch.object(hook_state, "agy_tab_key", return_value="agy-999-12345"), \
               patch.dict(os.environ, {"ANTIGRAVITY_CONVERSATION_ID": "conv-1"}, clear=False):
              os.environ.pop("SIMPLEX_AGY_NO_TAB", None)
              os.environ.pop("ANTIGRAVITY_ROOT_CONVERSATION_ID", None)
              hook_state.get_connection().close()
              # Fresh tab starts on no project and writes agy_tab -> conv-1
              p1, why1 = session_digest._agy_choice(hook_state, "conv-1", None)
              assert p1 is None and why1 == "agy-start", (p1, why1)
              assert hook_state.read_agy_tab("agy-999-12345") == ("ok", "conv-1")
              # Simulate simplex project use alpha on conv-1
              hook_state.set_agy_project("conv-1", "alpha", "use")
              # Simulate /clear minting conv-2
              with patch.object(session_digest._resolver, "is_valid_project_name", side_effect=lambda n: n in ("alpha", "beta")):
                  p2, why2 = session_digest._agy_choice(hook_state, "conv-2", None)
                  assert (p2, why2) == ("alpha", "agy-tab"), (p2, why2)
                  assert hook_state.read_agy_tab("agy-999-12345") == ("ok", "conv-2")
                  # Simulate /resume of conv-B (project beta) via PreInvocation turn 0
                  hook_state.set_agy_project("conv-B", "beta", "use")
                  with patch.dict(os.environ, {"ANTIGRAVITY_CONVERSATION_ID": "conv-B"}):
                      ah._sync_agy_tab_pointer({"conversationId": "conv-B", "rootConversationId": "conv-B", "invocationNum": 0})
                  assert hook_state.read_agy_tab("agy-999-12345") == ("ok", "conv-B")
                  # Next /clear mints conv-3 and inherits beta
                  p3, why3 = session_digest._agy_choice(hook_state, "conv-3", None)
                  assert (p3, why3) == ("beta", "agy-tab"), (p3, why3)
                  # Mismatched hand-run sets SIMPLEX_AGY_NO_TAB=1 before overwriting env
                  with patch.dict(os.environ, {"ANTIGRAVITY_CONVERSATION_ID": "conv-3"}):
                      env = ah._child_env(Path("."), {"conversationId": "fake-probe"})
                      assert env.get("SIMPLEX_AGY_NO_TAB") == "1"
      print("PASS A2: agy_tab clear=alpha resume->clear=beta mismatch=suppressed")
      '
      ```
      Pass: Prints `PASS A2: agy_tab clear=alpha resume->clear=beta mismatch=suppressed`. <!-- src: session_digest.py _agy_choice; antigravity_hooks.py _sync_agy_tab_pointer _child_env -->
      Fail: Any `AssertionError` or traceback. Paste the output under this box.

- [ ] **A3. Root `SessionStart` emits 2-step `injectSteps` (static `AGENTS.md.ref` <= 46,080 UTF-8 B first, digest second), falls back on multibyte UTF-8 overflow, and keeps subagents on 1-step.**
      ```
      cd ~/projects/simplex_mind && source ~/projects/simplex_mind/venv/bin/activate && python -c '
      import json, tempfile
      from pathlib import Path
      from unittest.mock import patch
      import sys
      sys.path.insert(0, "src/utils/agent_skills")
      import _common
      from memory import session_digest, protocol_gate, hook_state
      import antigravity_hooks as ah

      assert _common.AGY_REF_INLINE_MAX_BYTES == 46_080
      assert _common.utf8_byte_len("—") == 3
      # 2-step ordering in antigravity_hooks._handle_session_start
      seen_args = []
      def fake_run(rel, stdin_p, timeout, extra_args=(), repo_root=None, source_payload=None):
          seen_args.append(extra_args)
          if "--agy-inline-ref" in extra_args:
              return {"hookSpecificOutput": {"refContext": "REF_FIRST", "additionalContext": "DIGEST_SECOND"}}
          return {"hookSpecificOutput": {"additionalContext": "SUBAGENT_DIGEST"}}

      with patch.object(ah, "_run_script", side_effect=fake_run), patch.object(ah, "_ensure_subagent_follow"):
          root_out = ah._handle_session_start({"conversationId": "root-1", "rootConversationId": "root-1"}, Path("."))
          sub_out = ah._handle_session_start({"conversationId": "child-1", "rootConversationId": "root-1"}, Path("."))
      assert root_out == {"injectSteps": [
          {"systemMessage": {"systemMessage": "REF_FIRST"}},
          {"systemMessage": {"systemMessage": "DIGEST_SECOND"}},
      ]}, root_out
      assert sub_out == {"injectSteps": [{"systemMessage": {"systemMessage": "SUBAGENT_DIGEST"}}]}, sub_out
      assert seen_args == [("--hook", "--agy-inline-ref"), ("--hook",)], seen_args

      # Multibyte UTF-8 overflow triggers mode=read with 46,080-byte label and protocol_gate uses it
      with tempfile.TemporaryDirectory() as td:
          ref_path = Path(td) / "AGENTS.md.ref"
          big_mb = ("—" * 80 + "\n") * 200  # 16,200 chars (<46,080) but 48,200 UTF-8 bytes (>46,080)
          ref_path.write_text(big_mb, encoding="utf-8")
          with patch.object(session_digest, "_get_ref_file", return_value=(ref_path, big_mb, None)):
              ref_ctx, digest_txt, _marker, ref_state = session_digest.render_hook_split_ref()
          assert ref_ctx == ""
          assert ref_state["mode"] == "read"
          assert ref_state["budget_label"] == "46,080-byte Antigravity inline limit"
          assert "46,080-byte Antigravity inline limit" in digest_txt
          with patch.object(hook_state, "get_state", return_value=ref_state):
              msg = protocol_gate.check_ref_unread("s1", {})
          assert "46,080-byte Antigravity inline limit" in msg, msg
      print("PASS A3: 2-step ref-first, subagent 1-step, multibyte 46,080-byte fallback OK")
      '
      ```
      Pass: Prints `PASS A3: 2-step ref-first, subagent 1-step, multibyte 46,080-byte fallback OK`. <!-- src: _common.py AGY_REF_INLINE_MAX_BYTES; antigravity_hooks.py _handle_session_start; session_digest.py render_hook_split_ref; protocol_gate.py check_ref_unread -->
      Fail: Any `AssertionError` or traceback. Paste the output under this box.

- [ ] **A4. `doctor.check_agy_tab_anchor()` sits right after `check_tab_project`, warns on `agy_anchor=missing`, and ignores `subagent`/`suppressed`/non-UUID rows.**
      ```
      cd ~/projects/simplex_mind && source ~/projects/simplex_mind/venv/bin/activate && python -c '
      import tempfile
      from pathlib import Path
      from unittest.mock import patch
      import sys
      sys.path.insert(0, "src/utils/agent_skills")
      import doctor
      from memory import hook_state

      names = [fn.__name__ for fn in doctor.CHECKS]
      assert len(doctor.CHECKS) == 45, len(doctor.CHECKS)
      assert names[names.index("check_tab_project") + 1] == "check_agy_tab_anchor"
      with tempfile.TemporaryDirectory() as td:
          root = Path(td)
          db = root / "database" / "hooks.db"
          with patch.object(hook_state, "DB_PATH", db):
              hook_state.log_event("session_digest", "11111111-1111-4111-8111-111111111111", "session_start", "recorded", reason="source=startup pid=missing project=none why=agy-start agy_anchor=missing")
              hook_state.log_event("session_digest", "22222222-2222-4222-8222-222222222222", "session_start", "recorded", reason="source=startup pid=missing project=none why=agy-record agy_anchor=subagent")
              hook_state.log_event("session_digest", "hand-run-id", "session_start", "recorded", reason="source=startup pid=missing project=none why=agy-start agy_anchor=agy-1-2")
          r_warn = doctor.check_agy_tab_anchor(root)
          assert r_warn["level"] == doctor.WARN, r_warn
          with patch.object(hook_state, "DB_PATH", db):
              hook_state.log_event("session_digest", "33333333-3333-4333-8333-333333333333", "session_start", "recorded", reason="source=startup pid=missing project=alpha why=agy-tab agy_anchor=agy-42-999")
          r_ok = doctor.check_agy_tab_anchor(root)
          assert r_ok["level"] == doctor.OK and "why=agy-tab" in r_ok["detail"], r_ok
      print("PASS A4: check_agy_tab_anchor WARN->OK and placement verified")
      '
      ```
      Pass: Prints `PASS A4: check_agy_tab_anchor WARN->OK and placement verified`. <!-- src: doctor.py check_agy_tab_anchor CHECKS -->
      Fail: Any `AssertionError` or traceback. Paste the output under this box.

- [ ] **A5. `scripts/agy_statusline.sh` syntax is clean and `ruff check .` + `antigravity_agents.py --check` pass.**
      ```
      cd ~/projects/simplex_mind && source ~/projects/simplex_mind/venv/bin/activate && bash -n scripts/agy_statusline.sh && ruff check . && python src/utils/agent_skills/antigravity_agents.py --check --repo ~/projects/simplex_mind
      ```
      Pass: Prints `All checks passed!` and `OK 20 Antigravity brain agent(s) in sync`. <!-- src: ruff; antigravity_agents.py main -->
      Fail: Any syntax error, ruff violation, or sync mismatch. Paste the output under this box.

---

## B. Live Antigravity CLI checks (for you — after merging to `develop` and syncing statusline)

- [ ] **B1. Live Antigravity CLI `/clear` keeps the active project and injects `AGENTS.md.ref` without a `read_file` turn.**
      Pre-step (once `SIMP-D1-347`'s uncommitted changes on `develop` are settled, merge `improvement/SIMP-D1-348-agy-clear-persist` into `develop` and sync the live statusline):
      ```
      cd ~/projects/simplex_mind && cp scripts/agy_statusline.sh ~/.gemini/antigravity-cli/statusline.sh
      ```
      Then open a fresh Antigravity CLI tab in `~/projects/simplex_mind`:
      1. Confirm the statusline shows `PROJECT none (brain)` on the fresh tab.
      2. Run `simplex project use alpha` (or `beta`) in that tab.
      3. Run `/clear` and send a simple prompt (e.g. "what project are we in?").
      4. Run `venv/bin/simplex doctor` and check the `agy tab anchor` line.
      Pass: After `/clear`, the statusline and new conversation stay on the project you switched to, `AGENTS.md.ref` is already in context on turn 1 with zero `read_file` call demanded by `protocol_gate`, and `simplex doctor` shows `[ OK ] agy tab anchor: newest Antigravity SessionStart had tab anchor (why=agy-tab)`. <!-- src: doctor.py check_agy_tab_anchor; session_digest.py _agy_choice -->
      Fail: `/clear` resets to `none (brain)`, `protocol_gate` demands `REF FILE NOT READ`, or `simplex doctor` warns `agy_anchor=missing`. Paste what you saw under this box.

- [ ] **B2. Live Antigravity CLI `/resume` followed by `/clear` keeps the resumed conversation's project.**
      Inside the same live Antigravity CLI tab after B1:
      1. Use `/resume` to open an older conversation belonging to a different project (or brain / no project).
      2. Send one short prompt so `PreInvocation` updates `agy_tab.last_root`.
      3. Run `/clear`.
      Pass: The freshly cleared conversation inherits the resumed conversation's project (not the previous tab project from B1). <!-- src: antigravity_hooks.py _sync_agy_tab_pointer; session_digest.py _agy_choice -->
      Fail: `/clear` snaps back to B1's project instead of the resumed conversation's project. Paste what you saw under this box.

---

## Known limits

- Accepted limit (SIMP-D1-348 F3): Final review Minor (`src/utils/agent_skills/manifest.md:33,95`): `Antigravity Statusline` and `Hook State Store` rows omit `agy_tab` fallback/helpers (covered in `Doctor`, `Antigravity Hooks`, and `Session Digest` rows).
- Not tested on Windows: Win32 `ctypes` `CreateToolhelp32Snapshot` + `GetProcessTimes` ancestor lookup in `hook_state._find_agy_ancestor_windows()` (verified by unit mocks on Linux; needs a separate Windows checklist on a Windows host running `agy.exe`).
- Windows headless argv limitation: `CreateToolhelp32Snapshot` does not expose another process's `argv`, so headless `agy.exe -p` isolation on Windows relies on `SIMPLEX_AGY_NO_TAB=1` (set by `agy_trinity.py` and the mismatch guard).
- Zero-prompt `/resume` -> `/clear`: because Part 0 proved `--resume` does not fire `SessionStart`, `/resume` updates `agy_tab` on the first prompt (`PreInvocation` turn 0); clearing immediately after `/resume` with zero prompts in between still inherits the prior tab pointer.

## Dev command appendix

| Command | What it does |
|---|---|
| `source ~/projects/simplex_mind/venv/bin/activate` | Puts `simplex`, `pytest`, and `ruff` on PATH for this terminal window |
| `pytest -n auto tests/test_hook_state.py ...` | Runs the focused automated unit suite (no spend) |
| `bash -n scripts/agy_statusline.sh` | Checks POSIX/Bash syntax of the Antigravity statusline script (no spend) |
| `ruff check .` | Runs the Python linter across the checkout (no spend) |
| `python src/utils/agent_skills/antigravity_agents.py --check --repo ...` | Verifies `.agents/agents/` and `.agents/rules/agents-overflow-*.md` match source (no spend) |
| `cp scripts/agy_statusline.sh ~/.gemini/antigravity-cli/statusline.sh` | Syncs the live Antigravity statusline script from the repo (no spend) |
| `venv/bin/simplex doctor` | Runs all 45 brain health checks including `agy tab anchor` (no spend) |

Nothing here writes to live databases unless you run the live merge/statusline sync in Section B.
