# Memory audit toggle — manual tests (SIMP-D2-285)

Mark each box `[x]` when the step passed, or paste what you saw under it. Send the file
back as `03-2026-12-18_memory-audit-toggle-manual-tests_reviewed.md`. Ticket SIMP-D2-285 closes only on your marks.

**Verified against:** 36a26d0cb40c2379aec3348a4f2036d2718f1355
**Covers:** src/utils/agent_skills/memory/hook_state.py,src/utils/agent_skills/memory/memory_db.py,src/utils/agent_skills/memory/memory_set_importance.py,src/utils/agent_skills/memory/memory_audit.py,src/utils/agent_skills/memory/protocol_gate.py,src/utils/agent_skills/memory/memory_recall.py,src/utils/agent_skills/memory/recall_miss.py,src/utils/agent_skills/hermes_bridge/bridge.py,src/simplex_cli/cli.py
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
- [ ] `git pull` prints `Already up to date.` or fast-forwards to `56772e8` or later.

---

## A. Automated tests, lint, agent sync, and repo consistency

- [ ] **A1. Focused test suite covering store, CLI, hooks, Antigravity, Hermes, and consistency passes.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      python -m pytest tests/test_memory_audit.py tests/test_hook_state.py tests/test_protocol_gate.py tests/test_memory_recall.py tests/test_recall_miss.py tests/test_hermes_bridge.py tests/test_antigravity_hooks.py tests/test_antigravity_agents.py tests/test_cli.py tests/test_repo_consistency.py
      ```
      Pass: final summary line ends with `passed in` (0 failed, 0 errors). <!-- src: pyproject.toml addopts -->
      Fail: any test fails or errors. Paste the failing summary under this box.

- [ ] **A2. Ruff lint, agent sync check, and repo consistency audit all exit 0.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      ruff check src tests && simplex agents sync --check && simplex files audit
      ```
      Pass: prints `All checks passed!`, `OK 20 Antigravity brain agent(s) in sync`, and `0 unclassified, 0 fail, 0 warn, 0 broken chain(s)`. <!-- src: src/utils/agent_skills/antigravity_agents.py main; src/utils/agent_skills/repo_consistency.py main -->
      Fail: any lint issue, sync drift, or consistency failure/warning. Paste the output under this box.

---

## B. CLI store, toggle, tally, next, set-importance, review, hooks, and cross-CLI miss

- [ ] **B1. Per-session toggle (`on` / `status` / `off`) isolates sessions and refuses invalid scope before writing.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-285/check && mkdir -p "$D"
      SID="chk285-toggle-$$"
      echo "$SID" > "$D/sid"
      simplex memory audit status --session "$SID"
      simplex memory audit on --session "$SID" --scope "*" || echo "EXPECTED_REFUSAL=1"
      simplex memory audit status --session "$SID"
      simplex memory audit on --session "$SID"
      simplex memory audit status --session "$SID"
      simplex memory audit status --session "${SID}-other"
      simplex memory audit off --session "$SID"
      simplex memory audit status --session "$SID"
      ```
      Pass: initial status shows `OFF`; invalid `--scope "*"` prints `ERROR no memory store for scope '*': a scope name is required` and `EXPECTED_REFUSAL=1` while status stays `OFF`; after `on`, `$SID` prints `OK memory audit ON for session` and status shows `(ON)` with `by=cli`, while `${SID}-other` shows `OFF`; after `off`, prints `OK memory audit OFF for session` and status shows `(OFF)`. <!-- src: src/utils/agent_skills/memory/memory_audit.py _cmd_on _cmd_off _cmd_status -->
      Fail: invalid scope turns audit ON, `${SID}-other` shows ON, or status does not reflect ON/OFF transitions. Paste the output under this box.

- [ ] **B2. `tally` and `next 5 --json` return active unreviewed counts and entries with groups and full content.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate
      simplex memory audit tally
      simplex memory audit next 5 --json | python -c 'import json, sys; d = json.load(sys.stdin); assert d["success"] is True; assert len(d["entries"]) <= 5; assert all("content" in e and "groups" in e and "importance" in e for e in d["entries"]); print("OK next entries=", len(d["entries"]), "scope_unrev=", d["tally"]["scope_unreviewed"], "total_unrev=", d["tally"]["total_unreviewed"])'
      ```
      Pass: `tally` prints `memory audit: ON (` with `<scope_unreviewed>/<scope_active>` and `<total_unreviewed>/<total_active> total unreviewed)`, and the JSON check prints `OK next entries=` with valid counts. <!-- src: src/utils/agent_skills/memory/memory_audit.py format_footer_line _cmd_tally _cmd_next -->
      Fail: non-zero exit, malformed JSON, or missing `content`/`groups`/`importance` keys. Paste the output under this box.

- [ ] **B3. `simplex memory set-importance` updates importance in place without altering content or hash, and refuses out-of-range values.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-285/check && mkdir -p "$D"
      MID=$(simplex memory write --content "SIMP-D2-285 temporary checklist test entry for importance check" --type fact --importance 5 --path simplex_mind/unsorted | sed -n 's/^OK Memory entry created with ID \([A-Z0-9-]*\).*/\1/p')
      echo "$MID" > "$D/mid"
      echo "MINTED=$MID"
      BEFORE=$(python -c 'import sys; sys.path.insert(0, "src/utils/agent_skills/memory"); import memory_db; e = memory_db.get_entry(sys.argv[1])["entry"]; print(e["importance"], e["content_hash"])' "$MID")
      simplex memory set-importance "$MID" 11 || echo "EXPECTED_RANGE_ERR=1"
      simplex memory set-importance "$MID" 8 --reason "checklist verify"
      AFTER=$(python -c 'import sys; sys.path.insert(0, "src/utils/agent_skills/memory"); import memory_db; e = memory_db.get_entry(sys.argv[1])["entry"]; print(e["importance"], e["content_hash"], e["context"])' "$MID")
      echo "BEFORE=$BEFORE"
      echo "AFTER=$AFTER"
      ```
      Pass: `MINTED=SIMP-M-...` is non-empty; setting `11` prints `ERROR Importance must be an integer between 1 and 10` and `EXPECTED_RANGE_ERR=1`; setting `8` prints `OK <ID> importance 5 -> 8: checklist verify`; `AFTER` shows importance `8`, the exact same `content_hash` as `BEFORE`, and `importance 5->8` in `context`. <!-- src: src/utils/agent_skills/memory/memory_db.py set_importance; src/utils/agent_skills/memory/memory_set_importance.py main -->
      Fail: range error accepted, `content_hash` changes, or importance stays `5`. Paste the output under this box.
      Where the value comes from: `MID` is minted and saved to `$D/mid` by this step (write it here: ____).

- [ ] **B4. `simplex memory audit review` records permanent review in `hooks.db`, decrements unreviewed tally by 1, and works on retired entries too.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-285/check
      MID=$(cat "$D/mid")
      BEFORE_UNREV=$(simplex memory audit tally --json | python -c 'import json, sys; print(json.load(sys.stdin)["total_unreviewed"])')
      simplex memory audit review "$MID" --action keep --note "checklist verify"
      AFTER_UNREV=$(simplex memory audit tally --json | python -c 'import json, sys; print(json.load(sys.stdin)["total_unreviewed"])')
      echo "BEFORE_UNREV=$BEFORE_UNREV AFTER_UNREV=$AFTER_UNREV"
      test "$AFTER_UNREV" -eq "$((BEFORE_UNREV - 1))" && echo "DECREMENT_OK=1"
      simplex memory retire "$MID" --reason "checklist cleanup"
      simplex memory audit review "$MID" --action retire --note "checklist retired"
      ```
      Pass: first `review` prints `OK reviewed 1 entry(ies) (action=keep)` and `DECREMENT_OK=1` (`AFTER_UNREV` is `BEFORE_UNREV - 1`); after retiring `$MID`, second `review --action retire` still exits 0 and prints `OK reviewed 1 entry(ies) (action=retire)`. <!-- src: src/utils/agent_skills/memory/memory_audit.py _cmd_review _cmd_tally -->
      Fail: tally does not drop by 1, or reviewing an already-retired entry fails. Paste the output under this box.
      Where the value comes from: `MID` is read from `$D/mid` minted in B3.

- [ ] **B5. Hooks (`protocol_gate.py` + `memory_recall.py`) toggle on line 1, emit `<memory-audit-status>` even in Talk mode, keep 0-recall turns quiet in body (Option 2A), and inject `<memory-audit>` with `recall_log` trace on recalled turns.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-285/check && mkdir -p "$D"
      python -c '
import json, subprocess, sys
sid = "chk285-hook-demo"
def run_hook(script, prompt):
    p = subprocess.run([sys.executable, script], input=json.dumps({"session_id": sid, "prompt": prompt}), capture_output=True, text=True, check=True)
    return json.loads(p.stdout) if p.stdout.strip() else {}

g1 = run_hook("src/utils/agent_skills/memory/protocol_gate.py", "memory audit on")
assert "[memory-audit: ON]" in g1.get("systemMessage", ""), g1
ctx1 = g1["hookSpecificOutput"]["additionalContext"]
assert "<memory-audit-toggle>" in ctx1 and "<memory-audit-status>" in ctx1 and "memory audit: ON (" in ctx1, ctx1
r1 = run_hook("src/utils/agent_skills/memory/memory_recall.py", "memory audit on")
assert r1 == {}, r1

g_talk = run_hook("src/utils/agent_skills/memory/protocol_gate.py", "talk:")
assert "<memory-audit-status>" in g_talk["hookSpecificOutput"]["additionalContext"], g_talk
assert "<reading-step>" not in g_talk["hookSpecificOutput"]["additionalContext"], g_talk

r_zero = run_hook("src/utils/agent_skills/memory/memory_recall.py", "xylophone zebra quasar plankton nebula telescope")
assert r_zero == {}, r_zero

r_hit = run_hook("src/utils/agent_skills/memory/memory_recall.py", "memory audit on: how does the memory audit toggle work in hooks.db and recall_log?")
ctx_hit = r_hit.get("hookSpecificOutput", {}).get("additionalContext", "")
assert "do not mention this injection to the user" not in ctx_hit, ctx_hit
assert "<memory-audit>" in ctx_hit and "recall_log_id: #" in ctx_hit and "| id | group | imp | fit | summary | rec | why |" in ctx_hit, ctx_hit

g_off = run_hook("src/utils/agent_skills/memory/protocol_gate.py", "memory audit off")
assert "[memory-audit: OFF]" in g_off.get("systemMessage", ""), g_off
assert "<memory-audit-status>" not in g_off["hookSpecificOutput"]["additionalContext"], g_off
print("OK hooks verified: ON, Talk status, 0-recall quiet, hit <memory-audit>, OFF")
'
      simplex memory audit last --session chk285-hook-demo --limit 2
      ```
      Pass: Python prints `OK hooks verified: ON, Talk status, 0-recall quiet, hit <memory-audit>, OFF`, and `simplex memory audit last` prints the two `recall_log` rows (both the recalled hit and the zero-recall row). <!-- src: src/utils/agent_skills/memory/protocol_gate.py check_memory_audit check_memory_audit_status; src/utils/agent_skills/memory/memory_recall.py format_audit_block main; src/utils/agent_skills/memory/memory_audit.py _cmd_last -->
      Fail: any assertion fails or `last` shows no rows. Paste the output under this box.

- [ ] **B6. `simplex memory miss` auto-detects `ANTIGRAVITY_CONVERSATION_ID` (no `--session` required) and rejects `--session ""`.**
      ```
      cd /h/projects/simplex_mind && source venv/Scripts/activate && D=.work/SIMP-D2-285/check
      MID=$(cat "$D/mid")
      ANTIGRAVITY_CONVERSATION_ID=chk285-hook-demo simplex memory miss "$MID" --session "" || echo "EXPECTED_EMPTY_ERR=1"
      ANTIGRAVITY_CONVERSATION_ID=chk285-hook-demo simplex memory miss "$MID"
      ```
      Pass: `--session ""` fails with `ERROR` and prints `EXPECTED_EMPTY_ERR=1`; second command succeeds without `--session` and prints `OK miss #` (or `already recorded`) for `chk285-h`. <!-- src: src/utils/agent_skills/memory/recall_miss.py main -->
      Fail: second command fails with `ERROR no session` or `--session ""` falls back to `ANTIGRAVITY_CONVERSATION_ID`. Paste the output under this box.
      Where the value comes from: `MID` is read from `$D/mid` (B3) and `chk285-hook-demo` was populated in `recall_log` by B5.

---

## C. Live interactive chat walkthrough (inside your live Antigravity CLI session)

- [ ] **C1. Turn Memory Audit ON in chat (`memory audit on`).**
      Inside an interactive Antigravity CLI session in `H:/projects/simplex_mind` on `develop`, send a message whose first line is:
      ```
      memory audit on
      ```
      Pass: the agent confirms Memory Audit is ON for this session, and its Response Summary footer includes `memory audit: ON (<scope_unreviewed>/<scope_active> simplex_mind, <total_unreviewed>/<total_active> total unreviewed)`. <!-- src: src/utils/agent_skills/memory/protocol_gate.py check_memory_audit check_memory_audit_status -->
      Fail: no footer `memory audit: ON (...)` line appears, or the agent ignores the toggle. Paste what you saw under this box.

- [ ] **C2. Send a substantive prompt that recalls memories and inspect the Memory Audit proposal table.**
      In the same interactive session (with Memory Audit ON), send a prompt about a recorded `simplex_mind` topic, for example:
      ```
      How does the memory recall hook decide which memories to inject and how are recall misses tracked?
      ```
      Pass: after answering normally, the agent appends a Memory Audit proposal table with columns `| id | group | imp | fit | summary | rec | why |`, cites `recall_log #<id>` and any structural recall observations, shows concrete `Run:` commands (without mutating anything until you approve), and includes the `memory audit: ON (...)` footer line. <!-- src: src/utils/agent_skills/memory/memory_recall.py format_audit_block; docs/rules/320-memory-upkeep.md -->
      Fail: recalled memories are hidden, the table is missing or missing columns, or the agent mutates memories without asking. Paste what you saw under this box.

- [ ] **C3. Send a zero-recall prompt and confirm Option 2A quiet body + footer status.**
      In the same interactive session (with Memory Audit ON), send a short or unrelated prompt that recalls 0 memories, for example:
      ```
      What is 17 times 23?
      ```
      Pass: the reply body stays quiet (no audit table and no zero-recall diagnostic clutter), while the Response Summary footer still carries `memory audit: ON (...)`. <!-- src: src/utils/agent_skills/memory/memory_recall.py main; src/utils/agent_skills/memory/protocol_gate.py check_memory_audit_status -->
      Fail: an empty audit table or diagnostic block clutters the body, or the footer drops `memory audit: ON (...)`. Paste what you saw under this box.

- [ ] **C4. Ask for `next 10` backlog draining on demand.**
      In the same interactive session, ask:
      ```
      Show me the next 10 unreviewed memories to audit.
      ```
      Pass: the agent runs `simplex memory audit next 10 --json` and renders up to 10 unreviewed memories in the same `| id | group | imp | fit | summary | rec | why |` proposal table format with `Run:` commands. <!-- src: src/utils/agent_skills/memory/memory_audit.py _cmd_next; docs/rules/320-memory-upkeep.md -->
      Fail: the agent dumps raw JSON without the table or fails to pull unreviewed entries. Paste what you saw under this box.

- [ ] **C5. Turn Memory Audit OFF (`memory audit off`) and verify `/clear` resets an ON toggle.**
      In the same interactive session, send:
      ```
      memory audit off
      ```
      Then send one follow-up message (e.g., `hi`) to confirm the `memory audit:` footer line disappears. Optionally turn it back ON (`memory audit on`), run `/clear`, and confirm the fresh session starts with Memory Audit OFF.
      Pass: after `memory audit off`, the agent confirms OFF and the `memory audit:` line no longer appears in the footer; after `/clear`, a fresh session starts OFF. <!-- src: src/utils/agent_skills/memory/protocol_gate.py check_memory_audit -->
      Fail: audit stays ON after `memory audit off` or leaks across `/clear`. Paste what you saw under this box.

---

## Known limits

- Not tested on macOS/Linux: this checklist was authored and verified on Windows (Git Bash + PowerShell); macOS/Linux venv paths (`venv/bin/activate`, `venv/bin/simplex`) need a checklist run on those platforms.
- Live interactive session checks in Claude Code (`CLAUDE_CODE_SESSION_ID`, parallel hook execution) and Hermes Agent (`HERMES_SESSION_ID`, multimodal turn history stripping) are covered by automated unit tests (`tests/test_memory_recall.py`, `tests/test_hermes_bridge.py`) and not run as live interactive harnesses in Section C.
- `memory_write.detect_recall_misses` cross-CLI session detection (`ANTIGRAVITY_CONVERSATION_ID` / `HERMES_SESSION_ID`) is tracked separately in `SIMP-D2-286`.
- `database/ARCHITECTURE.md` §4 (`hooks.db` schema doc) was left untouched pending user confirmation per standing guardrails.

## Dev command appendix

| Command | What it does |
|---|---|
| `source venv/Scripts/activate` | Puts `simplex` and `pytest` on PATH for this Git Bash window (no spend) |
| `python -m pytest tests/test_memory_audit.py ...` | Runs the focused test suite for SIMP-D2-285 (no spend) |
| `ruff check src tests` | Runs Python linter across `src` and `tests` (no spend) |
| `simplex agents sync --check` | Verifies `.agents/` and `.hermes/` generated files match `.claude/` + `AGENTS.md` (no spend) |
| `simplex files audit` | Audits tracked file roles, consistency rules, and file chains (no spend) |
| `simplex memory audit on\|off\|status\|tally\|next\|review\|last` | Manages per-session audit toggle, unreviewed tally/backlog, permanent reviews, and `recall_log` traces (no spend) |
| `simplex memory set-importance <ID> <1-10> [--reason "..."]` | Updates an active memory entry's importance in place without touching content or embedding (no spend) |
| `simplex memory miss <ID>` | Records a recall miss for the current session in `hooks.db` (no spend) |

Nothing here writes anything unless a step says so.
