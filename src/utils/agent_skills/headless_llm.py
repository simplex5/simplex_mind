"""Shared configurable headless LLM CLI backend (SIMP-D1-331).

Decouples optional spending tools (distiller, recall_eval judge, agent_bench)
from hardcoded `claude -p` invocations so machines running Antigravity CLI
(`agy`), Hermes Agent (`hermes`), or Codex (`codex`) can run them without
Claude Code installed.

Backend selection order:
  1. Explicit `backend` argument (`--backend auto|claude|agy|hermes|codex`)
  2. `SIMPLEX_HEADLESS_BACKEND` environment variable
  3. `headless_backend` key in `database/config.json`
  4. `"auto"` — tries candidates in order on PATH (`claude`, `agy`, `hermes`, `codex`)
"""

import json
import os
import shutil
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

BACKENDS: Tuple[str, ...] = ("claude", "agy", "hermes", "codex")
AGENT_BACKENDS: Tuple[str, ...] = ("claude", "agy", "hermes")
ENV_VAR = "SIMPLEX_HEADLESS_BACKEND"
CONFIG_KEY = "headless_backend"
BUDGET_EXCEEDED = "error_max_budget_usd"


def _config_backend(config_path: Optional[Path] = None) -> Optional[str]:
    path = config_path if config_path is not None else (REPO_ROOT / "database" / "config.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    val = data.get(CONFIG_KEY)
    return val.strip().lower() if isinstance(val, str) and val.strip() else None


def configured_backend(explicit: Optional[str] = None,
                       candidates: Sequence[str] = BACKENDS,
                       config_path: Optional[Path] = None) -> str:
    """Resolve the requested backend name ('auto' or one of `candidates`)."""
    raw = (explicit or "").strip().lower()
    if not raw:
        raw = (os.environ.get(ENV_VAR) or "").strip().lower()
    if not raw:
        raw = _config_backend(config_path=config_path) or "auto"
    allowed = ("auto", *candidates)
    if raw not in allowed:
        raise ValueError(f"unsupported headless backend {raw!r}; expected one of {', '.join(allowed)}")
    return raw


def resolve_backend(backend: Optional[str] = None,
                    candidates: Sequence[str] = BACKENDS,
                    which: Callable[[str], Optional[str]] = shutil.which,
                    config_path: Optional[Path] = None) -> Tuple[Optional[str], Optional[str], str]:
    """Return `(resolved_name, executable_path, requested_setting)`.

    When no matching CLI is found on PATH, returns `(None, None, requested_setting)`
    for `'auto'` or `(requested_setting, None, requested_setting)` for an explicit
    backend.
    """
    requested = configured_backend(backend, candidates=candidates, config_path=config_path)
    if requested != "auto":
        exe = which(requested)
        return requested, exe, requested
    for name in candidates:
        exe = which(name)
        if exe:
            return name, exe, requested
    return None, None, requested


def missing_backend_message(requested: str, candidates: Sequence[str] = BACKENDS) -> str:
    if requested != "auto":
        return f"{requested} CLI not found on PATH"
    return (f"headless LLM CLI not found on PATH (tried: {', '.join(candidates)}; "
            f"install one or set --backend / {ENV_VAR})")


def build_prompt_cmd(backend: str, exe: str, *, model: Optional[str] = None,
                     effort: Optional[str] = None, max_budget_usd: Optional[float] = None,
                     no_tools: bool = False) -> list:
    """Build a non-interactive prompt-on-stdin CLI command for `backend`."""
    if backend == "claude":
        cmd = [exe, "-p", "--no-session-persistence", "--output-format", "json"]
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--effort", effort]
        if max_budget_usd is not None:
            cmd += ["--max-budget-usd", f"{max_budget_usd:.2f}"]
        if no_tools:
            cmd += ["--tools", ""]
        return cmd
    if backend == "agy":
        cmd = [exe, "-p", "--output-format", "json", "--disable-slash-commands"]
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--effort", effort]
        if no_tools:
            cmd += ["--mode", "plan"]
        return cmd
    if backend == "hermes":
        cmd = [exe, "chat", "--query-file", "-", "--oneshot", "-Q"]
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--reasoning", effort]
        if no_tools:
            cmd += ["--toolsets", ""]
        return cmd
    if backend == "codex":
        cmd = [exe, "exec", "-"]
        if model:
            cmd += ["--model", model]
        return cmd
    raise ValueError(f"unsupported headless backend {backend!r}")


def build_bench_cmd(backend: str, exe: str, *, agent: str, model: str, effort: str,
                    budget: float, child_settings: str) -> list:
    """Build a tool-enabled headless agent benchmark command for `backend`."""
    if backend == "claude":
        return [exe, "-p", "--agent", agent, "--model", model, "--effort", effort,
                "--output-format", "stream-json", "--verbose", "--no-session-persistence",
                "--max-budget-usd", str(budget), "--permission-mode", "bypassPermissions",
                "--setting-sources", "project", "--settings", child_settings, "--strict-mcp-config"]
    if backend == "agy":
        return [exe, "-p", "--agent", agent, "--model", model, "--effort", effort,
                "--output-format", "stream-json", "--dangerously-skip-permissions"]
    if backend == "hermes":
        return [exe, "chat", "--query-file", "-", "--oneshot", "-Q",
                "--format", "stream-json", "--model", model, "--reasoning", effort, "--yolo"]
    raise ValueError(f"unsupported agent benchmark backend {backend!r}")


def envelope_error(stdout: str, stderr: str, returncode: int, backend: str = "claude") -> str:
    """Human-readable failure from a headless CLI run."""
    try:
        env = json.loads((stdout or "").strip())
        if isinstance(env, dict):
            return (f"{backend} exited {returncode} ({env.get('terminal_reason') or 'error'}): "
                    f"{str(env.get('result') or env.get('error') or '').strip()[:300]}")
    except (json.JSONDecodeError, ValueError):
        pass
    return f"{backend} exited {returncode}: {(stderr or stdout or '').strip()[:300]}"


def parse_prompt_output(backend: str, stdout: str, stderr: str, returncode: int) -> dict:
    """Normalize stdout/stderr/returncode into {'reply', 'cost_usd', 'error', 'budget_exceeded'}."""
    outer = (stdout or "").strip()
    envelope = {}
    if backend in ("claude", "agy"):
        try:
            parsed = json.loads(outer)
            if isinstance(parsed, dict):
                envelope = parsed
        except ValueError:
            envelope = {}
    cost = envelope.get("total_cost_usd")
    cost = float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None
    if returncode != 0 or envelope.get("is_error"):
        return {
            "reply": None,
            "cost_usd": cost,
            "error": envelope_error(outer, stderr, returncode, backend=backend),
            "budget_exceeded": envelope.get("subtype") == BUDGET_EXCEEDED,
        }
    reply = envelope.get("result") if envelope and "result" in envelope else outer
    return {
        "reply": reply if isinstance(reply, str) else json.dumps(reply),
        "cost_usd": cost,
        "error": None,
        "budget_exceeded": False,
    }
