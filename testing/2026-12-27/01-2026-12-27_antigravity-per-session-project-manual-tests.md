# Antigravity per-session project isolation — manual tests (SIMP-D1-341)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `01-2026-12-27_antigravity-per-session-project-manual-tests_reviewed.md`. Ticket SIMP-D1-341 closes only on your marks.

**Verified against:** 6991efcae0003a12eb4db6580e337ed8efcf7cc1
**Covers:** src/utils/agent_skills/memory/hook_state.py, src/utils/agent_skills/project_relay/fastcheck.py, src/utils/agent_skills/project_resolver.py, src/utils/agent_skills/project_relay/claude_code.py, src/utils/agent_skills/agent_guard.py, src/utils/agent_skills/antigravity_hooks.py, src/utils/agent_skills/memory/session_digest.py, src/utils/agent_skills/memory/protocol_gate.py, src/utils/agent_skills/project_relay/generator.py, src/simplex_cli/cli.py, scripts/agy_statusline.sh
**Branch under test:** develop — this check is only valid on a checkout that carries the
code (a different branch runs different code; verify after the merge, not before).

## Prerequisites

- [ ] A terminal in `/home/simplex/projects/simplex_mind` with the venv active (prompt starts with `(venv)`):
      ```
      cd /home/simplex/projects/simplex_mind
      source venv/bin/activate
      ```
      Inside an agent session the venv is not active: use `venv/bin/simplex ...` and `venv/bin/python` (or `! venv/bin/simplex ...` in Claude Code).
- [ ] `git branch --show-current` prints `develop`.
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `6991efc` or later.

---

## A. Reporter's scenario (live Antigravity CLI tabs — interactive)

- [ ] **A1. Two open Antigravity CLI tabs show independent projects and switching one tab never flips the other.**
      Open two Antigravity CLI (`agy`) tabs in `/home/simplex/projects/simplex_mind` (or use an existing tab on `app_test2` plus a brand-new tab):
      1. Confirm a brand-new `agy` tab opens showing `PROJECT none (brain)` on line 2 of the statusline (expected — do not report: under Option B2, new Antigravity tabs always start with no project regardless of `database/config.json`).
      2. Inside Tab 1 (via the agent or shell in Tab 1), switch to `app_test2`:
         ```
         venv/bin/simplex project use app_test2
         ```
      3. Inside Tab 2 (via the agent or shell in Tab 2), switch to `comfyui`:
         ```
         venv/bin/simplex project use comfyui
         ```
      4. Look at line 2 (`PROJECT ...`) and the `TICKETS` line on **both** tabs' statuslines, and ask each tab what project it is on.
      Pass: Tab 1 shows `PROJECT app_test2 (session)` with `TICKETS  app_test2` and answers `app_test2`; Tab 2 shows `PROJECT comfyui (session)` with `TICKETS  comfyui` and answers `comfyui`; switching Tab 2 to `comfyui` never flips Tab 1's statusline or shell tools to `comfyui` (`<!-- src: scripts/agy_statusline.sh L2_LEFT -->`, `<!-- src: src/simplex_cli/cli.py _project_use -->`).
      Fail: Tab 1's statusline flips to `comfyui`, either tab shows `(setting)`, or a brand-new tab starts on a project instead of `PROJECT none (brain)`. Paste what you saw under this box.

- [ ] **A2. Live ref-file demand and `--clear` inside an Antigravity tab leave other tabs untouched.**
      Inside Tab 2 right after switching to `comfyui` in A1:
      1. Send any normal prompt in Tab 2 and confirm the agent reads `comfyui`'s ref file (`AGENTS.md.ref`) before proceeding.
      2. Inside Tab 2, clear that tab's project:
         ```
         venv/bin/simplex project use --clear
         ```
      3. Check Tab 2's statusline and Tab 1's statusline.
      Pass: Tab 2 prints `OK this Antigravity session: no project now (the simplex_mind brain); the shared setting and other sessions are unchanged` (`<!-- src: src/simplex_cli/cli.py _agy_clear -->`), Tab 2's statusline returns to `PROJECT none (brain)` with `TICKETS  simplex_mind`, and Tab 1 remains on `PROJECT app_test2 (session)`.
      Fail: Tab 2 stays on `comfyui`, Tab 1 loses `app_test2`, or Tab 2 never demanded the ref file after switching. Paste what you saw under this box.

---

## B. Automated suite & live statusline sync

- [ ] **B1. Focused pytest suite covering all SIMP-D1-341 modules passes with zero failures.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && pytest -n auto tests/test_project_resolver.py tests/test_project_relay.py tests/test_agent_guard.py tests/test_local_ci.py tests/test_antigravity_hooks.py tests/test_session_digest.py tests/test_protocol_gate.py tests/test_project_generator.py tests/test_cli.py tests/test_agy_statusline.py tests/test_antigravity_agents.py
      ```
      Pass: Ends with `passed in` and `0` failures (`<!-- src: pyproject.toml addopts -->`).
      Fail: Any `FAILED` or `ERROR` line. Paste the failing test name under this box.

- [ ] **B2. Live `~/.gemini/antigravity-cli/statusline.sh` matches `scripts/agy_statusline.sh`, passes `bash -n`, and `simplex doctor` reports it OK.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && bash -n scripts/agy_statusline.sh && diff -q scripts/agy_statusline.sh "$HOME/.gemini/antigravity-cli/statusline.sh" && simplex doctor | grep -F "agy statusline"
      ```
      Pass: Prints `[ OK ] agy statusline: ~/.gemini/antigravity-cli/statusline.sh matches scripts/agy_statusline.sh` with exit code 0 (`<!-- src: src/utils/agent_skills/doctor.py check_agy_statusline -->`).
      Fail: `diff` reports differences, `bash -n` errors, or `doctor` reports `WARN`/`FAIL` for `agy statusline`. Paste the output under this box.

---

## C. Per-session isolation, live switch, child refusal, and statusline render

- [ ] **C1. Brand-new Antigravity session starts with no project and ignores `database/config.json`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import json, os, re, subprocess, sys, tempfile
      sys.path.insert(0, "src/utils/agent_skills")
      import project_resolver
      from memory import hook_state
      sid = "manual-c1-fresh-tab"
      try:
          payload = json.dumps({"conversationId": sid, "cwd": os.getcwd()}).encode()
          proc = subprocess.run([sys.executable, "src/utils/agent_skills/antigravity_hooks.py", "SessionStart"], input=payload, capture_output=True, check=True)
          assert proc.returncode == 0
          status, rec = hook_state.read_agy_record(sid)
          os.environ["ANTIGRAVITY_CONVERSATION_ID"] = sid
          active = project_resolver.get_active_project()
          st_in = json.dumps({"cwd": os.getcwd(), "conversation_id": sid, "workspace": {"current_dir": os.getcwd()}})
          with tempfile.TemporaryDirectory() as cache_dir:
              st = subprocess.run(["bash", "scripts/agy_statusline.sh"], input=st_in, text=True, capture_output=True, check=True, env={**os.environ, "XDG_CACHE_HOME": cache_dir})
          line2 = [l for l in st.stdout.splitlines() if "PROJECT" in l][0]
          line2 = re.sub(r"\x1b\[[0-9;]*m", "", line2)
          print("record=%s:%r:%r active=%s statusline=%s" % (status, rec.get("project"), rec.get("by"), active, line2.strip()))
      finally:
          conn = hook_state.get_connection()
          conn.execute("DELETE FROM hook_session_state WHERE session_id = ?", (sid,))
          conn.execute("DELETE FROM hook_events WHERE session_id = ?", (sid,))
          conn.commit(); conn.close()
      '
      ```
      Pass: Prints `record=ok:'':'start' active=None statusline=PROJECT none (brain)` (followed by `ELAPSED ...`) even when `database/config.json` has `active_project` set (`<!-- src: src/utils/agent_skills/memory/session_digest.py _agy_choice -->`, `<!-- src: scripts/agy_statusline.sh L2_LEFT -->`).
      Fail: `active` is non-None, `record` is not `ok:'':'start'`, or `statusline` shows a project from `config.json`. Paste the output under this box.

- [ ] **C2. Live `simplex project use` in Tab A switches only Tab A, leaves `database/config.json` byte-identical, writes `REF_FILE_HOOK` switch demand, and leaves Tab B untouched.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import hashlib, json, os, re, subprocess, sys, tempfile
      from pathlib import Path
      sys.path.insert(0, "src/utils/agent_skills")
      import project_resolver
      from memory import hook_state
      projs = sorted(project_resolver.load_projects().keys())
      assert len(projs) >= 2, f"need >=2 registered projects, got {projs}"
      p_a, p_b = projs[0], projs[1]
      sid_a, sid_b = "manual-c2-tab-a", "manual-c2-tab-b"
      cfg = Path("database/config.json")
      before_hash = hashlib.sha256(cfg.read_bytes()).hexdigest() if cfg.is_file() else "MISSING"
      try:
          assert hook_state.set_agy_project(sid_a, "", "start")
          assert hook_state.set_agy_project(sid_b, p_b, "use")
          env_a = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "HERMES_SESSION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID")}
          env_a["ANTIGRAVITY_CONVERSATION_ID"] = sid_a
          res = subprocess.run(["simplex", "project", "use", p_a], capture_output=True, text=True, env=env_a, check=True)
          after_hash = hashlib.sha256(cfg.read_bytes()).hexdigest() if cfg.is_file() else "MISSING"
          ref_state = hook_state.get_state(hook_state.REF_FILE_HOOK, sid_a) or {}
          ans_a = hook_state.read_agy_answer(sid_a)
          ans_b = hook_state.read_agy_answer(sid_b)
          with tempfile.TemporaryDirectory() as cache_dir:
              def sl(sid):
                  st_in = json.dumps({"cwd": os.getcwd(), "conversation_id": sid, "workspace": {"current_dir": os.getcwd()}})
                  st = subprocess.run(["bash", "scripts/agy_statusline.sh"], input=st_in, text=True, capture_output=True, check=True, env={**env_a, "XDG_CACHE_HOME": cache_dir})
                  l2 = [l for l in st.stdout.splitlines() if "PROJECT" in l][0]
                  return re.sub(r"\x1b\[[0-9;]*m", "", l2).split("ELAPSED")[0].strip()
              print("cli:", res.stdout.splitlines()[0])
              print("config_unchanged:", before_hash == after_hash)
              print("ref_reason:", ref_state.get("reason"), "ref_project:", ref_state.get("project"))
              print("tab_a:", ans_a, sl(sid_a))
              print("tab_b:", ans_b, sl(sid_b))
      finally:
          conn = hook_state.get_connection()
          conn.execute("DELETE FROM hook_session_state WHERE session_id IN (?, ?)", (sid_a, sid_b))
          conn.execute("DELETE FROM hook_events WHERE session_id IN (?, ?)", (sid_a, sid_b))
          conn.commit(); conn.close()
      '
      ```
      Pass: First line begins `cli: OK this Antigravity session: ` and ends `; the shared setting and other sessions are unchanged` (`<!-- src: src/simplex_cli/cli.py _project_use -->`), `config_unchanged: True`, `ref_reason: switch`, `tab_a` shows `('ok', '<p_a>') PROJECT <p_a> (session)`, and `tab_b` stays `('ok', '<p_b>') PROJECT <p_b> (session)`.
      Fail: `config_unchanged: False`, Tab B changes, or statusline omits `(session)`. Paste the output under this box.

- [ ] **C3. `simplex project use --clear` inside Tab A clears only Tab A to `PROJECT none (brain)` while Tab B keeps its project and `database/config.json` stays untouched.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import hashlib, json, os, re, subprocess, sys, tempfile
      from pathlib import Path
      sys.path.insert(0, "src/utils/agent_skills")
      import project_resolver
      from memory import hook_state
      projs = sorted(project_resolver.load_projects().keys())
      p_a, p_b = projs[0], projs[1]
      sid_a, sid_b = "manual-c3-tab-a", "manual-c3-tab-b"
      cfg = Path("database/config.json")
      before_hash = hashlib.sha256(cfg.read_bytes()).hexdigest() if cfg.is_file() else "MISSING"
      try:
          assert hook_state.set_agy_project(sid_a, p_a, "use")
          assert hook_state.set_agy_project(sid_b, p_b, "use")
          env_a = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "HERMES_SESSION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID")}
          env_a["ANTIGRAVITY_CONVERSATION_ID"] = sid_a
          res = subprocess.run(["simplex", "project", "use", "--clear"], capture_output=True, text=True, env=env_a, check=True)
          after_hash = hashlib.sha256(cfg.read_bytes()).hexdigest() if cfg.is_file() else "MISSING"
          with tempfile.TemporaryDirectory() as cache_dir:
              def sl(sid):
                  st_in = json.dumps({"cwd": os.getcwd(), "conversation_id": sid, "workspace": {"current_dir": os.getcwd()}})
                  st = subprocess.run(["bash", "scripts/agy_statusline.sh"], input=st_in, text=True, capture_output=True, check=True, env={**env_a, "XDG_CACHE_HOME": cache_dir})
                  l2 = [l for l in st.stdout.splitlines() if "PROJECT" in l][0]
                  return re.sub(r"\x1b\[[0-9;]*m", "", l2).split("ELAPSED")[0].strip()
              print("cli:", res.stdout.splitlines()[0])
              print("config_unchanged:", before_hash == after_hash)
              print("tab_a:", hook_state.read_agy_answer(sid_a), sl(sid_a))
              print("tab_b:", hook_state.read_agy_answer(sid_b), sl(sid_b))
      finally:
          conn = hook_state.get_connection()
          conn.execute("DELETE FROM hook_session_state WHERE session_id IN (?, ?)", (sid_a, sid_b))
          conn.execute("DELETE FROM hook_events WHERE session_id IN (?, ?)", (sid_a, sid_b))
          conn.commit(); conn.close()
      '
      ```
      Pass: Prints `cli: OK this Antigravity session: no project now (the simplex_mind brain); the shared setting and other sessions are unchanged` (`<!-- src: src/simplex_cli/cli.py _agy_clear -->`), `config_unchanged: True`, `tab_a: ('ok', '') PROJECT none (brain)`, and `tab_b` keeps `('ok', '<p_b>') PROJECT <p_b> (session)`.
      Fail: `config_unchanged: False`, Tab A stays on `<p_a>`, or Tab B clears. Paste the output under this box.

- [ ] **C4. Delegated Antigravity subagent follows its parent's project and is refused when attempting `simplex project use`.**
      ```
      cd /home/simplex/projects/simplex_mind && source venv/bin/activate && python -c '
      import os, subprocess, sys
      sys.path.insert(0, "src/utils/agent_skills")
      import project_resolver
      from memory import hook_state
      projs = sorted(project_resolver.load_projects().keys())
      p_a, p_b = projs[0], projs[1]
      root_sid, child_sid = "manual-c4-root", "manual-c4-child"
      try:
          assert hook_state.set_agy_project(root_sid, p_a, "use")
          env_c = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PID", "CLAUDE_CODE_SESSION_ID", "HERMES_SESSION_ID")}
          env_c["ANTIGRAVITY_CONVERSATION_ID"] = child_sid
          env_c["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = root_sid
          child_active = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, \"src/utils/agent_skills\"); import project_resolver; p = project_resolver.get_active_project(); print(p[\"name\"] if p else None, project_resolver.active_source())"], capture_output=True, text=True, env=env_c, check=True)
          refused = subprocess.run(["simplex", "project", "use", p_b], capture_output=True, text=True, env=env_c)
          print("child_resolves:", child_active.stdout.strip(), "expected:", p_a)
          print("refused_rc:", refused.returncode, "stderr:", refused.stderr.strip())
      finally:
          conn = hook_state.get_connection()
          conn.execute("DELETE FROM hook_session_state WHERE session_id IN (?, ?)", (root_sid, child_sid))
          conn.execute("DELETE FROM hook_events WHERE session_id IN (?, ?)", (root_sid, child_sid))
          conn.commit(); conn.close()
      '
      ```
      Pass: `child_resolves` prints `<p_a> session` matching `expected: <p_a>`, `refused_rc: 1`, and `stderr:` prints `ERROR this is a delegated Antigravity session; it uses its parent's project and cannot switch (run simplex project use in the parent session)` (`<!-- src: src/simplex_cli/cli.py _AGY_CHILD -->`).
      Fail: Subagent resolves `None`/wrong project, or `refused_rc` is `0`. Paste the output under this box.

---

## Known limits

- Accepted limit (SIMP-D1-341 F1): Piece 1 Minor: `fastcheck.is_agy_session(session_id)` checks the `agy_project` DB row when `agy_env_session()` is `None` (even if `CLAUDE_PID`/`CLAUDE_CODE_SESSION_ID`/`HERMES_SESSION_ID` is set), matching `project_resolver._agy_session` and `fastcheck.is_hermes_session` to prevent resolver/relay split-brain.
- Accepted limit (SIMP-D1-341 F3): `docs/rules/110-session-start.md:33` still summarizes SessionStart project selection in Claude Code terms (same pre-existing omission as Hermes `SIMP-D1-260`); `AGENTS.md`, `CLAUDE.md`, and `docs/rules/120-projects.md` carry the authoritative per-session project rule.
- Accepted limit (SIMP-D1-341 F4): `src/simplex_cli/cli.py:1-35,124-135` (`simplex --help`) still describes `simplex project use`/`--clear` in Claude Code terms (same pre-existing omission as Hermes `SIMP-D1-260`); `docs/rules/610-cli.md` and `simplex project use`'s live output reflect Antigravity/Hermes live switching.
- Live `invoke_subagent` `ANTIGRAVITY_ROOT_CONVERSATION_ID` propagation depends on the Antigravity CLI runtime continuing to export `ANTIGRAVITY_ROOT_CONVERSATION_ID` / `rootConversationId`.
- Not tested on Windows: `scripts/agy_statusline.sh` Git Bash / `py` path and Windows path URI handling (tested on Linux here; Windows needs its own checklist run on a Windows machine).
- Not tested on macOS: BSD `stat -f %m` cache mtime path in `scripts/agy_statusline.sh` (tested on Linux here).
- Other machines running Antigravity CLI need `cp scripts/agy_statusline.sh ~/.gemini/antigravity-cli/statusline.sh` after `git pull`.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/bin/activate` | Puts `simplex` and `pytest` on PATH for this terminal window (no spend) |
| `venv/bin/simplex project use <name>` | Switches only this Antigravity tab's project live and refreshes generated files (no spend) |
| `venv/bin/simplex project use --clear` | Clears only this Antigravity tab back to brain-only (`PROJECT none (brain)`) (no spend) |
| `pytest -n auto tests/test_project_resolver.py ...` | Runs the focused unit test suite covering all SIMP-D1-341 modules (no spend) |
| `bash -n scripts/agy_statusline.sh` | Checks syntax of the Antigravity statusline script (no spend) |
| `diff -q scripts/agy_statusline.sh "$HOME/.gemini/antigravity-cli/statusline.sh"` | Confirms the live installed statusline matches the repo copy (no spend) |
| `simplex doctor` | Runs brain health checks including live `agy statusline` sync check (no spend) |

Nothing here writes permanent state to live databases or `database/config.json` (steps C1–C4 clean up their synthetic rows in a `finally` block).
