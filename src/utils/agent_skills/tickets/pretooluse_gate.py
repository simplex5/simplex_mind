"""
Tool: Ticket Gate (PreToolUse hook — SIMP-D2-039)
Purpose: Deterministic enforcement of the hardest rule in CLAUDE.md — "create a
         ticket before any work that edits files. No exceptions." That rule is
         condition-shaped prose, and the SIMP-D2-017 analysis measured that
         condition-shaped instructions fire ~0% of the time. protocol_gate
         proved the fix: detect the condition in code, inject the demand.

Fires on the plain edit tools (Edit/Write/NotebookEdit/MultiEdit) and every
mcp__ tool (settings.json: an exact list and a separate `^mcp__` group). Of the
MCP tools it gates two kinds:
- the Unity MCP authoring tools (apply_text_edits, script_apply_edits,
  create/delete/manage_script, manage_asset, manage_prefabs, manage_material,
  execute_code — SIMP-D2-049: the gameplay-implementer's main write surface
  bypassed the gate entirely), kept until plan step C13 (memory #574).
  Read-only actions (manage_asset search/get_info, manage_script read, …) are
  skipped;
- the projects' MCP edit tools (project layer spec 5.1, SIMP-D2-177): those the
  generation record (project_relay/generated.py) lists as edits for any generated
  project or for the project this session's SessionStart stamp names (plan step
  C12a: projects sit side by side, so every session, branch mode too, watches
  all of them). The gate still routes to the session's own ticket database.
Any other MCP tool is not gated. Run as the hook, such a call is told apart by
fast_not_an_edit() (project_relay/fastcheck.py) before the memory package and
the resolver load, and exits writing nothing (memory #575). MCP paths are
Assets-relative or scheme-qualified, never absolute, so they cannot be
containment-checked: a gated MCP tool's relative target runs the gate.

Subagent semantics (measured 2026-09-05, SIMP-D2-049): a subagent's PreToolUse
payload carries the PARENT session_id (a haiku subagent's Write landed in
hooks.db under the orchestrator's id), so the warn-once budget and the
session_start stamp are shared across the whole session — one warning covers
the orchestrator and every subagent it dispatches. session_start comes from
the SessionStart hook's stamp (SIMP-D2-108), else protocol_gate's first-prompt
stamp, else this gate's first call minus 120 s. When the
active project's ticket DB (brain DB on master/develop) has NO open,
in_progress or pending_user_verification ticket created or touched since the
session started, it injects a
warn-once demand to create one (SIMP-D2-071 — the original any-open-ticket
check never fired in 2,177 invocations because backlog tickets always exist).

v1 is warn-only, never deny: every decision is logged to hooks.db, and that
false-positive record is what justifies (or vetoes) a future deny mode.
Bash-mutation detection is explicitly out of scope — classifying which Bash
commands mutate files is a false-positive minefield.

Guarantees:
- Always exits 0 (fail-open) — a broken gate must never block an edit.
- Never emits a permissionDecision: the harness's normal permission flow is
  untouched (an accidental "allow" would silently bypass the user's prompts).
- Read-only on the ticket DB; its only writes go to database/hooks.db.
- Warns at most once per session; repeated no-ticket edits stay silent.
- Skips paths outside the brain repo and all registered project paths —
  scratchpads, plan files, and harness auto-memory need no tickets.
- Visible markers: `[ticket-gate: no ticket created or touched this session]` on warn,
  `[ticket-gate degraded: ...]` once per session when the check itself breaks.
"""

import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Standard library only: the fast check below runs before anything heavy loads.
try:
    from ..project_relay import fastcheck, generated
except ImportError:
    from project_relay import fastcheck, generated

MCP_AUTHORING_TOOLS = {
    "mcp__UnityMCP__apply_text_edits", "mcp__UnityMCP__script_apply_edits",
    "mcp__UnityMCP__create_script", "mcp__UnityMCP__delete_script",
    "mcp__UnityMCP__manage_script", "mcp__UnityMCP__manage_asset",
    "mcp__UnityMCP__manage_prefabs", "mcp__UnityMCP__manage_material",
    "mcp__UnityMCP__execute_code",
}


def fast_not_an_edit(raw: bytes) -> bool:
    """True only for an MCP call that cannot be gated: not in MCP_AUTHORING_TOOLS
    and not in the generation record's edit lists of the generated projects and
    of the project this session's SessionStart stamp names. Decided by
    project_relay/fastcheck.py, standard library only (memory #575), so the memory
    package, which loads fastembed (about 0.5 s), the resolver and PyYAML are never
    imported for it. Any doubt or failure answers False and the full path decides."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        return fastcheck.not_an_mcp_edit(data.get("tool_name"),
                                         fastcheck.clean_session(data.get("session_id", "unknown")),
                                         always=MCP_AUTHORING_TOOLS)
    except Exception:
        return False


# Run as the hook (every MCP call reaches it, SIMP-D2-177): an MCP call that
# cannot be gated exits here, writing nothing, before the heavy imports below.
_HOOK_INPUT = None
if __name__ == "__main__":
    try:
        _HOOK_INPUT = sys.stdin.buffer.read()
    except Exception:
        sys.exit(0)
    if fast_not_an_edit(_HOOK_INPUT):
        sys.exit(0)

try:
    from .. import project_resolver
    from ..memory import hook_state
    from .._common import REPO_ROOT as _REPO_ROOT
except ImportError:
    import project_resolver
    from _common import REPO_ROOT as _REPO_ROOT
    from memory import hook_state

GATED_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"} | MCP_AUTHORING_TOOLS
# action= values on the routed MCP tools that never mutate the project
READ_ONLY_ACTIONS = {
    "mcp__UnityMCP__manage_script": {"read"},
    "mcp__UnityMCP__manage_asset": {"search", "get_info", "get_components"},
    "mcp__UnityMCP__manage_prefabs": {"get_info", "get_hierarchy",
                                      "open_prefab_stage", "close_prefab_stage"},
}
_MCP_URI_PREFIXES = ("mcpforunity://path/", "file://")
FALLBACK_GRACE_SECONDS = 120  # own-stamp fallback looks back this far (ticket minted just before the first edit)

DEMAND = (
    "<ticket-gate> Deterministic protocol check (SIMP-D2-039/071): a file-editing "
    "tool call is starting but NO open, in_progress or pending_user_verification "
    "ticket in the routed DB has been created or touched since this session started. "
    "CLAUDE.md hard rule: "
    "create a ticket before any work that edits files. Create one NOW via "
    "ticket_create.py (or simplex ticket create), or move the ticket you are "
    "working under to in_progress / add a note to it, before continuing — this "
    "warning fires once per session. If you are a delegated subagent, do NOT mint "
    "a ticket — the orchestrator owns tickets; report the missing ticket in your "
    "report instead. </ticket-gate>"
)


def _managed_roots() -> list:
    """The brain repo + every registered project path — the places where the
    ticket rule applies. Everything else (scratchpads, plan files, harness
    config) is none of this gate's business."""
    roots = [Path(_REPO_ROOT).resolve()]
    try:
        for proj in project_resolver.get_all_projects():
            try:
                roots.append(Path(proj["path"]).expanduser().resolve())
            except OSError:
                continue
    except Exception:
        pass  # resolver trouble → gate still guards the brain repo itself
    return roots


def _stamped_project(session_id: str):
    """The project this session's SessionStart stamp names, or None (branch
    mode, no stamp). Read from the stamp alone, as protocol_gate.stamped_project
    does: the live setting and SIMPLEX_PROJECT never choose the edit list (spec
    5.1), and no git call is spent on every MCP tool call."""
    stamp = hook_state.get_state(hook_state.SESSION_HOOK, session_id)
    project = stamp.get("project") if isinstance(stamp, dict) else None
    return project if isinstance(project, str) and project else None


def _manifest_edit_tool(session_id: str, tool) -> bool:
    """True for an MCP tool the generation record lists as an edit for any
    generated project or for this session's stamped project (SIMP-D2-177; every
    session watches them all since plan step C12a)."""
    if not (isinstance(tool, str) and tool.startswith("mcp__")):
        return False
    return tool in generated.watched_edit_tools(_stamped_project(session_id))


def _read_only_action(data: dict) -> bool:
    """True for MCP calls whose action= cannot mutate the project (SIMP-D2-049)."""
    ro = READ_ONLY_ACTIONS.get(data.get("tool_name"))
    if not ro:
        return False
    return (data.get("tool_input") or {}).get("action") in ro


def _target_path(data: dict) -> Path:
    """Best-effort path of the file being edited, resolved against the hook's cwd.
    MCP payloads carry uri/path/prefab_path (Assets-relative or
    mcpforunity://path/…); a relative MCP target returns None so the gate runs
    — the Unity project is always inside a registered project path. Only gated
    tools get here, so an MCP tool is the Unity set or a manifest edit tool."""
    tool_input = data.get("tool_input") or {}
    raw = (tool_input.get("file_path") or tool_input.get("notebook_path")
           or tool_input.get("uri") or tool_input.get("path")
           or tool_input.get("prefab_path") or "")
    if not raw:
        return None
    for prefix in _MCP_URI_PREFIXES:
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    p = Path(raw)
    if not p.is_absolute():
        if str(data.get("tool_name") or "").startswith("mcp__"):
            return None
        p = Path(data.get("cwd") or ".") / p
    return p.resolve()


def _session_start(session_id: str, state: dict) -> str:
    """UTC 'YYYY-MM-DD HH:MM:SS' the session began, in preference order:
    1. the SessionStart stamp (hook_state.stamp_session_start, written by
       session_digest --hook before anything else runs — SIMP-D2-108);
    2. protocol_gate's stamp (first user prompt) — older sessions;
    3. this gate's first invocation minus FALLBACK_GRACE_SECONDS.
    Why 1 exists: a '! cmd' prompt never fires UserPromptSubmit, so a session
    that touches a ticket via '! simplex ticket update' and then edits had no
    protocol_gate stamp, and the 120 s fallback missed a touch made 135 s
    before the first edit (round 16, 2026-09-07). Persisted in this gate's
    own state so it stays stable for the session."""
    if state.get("session_start"):
        return state["session_start"]
    start = hook_state.get_session_start(session_id)  # SIMP-D2-108: the SessionStart stamp
    if not start:
        pg = hook_state.get_state("protocol_gate", session_id)
        start = pg.get("session_start") if isinstance(pg, dict) else None
    if not start:
        start = (datetime.now(timezone.utc) - timedelta(seconds=FALLBACK_GRACE_SECONDS)
                 ).strftime("%Y-%m-%d %H:%M:%S")
    state["session_start"] = start
    return start


def _has_session_ticket(session_start: str) -> list:
    """Read-only check in the routed ticket DB (active project, brain fallback):
    the ids of the open/in_progress/pending_user_verification tickets that were
    created or touched (status change, note, edit -> updated_at) since the
    session started, newest updated_at first. The gate reads the list for its
    truthiness ([] = no session ticket); memory_recall takes the newest few as
    the tickets in play (SIMP-L3-033).
    pending_user_verification counts (SIMP-D2-099): review-round work —
    re-issued checklists, notes, fixes from the user's marks — legitimately
    happens under a parked ticket, and the v2 gate nagged on every such Write.

    SIMP-D2-071: the v1 check ("does ANY open ticket exist") never fired in
    2,177 invocations over 30 days because every DB always has open backlog
    tickets — a gate that cannot trip enforces nothing. "Touched this session"
    is the smallest signal that work is actually happening under a ticket."""
    db_path = Path(project_resolver.get_ticket_db_path(None))
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT id FROM tickets "
            "WHERE status IN ('open', 'in_progress', 'pending_user_verification') "
            "AND (created_at >= ? OR updated_at >= ?) "
            "ORDER BY COALESCE(updated_at, created_at) DESC, id DESC",
            (session_start, session_start),
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        con.close()


def main() -> int:
    t0 = time.time()
    try:
        raw = _HOOK_INPUT if _HOOK_INPUT is not None else sys.stdin.buffer.read()
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload — nothing sane to do, fail open
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    project_resolver.use_session(session_id)   # resolve through this session's stamp (SIMP-D1-121)

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("ticket_gate", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    tool = data.get("tool_name")
    if tool not in GATED_TOOLS and not _manifest_edit_tool(session_id, tool):
        return _done("skipped", "ungated-tool")
    if _read_only_action(data):
        return _done("skipped", "read-only-action")

    state = hook_state.get_state("ticket_gate", session_id) or {}

    target = _target_path(data)
    if target is not None:
        try:
            if not any(target.is_relative_to(root) for root in _managed_roots()):
                return _done("skipped", "outside-managed-paths")
        except Exception:
            pass  # containment check trouble → treat as managed, keep checking

    try:
        if not state.get("session_start"):
            _session_start(session_id, state)
            hook_state.set_state("ticket_gate", session_id, state)  # stamp once, keep stable
        if _has_session_ticket(state["session_start"]):
            return _done("skipped", "session-ticket-exists")
    except Exception as e:
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("ticket_gate", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[ticket-gate degraded: ticket DB unreadable ({type(e).__name__}) "
                              f"— run doctor.py]"}))
        return _done("degraded", type(e).__name__)

    if state.get("warned"):
        return _done("skipped", "already-warned")
    state["warned"] = True
    hook_state.set_state("ticket_gate", session_id, state)

    print(json.dumps({
        "systemMessage": "[ticket-gate: no ticket created or touched this session — "
                         "demanded one before this edit]",
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": DEMAND,
        },
    }))
    return _done("fired", "no-session-ticket")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
