"""Hook interpreter contract (SIMP-L3-003): every non-Windows hook command runs
the repo venv's python when it exists and falls back to python3 otherwise. Bare
python3 is system python on macOS — no requirements installed — so the Stop-hook
ingest crashed on `import yaml` and recall/digest silently lost fastembed."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VENV_PREFIX = r'P="${CLAUDE_PROJECT_DIR}/venv/bin/python"; [ -x "$P" ] || P=python3; "$P" '


def _commands():
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [h["command"] for groups in data["hooks"].values()
            for g in groups for h in g["hooks"]]


def _unix_arm(cmd):
    return cmd.split(";; *) ", 1)[1]


def test_every_unix_hook_prefers_venv():
    cmds = _commands()
    assert cmds
    for cmd in cmds:
        assert _unix_arm(cmd).startswith(VENV_PREFIX), cmd


def _hooks_running(script):
    """[(matcher, hook)] for every registration of a script."""
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [(g.get("matcher", ""), h) for groups in data["hooks"].values()
            for g in groups for h in g["hooks"] if script in h["command"]]


@pytest.mark.parametrize("module", ["push_guard", "pip_guard"])
def test_guard_matcher_names_every_gated_tool(module):
    """SIMP-D2-148: a tool in a guard's GATED_TOOLS the matcher does not name never
    reaches the guard (Monitor carried a shell command past both). pip_guard: SIMP-L3-062."""
    import importlib
    guard = importlib.import_module(module)
    (matcher, _), = _hooks_running(f"{module}.py")
    assert set(matcher.split("|")) == guard.GATED_TOOLS


@pytest.mark.parametrize("script", ["push_guard.py", "pip_guard.py", "pretooluse_gate.py", "protocol_gate.py"])
def test_gate_hooks_get_thirty_seconds(script):
    """Measured cancellations at the old limits: push_guard at 10 s (4x on 2026-09-27 — a
    timed-out deny hook lets the push through), pretooluse_gate at 16 s, protocol_gate at 15.5 s.
    pretooluse_gate is registered twice (the exact edit tools, and ^mcp__; SIMP-D2-177): both count."""
    registrations = _hooks_running(script)
    assert registrations
    for _, hook in registrations:
        assert hook["timeout"] >= 30


def test_no_hook_script_starts_with_a_shebang():
    """SIMP-D2-165: the Windows arm runs `py script.py`, and the py launcher follows a
    `#!/usr/bin/env python3` line to the Microsoft Store alias - the hook exits 49
    ("Python was not found") and never runs. agent_guard.py arrived with one."""
    import re
    scripts = sorted({m for cmd in _commands()
                      for m in re.findall(r"agent_skills/[\w/]+\.py", cmd)})
    assert scripts
    for rel in scripts:
        first = (ROOT / "src" / "utils" / rel).read_text(encoding="utf-8").splitlines()[0]
        assert not first.startswith("#!"), f"{rel} starts with {first!r}"


@pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="POSIX shell arm")
@pytest.mark.parametrize("with_venv", [True, False])
def test_interpreter_selection(tmp_path, with_venv):
    fake = tmp_path / "venv" / "bin" / "python"
    if with_venv:
        fake.parent.mkdir(parents=True)
        fake.write_text("#!/bin/sh\necho venv\n")
        fake.chmod(0o755)
    probe = VENV_PREFIX + "-c 'print(\"system\")'"
    out = subprocess.run(["sh", "-c", probe], capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)})
    assert out.stdout.strip() == ("venv" if with_venv else "system")
