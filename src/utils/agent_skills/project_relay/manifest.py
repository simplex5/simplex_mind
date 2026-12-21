"""
Tool: Project manifest, full validation (project layer spec 2, 3, 3.4-3.10; SIMP-D2-179)
Purpose: Loads and checks the whole manifest of one project for the generator
         (plan step C8): the hooks part through core.validate (the relay's own
         check), then systems, roles, procedures, mcp_servers, uses, requires and
         claude_code. Agent-neutral: it reads files and returns a Spec; the
         Claude Code writer is generator.py.

    unknown keys    a top-level key the spec does not name is refused (the relay
                    stays lenient, ruling 7)
    paths           relative to the project root and inside the project folder
                    (symlinks followed); `systems:` is relative to the manifest's
                    folder
    roles           front matter name + description; mapping keys are agent
                    fences (claude_code kept, others ignored); any other scalar or
                    list key is refused: it belongs under claude_code: (ruling 6)
    procedures      a folder with SKILL.md; any symlink or junction inside it is refused
    uses            <owner>/<name> takes every kind of that name in the owner's
                    manifest, loaded with its own uses: ignored (ruling 8)

Standard library plus PyYAML only; never imports the memory package.
"""

import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from project_relay import core
from project_relay.core import ManifestError

DEFAULT_SYSTEMS = "simplex-systems.md"
BOM = chr(0xFEFF)    # a UTF-8 byte-order mark, as read
TOP_KEYS = frozenset({"version", "systems", "hooks", "python", "programs", "roles", "procedures",
                      "uses", "mcp_servers", "requires", "claude_code"})
SERVER_KEYS = frozenset({"url", "command", "env", "edits", "read_only"})
AGENT_FENCE = "claude_code"
_SLUG_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_SERVER_RE = re.compile(r"[A-Za-z0-9_-]+")
_FENCE_KEY_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
# Size variants of a role (spec 3.4, SIMP-D1-200): claude_code.sizes maps s/m/l to
# exactly these keys, each a string; the generator writes one agent file per size.
SIZES_KEY = "sizes"
SIZE_NAMES = ("s", "m", "l")
SIZE_FIELDS = ("model", "effort")
# The track sentence leading each sized variant's description, as the brain's own
# -s/-m/-l agents (.claude/agents/implementer-*.md) carry it, so Claude Code can
# tell the sizes apart.
SIZE_TRACKS = {
    "s": "S track (small, fully specified work, no design choice).",
    "m": "M track (one coherent change built in one go).",
    "l": "L track (large or risky work - migrations, several parts, more than one repo).",
}
# Windows reparse tags of a symlink and a junction (stat.IO_REPARSE_TAG_SYMLINK / _MOUNT_POINT);
# other reparse points (app execution aliases, OneDrive placeholders, dedup) are ordinary files.
_LINK_TAGS = (getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
              getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003))
# Front matter: `---` on the first line, YAML, `---` on a line of its own; the body is the rest, unchanged.
FRONT_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|\Z)", re.S | re.M)


@dataclass
class Role:
    name: str
    description: str
    claude_code: Dict[str, Any]
    body: str
    source: Path
    owner: str


@dataclass
class Procedure:
    name: str
    source: Path
    owner: str


@dataclass
class McpServer:
    name: str
    url: Optional[str] = None
    command: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    edits: List[str] = field(default_factory=list)
    # tool (one of `edits`) -> the values of its `action` argument that only read (spec 3.7)
    read_only: Dict[str, List[str]] = field(default_factory=dict)
    owner: str = ""


@dataclass
class Requires:
    skills: List[str] = field(default_factory=list)
    programs: List[str] = field(default_factory=list)


@dataclass
class Spec:
    project: str
    root: Path
    manifest: Path
    hooks: core.Manifest
    systems: Path
    roles: List[Role] = field(default_factory=list)
    procedures: List[Procedure] = field(default_factory=list)
    mcp_servers: List[McpServer] = field(default_factory=list)
    requires: Requires = field(default_factory=Requires)
    plugins: List[str] = field(default_factory=list)
    # Every file the generated output depends on, keyed "<owner>:<path relative to the
    # owner's folder>" (the key and the bytes go into the record's sources hash).
    sources: Dict[str, Path] = field(default_factory=dict)


# ── helpers ───────────────────────────────────────────────────────────────────

def _parse(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise ManifestError(f"{path.name} unreadable: {type(e).__name__}") from None


def _inside(root: Path, value, where: str) -> Path:
    """`value` (a path relative to `root`) resolved, symlinks followed; it must
    lie inside `root`."""
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{where}: must be a path")
    resolved = (root / Path(value).expanduser()).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ManifestError(f"{where}: {value} is outside the project folder")
    return resolved


def _source_key(owner: str, root: Path, path: Path) -> str:
    return f"{owner}:{path.resolve().relative_to(root.resolve()).as_posix()}"


def front_matter(text: str, where: str):
    """(front matter mapping, match) of a Markdown file's text."""
    match = FRONT_RE.match(text.lstrip(BOM))
    if not match:
        raise ManifestError(f"{where}: no front matter (--- YAML ---)")
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        raise ManifestError(f"{where}: front matter unreadable") from None
    if not isinstance(data, dict):
        raise ManifestError(f"{where}: front matter is not a mapping")
    return data, match


def _name_and_description(data: dict, where: str):
    name, description = data.get("name"), data.get("description")
    if not isinstance(name, str) or not _SLUG_RE.fullmatch(name):
        raise ManifestError(f"{where}: name must be a slug (a-z, 0-9, -, _)")
    if not isinstance(description, str) or not description.strip():
        raise ManifestError(f"{where}: description is required")
    return name, description


def _names(value, where: str) -> List[str]:
    value = value or []
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ManifestError(f"{where}: must be a list of names")
    return list(value)


def _is_link(path: str) -> bool:
    """A symlink or, on Windows, a junction: os.path.islink does not see a
    junction, and os.walk descends into it before Python 3.12. Matched by
    reparse tag, as Python 3.11's shutil.rmtree does."""
    if os.path.islink(path):
        return True
    try:
        return getattr(os.lstat(path), "st_reparse_tag", 0) in _LINK_TAGS
    except OSError:
        return False


# ── the parts ─────────────────────────────────────────────────────────────────

def _systems(data: dict, root: Path, manifest: Path) -> Path:
    """`systems:` relative to the manifest's folder (spec 3.10), inside the
    project folder; default simplex-systems.md beside the manifest."""
    value = data.get("systems", DEFAULT_SYSTEMS)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError("systems: must be a path")
    path = Path(os.path.normpath(str(manifest.parent / Path(value).expanduser())))
    if not path.resolve().is_relative_to(root.resolve()):
        raise ManifestError(f"systems: {value} is outside the project folder")
    return path


def _roles(data: dict, root: Path, owner: str, sources: Dict[str, Path]) -> List[Role]:
    entries = data.get("roles") or []
    if not isinstance(entries, list):
        raise ManifestError("roles: must be a list of paths")
    roles: List[Role] = []
    for i, value in enumerate(entries):
        where = f"roles[{i}]"
        path = _inside(root, value, where)
        if not path.is_file():
            raise ManifestError(f"{where}: {value} is not a file")
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise ManifestError(f"{where}: {value} unreadable: {type(e).__name__}") from None
        meta, match = front_matter(text, where)
        name, description = _name_and_description(meta, where)
        fence: Dict[str, Any] = {}
        for key, val in meta.items():
            if key in ("name", "description"):
                continue
            if key == AGENT_FENCE:
                if not isinstance(val, dict):
                    raise ManifestError(f"{where}: {AGENT_FENCE}: must be a mapping")
                fence = _check_fence(val, where, value)
            elif not isinstance(val, dict):     # another agent's fence is a mapping and is ignored
                raise ManifestError(f"{where}: {key} belongs under {AGENT_FENCE}:")
        if any(r.name == name for r in roles):
            raise ManifestError(f"{where}: duplicate role name {name}")
        body = text.lstrip(BOM)[match.end():]
        roles.append(Role(name=name, description=description, claude_code=fence, body=body,
                          source=path, owner=owner))
        sources[_source_key(owner, root, path)] = path
    return roles


def _check_fence(fence: dict, where: str, source: str) -> Dict[str, Any]:
    """A role's claude_code: fields go into Claude Code's front matter as
    `key: value`, a list comma-joined: each value is a scalar or a list of
    scalars; name and description are the generator's. The one mapping
    allowed is `sizes:` (spec 3.4), checked by _check_sizes; its refusals
    name the role file (`source`, as the manifest lists it)."""
    for key, val in fence.items():
        if not isinstance(key, str) or not _FENCE_KEY_RE.fullmatch(key):
            raise ManifestError(f"{where}: {AGENT_FENCE}.{key} is not a plain key")
        if key in ("name", "description"):
            raise ManifestError(f"{where}: {AGENT_FENCE}.{key} is set by the generator")
        if key == SIZES_KEY:
            _check_sizes(val, f"{where}: {source}")
            continue
        items = val if isinstance(val, list) else [val]
        if not all(v is None or isinstance(v, (str, int, float, bool)) for v in items):
            raise ManifestError(f"{where}: {AGENT_FENCE}.{key} must be a value or a list of values")
    return dict(fence)


def _check_sizes(sizes, where: str) -> None:
    """claude_code.sizes: one entry per size the role serves (s, m, l; at least
    one), each a mapping of exactly model and effort, both strings."""
    at = f"{where}: {AGENT_FENCE}.{SIZES_KEY}"
    if not isinstance(sizes, dict) or not sizes:
        raise ManifestError(f"{at} must be a mapping of {', '.join(SIZE_NAMES)} "
                            f"(at least one) to {{model, effort}}")
    for size, spec in sizes.items():
        if size not in SIZE_NAMES:
            raise ManifestError(f"{at}.{size} is not a size (use {', '.join(SIZE_NAMES)})")
        if not isinstance(spec, dict):
            raise ManifestError(f"{at}.{size} must be a mapping of model and effort")
        unknown = sorted(set(map(str, spec)) - set(SIZE_FIELDS))
        if unknown:
            raise ManifestError(f"{at}.{size}: unknown key {', '.join(unknown)} "
                                f"(only model and effort)")
        for field_name in SIZE_FIELDS:
            value = spec.get(field_name)
            if not isinstance(value, str) or not value.strip():
                raise ManifestError(f"{at}.{size}.{field_name} is required and must be a string")


def agent_names(role: Role) -> List[tuple]:
    """(agent name, size) of each agent file a role generates: one per size
    in s, m, l order when it declares sizes (`<role>-<size>`), else the role's
    own name with size None."""
    sizes = role.claude_code.get(SIZES_KEY) or {}
    if not sizes:
        return [(role.name, None)]
    return [(f"{role.name}-{size}", size) for size in SIZE_NAMES if size in sizes]


def _procedures(data: dict, root: Path, owner: str, sources: Dict[str, Path]) -> List[Procedure]:
    entries = data.get("procedures") or []
    if not isinstance(entries, list):
        raise ManifestError("procedures: must be a list of folders")
    procedures: List[Procedure] = []
    for i, value in enumerate(entries):
        where = f"procedures[{i}]"
        folder = _inside(root, value, where)
        if _is_link(str(root / Path(value).expanduser())):
            raise ManifestError(f"{where}: {value} is a symlink")
        if not folder.is_dir():
            raise ManifestError(f"{where}: {value} is not a folder")
        files: List[Path] = []
        for dirpath, dirnames, filenames in os.walk(folder, followlinks=False):
            for entry in sorted(dirnames) + sorted(filenames):
                full = os.path.join(dirpath, entry)
                if _is_link(full):
                    rel = Path(full).relative_to(folder).as_posix()
                    raise ManifestError(f"{where}: {value} holds a symlink: {rel}")
            files.extend(Path(dirpath) / f for f in filenames)
        skill = folder / "SKILL.md"
        if "SKILL.md" not in os.listdir(folder) or not skill.is_file():     # exact case on every OS
            raise ManifestError(f"{where}: {value} has no SKILL.md")
        try:
            text = skill.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError) as e:
            raise ManifestError(f"{where}: SKILL.md unreadable: {type(e).__name__}") from None
        name, _ = _name_and_description(front_matter(text, f"{where} SKILL.md")[0], f"{where} SKILL.md")
        if any(p.name == name for p in procedures):
            raise ManifestError(f"{where}: duplicate procedure name {name}")
        procedures.append(Procedure(name=name, source=folder, owner=owner))
        for path in sorted(files):
            sources[_source_key(owner, root, path)] = path
    return procedures


def _mcp_servers(data: dict, owner: str) -> List[McpServer]:
    entries = data.get("mcp_servers") or {}
    if not isinstance(entries, dict):
        raise ManifestError("mcp_servers: must be a mapping of server names")
    servers: List[McpServer] = []
    for name, spec in entries.items():
        if not isinstance(name, str) or not _SERVER_RE.fullmatch(name):
            raise ManifestError(f"mcp_servers.{name}: name must use A-Z, a-z, 0-9, -, _")
        where = f"mcp_servers.{name}"
        if not isinstance(spec, dict):
            raise ManifestError(f"{where}: must be a mapping")
        unknown = sorted(set(map(str, spec)) - SERVER_KEYS)
        if unknown:
            raise ManifestError(f"{where}: unknown key {', '.join(unknown)}")
        url, command, env = spec.get("url"), spec.get("command"), spec.get("env")
        if (url is None) == (command is None):
            raise ManifestError(f"{where}: give exactly one of url: or command:")
        server = McpServer(name=name, owner=owner)
        if url is not None:
            if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                raise ManifestError(f"{where}: url must be an http:// or https:// address")
            if env is not None:
                raise ManifestError(f"{where}: env: is for command: servers")
            server.url = url
        else:
            if not isinstance(command, list) or not command or \
                    not all(isinstance(c, str) and c for c in command):
                raise ManifestError(f"{where}: command must be a non-empty list of strings")
            if env is not None and (not isinstance(env, dict) or not all(
                    isinstance(k, str) and isinstance(v, str) for k, v in env.items())):
                raise ManifestError(f"{where}: env must map names to strings")
            server.command = list(command)
            server.env = dict(env) if env is not None else None
        edits = spec.get("edits") or []
        if not isinstance(edits, list) or not all(
                isinstance(t, str) and _SERVER_RE.fullmatch(t) and not t.startswith("mcp__") for t in edits):
            raise ManifestError(f"{where}: edits must list tool names (no mcp__ prefix)")
        server.edits = list(edits)
        server.read_only = _read_only(spec.get("read_only"), server.edits, where)
        servers.append(server)
    return servers


def _read_only(value, edits: List[str], where: str) -> Dict[str, List[str]]:
    """`read_only:` of one server: a mapping of a tool named in its `edits:` to
    the non-empty list of the values of that tool's `action` argument that only
    read (spec 3.7)."""
    value = value or {}
    if not isinstance(value, dict):
        raise ManifestError(f"{where}: read_only must map tool names to lists of actions")
    read_only: Dict[str, List[str]] = {}
    for tool, actions in value.items():
        if not isinstance(tool, str) or not _SERVER_RE.fullmatch(tool) or tool.startswith("mcp__"):
            raise ManifestError(f"{where}: read_only must name tools (no mcp__ prefix)")
        if tool not in edits:
            raise ManifestError(f"{where}: read_only.{tool} is not in edits:")
        if not isinstance(actions, list) or not actions or not all(isinstance(a, str) and a for a in actions):
            raise ManifestError(f"{where}: read_only.{tool} must be a non-empty list of action names")
        read_only[tool] = list(actions)
    return read_only


def _requires(data: dict) -> Requires:
    value = data.get("requires") or {}
    if not isinstance(value, dict):
        raise ManifestError("requires: must be a mapping")
    unknown = sorted(set(map(str, value)) - {"skills", "programs"})
    if unknown:
        raise ManifestError(f"requires: unknown key {', '.join(unknown)}")
    return Requires(skills=_names(value.get("skills"), "requires.skills"),
                    programs=_names(value.get("programs"), "requires.programs"))


def _plugins(data: dict) -> List[str]:
    value = data.get(AGENT_FENCE) or {}
    if not isinstance(value, dict):
        raise ManifestError(f"{AGENT_FENCE}: must be a mapping")
    unknown = sorted(set(map(str, value)) - {"enabled_plugins"})
    if unknown:
        raise ManifestError(f"{AGENT_FENCE}: unknown key {', '.join(unknown)}")
    plugins = value.get("enabled_plugins") or []
    if not isinstance(plugins, list):
        raise ManifestError(f"{AGENT_FENCE}.enabled_plugins: must be a list")
    for i, plugin in enumerate(plugins):
        parts = plugin.split("@") if isinstance(plugin, str) else []
        if len(parts) != 2 or not all(p.strip() for p in parts):
            raise ManifestError(f"{AGENT_FENCE}.enabled_plugins[{i}]: must be plugin@marketplace")
    return list(plugins)


def _uses(data: dict, spec: Spec, projects: List[Dict[str, Any]]) -> None:
    """Add every item `uses:` names to `spec`, kept with its owner's source paths."""
    entries = data.get("uses") or []
    if not isinstance(entries, list):
        raise ManifestError("uses: must be a list of <owner>/<name>")
    by_name = {p.get("name"): p for p in projects}
    owners: Dict[str, Spec] = {}
    for i, value in enumerate(entries):
        where = f"uses[{i}]"
        parts = value.split("/") if isinstance(value, str) else []
        if len(parts) != 2 or not all(parts):
            raise ManifestError(f"{where}: must be <owner>/<name>")
        owner_name, name = parts
        if owner_name == spec.project:
            raise ManifestError(f"{where}: {value} names the project itself")
        if owner_name not in owners:
            owner = by_name.get(owner_name)
            if owner is None:
                raise ManifestError(f"{where}: owner {owner_name} is not a registered project")
            try:
                loaded = _load(owner, projects, with_uses=False)
            except ManifestError as e:
                raise ManifestError(f"{where}: {owner_name}'s manifest: {e}") from None
            if loaded is None:
                raise ManifestError(f"{where}: owner {owner_name} has no manifest")
            owners[owner_name] = loaded
        owner_spec = owners[owner_name]
        found = False
        for kind, own, theirs in (("role", spec.roles, owner_spec.roles),
                                  ("procedure", spec.procedures, owner_spec.procedures),
                                  ("mcp server", spec.mcp_servers, owner_spec.mcp_servers)):
            for item in theirs:
                if item.name != name:
                    continue
                found = True
                if any(o.name == name for o in own):
                    raise ManifestError(f"{where}: {value}: the project already has a {kind} {name}")
                own.append(item)
        if not found:
            raise ManifestError(f"{where}: {value} not found in {owner_name}'s manifest")
        spec.sources[_source_key(owner_name, owner_spec.root, owner_spec.manifest)] = owner_spec.manifest
        for role in owner_spec.roles:
            if role.name == name:
                spec.sources[_source_key(owner_name, owner_spec.root, role.source)] = role.source
        for proc in owner_spec.procedures:
            if proc.name == name:
                prefix = _source_key(owner_name, owner_spec.root, proc.source) + "/"
                spec.sources.update({k: v for k, v in owner_spec.sources.items() if k.startswith(prefix)})


# ── entry points ──────────────────────────────────────────────────────────────

def _load(project: Dict[str, Any], projects: List[Dict[str, Any]], with_uses: bool) -> Optional[Spec]:
    path = core.manifest_path(project)
    if path is None:
        return None
    data = _parse(path)
    root = core._root(project)
    hooks = core.validate(data, root)         # mapping, version, hooks, python:, programs:
    unknown = sorted(set(map(str, data)) - TOP_KEYS)
    if unknown:
        raise ManifestError(f"unknown key {', '.join(unknown)}")
    name = project["name"]
    spec = Spec(project=name, root=root, manifest=path, hooks=hooks, systems=_systems(data, root, path))
    spec.sources[_source_key(name, root, path)] = path
    spec.roles = _roles(data, root, name, spec.sources)
    spec.procedures = _procedures(data, root, name, spec.sources)
    spec.mcp_servers = _mcp_servers(data, name)
    spec.requires = _requires(data)
    spec.plugins = _plugins(data)
    if with_uses:
        _uses(data, spec, projects)
    return spec


def load(project: Dict[str, Any], projects: Optional[List[Dict[str, Any]]] = None) -> Optional[Spec]:
    """The whole checked manifest of `project` (a resolver project dict), or
    None when it has no manifest. `projects` is every registered project dict,
    for `uses:` (default: project_resolver.get_all_projects()). Raises
    ManifestError naming the key on any error."""
    if projects is None:
        import project_resolver
        projects = project_resolver.get_all_projects()
    return _load(project, projects, with_uses=True)


def systems_path(project: Dict[str, Any]) -> Path:
    """The project's systems file (spec 3.10), whether or not it exists: the
    manifest's `systems:`, or simplex-systems.md beside the manifest, or in the
    project root when there is no manifest. Reads only `systems:`; raises
    ManifestError for an unreadable manifest or a path outside the folder."""
    path = core.manifest_path(project)
    root = core._root(project)
    if path is None:
        return root / DEFAULT_SYSTEMS
    data = _parse(path)
    if not isinstance(data, dict):
        raise ManifestError("not a YAML mapping")
    return _systems(data, root, path)
