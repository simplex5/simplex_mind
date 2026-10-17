"""GET /api/projects: every registered project, the brain first, then by name.

    [{name, path, prefix, branch, active, checklists_enabled, path_exists}]

From project_resolver.get_all_projects(), get_active_project() and checklists_enabled(name).
"""

from pathlib import Path

from server.app import Request, register
from server.routes.common import answers, fresh_resolver, projects_in_order


def project_rows(pr) -> list[dict]:
    active = pr.get_active_project()
    active_name = active["name"] if active else None
    return [{
        "name": p["name"],
        "path": p["path"],
        "prefix": p["ticket_prefix"],
        "branch": p.get("branch"),
        "active": p["name"] == active_name,
        "checklists_enabled": pr.checklists_enabled(p["name"]),
        "path_exists": Path(p["path"]).is_dir(),
    } for p in projects_in_order(pr)]


@answers
def list_projects(req: Request) -> tuple[int, list]:
    return 200, project_rows(fresh_resolver())


register("GET", "/api/projects", list_projects)
