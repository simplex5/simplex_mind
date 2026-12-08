"""Where the simplex_mind brain lives, and how its modules become importable.

The server runs on simplex_mind's venv interpreter and imports the brain's tools by path
from <BRAIN_ROOT>/src/utils/agent_skills (e.g. `tickets.ticket_db`, `memory.memory_db`).
A route that needs brain code calls ensure_importable() first, then imports inside the handler.

    BRAIN_ROOT           the simplex_mind checkout this dashboard/ folder sits in (SIMP-D2-241): the
                         dashboard always runs on its own checkout's brain code, a worktree's on that
                         worktree's; SIMPLEX_MIND_ROOT is no longer read
    AGENT_SKILLS         <BRAIN_ROOT>/src/utils/agent_skills
    brain_found()        whether AGENT_SKILLS is a folder
    ensure_importable()  put AGENT_SKILLS first on sys.path, once; returns it
"""

import sys
import threading
from pathlib import Path

BRAIN_ROOT = Path(__file__).resolve().parents[2]
AGENT_SKILLS = BRAIN_ROOT / "src" / "utils" / "agent_skills"

_lock = threading.Lock()
_done = False


def brain_found() -> bool:
    return AGENT_SKILLS.is_dir()


def ensure_importable() -> Path:
    """Put the brain's agent_skills folder first on sys.path (once per process).

    Raises FileNotFoundError when the folder is missing, so a route that needs the brain
    fails with a 500 naming the path instead of an ImportError naming a module.
    """
    global _done
    with _lock:
        if _done:
            return AGENT_SKILLS
        if not brain_found():
            raise FileNotFoundError(f"simplex_mind not found: {AGENT_SKILLS} (the dashboard/ folder must sit inside simplex_mind)")
        path = str(AGENT_SKILLS)
        if path in sys.path:
            sys.path.remove(path)
        sys.path.insert(0, path)
        _done = True
        return AGENT_SKILLS
