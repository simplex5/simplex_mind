#!/usr/bin/env python3
"""simplex ci - local CI per machine, posted to GitHub as a commit status (SIMP-L3-059).

GitHub Actions CI on the private repo is billed (macOS minutes 10x, Windows 2x), so the
cloud workflow runs only by hand. Each machine instead tests a commit for its own OS and
posts the result as a commit status `local-ci/<os>` (free, no Actions minutes), so the
other machines see it; merge-master needs all three green.

    simplex ci [--ref REF] [--keep] [--bootstrap]
        test one commit (default HEAD of this checkout) as the cloud job does, in a fresh
        clone in a temp folder: ruff, pytest, the fresh-clone doctor check, and with
        --bootstrap the installer run and the readiness check (scripts/readiness_check.sh:
        a fixture project switched on and off). Records the result under
        database/ci/ (env SIMPLEX_CI_DIR overrides) and posts it. Exit 0 green, 1 red;
        a reporting problem is a WARN line and never changes the exit code.
    simplex ci report [--ref REF]
        (re)post the saved record for that commit and this OS. Exit 0 posted, 1 not.
    simplex ci status [--ref REF]
        the newest local-ci state per OS for that commit (default develop). Exit 0 when
        all three are green, 1 otherwise, 2 when GitHub cannot be asked.

The bootstrap step is opt-in: scripts/bootstrap.sh fills the user's pip cache and the
embedding-model cache (~/.cache/simplex_mind/fastembed) outside its clone folder.

Every gh call goes through _gh(). Nothing is pip-installed into the clone: the venv running
this tool runs the clone's code with PYTHONPATH=<clone>/src, as the brain sandbox does.
"""
import argparse
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from . import project_resolver
except ImportError:
    import project_resolver

REPO_ROOT = Path(__file__).resolve().parents[3]
REQUIRED_CONTEXTS = ("local-ci/macos", "local-ci/linux", "local-ci/windows")
DESCRIPTION_LIMIT = 140
GH_TIMEOUT = 60
FAIL_TAIL_LINES = 30
# A runner has none of these; inherited from the user's shell they would steer the clone's
# doctor and tests towards the live checkout's projects (SIMP-D1-121).
_RUNNER_UNSET = ("SIMPLEX_PROJECT", "CLAUDE_ENV_FILE", "CLAUDE_PROJECT_DIR", "CLAUDE_CODE_SESSION_ID",
                 "CLAUDE_PID", "SIMPLEX_CI_DIR", "HERMES_SESSION_ID", "ANTIGRAVITY_CONVERSATION_ID",
                 "ANTIGRAVITY_ROOT_CONVERSATION_ID", "HERMES_HOME", "HERMES_DATA_DIR_SUFFIX")
_GH_LOGIN = "run: gh auth login"
_GH_CHECK = "check: gh auth status, or run: gh auth login"
API_ERROR_CHARS = 200


class CIUnavailable(Exception):
    """gh is missing, not logged in, or the GitHub API call failed."""


# ── GitHub ───────────────────────────────────────────────────────────────────

def os_context() -> str:
    system = platform.system()
    if system == "Darwin":
        return "local-ci/macos"
    if system == "Windows":
        return "local-ci/windows"
    return "local-ci/linux"


def _gh(args: List[str]) -> subprocess.CompletedProcess:
    """The one way gh is run. Raises CIUnavailable when gh is missing or does not answer."""
    exe = shutil.which("gh")
    if not exe:
        raise CIUnavailable(f"gh not found — install the GitHub CLI, then {_GH_LOGIN}")
    try:
        return subprocess.run([exe] + list(args), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=GH_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise CIUnavailable(f"gh {' '.join(args[:2])} failed ({type(e).__name__}: {e})")


def gh_problem() -> Optional[str]:
    """None when gh is installed and an authenticated API call works, otherwise what is wrong.
    Judged by the API call itself, not `gh auth status`: that exits 1 when any account on any
    host has a problem, even while the active github.com token works."""
    try:
        result = _gh(["api", "user", "--jq", ".login"])
    except CIUnavailable as e:
        return str(e)
    if result.returncode != 0:
        return f"gh api user failed: {_api_error(result)} — {_GH_CHECK}"
    return None


def parse_github_slug(url: str) -> Optional[str]:
    """'owner/repo' from git@github.com:o/r(.git) or https://github.com/o/r(.git); None otherwise."""
    m = re.search(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(?:\.git)?/*$", (url or "").strip())
    return f"{m.group(1)}/{m.group(2)}" if m else None


def github_slug(repo_root: Path) -> str:
    out = _git(repo_root, "remote", "get-url", "origin")
    if out.returncode != 0:
        raise CIUnavailable(f"no origin remote in {repo_root}")
    slug = parse_github_slug(out.stdout)
    if not slug:
        raise CIUnavailable(f"origin is not a GitHub URL: {out.stdout.strip()}")
    return slug


def _api_error(result: subprocess.CompletedProcess) -> str:
    """gh's own error text on one line, trimmed; 'exit N' when it printed nothing."""
    text = " ".join((result.stderr or result.stdout or "").split())
    if not text:
        return f"exit {result.returncode}"
    return text if len(text) <= API_ERROR_CHARS else text[:API_ERROR_CHARS - 3] + "..."


def _latest_statuses(sha: str, repo_root: Optional[Path] = None) -> Dict[str, Optional[dict]]:
    """The newest status object per required context (GitHub lists newest first), or None."""
    slug = github_slug(Path(repo_root or REPO_ROOT))
    result = _gh(["api", f"repos/{slug}/commits/{sha}/statuses?per_page=100"])
    if result.returncode != 0:
        raise CIUnavailable(f"GitHub API call failed: {_api_error(result)} — {_GH_CHECK}")
    try:
        items = json.loads(result.stdout or "[]")
    except json.JSONDecodeError as e:
        raise CIUnavailable(f"GitHub API answer unreadable ({e})")
    latest: Dict[str, Optional[dict]] = {ctx: None for ctx in REQUIRED_CONTEXTS}
    for item in items if isinstance(items, list) else []:
        ctx = item.get("context") if isinstance(item, dict) else None
        if ctx in latest and latest[ctx] is None:
            latest[ctx] = item
    return latest


def ci_states(sha: str, repo_root: Optional[Path] = None) -> Dict[str, Optional[str]]:
    """The newest state per required context for that sha (success, failure, error, pending),
    or None when the context was never reported. Raises CIUnavailable."""
    return {ctx: item.get("state") if item else None
            for ctx, item in _latest_statuses(sha, repo_root).items()}


# ── git and the clone ────────────────────────────────────────────────────────

def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo)] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def resolve_sha(repo_root: Path, ref: str) -> Optional[str]:
    out = _git(repo_root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


# ── marks a later docs-only commit inherits (user decision 2026-10-20) ───────

# The old cloud CI's paths-ignore list. As in GitHub's glob, `*` does not cross `/`: `*.md`
# is a top-level file only, so src/x.md or .claude/agents/x.md is a change that needs tests.
IGNORED_PATHS = ("docs/**", "testing/**", "*.md")


def is_ignored_path(path: str) -> bool:
    """True when a change to this git (forward-slash) path needs no fresh local CI marks."""
    for pattern in IGNORED_PATHS:
        if pattern.endswith("/**"):
            if path.startswith(pattern[:-2]):
                return True
        elif "/" not in path and path.endswith(pattern[1:]):
            return True
    return False


def changed_paths(repo_root: Path, base: str, head: str) -> List[str]:
    """The paths that differ between two commits. --no-renames lists both sides of a rename (a
    src/ file moved into docs/ is a code change); -z keeps unusual names unquoted. Raises
    RuntimeError when git cannot diff them."""
    out = _git(Path(repo_root), "diff", "--name-only", "--no-renames", "-z", base, head)
    if out.returncode != 0:
        raise RuntimeError(f"git diff {base[:12]} {head[:12]} failed: {(out.stderr or out.stdout).strip()}")
    return [p for p in out.stdout.split("\0") if p]


def _only_ignored(repo_root: Path, base: str, head: str) -> bool:
    try:
        return all(is_ignored_path(p) for p in changed_paths(repo_root, base, head))
    except RuntimeError:
        return False   # a diff git cannot make is never taken for a docs-only one


def effective_states(sha: str, repo_root: Optional[Path] = None,
                     max_back: int = 50) -> Tuple[Dict[str, Optional[str]], str]:
    """The local CI states that count for sha, and the sha whose marks they are: the newest
    first-parent ancestor (sha itself first) with all three green, when every change after it
    touches IGNORED_PATHS only. The walk stops at the first commit that changes anything else,
    so one ci_states call per candidate. Nothing qualifies: sha's own states. Raises
    CIUnavailable."""
    root = Path(repo_root or REPO_ROOT)
    out = _git(root, "rev-list", "--first-parent", "--parents", f"--max-count={max_back + 1}", sha)
    chain = [line.split() for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []
    own = None
    for entry in chain:
        c, parent = entry[0], entry[1] if len(entry) > 1 else None
        states = ci_states(c, repo_root)
        if own is None:
            own = states   # sha's own states, kept for the refusal
        if all(states.get(ctx) == "success" for ctx in REQUIRED_CONTEXTS) and _only_ignored(root, c, sha):
            return states, c
        if parent is None or not _only_ignored(root, parent, c):
            break   # a code change (or the root): no older mark can count for sha
    if own is None:
        return ci_states(sha, repo_root), sha
    return own, chain[0][0]


def clone_at(repo_root: Path, sha: str, dest: Path) -> Path:
    """A fresh clone of repo_root at sha: committed files only, no local config or DBs."""
    for cmd in (["git", "clone", "--local", "--no-hardlinks", "--quiet", str(repo_root), str(dest)],
                ["git", "-C", str(dest), "checkout", "--quiet", "--detach", sha]):
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if out.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd[:4])} failed: {(out.stderr or out.stdout).strip()}")
    return dest


def _remove_tree(path: Path, out: Callable = print) -> None:
    """rmtree that also clears read-only git objects (Windows); a WARN names what is left."""
    def _retry(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_retry)
    else:
        shutil.rmtree(path, onerror=_retry)
    if path.exists():
        out(f"WARN the temp folder {path} could not be deleted (a file in it is in use) — delete it by hand")


# ── steps ────────────────────────────────────────────────────────────────────

class StepResult:
    def __init__(self, ok: bool, detail: str = "", output: str = "", skipped: bool = False):
        self.ok, self.detail, self.output, self.skipped = ok, detail, output, skipped


def _runner_env(hermes_home: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in _RUNNER_UNSET}
    hermes_home.mkdir(parents=True, exist_ok=True)
    env["HERMES_HOME"] = str(hermes_home)
    return env


def _clone_env(clone: Path, hermes_home: Optional[Path] = None) -> dict:
    env = _runner_env(hermes_home or clone.parent / "hermes-home")
    src = str(clone / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def _run(cmd: List[str], cwd: Path, env: dict, stdin_text: Optional[str] = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), env=env, input=stdin_text if stdin_text is not None else None,
                          stdin=subprocess.DEVNULL if stdin_text is None else None,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace")


def _run_capture(cmd: List[str], cwd: Path, env: dict, stdin_text: Optional[str] = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), env=env, input=stdin_text if stdin_text is not None else None,
                          stdin=subprocess.DEVNULL if stdin_text is None else None,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace")


def _agy_session_start_cmd(clone: Path) -> Tuple[Optional[str], Optional[str]]:
    hooks_path = clone / ".agents" / "hooks.json"
    if not hooks_path.is_file():
        return None, ".agents/hooks.json missing"
    try:
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
        cmd = data["simplex-mind"]["SessionStart"][0]["command"]
    except (OSError, json.JSONDecodeError, KeyError, IndexError, TypeError) as e:
        return None, f".agents/hooks.json SessionStart unreadable ({e})"
    if not isinstance(cmd, str) or not cmd.strip():
        return None, ".agents/hooks.json SessionStart command empty"
    return cmd, None


def _shell_cmd(command: str, windows: bool) -> List[str]:
    return ["cmd", "/c", command] if windows else ["sh", "-c", command]


def _last_line(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1][:80] if lines else ""


def _ruff_cmd() -> List[str]:
    exe_dir = Path(sys.executable).parent
    for name in ("ruff", "ruff.exe"):
        if (exe_dir / name).is_file():
            return [str(exe_dir / name)]
    return [sys.executable, "-m", "ruff"]


def _ruff_missing() -> str:
    from memory.session_digest import venv_install_command
    return f"ruff not installed in the venv; run {venv_install_command()}"


def step_ruff(ctx: dict) -> StepResult:
    # ruff is a dev requirement: a venv built from requirements.txt alone has none (SIMP-L3-010).
    try:
        out = _run(_ruff_cmd() + ["check", "."], ctx["clone"], ctx["env"])
    except FileNotFoundError as e:
        return StepResult(False, _ruff_missing(), str(e))
    if out.returncode != 0 and "No module named ruff" in (out.stdout or ""):
        return StepResult(False, _ruff_missing(), out.stdout)
    return StepResult(out.returncode == 0, "" if out.returncode == 0 else _last_line(out.stdout), out.stdout)


_COUNT_RE = re.compile(r"(\d+) (failed|passed|errors?|skipped|xfailed|xpassed|deselected|warnings?)\b")


def pytest_summary(output: str) -> str:
    """'3 failed, 1420 passed' from the last pytest summary line ('' when there is none)."""
    for line in reversed((output or "").splitlines()):
        if re.search(r"\bin \d+(\.\d+)?s\b", line) and _COUNT_RE.search(line):
            return ", ".join(f"{n} {word}" for n, word in _COUNT_RE.findall(line))
    return ""


def pytest_parallel_args(python: str) -> List[str]:
    """["-n", "auto"] when pytest-xdist imports under `python`, else [] (SIMP-D1-135).
    A subprocess probe, since the caller's interpreter may not be the running one;
    any error or a timeout means [] and the suite runs serially."""
    try:
        out = subprocess.run([python, "-c", "import xdist"], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return ["-n", "auto"] if out.returncode == 0 else []


def step_pytest(ctx: dict) -> StepResult:
    # Never add -q: pyproject's addopts already carries it, and a second one hides the summary.
    out = _run([sys.executable, "-m", "pytest"] + pytest_parallel_args(sys.executable), ctx["clone"], ctx["env"])
    summary = pytest_summary(out.stdout)
    return StepResult(out.returncode == 0, summary or f"exit {out.returncode}", out.stdout)


def step_fresh_clone(ctx: dict) -> StepResult:
    # The SessionStart hook first, as Claude Code runs it: it creates empty DBs, which must NOT
    # flip the verdict to "lost config" (SIMP-L3-002). Next exercise the real .agents/hooks.json
    # SessionStart command without PYTHONPATH (as Antigravity CLI runs on a bare clone). Then
    # doctor must exit non-zero and say "fresh clone".
    clone, env = ctx["clone"], ctx["env"]
    hook = _run([sys.executable, "src/utils/agent_skills/memory/session_digest.py", "--hook"], clone, env,
                stdin_text='{"session_id":"local-ci","source":"startup"}')
    header = f"$ session_digest.py --hook (exit {hook.returncode})\n"
    agy_cmd, err = _agy_session_start_cmd(clone)
    if err:
        return StepResult(False, err, header + err + "\n")
    agy_env = {k: v for k, v in env.items() if k != "PYTHONPATH"}
    agy = _run_capture(
        _shell_cmd(agy_cmd, platform.system() == "Windows"),
        clone / ".agents",
        agy_env,
        stdin_text='{"conversationId":"local-ci"}',
    )
    agy_stdout = agy.stdout or ""
    agy_log = header + f"$ agy SessionStart (exit {agy.returncode})\n{agy_stdout}"
    if agy.stderr:
        agy_log += ("" if agy_log.endswith("\n") else "\n") + f"[stderr]\n{agy.stderr}"
    if agy.returncode != 0:
        return StepResult(False, "agy SessionStart hook failed on bare clone", agy_log)
    try:
        parsed = json.loads(agy_stdout.strip())
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        return StepResult(False, "agy SessionStart hook emitted invalid JSON", agy_log)
    if "ONBOARDING INCOMPLETE" not in agy_stdout:
        return StepResult(False, "agy SessionStart hook missed ONBOARDING INCOMPLETE", agy_log)
    doc = _run([sys.executable, "-m", "simplex_cli", "doctor"], clone, env)
    if not agy_log.endswith("\n"):
        agy_log += "\n"
    output = agy_log + f"$ simplex doctor (exit {doc.returncode})\n" + doc.stdout
    if doc.returncode == 0:
        return StepResult(False, "doctor exited 0 on a bare checkout", output)
    if "fresh clone" not in doc.stdout.lower():
        return StepResult(False, "doctor did not say fresh clone", output)
    return StepResult(True, "", output)


# The interpreter the hooks in .claude/settings.json run on, per OS arm (SIMP-L3-050: the
# venv's on every OS, venv/Scripts/python.exe on Windows), asked to import what hooks need.
_HOOK_PROBE = '"$P" -c "import sys, yaml, fastembed; print(sys.prefix)"'
_HOOK_INTERPRETER = 'P="${CLAUDE_PROJECT_DIR}/venv/bin/python"; [ -x "$P" ] || P=python3; ' + _HOOK_PROBE
_HOOK_INTERPRETER_WINDOWS = 'P="${CLAUDE_PROJECT_DIR}/venv/Scripts/python.exe"; [ -f "$P" ] || P=py; ' + _HOOK_PROBE


def _bash() -> Optional[str]:
    """The bash that runs the brain's scripts. On Windows Git Bash, found as agent_bench
    finds it, or None: a bare `bash` there can start WSL's bash from System32 instead."""
    if platform.system() != "Windows":
        return "bash"
    try:
        from . import agent_bench
    except ImportError:
        import agent_bench
    found = agent_bench.git_bash_path()
    if found:
        return found
    return str(agent_bench.DEFAULT_GIT_BASH) if agent_bench.DEFAULT_GIT_BASH.is_file() else None


NO_GIT_BASH = ("no Git Bash was found (not at C:\\Program Files\\Git\\bin\\bash.exe, not beside git on PATH, "
               "CLAUDE_CODE_GIT_BASH_PATH unset); a bare bash may be WSL's. Set CLAUDE_CODE_GIT_BASH_PATH "
               "to your bash.exe and run again.")


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def step_bootstrap(ctx: dict) -> StepResult:
    """The cloud bootstrap job, in its own fresh clone: the installer twice (the second run
    proves it is idempotent), doctor healthy, the hook interpreter is the venv, cron --print
    (macOS/Linux), then the readiness check: a fixture project switched on and off."""
    if not ctx.get("bootstrap"):
        return StepResult(True, "not asked (--bootstrap)", skipped=True)
    windows = platform.system() == "Windows"
    bash = _bash()
    if bash is None:   # refused before anything is cloned or run (as agent_bench refuses)
        return StepResult(False, "no Git Bash: set CLAUDE_CODE_GIT_BASH_PATH", NO_GIT_BASH)
    clone = clone_at(ctx["repo_root"], ctx["sha"], ctx["tmp"] / "bootstrap")
    env = _runner_env(ctx["tmp"] / "hermes-home")
    python = clone / "venv" / ("Scripts/python.exe" if windows else "bin/python")
    log = []
    stages = [("bootstrap (first run)", [bash, "scripts/bootstrap.sh", "--machine", "C1", "--no-cron",
                                         "--stay-on-branch"]),
              ("bootstrap (re-run)", [bash, "scripts/bootstrap.sh", "--machine", "C1", "--no-cron",
                                      "--stay-on-branch"]),
              ("doctor", [str(python), "src/utils/agent_skills/doctor.py"])]
    for label, cmd in stages:
        out = _run(cmd, clone, env)
        log.append(f"$ {label} (exit {out.returncode})\n{out.stdout}")
        if out.returncode != 0:
            return StepResult(False, f"{label} exit {out.returncode}", "\n".join(log))
    probe = [bash, "-c", _HOOK_INTERPRETER_WINDOWS] if windows else ["sh", "-c", _HOOK_INTERPRETER]
    out = _run(probe, clone, {**env, "CLAUDE_PROJECT_DIR": str(clone)})
    log.append(f"$ hook interpreter (exit {out.returncode})\n{out.stdout}")
    prefix = out.stdout.strip().splitlines()[-1].strip() if out.stdout.strip() else ""
    if out.returncode != 0 or not prefix or not _same_path(prefix, str(clone / "venv")):
        return StepResult(False, "hook interpreter is not the venv", "\n".join(log))

    agy_cmd, err = _agy_session_start_cmd(clone)
    if err:
        log.append(f"$ agy hooks.json: {err}")
        return StepResult(False, err, "\n".join(log))
    venv_rel = r"..\venv\Scripts\python.exe" if windows else "../venv/bin/python"
    arms = [a.split(None, 1)[0].strip("\"'") for a in agy_cmd.split("||") if a.strip()]
    fallbacks = [i for i, a in enumerate(arms) if a in ("py", "python3", "python")]
    if venv_rel not in arms or (fallbacks and arms.index(venv_rel) >= min(fallbacks)):
        log.append(f"$ agy hooks.json command: {agy_cmd}")
        return StepResult(False, "agy hooks.json missing venv-first arm", "\n".join(log))
    # On Windows, CreateProcess resolves relative argv[0] against the parent's cwd rather than
    # lpCurrentDirectory, so run the relative interpreter probe via `cmd /c` from .agents/.
    agy_probe = (
        ["cmd", "/c", venv_rel, "-c", "import sys, yaml, fastembed; print(sys.prefix)"]
        if windows
        else [venv_rel, "-c", "import sys, yaml, fastembed; print(sys.prefix)"]
    )
    out = _run(agy_probe, clone / ".agents", env)
    log.append(f"$ agy hook interpreter (exit {out.returncode})\n{out.stdout}")
    prefix = out.stdout.strip().splitlines()[-1].strip() if out.stdout.strip() else ""
    if out.returncode != 0 or not prefix or not _same_path(prefix, str(clone / "venv")):
        return StepResult(False, "agy hook interpreter is not the venv", "\n".join(log))
    agy = _run_capture(
        _shell_cmd(agy_cmd, windows),
        clone / ".agents",
        env,
        stdin_text='{"conversationId":"local-ci-bootstrap"}',
    )
    agy_stdout = agy.stdout or ""
    agy_entry = f"$ agy SessionStart (exit {agy.returncode})\n{agy_stdout}"
    if agy.stderr:
        agy_entry += ("" if agy_entry.endswith("\n") else "\n") + f"[stderr]\n{agy.stderr}"
    log.append(agy_entry)
    if agy.returncode != 0:
        return StepResult(False, "agy SessionStart hook failed after bootstrap", "\n".join(log))
    try:
        parsed = json.loads(agy_stdout.strip())
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        return StepResult(False, "agy SessionStart hook emitted invalid JSON", "\n".join(log))
    if "Session Digest" not in agy_stdout:
        return StepResult(False, "agy SessionStart hook missed Session Digest", "\n".join(log))
    if "ONBOARDING INCOMPLETE" in agy_stdout:
        return StepResult(False, "agy SessionStart hook still reports ONBOARDING INCOMPLETE", "\n".join(log))

    out = _run([str(python), "-m", "simplex_cli", "agents", "sync", "--check"], clone, env)
    log.append(f"$ simplex agents sync --check (exit {out.returncode})\n{out.stdout}")
    if out.returncode != 0:
        return StepResult(False, f"agents sync --check exit {out.returncode}", "\n".join(log))

    if not windows:
        out = _run([bash, "scripts/setup_cron.sh", "--print"], clone, env)
        log.append(f"$ setup_cron.sh --print (exit {out.returncode})\n{out.stdout}")
        if out.returncode != 0:
            return StepResult(False, f"setup_cron.sh --print exit {out.returncode}", "\n".join(log))
    out = _run([bash, "scripts/readiness_check.sh"], clone, env)
    log.append(f"$ readiness_check.sh (exit {out.returncode})\n{out.stdout}")
    if out.returncode != 0:
        verdict = next((ln.strip() for ln in reversed(out.stdout.splitlines()) if ln.startswith("READINESS:")),
                       f"readiness_check.sh exit {out.returncode}")
        return StepResult(False, verdict[:80], "\n".join(log))
    return StepResult(True, "", "\n".join(log))


STEPS = [("ruff", step_ruff), ("pytest", step_pytest), ("fresh-clone", step_fresh_clone),
         ("bootstrap", step_bootstrap)]


# ── description, record, report ──────────────────────────────────────────────

def _duration(seconds: float) -> str:
    seconds = int(round(seconds))
    return f"{seconds // 60}m{seconds % 60:02d}s" if seconds >= 60 else f"{seconds}s"


def describe(machine: str, python: str, steps: List[dict], seconds: float) -> str:
    """'L3 py3.13.1: ruff ok, pytest 1423 passed, ... (3m05s)' or 'L3 py3.13.1: FAILED pytest (...)',
    cut to GitHub's 140 characters."""
    head = f"{machine} py{python}: "
    failed = next((s for s in steps if s["state"] == "failed"), None)
    if failed:
        body = f"FAILED {failed['name']}" + (f" ({failed['detail']})" if failed["detail"] else "")
    else:
        parts = []
        for s in steps:
            word = "skipped" if s["state"] == "skipped" else (s["detail"] or "ok")
            parts.append(f"{s['name']} {word}")
        body = ", ".join(parts) + f" ({_duration(seconds)})"
    text = head + body
    return text if len(text) <= DESCRIPTION_LIMIT else text[:DESCRIPTION_LIMIT - 3] + "..."


def records_dir(repo_root: Optional[Path] = None) -> Path:
    override = os.environ.get("SIMPLEX_CI_DIR")
    return Path(override) if override else Path(repo_root or REPO_ROOT) / "database" / "ci"


def record_path(sha: str, context: str, repo_root: Optional[Path] = None) -> Path:
    return records_dir(repo_root) / f"{sha}-{context.split('/')[-1]}.json"


def _machine() -> str:
    try:
        return project_resolver.get_machine_id() or "?"
    except Exception:
        return "?"


# GitHub's answer for a sha the repository does not have: HTTP 422 "No commit found for SHA: ...".
# A bare 404 "Not Found" means the token cannot see the repository, not that the commit is unpushed.
_NO_SUCH_COMMIT = re.compile(r"No commit found", re.IGNORECASE)


def report_record(record: dict, repo_root: Path, ref: str = "HEAD", out: Callable = print) -> bool:
    """Post one saved record as a commit status. Every problem is a WARN line; True when posted."""
    sha, short = record["sha"], record["sha"][:12]
    again = "simplex ci report" + ("" if ref == "HEAD" else f" --ref {short}")
    try:
        slug = github_slug(repo_root)
        # The lookup is itself the authenticated API call that shows gh is usable (not `gh auth
        # status`, which exits 1 for a problem on any other account or host).
        known = _gh(["api", f"repos/{slug}/commits/{sha}"])
        if known.returncode != 0:
            error = _api_error(known)
            if _NO_SUCH_COMMIT.search(error):
                out(f"WARN {short} is not on GitHub yet — push it, then run: {again}")
            else:
                out(f"WARN not reported: GitHub commit lookup failed: {error} — {_GH_CHECK}; "
                    f"afterwards run: {again}")
            return False
        posted = _gh(["api", "-X", "POST", f"repos/{slug}/statuses/{sha}",
                      "-f", f"state={record['state']}", "-f", f"context={record['context']}",
                      "-f", f"description={record['description']}"])
    except CIUnavailable as e:
        out(f"WARN not reported: {e} — afterwards run: {again}")
        return False
    if posted.returncode != 0:
        out(f"WARN not reported: GitHub refused the status ({_api_error(posted)}) — afterwards run: {again}")
        return False
    out(f"OK reported {record['context']} {record['state']} for {short} on {slug}")
    return True


def run_ci(repo_root: Path = REPO_ROOT, ref: str = "HEAD", steps=None, keep: bool = False,
           bootstrap: bool = False, out: Callable = print) -> int:
    """Test one commit in a fresh clone, record it, report it. 0 green, 1 red."""
    repo_root = Path(repo_root)
    sha = resolve_sha(repo_root, ref)
    if not sha:
        out(f"ERROR {ref} is not a commit in {repo_root}")
        return 1
    context = os_context()
    machine = _machine()
    python = platform.python_version()
    tmp = Path(tempfile.mkdtemp(prefix="simplex-ci-")).resolve()
    out(f"local CI {sha[:12]} ({ref}) as {context} on {machine}, python {python}")
    results: List[dict] = []
    started = time.monotonic()
    try:
        try:
            clone = clone_at(repo_root, sha, tmp / "brain")
        except RuntimeError as e:
            results.append({"name": "clone", "state": "failed", "seconds": 0.0, "detail": str(e)[:80]})
            out(f"[FAIL] clone: {e}")
            clone = None
        if clone is not None:
            ctx = {"repo_root": repo_root, "sha": sha, "clone": clone, "tmp": tmp,
                   "env": _clone_env(clone), "bootstrap": bootstrap}
            for name, fn in (STEPS if steps is None else steps):
                t0 = time.monotonic()
                try:
                    res = fn(ctx)
                except Exception as e:   # a crashing step is a failed step, never a silent pass
                    res = StepResult(False, f"crashed ({type(e).__name__})", str(e))
                secs = round(time.monotonic() - t0, 1)
                state = "skipped" if res.skipped else ("ok" if res.ok else "failed")
                results.append({"name": name, "state": state, "seconds": secs, "detail": res.detail})
                label = {"ok": "[ OK ]", "failed": "[FAIL]", "skipped": "[SKIP]"}[state]
                out(f"{label} {name}" + (f" {res.detail}" if res.detail else "") + f" ({secs}s)")
                if state == "failed":
                    tail = (res.output or "").splitlines()[-FAIL_TAIL_LINES:]
                    for line in tail:
                        out(f"       {line}")
                    break
    finally:
        if keep:
            out(f"kept: {tmp}")
        else:
            _remove_tree(tmp, out)
    seconds = time.monotonic() - started
    green = bool(results) and all(r["state"] != "failed" for r in results)
    state = "success" if green else "failure"
    record = {"sha": sha, "ref": ref, "context": context, "machine": machine, "python": python,
              "steps": results, "state": state,
              "description": describe(machine, python, results, seconds),
              "utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    out(f"RESULT: {'GREEN' if green else 'RED'} — {record['description']}")
    path = record_path(sha, context, repo_root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        out(f"recorded: {path}")
    except OSError as e:
        out(f"WARN the record was not written ({e})")
    report_record(record, repo_root, ref=ref, out=out)
    return 0 if green else 1


def report_cmd(repo_root: Path = REPO_ROOT, ref: str = "HEAD", out: Callable = print) -> int:
    repo_root = Path(repo_root)
    sha = resolve_sha(repo_root, ref)
    if not sha:
        out(f"ERROR {ref} is not a commit in {repo_root}")
        return 1
    path = record_path(sha, os_context(), repo_root)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        out(f"ERROR no saved local CI record for {sha[:12]} as {os_context()} ({path}) — run: simplex ci")
        return 1
    return 0 if report_record(record, repo_root, ref=ref, out=out) else 1


def status_cmd(repo_root: Path = REPO_ROOT, ref: str = "develop", out: Callable = print) -> int:
    repo_root = Path(repo_root)
    sha = resolve_sha(repo_root, ref)
    if not sha:
        out(f"ERROR {ref} is not a commit in {repo_root}")
        return 1
    try:
        states, marks = effective_states(sha, repo_root)
        latest = _latest_statuses(marks, repo_root)   # the time and description of each row
    except CIUnavailable as e:
        out(f"ERROR GitHub cannot be asked: {e}")
        return 2
    out(f"local CI for {ref} {sha[:12]}")
    if marks != sha:
        out(f"  marks from {marks[:12]} — later commits change only docs, checklists or top-level .md files")
    width = max(len(c) for c in REQUIRED_CONTEXTS)
    bad = []
    for ctx in REQUIRED_CONTEXTS:
        item = latest[ctx] or {}
        if states.get(ctx) is None:
            out(f"  {ctx:<{width}}  not reported")
            bad.append(ctx)
            continue
        state = states[ctx]
        when = item.get("updated_at") or item.get("created_at") or ""
        out(f"  {ctx:<{width}}  {state:<8} {when}  {item.get('description') or ''}".rstrip())
        if state != "success":
            bad.append(ctx)
    if bad:
        out("missing/red: " + ", ".join(c.split("/")[-1] for c in bad))
        return 1
    out("all three green")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("run", "report", "status", "-h", "--help"):
        argv = ["run"] + argv
    parser = argparse.ArgumentParser(prog="simplex ci", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd")
    p_run = sub.add_parser("run", help="test one commit in a fresh clone, record and report it")
    p_run.add_argument("--ref", default="HEAD", help="the commit to test (default HEAD)")
    p_run.add_argument("--keep", action="store_true", help="keep the temp folder")
    p_run.add_argument("--bootstrap", action="store_true",
                       help="also run scripts/bootstrap.sh and scripts/readiness_check.sh in a second "
                            "clone (fills the pip and embedding-model caches in your home folder)")
    p_rep = sub.add_parser("report", help="(re)post the saved record for a commit and this OS")
    p_rep.add_argument("--ref", default="HEAD")
    p_st = sub.add_parser("status", help="the local-ci state per OS for a commit on GitHub")
    p_st.add_argument("--ref", default="develop")
    args = parser.parse_args(argv)
    if args.cmd == "report":
        return report_cmd(ref=args.ref)
    if args.cmd == "status":
        return status_cmd(ref=args.ref)
    return run_ci(ref=args.ref, keep=args.keep, bootstrap=args.bootstrap)


if __name__ == "__main__":
    sys.exit(main())
