"""What the read routes share: the brain's modules, the error answers, query parsing, projects.

Brain modules are imported inside the handler, after brain.ensure_importable(), each under the
one spelling every route uses: `project_resolver`, `checklist_audit`, `tickets.ticket_db`,
`memory.memory_db`, `memory.memory_tree`, `memory.memory_recall`, `memory.session_digest`,
`memory.memory_write` (Notes' Save to memory, the memory writes of DASH-D1-034), `memory.distiller`
(the distiller's queue, DASH-D1-034), and `agent_usage` (server/spend.py, which loads
`conversation.conversation_db` with it).
(The brain loads some of them twice under a second, bare name; a test that redirects a
database path redirects every loaded copy.)

A handler wrapped in @answers raises Fail(status, error) for a refusal; it is sent as
{"error": error}.
"""

from functools import wraps
from pathlib import Path
from typing import Callable

from server import brain
from server.app import Request

LIMIT_MAX = 2000   # the most rows one list answer carries; `limit=0` (all) means this many


class Fail(Exception):
    def __init__(self, status: int, error: str):
        super().__init__(error)
        self.status = status
        self.error = error


def answers(handler: Callable[[Request], tuple[int, object]]) -> Callable[[Request], tuple[int, object]]:
    @wraps(handler)
    def run(req: Request) -> tuple[int, object]:
        try:
            return handler(req)
        except Fail as fail:
            return fail.status, {"error": fail.error}
    return run


def checked(result: dict, status: int = 400) -> dict:
    """A brain result dict, or Fail(status) with its error when it says success False."""
    if not result.get("success"):
        raise Fail(status, str(result.get("error") or "the brain refused the request"))
    return result


def int_param(query: dict, key: str, default: int) -> int:
    raw = (query.get(key) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise Fail(400, f"{key} must be a whole number, not '{raw}'") from None
    if value < 0:
        raise Fail(400, f"{key} must be 0 or more, not {value}")
    return value


def capped_limit(query: dict, default: int) -> int:
    """`limit`, with 0 (all) and anything above LIMIT_MAX both meaning LIMIT_MAX."""
    limit = int_param(query, "limit", default)
    return LIMIT_MAX if limit == 0 or limit > LIMIT_MAX else limit


# -- brain modules

def resolver():
    brain.ensure_importable()
    import project_resolver
    return project_resolver


def ticket_db():
    brain.ensure_importable()
    from tickets import ticket_db
    return ticket_db


def checklist_audit():
    brain.ensure_importable()
    import checklist_audit
    return checklist_audit


def memory_db():
    brain.ensure_importable()
    from memory import memory_db
    return memory_db


def memory_tree():
    brain.ensure_importable()
    from memory import memory_tree
    return memory_tree


def memory_recall():
    brain.ensure_importable()
    from memory import memory_recall
    return memory_recall


def session_digest():
    brain.ensure_importable()
    from memory import session_digest
    return session_digest


def memory_write():
    brain.ensure_importable()
    from memory import memory_write
    return memory_write


def distiller():
    brain.ensure_importable()
    from memory import distiller
    return distiller


# -- projects

def fresh_resolver():
    """project_resolver with projects.yaml and the brain's git branch read again.

    The resolver caches both for the life of the process (right for its one-shot CLIs); this
    server lives for days, so an edited projects.yaml or a `git checkout` in simplex_mind would
    otherwise never show. load_projects(refresh=True) is the resolver's own refresh; the branch
    cache has none, so it is reset to the resolver's own "not yet resolved" marker.
    """
    pr = resolver()
    pr.load_projects(refresh=True)
    pr._branch_cache = ...
    return pr


def projects_in_order(pr) -> list[dict]:
    """Every registered project, the brain (simplex_mind) first, then by name."""
    return sorted(pr.get_all_projects(), key=lambda p: (p["name"] != "simplex_mind", p["name"]))


BRAIN_PROJECT = "simplex_mind"   # also the memory scope of the brain's own entries (SIMP-D1-180)
YOU_SCOPE = "you"                # the memory scope of rules about how the user works, seen from every scope


def memory_scope_or_404(pr, scope) -> str:
    """A memory scope the user named: 'you' or a registered project (simplex_mind among them), 404
    for any other name. A project's memories are written under its own name (SIMP-D1-180)."""
    if not isinstance(scope, str) or not scope.strip():
        raise Fail(400, f"scope must be '{YOU_SCOPE}' or a project name")
    scope = scope.strip()
    if scope != YOU_SCOPE:
        project_or_404(pr, scope)
    return scope


def project_or_404(pr, name: str) -> dict:
    project = pr.get_project(name)
    if not project:
        raise Fail(404, f"unknown project '{name}'")
    return project


def has_tickets_db(pr, project: dict) -> bool:
    """Whether the project's tickets.db exists. ticket_db creates a missing one (and its folder)
    on connect, so a read is only made where the file is already there."""
    return Path(pr.get_ticket_db_path(project["name"])).is_file()
