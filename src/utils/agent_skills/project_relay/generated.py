"""
Tool: Generation record, read side (project layer spec 5.1 and 7, SIMP-D2-177)
Purpose: The MCP tools a project's manifest marks as edits (`mcp_servers.*.edits`),
         as full Claude Code tool names, and the values of their `action`
         argument that only read (`mcp_servers.*.read_only`, plan step C13b), from
         the generation record database/generated.json that `simplex project use`
         writes (plan step C8):

             {"version": 2, "projects": {"<name>": {"edit_tools": ["mcp__<server>__<tool>", ...],
                                                   "read_only_actions": {"mcp__<server>__<tool>": [...]}}},
              "generated": {...}, "shared": {...}}

         A record written before C13b has no read_only_actions: it reads as none.

         The list is kept per project name and never removed by a later switch.
         Since plan step C12a several projects are generated side by side, and
         every session watches the edit tools of all of them (watched_edit_tools):
         a session that reaches another project's MCP editing tools is still
         gated and recorded. A version-1 record (from before C12a) has the same
         `projects` and is read too.

Standard library only and no brain imports: the ticket gate and evidence
capture import this on every MCP tool call. Never raises.
"""

import json
from pathlib import Path

# generated.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
GENERATED_JSON = Path(__file__).resolve().parents[4] / "database" / "generated.json"
RECORD_VERSION = 2
READ_VERSIONS = (1, 2)      # the versions whose `projects` this module reads


def _read():
    """The record as a dict, or None when it is missing, unreadable or of a
    version this module does not read."""
    data = json.loads(GENERATED_JSON.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or type(data.get("version")) is not int \
            or data["version"] not in READ_VERSIONS:
        return None
    return data


def _tools_of(data, project_name) -> frozenset:
    """`projects[project_name]["edit_tools"]` of a read record, the valid names only."""
    projects = data.get("projects")
    entry = projects.get(project_name) if isinstance(projects, dict) else None
    tools = entry.get("edit_tools") if isinstance(entry, dict) else None
    if not isinstance(tools, list):
        return frozenset()
    return frozenset(t for t in tools if isinstance(t, str) and t)


def _actions_of(data, project_name) -> dict:
    """`projects[project_name]["read_only_actions"]` of a read record: tool name
    -> frozenset of action names, the valid entries only."""
    projects = data.get("projects")
    entry = projects.get(project_name) if isinstance(projects, dict) else None
    actions = entry.get("read_only_actions") if isinstance(entry, dict) else None
    if not isinstance(actions, dict):
        return {}
    return {tool: frozenset(a for a in names if isinstance(a, str) and a)
            for tool, names in actions.items() if isinstance(tool, str) and tool and isinstance(names, list)}


def _watched_names(data, project_name) -> list:
    """The projects every session watches (plan step C12a, design item 4): every
    project in the record's `generated` map, plus `project_name` (None in branch
    mode); in a version-1 record the one generated project is the `active` entry's."""
    names = [project_name] if isinstance(project_name, str) and project_name else []
    entries = data.get("generated")
    if isinstance(entries, dict):
        names.extend(entries)
    active = data.get("active")
    if data["version"] == 1 and isinstance(active, dict) and isinstance(active.get("project"), str):
        names.append(active["project"])
    return names


def edit_tools(project_name) -> frozenset:
    """The full tool names the record lists as edits for `project_name`. An
    empty set when the file is missing or unreadable, its version is not one
    of READ_VERSIONS, or it has no entry for the project."""
    try:
        data = _read()
        return frozenset() if data is None else _tools_of(data, project_name)
    except Exception:
        return frozenset()


def watched_edit_tools(project_name=None) -> frozenset:
    """The edit tools every session watches (plan step C12a, design item 4): the
    union of the lists of every project in the record's `generated` map, plus
    `project_name`'s own list, so a session's own project still counts when its
    entry is gone (None in branch mode: the union alone). In a version-1 record
    the one generated project is the `active` entry's. An empty set when the
    file is missing or unreadable or of another version; a damaged part reads
    as empty and the rest still counts."""
    try:
        data = _read()
        if data is None:
            return frozenset()
        return frozenset().union(*(_tools_of(data, name) for name in _watched_names(data, project_name)))
    except Exception:
        return frozenset()


def read_only_actions(project_name) -> dict:
    """{full tool name: frozenset of the `action` values that only read} the
    record lists for `project_name`. Empty when the file is missing or
    unreadable, its version is not one of READ_VERSIONS, or the project has no
    entry or no read_only_actions (a record from before plan step C13b)."""
    try:
        data = _read()
        return {} if data is None else _actions_of(data, project_name)
    except Exception:
        return {}


def watched_read_only_actions(project_name=None) -> dict:
    """The read-only actions every session watches: the same projects as
    watched_edit_tools (every generated project plus `project_name`'s own);
    when two projects list the same tool, its actions are the union. Empty on
    any failure; a damaged part reads as empty and the rest still counts."""
    try:
        data = _read()
        if data is None:
            return {}
        merged: dict = {}
        for name in _watched_names(data, project_name):
            for tool, actions in _actions_of(data, name).items():
                merged[tool] = merged.get(tool, frozenset()) | actions
        return merged
    except Exception:
        return {}
