"""scripts/bootstrap.sh (SIMP-L3-005, SIMP-L3-050): the one installer on macOS, Linux and
Windows (Git Bash). Runs a copy of the script in a temp git repo with stub commands on a
PATH that holds nothing else: a fake `uname` picks the platform, a fake `py` launcher and
fake interpreters log every call instead of building a venv, a fake `powershell` and a
stub setup_cron.sh record their arguments. Nothing real is installed or scheduled."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
has_bash = pytest.mark.skipif(not shutil.which("bash"), reason="requires bash")
posix_stubs = pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"),
                                 reason="runs the installer under POSIX stubs")

TASKS = "-NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1"

# One fake interpreter for the base Python and the venv's: it logs its argv, answers a
# -c query with a version line (\r\n on Windows, as Windows Python prints), and turns
# `-m venv DIR` into DIR/<layout> holding a copy of itself. The memory tree upkeep
# (`... memory_tree_cli.py maintain`) exits with FAKE_MAINTAIN_EXIT; the embedding warm-up
# (`... embed_memory.py --content warm-up`) prints an ERROR line and exits 1 when FAKE_EMBED_EXIT=1;
# Hermes wiring (`... scripts/hermes_setup.py --apply`) exits with FAKE_HERMES_EXIT.
FAKE_PYTHON = """#!/bin/sh
echo "$0 $*" >> "$FAKE_LOG"
if [ "$1" = scripts/hermes_setup.py ]; then
  if [ "${FAKE_HERMES_EXIT:-0}" = 0 ]; then
    printf 'hermes setup apply: %s -> /fake/hermes%s\\nOK done%s\\n' "$PWD" "$FAKE_CR" "$FAKE_CR"
  else
    printf 'ERROR no /fake/hermes/config.yaml: start hermes once (it writes its config.yaml), then run this again%s\\nERROR nothing was changed%s\\n' "$FAKE_CR" "$FAKE_CR"
  fi
  exit "${FAKE_HERMES_EXIT:-0}"
fi
if [ "$2" = maintain ]; then echo "OK no memories yet: nothing to build or file"; exit "${FAKE_MAINTAIN_EXIT:-0}"; fi
if [ "$2" = --content ]; then
  if [ "${FAKE_EMBED_EXIT:-0}" = 0 ]; then echo "OK Success"; else echo "ERROR fastembed failed: no network"; fi
  exit "${FAKE_EMBED_EXIT:-0}"
fi
case "$1" in
  -c) printf '3.12.4%s\\n' "$FAKE_CR" ;;
  -m) if [ "$2" = venv ]; then mkdir -p "$3/$FAKE_VENV_SUB" && cp "$0" "$3/$FAKE_VENV_SUB/$FAKE_VENV_EXE"; fi ;;
esac
exit 0
"""

# The py launcher: answers only for the version in FAKE_PY_HAS, with the base interpreter's
# path (or FAKE_PY_PRINTS: the Windows form real Python prints, C:\...\python.exe).
FAKE_PY = """#!/bin/sh
echo "py $*" >> "$FAKE_LOG"
if [ -n "$FAKE_PY_HAS" ] && [ "$1" = "$FAKE_PY_HAS" ]; then
  printf '%s\\r\\n' "${FAKE_PY_PRINTS:-$FAKE_BASE}"
  exit 0
fi
echo "No suitable Python runtime found" >&2
exit 103
"""

# Git Bash's cygpath, for the one Windows path the tests use: C:\ path -> the fake base.
# printf, not echo: a POSIX sh echo may read the backslashes as escapes.
FAKE_CYGPATH = """#!/bin/sh
printf 'cygpath %s\\n' "$*" >> "$FAKE_LOG"
if [ "$1" = -u ] && [ "$2" = "$FAKE_PY_PRINTS" ]; then printf '%s\\n' "$FAKE_BASE"; else printf '%s\\n' "$2"; fi
"""

FAKE_POWERSHELL = """#!/bin/sh
echo "$*" >> "$FAKE_PS_LOG"
printf 'registered SimplexMind-Ingest (every 5 min)\\r\\n'
exit "${FAKE_PS_EXIT:-0}"
"""

STUB_CRON = """#!/bin/sh
echo "setup_cron $*" >> "$FAKE_LOG"
echo "installed"
"""

# A bare python3 on PATH: on Windows that name is often the Store stub, never to be used.
STORE_STUB = """#!/bin/sh
echo "python3-stub $*" >> "$FAKE_LOG"
exit 0
"""


def _exe(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)


@pytest.fixture
def boot(tmp_path):
    repo = tmp_path / "simplex_mind"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "bootstrap.sh", repo / "scripts" / "bootstrap.sh")
    _exe(repo / "scripts" / "setup_cron.sh", STUB_CRON)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/develop"], check=True)
    # PATH holds only symlinked basics and the stubs: no real python, crontab or py is reachable.
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("git", "sed", "tr", "head", "grep", "dirname", "cat", "rm", "mkdir", "cp", "sh", "bash"):
        real = shutil.which(name, path="/usr/bin:/bin")
        assert real, name
        (tools / name).symlink_to(real)
    stubs = tmp_path / "stubs"
    base = tmp_path / "Python312" / "python.exe"
    _exe(base, FAKE_PYTHON)
    log = tmp_path / "calls.log"
    ps_log = tmp_path / "powershell.log"

    def run(*args, system="MINGW64_NT-10.0-19045", py_has="-3.12", ps_exit=0, py_prints="", cygpath=False,
            maintain_exit=0, embed_exit=0, hermes_exit=0, hermes_session_id=None):
        windows = system.startswith("MINGW")
        _exe(stubs / "uname", f"#!/bin/sh\necho {system}\n")
        if cygpath:
            _exe(stubs / "cygpath", FAKE_CYGPATH)
        elif (stubs / "cygpath").exists():
            (stubs / "cygpath").unlink()
        if windows:
            _exe(stubs / "py", FAKE_PY)
            _exe(stubs / "powershell", FAKE_POWERSHELL)
            _exe(stubs / "python3", STORE_STUB)
        else:
            _exe(stubs / "python3.13", FAKE_PYTHON)
        env = {"PATH": f"{stubs}:{tools}", "HOME": str(tmp_path),
               "GIT_CONFIG_NOSYSTEM": "1", "FAKE_LOG": str(log), "FAKE_PS_LOG": str(ps_log),
               "FAKE_BASE": str(base), "FAKE_PY_HAS": py_has, "FAKE_PS_EXIT": str(ps_exit),
               "FAKE_PY_PRINTS": py_prints, "FAKE_MAINTAIN_EXIT": str(maintain_exit),
               "FAKE_EMBED_EXIT": str(embed_exit), "FAKE_HERMES_EXIT": str(hermes_exit),
               "FAKE_CR": "\r" if windows else "",
               "FAKE_VENV_SUB": "Scripts" if windows else "bin",
               "FAKE_VENV_EXE": "python.exe" if windows else "python"}
        if hermes_session_id is not None:
            env["HERMES_SESSION_ID"] = hermes_session_id
        # keep conftest's core.fsmonitor=false for the script's own git calls
        env.update({k: v for k, v in os.environ.items() if k.startswith("GIT_CONFIG_")})
        return subprocess.run([str(tools / "bash"), str(repo / "scripts" / "bootstrap.sh"), *args],
                              capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)

    run.repo = repo
    run.base = base
    run.calls = lambda: log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    run.ps = lambda: ps_log.read_text(encoding="utf-8").splitlines() if ps_log.exists() else None
    return run


@has_bash
def test_bootstrap_bash_syntax_and_help():
    bash = shutil.which("bash")
    syntax = subprocess.run([bash, "-n", str(ROOT / "scripts" / "bootstrap.sh")],
                            capture_output=True, text=True)
    assert syntax.returncode == 0, syntax.stderr
    help_run = subprocess.run([bash, str(ROOT / "scripts" / "bootstrap.sh"), "--help"],
                              capture_output=True, text=True)
    assert help_run.returncode == 0, help_run.stderr
    assert "--hermes" in help_run.stdout
    assert "--no-hermes" in help_run.stdout
    assert "HERMES_SESSION_ID" in help_run.stdout
    assert "Bash 3.2-compatible" in help_run.stdout


@has_bash
def test_bootstrap_unknown_option_exits_2():
    bash = shutil.which("bash")
    bad = subprocess.run([bash, str(ROOT / "scripts" / "bootstrap.sh"), "--not-a-real-flag"],
                         capture_output=True, text=True)
    assert bad.returncode == 2
    assert "unknown option" in bad.stderr


@has_bash
@pytest.mark.parametrize("extra_args,session_id,hermes_exit,expect_wired,expect_substr", [
    ((), None, 0, False, "skipped (not a Hermes session"),
    ((), "   \t ", 0, False, "skipped (not a Hermes session"),
    ((), "hermes-sess-win", 0, True, "wiring Hermes (HERMES_SESSION_ID detected)"),
    (("--hermes",), None, 0, True, "wiring Hermes (--hermes)"),
    (("--no-hermes",), "hermes-sess-win", 0, False, "skipped (--no-hermes)"),
    (("--hermes",), None, 1, True, "WARN Hermes wiring did not complete (see above) — setup continues"),
])
def test_hermes_wiring_end_to_end_under_host_bash(
    tmp_path, extra_args, session_id, hermes_exit, expect_wired, expect_substr
):
    """SIMP-D2-299: runs the real scripts/bootstrap.sh under the host bash (including Git Bash on
    Windows) with a stub Python passed via --python so every Hermes branch is exercised on Windows
    CI too."""
    bash = shutil.which("bash")
    repo = tmp_path / "simplex_mind"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "bootstrap.sh", repo / "scripts" / "bootstrap.sh")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/develop"], check=True)
    base = tmp_path / "fake_python"
    _exe(base, FAKE_PYTHON)
    log = tmp_path / "calls.log"
    windows = os.name == "nt"
    env = os.environ.copy()
    env.pop("HERMES_SESSION_ID", None)
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "FAKE_LOG": log.as_posix(),
        "FAKE_HERMES_EXIT": str(hermes_exit),
        "FAKE_CR": "\r" if windows else "",
        "FAKE_VENV_SUB": "Scripts" if windows else "bin",
        "FAKE_VENV_EXE": "python.exe" if windows else "python",
    })
    if session_id is not None:
        env["HERMES_SESSION_ID"] = session_id
    r = subprocess.run(
        [bash, (repo / "scripts" / "bootstrap.sh").as_posix(),
         "--machine", "D2", "--no-cron", "--python", base.as_posix(), *extra_args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, stdin=subprocess.DEVNULL,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\r" not in r.stdout
    assert "9/10  Hermes Agent wiring (optional)" in r.stdout
    assert expect_substr in r.stdout
    calls = log.read_text(encoding="utf-8").splitlines()
    hermes_calls = [i for i, c in enumerate(calls) if c.endswith("scripts/hermes_setup.py --apply")]
    doctor_calls = [i for i, c in enumerate(calls) if c.endswith("agent_skills/doctor.py")]
    assert bool(hermes_calls) is expect_wired
    assert doctor_calls, calls
    if expect_wired:
        assert hermes_calls[0] < doctor_calls[0]


@has_bash
@pytest.mark.parametrize("extra_args,session_id,expect_wired", [
    (("--hermes",), None, True),
    (("--no-hermes",), "hermes-sess-win", False),
    ((), "hermes-sess-win", True),
])
def test_reexec_forwards_hermes_flags_under_host_bash(tmp_path, extra_args, session_id, expect_wired):
    """SIMP-D2-299: master -> develop --_reexec preserves Hermes flags and HERMES_SESSION_ID on
    the host bash (including Git Bash on Windows)."""
    bash = shutil.which("bash")
    repo = tmp_path / "simplex_mind"
    origin = tmp_path / "origin.git"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "bootstrap.sh", repo / "scripts" / "bootstrap.sh")
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/develop"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "tester"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "tester@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "scripts/bootstrap.sh"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init develop"], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], check=True)
    subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "develop"], check=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "master"], check=True)
    base = tmp_path / "fake_python"
    _exe(base, FAKE_PYTHON)
    log = tmp_path / "calls.log"
    windows = os.name == "nt"
    env = os.environ.copy()
    env.pop("HERMES_SESSION_ID", None)
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "FAKE_LOG": log.as_posix(),
        "FAKE_CR": "\r" if windows else "",
        "FAKE_VENV_SUB": "Scripts" if windows else "bin",
        "FAKE_VENV_EXE": "python.exe" if windows else "python",
    })
    if session_id is not None:
        env["HERMES_SESSION_ID"] = session_id
    r = subprocess.run(
        [bash, (repo / "scripts" / "bootstrap.sh").as_posix(),
         "--machine", "D2", "--no-cron", "--python", base.as_posix(), *extra_args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, stdin=subprocess.DEVNULL,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "switched master -> develop" in r.stdout
    calls = log.read_text(encoding="utf-8").splitlines()
    wired = [c for c in calls if c.endswith("scripts/hermes_setup.py --apply")]
    assert bool(wired) is expect_wired


@posix_stubs
def test_windows_takes_python_from_the_py_launcher_and_builds_venv_scripts(boot):
    r = boot("--machine", "d2")
    assert r.returncode == 0, r.stdout + r.stderr
    calls = boot.calls()
    venv_py = f"{boot.repo}/venv/Scripts/python.exe"
    # newest first, stopping at the first one the launcher has
    assert [c for c in calls if c.startswith("py ")] == [
        "py -3.13 -c import sys; print(sys.executable)",
        "py -3.12 -c import sys; print(sys.executable)"]
    assert f"{boot.base} -m venv {boot.repo}/venv" in calls
    assert f"{venv_py} -m pip install --quiet -r requirements.txt -r requirements-dev.txt -e ." in calls
    for script in ("init.py", "memory/embed_memory.py --content warm-up", "init.py --mark-onboarded",
                   "memory/memory_tree_cli.py maintain", "doctor.py"):
        assert f"{venv_py} src/utils/agent_skills/{script}" in calls, script
    assert not [c for c in calls if c.startswith("python3-stub")]
    assert not (boot.repo / "venv" / "bin").exists()
    # the \r Windows Python prints never reaches the output
    assert "\r" not in r.stdout
    assert f"OK  {boot.base} (3.12.4)" in r.stdout
    assert "venv/ ready — 3.12.4, requirements" in r.stdout
    assert "machine: D2" in (boot.repo / "projects.yaml").read_text(encoding="utf-8")


@posix_stubs
def test_windows_registers_the_tasks(boot):
    r = boot("--machine", "D2")
    assert r.returncode == 0, r.stderr
    assert boot.ps() == [TASKS]
    assert "8/10  scheduled jobs (cron / Task Scheduler)" in r.stdout
    assert "    registered SimplexMind-Ingest (every 5 min)" in r.stdout
    assert not [c for c in boot.calls() if c.startswith("setup_cron")]


@posix_stubs
def test_windows_no_cron_runs_no_powershell(boot):
    r = boot("--machine", "D2", "--no-cron")
    assert r.returncode == 0, r.stderr
    assert boot.ps() is None
    assert "skipped (--no-cron); install later with scripts/setup_windows_tasks.ps1" in r.stdout


@posix_stubs
def test_windows_task_failure_is_a_warning(boot):
    r = boot("--machine", "D2", ps_exit=1)
    assert r.returncode == 0, r.stderr
    assert "WARN scheduled tasks not registered (see above) — setup continues" in r.stdout
    assert "simplex_mind is initialized on machine D2." in r.stdout


@posix_stubs
def test_windows_without_a_launcher_python_names_python_org(boot):
    r = boot("--machine", "D2", py_has="")
    assert r.returncode == 1
    assert "no Python >= 3.10 found through the py launcher" in r.stderr
    assert "https://www.python.org/downloads/windows/" in r.stderr
    assert [c.split()[1] for c in boot.calls() if c.startswith("py ")] == [
        "-3.13", "-3.12", "-3.11", "-3.10", "-3"]
    assert not [c for c in boot.calls() if c.startswith("python3-stub")]


@posix_stubs
def test_windows_python_option_still_overrides(boot):
    r = boot("--machine", "D2", "--python", str(boot.base))
    assert r.returncode == 0, r.stderr
    assert not [c for c in boot.calls() if c.startswith("py ")]
    assert f"{boot.base} -m venv {boot.repo}/venv" in boot.calls()


@posix_stubs
@pytest.mark.parametrize("system", ["Darwin", "Linux"])
def test_macos_and_linux_run_the_same_commands_as_before(boot, system):
    r = boot("--machine", "L1", system=system)
    assert r.returncode == 0, r.stdout + r.stderr
    py = f"{boot.repo}/venv/bin/python"
    base = f"{boot.repo.parent}/stubs/python3.13"
    sk = "src/utils/agent_skills"
    assert boot.calls() == [
        f"{base} -c import sys; sys.exit(sys.version_info < (3, 10))",
        f"{base} -c import platform; print(platform.python_version())",
        f"{base} -m venv {boot.repo}/venv",
        f"{py} -m pip install --quiet --upgrade pip",
        f"{py} -m pip install --quiet -r requirements.txt -r requirements-dev.txt -e .",
        f"{py} -c import sys; print(sys.version.split()[0])",
        f"{py} {sk}/init.py",
        f"{py} {sk}/memory/embed_memory.py --content warm-up",
        "setup_cron ",
        f"{py} {sk}/init.py --mark-onboarded",
        f"{py} {sk}/memory/memory_tree_cli.py maintain",
        f"{py} {sk}/doctor.py",
    ]
    assert "    OK no memories yet: nothing to build or file" in r.stdout
    assert boot.ps() is None
    assert "Use an existing project on this machine" in r.stdout


@posix_stubs
def test_windows_turns_the_drive_letter_path_py_prints_into_one_bash_runs(boot):
    """Review round 1: Windows Python prints sys.executable as C:\\...\\python.exe; a name
    with no '/' is a PATH lookup in bash, so it was never run and step 2 always died."""
    win = "C:\\Users\\tester\\AppData\\Local\\Programs\\Python\\Python312\\python.exe"
    r = boot("--machine", "D2", py_prints=win, cygpath=True)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = boot.calls()
    assert f"cygpath -u {win}" in calls
    assert f"{boot.base} -m venv {boot.repo}/venv" in calls


@posix_stubs
def test_windows_without_cygpath_turns_backslashes_into_slashes(boot):
    """A shell with no cygpath: the backslashes become slashes (C:/.../python.exe in real
    life, which MSYS runs); here the POSIX base written with backslashes comes back whole."""
    r = boot("--machine", "D2", py_prints=str(boot.base).replace("/", "\\"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not [c for c in boot.calls() if c.startswith("cygpath")]
    assert f"{boot.base} -m venv {boot.repo}/venv" in boot.calls()


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_a_failed_memory_tree_upkeep_is_a_warning(boot, system):
    """SIMP-D1-147: the last step runs the upkeep once before the health check; its failure never
    fails the install."""
    r = boot("--machine", "L1", system=system, maintain_exit=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "    WARN memory tree upkeep failed (see above) — setup continues" in r.stdout
    calls = boot.calls()
    upkeep = [i for i, c in enumerate(calls) if c.endswith("memory/memory_tree_cli.py maintain")]
    doctor_run = [i for i, c in enumerate(calls) if c.endswith("agent_skills/doctor.py")]
    assert len(upkeep) == 1 and doctor_run and upkeep[0] < doctor_run[0]
    assert "simplex_mind is initialized on machine L1." in r.stdout


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_embedding_model_is_loaded_once_before_the_scheduled_jobs(boot, system):
    """SIMP-D2-197: step 7 loads the memory system's embedding model through
    embed_memory.py, so a fresh machine downloads it during setup and not inside the
    first memory-recall hook; one OK line."""
    r = boot("--machine", "L1", system=system)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "7/10  embedding model (first run downloads about 130 MB)" in r.stdout
    assert "    OK  embedding model ready (memory/embed_memory.py)" in r.stdout
    assert "OK Success" not in r.stdout
    # the warm-up's OK line sits between its own step header and the scheduled-jobs step
    out = r.stdout
    step7 = out.index("7/10  embedding model")
    ok_line = out.index("    OK  embedding model ready")
    step8 = out.index("8/10  scheduled jobs (cron / Task Scheduler)")
    assert step7 < ok_line < step8
    calls = boot.calls()
    warm = [i for i, c in enumerate(calls) if c.endswith("memory/embed_memory.py --content warm-up")]
    init = [i for i, c in enumerate(calls) if c.endswith("agent_skills/init.py")]
    assert len(warm) == 1 and init[0] < warm[0]
    if system == "Linux":   # the scheduled jobs: setup_cron.sh's stub logs to the same file
        cron = [i for i, c in enumerate(calls) if c.startswith("setup_cron")]
        assert len(cron) == 1 and warm[0] < cron[0]
    else:                   # powershell logs to its own file; it ran after the warm-up's OK line
        assert boot.ps() == [TASKS]
        assert out.index("    registered SimplexMind-Ingest") > ok_line


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_a_failed_embedding_warm_up_is_a_warning(boot, system):
    r = boot("--machine", "L1", system=system, embed_exit=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert ("    WARN embedding model not loaded (fastembed failed: no network) — setup continues; "
            "the first memory write downloads it") in r.stdout
    assert "simplex_mind is initialized on machine L1." in r.stdout


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_hermes_wiring_is_a_noop_outside_hermes_sessions(boot, system):
    """SIMP-D2-299: without HERMES_SESSION_ID or --hermes, step 9 skips cleanly and CI/non-Hermes
    machines stay untouched."""
    r = boot("--machine", "L1", system=system)
    assert r.returncode == 0, r.stdout + r.stderr
    expected_py = "venv/Scripts/python.exe" if system.startswith("MINGW") else "venv/bin/python"
    assert "9/10  Hermes Agent wiring (optional)" in r.stdout
    assert (f"    OK  skipped (not a Hermes session; pass --hermes or run "
            f"{expected_py} scripts/hermes_setup.py --apply later)") in r.stdout
    assert not [c for c in boot.calls() if "hermes_setup.py" in c]


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_hermes_wiring_auto_runs_when_hermes_session_id_is_set(boot, system):
    """SIMP-D2-299: inside Hermes (HERMES_SESSION_ID set), step 9 wires Hermes before doctor."""
    r = boot("--machine", "D2", system=system, hermes_session_id="hermes-sess-42")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\r" not in r.stdout
    assert "9/10  Hermes Agent wiring (optional)" in r.stdout
    assert "    wiring Hermes (HERMES_SESSION_ID detected)" in r.stdout
    assert "    OK done" in r.stdout
    assert "    OK  Hermes wired (scripts/hermes_setup.py --apply)" in r.stdout
    calls = boot.calls()
    expected_py = (f"{boot.repo}/venv/Scripts/python.exe" if system.startswith("MINGW")
                   else f"{boot.repo}/venv/bin/python")
    hermes_call = f"{expected_py} scripts/hermes_setup.py --apply"
    assert hermes_call in calls
    hermes_idx = calls.index(hermes_call)
    doctor_idx = next(i for i, c in enumerate(calls) if c.endswith("agent_skills/doctor.py"))
    assert hermes_idx < doctor_idx
    if system == "Linux":
        cron_idx = next(i for i, c in enumerate(calls) if c.startswith("setup_cron"))
        assert cron_idx < hermes_idx


@posix_stubs
def test_whitespace_hermes_session_id_is_treated_as_unset(boot):
    r = boot("--machine", "L1", system="Linux", hermes_session_id="   \t ")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "skipped (not a Hermes session" in r.stdout
    assert not [c for c in boot.calls() if "hermes_setup.py" in c]


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_hermes_flag_wires_without_session_id(boot, system):
    r = boot("--machine", "D2", "--hermes", system=system)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "    wiring Hermes (--hermes)" in r.stdout
    assert "    OK  Hermes wired (scripts/hermes_setup.py --apply)" in r.stdout
    expected_py = (f"{boot.repo}/venv/Scripts/python.exe" if system.startswith("MINGW")
                   else f"{boot.repo}/venv/bin/python")
    assert f"{expected_py} scripts/hermes_setup.py --apply" in boot.calls()


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_no_hermes_flag_skips_even_with_hermes_session_id(boot, system):
    r = boot("--machine", "D2", "--no-hermes", system=system, hermes_session_id="hermes-sess-42")
    assert r.returncode == 0, r.stdout + r.stderr
    expected_py = "venv/Scripts/python.exe" if system.startswith("MINGW") else "venv/bin/python"
    assert (f"    OK  skipped (--no-hermes); wire later with "
            f"{expected_py} scripts/hermes_setup.py --apply") in r.stdout
    assert not [c for c in boot.calls() if "hermes_setup.py" in c]


@posix_stubs
@pytest.mark.parametrize("system", ["Linux", "MINGW64_NT-10.0-19045"])
def test_failed_hermes_wiring_warns_and_continues(boot, system):
    """SIMP-D2-299: missing Hermes config.yaml warns and continues so bootstrap still finishes."""
    r = boot("--machine", "D2", "--hermes", system=system, hermes_exit=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "\r" not in r.stdout
    assert "    ERROR no /fake/hermes/config.yaml: start hermes once" in r.stdout
    assert "    WARN Hermes wiring did not complete (see above) — setup continues" in r.stdout
    assert any(c.endswith("agent_skills/doctor.py") for c in boot.calls())
    assert "simplex_mind is initialized on machine D2." in r.stdout


@posix_stubs
@pytest.mark.parametrize("extra_args,session_id,expect_wired", [
    (("--hermes",), None, True),
    (("--no-hermes",), "hermes-sess-42", False),
    ((), "hermes-sess-42", True),
])
def test_reexec_forwards_hermes_flags_across_branch_switch(boot, tmp_path, extra_args, session_id, expect_wired):
    """SIMP-D2-299: switching master -> develop re-execs bootstrap.sh and preserves Hermes intent."""
    repo = boot.repo
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "tester"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "tester@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "scripts/bootstrap.sh", "scripts/setup_cron.sh"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init develop"], check=True)
    subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], check=True)
    subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "develop"], check=True)
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "master"], check=True)
    r = boot("--machine", "L1", "--no-cron", *extra_args, system="Linux", hermes_session_id=session_id)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "switched master -> develop" in r.stdout
    wired = [c for c in boot.calls() if c.endswith("scripts/hermes_setup.py --apply")]
    assert bool(wired) is expect_wired
