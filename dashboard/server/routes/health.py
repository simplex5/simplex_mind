"""GET /api/health (P1). Importing this module registers it."""

from server import VERSION, brain
from server.app import Request, register


def health(req: Request) -> tuple[int, dict]:
    return 200, {"ok": True, "version": VERSION, "brain_root": str(brain.BRAIN_ROOT),
                 "brain_found": brain.brain_found()}


register("GET", "/api/health", health)
