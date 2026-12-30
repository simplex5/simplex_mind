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
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

VALID_EVENTS = ("SessionStart", "PreInvocation", "PreToolUse", "PostToolUse", "Stop")
# Antigravity built-in subagents whose harness prompt requires a specific non-inherit
# default Model (never pro/XHigh); treated like "inherit" rather than a user override
# (SIMP-D4-015). Any other model (e.g. "pro") still passes through to agent_guard.
BUILTIN_DEFAULT_MODELS: Dict[str, str] = {"browser": "flash"}
TRANSCRIPT_TAIL_BYTES = 256 * 1024
TRANSCRIPT_MAX_OUTPUT_CHARS = 16_000
RESULT_PREAMBLE_MAX_CHARS = 1024
AGY_READ_MAX_LINES = 800
AGY_READ_MAX_BYTES = 46_080
_READ_PREAMBLE_MAX_CHARS = 300
_READ_PREAMBLE_MAX_LINES = 5
_SHOWING_LINES_RE = re.compile(r"^Showing lines (\d+)-(\d+) of (\d+)\s*$")
_PARTIAL_READ_RE = re.compile(
    r"^Partial read \(lines (\d+)-(\d+) of (\d+)\)\.\s+Showing bytes (\d+)-(\d+) of (\d+)"
)


def default_output(event: str) -> Dict[str, Any]:
    """Minimal fail-open Antigravity protojson for `event`."""
    if event in ("PreToolUse", "Stop"):
        return {"decision": "allow"}
    return {}


def _extract_tool_args(tool_call: Dict[str, Any]) -> Dict[str, Any]:
    raw_args = tool_call.get("args")
    if raw_args is None:
        raw_args = tool_call.get("arguments")
    if isinstance(raw_args, str):
        try:
            raw_args = json.loads(raw_args)
        except ValueError:
            raw_args = {}
    return raw_args if isinstance(raw_args, dict) else {}


def translate_tool_call(
    tool_call: Any, *, expected_model: Optional[str] = None
) -> Tuple[str, Dict[str, Any]]:
    """Map an Antigravity `toolCall` dict to Claude Code `(tool_name, tool_input)`."""
    if not isinstance(tool_call, dict):
        return ("", {})
    name = str(tool_call.get("name") or "")
    args = _extract_tool_args(tool_call)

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
        read_input: Dict[str, Any] = {"file_path": path if path is not None else ""}
        start = args.get("StartLine")
        end = args.get("EndLine")
        byte_offset = args.get("ByteOffset")
        if start is not None:
            read_input["offset"] = start
        elif isinstance(byte_offset, int) and not isinstance(byte_offset, bool) and byte_offset > 0:
            # Mid-file continuation read: mark offset > 1 so evidence_capture._whole_read() is False.
            read_input["offset"] = max(2, byte_offset)
        if end is not None:
            try:
                start_i = int(start) if start is not None else 1
                read_input["limit"] = max(1, int(end) - start_i + 1)
            except (TypeError, ValueError):
                read_input["limit"] = end
        return ("Read", read_input)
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
        default_model = BUILTIN_DEFAULT_MODELS.get(str(subagent_type or ""))
        if (
            isinstance(model, str)
            and model
            and model not in ("inherit", default_model)
            and not (expected_model is not None and model == expected_model)
        ):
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
    fields: Dict[str, Any] = {
        "session_id": str(session_id),
        "cwd": str(cwd),
        "transcript_path": str(transcript_path),
    }
    agent_type = payload.get("agentType") or payload.get("agent_type")
    if isinstance(agent_type, str) and agent_type.strip():
        fields["agent_type"] = agent_type.strip()
    return fields


def _advisory_path(repo_root: Path, session_id: str) -> Path:
    clean = re.sub(r"[^A-Za-z0-9_-]", "_", str(session_id or "unknown"))[:64] or "unknown"
    return Path(repo_root) / "database" / "relay-state" / "agy-advisory" / f"{clean}.json"


def _queue_advisory(repo_root: Path, session_id: str, messages: List[str]) -> None:
    """Persist non-blocking PreToolUse advisory notices so the next PreInvocation
    can surface them via injectSteps (Antigravity PreToolUse has no injectSteps;
    SIMP-D4-015). Fail-open: any I/O error is silently ignored."""
    cleaned = [m.strip() for m in messages if isinstance(m, str) and m.strip()]
    if not cleaned:
        return
    try:
        path = _advisory_path(repo_root, session_id)
        existing: List[str] = []
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, list):
                    existing = [m for m in loaded if isinstance(m, str) and m.strip()]
            except Exception:
                existing = []
        for msg in cleaned:
            if msg not in existing:
                existing.append(msg)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(existing), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


def _pop_advisories(repo_root: Path, session_id: str) -> List[str]:
    """Drain and clear queued PreToolUse advisories for `session_id` (fail-open)."""
    try:
        path = _advisory_path(repo_root, session_id)
        if not path.is_file():
            return []
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        finally:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass
        if isinstance(loaded, list):
            return [m.strip() for m in loaded if isinstance(m, str) and m.strip()]
        return []
    except Exception:
        return []


def _bound_output(text: str, max_chars: int = TRANSCRIPT_MAX_OUTPUT_CHARS) -> str:
    """Cap captured tool output while keeping both the head preamble and tail."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 4005:
        return text[:max_chars]
    return text[:4000] + "\n...\n" + text[-(max_chars - 4005):]


def _parse_result_response(result: Any) -> Optional[Dict[str, Any]]:
    """Parse `run_command` exit_code and bounded stdout from Antigravity PostToolUse `result`."""
    if isinstance(result, str):
        if not result:
            return None
        resp: Dict[str, Any] = {}
        # Antigravity emits status lines before `Command output:`; cap to the preamble
        # so command stdout can never spoof `Command exited with code N.`.
        preamble = re.split(
            r"(?:^|\r?\n)Command output:",
            result[:RESULT_PREAMBLE_MAX_CHARS],
            maxsplit=1,
        )[0]
        m = re.search(r"^Command exited with code (\d+)\b", preamble, re.M)
        if m:
            resp["exit_code"] = int(m.group(1))
        resp["stdout"] = _bound_output(result)
        return resp
    if isinstance(result, dict):
        resp = {}
        for key in ("exit_code", "exitCode", "returncode"):
            val = result.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                resp["exit_code"] = val
                break
        for key in ("stdout", "output", "content", "text"):
            val = result.get(key)
            if isinstance(val, str) and val:
                resp["stdout"] = _bound_output(val)
                break
        stderr_val = result.get("stderr")
        if isinstance(stderr_val, str) and stderr_val:
            resp["stderr"] = _bound_output(stderr_val)
        return resp if resp else None
    return None


def _transcript_step_response(transcript_path: str, step_idx: Any) -> Optional[Dict[str, Any]]:
    """Read the real exit_code and bounded command output for `step_idx` from
    Antigravity's transcript.jsonl tail (SIMP-D4-015). Antigravity PostToolUse
    omits tool stdout and may leave `error` empty when run_command exits non-zero
    with status DONE, so evidence_capture needs the transcript record for both
    commit detection and test-failure tracking. Fail-open: returns None if absent."""
    if not transcript_path or not isinstance(step_idx, int) or isinstance(step_idx, bool):
        return None
    path = Path(transcript_path).expanduser()
    try:
        if not path.is_file():
            return None
        size = path.stat().st_size
        start = max(0, size - TRANSCRIPT_TAIL_BYTES)
        with open(path, "rb") as f:
            f.seek(start)
            chunk = f.read()
        if start > 0:
            nl = chunk.find(b"\n")
            if nl >= 0:
                chunk = chunk[nl + 1:]
    except OSError:
        return None

    for raw_line in reversed(chunk.splitlines()):
        if not raw_line.strip():
            continue
        try:
            rec = json.loads(raw_line.decode("utf-8", errors="replace"))
        except ValueError:
            continue
        if not isinstance(rec, dict):
            continue
        rec_idx = rec.get("step_index")
        if rec_idx is None:
            rec_idx = rec.get("stepIdx")
        if rec_idx != step_idx:
            continue
        resp: Dict[str, Any] = {}
        ec = rec.get("exit_code")
        if isinstance(ec, int) and not isinstance(ec, bool):
            resp["exit_code"] = ec
        content = rec.get("content")
        if isinstance(content, str) and content:
            resp["stdout"] = _bound_output(content)
        return resp if resp else None
    return None


def _clean_id(value: Any) -> str:
    """Clean a conversation id to the hooks' spelling (matching hook_state._clean_session)."""
    if not isinstance(value, str):
        return ""
    stripped = value.strip()
    if not stripped:
        return ""
    return re.sub(r"[^A-Za-z0-9_-]", "_", stripped)[:64]


def _is_root_session(payload: Dict[str, Any]) -> bool:
    """True when `payload` describes a root Antigravity conversation (not a
    delegated subagent and with a non-empty conversation id; SIMP-D1-348).
    Reads `rootConversationId` / `root_conversation_id` strictly from `payload`,
    never from a potentially stale `ANTIGRAVITY_ROOT_CONVERSATION_ID` env var."""
    if not isinstance(payload, dict):
        return False
    sid = _clean_id(payload.get("conversationId") or payload.get("session_id") or "")
    if not sid:
        return False
    root_sid = _clean_id(payload.get("rootConversationId") or payload.get("root_conversation_id") or "")
    if root_sid and root_sid != sid:
        return False
    return True


def _is_mismatched_invocation(payload: Dict[str, Any]) -> bool:
    """True when the process already carries an `ANTIGRAVITY_CONVERSATION_ID`
    that names a different conversation than `payload` (e.g. a hook run by hand
    from an interactive tab's shell; SIMP-D1-348). Checked BEFORE `_child_env`
    overwrites `ANTIGRAVITY_CONVERSATION_ID`."""
    if not isinstance(payload, dict):
        return False
    env_conv = _clean_id(os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "")
    if not env_conv:
        return False
    payload_conv = _clean_id(payload.get("conversationId") or payload.get("session_id") or "")
    if not payload_conv:
        return False
    return env_conv != payload_conv


def _child_env(repo_root: Path, payload: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(repo_root)
    env["PYTHONUTF8"] = "1"
    if isinstance(payload, dict):
        if _is_mismatched_invocation(payload):
            env["SIMPLEX_AGY_NO_TAB"] = "1"
        conv_id = payload.get("conversationId") or payload.get("session_id")
        if isinstance(conv_id, str) and conv_id.strip():
            env["ANTIGRAVITY_CONVERSATION_ID"] = conv_id.strip()
        root_id = payload.get("rootConversationId") or payload.get("root_conversation_id")
        if isinstance(root_id, str) and root_id.strip():
            env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] = root_id.strip()
    return env


def _sync_agy_tab_pointer(payload: Dict[str, Any]) -> None:
    """On root `PreInvocation` turn 0 (covers `/resume`, which skips
    `SessionStart`), keep this tab's `agy_tab` pointer pointing at the current
    root conversation (SIMP-D1-348). Fast path: one read-only SQLite lookup,
    zero write on steady-state turns. Fail-open: never raises."""
    if not isinstance(payload, dict):
        return
    try:
        inv_num = payload.get("invocationNum")
        if inv_num is not None and (isinstance(inv_num, bool) or not isinstance(inv_num, int) or inv_num != 0):
            return
        if os.environ.get("SIMPLEX_AGY_NO_TAB") == "1":
            return
        if _is_mismatched_invocation(payload):
            return
        if not _is_root_session(payload):
            return
        clean_sid = _clean_id(payload.get("conversationId") or payload.get("session_id") or "")
        if not clean_sid:
            return
        try:
            from memory import hook_state
        except ImportError:
            from .memory import hook_state
        tab_key = hook_state.agy_tab_key()
        if not tab_key:
            return
        status, last_root = hook_state.read_agy_tab(tab_key)
        if status != "ok" or last_root != clean_sid:
            hook_state.set_agy_tab(tab_key, clean_sid)
    except Exception:
        pass


def _ensure_subagent_follow(payload: Dict[str, Any], repo_root: Path) -> None:
    """When an Antigravity hook fires inside a delegated subagent
    (rootConversationId != conversationId), ensure hooks.db has an agy_project
    `follow` row pointing at the root conversation (SIMP-D1-341). Lazy-imports
    hook_state only when sid != root_sid so root turns pay zero import cost.
    Fail-open: any error is silently ignored."""
    if not isinstance(payload, dict):
        return
    try:
        sid = payload.get("conversationId") or payload.get("session_id")
        root_sid = (
            payload.get("rootConversationId")
            or payload.get("root_conversation_id")
            or os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID")
        )
        if not (isinstance(sid, str) and sid.strip() and isinstance(root_sid, str) and root_sid.strip()):
            return
        clean_sid = re.sub(r"[^A-Za-z0-9_-]", "_", sid.strip())[:64]
        clean_root = re.sub(r"[^A-Za-z0-9_-]", "_", root_sid.strip())[:64]
        if not clean_sid or not clean_root or clean_sid == clean_root:
            return
        try:
            from memory import hook_state
        except ImportError:
            from .memory import hook_state
        if not hook_state.agy_row_exists(clean_sid):
            hook_state.set_agy_follow(clean_sid, clean_root)
    except Exception:
        pass


def _run_script(
    script_rel: str,
    stdin_payload: Optional[Dict[str, Any]],
    timeout: int,
    extra_args: Tuple[str, ...] = (),
    repo_root: Optional[Path] = None,
    source_payload: Optional[Dict[str, Any]] = None,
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
            env=_child_env(root, source_payload),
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


def _extract_ref_context(output: Optional[Dict[str, Any]]) -> str:
    if not isinstance(output, dict):
        return ""
    hso = output.get("hookSpecificOutput")
    if isinstance(hso, dict):
        ctx = hso.get("refContext")
        if isinstance(ctx, str) and ctx.strip():
            return ctx
    return ""


def _inject_response(text: str) -> Dict[str, Any]:
    if not text.strip():
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}


def _inject_steps(texts: List[str]) -> Dict[str, Any]:
    cleaned = [t for t in texts if isinstance(t, str) and t.strip()]
    if not cleaned:
        return {}
    return {"injectSteps": [{"systemMessage": {"systemMessage": t}} for t in cleaned]}


def _handle_session_start(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _ensure_subagent_follow(payload, repo_root)
    hook_input = {
        "hook_event_name": "SessionStart",
        "source": "startup",
        **_common_fields(payload, repo_root),
    }
    extra_args = ("--hook", "--agy-inline-ref") if _is_root_session(payload) else ("--hook",)
    res = _run_script(
        "memory/session_digest.py",
        hook_input,
        timeout=25,
        extra_args=extra_args,
        repo_root=repo_root,
        source_payload=payload,
    )
    return _inject_steps([_extract_ref_context(res), _extract_context(res)])


def _handle_pre_invocation(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _ensure_subagent_follow(payload, repo_root)
    common = _common_fields(payload, repo_root)
    advisories = _pop_advisories(repo_root, common["session_id"])
    inv_num = payload.get("invocationNum")
    if isinstance(inv_num, int) and not isinstance(inv_num, bool) and inv_num != 0:
        return _inject_response("\n\n".join(advisories))
    _sync_agy_tab_pointer(payload)
    prompt = payload.get("lastUserInput")
    if prompt is None:
        prompt = payload.get("prompt")
    hook_input = {
        "hook_event_name": "UserPromptSubmit",
        "prompt": str(prompt) if prompt is not None else "",
        **common,
    }
    blocks: List[str] = list(advisories)
    for script, timeout in (("memory/protocol_gate.py", 20), ("memory/memory_recall.py", 12)):
        ctx = _extract_context(_run_script(script, hook_input, timeout=timeout, repo_root=repo_root, source_payload=payload))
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


def _check_pinned_invoke_model(
    tool_call: Any, repo_root: Path
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Enforce `.agents/model_map.json` exact `Model` pinning for `invoke_subagent`."""
    if not isinstance(tool_call, dict) or tool_call.get("name") != "invoke_subagent":
        return (None, None)
    args = _extract_tool_args(tool_call)
    subagent_type = str(args.get("TypeName") or "").strip()
    got_model = args.get("Model")
    try:
        try:
            from . import antigravity_agents
        except ImportError:
            import antigravity_agents
        expected = antigravity_agents.expected_invoke_model(subagent_type, repo_root)
    except Exception:
        return (None, None)
    if expected is None:
        return (None, None)
    if got_model == expected:
        return (expected, None)
    return (
        expected,
        {
            "decision": "deny",
            "reason": (
                f"[antigravity-hooks: '{subagent_type}' requires Model={expected!r} "
                f"per .agents/model_map.json (got {got_model!r}). "
                f"Pass Model={expected!r} in invoke_subagent.]"
            ),
        },
    )


def _handle_pre_tool_use(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _ensure_subagent_follow(payload, repo_root)
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    expected_model, deny = _check_pinned_invoke_model(tool_call, repo_root)
    if deny is not None:
        return deny
    tool_name, tool_input = translate_tool_call(tool_call, expected_model=expected_model)
    hook_input: Dict[str, Any] = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        **_common_fields(payload, repo_root),
    }
    if tool_call.get("id") is not None:
        hook_input["tool_use_id"] = str(tool_call["id"])

    ask_reason: Optional[str] = None
    advisories: List[str] = []
    for script in _pretooluse_scripts(tool_name):
        res = _run_script(script, hook_input, timeout=15, repo_root=repo_root, source_payload=payload)
        if not isinstance(res, dict):
            continue
        hso = res.get("hookSpecificOutput")
        decision = hso.get("permissionDecision") if isinstance(hso, dict) else None
        reason = (hso.get("permissionDecisionReason") if isinstance(hso, dict) else None) or res.get("systemMessage")
        if decision == "deny":
            return {
                "decision": "deny",
                "reason": str(reason) if reason else "Blocked by simplex_mind guard",
            }
        if decision == "ask" and ask_reason is None:
            ask_reason = str(reason) if reason else "Confirmation required by simplex_mind guard"
            continue
        if decision is None:
            ctx = _extract_context(res)
            if ctx:
                advisories.append(ctx)
    if advisories:
        _queue_advisory(repo_root, hook_input["session_id"], advisories)
    if ask_reason is not None:
        return {"decision": "ask", "reason": ask_reason}
    return {"decision": "allow"}


def _valid_int(val: Any) -> Optional[int]:
    return val if isinstance(val, int) and not isinstance(val, bool) else None


def _parse_read_header(result: Any) -> Tuple[Optional[List[int]], Optional[List[int]]]:
    """Parse `Showing lines <start>-<end> of <total>` or Antigravity's live
    `Partial read (lines <start>-<end> of <total>). Showing bytes <b0>-<b1> of <total>`
    preamble from a read_file result. Checks only the first few lines / <= 300 chars,
    skipping optional blank / `Created At:` / `Completed At:` lines, and stops at the
    first other line so file body content can never spoof the header."""
    text = ""
    if isinstance(result, str):
        text = result
    elif isinstance(result, dict):
        for key in ("content", "text", "output", "result"):
            val = result.get(key)
            if isinstance(val, str) and val:
                text = val
                break
    if not text:
        return (None, None)
    for line in text[:_READ_PREAMBLE_MAX_CHARS].splitlines()[:_READ_PREAMBLE_MAX_LINES]:
        stripped = line.strip()
        if not stripped or stripped.startswith("Created At:") or stripped.startswith("Completed At:"):
            continue
        cleaned = line.rstrip("\r\n")
        m = _SHOWING_LINES_RE.match(cleaned)
        if m:
            s, e, t = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if s >= 1 and e >= s:
                return ([s, e, t], None)
            return (None, None)
        pm = _PARTIAL_READ_RE.match(cleaned)
        if pm:
            s, e, t = int(pm.group(1)), int(pm.group(2)), int(pm.group(3))
            b0, b1 = int(pm.group(4)), int(pm.group(5))
            if s >= 1 and e >= s and 0 <= b0 < b1:
                return ([s, e, t], [b0, b1])
            return (None, None)
        return (None, None)
    return (None, None)


def _parse_read_showing(result: Any) -> Optional[List[int]]:
    showing, _ = _parse_read_header(result)
    return showing


def _resolve_read_path(file_path: Any, cwd: str) -> Any:
    """Resolve a relative `file_path` against `cwd` when that file exists."""
    if not isinstance(file_path, str) or not file_path.strip():
        return file_path
    try:
        p = Path(file_path).expanduser()
        if p.is_absolute():
            return file_path
        candidate = Path(cwd) / p
        if candidate.is_file():
            return str(candidate)
    except (OSError, ValueError):
        pass
    return file_path


def _enrich_read_tool_input(
    tool_input: Dict[str, Any],
    tool_call: Dict[str, Any],
    result: Any,
    cwd: str,
) -> Dict[str, Any]:
    """Attach Antigravity read_file cap, raw range args, resolved path, and
    parsed `showing` / `showing_bytes` preamble for evidence_capture coverage tracking."""
    enriched = dict(tool_input)
    enriched["file_path"] = _resolve_read_path(enriched.get("file_path"), cwd)
    enriched["read_cap"] = {
        "max_lines": AGY_READ_MAX_LINES,
        "max_bytes": AGY_READ_MAX_BYTES,
    }
    args = _extract_tool_args(tool_call)
    for src_key, dst_key in (("StartLine", "start_line"), ("EndLine", "end_line"), ("ByteOffset", "byte_offset")):
        val = _valid_int(args.get(src_key))
        if val is not None:
            enriched[dst_key] = val
    showing, showing_bytes = _parse_read_header(result)
    if showing is not None:
        enriched["showing"] = showing
    if showing_bytes is not None:
        enriched["showing_bytes"] = showing_bytes
    return enriched


def _handle_post_tool_use(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _ensure_subagent_follow(payload, repo_root)
    tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    tool_name, tool_input = translate_tool_call(tool_call)
    common = _common_fields(payload, repo_root)
    err = payload.get("error")
    result_resp: Optional[Dict[str, Any]] = None
    if tool_name == "Bash":
        result_resp = _parse_result_response(payload.get("result"))
        if result_resp is None:
            result_resp = _transcript_step_response(common["transcript_path"], payload.get("stepIdx"))
    elif tool_name == "Read":
        tool_input = _enrich_read_tool_input(tool_input, tool_call, payload.get("result"), common["cwd"])
    if err:
        tool_response: Dict[str, Any] = {"exit_code": 1, "is_error": True, "stderr": str(err)}
        if result_resp:
            ec = result_resp.get("exit_code")
            if isinstance(ec, int) and not isinstance(ec, bool) and ec != 0:
                tool_response["exit_code"] = ec
            if "stdout" in result_resp:
                tool_response["stdout"] = result_resp["stdout"]
    elif result_resp is not None:
        tool_response = dict(result_resp)
    else:
        tool_response = {}
    hook_input: Dict[str, Any] = {
        "hook_event_name": "PostToolUse",
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": tool_response,
        **common,
    }
    if tool_call.get("id") is not None:
        hook_input["tool_use_id"] = str(tool_call["id"])

    if tool_name in ("Bash", "Edit", "Write", "Read") or tool_name.startswith("mcp__"):
        _run_script("evidence_capture.py", hook_input, timeout=10, repo_root=repo_root, source_payload=payload)
    return {}


def _handle_stop(payload: Dict[str, Any], repo_root: Path) -> Dict[str, Any]:
    _run_script(
        "conversation/conversation_ingest.py",
        None,
        timeout=25,
        extra_args=("--quiet", "--log"),
        repo_root=repo_root,
        source_payload=payload,
    )
    continuation = bool(payload.get("continuationActive"))
    hook_input = {
        "hook_event_name": "Stop",
        "stop_hook_active": continuation,
        **_common_fields(payload, repo_root),
    }
    verify_res = _run_script("verification_stop.py", hook_input, timeout=10, repo_root=repo_root, source_payload=payload)
    doctor_res = _run_script("doctor_stop.py", hook_input, timeout=25, repo_root=repo_root, source_payload=payload)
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
