"""
Tool: Conversation History Ingester
Purpose: Parse Claude Code JSONL transcripts and ingest verbatim user/assistant text — plus
         compact tool_use / tool_result rows (kind column, SIMP-D2-073) and prompts the user
         typed mid-turn (queued_command attachments, SIMP-D2-148) — into conversation_history.db

Source directories are discovered dynamically from projects.yaml. On POSIX each registered
project path is converted to Claude's slug format (~/.claude/projects/-home-simplex-projects-<name>/),
falling back to discovery when that folder does not exist (SIMP-D2-148);
on Windows the directories are discovered by matching the first 'cwd' field inside the transcripts
(the Windows slug encoding is undocumented; see SETUP-WINDOWS.md). A directory whose transcripts
carry no findable cwd is reported in the --log line and on stderr (SIMP-L3-016).
simplex_mind itself is always included. Falls back to empty list if projects.yaml is missing.
ingest_health() is the read-only freshness measure doctor.py and session_digest.py share (SIMP-D2-147).
Subagent transcripts (<session>/subagents/agent-<id>.jsonl) give token usage only, filed under the
parent session with the agent's id, type and ticket; their messages are not stored (SIMP-D1-079).

Usage:
    python3 conversation_ingest.py              # ingest new/changed files
    python3 conversation_ingest.py --force      # re-ingest everything
    python3 conversation_ingest.py --dry-run    # preview without writing
    python3 conversation_ingest.py --stats      # show ingestion stats
    python3 conversation_ingest.py --scan-all   # scan all ~/.claude/projects/*/
    python3 conversation_ingest.py --source-dirs /path/one /path/two

Dependencies:
    - conversation_db.py (local)
    - json, glob, os, yaml (stdlib + PyYAML)
"""

import hashlib
import json
import glob
import os
import re
import sys
import time
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))
from conversation_db import get_connection, upsert_session, insert_message, insert_usage, get_ingest_state, set_ingest_state, get_stats, build_session_header, is_harness_row, TICKET_RE  # noqa: E501

# Root of the simplex_mind repo (four levels up from this file)
try:
    from .._common import REPO_ROOT as _REPO_ROOT, claude_project_folder, connect_db
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, claude_project_folder, connect_db


_IS_WINDOWS = os.name == 'nt'

# Tool rows (SIMP-D2-073): tool calls and results were dropped entirely before
# this — 1,275 assistant rows in 30 days mentioned 5 brain scripts while hundreds
# ran. Stored compactly, capped, under the transcript's own role labels.
TOOL_USE_CHARS = 1000
TOOL_RESULT_CHARS = 500
# tool_use input keys worth keeping, in display order (everything else dropped).
# Short identifying keys come before long bodies so they survive the row cap.
# SIMP-D2-148: 'path' (Grep/Glob), 'recipient'/'summary'/'message' (SendMessage
# kept only 'to' — 136 calls in 14 days lost their instruction text) and 'plan'
# (plans arrive as an ExitPlanMode call). A value already shown under an earlier
# key is not repeated (SendMessage sends 'recipient' as a copy of 'to').
TOOL_INPUT_KEYS = ('command', 'file_path', 'notebook_path', 'pattern', 'path', 'query', 'url',
                   'prompt', 'description', 'skill', 'subagent_type', 'to', 'recipient',
                   'summary', 'message', 'plan')


def _path_to_claude_slug(project_path: Path):
    """Convert an absolute POSIX project path to Claude's JSONL directory.

    Example: /home/user/projects/my.project
          -> ~/.claude/projects/-home-user-projects-my-project

    The naming rule is _common.claude_project_folder (every non-alphanumeric
    character becomes '-'; before SIMP-D2-148 only '/' and '_' were replaced, so
    a path with a dot or a space computed a folder that does not exist). None
    when the rule cannot name the folder (path past 200 characters).

    POSIX only; Windows resolution goes through _transcript_dirs_for(),
    which discovers directories instead of computing a slug.
    """
    folder = claude_project_folder(project_path.expanduser().resolve())
    return Path.home() / ".claude" / "projects" / folder if folder else None


def _norm_path_key(p) -> str:
    """Normalize a path for cross-platform equality: forward slashes, casefolded."""
    s = str(Path(p).expanduser().resolve()).replace("\\", "/").rstrip("/")
    return s.casefold()


_DIR_CWD_CACHE: dict = None
# Transcript dirs holding *.jsonl files in which no 'cwd' was found — reported,
# never dropped silently (SIMP-L3-016).
_UNRESOLVED_DIRS: list = []

# Claude Code opens transcripts with cwd-less header lines (last-prompt, mode,
# permission-mode, atis-latch, attachment...) and the count keeps growing; a
# fixed 5-line window dropped whole folders on Windows (SIMP-L3-016; found
# independently on a second machine as SIMP-D2-146).
CWD_SCAN_LINES = 200
CWD_FILES_WANTED = 3


def _first_cwd(path: Path):
    """The first 'cwd' value within CWD_SCAN_LINES lines of a transcript, or None."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for _ in range(CWD_SCAN_LINES):
                line = fh.readline()
                if not line:
                    return None
                if '"cwd"' not in line:  # skip json.loads on large attachment lines
                    continue
                try:
                    cwd = json.loads(line).get("cwd")
                except (json.JSONDecodeError, AttributeError):
                    continue
                if cwd:
                    return cwd
    except OSError:
        pass
    return None


def _transcript_dir_cwds() -> dict:
    """Map each ~/.claude/projects/<dir> to the normalized 'cwd' values found
    in its most recent JSONL transcripts. Cached per run; dirs with transcripts
    but no findable cwd go to _UNRESOLVED_DIRS."""
    global _DIR_CWD_CACHE
    if _DIR_CWD_CACHE is not None:
        return _DIR_CWD_CACHE
    result = {}
    _UNRESOLVED_DIRS.clear()
    base = Path.home() / ".claude" / "projects"
    if base.is_dir():
        for d in sorted(base.iterdir()):
            if not d.is_dir():
                continue
            cwds = set()
            try:
                jsonls = sorted(d.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
            except OSError:
                continue
            found = 0
            for f in jsonls:  # newest first, until enough files yield a cwd
                cwd = _first_cwd(f)
                if cwd:
                    cwds.add(_norm_path_key(cwd))
                    found += 1
                    if found >= CWD_FILES_WANTED:
                        break
            if cwds:
                result[d] = cwds
            elif jsonls:
                _UNRESOLVED_DIRS.append(d)
    _DIR_CWD_CACHE = result
    return result


def _transcript_dirs_for(project_path: Path) -> list:
    """Return the Claude transcript directories for a project path.

    POSIX: the deterministic slug (fast, verified format) when that folder
    exists; otherwise discovery, as on Windows (SIMP-D2-148) — a computed name
    that is not on disk must not be the only answer, or a naming-rule drift
    silently ingests nothing.
    Windows: Claude Code's folder-name encoding for drive letters/backslashes
    is undocumented, so guessing a slug could silently ingest nothing. Instead,
    discover: read the 'cwd' field from each candidate directory's transcripts
    and match it against the project path (exact or subdirectory). A project
    with no matches simply has no recorded sessions yet.
    """
    if not _IS_WINDOWS:
        computed = _path_to_claude_slug(project_path)
        if computed is not None and computed.is_dir():
            return [computed]
    target = _norm_path_key(project_path)
    return [
        d for d, cwds in _transcript_dir_cwds().items()
        if any(c == target or c.startswith(target + "/") for c in cwds)
    ]


BRAIN_DIR_UNRESOLVED = (
    "no transcript directory resolves for the simplex_mind repo ({root}) although "
    "~/.claude/projects has folders — likely cause: folder discovery (the folder-name rule or "
    "the cwd probe no longer matches what Claude Code writes); sessions launched here are NOT "
    "being ingested")


def brain_dir_unresolved() -> bool:
    """True when simplex_mind's own transcript directory resolves to nothing while
    ~/.claude/projects holds folders (SIMP-D2-147). On 2026-10-05 exactly this ran
    for 13 hours: hook and scheduled task found 0 files and exited 0. A machine
    that never launched Claude Code here reads the same way — the wording says
    'likely'."""
    if _transcript_dirs_for(_REPO_ROOT):
        return False
    base = Path.home() / ".claude" / "projects"
    try:
        return base.is_dir() and any(d.is_dir() for d in base.iterdir())
    except OSError:
        return False


def _load_source_dirs_from_config() -> list[Path]:
    """Read projects.yaml and return Claude JSONL directories for all registered projects.

    Always includes simplex_mind itself. Falls back to empty list if projects.yaml is missing.
    """
    dirs = []

    # Always include simplex_mind
    dirs.extend(_transcript_dirs_for(_REPO_ROOT))
    if not dirs and brain_dir_unresolved():
        import logging
        logging.getLogger(__name__).warning(BRAIN_DIR_UNRESOLVED.format(root=_REPO_ROOT))

    config_path = _REPO_ROOT / "projects.yaml"
    if config_path.is_file():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}
            projects = config.get("projects", {})
            for name, info in projects.items():
                raw_path = info.get("path", "")
                if not raw_path:
                    continue
                project_path = Path(raw_path).expanduser().resolve()
                for slug_dir in _transcript_dirs_for(project_path):
                    if slug_dir not in dirs:
                        dirs.append(slug_dir)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                "projects.yaml unreadable (%s) — ingesting simplex_mind transcripts ONLY; "
                "other projects' conversations are NOT being captured", e)

    for agy_dir in _antigravity_brain_dirs():
        if _is_antigravity_brain_dir(agy_dir) and agy_dir not in dirs:
            dirs.append(agy_dir)

    return dirs


_DEFAULT_SOURCE_DIRS: list = None


def _default_source_dirs() -> list:
    """Lazy accessor: resolving source dirs touches the filesystem (and on
    Windows scans transcripts), so it must not run at import time."""
    global _DEFAULT_SOURCE_DIRS
    if _DEFAULT_SOURCE_DIRS is None:
        _DEFAULT_SOURCE_DIRS = _load_source_dirs_from_config()
    return _DEFAULT_SOURCE_DIRS


def _discover_source_dirs(scan_all: bool = False, extra_dirs: list = None) -> list:
    """Build the list of JSONL source directories to scan."""
    dirs = []

    if scan_all:
        # Scan all ~/.claude/projects/*/ plus Antigravity CLI brain dir
        base = Path.home() / ".claude" / "projects"
        if base.is_dir():
            for d in sorted(base.iterdir()):
                if d.is_dir() and any(d.glob("*.jsonl")):
                    dirs.append(d)
        for agy_dir in _antigravity_brain_dirs():
            if _is_antigravity_brain_dir(agy_dir) and agy_dir not in dirs:
                dirs.append(agy_dir)
    else:
        dirs = [d for d in _default_source_dirs() if d.is_dir()]

    if extra_dirs:
        for d in extra_dirs:
            p = Path(d).expanduser().resolve()
            if p.is_dir() and p not in dirs:
                dirs.append(p)

    return dirs


def _clip(text: str, limit: int) -> str:
    text = text or ''
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _result_text(content) -> str:
    """tool_result content is a string or a list of text blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(b.get('text', '') for b in content
                         if isinstance(b, dict) and b.get('type') == 'text')
    return ''


def extract_tool_rows(content, tool_names: dict) -> list:
    """Compact rows for tool_use / tool_result blocks (SIMP-D2-073).

    Returns [(kind, block_id, text)]. `tool_names` maps tool_use id -> tool
    name across the parse so a result can be labelled with its tool; results
    whose call was parsed in an earlier incremental chunk render as 'unknown'.
    """
    rows = []
    if not isinstance(content, list):
        return rows
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get('type')
        if btype == 'tool_use':
            name = str(block.get('name') or 'unknown')
            bid = str(block.get('id') or '')
            tool_names[bid] = name
            inp = block.get('input') or {}
            parts = []
            if isinstance(inp, dict):
                shown = set()
                for key in TOOL_INPUT_KEYS:
                    val = inp.get(key)
                    if val and str(val) not in shown:
                        shown.add(str(val))
                        parts.append(f"{key}: {_clip(str(val), TOOL_USE_CHARS)}")
            body = ' | '.join(parts) if parts else _clip(json.dumps(inp, default=str), TOOL_USE_CHARS)
            rows.append(('tool_use', bid, _clip(f"[tool_use: {name}] {body}", TOOL_USE_CHARS)))
        elif btype == 'tool_result':
            bid = str(block.get('tool_use_id') or '')
            name = tool_names.get(bid, 'unknown')
            label = f"[tool_result ERROR: {name}]" if block.get('is_error') else f"[tool_result: {name}]"
            body = _result_text(block.get('content')).strip()
            rows.append(('tool_result', bid, _clip(f"{label} {body}", TOOL_RESULT_CHARS)))
    return rows


def extract_text(content) -> str:
    """Extract verbatim text from message content (string or list of blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get('type') == 'text':
                text = block.get('text', '')
                if text:
                    parts.append(text)
        return '\n'.join(parts)
    return ''


def _queued_human_prompt(obj: dict):
    """Text of a prompt the user typed while the agent was working, or None.

    Claude Code absorbs such a prompt into the running turn and writes it as an
    `attachment` record, not a `user` one (SIMP-D2-148; shape read from a real
    2.1.263 transcript — the one instance on disk, 'no we're not merging to
    master', had never been stored):
        {"type": "attachment", "uuid": …, "parentUuid": …, "timestamp": …,
         "attachment": {"type": "queued_command", "commandMode": "prompt",
                        "origin": {"kind": "human"}, "prompt": "<the text>"}}
    Task notifications absorbed mid-turn use the same attachment type with
    commandMode 'task-notification' and no human origin; they are not prompts.
    """
    att = obj.get('attachment')
    if not isinstance(att, dict) or att.get('type') != 'queued_command':
        return None
    origin = att.get('origin')
    if att.get('commandMode') != 'prompt' or not isinstance(origin, dict) or origin.get('kind') != 'human':
        return None
    text = extract_text(att.get('prompt'))
    return text if text and text.strip() else None


def _complete_chunk(filepath: str, start_offset: int = 0, max_bytes: int = None) -> tuple:
    """(text, end_offset) of the complete lines past `start_offset`; (None,
    start_offset) when no line has been finished there yet."""
    with open(filepath, 'rb') as f:
        f.seek(start_offset)
        data = f.read() if max_bytes is None else f.read(max_bytes)
    last_nl = data.rfind(b'\n')
    if last_nl == -1:
        return None, start_offset
    consumed = last_nl + 1
    return data[:consumed].decode('utf-8', errors='replace'), start_offset + consumed


def _records(chunk: str) -> list:
    """The lines of a chunk from _complete_chunk, cut at the newline only.
    str.splitlines() also cuts at U+2028 and U+2029, which Claude Code writes
    unescaped inside a record's text; the record then failed to parse and was
    dropped whole (19 records in 9 transcripts, measured 2026-10-13, SIMP-D1-079)."""
    return chunk[:-1].split('\n')


def _text_or_none(value):
    return value if isinstance(value, str) and value else None


def _count(value) -> int:
    """A token count as stored: the number itself, 0 for anything else."""
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _usage_row(obj: dict):
    """The token-usage row of an assistant record, or None when it carries none.
    message_id is the API response the record belongs to: a response is written
    as several records, and insert_usage counts one of them (SIMP-D1-079).
    The format is undocumented, so every field is held to its type here: a
    wrong-typed one is stored as absent (0 for a count), never passed to SQLite,
    and a record without a uuid or a timestamp gives no row (it could be neither
    told apart nor dated)."""
    message = obj.get('message')
    if obj.get('type') != 'assistant' or not isinstance(message, dict):
        return None
    usage = message.get('usage')
    if not isinstance(usage, dict):
        return None
    uuid, timestamp = _text_or_none(obj.get('uuid')), _text_or_none(obj.get('timestamp'))
    if not uuid or not timestamp:
        return None
    return {
        'uuid': uuid,
        'timestamp': timestamp,
        'model': _text_or_none(message.get('model')),
        'message_id': _text_or_none(message.get('id')),
        'input_tokens': _count(usage.get('input_tokens')),
        'output_tokens': _count(usage.get('output_tokens')),
        'cache_creation_tokens': _count(usage.get('cache_creation_input_tokens')),
        'cache_read_tokens': _count(usage.get('cache_read_input_tokens')),
    }


_AGY_RECORD_TYPES = frozenset(('USER_INPUT', 'PLANNER_RESPONSE', 'GENERIC', 'SYSTEM_MESSAGE'))
_AGY_USER_REQ_RE = re.compile(r'<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>', re.DOTALL)
_AGY_SENDER_RE = re.compile(r'\bsender=([0-9a-fA-F-]{8,})\b')
_AGY_TITLE_RE = re.compile(r'title:\s*"((?:\\.|[^"\\])*)"')
_AGY_TIMESTAMP_PREFIX_RE = re.compile(r'^(?:Created At: [^\n]*\n)?(?:Completed At: [^\n]*\n)?')
_AGY_ARG_MAP = {
    'CommandLine': 'command',
    'Path': 'file_path',
    'Prompt': 'prompt',
    'Query': 'query',
    'Pattern': 'pattern',
    'Description': 'description',
    'toolSummary': 'description',
    'Message': 'message',
    'Recipient': 'recipient',
    'TypeName': 'subagent_type',
    'Role': 'summary',
    'Url': 'url',
}


_ANTIGRAVITY_PRODUCT_DIRS = ("antigravity-cli", "antigravity", "antigravity-ide")


def _antigravity_brain_dir() -> Path:
    """Antigravity CLI per-conversation brain root (~/.gemini/antigravity-cli/brain)."""
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


def _antigravity_brain_dirs() -> list:
    """All Antigravity per-conversation brain roots (~/.gemini/antigravity{,-cli,-ide}/brain),
    deduplicated by resolved path (SIMP-D4-016)."""
    base = Path.home() / ".gemini"
    dirs, seen = [], set()
    for product in _ANTIGRAVITY_PRODUCT_DIRS:
        cand = base / product / "brain"
        try:
            key = str(cand.resolve())
        except OSError:
            key = str(cand)
        if key not in seen:
            seen.add(key)
            dirs.append(cand)
    return dirs


def _antigravity_annotations_dir() -> Path:
    """Antigravity CLI conversation title annotations (~/.gemini/antigravity-cli/annotations)."""
    return Path.home() / ".gemini" / "antigravity-cli" / "annotations"


def _antigravity_annotations_dirs(filepath: str = None) -> list:
    """Candidate Antigravity annotations directories, preferring the product root of `filepath`."""
    candidates = []
    if filepath:
        p = Path(filepath)
        if (p.parent.name == "logs" and p.parent.parent.name == ".system_generated"
                and len(p.parents) >= 5 and p.parents[3].name == "brain"):
            candidates.append(p.parents[4] / "annotations")
    base = Path.home() / ".gemini"
    for product in _ANTIGRAVITY_PRODUCT_DIRS:
        candidates.append(base / product / "annotations")
    dirs, seen = [], set()
    for cand in candidates:
        try:
            key = str(cand.resolve())
        except OSError:
            key = str(cand)
        if key not in seen:
            seen.add(key)
            dirs.append(cand)
    return dirs


def _antigravity_pick_transcript(conv_dir: Path):
    """Prefer transcript_full.jsonl (untruncated assistant text) over transcript.jsonl."""
    logs = conv_dir / ".system_generated" / "logs"
    for name in ("transcript_full.jsonl", "transcript.jsonl"):
        cand = logs / name
        if cand.is_file():
            return cand
    return None


def _is_antigravity_brain_dir(path: Path) -> bool:
    """True when `path` holds Antigravity <conversation-id>/.system_generated/logs/transcript*.jsonl."""
    if not path.is_dir():
        return False
    try:
        for child in path.iterdir():
            if child.is_dir() and _antigravity_pick_transcript(child) is not None:
                return True
    except OSError:
        return False
    return False


def _antigravity_session_id(filepath: str) -> str:
    """Conversation UUID from <brain>/<uuid>/.system_generated/logs/transcript*.jsonl, else stem."""
    p = Path(filepath)
    if p.parent.name == "logs" and p.parent.parent.name == ".system_generated":
        return p.parent.parent.parent.name
    return p.stem


def _antigravity_title(session_id: str, annotations_dir: Path = None, filepath: str = None):
    """Read title:"..." from Antigravity's annotations/<id>.pbtxt, or None."""
    search_dirs = [annotations_dir] if annotations_dir is not None else _antigravity_annotations_dirs(filepath)
    for d in search_dirs:
        ann = d / f"{session_id}.pbtxt"
        try:
            raw = ann.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = _AGY_TITLE_RE.search(raw)
        if not m:
            continue
        try:
            title = json.loads(f'"{m.group(1)}"').strip()
        except json.JSONDecodeError:
            title = m.group(1).strip()
        if title:
            return title
    return None


def _is_antigravity_record(obj) -> bool:
    return isinstance(obj, dict) and 'step_index' in obj and obj.get('type') in _AGY_RECORD_TYPES


def _antigravity_subagent_header(filepath: str):
    """(parent_session_id, content) when leading non-SDK SYSTEM_MESSAGE records hold an
    Antigravity subagent sender, else None. Skips leading SYSTEM_SDK hook injections
    (SessionStart / PreInvocation) that precede the dispatch message in Antigravity 2.0."""
    try:
        seen = 0
        with open(filepath, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                if not (_is_antigravity_record(obj) and obj.get('type') == 'SYSTEM_MESSAGE'):
                    return None
                seen += 1
                if obj.get('source') != 'SYSTEM_SDK':
                    content = obj.get('content') or ''
                    m = _AGY_SENDER_RE.search(content)
                    if m:
                        return (m.group(1), content)
                if seen >= 10:
                    return None
    except (OSError, ValueError):
        return None
    return None


def _antigravity_transcript_files(brain_dir: Path = None) -> tuple:
    """(main_paths, subagent_paths) under an Antigravity brain directory."""
    root = brain_dir or _antigravity_brain_dir()
    main_files, sub_files = [], []
    if not root.is_dir():
        return main_files, sub_files
    try:
        children = sorted(root.iterdir())
    except OSError:
        return main_files, sub_files
    for child in children:
        if not child.is_dir():
            continue
        t = _antigravity_pick_transcript(child)
        if t is None:
            continue
        if _antigravity_subagent_header(str(t)) is not None:
            sub_files.append(t)
        else:
            main_files.append(t)
    return main_files, sub_files


def _unwrap_agy_arg(val) -> str:
    """Antigravity tool_calls args store string values as JSON string literals."""
    if isinstance(val, str):
        s = val.strip()
        if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
            try:
                decoded = json.loads(s)
                if isinstance(decoded, str):
                    return decoded
            except json.JSONDecodeError:
                pass
        return val
    return str(val)


def _extract_antigravity_user_text(content: str) -> str:
    text = content or ''
    m = _AGY_USER_REQ_RE.search(text)
    return m.group(1).strip() if m else text.strip()


def _antigravity_usage_row(obj: dict, session_id: str, step_tag: str):
    """Token-usage row from an Antigravity PLANNER_RESPONSE record, or None."""
    if obj.get('type') != 'PLANNER_RESPONSE':
        return None
    ts = _text_or_none(obj.get('created_at'))
    if not ts:
        return None
    model = _text_or_none(obj.get('model'))
    inp = _count(obj.get('input_tokens'))
    out = _count(obj.get('output_tokens'))
    cache_read = _count(obj.get('cache_read_tokens'))
    if not model and not (inp or out or cache_read):
        return None
    uid = f"{session_id}#{step_tag}"
    return {
        'uuid': uid,
        'timestamp': ts,
        'model': model,
        'message_id': uid,
        'input_tokens': inp,
        'output_tokens': out,
        'cache_creation_tokens': 0,
        'cache_read_tokens': cache_read,
    }


def _extract_antigravity_tool_use_row(tc: dict) -> str:
    name = str(tc.get('name') or 'unknown')
    raw_args = tc.get('args') or {}
    norm = {}
    if isinstance(raw_args, dict):
        for k, v in raw_args.items():
            mapped = _AGY_ARG_MAP.get(k, k)
            if mapped not in norm:
                norm[mapped] = _unwrap_agy_arg(v)
    parts = []
    shown = set()
    for key in TOOL_INPUT_KEYS:
        val = norm.get(key)
        if val and str(val) not in shown:
            shown.add(str(val))
            parts.append(f"{key}: {_clip(str(val), TOOL_USE_CHARS)}")
    body = ' | '.join(parts) if parts else _clip(json.dumps(norm, default=str), TOOL_USE_CHARS)
    return _clip(f"[tool_use: {name}] {body}", TOOL_USE_CHARS)


def _parse_antigravity_chunk(filepath: str, chunk: str) -> tuple:
    """Parse an Antigravity CLI transcript chunk into the same sessions dict as parse_jsonl_file."""
    session_id = _antigravity_session_id(filepath)
    p = Path(filepath)
    is_brain_layout = p.parent.name == "logs" and p.parent.parent.name == ".system_generated"
    source_file = f"antigravity/{session_id}/{p.name}" if is_brain_layout else p.name
    sdata = {
        'slug': _antigravity_title(session_id, filepath=filepath),
        'source_file': source_file,
        'git_branch': None,
        'messages': [],
        'usage': [],
    }
    pending_tools: list = []
    lines_read = 0
    for line in _records(chunk):
        lines_read += 1
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not _is_antigravity_record(obj):
            continue
        rec_type = obj.get('type')
        step_idx = obj.get('step_index')
        step_tag = f"step-{step_idx}" if isinstance(step_idx, int) else f"line-{lines_read}"
        uid = f"{session_id}#{step_tag}"
        ts = _text_or_none(obj.get('created_at')) or ''

        if rec_type == 'USER_INPUT':
            text = _extract_antigravity_user_text(obj.get('content', ''))
            if text:
                sdata['messages'].append({
                    'uuid': uid,
                    'parent_uuid': None,
                    'role': 'user',
                    'content': text,
                    'timestamp': ts,
                    'git_branch': None,
                    'kind': 'text',
                })
        elif rec_type == 'PLANNER_RESPONSE':
            urow = _antigravity_usage_row(obj, session_id, step_tag)
            if urow is not None:
                sdata['usage'].append(urow)
            text = obj.get('content')
            if isinstance(text, str) and text.strip():
                sdata['messages'].append({
                    'uuid': uid,
                    'parent_uuid': None,
                    'role': 'assistant',
                    'content': text,
                    'timestamp': ts,
                    'git_branch': None,
                    'kind': 'text',
                })
            tcs = obj.get('tool_calls')
            if isinstance(tcs, list):
                for i, tc in enumerate(tcs):
                    if not isinstance(tc, dict):
                        continue
                    pending_tools.append(str(tc.get('name') or 'unknown'))
                    sdata['messages'].append({
                        'uuid': f"{uid}#tc-{i}",
                        'parent_uuid': uid,
                        'role': 'assistant',
                        'content': _extract_antigravity_tool_use_row(tc),
                        'timestamp': ts,
                        'git_branch': None,
                        'kind': 'tool_use',
                    })
        elif rec_type == 'GENERIC':
            name = pending_tools.pop(0) if pending_tools else 'unknown'
            exit_code = obj.get('exit_code')
            is_err = isinstance(exit_code, int) and exit_code != 0
            label = f"[tool_result ERROR: {name}]" if is_err else f"[tool_result: {name}]"
            body = _AGY_TIMESTAMP_PREFIX_RE.sub('', str(obj.get('content') or '')).strip()
            sdata['messages'].append({
                'uuid': uid,
                'parent_uuid': None,
                'role': 'user',
                'content': _clip(f"{label} {body}", TOOL_RESULT_CHARS),
                'timestamp': ts,
                'git_branch': None,
                'kind': 'tool_result',
            })
        # SYSTEM_MESSAGE is skipped (harness/task notifications, not user prompts)

    sessions = {session_id: sdata} if (sdata['messages'] or sdata['usage']) else {}
    return sessions, lines_read


def parse_jsonl_file(filepath: str, start_offset: int = 0, max_bytes: int = None) -> tuple:
    """Parse a JSONL file (optionally from a byte offset) and group messages by session.

    Only complete lines (ending in a newline) are consumed, so a partially
    written tail is left for the next run instead of being lost. `max_bytes`
    bounds the read for callers that only need the first records after the
    offset (ingest_health); ingestion itself always reads to the end.

    Returns:
        (sessions_dict, lines_read, end_offset) where sessions_dict is
        {
            session_id: {
                'slug': str or None,
                'source_file': str,
                'git_branch': str or None,
                'messages': [{uuid, parent_uuid, role, content, timestamp, git_branch}, ...]
            }
        }
        and end_offset is the byte position after the last consumed line.
    """
    sessions = defaultdict(lambda: {
        'slug': None,
        'source_file': os.path.basename(filepath),
        'git_branch': None,
        'messages': [],
        'usage': []
    })

    tool_names: dict = {}  # tool_use id -> name, for labelling results (SIMP-D2-073)
    chunk, end_offset = _complete_chunk(filepath, start_offset, max_bytes)
    if chunk is None:
        # No complete line beyond the offset yet
        return dict(sessions), 0, start_offset

    # Auto-detect Antigravity CLI transcript format from the first valid JSON record
    for probe in _records(chunk):
        probe = probe.strip()
        if not probe:
            continue
        try:
            first_obj = json.loads(probe)
        except json.JSONDecodeError:
            continue
        if _is_antigravity_record(first_obj):
            agy_sessions, agy_lines = _parse_antigravity_chunk(filepath, chunk)
            return agy_sessions, agy_lines, end_offset
        break

    lines_read = 0
    for line in _records(chunk):
        lines_read += 1
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue

        msg_type = obj.get('type')
        queued = _queued_human_prompt(obj) if msg_type == 'attachment' else None
        if msg_type not in ('user', 'assistant') and queued is None:
            continue

        # Skip sidechain messages
        # Measured 2026-10-06: 0 sidechain records in top-level files — subagent records live in
        # <session>/subagents/*.jsonl; ingest_subagent_file takes their token usage (SIMP-D1-079).
        if obj.get('isSidechain'):
            continue

        session_id = obj.get('sessionId')
        if not session_id:
            continue

        uuid = obj.get('uuid')
        if not uuid:
            continue

        # Extract slug if present (appears on some messages)
        slug = obj.get('slug')
        if slug:
            sessions[session_id]['slug'] = slug

        # Track git branch
        git_branch = obj.get('gitBranch')
        if git_branch and not sessions[session_id]['git_branch']:
            sessions[session_id]['git_branch'] = git_branch

        if queued is not None:
            # A prompt typed while the agent was working (SIMP-D2-148): stored as
            # the user text row it is, under the record's own uuid/timestamp/parent.
            sessions[session_id]['messages'].append({
                'uuid': uuid,
                'parent_uuid': obj.get('parentUuid'),
                'role': 'user',
                'content': queued,
                'timestamp': obj.get('timestamp', ''),
                'git_branch': git_branch,
                'kind': 'text',
            })
            continue

        # Extract text content
        message = obj.get('message', {})
        content_raw = message.get('content', '') if isinstance(message, dict) else ''

        # Token usage (SIMP-040) — captured BEFORE the no-text skip below:
        # tool-call-only assistant responses have no extractable text but still
        # carry usage, and they are the majority in agentic sessions.
        urow = _usage_row(obj)
        if urow is not None:
            sessions[session_id]['usage'].append(urow)

        # Also check for planContent on user messages (plan mode)
        # Measured 2026-10-06: 0 planContent fields in 89 transcripts — plans arrive as an ExitPlanMode tool call.
        if not content_raw and msg_type == 'user':
            content_raw = obj.get('planContent', '')

        text = extract_text(content_raw)
        tool_rows = extract_tool_rows(content_raw, tool_names)
        if not (text and text.strip()) and not tool_rows:
            continue

        timestamp = obj.get('timestamp', '')
        parent_uuid = obj.get('parentUuid')

        if text and text.strip():
            sessions[session_id]['messages'].append({
                'uuid': uuid,
                'parent_uuid': parent_uuid,
                'role': msg_type,
                'content': text,
                'timestamp': timestamp,
                'git_branch': git_branch,
                'kind': 'text',
            })
        for kind, bid, row_text in tool_rows:
            sessions[session_id]['messages'].append({
                'uuid': f"{uuid}#{bid}" if bid else f"{uuid}#{kind}-{len(sessions[session_id]['messages'])}",
                'parent_uuid': uuid,
                'role': msg_type,
                'content': row_text,
                'timestamp': timestamp,
                'git_branch': git_branch,
                'kind': kind,
            })

    return dict(sessions), lines_read, end_offset


TAIL_HASH_BYTES = 256


def _dir_key(filepath: str) -> str:
    """Stable short key for the transcript's directory (SIMP-D2-041): transcript
    basenames are session UUIDs, but two registered projects can hold the same
    UUID file and a basename-only key would make them share resume state."""
    return hashlib.sha1(_norm_path_key(os.path.dirname(filepath)).encode('utf-8')).hexdigest()[:12]


def _tail_hash(filepath: str, offset: int):
    """sha1 of the last TAIL_HASH_BYTES bytes before `offset` — the fingerprint
    a resume must match, else the file was rewritten in place and only a full
    reparse is safe. None when there is nothing before the offset."""
    n = min(TAIL_HASH_BYTES, offset)
    if n <= 0:
        return None
    with open(filepath, 'rb') as f:
        f.seek(offset - n)
        return hashlib.sha1(f.read(n)).hexdigest()


def _resume_point(conn, filepath: str, force: bool) -> tuple:
    """(unchanged, start_offset, prev_lines, file_size, file_mtime) for one
    transcript: `unchanged` when ingest_state records it at its current size and
    mtime; otherwise the stored byte offset when the file only grew (the common
    Stop-hook case), or 0 for a full reparse."""
    stat = os.stat(filepath)
    file_size = stat.st_size
    file_mtime = stat.st_mtime
    start_offset = 0
    prev_lines = 0
    if not force:
        state = get_ingest_state(conn, os.path.basename(filepath), _dir_key(filepath))
        if state:
            if state['file_size'] == file_size and abs(state['file_mtime'] - file_mtime) < 0.01:
                return True, 0, 0, file_size, file_mtime
            prev_offset = state['byte_offset'] if 'byte_offset' in state.keys() else 0
            stored_hash = state['tail_hash'] if 'tail_hash' in state.keys() else None
            if prev_offset and 0 < prev_offset <= file_size and file_size >= (state['file_size'] or 0) \
                    and (stored_hash is None or stored_hash == _tail_hash(filepath, prev_offset)):
                start_offset = prev_offset
                prev_lines = state['lines_processed'] or 0
            # else: file shrank/rewritten (tail fingerprint mismatch) or no
            # offset — full reparse (INSERT OR IGNORE dedups stored messages)
    return False, start_offset, prev_lines, file_size, file_mtime


def ingest_file(conn, filepath: str, force: bool = False, dry_run: bool = False) -> dict:
    """Ingest a single JSONL file.

    Returns:
        {'skipped': bool, 'sessions': int, 'messages_new': int, 'messages_total': int, 'lines': int}
    """
    fname = os.path.basename(filepath)
    source_dir = _dir_key(filepath)
    unchanged, start_offset, prev_lines, file_size, file_mtime = _resume_point(conn, filepath, force)
    if unchanged:
        return {'skipped': True, 'sessions': 0, 'messages_new': 0, 'messages_total': 0, 'usage_new': 0, 'lines': 0}

    # Parse the file (from offset if incremental)
    sessions_data, lines_read, end_offset = parse_jsonl_file(filepath, start_offset=start_offset)

    if dry_run:
        total_msgs = sum(len(s['messages']) for s in sessions_data.values())
        return {'skipped': False, 'sessions': len(sessions_data), 'messages_new': total_msgs,
                'messages_total': total_msgs,
                'usage_new': sum(len(s['usage']) for s in sessions_data.values()),
                'lines': lines_read}

    messages_new = 0
    messages_total = 0
    usage_new = 0

    for session_id, sdata in sessions_data.items():
        # Usage rows go in before the no-messages skip: a chunk can be all
        # tool-call responses (no text) yet still carry token usage (SIMP-040).
        for urow in sdata['usage']:
            if insert_usage(
                conn,
                uuid=urow['uuid'],
                session_id=session_id,
                timestamp=urow['timestamp'],
                model=urow['model'],
                input_tokens=urow['input_tokens'],
                output_tokens=urow['output_tokens'],
                cache_creation_tokens=urow['cache_creation_tokens'],
                cache_read_tokens=urow['cache_read_tokens'],
                message_id=urow['message_id'],
            ):
                usage_new += 1

        msgs = sdata['messages']
        if not msgs:
            continue

        # Sort by timestamp, assign sequence numbers.
        # Incremental chunks continue numbering after the session's stored max.
        seq_base = 0
        if start_offset > 0:
            row = conn.execute(
                'SELECT MAX(sequence_num) AS m FROM messages WHERE session_id = ?',
                (session_id,)
            ).fetchone()
            seq_base = (row['m'] + 1) if row and row['m'] is not None else 0
        msgs.sort(key=lambda m: m['timestamp'])  # stable: block order kept on ties
        for i, msg in enumerate(msgs):
            msg['sequence_num'] = seq_base + i

        # Compute session metadata (upsert keeps MIN first / MAX last)
        first_ts = msgs[0]['timestamp']
        last_ts = msgs[-1]['timestamp']

        upsert_session(
            conn,
            session_id=session_id,
            slug=sdata['slug'],
            source_file=sdata['source_file'],
            git_branch=sdata['git_branch'],
            first_message_at=first_ts,
            last_message_at=last_ts,
            message_count=len(msgs),
        )

        for msg in msgs:
            messages_total += 1
            if insert_message(
                conn,
                uuid=msg['uuid'],
                session_id=session_id,
                role=msg['role'],
                content=msg['content'],
                timestamp=msg['timestamp'],
                parent_uuid=msg['parent_uuid'],
                git_branch=msg['git_branch'],
                sequence_num=msg['sequence_num'],
                kind=msg.get('kind', 'text'),
            ):
                messages_new += 1

        # message_count must reflect the whole session, not just this chunk
        conn.execute(
            'UPDATE sessions SET message_count = '
            '(SELECT COUNT(*) FROM messages WHERE session_id = ?) WHERE session_id = ?',
            (session_id, session_id)
        )
        # Deterministic header + keywords over the WHOLE stored session
        # (SIMP-D2-043) — cheap, and incremental chunks accumulate.
        build_session_header(conn, session_id)

    # Update ingest state (lines are cumulative across incremental runs)
    set_ingest_state(conn, fname, file_size, file_mtime,
                     prev_lines + lines_read, byte_offset=end_offset,
                     source_dir=source_dir, tail_hash=_tail_hash(filepath, end_offset))
    conn.commit()

    return {'skipped': False, 'sessions': len(sessions_data), 'messages_new': messages_new,
            'messages_total': messages_total, 'usage_new': usage_new, 'lines': lines_read}


SUBAGENT_PROMPT_LINES = 20              # records read from a subagent file's head to find its first prompt


def subagent_files(source_dir) -> list:
    """Subagent transcripts under one source directory:
    <session>/subagents/agent-<id>.jsonl (measured 2026-10-13: 176 files, none nested deeper)."""
    return sorted(glob.glob(str(Path(source_dir) / "*" / "subagents" / "*.jsonl")))


def subagent_identity(filepath: str) -> dict:
    """Who a subagent transcript belongs to: {'session_id', 'agent_id',
    'agent_type', 'ticket'}. For Claude Code, the type comes from the sibling
    .meta.json (`agentType`); for Antigravity CLI, the parent session and ticket
    come from the step-0 SYSTEM_MESSAGE (`sender=<parent_uuid>`). A missing
    piece is None, never a guess."""
    agy_head = _antigravity_subagent_header(filepath)
    if agy_head is not None:
        parent_id, content = agy_head
        found = TICKET_RE.search(content)
        return {
            'session_id': parent_id,
            'agent_id': _antigravity_session_id(filepath),
            'agent_type': None,
            'ticket': found.group(0) if found else None,
        }
    path = Path(filepath)
    stem = path.stem
    who = {'session_id': path.parent.parent.name,
           'agent_id': stem[len('agent-'):] if stem.startswith('agent-') else stem,
           'agent_type': None, 'ticket': None}
    description = ''
    try:
        meta = json.loads(path.with_suffix('.meta.json').read_text(encoding='utf-8', errors='replace'))
        if isinstance(meta, dict):
            who['agent_type'] = _text_or_none(meta.get('agentType'))
            description = str(meta.get('description') or '')
    except (OSError, ValueError):
        pass
    prompt = ''
    try:
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            for _ in range(SUBAGENT_PROMPT_LINES):
                line = f.readline()
                if not line:
                    break
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                who['session_id'] = _text_or_none(obj.get('sessionId')) or who['session_id']
                who['agent_id'] = _text_or_none(obj.get('agentId')) or who['agent_id']
                message = obj.get('message')
                if obj.get('type') == 'user' and isinstance(message, dict):
                    prompt = extract_text(message.get('content')) or ''
                    break
    except OSError:
        pass
    found = TICKET_RE.search(prompt) or TICKET_RE.search(description)
    who['ticket'] = found.group(0) if found else None
    return who


def parse_subagent_file(filepath: str, start_offset: int = 0) -> tuple:
    """(usage_rows, lines_read, end_offset) of a subagent transcript past the
    offset. Only complete lines are consumed, as in parse_jsonl_file."""
    chunk, end_offset = _complete_chunk(filepath, start_offset)
    if chunk is None:
        return [], 0, start_offset
    rows = []
    lines_read = 0
    agy_sid = _antigravity_session_id(filepath)
    for line in _records(chunk):
        lines_read += 1
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if _is_antigravity_record(obj):
            step_idx = obj.get('step_index')
            step_tag = f"step-{step_idx}" if isinstance(step_idx, int) else f"line-{lines_read}"
            urow = _antigravity_usage_row(obj, agy_sid, step_tag)
            if urow is not None:
                urow['session_id'] = None  # filled from subagent_identity parent sender
                rows.append(urow)
            continue
        urow = _usage_row(obj)
        if urow is not None:
            urow['session_id'] = _text_or_none(obj.get('sessionId'))
            rows.append(urow)
    return rows, lines_read, end_offset


def ingest_subagent_file(conn, filepath: str, force: bool = False, dry_run: bool = False) -> dict:
    """Ingest one subagent transcript: token usage only, under the parent
    session, marked with the agent's id, type and ticket (SIMP-D1-079).

    Returns {'skipped': bool, 'usage_new': int, 'lines': int}."""
    unchanged, start_offset, prev_lines, file_size, file_mtime = _resume_point(conn, filepath, force)
    if unchanged:
        return {'skipped': True, 'usage_new': 0, 'lines': 0}
    rows, lines_read, end_offset = parse_subagent_file(filepath, start_offset)
    if dry_run:
        return {'skipped': False, 'usage_new': len(rows), 'lines': lines_read}
    who = subagent_identity(filepath)
    usage_new = 0
    for urow in rows:
        if insert_usage(
            conn,
            uuid=urow['uuid'],
            session_id=urow['session_id'] or who['session_id'],
            timestamp=urow['timestamp'],
            model=urow['model'],
            input_tokens=urow['input_tokens'],
            output_tokens=urow['output_tokens'],
            cache_creation_tokens=urow['cache_creation_tokens'],
            cache_read_tokens=urow['cache_read_tokens'],
            message_id=urow['message_id'],
            agent_id=who['agent_id'],
            agent_type=who['agent_type'],
            ticket=who['ticket'],
        ):
            usage_new += 1
    set_ingest_state(conn, os.path.basename(filepath), file_size, file_mtime,
                     prev_lines + lines_read, byte_offset=end_offset,
                     source_dir=_dir_key(filepath), tail_hash=_tail_hash(filepath, end_offset))
    conn.commit()
    return {'skipped': False, 'usage_new': usage_new, 'lines': lines_read}


INGEST_STALE_SECONDS = 15 * 60          # three missed runs of the 5-minute scheduled ingest
INGEST_HEALTH_FILES = 3                 # newest transcripts examined per directory
INGEST_HEALTH_BYTES = 4 * 1024 * 1024   # read per file past its offset — the oldest waiting record comes first


def _ts_epoch(ts):
    """Epoch seconds of a transcript ISO-8601 timestamp (UTC when it names no zone), or None."""
    try:
        parsed = datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _file_lag(con, path: Path, now: float):
    """Seconds the DB is behind one transcript: the age of the oldest message
    the ingester would store from it that `messages` does not hold. None when
    the file is recorded at its current size and mtime, or nothing but harness
    rows waits."""
    stat = path.stat()
    row = con.execute(
        "SELECT file_size, file_mtime, byte_offset FROM ingest_state "
        "WHERE file_name = ? AND source_dir IN (?, '') ORDER BY source_dir DESC LIMIT 1",
        (path.name, _dir_key(str(path)))).fetchone()
    if row and row[0] == stat.st_size and abs((row[1] or 0) - stat.st_mtime) < 0.01:
        return None  # the same test ingest_file skips on
    offset = row[2] if row and row[2] and 0 < row[2] <= stat.st_size else 0
    sessions, _, _ = parse_jsonl_file(str(path), start_offset=offset, max_bytes=INGEST_HEALTH_BYTES)
    # Harness rows do not count: `/exit` and its echoes are written after the last
    # Stop hook, and would read as hours of lag wherever no scheduled ingest runs.
    waiting = [(m['uuid'], m['timestamp']) for s in sessions.values() for m in s['messages']
               if not (m['role'] == 'user' and m['kind'] == 'text' and is_harness_row(m['content']))]
    oldest = None
    for i in range(0, len(waiting), 500):
        chunk = waiting[i:i + 500]
        stored = {r[0] for r in con.execute(
            f"SELECT uuid FROM messages WHERE uuid IN ({','.join('?' * len(chunk))})",
            [u for u, _ in chunk])}
        for u, ts in chunk:
            stamp = None if u in stored else _ts_epoch(ts)
            if stamp is not None and (oldest is None or stamp < oldest):
                oldest = stamp
    return None if oldest is None else max(0.0, now - oldest)


def ingest_health(db_path, source_dirs: list = None, now: float = None) -> dict:
    """Is conversation_history.db keeping up with the transcripts? Read-only;
    the one measure doctor.py and session_digest.py share (SIMP-D2-147 — on
    2026-10-05 the ingest skipped the launch directory for 13 hours while hook
    and scheduled task ran, found 0 files and exited 0).

    Per source directory the newest INGEST_HEALTH_FILES transcripts are held
    against ingest_state. A file recorded at its current size and mtime is
    ingested. For any other, the records past its stored byte offset go through
    the ingester's own parser and the oldest message the DB does not hold dates
    the lag — so records the ingester never stores (the attachments Claude Code
    appends after the Stop hook ran) and harness rows (`/exit` echoes) are not
    lag, and neither is a session that resumed seconds ago after days idle.

    Returns {'db': bool, 'ingested': bool, 'dirs': [Path], 'unresolved': bool,
             'stale': [{'dir': Path, 'file': str, 'behind_seconds': float}]}
    with 'stale' holding the directories more than INGEST_STALE_SECONDS behind,
    worst first, and 'ingested' saying whether the DB has ever recorded a file.
    `source_dirs=None` uses the configured discovery, and only then is
    'unresolved' (brain_dir_unresolved) measured. A missing DB reports
    'db': False and no staleness — doctor's history check owns that state.
    Raises sqlite3.Error on an unreadable DB; callers decide how loud that is.
    """
    db_path = Path(db_path)
    now = time.time() if now is None else now
    report = {'db': db_path.exists(), 'ingested': False, 'dirs': [], 'unresolved': False, 'stale': []}
    if source_dirs is None:
        report['unresolved'] = brain_dir_unresolved()
        source_dirs = _default_source_dirs()
    report['dirs'] = [Path(d) for d in source_dirs if Path(d).is_dir()]
    if not report['db']:
        return report
    con = connect_db(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        report['ingested'] = con.execute("SELECT EXISTS(SELECT 1 FROM ingest_state)").fetchone()[0] == 1
        for d in report['dirs']:
            try:
                if _is_antigravity_brain_dir(d):
                    main_files, _ = _antigravity_transcript_files(d)
                    files = sorted(main_files, key=lambda f: f.stat().st_mtime, reverse=True)
                    is_agy = True
                else:
                    files = sorted(d.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
                    is_agy = False
            except OSError:
                continue
            worst = None
            for f in files[:INGEST_HEALTH_FILES]:
                try:
                    behind = _file_lag(con, f, now)
                except OSError:
                    continue
                if behind is not None and (worst is None or behind > worst[1]):
                    label = f"{_antigravity_session_id(str(f))[:8]}/{f.name}" if is_agy else f.name
                    worst = (label, behind)
            if worst and worst[1] > INGEST_STALE_SECONDS:
                report['stale'].append({'dir': d, 'file': worst[0], 'behind_seconds': worst[1]})
    finally:
        con.close()
    report['stale'].sort(key=lambda s: s['behind_seconds'], reverse=True)
    return report


def format_lag(seconds: float) -> str:
    """'40 min' / '13 h' / '3 d' — one unit, rounded down, for the doctor and digest lines."""
    minutes = int(seconds // 60)
    if minutes < 120:
        return f"{minutes} min"
    return f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def run_ingestion(force: bool = False, dry_run: bool = False,
                  scan_all: bool = False, extra_dirs: list = None) -> dict:
    """Ingest all JSONL files from all source directories.

    Returns summary stats.
    """
    source_dirs = _discover_source_dirs(scan_all=scan_all, extra_dirs=extra_dirs)
    unresolved = [str(d) for d in _UNRESOLVED_DIRS]

    if not source_dirs:
        return {'error': 'No source directories found', 'files': 0, 'unresolved_dirs': unresolved}

    # Collect all JSONL files from all source dirs (Claude Code + Antigravity CLI)
    files = []
    agent_files = []
    for d in source_dirs:
        if _is_antigravity_brain_dir(d):
            agy_main, agy_sub = _antigravity_transcript_files(d)
            files.extend(str(p) for p in agy_main)
            agent_files.extend(str(p) for p in agy_sub)
        else:
            files.extend(sorted(glob.glob(str(d / "*.jsonl"))))
            agent_files.extend(subagent_files(d))

    if not files:
        dirs_str = ', '.join(str(d) for d in source_dirs)
        return {'error': f'No JSONL files found in: {dirs_str}', 'files': 0, 'unresolved_dirs': unresolved}

    conn = get_connection()

    totals = {
        'source_dirs': [str(d) for d in source_dirs],
        'unresolved_dirs': unresolved,
        'files_total': len(files),
        'files_processed': 0,
        'files_skipped': 0,
        'sessions_total': 0,
        'messages_new': 0,
        'messages_total': 0,
        'usage_new': 0,
        'lines_total': 0,
        'subagent_files_total': len(agent_files),
        'subagent_files_processed': 0,
        'subagent_usage_new': 0,
        'subagent_errors': [],
    }

    for filepath in files:
        result = ingest_file(conn, filepath, force=force, dry_run=dry_run)

        if result['skipped']:
            totals['files_skipped'] += 1
        else:
            totals['files_processed'] += 1
            totals['sessions_total'] += result['sessions']
            totals['messages_new'] += result['messages_new']
            totals['messages_total'] += result['messages_total']
            totals['usage_new'] += result.get('usage_new', 0)
            totals['lines_total'] += result['lines']

    for filepath in agent_files:
        try:
            result = ingest_subagent_file(conn, filepath, force=force, dry_run=dry_run)
        except Exception as exc:
            # One odd subagent file (vanished mid-run, a shape no one has seen yet)
            # must not stop the files after it; it is named in the result instead.
            conn.rollback()
            totals['subagent_errors'].append(
                f"{os.path.basename(filepath)}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        if not result['skipped']:
            totals['subagent_files_processed'] += 1
            totals['subagent_usage_new'] += result['usage_new']
            totals['usage_new'] += result['usage_new']

    if not dry_run:
        conn.commit()
    conn.close()

    return totals


def subagent_warning(result: dict):
    """One-line WARN for subagent transcripts that could not be ingested, or None."""
    errors = result.get('subagent_errors') or []
    if not errors:
        return None
    more = f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""
    return f"WARN: {len(errors)} subagent transcript(s) not ingested: {errors[0]}{more}"


def unresolved_warning(result: dict):
    """One-line WARN for transcript dirs skipped for lack of a cwd, or None."""
    dirs = result.get('unresolved_dirs') or []
    if not dirs:
        return None
    names = ', '.join(os.path.basename(d.rstrip('/\\')) for d in dirs)
    return f"WARN: {len(dirs)} transcript folder(s) skipped, no cwd found: {names}"


def show_stats():
    """Print ingestion statistics."""
    conn = get_connection()
    stats = get_stats(conn)
    conn.close()

    print("=== Conversation History Stats ===")
    print(f"Sessions:           {stats['total_sessions']}")
    print(f"Messages (total):   {stats['total_messages']}")
    print(f"  User:             {stats['user_messages']}")
    print(f"  Assistant:        {stats['assistant_messages']}")
    print(f"Files ingested:     {stats['files_ingested']} session transcripts, "
          f"{stats.get('subagent_files_ingested', 0)} subagent transcripts")
    print(f"Earliest session:   {stats['earliest_session']}")
    print(f"Latest session:     {stats['latest_session']}")
    tu = stats.get('token_usage', {})
    if tu.get('responses'):
        print(f"Token usage:        {tu['total_tokens']:,} total / {tu['output_tokens']:,} output "
              f"across {tu['responses']:,} responses ({tu['earliest']} -> {tu['latest']})")
    print(f"DB size:            {stats.get('db_size_mb', '?')} MB")


def rebuild_headers(only_missing: bool = True) -> int:
    """(Re)build sessions.header/keywords over stored sessions (SIMP-D2-043):
    the deterministic header is normally built at ingest, so sessions ingested
    before migration 4 have none until this runs once per machine."""
    conn = get_connection()
    try:
        sql = "SELECT session_id FROM sessions"
        if only_missing:
            sql += " WHERE header IS NULL"
        ids = [r[0] for r in conn.execute(sql).fetchall()]
        for sid in ids:
            build_session_header(conn, sid)
        conn.commit()
        return len(ids)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='Ingest Claude Code JSONL transcripts into conversation_history.db')
    parser.add_argument('--rebuild-headers', action='store_true',
                        help='Build sessions.header/keywords for sessions that lack them (one-off after '
                             'migration 4, SIMP-D2-043); --force with it rebuilds every session')
    parser.add_argument('--force', action='store_true', help='Re-ingest all files regardless of state')
    parser.add_argument('--dry-run', action='store_true', help='Preview what would be ingested without writing')
    parser.add_argument('--stats', action='store_true', help='Show ingestion statistics')
    parser.add_argument('--scan-all', action='store_true', help='Scan all ~/.claude/projects/*/ directories')
    parser.add_argument('--source-dirs', nargs='+', help='Additional JSONL source directories')
    parser.add_argument('--quiet', action='store_true',
                        help='Suppress normal output (errors still printed); for hook/cron use')
    parser.add_argument('--log', action='store_true',
                        help='Append a one-line result (or error) to logs/conversation_ingest.log '
                             'and never exit nonzero; replaces shell redirection so hook commands '
                             'stay portable across Linux and Windows (SIMP-D1-051)')

    hermes = __import__("hermes_cli").Seam(sys.modules[__name__], parser)  # hermes-seam (SIMP-D1-246)
    args = parser.parse_args()
    if hermes.handled(args):  # hermes-seam (SIMP-D1-246)
        return  # hermes-seam (SIMP-D1-246)

    if args.log:
        import datetime
        import traceback
        log_path = _REPO_ROOT / 'logs' / 'conversation_ingest.log'
        stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        try:
            result = run_ingestion(force=args.force, dry_run=args.dry_run,
                                   scan_all=args.scan_all, extra_dirs=args.source_dirs)
            if 'error' in result:
                line = f"{stamp} ERROR: {result['error']}"
            else:
                line = (f"{stamp} ok: {result['files_processed']} files, "
                        f"{result['messages_new']} new messages, {result['usage_new']} usage rows")
            for warn in (unresolved_warning(result), subagent_warning(result)):
                if warn:
                    line += f" {warn}"
            line = hermes.claude_log_line(args, line, stamp, result)  # hermes-seam (SIMP-D1-246)
        except Exception:
            line = f"{stamp} EXCEPTION:\n{traceback.format_exc()}"
        line = hermes.log_line(args, line)  # hermes-seam (SIMP-D1-246)
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except OSError:
            pass  # a broken log file must never break the hook
        return

    if args.stats:
        show_stats()
        return

    if args.rebuild_headers:
        n = rebuild_headers(only_missing=not args.force)
        print(f"Rebuilt header/keywords for {n} session(s)")
        return

    if not args.quiet:
        mode = "DRY RUN" if args.dry_run else ("FORCE" if args.force else "incremental")
        source_dirs = _discover_source_dirs(scan_all=args.scan_all, extra_dirs=args.source_dirs)
        print(f"Ingestion mode: {mode}")
        print(f"Source dirs: {[str(d) for d in source_dirs]}")

    result = run_ingestion(force=args.force, dry_run=args.dry_run,
                           scan_all=args.scan_all, extra_dirs=args.source_dirs)

    for warn in (unresolved_warning(result), subagent_warning(result)):
        if warn:
            print(warn, file=sys.stderr)

    if hermes.finished(args, result):  # hermes-seam (SIMP-D1-246)
        return  # hermes-seam (SIMP-D1-246)
    if 'error' in result:
        print(f"ERROR: {result['error']}", file=sys.stderr)
        sys.exit(1)

    if args.quiet:
        return

    print(f"\nFiles:    {result['files_processed']} processed, {result['files_skipped']} skipped (of {result['files_total']})")
    print(f"Sessions: {result['sessions_total']}")
    print(f"Messages: {result['messages_new']} new (of {result['messages_total']} seen)")
    print(f"Usage:    {result['usage_new']} new token-usage rows "
          f"({result['subagent_usage_new']} from {result['subagent_files_processed']} subagent file(s))")
    print(f"Lines:    {result['lines_total']}")

    if not args.dry_run and result['files_processed'] > 0:
        print("\nPost-ingest stats:")
        show_stats()
    hermes.run(args)  # hermes-seam (SIMP-D1-246)


if __name__ == "__main__":
    main()
