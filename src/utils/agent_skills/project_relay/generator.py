"""
Tool: Project generator, the Claude Code writer and the generation record (project layer spec 7; SIMP-D2-179)
Purpose: Turns the active project's manifest into the files Claude Code reads in
         the brain folder and records exactly what it wrote, so the next switch
         removes those and nothing of the user's:

    roles       -> .claude/agents/<project>--<name>.md
    procedures  -> .claude/skills/<project>--<name>/ (SKILL.md's name: rewritten)
    mcp_servers -> .mcp.json mcpServers + enabledMcpjsonServers in .claude/settings.local.json
    plugins     -> enabledPlugins in .claude/settings.local.json
    edits:      -> projects.<name>.edit_tools in the record (read by generated.py)

    record      database/generated.json: {"version": 1, "projects": {...}, "active": {...} | null}
    use         plan (validate, render, collisions: no write on any error), apply with
                an undo list (the previous outputs moved to database/generated-backup/
                <UTC>/ first), write the record, call set_setting() last; any failure
                runs the undo list and re-raises (ruling 4)
    added only  a user's existing enabledMcpjsonServers / enabledPlugins entry is left
                and not recorded; an existing agent file, skill folder or .mcp.json
                server not in the record refuses (ruling 3)

Never edits ~/.claude.json; a same-named server there is a WARN line (ruling 9).
Standard library plus PyYAML only (through manifest.py).
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import yaml

from project_relay import generated
from project_relay import manifest as manifest_mod
from project_relay.core import ManifestError

# generator.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
BRAIN_ROOT = Path(__file__).resolve().parents[4]
HOME = Path.home()

AGENTS_DIR = ".claude/agents"
SKILLS_DIR = ".claude/skills"
MCP_JSON = ".mcp.json"
SETTINGS_LOCAL = ".claude/settings.local.json"
BACKUP_DIR = "database/generated-backup"
MCP_KEYS = ("mcpServers",)
SETTINGS_KEYS = ("enabledMcpjsonServers", "enabledPlugins")
# The only paths a record may name: anything else is damage, so a record can never
# make the generator remove a user's file.
_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*--[A-Za-z0-9_.-]+"
_AGENT_RE = re.compile(r"\.claude/agents/" + _NAME + r"\.md")
_SKILL_RE = re.compile(r"\.claude/skills/" + _NAME)
_SERVER_RE = re.compile(r"[A-Za-z0-9_-]+")
_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_NAME_LINE_RE = re.compile(r"^name:[^\r\n]*", re.M)
_WINDOWS = os.name == "nt"
_REPLACE_TRIES = 10         # os.replace retries on Windows, 0.1 s apart (Claude Code may hold the file)


class GeneratorError(Exception):
    """The generator refuses; nothing was written (or everything was put back)."""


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

def _empty_record() -> Dict[str, Any]:
    return {"version": generated.RECORD_VERSION, "projects": {}, "active": None}


def _damaged(why: str) -> GeneratorError:
    return GeneratorError(f"database/generated.json is damaged ({why}); move it aside and run "
                          "simplex project use again, then remove what it listed by hand")


def _check_active(active) -> None:
    if not isinstance(active, dict):
        raise _damaged("active is not an object")
    if not isinstance(active.get("project"), str) or not _PROJECT_RE.fullmatch(active["project"]):
        raise _damaged("active.project is not a project name")
    for key, pattern in (("files", _AGENT_RE), ("dirs", _SKILL_RE)):
        entries = active.get(key, {})
        if not isinstance(entries, dict):
            raise _damaged(f"active.{key} is not an object")
        for rel, digest in entries.items():
            if not isinstance(rel, str) or not pattern.fullmatch(rel) or not isinstance(digest, str):
                raise _damaged(f"active.{key} names {rel!r}, not a generated path")
    mcp = active.get("mcp_json", {})
    servers = mcp.get("servers", {}) if isinstance(mcp, dict) else None
    if not isinstance(servers, dict) or not all(
            isinstance(n, str) and _SERVER_RE.fullmatch(n) and isinstance(d, str) for n, d in servers.items()):
        raise _damaged("active.mcp_json is not a list of server names")
    local = active.get("settings_local", {})
    if not isinstance(local, dict):
        raise _damaged("active.settings_local is not an object")
    for key in SETTINGS_KEYS:
        names = local.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
            raise _damaged(f"active.settings_local.{key} is not a list of names")


def read_record() -> Dict[str, Any]:
    """The generation record; an empty one when the file is missing. Raises
    GeneratorError when it is damaged."""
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
    if type(data.get("version")) is not int or data["version"] != generated.RECORD_VERSION:
        raise _damaged(f"version {data.get('version')!r}")
    projects = data.get("projects", {})
    if not isinstance(projects, dict) or not all(isinstance(v, dict) for v in projects.values()):
        raise _damaged("projects is not an object of project entries")
    data["projects"] = projects
    if data.get("active") is not None:
        _check_active(data["active"])
    else:
        data["active"] = None
    return data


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


def render_agent(project: str, role) -> bytes:
    """The Claude Code agent file of one role: name, description, the role's
    claude_code: keys in their order (a list comma-joined), then the body."""
    lines = ["---", f"name: {project}--{role.name}", f"description: {_scalar(role.description)}"]
    for key, value in role.claude_code.items():
        if isinstance(value, list):
            value = ", ".join("" if v is None else str(v) for v in value)
        lines.append(f"{key}: {_scalar(value)}")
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
    """Everything `use` / `clear` will change, computed before the first write."""

    def __init__(self):
        self.files: Dict[str, bytes] = {}
        self.dirs: Dict[str, Dict[str, bytes]] = {}
        self.servers: Dict[str, Dict[str, Any]] = {}
        self.edit_tools: List[str] = []
        self.warnings: List[str] = []
        self.mcp: Optional[Dict[str, Any]] = None             # the new .mcp.json, None = absent
        self.mcp_created = False
        self.settings: Optional[Dict[str, Any]] = None
        self.settings_created = False
        self.added_servers: List[str] = []
        self.added_plugins: List[str] = []
        self.untouched: set = set()      # JSON files neither read nor written (nothing to do in them)


def _prev(record) -> Dict[str, Any]:
    active = record.get("active") or {}
    return {
        "files": dict(active.get("files") or {}),
        "dirs": dict(active.get("dirs") or {}),
        "servers": dict((active.get("mcp_json") or {}).get("servers") or {}),
        "mcp_created": bool((active.get("mcp_json") or {}).get("created")),
        "enabled": list((active.get("settings_local") or {}).get("enabledMcpjsonServers") or []),
        "plugins": list((active.get("settings_local") or {}).get("enabledPlugins") or []),
        "settings_created": bool((active.get("settings_local") or {}).get("created")),
    }


def _plan_json(plan: _Plan, prev: Dict[str, Any], servers: Dict[str, Any], plugins: List[str]) -> None:
    """The new .mcp.json and settings.local.json: the previous record's keys
    removed, the new ones added; a key the user already had is left and not
    recorded. A file the previous record and the plan have nothing for is not
    read at all (plan.untouched), so a user's broken file never blocks a switch
    or --clear that would not change it."""
    if prev["servers"] or servers:
        _plan_mcp(plan, prev, servers)
    else:
        plan.untouched.add(MCP_JSON)
    if prev["enabled"] or prev["plugins"] or servers or plugins:
        _plan_settings(plan, prev, servers, plugins)
    else:
        plan.untouched.add(SETTINGS_LOCAL)


def _plan_mcp(plan: _Plan, prev: Dict[str, Any], servers: Dict[str, Any]) -> None:
    original = _json_object(BRAIN_ROOT / MCP_JSON, MCP_JSON)
    mcp = json.loads(json.dumps(original or {}))
    current = mcp.get("mcpServers", {})
    if not isinstance(current, dict):
        raise GeneratorError(f"{MCP_JSON} mcpServers is not an object; fix it first")
    for name in prev["servers"]:
        current.pop(name, None)
    _set_key(mcp, "mcpServers", current, original)
    # A file the generator created stays the generator's while it holds nothing else.
    plan.mcp_created = original is None or (prev["mcp_created"] and _only_empty(mcp, MCP_KEYS))
    for name in servers:
        if name in current:
            raise GeneratorError(f"{MCP_JSON} already has a server {name} that simplex did not write; "
                                 "remove it or rename the manifest's server")
    current.update(servers)
    _set_key(mcp, "mcpServers", current, original)
    plan.mcp = None if plan.mcp_created and not servers else mcp


def _plan_settings(plan: _Plan, prev: Dict[str, Any], servers: Dict[str, Any], plugins: List[str]) -> None:
    original = _json_object(BRAIN_ROOT / SETTINGS_LOCAL, SETTINGS_LOCAL)
    settings = json.loads(json.dumps(original or {}))
    enabled = settings.get("enabledMcpjsonServers", [])
    enabled_plugins = settings.get("enabledPlugins", {})
    if not isinstance(enabled, list):
        raise GeneratorError(f"{SETTINGS_LOCAL} enabledMcpjsonServers is not a list; fix it first")
    if not isinstance(enabled_plugins, dict):
        raise GeneratorError(f"{SETTINGS_LOCAL} enabledPlugins is not an object; fix it first")
    enabled = [n for n in enabled if n not in prev["enabled"]]
    for name in prev["plugins"]:
        enabled_plugins.pop(name, None)
    _set_key(settings, "enabledMcpjsonServers", enabled, original)
    _set_key(settings, "enabledPlugins", enabled_plugins, original)
    plan.settings_created = original is None or (prev["settings_created"] and _only_empty(settings, SETTINGS_KEYS))
    for name in servers:
        if name not in enabled:
            enabled.append(name)
            plan.added_servers.append(name)
    for plugin in plugins:
        if plugin in enabled_plugins:
            if enabled_plugins[plugin] is False:
                plan.warnings.append(f"WARN plugin {plugin} is disabled in {SETTINGS_LOCAL}; left as it is")
            continue
        enabled_plugins[plugin] = True
        plan.added_plugins.append(plugin)
    _set_key(settings, "enabledMcpjsonServers", enabled, original)
    _set_key(settings, "enabledPlugins", enabled_plugins, original)
    added = plan.added_servers or plan.added_plugins
    plan.settings = None if plan.settings_created and not added else settings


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
        if not (HOME / ".claude" / "skills" / name / "SKILL.md").is_file():     # a skill holds SKILL.md (SIMP-D2-184)
            plan.warnings.append(f"WARN required skill {name} not found")
    for name in spec.requires.programs:
        if not shutil.which(name):
            plan.warnings.append(f"WARN required program {name} not found")


def _plan_use(project: Dict[str, Any], record, projects) -> tuple:
    name = project.get("name")
    if not isinstance(name, str) or not _PROJECT_RE.fullmatch(name):
        raise GeneratorError(f"project name {name!r} cannot name generated files")
    spec = manifest_mod.load(project, projects)
    prev = _prev(record)
    plan = _Plan()
    if spec is not None:
        for role in spec.roles:
            plan.files[f"{AGENTS_DIR}/{name}--{role.name}.md"] = render_agent(name, role)
        for procedure in spec.procedures:
            plan.dirs[f"{SKILLS_DIR}/{name}--{procedure.name}"] = render_procedure(name, procedure)
        for server in spec.mcp_servers:
            plan.servers[server.name] = render_server(server)
        plan.edit_tools = sorted({f"mcp__{s.name}__{t}" for s in spec.mcp_servers for t in s.edits})
    for rel in list(plan.files) + list(plan.dirs):
        if not (_AGENT_RE.fullmatch(rel) or _SKILL_RE.fullmatch(rel)):
            raise GeneratorError(f"{rel} is not a generated path")
        if (BRAIN_ROOT / rel).exists() and rel not in prev["files"] and rel not in prev["dirs"]:
            raise GeneratorError(f"{rel} already exists and simplex did not write it; "
                                 "remove or rename it first")
    _plan_json(plan, prev, plan.servers, spec.plugins if spec else [])
    if spec is not None:
        _warnings(spec, plan)
    return spec, plan


# ── applying ──────────────────────────────────────────────────────────────────

def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _apply(prev: Dict[str, Any], plan: _Plan, new_record: Dict[str, Any],
           set_setting: Callable[[], Any]) -> None:
    """Remove the previous outputs, write the planned ones and the record, then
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


def use(project: Dict[str, Any], set_setting: Callable[[], Any],
        projects: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """Generate `project`'s outputs in place of the active ones, record them and
    call set_setting() last. Returns WARN lines. Raises GeneratorError or
    ManifestError before any write when the plan fails; a later failure puts
    everything back and re-raises."""
    record = read_record()
    prev = _prev(record)
    spec, plan = _plan_use(project, record, projects)
    name = project["name"]
    new_record = {
        "version": generated.RECORD_VERSION,
        "projects": {**record["projects"], name: {"edit_tools": plan.edit_tools}},
        "active": {
            "project": name,
            "manifest": str(spec.manifest) if spec else None,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sources_sha256": sources_sha(spec),
            "files": {rel: _sha(data) for rel, data in plan.files.items()},
            "dirs": {rel: _tree_sha(files) for rel, files in plan.dirs.items()},
            "mcp_json": {"created": plan.mcp_created,
                         "servers": {n: _entry_sha(e) for n, e in plan.servers.items()}},
            "settings_local": {"created": plan.settings_created,
                               "enabledMcpjsonServers": plan.added_servers,
                               "enabledPlugins": plan.added_plugins},
        },
    }
    _apply(prev, plan, new_record, set_setting)
    return plan.warnings


def clear(clear_setting: Callable[[], Any]) -> List[str]:
    """Remove the active outputs and their keys, set `active` to null, then call
    clear_setting() last; the same undo rule as use(). With no record file only
    clear_setting() runs."""
    if not Path(generated.GENERATED_JSON).exists():
        clear_setting()
        return []
    record = read_record()
    prev = _prev(record)
    plan = _Plan()
    _plan_json(plan, prev, {}, [])
    new_record = {"version": generated.RECORD_VERSION, "projects": record["projects"], "active": None}
    _apply(prev, plan, new_record, clear_setting)
    return plan.warnings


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
    active = record.get("active")
    lines: List[str] = []
    if project_name and (not active or active.get("project") != project_name):
        named = active.get("project") if active else None
        lines.append(f"the generation record names {named or 'no project'}, not {project_name}; "
                     f"run simplex project use {project_name}")
    if not active:
        return lines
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
