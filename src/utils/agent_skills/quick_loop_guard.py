"""
Tool: Quick Loop Guard (PreToolUse hook — SIMP-D2-304)
Purpose: Circuit breaker for repeated same-check failures in Quick mode.
         When the same test/lint/build check fails N consecutive times
         (default 3, configurable via config.json `quick_failure_threshold`
         or `SIMPLEX_QUICK_FAILURE_THRESHOLD`) within one user turn, block
         further code mutations and further test/lint/build runs so the agent
         stops looping and asks the user how to proceed.

Design (user decision SIMP-M-D2-372, Option A; fixes SIMP-D4-013):
- Active only in Quick mode (default when MODE_HOOK is absent and the session's
  most recently touched active ticket carries no Careful size, or explicit user
  "quick"); Careful (typed or agent-raised via a sized ticket), Debug, and Talk
  sessions are never blocked here.
- Delegated subagents (`agent_type` set) are never blocked here.
- Counts consecutive failures of the SAME check `(kind, normalized_command)`
  from hooks.db `evidence` rows newer than the current user turn boundary
  (`hook_state.TURN_HOOK`, stamped by protocol_gate.py on real user prompts).
- Before the breaker trips, a pass (`passed=1`) of THAT SAME check clears its
  streak; an unrelated passing check never clears a failing check's streak.
  Once tripped, all test/lint/build runs are blocked until the user's next real
  prompt advances `TURN_HOOK` and resets all streaks.
- When tripped, blocks code mutations (Edit/Write/NotebookEdit/MultiEdit on
  non-doc/non-scratch paths and non-read-only manifest MCP edit tools) and
  further test/lint/build shell runs; inspection tools (Read/Grep/Glob,
  read-only git/shell), doc/scratch notes (`.md`/`.txt`/`.rst`/`.adoc` or under
  `.work/`), and ticket/memory bookkeeping remain allowed so the agent can
  inspect and log findings before replying.
- Tells the agent to report the repeated failure and offer: `debug:` (cause
  unproven), `careful:` (cause clear, needs review), or a free-form redirect.
- Logs every trigger/deny in hooks.db `hook_events` (`hook='quick_loop_guard'`,
  `check_name='streak'`, `outcome='denied'`).
- Fail-open: any crash logs `degraded` and prints a once-per-session marker
  `[quick-loop-guard degraded: <ExceptionType> — run doctor.py]`.
"""

import json
import os
import posixpath
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from .project_relay import fastcheck, generated
except ImportError:
    from project_relay import fastcheck, generated


def fast_not_an_edit(raw: bytes) -> bool:
    """True only for an MCP call that is not a manifest edit tool: exits
    before loading heavier modules (same pattern as pretooluse_gate.py)."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        return fastcheck.not_an_mcp_edit(
            data.get("tool_name"),
            fastcheck.clean_session(data.get("session_id", "unknown")),
        )
    except Exception:
        return False


_HOOK_INPUT = None
if __name__ == "__main__":
    try:
        _HOOK_INPUT = sys.stdin.buffer.read()
    except Exception:
        sys.exit(0)
    if fast_not_an_edit(_HOOK_INPUT):
        sys.exit(0)

try:
    from ._common import REPO_ROOT as _REPO_ROOT, connect_db
    from . import evidence_capture, project_resolver
    from .memory import hook_state
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT, connect_db
    import evidence_capture
    import project_resolver
    from memory import hook_state

HOOK = "quick_loop_guard"
DEFAULT_THRESHOLD = 3
ENV_THRESHOLD = "SIMPLEX_QUICK_FAILURE_THRESHOLD"
CONFIG_KEY = "quick_failure_threshold"
CHECK_KINDS = ("test", "lint", "build")
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}

_CHAIN_SPLIT_RE = re.compile(r"&&|\|\||[;|\n]")
_BOOKKEEPING_SCRIPT_RE = re.compile(
    r"\b(?:ticket_(?:create|update|read|list|merge)|memory_(?:write|read|retire|restore)|"
    r"hybrid_search|conversation_read)\.py\b",
    re.I,
)
_BOOKKEEPING_CLI_RE = re.compile(
    r"(?:^|(?<=[\s;&|(]))(?:[^\s;&|()'\"]*[/\\])?simplex(?:\.exe)?\s+(?:ticket|memory|history)\b",
    re.I,
)


def threshold() -> int:
    """Consecutive same-check failures that trip the breaker: env
    SIMPLEX_QUICK_FAILURE_THRESHOLD, else config.json `quick_failure_threshold`,
    else DEFAULT_THRESHOLD (3). Return 0 to disable."""
    raw_env = os.environ.get(ENV_THRESHOLD)
    if raw_env is not None and raw_env.strip() != "":
        try:
            val = int(raw_env.strip())
            if val >= 0:
                return val
        except ValueError:
            pass
    try:
        cfg = json.loads((Path(_REPO_ROOT) / "database" / "config.json").read_text(encoding="utf-8"))
        val = cfg.get(CONFIG_KEY)
        if isinstance(val, int) and not isinstance(val, bool) and val >= 0:
            return val
    except Exception:
        pass
    return DEFAULT_THRESHOLD


def normalize_check_key(scope) -> str:
    """Canonical command string for same-check streak grouping."""
    return " ".join(str(scope or "").strip().split())


def _strip_quoted_and_heredocs(command: str) -> str:
    """Strip heredoc bodies and empty quoted strings so notes/grep arguments
    naming 'pytest' or 'npm test' are never mistaken for test executions, while
    preserving quoted path slots like `npm --prefix "" test`."""
    no_heredoc = evidence_capture._HEREDOC_RE.sub(r"\3", command or "")
    return evidence_capture._QUOTED_RE.sub('""', no_heredoc)


def _is_bookkeeping_command(command: str) -> bool:
    """True when a shell command performs only ticket/memory/history bookkeeping
    (no chained check command alongside it)."""
    bare = _strip_quoted_and_heredocs(command)
    parts = [p.strip() for p in _CHAIN_SPLIT_RE.split(bare) if p.strip()]
    if not parts:
        return False
    # Allow leading `cd <dir>` followed by a bookkeeping command, or a single bookkeeping command.
    has_bookkeeping = False
    for part in parts:
        if re.match(r"^(?:cd|pushd|set|export)\b", part, re.I):
            continue
        if _BOOKKEEPING_SCRIPT_RE.search(part) or _BOOKKEEPING_CLI_RE.search(part):
            has_bookkeeping = True
            continue
        return False
    return has_bookkeeping


def _stamped_project(session_id: str):
    stamp = hook_state.get_state(hook_state.SESSION_HOOK, session_id)
    project = stamp.get("project") if isinstance(stamp, dict) else None
    return project if isinstance(project, str) and project else None


def _is_mcp_mutation(session_id: str, tool: str, tool_input: dict) -> bool:
    if not (isinstance(tool, str) and tool.startswith("mcp__")):
        return False
    proj = _stamped_project(session_id)
    if tool not in generated.watched_edit_tools(proj):
        return False
    action = (tool_input or {}).get("action")
    if isinstance(action, str) and action in generated.watched_read_only_actions(proj).get(tool, ()):
        return False
    return True


def _is_doc_or_scratch_edit(tool_input: dict) -> bool:
    """True when an Edit/Write targets a docs-only suffix (.md/.txt/.rst/.adoc)
    or a `.work/` scratch folder so the agent can record notes/handovers while
    the breaker is tripped (SIMP-D4-013)."""
    raw = str((tool_input or {}).get("file_path") or (tool_input or {}).get("notebook_path") or "").strip()
    if not raw:
        return False
    norm_str = posixpath.normpath(raw.replace("\\", "/"))
    norm = Path(norm_str)
    if norm.suffix.lower() in evidence_capture.DOC_SUFFIXES:
        return True
    return ".work" in norm.parts


def is_blocked_tool(session_id: str, tool: str, tool_input: dict) -> bool:
    """True when this tool call is a code mutation or a test/lint/build run
    that should be stopped while the Quick-mode breaker is tripped.
    Read/search/inspection, doc/scratch notes, and ticket/memory bookkeeping
    always return False."""
    if tool in EDIT_TOOLS:
        return not _is_doc_or_scratch_edit(tool_input)
    if tool in SHELL_TOOLS:
        command = str((tool_input or {}).get("command") or "")
        if not command.strip() or _is_bookkeeping_command(command):
            return False
        cleaned = _strip_quoted_and_heredocs(command)
        return evidence_capture.classify(cleaned) in CHECK_KINDS
    if isinstance(tool, str) and tool.startswith("mcp__"):
        return _is_mcp_mutation(session_id, tool, tool_input)
    return False


def _agent_raised_careful(session_id: str) -> bool:
    """True when no explicit user mode is set and the most recently touched
    active ticket in this session carries a Careful size (S/M/L; SIMP-D4-013).
    Checks the brain DB and (when stamped) the session's project DB read-only.
    Fail-open to False so a missing or unreadable DB never disables the guard."""
    try:
        session_start = hook_state.get_session_start(session_id)
        if not session_start:
            return False
        candidates = [Path(_REPO_ROOT) / "database" / "tickets.db"]
        proj = _stamped_project(session_id)
        if proj:
            try:
                proj_db = Path(project_resolver.get_ticket_db_path(proj))
                if proj_db.resolve() != candidates[0].resolve():
                    candidates.append(proj_db)
            except Exception:
                pass

        newest_ts = ""
        newest_size = ""
        for db_path in candidates:
            if not db_path.is_file():
                continue
            con = None
            try:
                con = connect_db(f"file:{db_path.as_posix()}?mode=ro", uri=True)
                cols = {r[1] for r in con.execute("PRAGMA table_info(tickets)").fetchall()}
                if "size" not in cols:
                    continue
                row = con.execute(
                    "SELECT COALESCE(updated_at, created_at) AS ts, size FROM tickets "
                    "WHERE status IN ('open', 'in_progress', 'pending_user_verification') "
                    "AND (created_at >= ? OR updated_at >= ?) "
                    "ORDER BY COALESCE(updated_at, created_at) DESC, id DESC LIMIT 1",
                    (session_start, session_start),
                ).fetchone()
                if row and (row[0] or "") >= newest_ts:
                    newest_ts = row[0] or ""
                    newest_size = (row[1] or "").strip()
            except Exception:
                continue
            finally:
                if con is not None:
                    con.close()
        return bool(newest_size)
    except Exception:
        return False


def _session_mode(session_id: str) -> str:
    state = hook_state.get_state(hook_state.MODE_HOOK, session_id)
    if isinstance(state, dict):
        mode = state.get("mode")
        if isinstance(mode, str) and mode:
            return mode.strip().lower()
    if _agent_raised_careful(session_id):
        return "careful"
    return "quick"


def _turn_evidence_id(session_id: str) -> int:
    state = hook_state.get_state(hook_state.TURN_HOOK, session_id)
    if isinstance(state, dict):
        try:
            return max(0, int(state.get("evidence_id", 0)))
        except (TypeError, ValueError):
            return 0
    return 0


def failure_streaks(session_id: str, since_evidence_id: int = 0) -> dict:
    """Active same-check failure streaks for `session_id` after `since_evidence_id`.
    Returns `{(kind, norm_cmd): {"count": n, "last_id": id, "command": raw_scope}}`.
    Only a pass (`passed=1`) of the SAME `(kind, norm_cmd)` clears its streak."""
    conn = hook_state._open_read_only()
    if conn is None:
        return {}
    try:
        rows = conn.execute(
            "SELECT id, kind, passed, scope FROM evidence "
            "WHERE session_id = ? AND id > ? AND kind IN ('test', 'lint', 'build') "
            "AND passed IN (0, 1) ORDER BY id ASC",
            (session_id, int(since_evidence_id)),
        ).fetchall()
    finally:
        conn.close()

    streaks = {}
    for row_id, kind, passed, scope in rows:
        key = (kind, normalize_check_key(scope))
        if passed == 0:
            cur = streaks.get(key)
            count = (cur["count"] + 1) if cur else 1
            streaks[key] = {
                "count": count,
                "last_id": int(row_id),
                "command": (scope or "").strip() or kind,
            }
        elif passed == 1:
            streaks.pop(key, None)
    return streaks


def _format_deny(kind: str, command: str, count: int, limit: int):
    marker = f"[quick-loop-guard: {kind} failed {count}x in one turn — stop and ask the user]"
    reason = (
        f"Quick loop guard (SIMP-D2-304): the same {kind} check failed {count} consecutive times "
        f"in this user turn (threshold {limit}): `{command}`.\n"
        f"Stop editing code and stop re-running checks. Report the repeated failure clearly to "
        f"the user and ask how to proceed, offering:\n"
        f"- `debug:` if the root cause is still unproven (stop editing and prove the cause first)\n"
        f"- `careful:` if the root cause is clear but the fix needs review and structure\n"
        f"- a new direction or instruction (including continuing in Quick with a different approach)\n"
        f"Read/inspection tools, read-only git, doc/scratch notes (.md/.work/), and ticket/memory "
        f"bookkeeping remain allowed so you can inspect or log findings before replying. The breaker "
        f"resets on the user's next real prompt (before it trips, a passing run of this check clears "
        f"its failure streak)."
    )
    return marker, reason


def decide(session_id: str, tool: str, tool_input: dict, agent_type=None):
    """Return ('allow', why, None, None) or ('deny', log_reason, marker, deny_reason)."""
    if agent_type:
        return ("allow", "subagent", None, None)
    if not is_blocked_tool(session_id, tool, tool_input):
        return ("allow", "not-gated", None, None)
    mode = _session_mode(session_id)
    if mode != "quick":
        return ("allow", f"mode:{mode}", None, None)
    limit = threshold()
    if limit <= 0:
        return ("allow", "disabled", None, None)
    since_id = _turn_evidence_id(session_id)
    streaks = failure_streaks(session_id, since_id)
    tripped = [(key, info) for key, info in streaks.items() if info["count"] >= limit]
    if not tripped:
        return ("allow", "below-threshold", None, None)
    (kind, _), info = max(tripped, key=lambda item: (item[1]["last_id"], item[1]["count"]))
    cmd = info["command"]
    count = info["count"]
    marker, deny_reason = _format_deny(kind, cmd, count, limit)
    log_reason = f"{kind} x{count} (threshold={limit}) tool={tool}: {cmd[:140]}"
    return ("deny", log_reason, marker, deny_reason)


def main() -> int:
    t0 = time.time()
    try:
        raw = _HOOK_INPUT if _HOOK_INPUT is not None else sys.stdin.buffer.read()
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}
    agent_type = data.get("agent_type")

    try:
        verdict, log_reason, marker, deny_reason = decide(session_id, tool, tool_input, agent_type)
        if verdict == "deny":
            hook_state.log_event(
                HOOK,
                session_id,
                "streak",
                "denied",
                reason=log_reason[:300],
                duration_ms=int((time.time() - t0) * 1000),
            )
            print(json.dumps({
                "systemMessage": marker,
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": deny_reason,
                },
            }))
        return 0
    except Exception as e:
        state = hook_state.get_state(HOOK, session_id) or {}
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state(HOOK, session_id, state)
            print(json.dumps({
                "systemMessage": f"[quick-loop-guard degraded: {type(e).__name__} — run doctor.py]",
            }))
        hook_state.log_event(
            HOOK,
            session_id,
            "invocation",
            "degraded",
            reason=type(e).__name__,
            duration_ms=int((time.time() - t0) * 1000),
        )
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
