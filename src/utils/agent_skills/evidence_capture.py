"""
Tool: Evidence Capture (PostToolUse hook — SIMP-D2-042)
Purpose: Record the verification evidence a session actually produced so the
         Stop hook (verification_stop.py) can tell "edited code, then ran the
         tests" from "edited code, then said done". Instructions carry
         routing; hooks carry enforcement (SIMP-D2-017).

Fires after Bash/PowerShell/Edit/Write/NotebookEdit/MultiEdit/Read and every
mcp__ tool call (settings.json matcher) and appends one row to hooks.db `evidence`:

    edits           kind='edit',  scope=<file suffix>; docs-only suffixes
                    (.md/.txt/.rst/.adoc) are what verification_stop exempts
    MCP tools       an edit like the above when the generation record
                    (project_relay/generated.py) lists the tool as an edit for
                    any generated project or for the project this session's
                    SessionStart stamp names (project layer spec 5.1,
                    SIMP-D2-177; every session watches them all since plan step
                    C12a, branch mode too); the suffix comes from the
                    file_path, path, uri or prefab_path input, scope=<tool name>
                    when none is given. A call whose `action` argument the
                    record lists as read-only for that tool (manifest
                    `read_only:`, plan step C13b) is no edit: logged as skipped,
                    no row. Every other MCP call returns at once and
                    writes nothing; run as the hook, fast_not_an_edit() tells it
                    apart before the memory package loads (memory #575).
    Bash/PowerShell kind='test' | 'lint' | 'build' when the command matches
                    the classifier table, passed = 1/0/NULL from the tool
                    response (exit status when the payload carries one, else
                    output heuristics — unknown stays NULL, never guessed)
                    kind='commit' when the command runs `git commit` or
                    `git_commit.py commit` (SIMP-D1-079), beside any row above:
                    `pytest && git commit` is a test run and a commit. passed = 1
                    only when the output shows the commit itself. The protocol
                    gate reads these rows as "a piece of work was completed".
    Read            no evidence row. When SessionStart left the session's ref
                    file to be read (hook_state REF_FILE_HOOK mode 'read',
                    SIMP-D2-176) and this is a whole read of that file, its
                    read_at is set, which ends the protocol gate's demand. Any
                    other Read, and every subagent's Read (the payload has
                    agent_type), returns at once and writes nothing.
                    A whole read of a rule file in rule_guard.RULES is
                    recorded for the session (one hook_state row per
                    file, RULE_READ_HOOK:<rule id>, SIMP-D2-223), which ends rule_guard's refusal for it.

Payload note (measured 2026-09-05 on a live pytest run): the harness's Bash
tool_response is an object with keys interrupted, isImage, noOutputExpected,
stderr, stdout — NO exit code. Pass/fail therefore comes from output
heuristics (pytest summary / [100%] progress line, ruff "All checks passed",
doctor HEALTHY) and an "Exit code N" line when one is present. The raw key
set is logged in the hook_events reason column on every capture so the parser
can be re-checked against reality at any time.

Guarantees: always exits 0; never emits a decision (PostToolUse cannot block
anyway); writes only to hooks.db; fail-open with a `[evidence-capture
degraded: …]` marker once per session.
"""

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Standard library only: the fast check below runs before anything heavy loads.
try:
    from .project_relay import fastcheck, generated
except ImportError:
    from project_relay import fastcheck, generated


def fast_not_an_edit(raw: bytes) -> bool:
    """True only for an MCP call that is no edit: not in the generation record's
    edit lists of the generated projects and of the project this session's
    SessionStart stamp names. Decided by project_relay/fastcheck.py, standard library only
    (memory #575), so the memory package, which loads fastembed (about 0.5 s), is
    never imported for it. Any doubt or failure answers False and the full path
    decides."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        return fastcheck.not_an_mcp_edit(data.get("tool_name"),
                                         fastcheck.clean_session(data.get("session_id", "unknown")))
    except Exception:
        return False


# Run as the hook (every MCP call reaches it, SIMP-D2-177): an MCP call that is
# no edit exits here, writing nothing, before the memory package loads.
_HOOK_INPUT = None
if __name__ == "__main__":
    try:
        _HOOK_INPUT = sys.stdin.buffer.read()
    except Exception:
        sys.exit(0)
    if fast_not_an_edit(_HOOK_INPUT):
        sys.exit(0)

try:
    from .memory import hook_state
except ImportError:
    from memory import hook_state

EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
READ_TOOL = "Read"
SHELL_TOOLS = {"Bash", "PowerShell"}
DOC_SUFFIXES = {".md", ".txt", ".rst", ".adoc"}
SHELL_SCOPE_MAX_CHARS = 512

# (kind, pattern) — first match wins; keep test above build so `make test`
# is a test run, and the doctor is a build-class check.
_NPM_PATH = r'(?:"(?:\\.|[^"\\])*"|\'[^\']*\'|\S+)'
_NPM_PREFIX = rf'(?:\s+(?:--prefix(?:={_NPM_PATH}|\s+{_NPM_PATH})|-C\s+{_NPM_PATH}))*'
CLASSIFIERS = [
    ("test", re.compile(
        rf"\bpytest\b|\bpython[0-9.]*(?:\.exe)?\s+-m\s+pytest\b|"
        rf"\bnpm(?:\.(?:cmd|exe))?{_NPM_PREFIX}\s+(?:run\s+)?test\b|"
        rf"\bnode(?:\.exe)?(?:\s+-\S+)*\s+--test\b|\bvitest\b|"
        r"\bjest\b|\bdotnet\s+test\b|\bgo\s+test\b|\bcargo\s+test\b|\bmake\s+test\b|"
        r"\bunity\b.*\b(?:run_tests|test)\b|\brun_tests\b", re.I)),
    ("lint", re.compile(
        r"\bruff(?:\.exe)?\b|\beslint\b|\bflake8\b|\bmypy\b|\bpylint\b|\bcargo\s+clippy\b", re.I)),
    ("build", re.compile(
        rf"\bnpm(?:\.(?:cmd|exe))?{_NPM_PREFIX}\s+run\s+build\b|"
        r"\bdotnet\s+build\b|\bcargo\s+build\b|\bmsbuild\b|\bmake\b|"
        r"\bsimplex\s+doctor\b|\bdoctor\.py\b", re.I)),
]

# A commit is recorded beside whatever else the command ran, so it is not a
# row of CLASSIFIERS (first match wins there). `git [options] commit` is looked
# for with every quoted string emptied: a path with a space (`git -C "/a b" commit`)
# still reads, and a quoted mention (`grep "git commit"`, a ticket note) does not.
# `git_commit.py commit` is looked for in the same emptied text, with one quoted
# string kept: the script's own path (`py "C:/my brain/.../git_commit.py" commit`).
# A heredoc body is text handed to another program, never a command: it is cut
# out first (its quotes need not pair up). The rest of the opening line stays:
# `cat <<EOF | git commit -F -` is a commit.
_QUOTED_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'[^\']*\'', re.S)
_HEREDOC_RE = re.compile(
    r"<<-?[ \t]*\\?(['\"]?)([\w.-]+)\1([^\n]*)\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
_GIT_COMMIT_RE = re.compile(
    r"\bgit(?:\.exe)?(?:\s+(?:-[cC]\s+\S+|--?[\w-]+(?:=\S+)?))*\s+commit(?![-\w])", re.I)
_SCRIPT_COMMIT_RE = re.compile(r"\bgit_commit\.py\S*\s+commit\b", re.I)
# What a commit that happened prints: git's "[branch sha] subject" line, which
# git_commit.py repeats after "Committed:".
_COMMITTED_RE = re.compile(r"(?:^|Committed: )\[[^\]\n]* [0-9a-f]{7,40}\]", re.M)
_NOT_COMMITTED_RE = re.compile(
    r"nothing (?:added )?to commit|commit failed|^(?:error|fatal):", re.I | re.M)

_EXIT_RE = re.compile(r"\b[Ee]xit(?:ed|\s+code|\s+status)?[:\s]+(\d+)\b")


def classify(command: str):
    """'test' | 'lint' | 'build' | None."""
    for kind, rx in CLASSIFIERS:
        if rx.search(command or ""):
            return kind
    return None


def is_commit(command: str) -> bool:
    """True when the command makes a git commit (git commit, git_commit.py commit)."""
    bare = _QUOTED_RE.sub(_empty_quoted, _HEREDOC_RE.sub(r"\3", command or ""))
    return bool(_GIT_COMMIT_RE.search(bare) or _SCRIPT_COMMIT_RE.search(bare))


def _empty_quoted(match) -> str:
    """A quoted string emptied, unless it is the path of git_commit.py itself."""
    inner = match.group(0)[1:-1]
    if "\n" not in inner and inner.rstrip().endswith("git_commit.py"):
        return '"git_commit.py"'
    return '""'


def _response_text(resp) -> str:
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = []
        for key in ("stdout", "stderr", "output", "content", "text", "result", "error"):
            val = resp.get(key)
            if isinstance(val, str):
                parts.append(val)
            elif isinstance(val, list):
                parts.extend(b.get("text", "") for b in val if isinstance(b, dict))
        return "\n".join(parts)
    if isinstance(resp, list):
        return "\n".join(b.get("text", "") for b in resp if isinstance(b, dict))
    return ""


def passed_from_response(kind: str, resp):
    """1 (passed) / 0 (failed) / None (unknown). Exit status first when the
    payload carries one; then per-tool output heuristics; never a guess.
    A commit counts as made only on its own output line; an exit status says
    the command ran, not that it committed (`git commit` with nothing staged)."""
    if kind == "commit":
        if isinstance(resp, dict) and (resp.get("interrupted") or resp.get("is_error")):
            return 0
        text = _response_text(resp)
        if _COMMITTED_RE.search(text):
            return 1
        return 0 if _NOT_COMMITTED_RE.search(text) else None
    if isinstance(resp, dict):
        if resp.get("interrupted") or resp.get("is_error"):
            return 0
        for key in ("exit_code", "exitCode", "returncode", "code", "status"):
            val = resp.get(key)
            if isinstance(val, bool):
                continue
            if isinstance(val, int):
                return 1 if val == 0 else 0
    text = _response_text(resp)
    m = _EXIT_RE.search(text[-400:]) if text else None
    if m:
        return 1 if int(m.group(1)) == 0 else 0
    low = text.lower()
    if kind == "test":
        if re.search(r"\b\d+ failed\b|\berror(?:s)?\b.*collecting|\bfailures?:\s*[1-9]|"
                     r"^(?:failed|error) |^\s*[\u2139#]\s*(?:fail|cancelled)\s+[1-9]\d*\b", low, re.M):
            return 0
        if (re.search(r"\b\d+ passed\b|\ball tests passed\b|tests? (?:run|passed).*\b0 failed|"
                      r"\[100%\]", low)
                or (re.search(r"^\s*[\u2139#]\s*tests\s+\d+\b", low, re.M)
                    and re.search(r"^\s*[\u2139#]\s*pass\s+\d+\b", low, re.M)
                    and re.search(r"^\s*[\u2139#]\s*fail\s+0\b", low, re.M))):
            return 1  # pytest -q prints only the progress line when everything passes
    elif kind == "lint":
        if "all checks passed" in low or "no issues found" in low:
            return 1
        if re.search(r"found \d+ error|\berror\b", low):
            return 0
    elif kind == "build":
        if "healthy" in low or "build succeeded" in low or "finished" in low:
            return 1
        if "degraded" in low or "build failed" in low or "error" in low:
            return 0
    return None


def _edit_scope(tool_input: dict) -> str:
    raw = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    suffix = Path(raw).suffix.lower() if raw else ""
    return f"docs:{suffix}" if suffix in DOC_SUFFIXES else (suffix or "(no-suffix)")


def _shell_scope(command: str) -> str:
    """Canonical bounded scope string for a classified shell command (SIMP-D4-013).
    Commands up to SHELL_SCOPE_MAX_CHARS are stored whitespace-normalized verbatim;
    longer commands append a 12-hex SHA-256 suffix of the full normalized command
    so distinct failing test files under long prefixes never collapse into one key."""
    norm = " ".join((command or "").strip().split())
    if len(norm) <= SHELL_SCOPE_MAX_CHARS:
        return norm
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
    return f"{norm[:SHELL_SCOPE_MAX_CHARS - 16]} [#{digest}]"


def _mcp_edit_scope(tool: str, tool_input: dict) -> str:
    """An MCP edit's scope: as an Edit's, from the first path-like input the
    call carries; the tool name when it carries none."""
    for key in ("file_path", "path", "uri", "prefab_path"):
        raw = tool_input.get(key)
        if isinstance(raw, str) and raw:
            return _edit_scope({"file_path": raw})
    return tool


def _stamped_project(session_id: str):
    """The project this session's SessionStart stamp names, or None. Read from
    the stamp alone: the live setting and SIMPLEX_PROJECT never choose the list
    (spec 5.1)."""
    stamp = hook_state.get_state(hook_state.SESSION_HOOK, session_id)
    project = stamp.get("project") if isinstance(stamp, dict) else None
    return project if isinstance(project, str) else None


def _manifest_edit_tool(session_id: str, tool: str) -> bool:
    """True when the generation record lists `tool` as an edit for any generated
    project or for the project this session's SessionStart stamp names
    (SIMP-D2-177; every session watches them all since plan step C12a)."""
    return tool in generated.watched_edit_tools(_stamped_project(session_id))


def _read_only_action(session_id: str, tool: str, tool_input: dict) -> bool:
    """True when the call's `action` argument is one the record lists as
    read-only for `tool` (manifest `read_only:`, plan step C13b), for the same
    projects as _manifest_edit_tool."""
    action = tool_input.get("action")
    if not isinstance(action, str):
        return False
    return action in generated.watched_read_only_actions(_stamped_project(session_id)).get(tool, ())


def _same_file(a, b) -> bool:
    """True when two paths name one file: resolved, then case-folded the way
    the platform compares paths (on Windows, backslashes and forward slashes
    and either letter case match)."""
    def norm(p):
        return os.path.normcase(str(Path(str(p)).expanduser().resolve()))
    return bool(a) and bool(b) and norm(a) == norm(b)


def _whole_read(tool_input: dict) -> bool:
    """A Read with no limit that starts at the top (no offset, or offset <= 1)."""
    if tool_input.get("limit") is not None:
        return False
    offset = tool_input.get("offset")
    try:
        return offset is None or int(offset) <= 1
    except (TypeError, ValueError):
        return False


def _ref_read(session_id: str, tool_input: dict, done) -> int:
    """Record a whole read of the ref file SessionStart did not inject
    (SIMP-D2-176). Writes nothing unless the session's ref-file state is mode
    'read' with no read recorded; never prints, never blocks."""
    try:
        state = hook_state.get_state(hook_state.REF_FILE_HOOK, session_id)
        if not isinstance(state, dict) or state.get("mode") != "read" or state.get("read_at"):
            return 0
        if not (_same_file(tool_input.get("file_path"), state.get("path")) and _whole_read(tool_input)):
            return done("skipped", "read-not-ref-file")
        state["read_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
        if not hook_state.set_state(hook_state.REF_FILE_HOOK, session_id, state):
            return done("degraded", "ref-file read not recorded: hooks.db write failed")
        return done("captured", f"ref-file read {state.get('path')}")
    except Exception as e:
        return done("degraded", f"ref-file read: {type(e).__name__}")


def _rule_read(session_id: str, tool_input: dict, done) -> int:
    """Record a whole read of a rule file in rule_guard.RULES (SIMP-D2-223), which ends
    rule_guard's refusal for it. A Read of any other file returns before hooks.db is
    touched; a partial read records nothing. Never prints, never blocks."""
    try:
        try:
            from . import rule_guard
        except ImportError:
            import rule_guard
        path = tool_input.get("file_path")
        if not path or not _whole_read(tool_input):
            return 0
        root = Path(rule_guard._REPO_ROOT)
        rule = next((r for r in rule_guard.RULES if _same_file(path, root / r["file"])), None)
        if rule is None:
            return 0
        # One row per rule file, written without reading first: two reads whose hooks
        # run at once both stand (fix round 1).
        at = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
        if not hook_state.set_state(rule_guard.read_hook(hook_state, rule), session_id, at):
            return done("degraded", "rule-file read not recorded: hooks.db write failed")
        return done("captured", f"rule-file read {rule['file']}")
    except Exception as e:
        return done("degraded", f"rule-file read: {type(e).__name__}")


def main() -> int:
    t0 = time.time()
    try:
        raw = _HOOK_INPUT if _HOOK_INPUT is not None else sys.stdin.buffer.read()
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        return 0
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    tool = data.get("tool_name")

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("evidence_capture", session_id, "invocation", outcome,
                             reason=reason[:300], duration_ms=int((time.time() - t0) * 1000))
        return 0

    try:
        tool_input = data.get("tool_input") or {}
        if tool == READ_TOOL:
            # A subagent's call carries the parent's session id; only agent_type
            # tells it apart. Its Read puts nothing in the main agent's context.
            if data.get("agent_type"):
                return 0
            _rule_read(session_id, tool_input, _done)
            return _ref_read(session_id, tool_input, _done)
        if tool in EDIT_TOOLS:
            scope = _edit_scope(tool_input)
            hook_state.log_evidence(session_id, "edit", tool, None, scope)
            return _done("captured", f"edit {scope}")
        if isinstance(tool, str) and tool.startswith("mcp__"):
            # Every MCP call reaches this hook; only a manifest edit tool is evidence.
            if not _manifest_edit_tool(session_id, tool):
                return 0
            if _read_only_action(session_id, tool, tool_input):
                return _done("skipped", "read-only-action")
            scope = _mcp_edit_scope(tool, tool_input)
            hook_state.log_evidence(session_id, "edit", tool, None, scope)
            return _done("captured", f"edit {scope}")
        if tool in SHELL_TOOLS:
            command = tool_input.get("command") or ""
            kinds = [k for k in (classify(command), "commit" if is_commit(command) else None) if k]
            if not kinds:
                return _done("skipped", "unclassified-command")
            resp = data.get("tool_response")
            captured = []
            scope = _shell_scope(command)
            for kind in kinds:
                passed = passed_from_response(kind, resp)
                hook_state.log_evidence(session_id, kind, tool, passed, scope)
                captured.append(f"{kind} passed={passed}")
            keys = sorted(resp.keys()) if isinstance(resp, dict) else type(resp).__name__
            return _done("captured", f"{' + '.join(captured)} keys={keys}")
        return _done("skipped", "ungated-tool")
    except Exception as e:
        state = hook_state.get_state("evidence_capture", session_id) or {}
        if not state.get("degraded_reported"):
            state["degraded_reported"] = True
            hook_state.set_state("evidence_capture", session_id, state)
            print(json.dumps({"systemMessage":
                              f"[evidence-capture degraded: {type(e).__name__} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
