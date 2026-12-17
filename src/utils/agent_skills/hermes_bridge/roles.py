"""
The brain's subagent roles under Hermes (SIMP-D1-249).

Claude Code reads a subagent's model, effort and instructions from
`.claude/agents/<type>.md`; Hermes has no roles of its own, so the brain keeps
one file per role in `.hermes/agents/<role>.md`: YAML frontmatter (`name`,
`description`, `model`, `provider`, `reasoning_effort`) and the role's
instructions as the body. `model` and `provider` stay empty until the user
picks a route per role: empty means the `delegation` default route.

Two callers, two processes: the `simplex` delegation provider
(`hermes_bridge/delegation/`) loads this file by path inside Hermes's own
Python, and the delegate_task adapter runs it in the brain's venv. So it uses
the standard library and PyYAML only, and imports nothing of the brain's.
"""

import re
from pathlib import Path

import yaml

ROLES_DIR = Path(".hermes") / "agents"
# A role name is a plain file stem: a brain role (lowercase words joined by
# hyphens), or a project's generated one, `<project>--<name>` as
# project_relay/generator.py names them. Anything else (a path, a dot file) is
# never a role.
ROLE_NAME_RE = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9_.-]*--)?[a-z0-9][a-z0-9_-]*$")
TEXT_KEYS = ("name", "description", "model", "provider", "reasoning_effort")


def roles_dir(repo) -> Path:
    return Path(repo) / ROLES_DIR


def role_names(repo) -> list:
    """The role names found in `<repo>/.hermes/agents/`, sorted; [] when the folder is missing."""
    try:
        paths = list(roles_dir(repo).glob("*.md"))
    except OSError:
        return []
    return sorted(p.stem for p in paths if ROLE_NAME_RE.match(p.stem))


def _split(text: str):
    """(frontmatter text, body) of a role file, or None when it has no frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:]).strip()
    return None


def load_role(repo, name):
    """One role: its frontmatter keys plus `body` and `path`, the five text keys
    always strings ("" when empty). None when `name` is not a role found by
    role_names(), or its file cannot be read, has no frontmatter, is not valid
    YAML, names another role, or gives a text key a value that is not text."""
    if not isinstance(name, str) or name not in role_names(repo):
        return None
    path = roles_dir(repo) / f"{name}.md"
    try:
        # utf-8-sig: a byte-order mark must not hide the frontmatter (as agent_guard reads it)
        parts = _split(path.read_text(encoding="utf-8-sig"))
        if parts is None:
            return None
        front = yaml.safe_load(parts[0]) if parts[0].strip() else {}
    except (OSError, ValueError, yaml.YAMLError):   # ValueError: not UTF-8
        return None
    if not isinstance(front, dict):
        return None
    role = {str(k): v for k, v in front.items()}
    for key in TEXT_KEYS:
        value = role.get(key)
        if value is None:
            role[key] = ""
        elif isinstance(value, str):
            role[key] = value.strip()
        else:
            return None
    if role["name"] and role["name"] != name:
        return None
    role["name"] = name
    role["body"] = parts[1]
    role["path"] = str(path)
    return role
