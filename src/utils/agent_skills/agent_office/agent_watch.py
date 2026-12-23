"""
Tool: Agent watch — turn subagent files and state into office events
Purpose: the reader behind `simplex office` (SIMP-D2-161, extended SIMP-D1-332).
         Watches subagents across Claude Code
         (~/.claude/projects/<folder>/<session-id>/subagents/agent-<id>.meta.json + .jsonl),
         Antigravity (~/.gemini/antigravity{,-cli,-ide}/brain/<id>/.system_generated/logs/),
         and Hermes Agent ($HERMES_HOME/state.db).
         AgentWatcher.poll() reads what is new and returns the events the office
         page understands: agent_spawned, agent_working, agent_completed.

What leaves this module, and nothing else: the agent's id, its type, the first
TASK_CHARS of its task description, and per tool call a reduced status — the
tool name, a file's base name, the first COMMAND_CHARS of a shell command, the
first PATTERN_CHARS of a search pattern, a fetched URL's host name, a skill's
name. No prompt text, no results, no thinking, no final answers. A command or
pattern is cut, not cleaned: whatever its first characters hold is shown.

Finished is not written down anywhere (measured 2026-10-11 on 441 transcripts,
Claude Code 2.1.296): 421 end on an assistant text line whose stop_reason is
end_turn or stop_sequence, 19 on a text line with no stop_reason, 1 mid-thought.
A text line with no stop_reason is NOT an end by itself — 126 of them were
followed by more work after a pause of over 20 seconds — so the rule is:
  text + end_turn/stop_sequence, quiet for DONE_QUIET_S    -> done
  text with no stop_reason,      quiet for UNSURE_QUIET_S  -> done
  anything else,                 quiet for STALE_S         -> no activity
A transcript that grows again afterwards is a resumed agent and arrives again
under the same id.

Cost: agents in the room are looked at on every poll; everything else (new
agents, finished ones growing again, files that vanished) once per RESCAN_S,
from one directory listing per session folder.
"""

import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .._common import connect_db as _connect_db
except ImportError:
    _skills_root = str(Path(__file__).resolve().parents[1])
    if _skills_root not in sys.path:
        sys.path.insert(0, _skills_root)
    from _common import connect_db as _connect_db

AGENT_DIR = "subagents"
AGENT_PREFIX = "agent-"
META_SUFFIX = ".meta.json"
TRANSCRIPT_SUFFIX = ".jsonl"
AGENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

ALIVE_WINDOW_S = 600    # at start: a transcript touched within this is a live agent
DONE_QUIET_S = 5
UNSURE_QUIET_S = 180
STALE_S = 1800
RESCAN_S = 3            # how often the folders are listed
TAIL_BYTES = 262144     # at start only the tail of a live transcript is read

TASK_CHARS = 80
COMMAND_CHARS = 60
PATTERN_CHARS = 30
NAME_CHARS = 40
MAX_STATUS_PER_POLL = 3  # a burst of tool calls shows its last few, not all

DONE_STOP_REASONS = ("end_turn", "stop_sequence")
ASSISTANT_KINDS = ("tool", "text", "thinking")
DEFAULT_ROLE = "general-purpose"

_FILE_TOOLS = {"Read": "reading", "Edit": "editing", "MultiEdit": "editing",
               "Write": "writing", "NotebookEdit": "editing",
               "read_file": "reading", "edit_file": "editing",
               "write_file": "writing", "patch": "editing"}
_SHELL_TOOLS = ("Bash", "PowerShell", "run_command", "terminal")
_AGY_SENDER_RE = re.compile(r"sender=([0-9a-f-]{8,})|\[Subagent|subagent", re.I)
_AGY_LOGS_REL = (".system_generated", "logs")
_AGY_TRANSCRIPTS = ("transcript.jsonl", "transcript_full.jsonl")


def _unwrap_agy_arg(val):
    if isinstance(val, str):
        s = val.strip()
        if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
            try:
                decoded = json.loads(s)
                if isinstance(decoded, str):
                    return decoded
            except ValueError:
                pass
    return val


def _text(value) -> str:
    """Only real strings are ever shown; anything else (a dict, a list) is nothing."""
    return value if isinstance(value, str) else ""


def _clip(text, limit: int) -> str:
    text = " ".join(_text(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _base_name(path) -> str:
    return re.split(r"[\\/]", _text(path).rstrip("\\/"))[-1]


def _host(url) -> str:
    try:
        return urlsplit(_text(url)).hostname or ""
    except ValueError:
        return ""


def describe_tool_use(name, tool_input) -> str:
    """The reduced status line for one tool call (see the module docstring)."""
    name = _text(name) or "tool"
    inp = tool_input if isinstance(tool_input, dict) else {}
    if name in _FILE_TOOLS:
        target = _clip(_base_name(inp.get("file_path") or inp.get("notebook_path")
                                  or inp.get("Path") or inp.get("path")), NAME_CHARS)
        return f"{_FILE_TOOLS[name]} {target}".strip()
    if name in _SHELL_TOOLS:
        return f"running: {_clip(inp.get('command') or inp.get('CommandLine'), COMMAND_CHARS)}"
    if name in ("Grep", "grep_search", "search_files"):
        return f"searching for '{_clip(inp.get('pattern') or inp.get('Query') or inp.get('query'), PATTERN_CHARS)}'"
    if name in ("Glob", "find_by_name"):
        return f"finding {_clip(inp.get('pattern') or inp.get('Pattern'), PATTERN_CHARS)}"
    if name in ("WebSearch", "search_web"):
        return "searching the web"
    if name in ("WebFetch", "web_extract"):
        return f"fetching {_clip(_host(inp.get('url') or inp.get('Url')), NAME_CHARS)}".strip()
    if name in ("Agent", "Task", "invoke_subagent", "delegate_task"):
        return "starting a helper"
    if name == "Skill":
        skill = _clip(inp.get("skill"), NAME_CHARS)
        return f"using /{skill}" if skill else "using a skill"
    if name.startswith("mcp__"):
        server, _, tool = name[len("mcp__"):].partition("__")
        return _clip(f"{server}: {tool}" if tool else server, NAME_CHARS + 20)
    return f"using {_clip(name, NAME_CHARS)}"


def classify_line(record) -> tuple:
    """(kind, status, stop_reason) for one transcript record. kind is 'tool',
    'text', 'thinking' or 'user'; None for records that say nothing about what
    the agent is doing (attachments, summaries, anything unknown)."""
    if not isinstance(record, dict):
        return None, None, None
    rtype = record.get("type")
    # Antigravity CLI transcript records carry step_index + type
    if "step_index" in record and rtype in ("PLANNER_RESPONSE", "USER_INPUT", "GENERIC", "SYSTEM_MESSAGE"):
        if rtype in ("USER_INPUT", "GENERIC"):
            return "user", None, None
        if rtype == "PLANNER_RESPONSE":
            tcs = [tc for tc in (record.get("tool_calls") or []) if isinstance(tc, dict)]
            if tcs:
                tc = tcs[-1]
                raw_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                args = {k: _unwrap_agy_arg(v) for k, v in raw_args.items()}
                return "tool", describe_tool_use(tc.get("name"), args), None
            if isinstance(record.get("content"), str) and record["content"].strip():
                return "text", None, "end_turn"
            return "thinking", None, None
        return None, None, None
    if rtype == "user":
        return "user", None, None
    if rtype != "assistant":
        return None, None, None
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    content = message.get("content")
    blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
    tools = [b for b in blocks if b.get("type") == "tool_use"]
    if tools:
        return "tool", describe_tool_use(tools[-1].get("name"), tools[-1].get("input")), None
    if any(b.get("type") == "text" for b in blocks) or isinstance(content, str):
        return "text", None, _text(message.get("stop_reason")) or None
    if any(b.get("type") == "thinking" for b in blocks):
        return "thinking", None, None
    return None, None, None


def read_new_records(path: Path, offset: int, skip_partial_first: bool = False) -> tuple:
    """(records, new_offset): the complete lines after `offset`. A last line
    with no newline yet is left for the next read; a line that is not JSON is
    skipped."""
    try:
        with open(path, "rb") as fh:
            fh.seek(offset)
            data = fh.read()
    except OSError:
        return [], offset
    end = data.rfind(b"\n")
    if end < 0:
        return [], offset
    lines = data[:end].split(b"\n")
    if skip_partial_first and lines:
        lines = lines[1:]  # the read started mid-line
    records = []
    for raw in lines:
        if not raw.strip():
            continue
        try:
            records.append(json.loads(raw.decode("utf-8", errors="replace")))
        except (ValueError, RecursionError):  # ValueError: bad JSON, or an over-long number
            continue
    return records, offset + end + 1


def read_meta(path: Path):
    """The agent's meta file as a dict; None when it is missing, half-written
    or not a JSON object (the caller tries again on its next pass)."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _read_antigravity_header(path: Path):
    """Return `(role, task)` when `path`'s leading non-SDK SYSTEM_MESSAGE records hold an
    Antigravity subagent sender, else None. Skips leading SYSTEM_SDK hook injections."""
    try:
        seen = 0
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if not (isinstance(obj, dict) and "step_index" in obj and obj.get("type") == "SYSTEM_MESSAGE"):
                    return None
                seen += 1
                if obj.get("source") != "SYSTEM_SDK":
                    content = _text(obj.get("content"))
                    if _AGY_SENDER_RE.search(content):
                        role_m = re.search(r"(?:role|agent)\s*[:=]\s*([A-Za-z0-9_.-]+)", content, re.I)
                        role = _clip(role_m.group(1), NAME_CHARS) if role_m else DEFAULT_ROLE
                        first_line = next((ln.strip() for ln in content.splitlines() if ln.strip()), "")
                        return role, _clip(first_line, TASK_CHARS)
                if seen >= 10:
                    return None
    except (OSError, ValueError):
        return None
    return None


class _Agent:
    __slots__ = ("agent_id", "meta_path", "jsonl_path", "role", "task", "offset", "last_kind",
                 "last_stop", "last_growth", "alive", "stopped", "meta_mtime", "status",
                 "source", "hermes_msg_id")

    def __init__(self, agent_id: str, meta_path: Path = None, jsonl_path: Path = None,
                 source: str = "claude"):
        self.agent_id = agent_id
        self.meta_path = meta_path
        if jsonl_path is not None:
            self.jsonl_path = jsonl_path
        elif meta_path is not None:
            self.jsonl_path = meta_path.with_name(meta_path.name[:-len(META_SUFFIX)] + TRANSCRIPT_SUFFIX)
        else:
            self.jsonl_path = None
        self.role = DEFAULT_ROLE
        self.task = ""
        self.offset = 0
        self.last_kind = None
        self.last_stop = None
        self.last_growth = 0.0
        self.alive = False
        self.stopped = False
        self.meta_mtime = None
        self.status = ""
        self.source = source
        self.hermes_msg_id = 0

    def public(self) -> dict:
        prefix = "agent-" if self.source == "claude" else f"{self.source}-"
        return {"id": f"{prefix}{self.agent_id}", "name": self.role, "role": self.role,
                "task": self.task}


class AgentWatcher:
    """Call poll() about once a second, from one thread. Every time setting is
    a constructor argument so tests run on an invented clock."""

    def __init__(self, dirs, clock=time.time, alive_window=ALIVE_WINDOW_S,
                 done_quiet=DONE_QUIET_S, unsure_quiet=UNSURE_QUIET_S, stale=STALE_S,
                 rescan=RESCAN_S, hermes_db=None):
        self.dirs = [Path(d) for d in dirs]
        self.hermes_db = Path(hermes_db) if hermes_db else None
        self.clock = clock
        self.alive_window = alive_window
        self.done_quiet = done_quiet
        self.unsure_quiet = unsure_quiet
        self.stale = stale
        self.rescan = rescan
        self.agents = {}
        self.errors = 0          # passes over one agent that raised; that agent is skipped, not the rest
        self.last_error = ""
        self._last_scan = None

    @property
    def watch_count(self) -> int:
        return len(self.dirs) + (1 if self.hermes_db and self.hermes_db.is_file() else 0)

    # ── public ──────────────────────────────────────────────────────────────

    def poll(self) -> list:
        now = self.clock()
        events = []
        grown = set()
        # abs(): a clock set backwards must not stop the listing
        if self._last_scan is None or abs(now - self._last_scan) >= self.rescan:
            first = self._last_scan is None
            self._last_scan = now
            grown = self._scan(now, events, first)
        for agent in list(self.agents.values()):
            if agent.source == "hermes":
                continue
            if agent.alive or agent.agent_id in grown:
                self._guarded(self._advance, agent, now, events)
        if self.hermes_db is not None:
            self._poll_hermes(now, events)
        return events

    def alive(self) -> list:
        """Every agent currently in the room, oldest growth first."""
        rows = [a for a in self.agents.values() if a.alive]
        rows.sort(key=lambda a: (a.last_growth, a.agent_id))
        return [dict(a.public(), status=a.status) for a in rows]

    # ── internals ───────────────────────────────────────────────────────────

    def _guarded(self, step, agent: _Agent, now: float, events: list) -> None:
        """One agent's files must never stop the reader for the others."""
        try:
            step(agent, now, events)
        except Exception as e:
            self.errors += 1
            self.last_error = f"{type(e).__name__} on agent-{agent.agent_id}"
            try:  # step past whatever could not be read
                agent.offset = agent.jsonl_path.stat().st_size
            except OSError:
                pass

    def _listing(self):
        """(key, meta_path, jsonl_path, size_or_None, source) for Claude Code and Antigravity subagents."""
        for base in self.dirs:
            try:
                sessions = [e for e in os.scandir(base) if e.is_dir()]
            except OSError:
                continue
            for session_entry in sessions:
                session = session_entry.path
                # Claude Code subagents: <base>/<session>/subagents/agent-<id>.meta.json
                try:
                    entries = list(os.scandir(os.path.join(session, AGENT_DIR)))
                except OSError:
                    entries = []
                if entries:
                    sizes = {}
                    for entry in entries:
                        if entry.name.startswith(AGENT_PREFIX) and entry.name.endswith(TRANSCRIPT_SUFFIX):
                            try:
                                sizes[entry.name[:-len(TRANSCRIPT_SUFFIX)]] = entry.stat().st_size
                            except OSError:
                                pass
                    for entry in entries:
                        if entry.name.startswith(AGENT_PREFIX) and entry.name.endswith(META_SUFFIX):
                            stem = entry.name[:-len(META_SUFFIX)]
                            agent_id = stem[len(AGENT_PREFIX):]
                            if AGENT_ID_RE.match(agent_id):
                                yield agent_id, Path(entry.path), None, sizes.get(stem), "claude"
                    continue
                # Antigravity CLI subagents: <brain>/<conv-id>/.system_generated/logs/transcript.jsonl
                logs_dir = Path(session, *_AGY_LOGS_REL)
                tpath = next((logs_dir / n for n in _AGY_TRANSCRIPTS if (logs_dir / n).is_file()), None)
                if tpath is not None:
                    conv_id = session_entry.name
                    if AGENT_ID_RE.match(conv_id):
                        try:
                            size = tpath.stat().st_size
                        except OSError:
                            size = None
                        yield conv_id, None, tpath, size, "antigravity"

    def _scan(self, now: float, events: list, first: bool) -> set:
        """Register new agents, drop vanished ones; returns the ids of agents
        outside the room whose transcript grew (a resume, to be read this pass)."""
        seen, grown = set(), set()
        for agent_id, meta_path, jsonl_path, size, source in self._listing():
            if source == "antigravity" and agent_id not in self.agents:
                header = _read_antigravity_header(jsonl_path)
                if header is None:
                    continue
            seen.add(agent_id)
            agent = self.agents.get(agent_id)
            if agent is not None:
                if not agent.alive and size is not None and size != agent.offset:
                    grown.add(agent_id)
                continue
            agent = _Agent(agent_id, meta_path=meta_path, jsonl_path=jsonl_path, source=source)
            if source == "claude":
                if not self._load_meta(agent):
                    continue  # half-written: registered on a later pass, when it is whole
            else:
                header = _read_antigravity_header(jsonl_path)
                if header is None:
                    continue
                agent.role, agent.task = header
            self.agents[agent_id] = agent
            self._guarded(self._adopt_existing if first else self._adopt_new, agent, now, events)
        for agent_id in [i for i, a in self.agents.items() if a.source != "hermes" and i not in seen]:
            agent = self.agents.pop(agent_id)
            if agent.alive:
                self._complete(agent, "gone", events)
        return grown

    def _load_meta(self, agent: _Agent) -> bool:
        meta = read_meta(agent.meta_path)
        if meta is None:
            return False
        try:
            agent.meta_mtime = agent.meta_path.stat().st_mtime
        except OSError:
            agent.meta_mtime = None
        agent.role = _clip(meta.get("agentType"), NAME_CHARS) or DEFAULT_ROLE
        agent.task = _clip(meta.get("description"), TASK_CHARS)
        agent.stopped = bool(meta.get("stoppedByUser"))
        return True

    def _adopt_new(self, agent: _Agent, now: float, events: list) -> None:
        """An agent whose files appeared while the watcher was running."""
        if agent.stopped:
            try:  # never shown; watched from here on in case it is resumed
                agent.offset = agent.jsonl_path.stat().st_size
            except OSError:
                pass
            return
        agent.alive = True  # its transcript is read from the start
        agent.last_growth = now
        events.append({"type": "agent_spawned", "agent": agent.public()})

    def _adopt_existing(self, agent: _Agent, now: float, events: list) -> None:
        """An agent whose files were already there when the watcher started."""
        try:
            st = agent.jsonl_path.stat()
        except OSError:
            # meta without a transcript: just launched, or never ran
            age = now - (agent.meta_mtime or 0)
            if not agent.stopped and age <= self.alive_window:
                agent.alive = True
                agent.last_growth = agent.meta_mtime or now
                events.append({"type": "agent_spawned", "agent": agent.public()})
            return
        agent.offset = st.st_size
        agent.last_growth = st.st_mtime
        if agent.stopped or now - st.st_mtime > self.alive_window:
            return  # long finished; watched only in case it is resumed
        start = max(0, st.st_size - TAIL_BYTES)
        records, agent.offset = read_new_records(agent.jsonl_path, start, skip_partial_first=start > 0)
        for record in records:
            self._note(agent, classify_line(record))
        if self._finished_reason(agent, now):
            return
        agent.alive = True
        events.append({"type": "agent_spawned", "agent": agent.public()})
        if agent.status:
            events.append(self._working(agent, agent.status))

    def _note(self, agent: _Agent, classified: tuple) -> bool:
        """Fold one classified record into the agent; True when it carries a new status."""
        kind, status, stop = classified
        if kind is None:
            return False
        agent.last_kind, agent.last_stop = kind, stop
        if kind == "tool" and status:
            agent.status = status
            return True
        return False

    @staticmethod
    def _working(agent: _Agent, status: str) -> dict:
        return {"type": "agent_working", "agentId": agent.public()["id"], "status": status}

    def _finished_reason(self, agent: _Agent, now: float) -> str:
        quiet = now - agent.last_growth
        if agent.last_kind == "text":
            if agent.last_stop in DONE_STOP_REASONS and quiet >= self.done_quiet:
                return "done"
            if quiet >= self.unsure_quiet:
                return "done"
        if quiet >= self.stale:
            return "no activity"
        return ""

    def _complete(self, agent: _Agent, result: str, events: list) -> None:
        agent.alive = False
        agent.status = ""
        events.append({"type": "agent_completed", "agentId": agent.public()["id"],
                       "result": result})

    def _resumes(self, agent: _Agent, kinds: list) -> bool:
        """New lines bring an agent back into the room when they show it working
        again. After a stop, a late tool result (a 'user' line) is not that —
        only the model speaking is."""
        if not any(kinds):
            return False
        if agent.stopped:
            return any(k in ASSISTANT_KINDS for k in kinds)
        return True

    def _advance(self, agent: _Agent, now: float, events: list) -> None:
        try:
            size = agent.jsonl_path.stat().st_size
        except OSError:
            size = 0
        if size < agent.offset:
            agent.offset = 0  # rewritten from scratch
        statuses = []
        if size > agent.offset:
            records, new_offset = read_new_records(agent.jsonl_path, agent.offset)
            if new_offset > agent.offset:
                agent.offset = new_offset
                classified = [classify_line(r) for r in records]
                if agent.alive:
                    agent.last_growth = now
                elif self._resumes(agent, [kind for kind, _, _ in classified]):
                    if agent.meta_path is not None:
                        self._load_meta(agent)
                    agent.stopped = False
                    agent.alive = True
                    agent.last_growth = now
                    events.append({"type": "agent_spawned", "agent": agent.public()})
                for c in classified:
                    if self._note(agent, c):
                        statuses.append(agent.status)
        if not agent.alive:
            return
        for status in statuses[-MAX_STATUS_PER_POLL:]:
            events.append(self._working(agent, status))
        if agent.meta_path is not None:
            try:
                meta_mtime = agent.meta_path.stat().st_mtime
            except OSError:
                meta_mtime = agent.meta_mtime
            if meta_mtime != agent.meta_mtime:
                self._load_meta(agent)
                if agent.stopped:
                    self._complete(agent, "stopped", events)
                    return
        reason = self._finished_reason(agent, now)
        if reason:
            self._complete(agent, reason, events)

    def _poll_hermes(self, now: float, events: list) -> None:
        """Read active Hermes Agent subagent rows from state.db (read-only)."""
        if not self.hermes_db or not self.hermes_db.is_file():
            return
        cutoff = now - self.alive_window
        try:
            con = _connect_db(f"file:{self.hermes_db.as_posix()}?mode=ro", uri=True, timeout=1)
        except sqlite3.Error as e:
            self.errors += 1
            self.last_error = f"{type(e).__name__} on hermes state.db"
            return
        try:
            rows = con.execute(
                "SELECT id, title, model_config, started_at, ended_at, end_reason, last_activity_at "
                "FROM sessions WHERE source = 'subagent' "
                "AND (ended_at IS NULL OR COALESCE(last_activity_at, started_at, 0) >= ?)",
                (cutoff,),
            ).fetchall()
            seen = set()
            for sid, title, model_cfg, started_at, ended_at, end_reason, last_act in rows:
                if not isinstance(sid, str) or not AGENT_ID_RE.match(sid):
                    continue
                key = f"hermes:{sid}"
                seen.add(key)
                activity = float(last_act or started_at or now)
                agent = self.agents.get(key)
                if agent is None:
                    agent = _Agent(sid, source="hermes")
                    role = DEFAULT_ROLE
                    if isinstance(model_cfg, str):
                        try:
                            cfg = json.loads(model_cfg)
                            if isinstance(cfg, dict) and isinstance(cfg.get("_role"), str):
                                role = _clip(cfg["_role"], NAME_CHARS) or DEFAULT_ROLE
                        except ValueError:
                            pass
                    agent.role = role
                    agent.task = _clip(title, TASK_CHARS)
                    agent.last_growth = activity
                    self.agents[key] = agent
                if ended_at is not None or now - activity > self.stale:
                    if agent.alive:
                        self._complete(agent, _text(end_reason) or "done", events)
                    continue
                if not agent.alive and now - activity <= self.alive_window:
                    agent.alive = True
                    agent.last_growth = activity
                    events.append({"type": "agent_spawned", "agent": agent.public()})
                if agent.alive:
                    agent.last_growth = max(agent.last_growth, activity)
                    mrows = con.execute(
                        "SELECT id, tool_calls FROM messages "
                        "WHERE session_id = ? AND id > ? AND tool_calls IS NOT NULL "
                        "ORDER BY id ASC",
                        (sid, agent.hermes_msg_id),
                    ).fetchall()
                    statuses = []
                    for mid, tc_raw in mrows:
                        agent.hermes_msg_id = max(agent.hermes_msg_id, int(mid))
                        try:
                            tcs = json.loads(tc_raw) if isinstance(tc_raw, str) else []
                        except ValueError:
                            tcs = []
                        for tc in (tcs if isinstance(tcs, list) else []):
                            if not isinstance(tc, dict):
                                continue
                            fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                            name = fn.get("name")
                            raw_args = fn.get("arguments")
                            if isinstance(raw_args, str):
                                try:
                                    raw_args = json.loads(raw_args)
                                except ValueError:
                                    raw_args = {}
                            status = describe_tool_use(name, raw_args if isinstance(raw_args, dict) else {})
                            if status:
                                agent.status = status
                                statuses.append(status)
                    for status in statuses[-MAX_STATUS_PER_POLL:]:
                        events.append(self._working(agent, status))
            for key in [k for k, a in self.agents.items() if a.source == "hermes" and k not in seen]:
                agent = self.agents.pop(key)
                if agent.alive:
                    self._complete(agent, "gone", events)
        except sqlite3.Error:
            self.errors += 1
            self.last_error = "sqlite3.Error on hermes state.db"
        finally:
            con.close()


def default_hermes_db():
    """Path to Hermes Agent's state.db if present on disk, else None."""
    try:
        try:
            from ..hermes_bridge.hermes_home import hermes_home
        except ImportError:
            skills = str(Path(__file__).resolve().parents[1])
            if skills not in sys.path:
                sys.path.insert(0, skills)
            from hermes_bridge.hermes_home import hermes_home
        db = hermes_home() / "state.db"
    except Exception:
        db = Path.home() / ".hermes" / "state.db"
    return db if db.is_file() else None


def default_watch_dirs(scan_all: bool = False, extra_dirs: list = None) -> list:
    """Transcript folders to watch: Claude Code project folders (the brain's own and
    registered projects', or every folder under ~/.claude/projects with scan_all),
    Antigravity brain directories (~/.gemini/antigravity{,-cli,-ide}/brain), plus extra_dirs."""
    try:
        from ..conversation import conversation_ingest as ingest
    except ImportError:
        skills = str(Path(__file__).resolve().parents[1])
        if skills not in sys.path:
            sys.path.insert(0, skills)
        from conversation import conversation_ingest as ingest
    return ingest._discover_source_dirs(scan_all=scan_all, extra_dirs=extra_dirs)
