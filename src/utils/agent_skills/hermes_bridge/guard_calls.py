"""What the guard adapters share on pre_tool_call (SIMP-D1-271).

- child_type: the `agent_type` a Claude-shaped payload carries for a delegated child;
- patch_paths: every path a Hermes `patch` call names;
- read_first: rule_guard's refusal in Hermes's words;
- record_unreadable: hooks.db cannot answer whether a rule file was read (rule_guard then
  says unread, and no read could be recorded: the callers let the call through);
- RULE_DEGRADED, RULE_OUT_OF_TIME: rule_guard's degraded markers.
"""
import re
from pathlib import Path

from bridge import CHILD_PLATFORM, UNREADABLE, _state_session, _state_source, hook_state, payload_platform, read_state

RULE_DEGRADED = "[rule-guard degraded: {name} - run doctor.py]"
RULE_OUT_OF_TIME = ("[rule-guard degraded: out of time (Hermes bridge budget), a call was let through without the "
                    "rule file check - run doctor.py]")
UNREADABLE_NAME = "hooks.db cannot be read"
# rule_guard's question is asked in the adapter's process only with this much time left:
# three hooks.db waits of 5 s, so a degraded marker can still be written after a skip
ASK_MIN_S = 15

# The headers of a patch text as Hermes reads them (tools/file_tools.py, v0.22.7).
_HEADER_RE = re.compile(r"^\*\*\*\s*(?:Update|Add|Delete)\s+File:\s*(.+)$", re.MULTILINE)
_MOVE_RE = re.compile(r"^\*\*\*\s*Move\s+File:\s*(.+?)\s*->\s*(.+)$", re.MULTILINE)


def child_type(data: dict):
    """CHILD_PLATFORM for a delegated child's call, else None: the payload's platform, or
    with none (a tool payload carries none) the source of the session's state.db row.
    Raises when state.db cannot be read (the callers fail open)."""
    source = payload_platform(data) or _state_source(str(data.get("session_id") or ""))
    return CHILD_PLATFORM if source == CHILD_PLATFORM else None


def patch_paths(args: dict) -> list:
    """The paths a `patch` call names: its `path`, and when `mode` is omitted, empty,
    or `'patch'`, every file its patch text adds, updates, deletes or moves (both ends)."""
    found = [args.get("path")]
    text = args.get("patch")
    raw_mode = args.get("mode")
    mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else raw_mode
    if mode in (None, "", "patch") and isinstance(text, str):
        found += _HEADER_RE.findall(text)
        found += [end for ends in _MOVE_RE.findall(text) for end in ends]
    return list(dict.fromkeys(p.strip() for p in found if isinstance(p, str) and p.strip()))


def record_unreadable(guard, sid: str, rules: list) -> bool:
    """hooks.db cannot be read for any of these rules' read records."""
    return any(read_state(guard.read_hook(hook_state, r), _state_session(sid)) is UNREADABLE for r in rules)


def read_first(files: list, root, what: str = "call") -> str:
    """The refusal for unread rule files: each by its absolute path in this checkout, with
    read_file (rule_guard's own text names the Read tool and relative paths)."""
    paths = ", ".join(str(Path(root) / f) for f in files)
    one = len(files) == 1
    return (f"this {what} is covered by {paths}, which {'has' if one else 'have'} not been read this session. "
            f"Read {'that file' if one else 'those files'} whole with read_file (the absolute path, no offset or "
            f"limit; when the result is truncated, read on until the end), then make the {what} again.")
