"""
Tool: Generation record, read side (project layer spec 5.1 and 7, SIMP-D2-177)
Purpose: The MCP tools a project's manifest marks as edits (`mcp_servers.*.edits`),
         as full Claude Code tool names, from the generation record
         database/generated.json that `simplex project use` writes (plan step C8):

             {"version": 1, "projects": {"<name>": {"edit_tools": ["mcp__<server>__<tool>", ...]}}}

         The list is kept per project name and never removed by a later switch,
         so a session reads its own stamped project's list.

Standard library only and no brain imports: the ticket gate and evidence
capture import this on every MCP tool call. Never raises.
"""

import json
from pathlib import Path

# generated.py lives at src/utils/agent_skills/project_relay/; four parents up is the repo root.
GENERATED_JSON = Path(__file__).resolve().parents[4] / "database" / "generated.json"
RECORD_VERSION = 1


def edit_tools(project_name) -> frozenset:
    """The full tool names the record lists as edits for `project_name`. An
    empty set when the file is missing or unreadable, its version is not
    RECORD_VERSION, or it has no entry for the project."""
    try:
        data = json.loads(GENERATED_JSON.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or type(data.get("version")) is not int \
                or data["version"] != RECORD_VERSION:
            return frozenset()
        projects = data.get("projects")
        entry = projects.get(project_name) if isinstance(projects, dict) else None
        tools = entry.get("edit_tools") if isinstance(entry, dict) else None
        if not isinstance(tools, list):
            return frozenset()
        return frozenset(t for t in tools if isinstance(t, str) and t)
    except Exception:
        return frozenset()
