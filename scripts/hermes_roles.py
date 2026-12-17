"""
Thin CLI wrapper around `hermes_agents` to sync `.hermes/agents/*.md` from
`.claude/agents/*.md` and `.hermes/model_map.json` (SIMP-D1-249, SIMP-D1-319).

Usage (brain venv):
    venv/bin/python scripts/hermes_roles.py [--write] [--repo PATH]
    venv/bin/python scripts/hermes_roles.py --check [--repo PATH]
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_SKILLS_DIR = str(REPO_ROOT / "src" / "utils" / "agent_skills")
if _SKILLS_DIR not in sys.path:
    sys.path.insert(0, _SKILLS_DIR)

import hermes_agents  # noqa: E402
from hermes_agents import (  # noqa: E402
    BRAIN_ROLES as ROLES,
    HermesModelMapError as RenderError,
    main,
    sync_brain_agents,
)

__all__ = ["REPO_ROOT", "ROLES", "RenderError", "hermes_agents", "main", "sync_brain_agents"]


if __name__ == "__main__":
    sys.exit(main())
