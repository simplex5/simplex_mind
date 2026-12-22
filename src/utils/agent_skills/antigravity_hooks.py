"""
Tool: Antigravity CLI Lifecycle Hook Adapter (SIMP-D2-276)
Purpose: Translate Antigravity CLI camelCase protojson hook payloads and native tool
         names into the Claude Code snake_case stdin JSON expected by simplex_mind's
         14 existing hook scripts, run the right script(s) per event, and emit strict
         Antigravity protojson on stdout.

Events: SessionStart, PreInvocation, PreToolUse, PostToolUse, Stop.

Guarantees:
- Always exits 0 and prints valid minimal Antigravity JSON (`{}` for SessionStart,
  PreInvocation, PostToolUse; `{"decision": "allow"}` for PreToolUse, Stop) even on
  malformed stdin, unknown event, missing script, subprocess timeout or crash.
- Never prints tracebacks or non-JSON to stdout.
- Keeps all guard logic in the 14 existing scripts (single source of truth).
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

VALID_EVENTS = ("SessionStart", "PreInvocation", "PreToolUse", "PostToolUse", "Stop")


def default_output(event: str) -> Dict[str, Any]:
    """Minimal fail-open Antigravity protojson for `event`."""
    if event in ("PreToolUse", "Stop"):
        return {"decision": "allow"}
    return {}


def translate_tool_call(tool_call: Any) -> Tuple[str, Dict[str, Any]]:
    """Map an Antigravity `toolCall` dict to Claude Code `(tool_name, tool_input)`."""
    if not isinstance(tool_call, dict):
        return ("", {})
    name = str(tool_call.get("name") or "")
    raw_args = tool_call.get("args")
    if raw_args is None:
        raw_args = tool_call.get("arguments")
    if isinstance(raw_args, str):
        try:
            raw_args = json.loads(raw_args)
        except ValueError:
            raw_args = {}
    args: Dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}

    if name == "run_command":
        cmd = args.get("CommandLine")
        desc = args.get("toolSummary")
        return (
            "Bash",
            {
                "command": cmd if cmd is not None else "",
                "description": desc if desc is not None else "",
            },
        )
    if name == "edit_file":
        path = args.get("Path")
        return ("Edit", {"file_path": path if path is not None else ""})
    if name == "write_file":
        path = args.get("Path")
        return ("Write", {"file_path": path if path is not None else ""})
    if name == "read_file":
        path = args.get("Path")
        return ("Read", {"file_path": path if path is not None else ""})
    if name == "invoke_subagent":
        subagent_type = args.get("TypeName")
        description = args.get("Role")
        prompt = args.get("Prompt")
        tool_input: Dict[str, Any] = {
            "subagent_type": subagent_type if subagent_type is not None else "",
            "description": description if description is not None else "",
            "prompt": prompt if prompt is not None else "",
        }
        model = args.get("Model")
        if isinstance(model, str) and model and model != "inherit":
            tool_input["model"] = model
        return ("Agent", tool_input)
    if name == "call_mcp_tool":
        server = args.get("ServerName")
        mcp_tool = args.get("ToolName")
        if isinstance(server, str) and server and isinstance(mcp_tool, str) and mcp_tool:
            tool_name = f"mcp__{server}__{mcp_tool}"
        else:
            tool_name = "call_mcp_tool"
        mcp_args = args.get("Arguments")
        return (tool_name, dict(mcp_args) if isinstance(mcp_args, dict) else {})
    return (name, dict(args))


def _common_fields(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    session_id = payload.get("conversationId") or payload.get("session_id") or "unknown"
    cwd = payload.get("cwd") or str(repo_root)
    transcript_path = payload.get("transcriptPath") or payload.get("transcript_path") or ""
    return {
        "session_id": str(session_id),
        "cwd": str(cwd),
        "transcript_path": str(transcript_path),
    }


def _child_env(repo_root: Path) -> Dict[str, str]:
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(repo_root)
    env["PYTHONUTF8"] = "1"
    return env


def _run_script(
    script_rel: str,
    stdin_payload: Optional[Dict[str, Any]],
    timeout: int,
    extra_args: Tuple[str, ...] = (),
    repo_root: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Invoke a child hook script under `src/utils/agent_skills/` and parse its JSON stdout."""
    root = Path(repo_root) if repo_root is not None else Path(REPO_ROOT)
    script_path = root / "src" / "utils" / "agent_skills" / script_rel
    if not script_path.is_file():
        return None
    cmd = [sys.executable, str(script_path), *extra_args]
    stdin_bytes = (json.dumps(stdin_payload) + "\n").encode("utf-8") if stdin_payload is not None else b""
    try:
        proc = subprocess.run(
            cmd,
            input=stdin_bytes,
            capture_output=True,
            timeout=timeout,
            env=_child_env(root),
            cwd=str(root),
        )
    except Exception:
        return None
    if proc.returncode != 0:
        return None
    text = proc.stdout.decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _extract_context(output: Optional[Dict[str, Any]]) -> str:
    if not isinstance(output, dict):
        return ""
    hso = output.get("hookSpecificOutput")
    if isinstance(hso, dict):
        ctx = hso.get("additionalContext")
        if isinstance(ctx, str) and ctx.strip():
            return ctx
    sys_msg = output.get("systemMessage")
    if isinstance(sys_msg, str) and sys_msg.strip():
        return sys_msg
    return ""


def _inject_response(text: str) -> Dict[str, Any]:
    if not text.strip():
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def _handle_session_start(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    hook_input = {
        "hook_event_name": "SessionStart",
        "source": "startup",
        **_common_fields(payload, repo_root),
    }
    res = _run_script("memory/session_digest.py", hook_input, timeout=25, extra_args=("--hook",), repo_root=repo_root)
    return _inject_response(_extract_context(res))


def _handle_pre_invocation(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    inv_num = payload.get("invocationNum")
    if isinstance(inv_num, int) and not isinstance(inv_num, bool) and inv_num != 0:
        return {}
    prompt = payload.get("lastUserInput")
    if prompt is None:
        prompt = payload.get("prompt")
    hook_input = {
        "hook_event_name": "UserPromptSubmit",
        "prompt": str(prompt) if prompt is not None else "",
        **_common_fields(payload, repo_root),
    }
    blocks: List[str] = []
    for script, timeout in (("memory/protocol_gate.py", 20), ("memory/memory_recall.py", 12)):
        ctx = _extract_context(_run_script(script, hook_input, timeout=timeout, repo_root=repo_root))
        if ctx:
            blocks.append(ctx)
    return _inject_response("\n\n".join(blocks))


def _pretooluse_scripts(tool_name: str) -> List[str]:
    scripts: List[str] = []
    if tool_name in ("Read", "Edit", "Write", "Bash"):
        scripts.append("private_data_guard.py")
    if tool_name in ("Edit", "Write") or tool_name.startswith("mcp__"):
        scripts.append("tickets/pretooluse_gate.py")
    if tool_name in ("Edit", "Write", "Bash") or tool_name.startswith("mcp__"):
        scripts.append("quick_loop_guard.py")
    if tool_name == "Bash":
        scripts.extend(["push_guard.py", "pip_guard.py", "rm_guard.py"])
    if tool_name in ("Agent", "Write"):
        scripts.append("agent_guard.py")
    if tool_name in ("Bash", "Agent", "Write", "Edit"):
        scripts.append("rule_guard.py")
    return scripts


def _handle_pre_tool_use(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    tool_name, tool_input = translate_tool_call(tool_call)
    hook_input: Dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        **_common_fields(payload, repo_root),
    }
    if tool_call.get("id") is not None:
        hook_input["tool_use_id"] = str(tool_call["id"])

    ask_reason: Optional[str] = None
    for script in _pretooluse_scripts(tool_name):
        res = _run_script(script, hook_input, timeout=15, repo_root=repo_root)
        if not isinstance(res, dict):
            continue
        hso = res.get("hookSpecificOutput")
        if not isinstance(hso, dict):
            continue
        decision = hso.get("permissionDecision")
        reason = hso.get("permissionDecisionReason") or res.get("systemMessage")
        if decision == "deny":
            return {
                "decision": "deny",
                "reason": str(reason) if reason else "Blocked by simplex_mind guard",
            }
        if decision == "ask" and ask_reason is None:
            ask_reason = str(reason) if reason else "Confirmation required by simplex_mind guard"
    if ask_reason is not None:
        return {"decision": "ask", "reason": ask_reason}
    return {"decision": "allow"}


def _handle_post_tool_use(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    tool_name, tool_input = translate_tool_call(tool_call)
    err = payload.get("error")
    tool_response: Dict[str, Any] = (
        {"exit_code": 1, "is_error": True, "stderr": str(err)}
        if err
        else {"exit_code": 0}
    )
    hook_input: Dict[str, Any] = {
        "hook_event_name": "PostToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": tool_response,
        **_common_fields(payload, repo_root),
    }
    if tool_call.get("id") is not None:
        hook_input["tool_use_id"] = str(tool_call["id"])

    if tool_name in ("Bash", "Edit", "Write", "Read") or tool_name.startswith("mcp__"):
        _run_script("evidence_capture.py", hook_input, timeout=10, repo_root=repo_root)
    return {}


def _handle_stop(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _run_script(
        "conversation/conversation_ingest.py",
        None,
        timeout=25,
        extra_args=("--quiet", "--log"),
        repo_root=repo_root,
    )
    continuation = bool(payload.get("continuationActive"))
    hook_input = {
        "hook_event_name": "Stop",
        "stop_hook_active": continuation,
        **_common_fields(payload, repo_root),
    }
    verify_res = _run_script("verification_stop.py", hook_input, timeout=10, repo_root=repo_root)
    doctor_res = _run_script("doctor_stop.py", hook_input, timeout=25, repo_root=repo_root)
    if continuation:
        return {"decision": "allow"}

    msgs: List[str] = []
    if isinstance(verify_res, dict):
        msg = verify_res.get("systemMessage")
        if isinstance(msg, str) and "[verify-gate:" in msg:
            msgs.append(msg)
    if isinstance(doctor_res, dict):
        msg = doctor_res.get("systemMessage")
        if isinstance(msg, str) and "DEGRADED" in msg:
            msgs.append(msg)
    if msgs:
        return {"decision": "continue", "reason": "\n".join(msgs)}
    return {"decision": "allow"}


_HANDLERS = {
    "SessionStart": _handle_session_start,
    "PreInvocation": _handle_pre_invocation,
    "PreToolUse": _handle_pre_tool_use,
    "PostToolUse": _handle_post_tool_use,
    "Stop": _handle_stop,
}


def handle_event(event: str, payload: Dict[str, Any], repo_root: Optional[Path] = None) -> Dict[str, Any]:
    handler = _HANDLERS.get(event)
    if handler is None:
        return default_output(event)
    root = Path(repo_root) if repo_root is not None else Path(REPO_ROOT)
    return handler(payload, root)


def main(argv: Optional[List[str]] = None, stdin_bytes: Optional[bytes] = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    event = args[0] if args else ""
    try:
        raw = sys.stdin.buffer.read() if stdin_bytes is None else stdin_bytes
        if raw.strip():
            payload = json.loads(raw.decode("utf-8-sig"))
            if not isinstance(payload, dict):
                out = default_output(event)
            else:
                out = handle_event(event, payload)
        else:
            out = handle_event(event, {})
    except Exception:
        out = default_output(event)
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        ev = sys.argv[1] if len(sys.argv) > 1 else ""
        print(json.dumps(default_output(ev)))
        sys.exit(0)
