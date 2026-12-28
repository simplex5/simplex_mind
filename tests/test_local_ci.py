"""simplex ci: local CI per machine, posted as a GitHub commit status (SIMP-L3-059).

No nested pytest of the brain and no network: the steps are injected and every gh call
goes through a fake _gh."""
import json
import subprocess

import pytest

import local_ci
from simplex_cli import cli


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A one-commit repo with a GitHub origin and an untracked file; records go to tmp."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")
    _git(r, "remote", "add", "origin", "git@github.com:acme/brain.git")
    (r / "committed.txt").write_text("in git\n", encoding="utf-8")
    _git(r, "add", "committed.txt")
    _git(r, "commit", "-q", "-m", "first")
    (r / "untracked.txt").write_text("not in git\n", encoding="utf-8")
    monkeypatch.setenv("SIMPLEX_CI_DIR", str(tmp_path / "ci-records"))
    # run_ci's mkdtemp lands in tmp_path: a --keep run must not leave a folder in the real temp dir
    monkeypatch.setattr(local_ci.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(local_ci, "_machine", lambda: "T9")
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Linux")
    monkeypatch.setattr(local_ci.platform, "python_version", lambda: "3.13.1")
    return {"path": r, "sha": _git(r, "rev-parse", "HEAD"), "records": tmp_path / "ci-records"}


NOT_LOGGED_IN = ("To get started with GitHub CLI, please run:  gh auth login\n"
                 "Alternatively, populate the GH_TOKEN environment variable with a GitHub API authentication token.")


class FakeGH:
    """Stands in for _gh, answering as gh does: installed or not, logged in or not, what
    `gh auth status` exits with (gh exits 1 when ANY account on any host has a problem),
    the commits GitHub knows and how an unknown one is answered, the statuses."""

    def __init__(self, installed=True, logged_in=True, known=(), statuses=None, api_ok=True,
                 auth_status_rc=None, lookup_error="gh: No commit found for SHA: {sha} (HTTP 422)"):
        self.installed, self.logged_in, self.known = installed, logged_in, set(known)
        self.statuses, self.api_ok, self.calls = statuses or [], api_ok, []
        self.auth_status_rc = (0 if logged_in else 1) if auth_status_rc is None else auth_status_rc
        self.lookup_error = lookup_error

    def __call__(self, args):
        self.calls.append(list(args))
        if not self.installed:
            raise local_ci.CIUnavailable("gh not found — install the GitHub CLI, then run: gh auth login")
        if args[:2] == ["auth", "status"]:
            return subprocess.CompletedProcess(args, self.auth_status_rc, "", "")
        if not self.logged_in:
            return subprocess.CompletedProcess(args, 4, "", NOT_LOGGED_IN)
        if not self.api_ok:
            return subprocess.CompletedProcess(args, 1, "", "gh: Server Error\n(HTTP 500)")
        if args[:2] == ["api", "user"]:
            return subprocess.CompletedProcess(args, 0, "someone\n", "")
        if args[1] == "-X":
            return subprocess.CompletedProcess(args, 0, "{}", "")
        path = args[1]
        if path.endswith("/statuses?per_page=100"):
            return subprocess.CompletedProcess(args, 0, json.dumps(self.statuses), "")
        sha = path.rsplit("/", 1)[-1]
        if sha in self.known:
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 1, "", self.lookup_error.format(sha=sha))

    def posts(self):
        return [c for c in self.calls if c[:3] == ["api", "-X", "POST"]]


def _ok(detail=""):
    return lambda ctx: local_ci.StepResult(True, detail, "fine")


def _bad(detail):
    return lambda ctx: local_ci.StepResult(False, detail, "line a\nline b\nE   assert 1 == 2")


def _run(repo, steps, **kw):
    lines = []
    rc = local_ci.run_ci(repo["path"], steps=steps, out=lines.append, **kw)
    return rc, "\n".join(lines)


def _field(post, name):
    return next(a.split("=", 1)[1] for a in post if a.startswith(f"{name}="))


# ── os, origin, clone ────────────────────────────────────────────────────────

@pytest.mark.parametrize("system,context", [("Darwin", "local-ci/macos"), ("Linux", "local-ci/linux"),
                                            ("Windows", "local-ci/windows")])
def test_os_context_maps_the_platform(monkeypatch, system, context):
    monkeypatch.setattr(local_ci.platform, "system", lambda: system)
    assert local_ci.os_context() == context
    assert context in local_ci.REQUIRED_CONTEXTS


@pytest.mark.parametrize("url", ["git@github.com:acme/brain.git", "git@github.com:acme/brain",
                                 "https://github.com/acme/brain.git", "https://github.com/acme/brain\n",
                                 "https://github.com/acme/brain/"])
def test_both_origin_forms_parse(url):
    assert local_ci.parse_github_slug(url) == "acme/brain"


def test_a_non_github_origin_does_not_parse():
    assert local_ci.parse_github_slug("https://gitlab.com/acme/brain.git") is None


def test_clone_holds_committed_files_only_at_the_sha(repo, tmp_path):
    (repo["path"] / "committed.txt").write_text("second\n", encoding="utf-8")
    _git(repo["path"], "commit", "-q", "-am", "second")                       # HEAD moves past the sha
    (repo["path"] / "committed.txt").write_text("edited, uncommitted\n", encoding="utf-8")
    clone = local_ci.clone_at(repo["path"], repo["sha"], tmp_path / "clone")
    assert (clone / "committed.txt").read_text(encoding="utf-8") == "in git\n"
    assert not (clone / "untracked.txt").exists()
    assert _git(clone, "rev-parse", "HEAD") == repo["sha"]


# ── the step runner ──────────────────────────────────────────────────────────

def test_green_run_records_posts_success_and_exits_0(repo, monkeypatch):
    gh = FakeGH(known={repo["sha"]})
    monkeypatch.setattr(local_ci, "_gh", gh)
    seen = []

    def look(ctx):
        seen.append(sorted(p.name for p in ctx["clone"].iterdir()))
        return local_ci.StepResult(True, "1423 passed")
    rc, out = _run(repo, [("ruff", _ok()), ("pytest", look), ("fresh-clone", _ok())])
    assert rc == 0
    assert "committed.txt" in seen[0] and "untracked.txt" not in seen[0]      # steps ran in the clone
    assert "[ OK ] pytest 1423 passed (" in out and "RESULT: GREEN" in out
    record = json.loads((repo["records"] / f"{repo['sha']}-linux.json").read_text(encoding="utf-8"))
    assert record["state"] == "success" and record["context"] == "local-ci/linux"
    assert record["machine"] == "T9" and record["python"] == "3.13.1" and record["ref"] == "HEAD"
    assert [s["name"] for s in record["steps"]] == ["ruff", "pytest", "fresh-clone"]
    assert record["description"].startswith("T9 py3.13.1: ruff ok, pytest 1423 passed, fresh-clone ok (")
    [post] = gh.posts()
    assert post[3] == f"repos/acme/brain/statuses/{repo['sha']}"
    assert _field(post, "state") == "success" and _field(post, "context") == "local-ci/linux"
    assert _field(post, "description") == record["description"]


def test_red_run_stops_at_the_failing_step_and_exits_1(repo, monkeypatch):
    gh = FakeGH(known={repo["sha"]})
    monkeypatch.setattr(local_ci, "_gh", gh)
    later = []
    rc, out = _run(repo, [("ruff", _ok()), ("pytest", _bad("3 failed, 1420 passed")),
                          ("fresh-clone", lambda ctx: later.append(1))])
    assert rc == 1 and later == []
    assert "[FAIL] pytest 3 failed, 1420 passed (" in out and "E   assert 1 == 2" in out
    [post] = gh.posts()
    assert _field(post, "state") == "failure"
    assert _field(post, "description") == "T9 py3.13.1: FAILED pytest (3 failed, 1420 passed)"
    record = json.loads((repo["records"] / f"{repo['sha']}-linux.json").read_text(encoding="utf-8"))
    assert [s["state"] for s in record["steps"]] == ["ok", "failed"]


def test_a_crashing_step_is_a_failure(repo, monkeypatch):
    gh = FakeGH(known={repo["sha"]})
    monkeypatch.setattr(local_ci, "_gh", gh)

    def boom(ctx):
        raise RuntimeError("kaput")
    rc, out = _run(repo, [("ruff", boom)])
    assert rc == 1 and "FAILED ruff (crashed (RuntimeError))" in _field(gh.posts()[0], "description")


def test_temp_folder_is_removed_unless_kept(repo, monkeypatch, tmp_path):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(known={repo["sha"]}))
    clones = []
    step = [("ruff", lambda ctx: clones.append(ctx["tmp"]) or local_ci.StepResult(True))]
    _run(repo, step)
    assert not clones[0].exists()
    rc, out = _run(repo, step, keep=True)
    assert clones[1].exists() and f"kept: {clones[1]}" in out
    assert clones[1].parent == tmp_path.resolve()               # the kept folder is the test's own


def test_description_stays_within_140_characters():
    steps = [{"name": "pytest", "state": "failed", "seconds": 1.0, "detail": "x" * 400}]
    text = local_ci.describe("L3", "3.13.1", steps, 10)
    assert len(text) == 140 and text.startswith("L3 py3.13.1: FAILED pytest (xxx") and text.endswith("...")
    green = [{"name": "ruff", "state": "ok", "seconds": 1.0, "detail": ""},
             {"name": "bootstrap", "state": "skipped", "seconds": 0.0, "detail": "skipped"}]
    assert local_ci.describe("L3", "3.13.1", green, 185) == "L3 py3.13.1: ruff ok, bootstrap skipped (3m05s)"


def test_pytest_summary_reads_the_last_summary_line():
    out = "....F\nFAILED tests/x.py::t\n3 failed, 1420 passed, 2 warnings in 50.12s\n"
    assert local_ci.pytest_summary(out) == "3 failed, 1420 passed, 2 warnings"
    assert local_ci.pytest_summary("....\n1423 passed in 49.61s\n") == "1423 passed"
    assert local_ci.pytest_summary("no summary here") == ""


def _fake_run(answers, calls):
    def fake(cmd, cwd, env, stdin_text=None):
        calls.append(cmd)
        code, text = answers.pop(0)
        return subprocess.CompletedProcess(cmd, code, text, None)
    return fake


def _fake_run_capture(answers, calls):
    def fake(cmd, cwd, env, stdin_text=None):
        calls.append({"cmd": cmd, "cwd": cwd, "env": dict(env), "stdin_text": stdin_text})
        code, stdout, stderr = answers.pop(0)
        return subprocess.CompletedProcess(cmd, code, stdout, stderr)
    return fake


def _write_agy_hooks(root, session_start_cmd=None):
    hooks_dir = root / ".agents"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    if session_start_cmd is None:
        session_start_cmd = (
            r"..\venv\Scripts\python.exe ..\src\utils\agent_skills\antigravity_hooks.py SessionStart"
            " || ../venv/bin/python ../src/utils/agent_skills/antigravity_hooks.py SessionStart"
            r" || py ..\src\utils\agent_skills\antigravity_hooks.py SessionStart"
            " || python3 ../src/utils/agent_skills/antigravity_hooks.py SessionStart"
            " || python ../src/utils/agent_skills/antigravity_hooks.py SessionStart"
        )
    data = {"simplex-mind": {"SessionStart": [{"type": "command", "command": session_start_cmd, "timeout": 30}]}}
    (hooks_dir / "hooks.json").write_text(json.dumps(data), encoding="utf-8")


_BARE_AGY_OK = json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": "ONBOARDING INCOMPLETE: fresh clone"}}]})
_BOOT_AGY_OK = json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": "# Session Digest"}}]})


@pytest.mark.parametrize("code,text,ok,detail", [
    (1, "[FAIL] onboarding: fresh clone detected", True, ""),
    (0, "RESULT: HEALTHY", False, "doctor exited 0 on a bare checkout"),
    (1, "[FAIL] onboarding: config.json missing", False, "doctor did not say fresh clone")])
def test_fresh_clone_step_needs_a_nonzero_doctor_that_says_fresh_clone(monkeypatch, tmp_path, code, text,
                                                                       ok, detail):
    _write_agy_hooks(tmp_path)
    calls, cap_calls = [], []
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, ""), (code, text)], calls))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BARE_AGY_OK, "fallback stderr\n")], cap_calls))
    res = local_ci.step_fresh_clone({"clone": tmp_path, "env": {"PYTHONPATH": "/x", "HERMES_HOME": "/h"}})
    assert (res.ok, res.detail) == (ok, detail)
    assert calls[0][1:] == ["src/utils/agent_skills/memory/session_digest.py", "--hook"]
    assert calls[1][1:] == ["-m", "simplex_cli", "doctor"]
    assert len(cap_calls) == 1
    assert cap_calls[0]["cwd"] == tmp_path / ".agents"
    assert "PYTHONPATH" not in cap_calls[0]["env"]
    assert cap_calls[0]["env"]["HERMES_HOME"] == "/h"


def test_fresh_clone_step_agy_hooks_failures(monkeypatch, tmp_path):
    # Missing .agents/hooks.json
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "")], []))
    res = local_ci.step_fresh_clone({"clone": tmp_path, "env": {}})
    assert not res.ok and ".agents/hooks.json" in res.detail

    # Non-zero exit from agy SessionStart
    _write_agy_hooks(tmp_path)
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "")], []))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(1, "", "err")], []))
    res = local_ci.step_fresh_clone({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail) == (False, "agy SessionStart hook failed on bare clone")

    # Invalid JSON / non-dict JSON
    for bad_stdout in ("not json", "[]"):
        monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "")], []))
        monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, bad_stdout, "")], []))
        res = local_ci.step_fresh_clone({"clone": tmp_path, "env": {}})
        assert (res.ok, res.detail) == (False, "agy SessionStart hook emitted invalid JSON")

    # Valid JSON missing ONBOARDING INCOMPLETE
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "")], []))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, "{}", "")], []))
    res = local_ci.step_fresh_clone({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail) == (False, "agy SessionStart hook missed ONBOARDING INCOMPLETE")


def _install_command():
    from memory.session_digest import venv_install_command
    return venv_install_command()


def test_ruff_step_names_the_install_command_when_ruff_is_not_in_the_venv(monkeypatch, tmp_path):
    """SIMP-L3-010: the step went red with a bare `No module named ruff`."""
    monkeypatch.setattr(local_ci, "_run", _fake_run([(1, "/venv/bin/python: No module named ruff\n")], []))
    res = local_ci.step_ruff({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail) == (False, f"ruff not installed in the venv; run {_install_command()}")
    assert "-r requirements.txt -r requirements-dev.txt -e ." in res.detail


def test_ruff_step_names_the_install_command_when_no_executable_is_found(monkeypatch, tmp_path):
    def gone(cmd, cwd, env, stdin_text=None):
        raise FileNotFoundError(2, "No such file or directory", cmd[0])
    monkeypatch.setattr(local_ci, "_run", gone)
    res = local_ci.step_ruff({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail) == (False, f"ruff not installed in the venv; run {_install_command()}")


def test_ruff_step_reports_lint_errors_as_before(monkeypatch, tmp_path):
    lint = "src/a.py:1:1: F401 `os` imported but unused\nFound 1 error.\n"
    monkeypatch.setattr(local_ci, "_run", _fake_run([(1, lint)], []))
    res = local_ci.step_ruff({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail, res.output) == (False, "Found 1 error.", lint)


def test_pytest_step_never_adds_q_and_reports_the_counts(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(local_ci, "pytest_parallel_args", lambda python: [])
    monkeypatch.setattr(local_ci, "_run", _fake_run([(1, "F.\n1 failed, 1 passed in 0.10s\n")], calls))
    res = local_ci.step_pytest({"clone": tmp_path, "env": {}})
    assert (res.ok, res.detail) == (False, "1 failed, 1 passed")
    assert calls[0][1:] == ["-m", "pytest"]


def test_pytest_step_runs_in_parallel_when_xdist_is_there(monkeypatch, tmp_path):
    calls, probed = [], []
    monkeypatch.setattr(local_ci, "pytest_parallel_args", lambda python: probed.append(python) or ["-n", "auto"])
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "3 passed in 0.10s\n")], calls))
    assert local_ci.step_pytest({"clone": tmp_path, "env": {}}).ok
    assert calls[0][1:] == ["-m", "pytest", "-n", "auto"]
    assert probed == [local_ci.sys.executable]


@pytest.mark.parametrize("code,args", [(0, ["-n", "auto"]), (1, [])])
def test_parallel_args_follow_the_probe_exit_code(monkeypatch, code, args):
    seen = []

    def fake(cmd, **kw):
        seen.append((cmd, kw.get("timeout")))
        return subprocess.CompletedProcess(cmd, code, "", "")
    monkeypatch.setattr(local_ci.subprocess, "run", fake)
    assert local_ci.pytest_parallel_args("/some/python") == args
    assert seen[0][0] == ["/some/python", "-c", "import xdist"]
    assert seen[0][1] and seen[0][1] <= 10


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired(["p"], 10), FileNotFoundError("no such python"),
                                 PermissionError("denied")])
def test_parallel_args_are_empty_when_the_probe_fails(monkeypatch, exc):
    def fake(cmd, **kw):
        raise exc
    monkeypatch.setattr(local_ci.subprocess, "run", fake)
    assert local_ci.pytest_parallel_args("/some/python") == []


def test_parallel_args_probe_a_real_interpreter(tmp_path):
    # A missing interpreter means serial; the running one answers as its own xdist does.
    assert local_ci.pytest_parallel_args(str(tmp_path / "no-such-python")) == []
    want = ["-n", "auto"] if _xdist_importable() else []
    assert local_ci.pytest_parallel_args(local_ci.sys.executable) == want


def _xdist_importable() -> bool:
    import importlib.util
    return importlib.util.find_spec("xdist") is not None


def test_bootstrap_step_is_opt_in(monkeypatch):
    for system in ("Linux", "Windows"):
        monkeypatch.setattr(local_ci.platform, "system", lambda s=system: s)
        assert local_ci.step_bootstrap({"bootstrap": False}).skipped


def test_bootstrap_step_runs_the_cloud_job_in_its_own_clone(monkeypatch, tmp_path):
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Linux")
    clone = tmp_path / "bootstrap"
    _write_agy_hooks(clone)
    monkeypatch.setattr(local_ci, "clone_at", lambda root, sha, dest: dest)
    calls, cap_calls = [], []
    answers = [
        (0, ""),
        (0, ""),
        (0, ""),
        (0, str(clone / "venv") + "\n"),
        (0, str(clone / "venv") + "\n"),
        (0, "OK 20 Antigravity brain agent(s) in sync\n"),
        (0, "# >>> block"),
        (0, "READINESS: PASS\n"),
    ]
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(answers), calls))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BOOT_AGY_OK, "")], cap_calls))
    ctx = {"bootstrap": True, "repo_root": tmp_path, "sha": "abc", "tmp": tmp_path}
    res = local_ci.step_bootstrap(ctx)
    assert res.ok and not res.skipped
    boot = ["bash", "scripts/bootstrap.sh", "--machine", "C1", "--no-cron", "--stay-on-branch"]
    assert calls[0] == boot and calls[1] == boot
    assert calls[2] == [str(clone / "venv" / "bin" / "python"), "src/utils/agent_skills/doctor.py"]
    assert calls[3] == ["sh", "-c", local_ci._HOOK_INTERPRETER]
    assert "venv/bin/python" in calls[3][2]
    assert calls[4] == ["../venv/bin/python", "-c", "import sys, yaml, fastembed; print(sys.prefix)"]
    assert calls[5] == [str(clone / "venv" / "bin" / "python"), "-m", "simplex_cli", "agents", "sync", "--check"]
    assert calls[6] == ["bash", "scripts/setup_cron.sh", "--print"]
    assert calls[7] == ["bash", "scripts/readiness_check.sh"]
    assert len(calls) == 8
    assert len(cap_calls) == 1 and cap_calls[0]["cwd"] == clone / ".agents"
    calls.clear()                                            # the hook interpreter is not the venv
    monkeypatch.setattr(local_ci, "_run", _fake_run([(0, "")] * 3 + [(0, "/usr\n")], calls))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, "hook interpreter is not the venv")
    calls.clear()                                            # the readiness check fails: its verdict line
    answers[-1] = (1, "==> doctor\nREADINESS: FAIL - relay with readiness-demo on\n")
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(answers), calls))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BOOT_AGY_OK, "")], []))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, "READINESS: FAIL - relay with readiness-demo on")
    assert "$ readiness_check.sh (exit 1)" in res.output


def test_bootstrap_step_on_windows_uses_git_bash_and_the_venv_scripts_python(monkeypatch, tmp_path):
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Windows")
    git_bash = r"C:\Program Files\Git\bin\bash.exe"
    monkeypatch.setattr(local_ci, "_bash", lambda: git_bash)
    clone = tmp_path / "bootstrap"
    _write_agy_hooks(clone)
    monkeypatch.setattr(local_ci, "clone_at", lambda root, sha, dest: dest)
    calls, cap_calls = [], []
    answers = [
        (0, ""),
        (0, ""),
        (0, ""),
        (0, str(clone / "venv") + "\r\n"),
        (0, str(clone / "venv") + "\r\n"),
        (0, "OK\r\n"),
        (0, "READINESS: PASS\r\n"),
    ]
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(answers), calls))
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BOOT_AGY_OK, "")], cap_calls))
    res = local_ci.step_bootstrap({"bootstrap": True, "repo_root": tmp_path, "sha": "abc", "tmp": tmp_path})
    assert res.ok and not res.skipped
    boot = [git_bash, "scripts/bootstrap.sh", "--machine", "C1", "--no-cron", "--stay-on-branch"]
    assert calls[0] == boot and calls[1] == boot
    assert calls[2] == [str(clone / "venv" / "Scripts" / "python.exe"), "src/utils/agent_skills/doctor.py"]
    assert calls[3] == [git_bash, "-c", local_ci._HOOK_INTERPRETER_WINDOWS]
    assert 'venv/Scripts/python.exe"; [ -f "$P" ] || P=py;' in calls[3][2]
    assert calls[4] == ["cmd", "/c", r"..\venv\Scripts\python.exe", "-c",
                        "import sys, yaml, fastembed; print(sys.prefix)"]
    assert calls[5] == [str(clone / "venv" / "Scripts" / "python.exe"), "-m", "simplex_cli", "agents", "sync", "--check"]
    assert calls[6] == [git_bash, "scripts/readiness_check.sh"]      # no setup_cron.sh --print on Windows
    assert len(calls) == 7
    assert len(cap_calls) == 1 and cap_calls[0]["cmd"][:2] == ["cmd", "/c"]


def test_bootstrap_step_agy_and_agents_sync_failures(monkeypatch, tmp_path):
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Linux")
    clone = tmp_path / "bootstrap"
    monkeypatch.setattr(local_ci, "clone_at", lambda root, sha, dest: dest)
    ctx = {"bootstrap": True, "repo_root": tmp_path, "sha": "abc", "tmp": tmp_path}
    base_ok = [(0, "")] * 3 + [(0, str(clone / "venv") + "\n")]

    # Missing .agents/hooks.json
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(base_ok), []))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, ".agents/hooks.json missing")

    # Venv arm after system fallback
    _write_agy_hooks(clone, "python ../src/utils/agent_skills/antigravity_hooks.py SessionStart || ../venv/bin/python x")
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(base_ok), []))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, "agy hooks.json missing venv-first arm")

    # Venv probe returns non-venv prefix
    _write_agy_hooks(clone)
    monkeypatch.setattr(local_ci, "_run", _fake_run(list(base_ok) + [(0, "/usr\n")], []))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, "agy hook interpreter is not the venv")

    # Live SessionStart non-zero exit / invalid JSON / missing Session Digest / still ONBOARDING INCOMPLETE
    for cap_ans, want in [
        ((1, "", "err"), "agy SessionStart hook failed after bootstrap"),
        ((0, "bad-json", ""), "agy SessionStart hook emitted invalid JSON"),
        ((0, "{}", ""), "agy SessionStart hook missed Session Digest"),
        ((0, json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": "# Session Digest\nONBOARDING INCOMPLETE"}}]}), ""),
         "agy SessionStart hook still reports ONBOARDING INCOMPLETE"),
    ]:
        monkeypatch.setattr(local_ci, "_run", _fake_run(list(base_ok) + [(0, str(clone / "venv") + "\n")], []))
        monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([cap_ans], []))
        res = local_ci.step_bootstrap(ctx)
        assert (res.ok, res.detail) == (False, want)

    # agents sync --check fails
    monkeypatch.setattr(
        local_ci,
        "_run",
        _fake_run(list(base_ok) + [(0, str(clone / "venv") + "\n"), (1, "DRIFT\n")], []),
    )
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BOOT_AGY_OK, "")], []))
    res = local_ci.step_bootstrap(ctx)
    assert (res.ok, res.detail) == (False, "agents sync --check exit 1")


def test_windows_hook_probe_matches_the_settings_hooks():
    """The probe is the Windows arm every hook in .claude/settings.json runs (piece 2)."""
    import json
    settings = json.loads((local_ci.REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    command = settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    windows_arm = local_ci._HOOK_INTERPRETER_WINDOWS.split('"$P" -c')[0]
    posix_arm = local_ci._HOOK_INTERPRETER.split('"$P" -c')[0]
    assert windows_arm in command and posix_arm in command


def test_bash_on_windows_is_git_bash_never_a_bare_name_first(monkeypatch, tmp_path):
    import agent_bench
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Linux")
    assert local_ci._bash() == "bash"
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Windows")
    monkeypatch.setattr(agent_bench, "git_bash_path", lambda: r"D:\Git\bin\bash.exe")
    assert local_ci._bash() == r"D:\Git\bin\bash.exe"
    monkeypatch.setattr(agent_bench, "git_bash_path", lambda: None)
    monkeypatch.setattr(agent_bench, "DEFAULT_GIT_BASH", tmp_path / "absent" / "bash.exe")
    assert local_ci._bash() is None                          # never a bare bash: it may be WSL's
    fake = tmp_path / "bash.exe"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr(agent_bench, "DEFAULT_GIT_BASH", fake)
    assert local_ci._bash() == str(fake)


def test_bootstrap_step_on_windows_refuses_without_git_bash(monkeypatch, tmp_path):
    monkeypatch.setattr(local_ci.platform, "system", lambda: "Windows")
    monkeypatch.setattr(local_ci, "_bash", lambda: None)
    cloned, calls = [], []
    monkeypatch.setattr(local_ci, "clone_at", lambda root, sha, dest: cloned.append(dest) or dest)
    monkeypatch.setattr(local_ci, "_run", _fake_run([], calls))
    res = local_ci.step_bootstrap({"bootstrap": True, "repo_root": tmp_path, "sha": "abc", "tmp": tmp_path})
    assert (res.ok, res.skipped) == (False, False)
    assert res.detail == "no Git Bash: set CLAUDE_CODE_GIT_BASH_PATH"
    assert "CLAUDE_CODE_GIT_BASH_PATH" in res.output and "WSL" in res.output
    assert cloned == [] and calls == []                      # refused before anything is cloned or run


# ── reporting ────────────────────────────────────────────────────────────────

def test_unknown_commit_warns_push_first_and_report_posts_it_later(repo, monkeypatch):
    gh = FakeGH(known=())
    monkeypatch.setattr(local_ci, "_gh", gh)
    rc, out = _run(repo, [("ruff", _ok())])
    assert rc == 0                                          # the tests decide the exit code
    assert f"WARN {repo['sha'][:12]} is not on GitHub yet — push it, then run: simplex ci report" in out
    assert gh.posts() == []
    gh.known.add(repo["sha"])                               # pushed
    lines = []
    assert local_ci.report_cmd(repo["path"], out=lines.append) == 0
    [post] = gh.posts()
    assert _field(post, "state") == "success" and post[3].endswith(repo["sha"])
    assert any(line.startswith("OK reported local-ci/linux success") for line in lines)


def test_gh_missing_still_records_warns_and_exits_by_the_tests(repo, monkeypatch):
    gh = FakeGH(installed=False)
    monkeypatch.setattr(local_ci, "_gh", gh)
    rc, out = _run(repo, [("ruff", _bad("Found 2 errors."))])
    assert rc == 1
    assert "WARN not reported:" in out and "gh auth login" in out
    assert (repo["records"] / f"{repo['sha']}-linux.json").exists()


def test_gh_not_logged_in_warns_with_the_login_command(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(logged_in=False, known={repo["sha"]}))
    rc, out = _run(repo, [("ruff", _ok())])
    assert rc == 0 and "WARN not reported: GitHub commit lookup failed: To get started with GitHub CLI" in out
    assert "check: gh auth status, or run: gh auth login; afterwards run: simplex ci report" in out
    assert "is not on GitHub yet" not in out


def test_a_failing_gh_auth_status_with_a_working_api_still_reports(repo, monkeypatch):
    """gh auth status exits 1 when another account or host has a problem; the token in use works."""
    gh = FakeGH(known={repo["sha"]}, auth_status_rc=1)
    monkeypatch.setattr(local_ci, "_gh", gh)
    assert local_ci.gh_problem() is None
    rc, out = _run(repo, [("ruff", _ok())])
    assert rc == 0 and "OK reported local-ci/linux success" in out and len(gh.posts()) == 1
    monkeypatch.setattr(local_ci, "_gh", FakeGH(statuses=NEWEST_FIRST, auth_status_rc=1))
    assert local_ci.ci_states(repo["sha"], repo["path"])["local-ci/macos"] == "success"


def test_an_api_failure_carries_ghs_own_error(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(api_ok=False))
    problem = local_ci.gh_problem()
    assert problem == ("gh api user failed: gh: Server Error (HTTP 500) — "
                       "check: gh auth status, or run: gh auth login")
    with pytest.raises(local_ci.CIUnavailable) as exc:
        local_ci.ci_states(repo["sha"], repo["path"])
    assert "GitHub API call failed: gh: Server Error (HTTP 500)" in str(exc.value)
    assert "not logged in" not in str(exc.value)
    long = subprocess.CompletedProcess([], 1, "", "x" * 500)
    assert len(local_ci._api_error(long)) == local_ci.API_ERROR_CHARS


def test_a_lookup_failure_that_is_not_a_missing_commit_is_not_push_first(repo, monkeypatch):
    """A 404 from a token that cannot see the private repo, a 5xx or a rate limit is not 'push it'."""
    gh = FakeGH(lookup_error="gh: Not Found (HTTP 404)")
    monkeypatch.setattr(local_ci, "_gh", gh)
    rc, out = _run(repo, [("ruff", _ok())])
    assert rc == 0 and gh.posts() == []
    assert "is not on GitHub yet" not in out
    assert "WARN not reported: GitHub commit lookup failed: gh: Not Found (HTTP 404)" in out
    assert "check: gh auth status, or run: gh auth login" in out


def test_steps_run_without_the_sessions_project_and_env_file(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(known={repo["sha"]}))
    monkeypatch.setenv("CLAUDE_ENV_FILE", "/live/session/env")
    monkeypatch.setenv("SIMPLEX_PROJECT", "someproject")
    monkeypatch.setenv("CLAUDE_PID", "4321")      # Claude Code's process id (SIMP-D2-211)
    monkeypatch.setenv("HERMES_SESSION_ID", "local-abc")   # a Hermes terminal (SIMP-D1-260)
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy-conv-1")   # Antigravity CLI (SIMP-D2-285)
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "agy-root-0")   # Antigravity subagent (SIMP-D1-341)
    monkeypatch.setenv("PYTHONPATH", "/elsewhere")
    seen = {}
    _run(repo, [("ruff", lambda ctx: seen.update(ctx["env"]) or local_ci.StepResult(True))])
    assert "CLAUDE_ENV_FILE" not in seen and "SIMPLEX_PROJECT" not in seen
    assert "CLAUDE_PID" not in seen and "HERMES_SESSION_ID" not in seen
    assert "ANTIGRAVITY_CONVERSATION_ID" not in seen
    assert "ANTIGRAVITY_ROOT_CONVERSATION_ID" not in seen
    assert "ANTIGRAVITY_ROOT_CONVERSATION_ID" in local_ci._RUNNER_UNSET
    assert seen["PYTHONPATH"].split(local_ci.os.pathsep)[0].endswith("src")
    assert seen["PYTHONPATH"].split(local_ci.os.pathsep)[1] == "/elsewhere"


def test_clone_env_and_bootstrap_isolate_hermes_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "host-hermes"))
    monkeypatch.setenv("HERMES_DATA_DIR_SUFFIX", "_dev")
    clone = tmp_path / "brain"
    env = local_ci._clone_env(clone)
    assert env["HERMES_HOME"] == str(tmp_path / "hermes-home")
    assert (tmp_path / "hermes-home").is_dir()
    assert "HERMES_DATA_DIR_SUFFIX" not in env

    custom = tmp_path / "custom-hermes"
    env2 = local_ci._clone_env(clone, hermes_home=custom)
    assert env2["HERMES_HOME"] == str(custom) and custom.is_dir()

    monkeypatch.setattr(local_ci.platform, "system", lambda: "Linux")
    boot_tmp = tmp_path / "boot-tmp"
    boot_clone = boot_tmp / "bootstrap"
    _write_agy_hooks(boot_clone)
    monkeypatch.setattr(local_ci, "clone_at", lambda root, sha, dest: dest)
    seen_envs = []

    def fake_run(cmd, cwd, env, stdin_text=None):
        seen_envs.append(dict(env))
        text = str(boot_clone / "venv") + "\n" if len(seen_envs) in (4, 5) else ""
        return subprocess.CompletedProcess(cmd, 0, text, None)

    monkeypatch.setattr(local_ci, "_run", fake_run)
    monkeypatch.setattr(local_ci, "_run_capture", _fake_run_capture([(0, _BOOT_AGY_OK, "")], []))
    res = local_ci.step_bootstrap({"bootstrap": True, "repo_root": tmp_path, "sha": "abc", "tmp": boot_tmp})
    assert res.ok
    assert all(e["HERMES_HOME"] == str(boot_tmp / "hermes-home") for e in seen_envs)
    assert all("HERMES_DATA_DIR_SUFFIX" not in e for e in seen_envs)
    assert (boot_tmp / "hermes-home").is_dir()


def test_a_temp_folder_that_cannot_be_deleted_is_named_in_a_warn(monkeypatch, tmp_path):
    stuck = tmp_path / "simplex-ci-stuck"
    (stuck / "brain").mkdir(parents=True)
    real_rmtree = local_ci.shutil.rmtree
    monkeypatch.setattr(local_ci.shutil, "rmtree", lambda path, **kw: None)   # a file in use: nothing goes
    lines = []
    local_ci._remove_tree(stuck, lines.append)
    assert lines == [f"WARN the temp folder {stuck} could not be deleted (a file in it is in use) — "
                     "delete it by hand"]
    monkeypatch.setattr(local_ci.shutil, "rmtree", real_rmtree)
    lines.clear()
    local_ci._remove_tree(stuck, lines.append)
    assert lines == [] and not stuck.exists()


def test_report_without_a_saved_record_is_an_error(repo, monkeypatch):
    gh = FakeGH(known={repo["sha"]})
    monkeypatch.setattr(local_ci, "_gh", gh)
    lines = []
    assert local_ci.report_cmd(repo["path"], out=lines.append) == 1
    assert lines[0].startswith("ERROR no saved local CI record") and gh.posts() == []


def test_gh_binary_missing_raises_ci_unavailable(monkeypatch):
    monkeypatch.setattr(local_ci.shutil, "which", lambda name: None)
    with pytest.raises(local_ci.CIUnavailable, match="gh auth login"):
        local_ci._gh(["auth", "status"])
    assert "gh auth login" in local_ci.gh_problem()


# ── ci_states and status ─────────────────────────────────────────────────────

def _status(ctx, state, when="2026-10-20T10:00:00Z", desc="d"):
    return {"context": ctx, "state": state, "updated_at": when, "description": desc}


NEWEST_FIRST = [
    _status("local-ci/macos", "success", "2026-10-20T12:00:00Z", "L3 py3.13.1: green"),
    _status("local-ci/linux", "failure", "2026-10-20T11:00:00Z"),
    _status("local-ci/macos", "failure", "2026-10-20T09:00:00Z"),
    _status("local-ci/linux", "success", "2026-10-20T08:00:00Z"),
    _status("ci/other", "success"),
]


def test_ci_states_takes_the_newest_state_per_context(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(statuses=NEWEST_FIRST))
    assert local_ci.ci_states(repo["sha"], repo["path"]) == {
        "local-ci/macos": "success", "local-ci/linux": "failure", "local-ci/windows": None}


def test_ci_states_raises_when_github_cannot_be_asked(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(installed=False))
    with pytest.raises(local_ci.CIUnavailable, match="gh auth login"):
        local_ci.ci_states(repo["sha"], repo["path"])
    monkeypatch.setattr(local_ci, "_gh", FakeGH(logged_in=False))
    with pytest.raises(local_ci.CIUnavailable, match="gh auth login"):
        local_ci.ci_states(repo["sha"], repo["path"])
    monkeypatch.setattr(local_ci, "_gh", FakeGH(api_ok=False))
    with pytest.raises(local_ci.CIUnavailable, match=r"GitHub API call failed: gh: Server Error \(HTTP 500\)"):
        local_ci.ci_states(repo["sha"], repo["path"])


def test_status_red_or_missing_exits_1(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(statuses=NEWEST_FIRST))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 1
    text = "\n".join(lines)
    assert "local-ci/macos    success  2026-10-20T12:00:00Z  L3 py3.13.1: green" in text
    assert "local-ci/windows  not reported" in text
    assert lines[-1] == "missing/red: linux, windows"


def test_status_all_green_exits_0(repo, monkeypatch):
    green = [_status(c, "success") for c in local_ci.REQUIRED_CONTEXTS]
    monkeypatch.setattr(local_ci, "_gh", FakeGH(statuses=green))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 0
    assert lines[-1] == "all three green"


def test_status_exits_2_when_github_cannot_be_asked(repo, monkeypatch):
    monkeypatch.setattr(local_ci, "_gh", FakeGH(installed=False))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 2
    assert lines[0].startswith("ERROR GitHub cannot be asked: gh not found") and "gh auth login" in lines[0]


# ── marks a docs-only commit inherits ────────────────────────────────────────

@pytest.mark.parametrize("path", ["docs/a.md", "docs/sub/x.png", "testing/2026-10-20/01-x.md", "README.md"])
def test_docs_checklists_and_top_level_md_are_ignored(path):
    assert local_ci.is_ignored_path(path)


@pytest.mark.parametrize("path", ["src/a.py", "src/x.md", ".claude/agents/x.md", "database/memory/systems.md",
                                  ".github/workflows/ci.yml"])
def test_code_and_nested_md_are_not_ignored(path):
    assert not local_ci.is_ignored_path(path)


GREEN = {ctx: "success" for ctx in local_ci.REQUIRED_CONTEXTS}
TWO_GREEN = {"local-ci/macos": "success", "local-ci/linux": "success", "local-ci/windows": None}
NONE = {ctx: None for ctx in local_ci.REQUIRED_CONTEXTS}


def _commit(repo, files, message):
    """Commit files ({path: text}) in the repo fixture; returns the new sha."""
    for rel, text in files.items():
        path = repo["path"] / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        _git(repo["path"], "add", rel)
    _git(repo["path"], "commit", "-q", "-m", message)
    return _git(repo["path"], "rev-parse", "HEAD")


def _states_by_sha(monkeypatch, table):
    """Stand in for ci_states: the states recorded per sha (none reported for any other); the
    shas asked for, in order."""
    asked = []

    def fake(sha, repo_root=None):
        asked.append(sha)
        return dict(table.get(sha, NONE))
    monkeypatch.setattr(local_ci, "ci_states", fake)
    return asked


def test_exact_commit_all_green_counts_for_itself(repo, monkeypatch):
    head = _commit(repo, {"src/a.py": "x = 1\n"}, "code")
    asked = _states_by_sha(monkeypatch, {head: GREEN})
    assert local_ci.effective_states(head, repo["path"]) == (GREEN, head)
    assert asked == [head]


def test_docs_and_checklist_commits_inherit_the_green_ancestor(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    b = _commit(repo, {"docs/x.md": "doc\n"}, "docs B")
    c = _commit(repo, {"testing/2026-10-20/01-2026-10-20_t-manual-tests.md": "# t\n"}, "checklist C")
    asked = _states_by_sha(monkeypatch, {a: GREEN})
    assert local_ci.effective_states(c, repo["path"]) == (GREEN, a)
    assert asked == [c, b, a]


def test_a_code_commit_between_blocks_the_inheritance(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    b = _commit(repo, {"src/a.py": "x = 2\n"}, "code B")
    c = _commit(repo, {"docs/x.md": "doc\n"}, "docs C")
    c_states = {"local-ci/macos": "success", "local-ci/linux": None, "local-ci/windows": None}
    asked = _states_by_sha(monkeypatch, {a: GREEN, c: c_states})
    assert local_ci.effective_states(c, repo["path"]) == (c_states, c)
    assert asked == [c, b]                                               # A is never asked


def test_a_commit_touching_docs_and_code_blocks(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    b = _commit(repo, {"docs/x.md": "doc\n", "src/a.py": "x = 2\n"}, "mixed B")
    _states_by_sha(monkeypatch, {a: GREEN})
    assert local_ci.effective_states(b, repo["path"]) == (NONE, b)


def test_moving_code_into_docs_is_a_code_change(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n" * 20}, "code A")
    (repo["path"] / "docs").mkdir()
    _git(repo["path"], "mv", "src/a.py", "docs/a.py")
    _git(repo["path"], "commit", "-q", "-m", "move")
    b = _git(repo["path"], "rev-parse", "HEAD")
    assert local_ci.changed_paths(repo["path"], a, b) == ["docs/a.py", "src/a.py"]
    _states_by_sha(monkeypatch, {a: GREEN})
    assert local_ci.effective_states(b, repo["path"]) == (NONE, b)


def test_a_partly_green_ancestor_with_a_code_change_stops_the_walk(repo, monkeypatch):
    """G is all green, A changes code and has two OSes, B is docs-only with none: G's marks
    were made before A's code change, so they do not count for B."""
    g = _commit(repo, {"src/a.py": "x = 1\n"}, "code G")
    a = _commit(repo, {"src/a.py": "x = 2\n"}, "code A")
    b = _commit(repo, {"docs/x.md": "doc\n"}, "docs B")
    asked = _states_by_sha(monkeypatch, {g: GREEN, a: TWO_GREEN})
    assert local_ci.effective_states(b, repo["path"]) == (NONE, b)
    assert asked == [b, a]                                               # never past A to G


def test_the_walk_stops_after_max_back_ancestors(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    for n in range(4):
        head = _commit(repo, {f"docs/{n}.md": "doc\n"}, f"docs {n}")
    asked = _states_by_sha(monkeypatch, {a: GREEN})
    assert local_ci.effective_states(head, repo["path"], max_back=3) == (NONE, head)
    assert a not in asked and len(asked) == 4                            # HEAD and 3 ancestors
    assert local_ci.effective_states(head, repo["path"], max_back=4) == (GREEN, a)


class ShaGH(FakeGH):
    """FakeGH whose statuses are kept per sha."""

    def __init__(self, by_sha):
        super().__init__()
        self.by_sha = by_sha

    def __call__(self, args):
        if len(args) > 1 and args[1].endswith("/statuses?per_page=100"):
            self.calls.append(list(args))
            sha = args[1].split("/commits/", 1)[1].split("/", 1)[0]
            return subprocess.CompletedProcess(args, 0, json.dumps(self.by_sha.get(sha, [])), "")
        return super().__call__(args)


def test_status_shows_inherited_marks_and_exits_0(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    b = _commit(repo, {"docs/x.md": "doc\n"}, "docs B")
    green = [_status(c, "success", desc=f"{c} green") for c in local_ci.REQUIRED_CONTEXTS]
    monkeypatch.setattr(local_ci, "_gh", ShaGH({a: green}))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 0
    assert lines[0] == f"local CI for main {b[:12]}"
    assert lines[1] == (f"  marks from {a[:12]} — later commits change only docs, checklists "
                        "or top-level .md files")
    assert "  local-ci/linux    success  2026-10-20T10:00:00Z  local-ci/linux green" in lines
    assert lines[-1] == "all three green"


def test_status_on_the_exact_commit_has_no_marks_from_line(repo, monkeypatch):
    head = _commit(repo, {"src/a.py": "x = 1\n"}, "code")
    green = [_status(c, "success") for c in local_ci.REQUIRED_CONTEXTS]
    monkeypatch.setattr(local_ci, "_gh", ShaGH({head: green}))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 0
    assert not any("marks from" in line for line in lines)


def test_status_behind_a_code_commit_shows_heads_own_states(repo, monkeypatch):
    a = _commit(repo, {"src/a.py": "x = 1\n"}, "code A")
    _commit(repo, {"src/a.py": "x = 2\n"}, "code B")
    monkeypatch.setattr(local_ci, "_gh", ShaGH({a: [_status(c, "success") for c in local_ci.REQUIRED_CONTEXTS]}))
    lines = []
    assert local_ci.status_cmd(repo["path"], ref="main", out=lines.append) == 1
    assert not any("marks from" in line for line in lines)
    assert lines[-1] == "missing/red: macos, linux, windows"


# ── CLI ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("words,injected", [(["ci", "status"], "status"), (["ci", "report"], "report"),
                                            (["ci"], "run")])
def test_simplex_ci_dispatches_to_local_ci(monkeypatch, words, injected):
    seen = {}

    def fake_main():
        seen["argv"] = cli.sys.argv[1:]
        return 0
    monkeypatch.setattr(local_ci, "main", fake_main)
    assert cli.main(words + ["--ref", "x"]) == 0
    assert seen["argv"] == [injected, "--ref", "x"]


def test_main_defaults_to_run(monkeypatch):
    seen = {}
    monkeypatch.setattr(local_ci, "run_ci", lambda **kw: seen.update(kw) or 0)
    assert local_ci.main(["--ref", "abc", "--keep"]) == 0
    assert seen == {"ref": "abc", "keep": True, "bootstrap": False}
