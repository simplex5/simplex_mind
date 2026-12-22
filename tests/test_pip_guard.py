"""Pip guard PreToolUse hook contract (SIMP-L3-062, memory #262): DENIES an agent's
package install into the brain's venv (an explicit brain path, the brain's venv in
effect, or a bare pip in the brain folder with no venv), except the exact setup
lines the brain's own documents run; DENIES an install that reaches a user site or a
system Python (user decision 2026-10-20, memory #265; a conda environment counts as an
environment, memory #267); stays silent for a project's venv and for anything that is not an
install. A command without pip/uv leaves the hook before anything heavy is imported."""
import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import pip_guard
from memory import hook_state

AGENT_SKILLS = Path(pip_guard.__file__).resolve().parent


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A fake brain with its venv, a project with its own venv, a system Python
    with no pyvenv.cfg, and a plain folder elsewhere."""
    brain = tmp_path / "brain"
    for rel in ("venv/bin/python", "venv/bin/pip", "venv/Scripts/python.exe",
                "venv/Scripts/pip.exe", ".work/sb1/brain/venv/bin/python"):
        (brain / rel).parent.mkdir(parents=True, exist_ok=True)
        (brain / rel).write_text("", encoding="utf-8")
    (brain / "venv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (brain / "requirements.txt").write_text("pyyaml\n", encoding="utf-8")
    (brain / "requirements-dev.txt").write_text("pytest\n", encoding="utf-8")
    project = tmp_path / "proj"
    (project / ".venv" / "bin").mkdir(parents=True)
    (project / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (project / ".venv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (project / "requirements.txt").write_text("requests\n", encoding="utf-8")
    system = tmp_path / "sys"
    (system / "usr" / "bin").mkdir(parents=True)
    (system / "usr" / "bin" / "python3").write_text("", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setattr(pip_guard, "_REPO_ROOT", brain)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    # a bare pip/python is looked up on PATH (F11): an empty PATH unless a test sets one
    (tmp_path / "emptybin").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "emptybin"))

    names = {"B": str(brain), "Bw": str(brain).replace("/", "\\"), "P": str(project),
             "S": str(system), "E": str(elsewhere)}

    def evaluate(command, cwd="B", virtual_env=None, tool="Bash"):
        command = command.format(**names)
        venv = virtual_env.format(**names) if virtual_env else None
        return pip_guard.evaluate(command, names[cwd], brain, venv, tool)

    def run(command, cwd="B", tool_name="Bash", session_id="s1"):
        payload = json.dumps({
            "session_id": session_id,
            "tool_name": tool_name,
            "tool_input": {"command": command.format(**names)},
            "cwd": names[cwd],
        }).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = pip_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    return SimpleNamespace(evaluate=evaluate, run=run, brain=brain, names=names, project=project,
                           system=system, tmp=tmp_path)


def _events():
    if not Path(hook_state.DB_PATH).exists():
        return []
    con = sqlite3.connect(hook_state.DB_PATH)
    rows = con.execute(
        "SELECT outcome, reason FROM hook_events WHERE hook='pip_guard'").fetchall()
    con.close()
    return [tuple(r) for r in rows]


# ------------------------------------------------------------------ decisions

DENY = [
    ("venv/bin/python -m pip install requests", "B", None, "brain-path"),
    ("pip install requests", "B", None, "brain-dir"),
    ("cd ~/x && {B}/venv/bin/pip install requests", "E", None, "brain-path"),
    ("source venv/bin/activate && pip install requests", "B", None, "brain-venv"),
    ("source venv/bin/activate && cd {E} && pip install x", "B", None, "brain-venv"),
    (". venv/bin/activate; pip3 install x", "B", None, "brain-venv"),
    ("pip install x", "E", "{B}/venv", "brain-venv"),
    ("uv pip install x", "B", None, "brain-dir"),
    ("uv pip install --python {B}/venv/bin/python x", "E", None, "brain-uv-python"),
    ("uv pip install -p {B}/venv/bin/python x", "E", None, "brain-uv-python"),
    ("{E}/uv pip install x", "E", "{B}/venv", "brain-venv"),
    ("{B}/venv/bin/uv pip install x", "E", None, "brain-path"),
    ("pip uninstall pyyaml", "B", None, "brain-dir"),
    ("pip uninstall -y -r requirements.txt", "B", None, "brain-dir"),
    (".work/sb1/brain/venv/bin/python -m pip install x", "B", None, "brain-path"),
    ("& venv/Scripts/python.exe -m pip install x", "B", None, "brain-path"),
    ("py -m pip install x", "B", None, "brain-dir"),
    ("py -3.12 -m pip install x", "B", None, "brain-dir"),
    (r".\venv\Scripts\python.exe -m pip install x", "B", None, "brain-path"),
    ('& "{Bw}\\venv\\Scripts\\pip.exe" install x', "E", None, "brain-path"),
    ("venv\\Scripts\\activate && pip install x", "B", None, "brain-venv"),
    ("& venv/Scripts/Activate.ps1; pip install x", "B", None, "brain-venv"),
    ("pip install -r requirements.txt somepkg", "B", None, "brain-dir"),
    ("pip install --user x", "B", None, "brain-dir"),
    ("pip install -U -r requirements.txt", "B", None, "brain-dir"),
    ("pip install pip", "B", None, "brain-dir"),
    ("pip install -r {P}/requirements.txt", "B", None, "brain-dir"),
    ("pip install -r requirements.txt", "E", "{B}/venv", "brain-venv"),
    ("{B}/venv/bin/python -m pip install -e .", "P", None, "brain-path"),
    ("sudo -H env FOO=1 pip install x", "B", None, "brain-dir"),
    ("python3 -I -m pip install x 2>&1 | tail -3", "B", None, "brain-dir"),
    ("if ($?) {{ pip install x }}", "B", None, "brain-dir"),
    # launchers before the head (whole-change review F3), and -mpip (F2)
    ("/usr/bin/env python3 -m pip install x", "B", None, "brain-dir"),
    ("env -i PATH=/usr/bin pip install x", "B", None, "brain-dir"),
    ("nohup pip install x", "B", None, "brain-dir"),
    ("exec pip install x", "B", None, "brain-dir"),
    ("command pip install x", "B", None, "brain-dir"),
    ("venv/bin/python -mpip install x", "B", None, "brain-path"),
    # line continuations join into one install (review round 1)
    ("venv/bin/pip install \\\n  numpy pandas", "B", None, "brain-path"),
    ("pip install \\\n    requests", "B", None, "brain-dir"),
    ("venv/bin/python -m pip install -r requirements.txt \\\n    somepkg", "B", None, "brain-path"),
    ("venv/bin/pip install --quiet \\\n --upgrade \\\n pip requests", "B", None, "brain-path"),
    # a bash backtick closes a command substitution; an escaped backslash is no continuation
    ("V=`which python`\npip install x", "B", None, "brain-dir"),
    ("echo `date`\npip install numpy", "B", None, "brain-dir"),
    ("echo hi \\\\\npip install numpy", "B", None, "brain-dir"),
    # an install that names nothing is not setup
    ("pip install", "B", None, "brain-dir"),
    ("pip install -q", "B", None, "brain-dir"),
    ("uv pip install --python {B}/venv/bin/python --system x", "E", None, "brain-uv-python"),
    # uv reads an existing folder name as a path: the brain's venv folder (review round 2)
    ("uv pip install --python venv x", "B", None, "brain-uv-python"),
    ("uv pip install -p venv x", "B", None, "brain-uv-python"),
]


@pytest.mark.parametrize("command,cwd,venv,reason", DENY)
def test_brain_target_is_denied(env, command, cwd, venv, reason):
    kind, why, segment = env.evaluate(command, cwd, venv)
    assert (kind, why) == ("deny", reason), segment
    assert "pip" in segment


SETUP = [
    # scripts/bootstrap.sh, with "$PY" standing for the brain's venv python
    ('"{B}/venv/bin/python" -m pip install --quiet --upgrade pip', "B", None),
    ('"{B}/venv/bin/python" -m pip install --quiet -r requirements.txt -r requirements-dev.txt -e . \\\n'
     '    || die "pip install failed (see the output above)"', "B", None),
    # SETUP.md
    ("venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt -e .", "B", None),
    ("venv/bin/pip install openai rank_bm25", "B", None),
    # SETUP-WINDOWS.md
    ("source venv/Scripts/activate       # Windows venv layout (not venv/bin/activate)\n"
     "pip install -r requirements.txt\n"
     "pip install -e .                   # installs simplex.exe into venv/Scripts/", "B", None),
    ("pip install -r requirements.txt", "B", None),
    ("pip install -e .", "B", None),
    ("venv/Scripts/python.exe -m pip install -r requirements.txt -r requirements-dev.txt -e .", "B", None),
    # .github/workflows/ci.yml, run in the brain folder
    ("python -m pip install -r requirements.txt -r requirements-dev.txt", "B", None),
    ("python -m pip install -e .", "B", None),
    # README.md
    ("pip install -r requirements-dev.txt", "B", None),
    ("pip install openai", "B", None),
    # spelling variants of the same
    ("pip install --requirement=requirements.txt --editable . -q", "B", None),
    ("pip install 'openai>=1.0' rank-bm25==0.2.2 --no-input --disable-pip-version-check", "B", None),
    ("pip install -r {B}/requirements.txt", "E", "{B}/venv"),
    # a continued setup line
    ("venv/bin/python -m pip install \\\n    -r requirements.txt -e .", "B", None),
]


@pytest.mark.parametrize("command,cwd,venv", SETUP)
def test_brain_setup_lines_are_allowed(env, command, cwd, venv):
    assert env.evaluate(command, cwd, venv)[:2] == ("skip", "brain-setup")


OUTSIDE = [
    ("pip install --user x", "E", None, "user-or-system-flag"),
    ("python3 -m pip install x", "E", None, "no-venv"),
    ("{S}/usr/bin/python3 -m pip install x", "E", None, "not-a-venv"),
    ("{S}/usr/bin/python3 -m pip install x", "B", None, "not-a-venv"),
    ("pip install --break-system-packages x", "E", None, "user-or-system-flag"),
    ("{P}/.venv/bin/python -m pip install --user x", "E", None, "user-or-system-flag"),
    # uv reaching a Python that is not a venv (review round 1)
    ("uv pip install --system x", "E", None, "user-or-system-flag"),
    ("uv pip install --system x", "B", None, "user-or-system-flag"),
    ("uv --quiet pip install --system x", "E", "{P}/.venv", "user-or-system-flag"),
    ("uv pip uninstall --system x", "E", None, "user-or-system-flag"),
    ("uv pip install --python {S}/usr/bin/python3 x", "E", None, "not-a-venv"),
    ("uv pip install -p {S}/usr/bin/python3 x", "B", None, "not-a-venv"),
    ("uv pip install --python=python3.12 x", "B", None, "not-a-venv"),
    ("uv pip install --python python3.12 x", "E", "{B}/venv", "not-a-venv"),
]


@pytest.mark.parametrize("command,cwd,venv,reason", OUTSIDE)
def test_install_outside_any_venv_is_denied(env, command, cwd, venv, reason):
    assert env.evaluate(command, cwd, venv)[:2] == ("deny", reason)


SILENT = [
    ("{P}/.venv/bin/python -m pip install x", "B", None, "other-venv"),
    ("cd {P} && source .venv/bin/activate && pip install -r requirements.txt", "B", None, "other-venv"),
    ("pip install x", "B", "{P}/.venv", "other-venv"),
    ("uv pip install x", "E", None, "other-venv"),
    ("uv pip install --python {P}/.venv/bin/python x", "B", None, "other-venv"),
    ("uv pip install --python .venv x", "P", None, "other-venv"),
    ("uv pip install --python {P}/.venv x", "E", None, "other-venv"),
    ("uv run --no-project --with pyyaml==6.0 python s.py", "B", None, "not-an-install"),
    ("uv tool install git-filter-repo", "B", None, "not-an-install"),
    ("uv add requests", "B", None, "not-an-install"),
    ("pipx install x", "B", None, "not-an-install"),
    ("pip list", "B", None, "not-an-install"),
    ("pip show x", "B", None, "not-an-install"),
    ("pip freeze", "B", None, "not-an-install"),
    ("pip --version", "B", None, "not-an-install"),
    ("pip download x", "B", None, "not-an-install"),
    ("echo pip install x", "B", None, "not-an-install"),
    ('git commit -m "pip install"', "B", None, "not-an-install"),
    ("python -c 'import pip'", "B", None, "not-an-install"),
]


@pytest.mark.parametrize("command,cwd,venv,reason", SILENT)
def test_other_venvs_and_non_installs_pass(env, command, cwd, venv, reason):
    assert env.evaluate(command, cwd, venv)[:2] == ("skip", reason)


POWERSHELL = [
    ("& venv/Scripts/python.exe -m pip install `\n  numpy", "deny", "brain-path"),
    ("pip install `\r\n  numpy", "deny", "brain-dir"),
    ("& venv/Scripts/python.exe -m pip install `\n  -r requirements.txt `\n  -e .", "skip", "brain-setup"),
    # a backslash is no continuation in PowerShell; an escaped backtick neither
    ("venv\\Scripts\\pip.exe install -r requirements.txt \\\n  numpy", "skip", "brain-setup"),
    ("pip install -r requirements.txt ``\nnumpy", "deny", "brain-dir"),  # `` is a literal backtick argument
]


@pytest.mark.parametrize("command,kind,reason", POWERSHELL)
def test_powershell_line_continuation(env, command, kind, reason):
    assert env.evaluate(command, "B", None, tool="PowerShell")[:2] == (kind, reason)


def test_the_first_deny_in_command_order_is_reported(env):
    kind, reason, segment = env.evaluate("cd {E} && pip install --user y && cd {B} && pip install x", "E")
    assert (kind, reason, segment) == ("deny", "user-or-system-flag", "pip install --user y")
    kind, reason, segment = env.evaluate("pip install x && cd {E} && pip install --user y", "B")
    assert (kind, reason, segment) == ("deny", "brain-dir", "pip install x")


def test_an_outside_install_after_an_allowed_one_is_denied(env):
    kind, reason, segment = env.evaluate("{P}/.venv/bin/python -m pip install x; pip install --user y", "E")
    assert (kind, reason, segment) == ("deny", "user-or-system-flag", "pip install --user y")


# ---------------------------------------------------------- the hook end to end

def test_deny_output_and_log(env):
    rc, out = env.run("pip install requests")
    assert rc == 0
    assert out["systemMessage"] == ("[pip-guard: denied 'pip install requests' — installs never go "
                                    "into the brain's venv]")
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse" and hso["permissionDecision"] == "deny"
    for words in ("own venv", "uv run --no-project --with", "requirements.txt",
                  "simplex doctor", "by hand in a terminal"):
        assert words in hso["permissionDecisionReason"]
    assert f"`{pip_guard.BRAIN_INSTALL}`" in hso["permissionDecisionReason"]
    assert _events() == [("fired", "brain-dir")]


def test_the_deny_text_names_the_command_doctor_names_and_the_guard_lets_it_run(env):
    """SIMP-L3-010: one install command for both requirement files, kept in step with the digest's."""
    from memory import session_digest
    assert pip_guard.BRAIN_INSTALL == session_digest.venv_install_command()
    assert env.evaluate(pip_guard.BRAIN_INSTALL, "B")[:2] == ("skip", "brain-setup")


def test_deny_cuts_the_segment_to_80_characters(env):
    rc, out = env.run("pip install " + "a" * 200)
    assert "'pip install " + "a" * 68 + "'" in out["systemMessage"]


def test_powershell_forms_are_denied(env):
    for command in ("& venv/Scripts/python.exe -m pip install x", "py -m pip install x",
                    r".\venv\Scripts\python.exe -m pip install x",
                    "& venv/Scripts/python.exe -m pip install -r requirements.txt `\n  numpy"):
        rc, out = env.run(command, tool_name="PowerShell")
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", command


def test_outside_deny_output_and_log(env):
    rc, out = env.run("pip install --user x", cwd="E")
    assert rc == 0
    assert out["systemMessage"] == ("[pip-guard: denied 'pip install --user x' — installs go in a venv, "
                                    "never a user site or system Python]")
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse" and hso["permissionDecision"] == "deny"
    assert "additionalContext" not in hso
    why = hso["permissionDecisionReason"]
    assert why.startswith("Pip guard (SIMP-L3-062): user-or-system-flag ('pip install --user x'). ")
    assert why.endswith(pip_guard.OUTSIDE_POLICY)
    for words in ("uv tool install", "pipx install", "own venv", "uv run --no-project --with",
                  "by hand in a terminal"):
        assert words in why
    assert pip_guard.DENY_POLICY not in why
    assert _events() == [("fired", "user-or-system-flag")]


def test_a_brain_deny_still_carries_the_brain_policy(env):
    rc, out = env.run("venv/bin/python -m pip install x")
    why = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert why.endswith(pip_guard.DENY_POLICY) and "uv tool install" not in why
    assert "additionalContext" not in out["hookSpecificOutput"]
    assert _events() == [("fired", "brain-path")]


def test_allowed_installs_print_nothing_and_log_skipped(env):
    assert env.run("pip install -r requirements.txt") == (0, None)
    assert env.run("{P}/.venv/bin/python -m pip install x", tool_name="Monitor") == (0, None)
    assert env.run("pip list") == (0, None)
    assert _events() == [("skipped", "brain-setup"), ("skipped", "other-venv"),
                         ("skipped", "not-an-install")]


def test_prefilter_miss_prints_nothing_and_logs_nothing(env):
    assert env.run("ls -la && git status") == (0, None)
    assert env.run("pip install x", tool_name="Read") == (0, None)
    assert _events() == []


def test_prefilter_miss_imports_nothing_heavy(env):
    """Every shell call reaches the hook; a miss must not import hook_state or the parser."""
    probe = ("import sys; sys.path.insert(0, sys.argv[1]); import pip_guard; rc = pip_guard.main(); "
             "print(rc, any(m.endswith('hook_state') or m.endswith('push_guard') for m in sys.modules))")
    payload = json.dumps({"session_id": "s1", "tool_name": "Bash",
                          "tool_input": {"command": "ls -la"}, "cwd": str(env.brain)})
    out = subprocess.run([sys.executable, "-c", probe, str(AGENT_SKILLS)], input=payload,
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.stdout.strip() == "0 False", out.stderr


def test_a_broken_decision_is_degraded_and_exits_zero(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(pip_guard, "evaluate", boom)
    rc, out = env.run("pip install x")
    assert rc == 0
    assert out == {"systemMessage": "[pip-guard degraded: RuntimeError — run doctor.py]"}
    assert _events() == [("degraded", "RuntimeError")]


def test_unparseable_payload_fails_open(env, monkeypatch):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"not json")))
    assert pip_guard.main() == 0


def test_virtual_env_of_the_hook_process_counts(env, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", os.path.join(str(env.brain), "venv"))
    rc, out = env.run("pip install x", cwd="E")
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert _events() == [("fired", "brain-venv")]


def test_doctor_requires_the_registration(tmp_path):
    import doctor
    root = tmp_path / "brainroot"
    (root / ".claude").mkdir(parents=True)
    names = ("session_digest.py protocol_gate.py conversation_ingest.py "
             "pretooluse_gate.py push_guard.py memory_recall.py evidence_capture.py "
             "verification_stop.py agent_guard.py rm_guard.py doctor_stop.py private_data_guard.py "
             "rule_guard.py quick_loop_guard.py")
    settings = root / ".claude" / "settings.json"
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names}]}]}}), encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.FAIL and "pip_guard.py" in res["detail"]
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names + " pip_guard.py"}]}]}}),
                        encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.OK and "push-guard, pip-guard" in res["detail"]


def test_prefilter_sees_mpip():
    assert pip_guard._PREFILTER_RE.search("venv/bin/python -mpip install x")
    assert not pip_guard._PREFILTER_RE.search("ls -la && git status")


def test_mpip_end_to_end_is_denied(env):
    rc, out = env.run("venv/bin/python -mpip install x")
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


# ------------------------------------- Git Bash drive paths on Windows (whole-change review I1)

def test_git_bash_drive_path_is_read_as_a_drive_on_windows(monkeypatch):
    monkeypatch.setattr(pip_guard, "_WINDOWS", True)
    assert pip_guard._path_token("/c/Users/u/projects/brain/venv/Scripts/python.exe") \
        == "c:/Users/u/projects/brain/venv/Scripts/python.exe"
    assert pip_guard._path_token("/D") == "D:/"
    assert pip_guard._path_token("/usr/bin/python3") == "/usr/bin/python3"     # not one letter: unchanged
    assert pip_guard._drive_cd("cd /c/Users/u/projects/brain") == 'cd "c:/Users/u/projects/brain"'
    assert pip_guard._drive_cd("Set-Location /c/x") == 'Set-Location "c:/x"'
    assert pip_guard._drive_cd("cd venv") == "cd venv"


def test_git_bash_drive_path_is_left_alone_elsewhere(monkeypatch):
    monkeypatch.setattr(pip_guard, "_WINDOWS", False)
    assert pip_guard._path_token("/c/Users/u/venv/bin/python") == "/c/Users/u/venv/bin/python"
    assert pip_guard._drive_cd("cd /c/Users/u") == "cd /c/Users/u"


@pytest.mark.skipif(os.name != "nt", reason="Windows path semantics (Git Bash drive form)")
def test_git_bash_drive_path_into_the_brain_is_denied_on_windows(env):
    drive, rest = os.path.splitdrive(str(env.brain))
    gitbash = "/" + drive[0].lower() + rest.replace("\\", "/")
    for command, cwd in ((gitbash + "/venv/Scripts/python.exe -m pip install requests", "E"),
                         ("cd " + gitbash + " && venv/Scripts/python.exe -m pip install requests", "E")):
        assert env.evaluate(command, cwd)[:2] == ("deny", "brain-path"), command


# ------------------------------------------- a bare pip/python found on PATH (F11)

def _on_path(monkeypatch, bindir, *names):
    """Put runnable stand-ins for `names` in `bindir` and make it the whole PATH."""
    bindir.mkdir(parents=True, exist_ok=True)
    for name in names:
        exe = bindir / (name + (".exe" if os.name == "nt" else ""))
        exe.write_text("", encoding="utf-8")
        exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))


def test_bare_python_on_path_in_the_brain_venv_is_denied(env, monkeypatch):
    _on_path(monkeypatch, env.brain / "venv" / "bin", "python3", "pip")
    assert env.evaluate("cd {E} && python3 -m pip install x", "B")[:2] == ("deny", "brain-on-path")
    assert env.evaluate("pip install x", "E")[:2] == ("deny", "brain-on-path")
    assert env.evaluate("pip install -r requirements.txt", "E")[:2] == ("deny", "brain-on-path")
    rc, out = env.run("cd {E} && python3 -m pip install x")
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_bare_python_on_path_in_a_project_venv_is_allowed(env, monkeypatch):
    _on_path(monkeypatch, env.project / ".venv" / "bin", "python3")
    assert env.evaluate("cd {E} && python3 -m pip install x", "B")[:2] == ("skip", "other-venv")


def test_bare_python_on_path_in_a_system_python_is_denied(env, monkeypatch):
    _on_path(monkeypatch, env.system / "usr" / "bin", "python3")
    assert env.evaluate("cd {E} && python3 -m pip install x", "B")[:2] == ("deny", "no-venv")


def test_bare_python_not_on_path_is_denied(env):
    assert env.evaluate("cd {E} && python3 -m pip install x", "B")[:2] == ("deny", "no-venv")


def test_path_is_not_read_when_a_venv_is_in_effect(env, monkeypatch):
    _on_path(monkeypatch, env.system / "usr" / "bin", "pip")
    assert env.evaluate("pip install x", "E", "{P}/.venv")[:2] == ("skip", "other-venv")


# ------------------------------------- conda environments count as environments (memory #267)

def _conda(root: Path, meta: str):
    """A conda-like environment at `root` with bin/python, and `conda-meta` as a
    folder ('dir'), a file ('file') or absent ('none')."""
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "python").write_text("", encoding="utf-8")
    if meta == "dir":
        (root / "conda-meta").mkdir()
    elif meta == "file":
        (root / "conda-meta").write_text("", encoding="utf-8")
    return root


@pytest.mark.parametrize("meta,expected", [("dir", ("skip", "other-venv")),
                                           ("none", ("deny", "not-a-venv")),
                                           ("file", ("deny", "not-a-venv"))])
def test_conda_environment_explicit_interpreter(env, meta, expected):
    conda = _conda(env.tmp / "conda" / "envs" / "work", meta)
    assert pip_guard.evaluate(f"{conda}/bin/python -m pip install x", str(env.tmp / "elsewhere"),
                              env.brain, None)[:2] == expected


@pytest.mark.parametrize("meta,expected", [("dir", ("skip", "other-venv")),
                                           ("none", ("deny", "not-a-venv")),
                                           ("file", ("deny", "not-a-venv"))])
def test_conda_environment_uv_python(env, meta, expected):
    conda = _conda(env.tmp / "conda" / "envs" / "work", meta)
    for target in (conda, conda / "bin" / "python"):
        assert pip_guard.evaluate(f"uv pip install --python {target} x", str(env.tmp / "elsewhere"),
                                  env.brain, None)[:2] == expected, target


@pytest.mark.parametrize("meta,expected", [("dir", ("skip", "other-venv")),
                                           ("none", ("deny", "no-venv")),
                                           ("file", ("deny", "no-venv"))])
def test_conda_environment_on_path(env, monkeypatch, meta, expected):
    conda = _conda(env.tmp / "conda" / "envs" / "work", meta)
    _on_path(monkeypatch, conda / "bin", "python3")
    assert env.evaluate("python3 -m pip install x", "E")[:2] == expected


# ------------------------------- a venv the same command creates first (review round 1, memory #268)

CREATED = [
    ("python3 -m venv .venv && .venv/bin/pip install -r requirements.txt", "E"),
    ("python3 -m venv .venv && .venv/bin/python -m pip install x", "E"),
    ("{S}/usr/bin/python3 -m venv .venv && .venv/bin/python -m pip install x", "E"),
    ("python3.12 -I -m venv --prompt p .venv; .venv/bin/pip install x", "E"),
    ("python -mvenv env2 && env2/bin/pip install x", "E"),
    ("py -3.12 -m venv .venv && .venv/Scripts/python.exe -m pip install x", "E"),
    ("virtualenv .venv && .venv/bin/pip install x", "E"),
    ("virtualenv -p python3.11 env2 && env2/bin/pip install x", "E"),
    ("uv venv && uv pip install --python .venv x", "E"),
    ("uv venv && .venv/bin/python -m pip install x", "E"),
    ("uv venv work && uv pip install -p work/bin/python x", "E"),
    ("uv --quiet venv --python 3.12 v2 && uv pip install --python v2 x", "E"),
    # resolved against the creating segment's own directory
    ("cd {P} && python3 -m venv fresh && cd {E} && {P}/fresh/bin/pip install x", "E"),
]


@pytest.mark.parametrize("command,cwd", CREATED)
def test_install_into_a_venv_the_command_creates_is_allowed(env, command, cwd):
    assert env.evaluate(command, cwd)[:2] == ("skip", "other-venv")


CREATED_DENY = [
    # a created folder does not excuse an install into a different non-venv path
    ("python3 -m venv .venv && {S}/usr/bin/python3 -m pip install x", "E", "not-a-venv"),
    ("uv venv && uv pip install --python {S}/usr/bin/python3 x", "E", "not-a-venv"),
    ("python3 -m venv .venv && other/bin/pip install x", "E", "not-a-venv"),
    # the option's value is not the folder created
    ("python3 -m venv --prompt .venv other && .venv/bin/pip install x", "E", "not-a-venv"),
    # the creation comes after the install, or is only data
    (".venv/bin/pip install x && python3 -m venv .venv", "E", "not-a-venv"),
    ("echo python3 -m venv .venv && .venv/bin/pip install x", "E", "not-a-venv"),
    # rule 1 comes first: a venv created inside the brain is still the brain's
    ("python3 -m venv newenv && newenv/bin/pip install x", "B", "brain-path"),
    ("uv venv && uv pip install --python .venv x", "B", "brain-uv-python"),
]


@pytest.mark.parametrize("command,cwd,reason", CREATED_DENY)
def test_a_created_venv_excuses_only_itself(env, command, cwd, reason):
    assert env.evaluate(command, cwd)[:2] == ("deny", reason)


def test_created_venvs_reads_each_creator(env):
    cwd = str(env.tmp / "elsewhere")
    assert pip_guard.created_venvs("uv venv", cwd) == [os.path.join(cwd, ".venv")]
    assert pip_guard.created_venvs("python3 -m venv a b", cwd) == [os.path.join(cwd, "a"),
                                                                   os.path.join(cwd, "b")]
    assert pip_guard.created_venvs("python3 -m pip install x", cwd) == []
    assert pip_guard.created_venvs("python3 venv.py", cwd) == []


# ---------------------------------------- conda activate, and conda's root python.exe (memory #268)

CONDA_ACTIVATE = [
    "conda activate work && pip install x",
    "conda activate && pip install x",
    "mamba activate base && python -m pip install x",
    "micromamba activate ./env; pip install x",
    "conda activate work && py -m pip install x",
]


@pytest.mark.parametrize("command", CONDA_ACTIVATE)
def test_bare_install_after_conda_activate_is_allowed(env, command):
    assert env.evaluate(command, "E")[:2] == ("skip", "other-venv")


def test_conda_activate_in_the_brain_folder_follows_an_activated_venv(env):
    activated = env.evaluate("source {P}/.venv/bin/activate && pip install x", "B")[:2]
    assert env.evaluate("conda activate work && pip install x", "B")[:2] == activated


def test_conda_activate_does_not_excuse_other_installs(env):
    assert env.evaluate("conda create -n work && pip install x", "E")[:2] == ("deny", "no-venv")
    assert env.evaluate("conda activate work && {S}/usr/bin/python3 -m pip install x", "E")[:2] \
        == ("deny", "not-a-venv")
    assert env.evaluate("conda activate work && venv/bin/pip install x", "B")[:2] == ("deny", "brain-path")


def _conda_root(root: Path, meta: bool):
    """conda's Windows layout: python.exe in the environment's own folder."""
    root.mkdir(parents=True)
    (root / "python.exe").write_text("", encoding="utf-8")
    if meta:
        (root / "conda-meta").mkdir()
    return root


@pytest.mark.parametrize("meta,expected", [(True, ("skip", "other-venv")), (False, ("deny", "not-a-venv"))])
def test_conda_root_python_exe(env, meta, expected):
    conda = _conda_root(env.tmp / "conda" / "envs" / "win", meta)
    cwd = str(env.tmp / "elsewhere")
    assert pip_guard.evaluate(f"{conda}/python.exe -m pip install x", cwd, env.brain, None)[:2] == expected
    assert pip_guard.evaluate(f"uv pip install --python {conda}/python.exe x", cwd, env.brain, None)[:2] \
        == expected


@pytest.mark.parametrize("meta,expected", [(True, ("skip", "other-venv")), (False, ("deny", "no-venv"))])
def test_conda_root_python_on_path(env, monkeypatch, meta, expected):
    conda = _conda_root(env.tmp / "conda" / "envs" / "win", meta)
    _on_path(monkeypatch, conda, "python3")
    assert env.evaluate("python3 -m pip install x", "E")[:2] == expected


# ---------------------------------------------------------------- --target fills a folder (memory #268)

TARGET = [
    ("{S}/usr/bin/python3 -m pip install --target ./vendor x", "E", None, ("skip", "target-dir")),
    ("python3 -m pip install -t vendor x", "E", None, ("skip", "target-dir")),
    ("pip install --target=vendor x", "E", None, ("skip", "target-dir")),
    ("uv pip install --python python3.12 --target vendor x", "E", None, ("skip", "target-dir")),
    ("pip install --prefix /opt/x y", "E", None, ("deny", "no-venv")),
    ("{S}/usr/bin/python3 -m pip install --prefix=/opt/x y", "E", None, ("deny", "not-a-venv")),
    # rule 1 still denies a target install run by the brain's Python
    ("pip install --target vendor x", "B", None, ("deny", "brain-dir")),
    ("venv/bin/pip install -t vendor x", "B", None, ("deny", "brain-path")),
    ("pip install --target vendor x", "E", "{B}/venv", ("deny", "brain-venv")),
]


@pytest.mark.parametrize("command,cwd,venv,expected", TARGET)
def test_target_dir_is_allowed_outside_the_brain(env, command, cwd, venv, expected):
    assert env.evaluate(command, cwd, venv)[:2] == expected


def test_target_dir_prints_nothing_and_logs_skipped(env):
    assert env.run("pip install --target vendor x", cwd="E") == (0, None)
    assert _events() == [("skipped", "target-dir")]
