"""
Hermes shell-hook bridge (SIMP-L3-002, SIMP-D1-198).

The simplex_mind hook scripts were written for Claude Code's hook wire
protocol. Hermes's config-driven shell hooks use the same shape (JSON in on
stdin, JSON out on stdout) with different field names and different answer
keys, so each existing script gets a thin adapter here: translate the
payload, run the script, translate the response.

Payload differences handled:
- Hermes stdin carries {hook_event_name, tool_name, tool_input, session_id,
  cwd, profile, extra}; every other hook argument is under `extra`
  (extra.user_message, extra.is_first_turn, extra.result, ...).
  `hermes hooks test --payload-file` nests the file's own keys one level
  deeper (extra.extra, extra.tool_input): extra() and tool_input() read both.
- Claude injects context via hookSpecificOutput.additionalContext; Hermes
  reads injected context ({"context": "..."}) only on pre_llm_call. Context
  printed on any other event is discarded.
- pre_tool_call answers {"action": "block", "message": ...}; pre_verify
  answers {"action": "continue", "message": ...} (keep working).
- Recent turns: Claude scripts read the last turns from the session
  transcript (`transcript_path`); Hermes passes its message list as
  extra.conversation_history, which write_transcript turns into a
  Claude-format transcript file for the pre_llm_call adapters.
- Visible markers: Claude shows `systemMessage`; Hermes has no marker
  channel. A pre_llm_call adapter folds its markers into its context; an
  adapter on any other event queues the marker in hooks.db (queue_marker)
  and the protocol_gate adapter prepends the queue to its context on the
  next prompt (drain_markers).

Every adapter fails open (exit 0, no output) — a broken bridge must never
block the agent loop.
"""

import importlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "memory"))
import hook_state  # noqa: E402  standard library only (the memory package loads fastembed)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _common import connect_db  # noqa: E402  standard library only; hook_state already loads it (SIMP-D2-236)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hermes_home import hermes_home  # noqa: E402  standard library only (SIMP-D1-250)
from wiring import SPILL_MAX_CHARS  # noqa: E402  data only, standard library (SIMP-D1-250)

REPO_ROOT = Path(__file__).resolve().parents[4]
MARKER_HOOK = "hermes_bridge_markers"   # hooks.db state key of the marker queue
CWD_HOOK = "hermes_bridge_cwd"          # hooks.db state key of the session's terminal folder
REPORTED_HOOK = "hermes_bridge_reported"  # hooks.db state key: markers queued once per session

# The time a pre_tool_call adapter (push guard, pip guard, ticket gate) may take
# in all (SIMP-D1-247). Hermes turns a hook callback past
# plugins.hook_callback_timeout (30 s) into a block and keeps blocking that hook
# for 60 s, so every brain-script run and `git worktree list` fits inside this
# budget; a shell-hook entry's `timeout` goes above it and below 30.
GUARD_BUDGET_S = 20
GUARD_RUN_S = 15          # one brain-script run, at most
GUARD_LIST_S = 5          # one `git worktree list`, at most
GUARD_MIN_START_S = 2     # a run or a listing does not start with less time left
TIMED_OUT = "_bridge_timed_out"   # run_script's answer when the script ran out of time


def _venv_py_path(root: Path) -> Path:
    """Repo venv interpreter, OS-aware: venv/Scripts/python.exe on Windows,
    venv/bin/python elsewhere (SIMP-L3-008 — the hard-coded POSIX path silently
    fell back to whatever interpreter spawned the hook on Windows)."""
    if os.name == "nt":
        return root / "venv" / "Scripts" / "python.exe"
    return root / "venv" / "bin" / "python"


VENV_PY = _venv_py_path(REPO_ROOT)


def _python() -> str:
    """Prefer the repo venv interpreter (deps: fastembed etc.), else sys."""
    return str(VENV_PY) if VENV_PY.is_file() else sys.executable


def read_payload() -> dict:
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def extra(data: dict) -> dict:
    """The payload's `extra` dict. `hermes hooks test --payload-file` puts the
    file's keys one level deeper (extra.extra); those win over the outer ones."""
    outer = data.get("extra")
    outer = outer if isinstance(outer, dict) else {}
    nested = outer.get("extra")
    if isinstance(nested, dict):
        return {**{k: v for k, v in outer.items() if k != "extra"}, **nested}
    return outer


def tool_input(data: dict) -> dict:
    """The tool's arguments: top-level tool_input, else extra's (hooks test)."""
    value = data.get("tool_input") or extra(data).get("tool_input")
    return dict(value) if isinstance(value, dict) else {}


def session_id(data: dict) -> str:
    """The Hermes session id ("unknown" when absent or empty)."""
    return str(data.get("session_id") or "unknown")


IMAGE_PLACEHOLDER = "[image]"


def _prompt_text(msg) -> str:
    """A user message as text: a string as it is; a multimodal list as its
    text parts, each image part as IMAGE_PLACEHOLDER, joined by newlines (no
    image data, SIMP-D1-247 F29); anything else as its str()."""
    if isinstance(msg, str):
        return msg
    if not isinstance(msg, list):
        return str(msg)
    texts = []
    for part in msg:
        text = _part_text(part)
        if text is None and isinstance(part, dict) and "image" in str(part.get("type") or ""):
            text = IMAGE_PLACEHOLDER
        if text:
            texts.append(text)
    return "\n".join(texts)


def hermes_prompt(data: dict) -> str:
    """The user's message from a Hermes pre_llm_call payload: extra.user_message
    (top-level `user_message` / `prompt` on some versions), as text (_prompt_text)."""
    for container in (extra(data), data):
        msg = container.get("user_message") or container.get("prompt")
        if msg:
            return _prompt_text(msg).strip()
    return ""


TRANSCRIPT_DIR = REPO_ROOT / "database" / "hermes_bridge" / "transcripts"
TRANSCRIPT_TURNS = 20          # text turns written, newest last
TRANSCRIPT_MAX_AGE_DAYS = 7    # transcript files older than this are deleted on a write
_TEXT_PART_TYPES = ("text", "input_text", "output_text")
# How the context Hermes injected on a multimodal (list) user turn opens. Hermes keeps that
# context as one text part appended to the turn (turn_context._append_multimodal_context):
# its own memory fence, then the pre_llm_call hooks' contexts (the brain's markers, the
# recall and gate blocks, the digest's ref-file line) or a spill notice for an oversized one.
_INJECTED_PART_RE = re.compile(
    r"\s*(?:<memory-context>|<memory-recall>|<protocol-gate>"
    r"|<memory-audit-status>|<memory-audit-toggle>|<memory-audit>|<reading-step>"
    r"|\[plugin hook output truncated"
    r"|# Session Digest — |\[[a-z][a-z0-9-]*(?::| degraded| MISSING:))")


def _part_text(part):
    if isinstance(part, str):
        return part
    if isinstance(part, dict) and part.get("type") in _TEXT_PART_TYPES and isinstance(part.get("text"), str):
        return part["text"]
    return None


def _history_text(content, role: str = "") -> str:
    """The text of an OpenAI-style message content: the string itself, or the
    text parts of a list joined by newlines (images and other parts left out).
    On a user turn's list, a last text part that is the context Hermes
    appended there (_INJECTED_PART_RE) is left out too: it is the brain's own
    injection, not the user's words."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = list(content)
    if role == "user" and len(parts) > 1:
        tail = _part_text(parts[-1])
        if tail is not None and _INJECTED_PART_RE.match(tail):
            parts = parts[:-1]
    texts = [_part_text(p) for p in parts]
    return "\n".join(t for t in texts if t)


def _iso(ts):
    """A Hermes message time (unix seconds) as the transcript's ISO 'Z' text; None when unreadable."""
    try:
        return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def history_records(history, sid: str, prompt: str = "") -> list:
    """Claude-format transcript records of the last TRANSCRIPT_TURNS text turns
    of a Hermes `conversation_history` (pre_llm_call's message list), oldest
    first: one {"type", "message": {"role", "content"}, "timestamp", "uuid"}
    per user or assistant message with text. Tool and system messages and
    tool-call-only assistant messages carry no turn and are left out, as
    memory_tree.record_turn leaves out Claude's tool records. A message with
    no time takes the time of the one before it (now for the first).
    Hermes appends the turn's own message before the hook runs, in its API
    form (a voice prefix, a /model note, gateway notes), so a last user
    message is written with `prompt` (the clean extra.user_message the
    scripts get, which lets them recognise and skip it), or left out when
    there is no prompt."""
    history = history if isinstance(history, list) else []
    current = len(history) - 1 if history and isinstance(history[-1], dict) \
        and history[-1].get("role") == "user" else None
    records = []
    last = None
    for i, msg in enumerate(history):
        if not isinstance(msg, dict):
            continue
        last = _iso(msg.get("timestamp")) or last
        role = msg.get("role")
        text = prompt if i == current else _history_text(msg.get("content"), role)
        if role not in ("user", "assistant") or not text.strip():
            continue
        stamp = last or _iso(datetime.now(timezone.utc).timestamp())
        records.append({"type": role, "message": {"role": role, "content": text},
                        "timestamp": stamp, "uuid": f"hermes-{sid}-{i}"})
    return records[-TRANSCRIPT_TURNS:]


def _prune_transcripts(folder: Path) -> None:
    """Delete transcript files (and left-over temp files) not written for TRANSCRIPT_MAX_AGE_DAYS."""
    cutoff = time.time() - TRANSCRIPT_MAX_AGE_DAYS * 86400
    for path in (*folder.glob("*.jsonl"), *folder.glob("*.tmp")):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass


def write_transcript(data: dict):
    """pre_llm_call: write the session's recent turns, from extra.conversation_history,
    as a Claude-format transcript (TRANSCRIPT_DIR/<session>.jsonl, replaced
    whole) for the brain scripts' `transcript_path`; returns its path, or None
    when the history has no text turn or the file cannot be written (fail-open:
    the script then weighs the prompt alone)."""
    sid = session_id(data)
    path = TRANSCRIPT_DIR / f"{_state_session(sid)}.jsonl"
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        records = history_records(extra(data).get("conversation_history"), sid, hermes_prompt(data))
        if not records:
            return None
        body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records).encode("utf-8")
        TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
        try:
            same = path.read_bytes() == body   # the other pre_llm_call adapter wrote it this turn
        except OSError:
            same = False
        if not same:
            tmp.write_bytes(body)
            os.replace(tmp, path)
            _prune_transcripts(TRANSCRIPT_DIR)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        return None
    return str(path)


def tool_result(data: dict):
    """A post_tool_call's result: extra.result (top-level tool_response / result
    on older payloads); a JSON string becomes the dict it holds (a terminal
    result is {"output", "exit_code", "error"[, "cwd"]}), any other string stays
    as it is."""
    resp = extra(data).get("result")
    if resp is None:
        resp = data.get("tool_response") or data.get("result") or ""
    if isinstance(resp, str):
        try:
            parsed = json.loads(resp)
        except ValueError:
            return resp
        return parsed if isinstance(parsed, dict) else resp
    return resp


CWD_WRITE_FAILED = "[hermes-bridge degraded: a session folder was not recorded (hooks.db write failed) — run doctor.py]"
SESSION_CHAIN_MAX = 8   # a subagent's ancestors followed in state.db, at most


def remember_cwd(data: dict) -> None:
    """post_tool_call: keep the folder a terminal command left the session in.
    Hermes holds that record in its own process only (terminal_tool
    `_session_cwd`, no file and no state.db column a hook can read), and its
    terminal result carries `cwd` exactly when the command changed it. As in
    Hermes, a command run with `workdir` changes no record. A failed hooks.db
    write is queued as a marker."""
    if (data.get("tool_name") or "") != "terminal" or tool_input(data).get("workdir"):
        return
    resp = tool_result(data)
    cwd = resp.get("cwd") if isinstance(resp, dict) else None
    if isinstance(cwd, str) and cwd.strip():
        sid = session_id(data)
        if not hook_state.set_state(CWD_HOOK, _state_session(sid), {"cwd": cwd}):
            queue_marker(sid, CWD_WRITE_FAILED)


def _hermes_state_db() -> Path:
    """Hermes's session database: state.db in Hermes's home (hermes_home, never raises)."""
    return hermes_home() / "state.db"


def _session_chain(sid: str) -> list:
    """[(session id, its state.db cwd)] for the session and its ancestors, read
    only from Hermes's state.db (a subagent's row names its parent in
    `parent_session_id`; its hook payload does not). [(sid, None)] when there is
    no database or no row. A database that is there but cannot be read is
    reported once per session as a marker."""
    chain, seen = [], set()
    db = _hermes_state_db()
    con = None
    try:
        if db.is_file():
            con = connect_db(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
        current = sid
        while current and current not in seen and len(chain) < SESSION_CHAIN_MAX:
            seen.add(current)
            row = None
            if con is not None:
                row = con.execute("SELECT parent_session_id, cwd FROM sessions WHERE id = ?",
                                  (current,)).fetchone()
            chain.append((current, row[1] if row else None))
            current = row[0] if row else None
    except Exception as e:
        queue_marker_once(sid, f"[hermes-bridge degraded: Hermes state.db unreadable ({type(e).__name__}), "
                               f"a subagent's parent folders are not judged — run doctor.py]")
        chain = chain[:1]
    finally:
        if con is not None:
            con.close()
    return chain or [(sid, None)]


# A delegated child (SIMP-D1-256, SIMP-D1-260): Hermes builds every delegated
# AIAgent with platform "subagent" (tools/delegate_tool.py), which a
# pre_llm_call / on_session_end payload carries as extra.platform, and creates its
# state.db row with source "subagent" (tools/delegate_tool_child_run.py, or the
# gateway owner's reserved row). Hermes's session chain is not the test: a
# compaction, /branch or reset gives the user's own session a new id whose
# state.db row has a parent.
CHILD_PLATFORM = "subagent"
CHILD_ROLE_HOOK = "hermes_child_role"            # hooks.db state key: a delegated child's role name
PROJECT_RECORD_LOG = "hermes_bridge_project"   # hook_events name of the first-record writes
# Same pattern as roles.ROLE_NAME_RE (kept here so bridge.py stays stdlib-only).
_ROLE_NAME_RE = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9_.-]*--)?[a-z0-9][a-z0-9_-]*$")
# Exact prefix delegate_adapter.role_context() injects (Hermes prepends "CONTEXT:\n" in state.db).
_ROLE_HEADER_RE = re.compile(r"^\s*(?:CONTEXT:\s*\r?\n)?\[role:\s*([^\]]+)\]")


def extract_role_header(text):
    """Extract and validate a leading `[role: <name>]` header (optional `CONTEXT:` prefix)."""
    if not isinstance(text, str):
        return None
    match = _ROLE_HEADER_RE.match(text)
    if not match:
        return None
    name = match.group(1).strip()
    if not name or not _ROLE_NAME_RE.fullmatch(name):
        return None
    return name


def _state_first_user_message(sid: str):
    """The content of the session's first user message in Hermes's state.db, read only.
    Returns None when there is no DB, no row, or no `messages` table. Raises on other
    SQLite/OS errors so callers can fail open with a degraded marker."""
    db = _hermes_state_db()
    if not db.is_file():
        return None
    con = connect_db(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        row = con.execute(
            "SELECT content FROM messages WHERE session_id = ? AND role = 'user' ORDER BY id ASC LIMIT 1",
            (sid,),
        ).fetchone()
    except sqlite3.OperationalError as e:
        if "no such table" in str(e).lower():
            return None
        raise
    finally:
        con.close()
    return row[0] if row else None


def record_child_role(data: dict) -> None:
    """pre_llm_call: write-once capture of a delegated child's role from its
    leading `[role: <name>]` header (injected by delegate_adapter.role_context()).
    Never raises and never overwrites an existing role."""
    try:
        raw = str(data.get("session_id") or "")
        if not raw or session_id(data) == "unknown":
            return
        platform = payload_platform(data)
        child = platform == CHILD_PLATFORM if platform else _state_source(raw) == CHILD_PLATFORM
        if not child:
            return
        key = _state_session(raw)
        existing = read_state(CHILD_ROLE_HOOK, key)
        if existing is UNREADABLE or (isinstance(existing, str) and existing):
            return
        first_text = None
        history = extra(data).get("conversation_history")
        if isinstance(history, list):
            for msg in history:
                if isinstance(msg, dict) and msg.get("role") == "user":
                    first_text = _history_text(msg.get("content"), "user")
                    break
        if not (first_text and first_text.strip()) and extra(data).get("is_first_turn"):
            first_text = hermes_prompt(data)
        role = extract_role_header(first_text)
        if role:
            hook_state.set_state(CHILD_ROLE_HOOK, key, role)
    except Exception:
        pass


def child_role(data: dict):
    """The delegated child's role name, or None for an unroled/default child.
    Checks explicit `agent_type`, then cached CHILD_ROLE_HOOK, then state.db's
    first user message (caching on hit). Raises on corrupt/unreadable state.db
    so pre_tool_call adapters fail open with a degraded marker."""
    for candidate in (data.get("agent_type"), extra(data).get("agent_type")):
        if isinstance(candidate, str):
            name = candidate.strip()
            if name and name != CHILD_PLATFORM and _ROLE_NAME_RE.fullmatch(name):
                return name
    raw = str(data.get("session_id") or "")
    if not raw or session_id(data) == "unknown":
        return None
    key = _state_session(raw)
    cached = read_state(CHILD_ROLE_HOOK, key)
    if isinstance(cached, str) and cached != CHILD_PLATFORM and _ROLE_NAME_RE.fullmatch(cached):
        return cached
    first_msg = _state_first_user_message(raw)
    role = extract_role_header(first_msg)
    if role:
        if cached is not UNREADABLE:
            hook_state.set_state(CHILD_ROLE_HOOK, key, role)
        return role
    return None


def payload_platform(data: dict) -> str:
    """The payload's platform: extra.platform, else a top-level `platform`; "" when neither."""
    value = extra(data).get("platform") or data.get("platform")
    return value if isinstance(value, str) else ""


def _state_source(sid: str):
    """The `source` of the session's state.db row, read only; None with no row or no database."""
    db = _hermes_state_db()
    if not db.is_file():
        return None
    con = connect_db(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        row = con.execute("SELECT source FROM sessions WHERE id = ?", (sid,)).fetchone()
    finally:
        con.close()
    return row[0] if row else None


def _record_degraded(key: str, reason: str) -> None:
    hook_state.log_event(PROJECT_RECORD_LOG, key, "first-record", "degraded", reason=reason[:300])


def ensure_project_record(data: dict) -> None:
    """The session's first hermes_project record (SIMP-D1-260, memory SIMP-M-D1-294,
    -295, -298, -300), written by the first adapter that sees the session: the
    digest adapter before the digest runs, and every pre_tool_call / post_tool_call
    adapter that pins a session, so a session Hermes switched to a new id mid-turn
    (a compaction) has its record before its first edit or terminal command.
    A session that has a row, or no row but its own SessionStart stamp (open
    before records existed; a new id has none yet, the digest stamps after
    this): nothing. Otherwise, with its parent from state.db (_session_chain;
    a hook payload carries none), and a parent that follows someone followed
    straight to that one (no longer chain than the parent's):
      - a delegated child (payload platform "subagent"; with no platform in the
        payload, its state.db source "subagent") follows its parent, read live;
      - any other session with a parent (a compaction, /branch or reset) takes
        the parent's current project as `inherit` (its record, else its stamp,
        else none);
      - no parent: nothing; the digest writes `start` (or `inherit` from an old
        stamp).
    A parent whose record cannot be read, a child with no parent, and a failed
    write are logged as degraded and write nothing. Never raises."""
    key = _state_session(session_id(data))
    try:
        raw = str(data.get("session_id") or "")
        if not raw or hook_state.hermes_row_exists(key) or hook_state.read_hermes_answer(key)[0] == "stamp":
            return      # a row, or a stamp from before records existed: it answers (memory SIMP-M-D1-298)
        chain = _session_chain(raw)
        parent = chain[1][0] if len(chain) > 1 else None
        platform = payload_platform(data)
        child = platform == CHILD_PLATFORM if platform else \
            bool(parent) and _state_source(raw) == CHILD_PLATFORM
        if not parent:
            if child:
                _record_degraded(key, "a delegated child with no parent in Hermes's state.db: no project")
            return
        status, record = hook_state.read_hermes_record(parent)
        if status == "ok" and "follow" in record:     # never a longer chain than the parent's
            written, what = hook_state.set_hermes_follow(key, record["follow"]), f"follow {record['follow']}"
        elif child:
            written, what = hook_state.set_hermes_follow(key, parent), f"follow {parent}"
        else:
            status, project = hook_state.read_hermes_answer(parent)
            if status == "unreadable":
                _record_degraded(key, f"the project record of parent {parent} cannot be read: nothing written")
                return
            written, what = hook_state.set_hermes_project(key, project, "inherit"), f"inherit {project!r}"
        if not written:
            _record_degraded(key, f"{what}: the hooks.db write failed")
    except Exception as e:
        _record_degraded(key, f"{type(e).__name__}: nothing written")


def _process_cwd():
    """This process's folder, or None when it cannot be read (a deleted folder)."""
    try:
        return os.getcwd()
    except OSError:
        return None


def _git_toplevel(folder: str):
    """The top of the git checkout holding `folder` (the nearest folder with a
    .git directory or file, so a worktree is its own top), or None."""
    try:
        here = Path(folder).expanduser().resolve()
        for candidate in (here, *here.parents):
            if (candidate / ".git").exists():
                return candidate
    except Exception:
        pass
    return None


def _worktree_entries(listing: str) -> list:
    """`git worktree list --porcelain` as [{"path": Path, "branch": bool, "prunable": bool}]."""
    entries = []
    for block in listing.replace("\r\n", "\n").split("\n\n"):
        lines = block.splitlines()
        path = next((ln[len("worktree "):] for ln in lines if ln.startswith("worktree ")), None)
        if path:
            entries.append({"path": Path(path),
                            "branch": any(ln.startswith("branch ") for ln in lines),
                            "prunable": any(ln.startswith("prunable") for ln in lines)})
    return entries


class Budget:
    """The time a pre_tool_call adapter has left (GUARD_BUDGET_S from its start,
    read when the adapter starts, so a test can set it smaller)."""

    def __init__(self, seconds=None):
        self.seconds = GUARD_BUDGET_S if seconds is None else seconds
        self.deadline = time.monotonic() + self.seconds

    def timeout(self, cap: float):
        """`cap` or the time left, whichever is less; None when less than
        GUARD_MIN_START_S is left (nothing more is started)."""
        left = self.deadline - time.monotonic()
        return None if left < GUARD_MIN_START_S else min(cap, left)


class OutOfTime(Exception):
    """A budget ran out before `what` was done (its text names it)."""


def hermes_worktrees(folders: list, budget: Budget = None) -> list:
    """The worktrees Hermes made for the repos holding `folders`: every
    `git worktree list` entry under `<P>/.worktrees/` for any listed worktree P
    (Hermes puts a subagent's isolated tree, `subagent-<id>`, under the parent's
    own top folder, which can itself be a linked worktree; a `hermes -w` tree is
    `hermes-<id>` or the name given). An entry whose folder is gone (git marks
    it prunable) or with no branch checked out is left out: a guard judging it
    could only refuse with a reason about a folder nothing runs in (a detached
    tree some other candidate names is judged as that candidate). One git call
    per repo. With a `budget`, each call gets min(GUARD_LIST_S, time left), and
    a repo that cannot be listed in time raises OutOfTime."""
    covered, found = set(), []
    for folder in folders:
        top = _git_toplevel(folder)
        if top is None or top in covered:
            continue
        covered.add(top)
        timeout = GUARD_LIST_S if budget is None else budget.timeout(GUARD_LIST_S)
        if timeout is None:
            raise OutOfTime(f"the Hermes worktrees of {top}")
        try:
            proc = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"],
                                  capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            if budget is not None:
                raise OutOfTime(f"the Hermes worktrees of {top}")
            continue
        except Exception:
            continue
        if proc.returncode != 0:
            continue
        entries = _worktree_entries(proc.stdout.decode("utf-8", "replace"))
        tops = [e["path"].resolve() for e in entries]
        covered.update(tops)
        hermes_dirs = [t / ".worktrees" for t in tops]
        for entry, resolved in zip(entries, tops):
            if entry["prunable"] or not entry["branch"] or not resolved.is_dir():
                continue
            if any(resolved.is_relative_to(d) for d in hermes_dirs) and str(resolved) not in found:
                found.append(str(resolved))
    return found


def command_cwds(data: dict, worktrees: bool = True, include_workdir: bool = True) -> list:
    """Every folder a tool call may run in, first to last, without repeats. The
    bridge cannot know a Hermes session's folder for sure (Hermes keeps its
    record in its own process), so a guard judges the call in each, most
    likely first (SIMP-D1-247: under a time budget the first ones are judged
    before time runs out): the call's `workdir` (when `include_workdir` is True;
    a leading ~ expanded); the folder remember_cwd kept
    for the session; TERMINAL_CWD of the Hermes process (`hermes -w` and
    `terminal.cwd` point it at the folder commands start in); the folders kept
    for each ancestor (a subagent starts in its parent's folder); the state.db
    cwd of the session, then of each ancestor; the payload cwd (the Hermes
    process's folder); this process's folder; then, with `worktrees`, every
    worktree Hermes made for the repos of those folders (hermes_worktrees). A
    folder that cannot be read is left out. [] when none is known."""
    found = []
    if include_workdir:
        workdir = tool_input(data).get("workdir")
        if isinstance(workdir, str) and workdir.startswith("~"):
            try:
                workdir = str(Path(workdir).expanduser())   # Hermes runs a ~/... workdir in $HOME/...
            except RuntimeError:
                pass   # an unknown ~user: left as it is, the other folders are still judged
        found.append(workdir if isinstance(workdir, str) else None)
    chain = _session_chain(session_id(data))
    records = []
    for sid, _ in chain:
        record = hook_state.get_state(CWD_HOOK, _state_session(sid))
        records.append(record.get("cwd") if isinstance(record, dict) else None)
    found.append(records[0])
    found.append(os.environ.get("TERMINAL_CWD"))
    found.extend(records[1:])
    found.extend(state_cwd for _, state_cwd in chain)
    found.append(data.get("cwd"))
    found.append(_process_cwd())
    out = []
    for cwd in found:
        if isinstance(cwd, str) and cwd.strip() and cwd not in out:
            out.append(cwd)
    for cwd in (hermes_worktrees(out) if worktrees else []):
        if cwd not in out:
            out.append(cwd)
    return out


NO_FOLDER = ("{guard}: the folder this command runs in could not be determined (no workdir, no "
             "recorded folder, no payload cwd, and the process folder is unreadable), so it is "
             "refused. Run it with the terminal tool's workdir set, or run it yourself in a terminal.")


def judged_in(message: str, cwd: str) -> str:
    """A block message naming the folder the call was judged in."""
    return f"{message} (judged in {cwd})"


OUT_OF_TIME = ("{guard}: out of time - the {budget} s budget ran out before {what} was judged "
               "({judged} folder(s) judged, none refused), so the command is refused (fail closed). "
               "Run it again, or run it yourself in a terminal.")


def run_script(script: str, payload: dict, timeout: float = 25, args=()) -> dict:
    """Run a simplex_mind hook script with a translated payload; return its
    stdout parsed as JSON ({} on any failure; {TIMED_OUT: True} when it ran
    past `timeout`, which claude_result_parts reads as no answer)."""
    path = REPO_ROOT / "src" / "utils" / "agent_skills" / script
    try:
        proc = subprocess.run(
            [_python(), str(path), *args],
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
            timeout=timeout,
        )
        out = proc.stdout.decode("utf-8", "replace").strip()
        if not out:
            return {}
        result = json.loads(out.splitlines()[-1])
        return result if isinstance(result, dict) else {}
    except subprocess.TimeoutExpired:
        return {TIMED_OUT: True}
    except Exception:
        return {}


def claude_result_parts(result: dict) -> tuple:
    """(decision, reason, marker, context) from a Claude-shaped hook answer:
    permissionDecision[Reason] at the top level or in hookSpecificOutput,
    systemMessage, hookSpecificOutput.additionalContext ("" when absent)."""
    result = result if isinstance(result, dict) else {}
    hso = result.get("hookSpecificOutput")
    hso = hso if isinstance(hso, dict) else {}
    decision = result.get("permissionDecision") or hso.get("permissionDecision") or ""
    reason = result.get("permissionDecisionReason") or hso.get("permissionDecisionReason") or ""
    marker = result.get("systemMessage") or ""
    context = hso.get("additionalContext") or result.get("context") or ""
    return str(decision), str(reason), str(marker), str(context)


def _with_marker(marker: str, message: str) -> str:
    return " ".join(p for p in (marker, message) if p)


def emit_block(message: str, marker: str = "") -> None:
    """pre_tool_call: refuse the tool call, the message shown to the agent."""
    print(json.dumps({"action": "block", "message": _with_marker(marker, message)}))


def emit_continue(message: str) -> None:
    """pre_verify: tell the agent to keep working, with the message."""
    print(json.dumps({"action": "continue", "message": message}))


def emit_context(result: dict, markers=()) -> None:
    """pre_llm_call: translate a Claude-shaped hook answer into Hermes's
    {"context": text}. `markers` (drained from the queue) come first, then the
    answer's own systemMessage, then its context."""
    _, _, marker, ctx = claude_result_parts(result)
    parts = [p for p in (*markers, marker, ctx) if p]
    if parts:
        print(json.dumps({"context": "\n".join(parts)}))


# SPILL_MAX_CHARS (wiring.py): the hooks.output_spill.max_chars the setup writes; longer context is a preview.
DIGEST_CUT_NOTE = (f"(digest cut to fit Hermes's {SPILL_MAX_CHARS:,}-character hook context - run `simplex digest` "
                   "for all of it)")


def digest_context(result: dict, markers=()) -> str:
    """The session digest's Hermes context (SIMP-D1-247): `markers` first, then
    the digest's marker, then its text. session_digest.py --hook gives the
    "Latest tickets" greeting in systemMessage with its ref-file marker as the
    last line, and the same lines are in the text: only that last line is kept,
    and only when the text does not hold it already. Kept under
    SPILL_MAX_CHARS: whole lines go from the end, then DIGEST_CUT_NOTE. "" when
    there is nothing to show."""
    _, _, marker, ctx = claude_result_parts(result)
    lines = marker.strip().splitlines()
    own = lines[-1].strip() if lines else ""
    parts = [p for p in (*markers, "" if own in ctx else own, ctx) if p]
    text = "\n".join(parts)
    if len(text) < SPILL_MAX_CHARS:
        return text
    kept = text.split("\n")
    while kept and len("\n".join(kept)) + 1 + len(DIGEST_CUT_NOTE) >= SPILL_MAX_CHARS:
        kept.pop()
    return "\n".join(kept + [DIGEST_CUT_NOTE])


def _state_session(sid: str) -> str:
    """The session id as the brain's hook scripts store it in hooks.db."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(sid))[:64]


UNREADABLE = object()   # read_state's answer when hooks.db cannot be read


def read_state(hook: str, key: str):
    """The (key, hook) state of hooks.db: its value, None when there is no row,
    or UNREADABLE when hooks.db cannot be read (hook_state.get_state answers
    its `default` for both, so it cannot tell them apart)."""
    try:
        conn = hook_state.get_connection()
        try:
            row = conn.execute("SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                               (key, hook)).fetchone()
        finally:
            conn.close()
        return json.loads(row["state"]) if row else None
    except Exception:
        return UNREADABLE


def queue_marker_once(sid: str, text: str) -> None:
    """queue_marker, at most once per session for the same text."""
    key = _state_session(sid)
    reported = hook_state.get_state(REPORTED_HOOK, key) or []
    if not isinstance(reported, list) or text in reported:
        return
    hook_state.set_state(REPORTED_HOOK, key, reported + [text])
    queue_marker(sid, text)


def queue_marker(sid: str, text: str) -> None:
    """Keep a marker an event other than pre_llm_call cannot show, for the next
    prompt's context (hooks.db, fail-open)."""
    if not text:
        return
    key = _state_session(sid)
    queued = hook_state.get_state(MARKER_HOOK, key) or []
    if not isinstance(queued, list):
        queued = []
    queued.append(str(text))
    hook_state.set_state(MARKER_HOOK, key, queued)


def drain_markers(sid: str) -> list:
    """The queued markers of the session, oldest first; the queue is emptied."""
    key = _state_session(sid)
    queued = hook_state.get_state(MARKER_HOOK, key) or []
    if not isinstance(queued, list) or not queued:
        return []
    hook_state.set_state(MARKER_HOOK, key, [])
    return [str(m) for m in queued if m]


def brain_module(name: str):
    """A brain hook script imported as a module (push_guard, pip_guard), for its
    own parsing functions; None when it cannot be imported."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        return importlib.import_module(name)
    except Exception:
        return None


def guard_terminal(data: dict, script: str, fallback_reason: str, relevant=None, in_scope=None) -> int:
    """pre_tool_call for a Claude Bash guard (push_guard, pip_guard): Hermes
    `terminal` -> Claude `Bash`, judged in every folder of command_cwds, the
    Hermes worktrees last (listed only when every other folder passed). The
    first deny becomes a block naming its folder; markers without a deny are
    queued once each. `relevant(command)` False (a command the guard skips at
    once whatever the folder) runs the guard in the first folder only. With no
    folder known the command is refused when `in_scope(command)` (the guard
    would judge it; every command when not given) and passes otherwise.
    Everything runs inside one Budget (SIMP-D1-247): when it runs out, or a run
    or a listing times out, before every folder was judged, a command in scope
    is refused with OUT_OF_TIME (fail closed) and any other passes."""
    if (data.get("tool_name") or "") != "terminal":
        return 0
    budget = Budget()
    ensure_project_record(data)   # inside the budget: the runs below get only the time left
    args = tool_input(data)
    command = str(args.get("command") or "")
    sid = session_id(data)
    guard = fallback_reason.rstrip(".")
    cwds = command_cwds(data, worktrees=False)
    if not cwds:   # fail closed: a guard judged in no folder protects nothing
        if in_scope is None or in_scope(command):
            emit_block(NO_FOLDER.format(guard=guard))
        return 0
    once = relevant is not None and not relevant(command)
    pending = cwds[:1] if once else list(cwds)
    listed = once   # the Hermes worktrees: still to be listed
    judged, markers = [], []

    def finish(what=None) -> int:
        if what is not None and (in_scope is None or in_scope(command)):
            emit_block(OUT_OF_TIME.format(guard=guard, budget=budget.seconds, what=what, judged=len(judged)))
        for marker in markers:
            queue_marker(sid, marker)
        return 0

    while pending or not listed:
        if not pending:
            listed = True
            try:
                pending = [w for w in hermes_worktrees(cwds, budget) if w not in judged]
            except OutOfTime as e:
                return finish(str(e))
            continue
        cwd = pending.pop(0)
        timeout = budget.timeout(GUARD_RUN_S)
        if timeout is None:
            return finish(cwd)
        payload = {"session_id": sid, "tool_name": "Bash", "tool_input": args, "cwd": cwd}
        result = run_script(script, payload, timeout=timeout)
        if result.get(TIMED_OUT):
            return finish(cwd)
        decision, reason, marker, _ = claude_result_parts(result)
        if decision == "deny":
            emit_block(judged_in(reason or fallback_reason, cwd), marker)
            return 0
        judged.append(cwd)
        if marker and marker not in markers:
            markers.append(marker)
    return finish()
