"""
Tool: Project generator, the Claude Code writer and the generation record (project layer spec 7; SIMP-D2-179)
Purpose: Turns a project's manifest into the files Claude Code reads in the
         brain folder and records exactly what it wrote, so a later run removes
         those and nothing of the user's. Several projects' outputs sit side by
         side (plan step C12a, SIMP-D1-131):

    roles       -> .claude/agents/<project>--<name>.md
    procedures  -> .claude/skills/<project>--<name>/ (SKILL.md's name: rewritten)
    mcp_servers -> .mcp.json mcpServers + enabledMcpjsonServers in .claude/settings.local.json
    plugins     -> enabledPlugins in .claude/settings.local.json
    edits:      -> projects.<name>.edit_tools in the record (read by generated.py)
    read_only:  -> projects.<name>.read_only_actions in the record ({} when none)

    record      database/generated.json: {"version": 2, "projects": {...},
                "generated": {<project>: {...}}, "shared": {...}}; a version-1 record
                (one "active" entry) is read as one generated entry
    use         plan (validate, render, collisions: no write on any error), the
                per-clone exclude block, apply with an undo list (the project's
                previous outputs moved to database/generated-backup/<UTC>/ first),
                write the record, call set_setting() last; any failure runs the
                undo list and re-raises (ruling 4). Other projects' outputs stay.
    clean       one project's or every project's outputs and record entries, the
                same undo rule; refused while a session of one of them was seen in
                the last 24 h (or hooks.db cannot be read) unless the user's words
                are given, then a WARN per such project
    union       .mcp.json and settings.local.json hold every generated project's
                servers and plugins; one declared by two projects is one shared
                entry, removed when the last of them goes; a changed definition is
                written only when every other holder's manifest, read now, agrees
    added only  a user's existing enabledMcpjsonServers / enabledPlugins entry is left
                and not recorded; an existing agent file, skill folder or .mcp.json
                server not in the record refuses (ruling 3)
    lock        database/generated.lock, held for the whole of use() and clean()

Never edits ~/.claude.json; a same-named server there is a WARN line (ruling 9).
Standard library plus PyYAML only (through manifest.py).
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import yaml

from _common import connect_db
from project_relay import fastcheck, generated
from project_relay import manifest as manifest_mod
from project_relay.core import ManifestError

# generator.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
BRAIN_ROOT = Path(__file__).resolve().parents[4]
HOME = Path.home()

AGENTS_DIR = ".claude/agents"
AGY_AGENTS_DIR = ".agents/agents"
HERMES_AGENTS_DIR = ".hermes/agents"
SKILLS_DIR = ".claude/skills"
HERMES_SKILLS_DIR = ".hermes/skills"
MCP_JSON = ".mcp.json"
SETTINGS_LOCAL = ".claude/settings.local.json"
BACKUP_DIR = "database/generated-backup"
MCP_KEYS = ("mcpServers",)
SETTINGS_KEYS = ("enabledMcpjsonServers", "enabledPlugins")
# The only paths a record may name: anything else is damage, so a record can never
# make the generator remove a user's file.
_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*--[A-Za-z0-9_.-]+"
_AGENT_RE = re.compile(r"(?:\.claude|\.agents|\.hermes)/agents/" + _NAME + r"\.md")
_SKILL_RE = re.compile(r"(?:\.claude|\.hermes)/skills/" + _NAME)
_SERVER_RE = re.compile(r"[A-Za-z0-9_-]+")
_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_NAME_LINE_RE = re.compile(r"^name:[^\r\n]*", re.M)
_WINDOWS = os.name == "nt"
_REPLACE_TRIES = 10         # os.replace retries on Windows, 0.1 s apart (Claude Code may hold the file)
LOCK_STALE_SECONDS = 600    # a lock this old whose process is gone is taken over (R3)
RECENT_HOURS = 24           # clean() refuses (or, confirmed, warns) over a session of the project seen this recently
GIT_TIMEOUT = 30            # seconds for git rev-parse in a worktree
# The per-clone exclude block (R4): spec 7's generated paths, and the lock file,
# which they do not cover. .git/info/exclude stays with the clone whichever branch is
# checked out; .gitignore travels with the branch.
EXCLUDE_BEGIN = "# simplex project layer: generated outputs (do not edit)"
EXCLUDE_END = "# simplex project layer: end of generated outputs"
EXCLUDE_PATTERNS = (".claude/settings.local.json", ".mcp.json", ".claude/agents/*--*.md",
                    ".agents/agents/*--*.md", ".agents/model_map.local.json",
                    ".claude/skills/*--*/", ".hermes/agents/*--*.md",
                    ".hermes/skills/*--*/", ".hermes/model_map.local.json",
                    "database/generated.json", "database/generated.lock")


class GeneratorError(Exception):
    """The generator refuses; nothing was written (or everything was put back)."""


class InUseError(GeneratorError):
    """clean() refuses: a session of a project it would remove was seen in the
    last RECENT_HOURS hours, or hooks.db cannot be read. `lines` are the REFUSED
    lines, one per project in use (or the one unreadable line); nothing was written."""

    def __init__(self, lines: List[str]):
        super().__init__("\n".join(lines))
        self.lines = lines


# ── hashing ───────────────────────────────────────────────────────────────────

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tree_sha(files: Dict[str, bytes]) -> str:
    """One hash over relative names and contents, in name order."""
    h = hashlib.sha256()
    for rel in sorted(files):
        data = files[rel]
        h.update(rel.encode("utf-8") + b"\0" + len(data).to_bytes(8, "big"))
        h.update(data)
    return h.hexdigest()


def _entry_sha(entry) -> str:
    return _sha(json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def sources_sha(spec) -> str:
    """The record's sources hash: every Spec.sources file's key and bytes
    (the hash of nothing for a project with no manifest)."""
    if spec is None:
        return _tree_sha({})
    return _tree_sha({key: path.read_bytes() for key, path in spec.sources.items()})


def _read_tree(folder: Path) -> Dict[str, bytes]:
    files: Dict[str, bytes] = {}
    for dirpath, _dirs, filenames in os.walk(folder):
        for name in filenames:
            full = Path(dirpath) / name
            files[full.relative_to(folder).as_posix()] = full.read_bytes()
    return files


# ── file operations ───────────────────────────────────────────────────────────

def _replace(src, dst) -> None:
    """os.replace, retried on Windows while another process holds the file."""
    for attempt in range(_REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if not _WINDOWS or attempt == _REPLACE_TRIES - 1:
                raise
            time.sleep(0.1)


def _atomic_write(path: Path, data: bytes) -> None:
    """Write a temporary file in the same folder, then replace `path` with it.
    The temporary name keeps the file's stem and suffix (`.<p>--<n>.<rand>.tmp.md`),
    so a write killed half-way leaves a name the generated patterns still cover:
    .gitignore's `.claude/agents/*--*.md` and git_commit's _is_generated."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.stem}.", suffix=f".tmp{path.suffix}")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        _replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_tree(final: Path, files: Dict[str, bytes]) -> None:
    """A folder written beside its final place, then renamed into it."""
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=str(final.parent), prefix=f".{final.name}.", suffix=".tmp"))
    try:
        for rel, data in files.items():
            target = tmp / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        _replace(tmp, final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _read_bytes(path: Path) -> Optional[bytes]:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _restore_bytes(path: Path, data: Optional[bytes]) -> None:
    """Put a file back as `data` (None: absent); a file already so is not touched."""
    if _read_bytes(path) == data:
        return
    if data is None:
        if path.exists():
            path.unlink()
    else:
        _atomic_write(path, data)


# ── the record ────────────────────────────────────────────────────────────────

def _shared(mcp_created: bool = False, settings_created: bool = False) -> Dict[str, Any]:
    """The record's bookkeeping for the two files every generated project shares:
    whether the generator created each (the entries it added are listed per project)."""
    return {"mcp_json": {"created": bool(mcp_created)}, "settings_local": {"created": bool(settings_created)}}


def _empty_record() -> Dict[str, Any]:
    return {"version": generated.RECORD_VERSION, "projects": {}, "generated": {}, "shared": _shared()}


def _damaged(why: str) -> GeneratorError:
    return GeneratorError(f"database/generated.json is damaged ({why}); move it aside and run "
                          "simplex project use again, then remove what it listed by hand")


def _check_entry(entry, label: str) -> None:
    """One generated project's entry (version 2) or the version-1 `active` entry."""
    if not isinstance(entry, dict):
        raise _damaged(f"{label} is not an object")
    if not isinstance(entry.get("project"), str) or not _PROJECT_RE.fullmatch(entry["project"]):
        raise _damaged(f"{label}.project is not a project name")
    for key, pattern in (("files", _AGENT_RE), ("dirs", _SKILL_RE)):
        entries = entry.get(key, {})
        if not isinstance(entries, dict):
            raise _damaged(f"{label}.{key} is not an object")
        for rel, digest in entries.items():
            if not isinstance(rel, str) or not pattern.fullmatch(rel) or not isinstance(digest, str):
                raise _damaged(f"{label}.{key} names {rel!r}, not a generated path")
    mcp = entry.get("mcp_json", {})
    servers = mcp.get("servers", {}) if isinstance(mcp, dict) else None
    if not isinstance(servers, dict) or not all(
            isinstance(n, str) and _SERVER_RE.fullmatch(n) and isinstance(d, str) for n, d in servers.items()):
        raise _damaged(f"{label}.mcp_json is not a list of server names")
    local = entry.get("settings_local", {})
    if not isinstance(local, dict):
        raise _damaged(f"{label}.settings_local is not an object")
    for key in SETTINGS_KEYS:
        names = local.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise _damaged(f"{label}.settings_local.{key} is not a list of names")


def _created(part, label: str) -> bool:
    if part is None:
        return False
    if not isinstance(part, dict) or not isinstance(part.get("created", False), bool):
        raise _damaged(f"{label} is not an object with a true or false created")
    return part.get("created", False)


def _from_version_1(projects: Dict[str, Any], active) -> Dict[str, Any]:
    """A version-1 record as version 2: its `active` entry becomes the one
    generated entry, its `created` flags the shared bookkeeping."""
    record = _empty_record()
    record["projects"] = projects
    if active is None:
        return record
    _check_entry(active, "active")
    entry = json.loads(json.dumps(active))
    record["shared"] = _shared(_created((entry.get("mcp_json") or {}), "active.mcp_json"),
                               _created((entry.get("settings_local") or {}), "active.settings_local"))
    for part in ("mcp_json", "settings_local"):
        if isinstance(entry.get(part), dict):
            entry[part].pop("created", None)
    local = entry.get("settings_local") or {}
    if entry.get("manifest") is None and not (
            entry.get("files") or entry.get("dirs") or (entry.get("mcp_json") or {}).get("servers")
            or any(local.get(k) for k in SETTINGS_KEYS)):
        return record                   # a project with no manifest generated nothing: no entry (spec 7)
    record["generated"] = {entry["project"]: entry}
    return record


def read_record() -> Dict[str, Any]:
    """The generation record as version 2 ({"version", "projects", "generated",
    "shared"}); an empty one when the file is missing, a version-1 record
    converted. Raises GeneratorError when it is damaged."""
    path = Path(generated.GENERATED_JSON)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _empty_record()
    except (OSError, UnicodeDecodeError) as e:
        raise _damaged(f"unreadable: {type(e).__name__}") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise _damaged("not valid JSON") from None
    if not isinstance(data, dict):
        raise _damaged("not a JSON object")
    version = data.get("version")
    if type(version) is not int or version not in (1, generated.RECORD_VERSION):
        raise _damaged(f"version {version!r}")
    projects = data.get("projects", {})
    if not isinstance(projects, dict) or not all(isinstance(v, dict) for v in projects.values()):
        raise _damaged("projects is not an object of project entries")
    if version == 1:
        return _from_version_1(projects, data.get("active"))
    entries = data.get("generated", {})
    if not isinstance(entries, dict):
        raise _damaged("generated is not an object of project entries")
    for name, entry in entries.items():
        if not isinstance(name, str) or not _PROJECT_RE.fullmatch(name):
            raise _damaged(f"generated names {name!r}, not a project name")
        _check_entry(entry, f"generated.{name}")
        if entry["project"] != name:
            raise _damaged(f"generated.{name}.project is {entry['project']!r}")
    shared = data.get("shared", {})
    if not isinstance(shared, dict):
        raise _damaged("shared is not an object")
    return {"version": generated.RECORD_VERSION, "projects": projects, "generated": entries,
            "shared": _shared(_created(shared.get("mcp_json"), "shared.mcp_json"),
                              _created(shared.get("settings_local"), "shared.settings_local"))}


def generated_projects() -> List[str]:
    """The names of every project the record holds generated outputs for, sorted.
    Raises GeneratorError when the record is damaged."""
    return sorted(read_record()["generated"])


def _record_bytes(record: Dict[str, Any]) -> bytes:
    return (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# ── rendering ─────────────────────────────────────────────────────────────────

def _scalar(value) -> str:
    """A YAML scalar that reads back as `value`: plain when it does, else
    double-quoted (a JSON string is a valid YAML double-quoted scalar)."""
    if not isinstance(value, str):
        return json.dumps(value)
    if value and "\n" not in value and "\r" not in value:
        try:
            if yaml.safe_load(f"k: {value}") == {"k": value}:
                return value
        except yaml.YAMLError:
            pass
    return json.dumps(value, ensure_ascii=False)


def render_agent(project: str, role, size: Optional[str] = None) -> bytes:
    """The Claude Code agent file of one role: name, description, the role's
    claude_code: keys in their order (a list comma-joined), then the body.

    With `size` (spec 3.4, SIMP-D1-200) it is that size's variant: named
    <project>--<role>-<size>, its description led by the size's track
    sentence (manifest SIZE_TRACKS), the size's model and effort in place of
    any role-level ones (where `sizes:` sits when the role sets neither), the
    other keys as usual; `sizes` itself is never written."""
    name = f"{role.name}-{size}" if size else role.name
    description = f"{manifest_mod.SIZE_TRACKS[size]} {role.description}" if size else role.description
    lines = ["---", f"name: {project}--{name}", f"description: {_scalar(description)}"]
    sized = dict(role.claude_code[manifest_mod.SIZES_KEY][size]) if size else {}
    for key, value in role.claude_code.items():
        if key == manifest_mod.SIZES_KEY:
            pairs = [(k, sized.pop(k)) for k in manifest_mod.SIZE_FIELDS if k in sized]
        elif key in sized:
            pairs = [(key, sized.pop(key))]
        elif size and key in manifest_mod.SIZE_FIELDS:
            continue                    # already written in its place
        else:
            pairs = [(key, value)]
        for k, v in pairs:
            if isinstance(v, list):
                v = ", ".join("" if x is None else str(x) for x in v)
            lines.append(f"{k}: {_scalar(v)}")
    lines.append("---")
    return ("\n".join(lines) + "\n" + role.body).encode("utf-8")


def render_procedure(project: str, procedure) -> Dict[str, bytes]:
    """The procedure folder byte for byte, SKILL.md's front-matter name: line
    set to <project>--<name>; refused unless exactly one such line exists."""
    files = _read_tree(procedure.source)
    text = files["SKILL.md"].decode("utf-8")
    bom = manifest_mod.BOM if text.startswith(manifest_mod.BOM) else ""
    text = text[len(bom):]
    match = manifest_mod.FRONT_RE.match(text)
    if match is None:
        raise GeneratorError(f"{procedure.source / 'SKILL.md'} lost its front matter; run it again")
    head, hits = _NAME_LINE_RE.subn(lambda _m: f"name: {project}--{procedure.name}", text[:match.end(1)])
    if hits != 1:       # e.g. a quoted "name": key, which YAML reads but the rewrite cannot see
        raise GeneratorError(f"{procedure.source / 'SKILL.md'}: its front matter needs exactly one line "
                             f"starting name: (found {hits}); write it as name: {procedure.name}")
    files["SKILL.md"] = (bom + head + text[match.end(1):]).encode("utf-8")
    return files


def render_server(server) -> Dict[str, Any]:
    if server.url is not None:
        return {"type": "http", "url": server.url}
    entry: Dict[str, Any] = {"command": server.command[0], "args": list(server.command[1:])}
    if server.env is not None:
        entry["env"] = dict(server.env)
    return entry


def _json_object(path: Path, label: str) -> Optional[Dict[str, Any]]:
    """The file's JSON object, None when missing; refuses anything else."""
    raw = _read_bytes(path)
    if raw is None:
        return None
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError):
        data = None
    if not isinstance(data, dict):
        raise GeneratorError(f"{label} is not a JSON object; fix or remove it first")
    return data


def _only_empty(data: Dict[str, Any], keys) -> bool:
    return all(k in keys and not v for k, v in data.items())


# ── planning ──────────────────────────────────────────────────────────────────

class _Plan:
    """Everything `use` / `clean` will change, computed before the first write."""

    def __init__(self):
        self.files: Dict[str, bytes] = {}
        self.dirs: Dict[str, Dict[str, bytes]] = {}
        self.servers: Dict[str, Dict[str, Any]] = {}
        self.edit_tools: List[str] = []
        self.read_only_actions: Dict[str, List[str]] = {}
        self.warnings: List[str] = []
        self.mcp: Optional[Dict[str, Any]] = None             # the new .mcp.json, None = absent
        self.mcp_created: Optional[bool] = None               # None: the file is untouched
        self.settings: Optional[Dict[str, Any]] = None
        self.settings_created: Optional[bool] = None
        self.added_servers: List[str] = []
        self.added_plugins: List[str] = []
        self.untouched: set = set()      # JSON files neither read nor written (nothing to do in them)


def _merged(entries: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """What a set of generated entries holds together: their files and folders,
    their servers (name -> hash, and name -> the first project declaring it) and
    the settings entries the generator added for them."""
    out: Dict[str, Any] = {"files": {}, "dirs": {}, "servers": {}, "owners": {}, "enabled": [], "plugins": []}
    for entry in entries:
        out["files"].update(entry.get("files") or {})
        out["dirs"].update(entry.get("dirs") or {})
        for server, digest in ((entry.get("mcp_json") or {}).get("servers") or {}).items():
            out["servers"].setdefault(server, digest)
            out["owners"].setdefault(server, entry["project"])
        local = entry.get("settings_local") or {}
        for key, names in (("enabled", local.get("enabledMcpjsonServers")), ("plugins", local.get("enabledPlugins"))):
            out[key].extend(n for n in names or [] if n not in out[key])
    return out


def _new_shared(shared: Dict[str, Any], plan: _Plan) -> Dict[str, Any]:
    """The shared bookkeeping after `plan`: an untouched file keeps its flag."""
    return _shared(shared["mcp_json"]["created"] if plan.mcp_created is None else plan.mcp_created,
                   shared["settings_local"]["created"] if plan.settings_created is None
                   else plan.settings_created)


def _plan_json(plan: _Plan, prev: Dict[str, Any], others: Dict[str, Any], shared: Dict[str, Any],
               servers: Dict[str, Any], plugins: List[str]) -> None:
    """The new .mcp.json and settings.local.json: the keys of the entries being
    replaced (`prev`) removed unless another generated project (`others`) still
    declares them, the new ones added; a key the user already had is left and not
    recorded. A file `prev` and the plan have nothing for is not read at all
    (plan.untouched), so a user's broken file never blocks a run that would not
    change it."""
    if prev["servers"] or servers:
        _plan_mcp(plan, prev, others, shared, servers)
    else:
        plan.untouched.add(MCP_JSON)
    if prev["enabled"] or prev["plugins"] or servers or plugins:
        _plan_settings(plan, prev, others, shared, servers, plugins)
    else:
        plan.untouched.add(SETTINGS_LOCAL)


def _plan_mcp(plan: _Plan, prev: Dict[str, Any], others: Dict[str, Any], shared: Dict[str, Any],
              servers: Dict[str, Any]) -> None:
    original = _json_object(BRAIN_ROOT / MCP_JSON, MCP_JSON)
    mcp = json.loads(json.dumps(original or {}))
    current = mcp.get("mcpServers", {})
    if not isinstance(current, dict):
        raise GeneratorError(f"{MCP_JSON} mcpServers is not an object; fix it first")
    for name in prev["servers"]:
        if name not in others["servers"]:
            current.pop(name, None)
    _set_key(mcp, "mcpServers", current, original)
    # A file the generator created stays the generator's while it holds nothing but generated servers.
    foreign = dict(mcp)
    _set_key(foreign, "mcpServers", {n: e for n, e in current.items() if n not in others["servers"]}, original)
    plan.mcp_created = original is None or (shared["mcp_json"]["created"] and _only_empty(foreign, MCP_KEYS))
    for name in servers:
        if name in current and name not in others["servers"]:
            raise GeneratorError(f"{MCP_JSON} already has a server {name} that simplex did not write; "
                                 "remove it or rename the manifest's server")
    current.update(servers)
    _set_key(mcp, "mcpServers", current, original)
    plan.mcp = None if plan.mcp_created and not current else mcp


def _plan_settings(plan: _Plan, prev: Dict[str, Any], others: Dict[str, Any], shared: Dict[str, Any],
                   servers: Dict[str, Any], plugins: List[str]) -> None:
    original = _json_object(BRAIN_ROOT / SETTINGS_LOCAL, SETTINGS_LOCAL)
    settings = json.loads(json.dumps(original or {}))
    enabled = settings.get("enabledMcpjsonServers", [])
    enabled_plugins = settings.get("enabledPlugins", {})
    if not isinstance(enabled, list):
        raise GeneratorError(f"{SETTINGS_LOCAL} enabledMcpjsonServers is not a list; fix it first")
    if not isinstance(enabled_plugins, dict):
        raise GeneratorError(f"{SETTINGS_LOCAL} enabledPlugins is not an object; fix it first")
    enabled = [n for n in enabled if n not in prev["enabled"] or n in others["enabled"]]
    for name in prev["plugins"]:
        if name not in others["plugins"]:
            enabled_plugins.pop(name, None)
    _set_key(settings, "enabledMcpjsonServers", enabled, original)
    _set_key(settings, "enabledPlugins", enabled_plugins, original)
    foreign = dict(settings)
    _set_key(foreign, "enabledMcpjsonServers", [n for n in enabled if n not in others["enabled"]], original)
    _set_key(foreign, "enabledPlugins", {p: v for p, v in enabled_plugins.items() if p not in others["plugins"]},
             original)
    plan.settings_created = original is None or (shared["settings_local"]["created"]
                                                 and _only_empty(foreign, SETTINGS_KEYS))
    for name in servers:
        if name not in enabled:
            enabled.append(name)
            plan.added_servers.append(name)
        elif name in others["enabled"]:
            plan.added_servers.append(name)          # another project's entry, now shared
    for plugin in plugins:
        if plugin not in enabled_plugins:
            enabled_plugins[plugin] = True
            plan.added_plugins.append(plugin)
        elif plugin in others["plugins"]:
            plan.added_plugins.append(plugin)        # another project's entry, now shared; left as it is
        elif enabled_plugins[plugin] is False:
            plan.warnings.append(f"WARN plugin {plugin} is disabled in {SETTINGS_LOCAL}; left as it is")
    _set_key(settings, "enabledMcpjsonServers", enabled, original)
    _set_key(settings, "enabledPlugins", enabled_plugins, original)
    plan.settings = None if plan.settings_created and not enabled and not enabled_plugins else settings


def _set_key(data: Dict[str, Any], key: str, value, original: Optional[Dict[str, Any]]) -> None:
    """Put `value` under `key`; an empty value removes the key, unless the file
    already held the key exactly so (a user's own empty entry is left)."""
    if value:
        data[key] = value
    elif original is not None and key in original and original[key] == value:
        data[key] = value
    else:
        data.pop(key, None)


def _norm(path: str) -> str:
    path = path.replace("\\", "/").rstrip("/")
    return path.casefold() if _WINDOWS else path


def hermes_skills_dir(home: Optional[Path] = None) -> Path:
    """Hermes's user skills folder ($HERMES_HOME/skills, else platform default).

    When `home` is given (including `generator.HOME` monkeypatched in tests) and
    `HERMES_HOME` is unset, resolve the platform default relative to `home` when
    it differs from `Path.home()` so host `~/.hermes/skills` cannot leak.
    """
    explicit_home = HOME if home is None else home
    try:
        try:
            from hermes_bridge.hermes_home import hermes_home
        except ImportError:
            from ..hermes_bridge.hermes_home import hermes_home
        try:
            current_home = Path.home()
        except Exception:
            current_home = None
        if not os.environ.get("HERMES_HOME", "").strip() and current_home is not None and explicit_home != current_home:
            suffix = os.environ.get("HERMES_DATA_DIR_SUFFIX", "")
            if _WINDOWS:
                return explicit_home / "AppData" / "Local" / ("hermes" + suffix) / "skills"
            return explicit_home / (".hermes" + suffix) / "skills"
        return hermes_home() / "skills"
    except Exception:
        return explicit_home / ".hermes" / "skills"


def required_skill_installed(skill: str, home: Optional[Path] = None) -> bool:
    """True when `skill`'s SKILL.md exists under Claude Code, Hermes, or Antigravity user skills."""
    base = HOME if home is None else home
    if (base / ".claude" / "skills" / skill / "SKILL.md").is_file():
        return True
    if (base / ".gemini" / "antigravity-cli" / "skills" / skill / "SKILL.md").is_file():
        return True
    hermes_skills = hermes_skills_dir(home=base)
    if (hermes_skills / skill / "SKILL.md").is_file():
        return True
    try:
        entries = list(hermes_skills.iterdir()) if hermes_skills.is_dir() else []
    except OSError:
        entries = []
    for entry in entries:
        try:
            if entry.is_dir() and (entry / skill / "SKILL.md").is_file():
                return True
        except OSError:
            continue
    return False


def _warnings(spec, plan: _Plan) -> None:
    """Ruling 9: a same-named server in Claude Code's local scope for this
    folder, a required skill or program that is not there. Never edits."""
    try:
        data = json.loads((HOME / ".claude.json").read_text(encoding="utf-8"))
        entry = next((v for k, v in (data.get("projects") or {}).items()
                      if isinstance(k, str) and _norm(k) == _norm(str(BRAIN_ROOT))), None)
        local = (entry or {}).get("mcpServers") or {}
    except Exception:
        local = {}
    for server in spec.mcp_servers:
        if isinstance(local, dict) and server.name in local:
            plan.warnings.append(f"WARN MCP server {server.name} is also registered in Claude Code's local scope "
                                 f"for this folder; remove it there: claude mcp remove --scope local {server.name}")
    for name in spec.requires.skills:
        if not required_skill_installed(name):     # a skill holds SKILL.md (SIMP-D2-184, SIMP-D1-330)
            plan.warnings.append(f"WARN required skill {name} not found")
    for name in spec.requires.programs:
        if not shutil.which(name):
            plan.warnings.append(f"WARN required program {name} not found")


def _load_agy_model_map() -> Optional[Dict[str, Any]]:
    """Load `.agents/model_map.json` when present under BRAIN_ROOT; None when absent."""
    import antigravity_agents
    if not (BRAIN_ROOT / antigravity_agents.MODEL_MAP_REL).is_file():
        return None
    try:
        return antigravity_agents.load_model_map(BRAIN_ROOT)
    except antigravity_agents.ModelMapError as e:
        raise GeneratorError(str(e)) from None


def _load_hermes_model_map() -> Optional[Dict[str, Any]]:
    """Load `.hermes/model_map.json` when present under BRAIN_ROOT; None when absent."""
    import hermes_agents
    if not (BRAIN_ROOT / hermes_agents.MODEL_MAP_REL).is_file():
        return None
    try:
        return hermes_agents.load_model_map(BRAIN_ROOT)
    except hermes_agents.HermesModelMapError as e:
        raise GeneratorError(str(e)) from None


def _plan_use(project: Dict[str, Any], record, projects) -> tuple:
    name = project.get("name")
    if not isinstance(name, str) or not _PROJECT_RE.fullmatch(name):
        raise GeneratorError(f"project name {name!r} cannot name generated files")
    spec = manifest_mod.load(project, projects)
    entries = record["generated"]
    prev = _merged([entries[name]] if name in entries else [])
    plan = _Plan()
    if spec is not None:
        agy_map = _load_agy_model_map()
        if agy_map is not None:
            import antigravity_agents
        hermes_map = _load_hermes_model_map()
        if hermes_map is not None:
            import hermes_agents
        for role in spec.roles:
            for agent, size in manifest_mod.agent_names(role):
                rel = f"{AGENTS_DIR}/{name}--{agent}.md"
                if rel in plan.files:   # a role named like another role's size variant
                    raise GeneratorError(f"two roles generate {rel}: rename the role {role.name} or the "
                                         f"one whose size variant has that name")
                claude_bytes = render_agent(name, role, size)
                plan.files[rel] = claude_bytes
                if agy_map is not None:
                    try:
                        agy_bytes = antigravity_agents.render_from_claude_bytes(
                            claude_bytes, agy_map, is_project=True, label=rel
                        )
                    except antigravity_agents.ModelMapError as e:
                        raise GeneratorError(str(e)) from None
                    if agy_bytes is not None:
                        plan.files[f"{AGY_AGENTS_DIR}/{name}--{agent}.md"] = agy_bytes
                if hermes_map is not None:
                    try:
                        hermes_bytes = hermes_agents.render_from_claude_bytes(
                            claude_bytes, hermes_map, is_project=True, label=rel
                        )
                    except hermes_agents.HermesModelMapError as e:
                        raise GeneratorError(str(e)) from None
                    if hermes_bytes is not None:
                        plan.files[f"{HERMES_AGENTS_DIR}/{name}--{agent}.md"] = hermes_bytes
        for procedure in spec.procedures:
            plan.dirs[f"{SKILLS_DIR}/{name}--{procedure.name}"] = render_procedure(name, procedure)
            if hermes_map is not None:
                plan.dirs[f"{HERMES_SKILLS_DIR}/{name}--{procedure.name}"] = render_procedure(name, procedure)
        for server in spec.mcp_servers:
            plan.servers[server.name] = render_server(server)
        plan.edit_tools = sorted({f"mcp__{s.name}__{t}" for s in spec.mcp_servers for t in s.edits})
        plan.read_only_actions = {f"mcp__{s.name}__{t}": sorted(set(actions))
                                  for s in sorted(spec.mcp_servers, key=lambda s: s.name)
                                  for t, actions in sorted(s.read_only.items())}
    rest = _shared_servers(name, plan.servers, entries, prev, projects)
    others = _merged(rest[n] for n in sorted(rest))
    for rel in list(plan.files) + list(plan.dirs):
        if not (_AGENT_RE.fullmatch(rel) or _SKILL_RE.fullmatch(rel)):
            raise GeneratorError(f"{rel} is not a generated path")
        if (BRAIN_ROOT / rel).exists() and rel not in prev["files"] and rel not in prev["dirs"]:
            raise GeneratorError(f"{rel} already exists and simplex did not write it; "
                                 "remove or rename it first")
    _plan_json(plan, prev, others, record["shared"], plan.servers, spec.plugins if spec else [])
    if spec is not None:
        _warnings(spec, plan)
    return spec, plan, prev, rest


def _declared(holder: str, server: str, projects) -> Optional[Dict[str, Any]]:
    """The rendered definition of `server` in `holder`'s manifest as it is now;
    None when the holder is not registered, has no manifest or no longer
    declares it. A manifest that does not load refuses, naming the holder."""
    project = next((p for p in projects or [] if p.get("name") == holder), None) or _registered(holder)
    if project is None:
        return None
    try:
        spec = manifest_mod.load(project, projects)
    except (ManifestError, OSError) as e:
        raise GeneratorError(f"the manifest of {holder}, which also declares the MCP server {server}, does not "
                             f"load ({e}); fix it first") from None
    found = next((s for s in (spec.mcp_servers if spec else []) if s.name == server), None)
    return render_server(found) if found else None


def _shared_servers(name: str, servers: Dict[str, Any], entries: Dict[str, Any], prev: Dict[str, Any],
                    projects) -> Dict[str, Any]:
    """The other generated projects' entries as they will be recorded after
    `use name` (copies). A server `name` declares that another project also
    holds with a different recorded definition is checked against every
    holder's manifest as it is now: a holder that still declares it must agree
    with `name`'s definition (else refuse, naming it) and has its recorded hash
    updated; a holder that no longer declares it stops holding it, and its
    claims move into `prev` so the entries are rewritten as `name`'s."""
    rest = {n: json.loads(json.dumps(e)) for n, e in entries.items() if n != name}
    for server, entry in servers.items():
        digest = _entry_sha(entry)
        holders = [n for n in sorted(rest) if server in ((rest[n].get("mcp_json") or {}).get("servers") or {})]
        if all(rest[h]["mcp_json"]["servers"][server] == digest for h in holders):
            continue                    # no change, or no other holder: nothing to agree on
        for holder in holders:
            now = _declared(holder, server, projects)
            if now is not None and _entry_sha(now) != digest:
                raise GeneratorError(f"{name} declares the MCP server {server} differently from {holder}'s "
                                     f"manifest; give {holder} the same definition in its manifest first, "
                                     f"then run simplex project use {name} again")
            held = rest[holder]
            if now is not None:
                held["mcp_json"]["servers"][server] = digest
                continue
            del held["mcp_json"]["servers"][server]          # no longer declared: not held any more
            prev["servers"].setdefault(server, digest)
            enabled = (held.get("settings_local") or {}).get("enabledMcpjsonServers") or []
            if server in enabled:
                enabled.remove(server)
                if server not in prev["enabled"]:
                    prev["enabled"].append(server)
    return rest


# ── applying ──────────────────────────────────────────────────────────────────

def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _apply(prev: Dict[str, Any], plan: _Plan, new_record: Dict[str, Any],
           set_setting: Callable[[], Any]) -> None:
    """Remove the outputs `prev` lists, write the planned ones and the record, then
    call set_setting(). Every step pushes its inverse; any exception runs them in
    reverse and re-raises. When an inverse fails too, the backup folder is kept
    (with the bytes a failed restore could not write back) and a GeneratorError
    names what was not restored and where the backup is."""
    undo: List[tuple] = []          # (what, inverse, bytes to keep in the backup when it fails)
    backup = BRAIN_ROOT / BACKUP_DIR / _stamp()
    record_path = Path(generated.GENERATED_JSON)
    try:
        # .mcp.json and settings.local.json: their bytes before this run come back on undo
        for rel in (MCP_JSON, SETTINGS_LOCAL):
            path = BRAIN_ROOT / rel
            before = _read_bytes(path)
            undo.append((f"restore {rel}", lambda path=path, before=before: _restore_bytes(path, before),
                         (rel, before)))
        # the previous outputs, moved aside
        for rel in list(prev["files"]) + list(prev["dirs"]):
            src = BRAIN_ROOT / rel
            if not (src.exists() or src.is_symlink()):
                continue
            dst = backup / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            _replace(src, dst)
            undo.append((f"move back {rel}", lambda src=src, dst=dst: _replace(dst, src), None))
        # the new outputs
        for rel, data in plan.files.items():
            path = BRAIN_ROOT / rel
            undo.append((f"remove {rel}", lambda path=path: _remove(path), None))
            _atomic_write(path, data)
        for rel, files in plan.dirs.items():
            path = BRAIN_ROOT / rel
            undo.append((f"remove {rel}", lambda path=path: _remove(path), None))
            _write_tree(path, files)
        # the JSON files: unchanged content is not rewritten; None is a file the generator removes
        for rel, data in ((MCP_JSON, plan.mcp), (SETTINGS_LOCAL, plan.settings)):
            if rel in plan.untouched:
                continue
            path = BRAIN_ROOT / rel
            current = _json_object(path, rel)
            if data is None:
                if current is not None:
                    path.unlink()
            elif data != current:
                _atomic_write(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        before = _read_bytes(record_path)
        undo.append(("restore database/generated.json", lambda: _restore_bytes(record_path, before),
                     ("generated.json", before)))
        _atomic_write(record_path, _record_bytes(new_record))
        set_setting()
    except BaseException as error:
        failed = _undo(undo, backup)
        if failed:
            kept = (f"The previous outputs are kept in {backup}; restore them by hand" if backup.exists()
                    else "Put them right by hand")
            raise GeneratorError(
                f"{type(error).__name__}: {error}; putting the previous state back also failed: "
                f"could not {'; could not '.join(failed)}. {kept}, then run simplex doctor") from error
        shutil.rmtree(backup, ignore_errors=True)
        _prune_backup_root()
        raise
    shutil.rmtree(backup, ignore_errors=True)
    _prune_backup_root()


def _undo(undo: List[tuple], backup: Path) -> List[str]:
    """Run the inverses in reverse; return what could not be put back. A failed
    restore of a JSON file or the record leaves its old bytes in the backup
    folder (a file that did not exist leaves nothing)."""
    failed: List[str] = []
    for what, inverse, keep in reversed(undo):
        try:
            inverse()
        except Exception as e:
            note = f"{what} ({type(e).__name__}: {e})"
            if keep is not None and keep[1] is not None:
                try:
                    target = backup / keep[0]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(keep[1])
                    note += f", its old content is {target}"
                except OSError:
                    note += ", its old content could not be saved"
            failed.append(note)
    return failed


def _prune_backup_root() -> None:
    """Remove database/generated-backup/ when nothing is left in it."""
    try:
        (BRAIN_ROOT / BACKUP_DIR).rmdir()
    except OSError:
        pass


# ── the lock (R3) ─────────────────────────────────────────────────────────────

def lock_path() -> Path:
    """database/generated.lock, beside the record."""
    return Path(generated.GENERATED_JSON).with_suffix(".lock")


def _process_alive(pid: int) -> bool:
    """Whether process `pid` still runs. Never signals it: os.kill on Windows
    would end the process, so Windows asks OpenProcess instead."""
    if pid <= 0:
        return False
    if _WINDOWS:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5                  # ERROR_ACCESS_DENIED: it exists
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259                             # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _holder(path: Path, raw: bytes) -> Tuple[Optional[int], str, float]:
    """(pid, start time as written, age in seconds) of a lock file's holder; a
    file that cannot be parsed has no pid and ages by its modification time."""
    pid, started, age = None, "unknown", None
    try:
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict):
            if type(data.get("pid")) is int:
                pid = data["pid"]
            if isinstance(data.get("started"), str):
                started = data["started"]
                when = datetime.fromisoformat(started)
                age = (datetime.now(timezone.utc) - when).total_seconds()
    except (ValueError, TypeError, UnicodeDecodeError):
        pass
    if age is None:
        try:
            age = time.time() - path.stat().st_mtime
        except OSError:
            age = 0.0
    return pid, started, age


def _take_over(path: Path, raw: bytes) -> str:
    """Move a stale lock aside: "taken" when this run moved the file it read,
    "gone" when it was gone already (another run moved it: try again, no
    takeover to report), "lost" when it is no longer the file that was read
    (another run took it over first), which is then put back."""
    aside = path.with_name(f"{path.name}.stale.{os.getpid()}")
    try:
        os.replace(path, aside)
    except FileNotFoundError:
        return "gone"
    if aside.read_bytes() != raw:
        try:
            os.link(aside, path)        # put back unless a third run holds the lock by now
            aside.unlink()
        except FileExistsError:
            aside.unlink()
        except OSError:                 # no hard links on this file system
            os.replace(aside, path)
        return "lost"
    aside.unlink()
    return "taken"


@contextlib.contextmanager
def _lock():
    """Hold database/generated.lock for the whole run; yields the WARN lines of
    a stale lock taken over. A lock held by a live process, or younger than
    LOCK_STALE_SECONDS, refuses with GeneratorError. Released in finally."""
    path = lock_path()
    mine = json.dumps({"pid": os.getpid(),
                       "started": datetime.now(timezone.utc).isoformat(timespec="seconds")}).encode("utf-8")
    warnings: List[str] = []
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            raw = _read_bytes(path)
            if raw is None and attempt < 2:
                continue                # released between the two calls: try again
            pid, started, age = _holder(path, raw or b"")
            alive = pid is not None and _process_alive(pid)
            who = f"process {pid}" if pid is not None else "an unknown process"
            if attempt < 2 and age > LOCK_STALE_SECONDS and not alive:
                taken = _take_over(path, raw or b"")
                if taken == "taken":
                    warnings.append(f"WARN took over the stale lock {path} of {who}, started {started}: "
                                    "that process is gone")
                if taken != "lost":
                    continue
            raise GeneratorError(f"another simplex project use or clean is running: {path} is held by {who}, "
                                 f"started {started}; wait for it to finish, or remove the file if that "
                                 "process is gone") from None
        with os.fdopen(fd, "wb") as f:
            f.write(mine)
        break
    else:
        raise GeneratorError(f"cannot take the lock {path}; run it again")
    try:
        yield warnings
    finally:
        try:
            if path.read_bytes() == mine:
                path.unlink()
        except OSError:
            pass


# ── the per-clone exclude block (R4) ──────────────────────────────────────────

def _git_dir() -> Tuple[Optional[Path], List[str]]:
    """The brain clone's (common) git folder: .git itself, or for a worktree
    (.git is a file) what git rev-parse --git-common-dir names. None with no
    .git at all (not a clone), or with a WARN line when git cannot say."""
    dotgit = BRAIN_ROOT / ".git"
    if dotgit.is_dir():
        return dotgit, []
    if not dotgit.exists():
        return None, []
    skipped = "the per-clone exclude block (.git/info/exclude) was not written"
    try:
        r = subprocess.run(["git", "-C", str(BRAIN_ROOT), "-c", "core.fsmonitor=false", "rev-parse",
                            "--git-common-dir"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, [f"WARN .git is a file and git rev-parse failed ({type(e).__name__}); {skipped}"]
    out = r.stdout.strip()
    if r.returncode != 0 or not out:
        lines = (r.stderr or "").strip().splitlines()
        why = lines[0].strip() if lines else f"git exited {r.returncode}"
        return None, [f"WARN .git is a file and git rev-parse --git-common-dir failed ({why}); {skipped}"]
    return BRAIN_ROOT / out, []         # a relative answer is relative to BRAIN_ROOT; an absolute one stays


def _exclude_text(text: str) -> str:
    """`text` with the marked block written once: an existing block rewritten
    in place, else appended; no other line changes."""
    nl = "\r\n" if "\r\n" in text else "\n"
    block = [EXCLUDE_BEGIN + nl] + [p + nl for p in EXCLUDE_PATTERNS] + [EXCLUDE_END + nl]
    lines = text.splitlines(keepends=True)
    bare = [line.rstrip("\r\n") for line in lines]
    if EXCLUDE_BEGIN not in bare:
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += nl
        return "".join(lines + block)
    start = bare.index(EXCLUDE_BEGIN)
    if EXCLUDE_END in bare[start:]:
        end = start + bare[start:].index(EXCLUDE_END)
    else:                               # an end marker lost: the block is its own pattern lines
        end = start
        while end + 1 < len(bare) and bare[end + 1] in EXCLUDE_PATTERNS:
            end += 1
    return "".join(lines[:start] + block + lines[end + 1:])


def _exclude_block() -> List[str]:
    """Make sure the brain clone's .git/info/exclude holds EXCLUDE_PATTERNS as
    one marked block, before any output is written: an old brain branch whose
    .gitignore lacks them still never stages a generated file. Skipped outside a
    git clone. Returns WARN lines; raises GeneratorError when it cannot write."""
    git_dir, warnings = _git_dir()
    if git_dir is None:
        return warnings
    path = git_dir / "info" / "exclude"
    try:
        raw = _read_bytes(path)
        text = raw.decode("utf-8", "surrogateescape") if raw else ""
        data = _exclude_text(text).encode("utf-8", "surrogateescape")
        if data != raw:
            _atomic_write(path, data)
    except OSError as e:
        raise GeneratorError(f"cannot write the generated paths into {path} ({type(e).__name__}: {e})") from None
    return warnings


# ── recent sessions (design item 5) ───────────────────────────────────────────

def _utc(text) -> Optional[str]:
    """`YYYY-MM-DD HH:MM:SS` from a hooks.db time (SQLite's CURRENT_TIMESTAMP or
    the stamp's session_start, both UTC), None when it is not one."""
    if not isinstance(text, str):
        return None
    text = text.strip().replace("T", " ")[:19]
    try:
        datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return text


def _recent_sessions(projects: List[str]) -> Tuple[List[str], List[str]]:
    """(WARN lines, REFUSED lines), one of each per project in `projects` that a
    session of it was seen in the last RECENT_HOURS hours: its SessionStart
    stamp (fastcheck's hooks.db, hook_session_state) and the session's latest
    hooks.db event. A Hermes (SIMP-D1-260) or Antigravity (SIMP-D1-341) session
    with a project record counts for the project its record names instead of
    its stamp's (a `follow` row: its parent's, read as fastcheck.hermes_answer
    / agy_answer reads it), last seen at the latest of the record's `at`, its
    row's updated_at, the stamp and the latest event. Read-only; a hooks.db
    that cannot be read (a failed query, a stamp that is not a JSON object, a
    Hermes or Antigravity record of neither shape, a loop or a sixth link) is
    one line of each. The one place that decides a project is in use: clean()
    refuses on the REFUSED lines and, confirmed, prints the WARN lines."""
    db = fastcheck.HOOKS_DB
    if not projects or not os.path.isfile(db):
        return [], []
    since = (datetime.now(timezone.utc) - timedelta(hours=RECENT_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    seen: Dict[str, Tuple[str, Optional[str]]] = {}          # session -> (project, last seen)
    try:
        conn = connect_db(fastcheck.sqlite_uri(db), uri=True)
        try:
            rows = conn.execute("SELECT session_id, state, updated_at FROM hook_session_state WHERE hook = ?",
                                (fastcheck.STAMP_HOOK,)).fetchall()
            stamps: Dict[str, Tuple[Any, List[str]]] = {}      # session -> (its project, its times)
            for session, state, updated in rows:
                try:
                    data = json.loads(state)
                except (TypeError, ValueError):
                    data = None
                if not isinstance(data, dict):      # its project is unknown: fail closed
                    raise ValueError(f"the stamp of session {session} is not a JSON object")
                stamps[session] = (data.get("project"),
                                   [t for t in (_utc(data.get("session_start")), _utc(updated)) if t])
            owners: Dict[str, Tuple[Any, List[str]]] = dict(stamps)
            for hook_name, chain_fn, label in (
                (fastcheck.AGY_PROJECT_HOOK, fastcheck._agy_chain, "Antigravity"),
                (fastcheck.HERMES_PROJECT_HOOK, fastcheck._hermes_chain, "Hermes"),
            ):
                records = conn.execute("SELECT session_id, state, updated_at FROM hook_session_state WHERE hook = ?",
                                       (hook_name,)).fetchall()
                for session, state, updated in records:
                    status, value = chain_fn(conn, session)
                    if status == "unreadable":          # its project is unknown: fail closed
                        raise ValueError(f"the project record of {label} session {session} cannot be read")
                    if status == "none":                # the parent it follows has no record: its stamp
                        value = (stamps.get(value) or (None, []))[0]
                    try:
                        at = json.loads(state).get("at")
                    except (TypeError, ValueError, AttributeError):
                        at = None
                    times = stamps.get(session, (None, []))[1] + [t for t in (_utc(at), _utc(updated)) if t]
                    owners[session] = (value, times)
            for session, (project, times) in owners.items():
                if project in projects:
                    seen[session] = (project, max(times) if times else None)
            if seen:
                # hook_events is made with hook_session_state (hook_state's one schema):
                # a failure here is an unreadable hooks.db, never a reason to trust the stamps alone
                events = conn.execute("SELECT session_id, MAX(created_at) FROM hook_events "
                                      "WHERE created_at >= ? GROUP BY session_id", (since,)).fetchall()
                for session, latest in events:
                    latest = _utc(latest)
                    if session in seen and latest and (seen[session][1] is None or latest > seen[session][1]):
                        seen[session] = (seen[session][0], latest)
        finally:
            conn.close()
    except (sqlite3.Error, ValueError) as e:
        why = (f"hooks.db cannot be read ({type(e).__name__}: {e}); whether a session of "
               f"{', '.join(projects)} is running is not known")
        return [f"WARN {why}"], [f"REFUSED nothing was removed: {why}"]
    last: Dict[str, str] = {}
    for project, when in seen.values():
        if when and when >= since and when > last.get(project, ""):
            last[project] = when
    in_use = [p for p in projects if p in last]
    return ([f"WARN a session of {p} was active in the last {RECENT_HOURS} hours (last seen {last[p]} UTC); "
             f"it loses {p}'s agents and skills until simplex project use {p} runs again" for p in in_use],
            [f"REFUSED nothing was removed: a session of {p} was active in the last {RECENT_HOURS} hours "
             f"(last seen {last[p]} UTC); it would lose {p}'s agents and skills" for p in in_use])


# ── use and clean ─────────────────────────────────────────────────────────────

def use(project: Dict[str, Any], set_setting: Callable[[], Any],
        projects: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """Generate or refresh `project`'s outputs beside every other generated
    project's, record them and call set_setting() last. Returns WARN lines.
    Raises GeneratorError or ManifestError before any write when the plan fails
    (or the lock is held); a later failure puts everything back and re-raises.
    A project with no manifest loses its outputs and its record entry."""
    with _lock() as warnings:
        record = read_record()
        spec, plan, prev, entries = _plan_use(project, record, projects)
        name = project["name"]
        if spec is not None:
            entries[name] = {
                "project": name,
                "manifest": str(spec.manifest),
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "sources_sha256": sources_sha(spec),
                "files": {rel: _sha(data) for rel, data in plan.files.items()},
                "dirs": {rel: _tree_sha(files) for rel, files in plan.dirs.items()},
                "mcp_json": {"servers": {n: _entry_sha(e) for n, e in plan.servers.items()}},
                "settings_local": {"enabledMcpjsonServers": plan.added_servers,
                                   "enabledPlugins": plan.added_plugins},
            }
        new_record = {
            "version": generated.RECORD_VERSION,
            "projects": {**record["projects"], name: {"edit_tools": plan.edit_tools,
                                                      "read_only_actions": plan.read_only_actions}},
            "generated": dict(sorted(entries.items())),
            "shared": _new_shared(record["shared"], plan),
        }
        warnings += _exclude_block()
        _apply(prev, plan, new_record, set_setting)
        return warnings + plan.warnings


def clean(name: Optional[str] = None, all: bool = False,
          confirmed: Optional[str] = None) -> Tuple[List[str], List[str]]:
    """Remove `name`'s generated outputs and record entry, or every project's
    with all=True; a shared .mcp.json / settings.local.json entry goes only when
    no remaining generated project declares it. Returns (the projects removed,
    sorted; WARN lines, a session of a removed project seen in the last 24 hours
    first). A name with nothing generated removes nothing and writes nothing.
    While a session of a project to remove was seen in the last 24 hours, or
    hooks.db cannot be read, raises InUseError before any write unless
    `confirmed` carries the user's words (SIMP-D1-259). The same lock and undo
    rule as use(); the setting is never touched."""
    if not all and not name:
        raise ValueError("clean() needs a project name or all=True")
    with _lock() as warnings:
        record = read_record()
        entries = record["generated"]
        removed = sorted(entries) if all else [n for n in (name,) if n in entries]
        if not removed:
            return [], warnings
        recent, refused = _recent_sessions(removed)
        if refused and not (confirmed or "").strip():
            raise InUseError(refused)
        warnings += recent
        prev = _merged(entries[n] for n in removed)
        rest = {n: e for n, e in entries.items() if n not in removed}
        plan = _Plan()
        _plan_json(plan, prev, _merged(rest.values()), record["shared"], {}, [])
        new_record = {"version": generated.RECORD_VERSION, "projects": record["projects"],
                      "generated": rest, "shared": _new_shared(record["shared"], plan)}
        _apply(prev, plan, new_record, lambda: None)
        return removed, warnings + plan.warnings


# ── checking ──────────────────────────────────────────────────────────────────

def _registered(name: str) -> Optional[Dict[str, Any]]:
    import project_resolver
    return next((p for p in project_resolver.get_all_projects() if p.get("name") == name), None)


def check(project_name: Optional[str]) -> List[str]:
    """Differences between the record and reality, one plain line each; empty
    when everything matches. Never raises."""
    try:
        return _check(project_name)
    except Exception as e:
        return [f"generation record check failed: {type(e).__name__}: {e}"]


def _check(project_name: Optional[str]) -> List[str]:
    try:
        record = read_record()
    except GeneratorError as e:
        return [str(e)]
    entries = record["generated"]
    lines: List[str] = []
    if project_name and project_name not in entries:
        named = ", ".join(sorted(entries))
        lines.append(f"the generation record names {named or 'no project'}, not {project_name}; "
                     f"run simplex project use {project_name}")
    names = [project_name] if project_name in entries else sorted(entries)
    for name in names:
        lines.extend(_check_entry_files(entries[name]))
    return lines


def _check_entry_files(active: Dict[str, Any]) -> List[str]:
    """The differences of one generated entry from its manifest and the files."""
    lines: List[str] = []
    name = active["project"]
    rerun = f"run simplex project use {name} again"
    project = _registered(name)
    if project is None:
        lines.append(f"{name} is not a registered project")
    else:
        try:
            current = sources_sha(manifest_mod.load(project))
        except (ManifestError, OSError) as e:
            current = None
            lines.append(f"{name}'s manifest: {e}")
        if current is not None and current != active.get("sources_sha256"):
            lines.append(f"manifest or its files changed since simplex project use {name}; run it again")
    for rel, digest in (active.get("files") or {}).items():
        path = BRAIN_ROOT / rel
        if not path.is_file():
            lines.append(f"{rel} is missing; {rerun}")
        elif _sha(path.read_bytes()) != digest:
            lines.append(f"{rel} was changed since it was generated; {rerun}")
    for rel, digest in (active.get("dirs") or {}).items():
        path = BRAIN_ROOT / rel
        if not path.is_dir():
            lines.append(f"{rel} is missing; {rerun}")
        elif _tree_sha(_read_tree(path)) != digest:
            lines.append(f"{rel} was changed since it was generated; {rerun}")
    servers = (active.get("mcp_json") or {}).get("servers") or {}
    if servers:
        try:
            mcp = _json_object(BRAIN_ROOT / MCP_JSON, MCP_JSON) or {}
        except GeneratorError as e:
            mcp = {}
            lines.append(str(e))
        current = mcp.get("mcpServers") if isinstance(mcp.get("mcpServers"), dict) else {}
        for server, digest in servers.items():
            if server not in current:
                lines.append(f"{MCP_JSON} has no server {server}; Claude Code may have rewritten the file; {rerun}")
            elif _entry_sha(current[server]) != digest:
                lines.append(f"{MCP_JSON} server {server} was changed since it was generated; {rerun}")
    local = active.get("settings_local") or {}
    if any(local.get(k) for k in SETTINGS_KEYS):
        try:
            settings = _json_object(BRAIN_ROOT / SETTINGS_LOCAL, SETTINGS_LOCAL) or {}
        except GeneratorError as e:
            settings = {}
            lines.append(str(e))
        enabled = settings.get("enabledMcpjsonServers")
        enabled = enabled if isinstance(enabled, list) else []
        plugins = settings.get("enabledPlugins")
        plugins = plugins if isinstance(plugins, dict) else {}
        for server in local.get("enabledMcpjsonServers") or []:
            if server not in enabled:
                lines.append(f"{SETTINGS_LOCAL} has no enabledMcpjsonServers entry {server}; "
                             f"Claude Code may have rewritten the file; {rerun}")
        for plugin in local.get("enabledPlugins") or []:
            if plugins.get(plugin) is not True:
                lines.append(f"{SETTINGS_LOCAL} has no enabledPlugins entry {plugin}; "
                             f"Claude Code may have rewritten the file; {rerun}")
    return lines
