"""Hook interpreter contract (SIMP-L3-003): every non-Windows hook command runs
the repo venv's python when it exists and falls back to python3 otherwise. Bare
python3 is system python on macOS — no requirements installed — so the Stop-hook
ingest crashed on `import yaml` and recall/digest silently lost fastembed. The
Windows arm does the same with venv/Scripts/python.exe and `py` (SIMP-L3-050): the
installer puts the requirements in the venv only."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VENV_PREFIX = r'P="${CLAUDE_PROJECT_DIR}/venv/bin/python"; [ -x "$P" ] || P=python3; "$P" '
# -f, not -x: CLAUDE_PROJECT_DIR is a Windows path there (C:\...), and a file test is all
# the arm needs to know the venv was built.
WINDOWS_PREFIX = r'P="${CLAUDE_PROJECT_DIR}/venv/Scripts/python.exe"; [ -f "$P" ] || P=py; "$P" '


def _commands():
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [h["command"] for groups in data["hooks"].values()
            for g in groups for h in g["hooks"]]


def _unix_arm(cmd):
    return cmd.split(";; *) ", 1)[1]


def _windows_arm(cmd):
    return cmd.split("MINGW*|MSYS*|CYGWIN*) ", 1)[1].split(" ;; *) ", 1)[0]


def test_every_unix_hook_prefers_venv():
    cmds = _commands()
    assert cmds
    for cmd in cmds:
        assert _unix_arm(cmd).startswith(VENV_PREFIX), cmd


def test_every_windows_hook_prefers_venv():
    """Both arms run the same script with the same arguments; only the interpreter differs."""
    cmds = _commands()
    assert cmds
    for cmd in cmds:
        win = _windows_arm(cmd)
        assert win.startswith(WINDOWS_PREFIX), cmd
        assert win[len(WINDOWS_PREFIX):] == _unix_arm(cmd).split(" ;; esac")[0][len(VENV_PREFIX):], cmd


def _hooks_running(script):
    """[(matcher, hook)] for every registration of a script."""
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return [(g.get("matcher", ""), h) for groups in data["hooks"].values()
            for g in groups for h in g["hooks"] if script in h["command"]]


@pytest.mark.parametrize("module", ["push_guard", "pip_guard", "rule_guard"])
def test_guard_matcher_names_every_gated_tool(module):
    """SIMP-D2-148: a tool in a guard's GATED_TOOLS the matcher does not name never
    reaches the guard (Monitor carried a shell command past both). pip_guard: SIMP-L3-062."""
    import importlib
    guard = importlib.import_module(module)
    (matcher, _), = _hooks_running(f"{module}.py")
    assert set(matcher.split("|")) == guard.GATED_TOOLS


def test_rm_guard_registered_on_both_events_for_its_gated_tools():
    """SIMP-D1-206: rm_guard runs at PreToolUse (after pip_guard) and at PermissionRequest,
    each matcher naming exactly its GATED_TOOLS."""
    import rm_guard
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    found = {event: [g.get("matcher", "") for g in groups for h in g["hooks"] if "rm_guard.py" in h["command"]]
             for event, groups in data["hooks"].items()}
    assert {e: m for e, m in found.items() if m} == {"PreToolUse": ["Bash|Monitor"],
                                                      "PermissionRequest": ["Bash|Monitor"]}
    assert set(found["PreToolUse"][0].split("|")) == rm_guard.GATED_TOOLS
    order = [h["command"] for g in data["hooks"]["PreToolUse"] for h in g["hooks"]]
    pip = next(i for i, c in enumerate(order) if "pip_guard.py" in c)
    rm = next(i for i, c in enumerate(order) if "rm_guard.py" in c)
    assert rm > pip


def test_private_data_guard_registered_first_for_its_gated_tools():
    """SIMP-D2-220: one PreToolUse registration whose matcher names exactly GATED_TOOLS,
    ahead of every other PreToolUse hook so a refusal comes first."""
    import private_data_guard
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    (matcher, _), = _hooks_running("private_data_guard.py")
    assert set(matcher.split("|")) == private_data_guard.GATED_TOOLS
    first = data["hooks"]["PreToolUse"][0]
    assert [h["command"] for h in first["hooks"] if "private_data_guard.py" in h["command"]]
    assert first["hooks"][0].get("shell") == "bash"


def test_rule_guard_registered_once_after_agent_guard():
    """SIMP-D2-223: one PreToolUse registration, right after agent_guard's, in the bash form
    of the other guards."""
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    (_, hook), = _hooks_running("rule_guard.py")
    assert hook.get("shell") == "bash"
    order = [h["command"] for g in data["hooks"]["PreToolUse"] for h in g["hooks"]]
    agent = next(i for i, c in enumerate(order) if "agent_guard.py" in c)
    rule = next(i for i, c in enumerate(order) if "rule_guard.py" in c)
    assert rule == agent + 1


@pytest.mark.parametrize("script", ["push_guard.py", "pip_guard.py", "rm_guard.py", "pretooluse_gate.py",
                                    "protocol_gate.py", "private_data_guard.py", "rule_guard.py"])
def test_gate_hooks_get_thirty_seconds(script):
    """Measured cancellations at the old limits: push_guard at 10 s (4x on 2026-09-27 — a
    timed-out deny hook lets the push through), pretooluse_gate at 16 s, protocol_gate at 15.5 s.
    pretooluse_gate is registered twice (the exact edit tools, and ^mcp__; SIMP-D2-177), and rm_guard
    twice (PreToolUse and PermissionRequest; SIMP-D1-206): both count."""
    registrations = _hooks_running(script)
    assert registrations
    for _, hook in registrations:
        assert hook["timeout"] >= 30


def test_no_hook_script_starts_with_a_shebang():
    """SIMP-D2-165: the Windows arm runs `py script.py` when there is no venv, and the py launcher follows a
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


@pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="runs the arm under POSIX sh")
@pytest.mark.parametrize("with_venv", [True, False])
def test_windows_arm_interpreter_selection(tmp_path, with_venv):
    """The Windows arm's own logic, run here with stand-ins: the venv's python.exe when the
    file exists (a plain file, as -f asks), else the `py` launcher on PATH."""
    if with_venv:
        fake = tmp_path / "venv" / "Scripts" / "python.exe"
        fake.parent.mkdir(parents=True)
        fake.write_text("#!/bin/sh\necho venv\n")
        fake.chmod(0o755)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "py").write_text("#!/bin/sh\necho py\n")
    (bindir / "py").chmod(0o755)
    out = subprocess.run(["sh", "-c", WINDOWS_PREFIX + "script.py"], capture_output=True, text=True,
                         env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path),
                              "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}"})
    assert out.stdout.strip() == ("venv" if with_venv else "py")
