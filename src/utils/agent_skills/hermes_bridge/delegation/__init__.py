"""
The `simplex` delegation provider for Hermes (SIMP-D1-249).

A Hermes user plugin (`kind: backend`), selected with `delegation.backend: simplex`.
It adds one task parameter to `delegate_task`, `agent`, whose values are the
brain's roles (`.hermes/agents/<role>.md`, read by `hermes_bridge/roles.py`):
- no `agent`: the default route, exactly as Hermes's bundled `default` provider
  builds it (the `delegation` section, else the parent's route);
- a known role: that route with the role's non-empty `model`, `provider` and
  `reasoning_effort` laid over it;
- an unknown or unreadable role: refused, naming the roles that can run.

It runs inside Hermes's own Python, installed as a link to this folder, so it
finds the checkout from its own resolved path and loads roles.py by path,
never through the brain's packages.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Mapping

from agent.delegation_provider import ROUTE_KEYS, DelegationProvider, DelegationRouteError

_HERE = Path(__file__).resolve().parent
REPO_ROOT = _HERE.parents[4]          # delegation -> hermes_bridge -> agent_skills -> utils -> src -> repo
ROLE_KEYS = ("model", "provider", "reasoning_effort")
AGENT_PARAMETER = "agent"             # `role` is reserved by Hermes core (RESERVED_TASK_PARAMETERS)


def _load_roles_module():
    spec = importlib.util.spec_from_file_location("simplex_hermes_roles", _HERE.parent / "roles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


roles = _load_roles_module()


def _default_route(config: Mapping[str, Any]) -> dict[str, Any]:
    # as plugins/delegation/default builds it: the delegation section has no speed tier
    return {k: v for k, v in config.items() if k != "service_tier"}


class SimplexDelegationProvider(DelegationProvider):
    """Route a task by the brain role it names."""

    repo = REPO_ROOT

    @property
    def name(self) -> str:
        return "simplex"

    @property
    def display_name(self) -> str:
        return "simplex_mind roles"

    @property
    def summary(self) -> str:
        return "A task names a brain role (agent: <role>) and runs on that role's model and effort."

    def task_parameters(self, config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        names = roles.role_names(self.repo)
        if not names:   # an empty enum allows no value: no roles, no parameter
            return {}
        return {AGENT_PARAMETER: {
            "type": "string",
            "enum": names,
            "description": "the brain role that runs this task (.hermes/agents/<role>.md)",
        }}

    def route_task(self, task: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
        route = _default_route(config)
        agent = task.get(AGENT_PARAMETER)
        if agent is None:
            return route
        role = roles.load_role(self.repo, agent)
        if role is None:
            valid = [n for n in roles.role_names(self.repo) if roles.load_role(self.repo, n) is not None]
            raise DelegationRouteError(
                f"Unknown or unreadable brain role {agent!r} (.hermes/agents/{agent}.md). "
                f"Set agent to one of: {', '.join(valid) or 'none (no readable role file)'}.")
        route.update({k: role[k] for k in ROLE_KEYS if k in ROUTE_KEYS and role[k]})
        return route


def register(ctx) -> None:
    ctx.register_delegation_provider(SimplexDelegationProvider())
