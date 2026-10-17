"""The P1 routes: health and the (still empty) project list. Importing this module registers them."""

from server import VERSION, brain
from server.app import Request, register


def health(req: Request) -> tuple[int, dict]:
    return 200, {"ok": True, "version": VERSION, "brain_root": str(brain.BRAIN_ROOT),
                 "brain_found": brain.brain_found()}


def projects(req: Request) -> tuple[int, list]:
    # DASH-D1-003 replaces this with the registered projects from the brain.
    return 200, []


register("GET", "/api/health", health)
register("GET", "/api/projects", projects)
