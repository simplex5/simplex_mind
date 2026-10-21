"""
Tool: Push Guard (PreToolUse hook — SIMP-D2-053)
Purpose: Deterministic enforcement of the branch-publication rule: only
         `master` and `develop` are EVER pushed for the simplex_mind repo.
         On 2026-08-04 the orchestrator pushed the `animal-town` project
         branch to origin by momentum — the prose rule (condition-shaped)
         did not fire at push time, the exact SIMP-D2-017 failure mode.
         Instructions carry routing; hooks carry enforcement.

Fires on Bash/PowerShell/Monitor tool calls (settings.json matcher). When a segment of
the command is a `git push` whose effective directory is inside the simplex_mind
repo, the decision matrix in plans/2026-08-04_push-guard-hook.md applies.

Project repos (SIMP-D2-191, plan rule 8 as amended 2026-10-21, memory #584/#585):
a push whose effective directory is inside a project registered in projects.yaml
(never the brain's own entry) is denied when it force-pushes (`-f`, `--force`,
`--force-with-lease`, `--force-if-includes`, `--mirror`, a `+ref` refspec) or
deletes (`--delete`, `-d`, `--prune`, a `:ref` refspec), names a remote other
than `origin` (a name, a URL or a path) or `--all`, and any other push is
denied unless the project's ref file holds `- Pushing: allowed after the user
says yes`. Asking the user first is the agent's rule, not code's. A push outside
the brain and every registered project is not the guard's business.
`~`, `$HOME` and `${HOME}` in a cd target or a `git -C` path are the real home
(SIMP-L3-063), and on Windows a Git Bash drive path (`/h/x`, `/cygdrive/h/x`) is
`h:/x` (SIMP-D2-191: it resolved to `H:/h/x` and every such push was skipped).

DESIGN DEPARTURES from the hook family (deliberate, reviewed):
- This is the family's FIRST DENYING HOOK. Every sibling documents "never emits
  a permissionDecision"; this one denies, because publishing a branch is
  outward-facing and effectively irreversible once fetched, and a warn was
  already tried by proxy (the CLAUDE.md rule) and failed.
- ZERO ask rows. Once a brain-repo push is established, every remaining
  ambiguity (unresolvable branch, unknown flag shape) DENIES — approval-under-
  momentum is the failure mode that caused the incident, so an "ask" dialog is
  not fail-safe. Every deny message names the remediation: run the push by hand
  in a terminal — the hook only governs agent-driven tool calls.
- Fail-open OUTER: a crashed guard prints a degraded marker and exits 0 with no
  decision. Fail-toward-deny INNER: uncertainty after a brain-push is
  established never falls through to allow.

Accepted limitations (mistakes-not-adversaries — the actor guarded is the
agent, not an attacker):
- Tags pushed BY NAME (`git push origin v1.2.0`) are denied — the parser cannot
  cheaply distinguish a tag from a branch. Remediation: `--tags` (allowed) or a
  hand-run push. This false positive is accepted, do not "fix" it into a hole.
- Command substitution / variable indirection can evade the parser.
- A simplex_mind WORKTREE at another path evades the path-prefix repo check.
- Remote allowlist is by NAME (`origin` or absent): a `git remote rename`
  evasion is adversarial-tier and out of scope.

Markers: `[push-guard: denied '<subject>' — ...]` on deny,
         `[push-guard: denied — <project, rule, way out>]` on a project-repo deny,
         `[push-guard: allowed delete of '<ref>' — remediation path]`,
         `[push-guard degraded: <reason> — run doctor.py]` when the guard
         itself breaks (no decision emitted — harness default flow applies).
"""

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from ._common import REPO_ROOT as _REPO_ROOT
    from .memory import hook_state
except ImportError:
    from _common import REPO_ROOT as _REPO_ROOT
    from memory import hook_state

# Every tool that carries a shell `command`; the settings.json matcher must name each.
# Monitor (SIMP-D2-148) runs one too and was outside both.
GATED_TOOLS = {"Bash", "PowerShell", "Monitor"}
ALLOWED_BRANCHES = {"master", "develop"}
DEVELOP_ONLY_DIRS = ("testing",)  # must never reach master (SIMP-D2-080); merge-master strips them
PROTECTED_DELETE = {"master", "develop", "main"}
ALLOWED_REMOTES = {None, "origin"}

# Tokens that legitimately precede a command head — `git` after one of these is
# in command position; `git` after anything else (e.g. `echo git push`) is data.
_CMD_PREFIX = {"{", "(", "if", "then", "else", "do", "sudo", "env", "!", "time"}

# push flags that take NO argument (safe to skip without shifting positionals)
_NOARG_FLAGS = {
    "--delete", "-d", "--force", "-f", "--force-with-lease", "--all", "--mirror",
    "--tags", "--dry-run", "-n", "-u", "--set-upstream", "-q", "--quiet",
    "-v", "--verbose", "--porcelain", "--progress", "--no-verify", "--verify",
    "--follow-tags", "--atomic", "--prune", "--no-force-with-lease", "--force-if-includes",
}
# push flags that CONSUME the next token as their value
_ARG_FLAGS = {"-o", "--push-option", "--receive-pack", "--exec"}

# Shell redirections are not refspecs (SIMP-D2-076: `git push origin develop
# 2>&1 | tail` was denied with ref-not-allowed '2>&1'). Bare operators
# (`>`, `2>`, `>>`, `<`, `&>`, PowerShell `*>`) consume the NEXT token as
# their file; operators that already carry a target (`2>&1`, `>out.txt`,
# `<in.txt`) consume nothing more. split_segments already stops at `|`, so
# `>|` never reaches here in practice.
_REDIRECT_BARE_RE = re.compile(r"^([0-9*]*>>?|[0-9]*<|&>>?)$")
_REDIRECT_SELF_RE = re.compile(r"^([0-9*]*>>?&[0-9]+|[0-9*]*>>?[^&>\s]\S*|[0-9]*<\S+|&>>?\S+)$")

# A project ref file's push rule: the line `- Pushing: <value>` (SIMP-D2-191, memory #585).
PUSHING_ALLOWED = "allowed after the user says yes"
PUSHING_USERS = "the user's"
PUSHING_NEVER = "never"
_PUSHING_LINE_RE = re.compile(r"^\s*-\s*Pushing:\s*(.*?)\s*$", re.IGNORECASE)
_HOME_PREFIXES = ("~", "${HOME}", "$HOME")
_WINDOWS = os.name == "nt"
# Git Bash / Cygwin drive paths, read as `<drive>:/` on Windows (pip_guard reads `/c/` the same way)
_GIT_BASH_DRIVE_RE = re.compile(r"^/(?:cygdrive/)?([A-Za-z])(?:/|$)")

DENY_POLICY = (
    "Only master/develop are ever pushed for the simplex_mind repo. If this push is "
    "intended, run it yourself in a terminal (`! git push ...`) — the hook only "
    "governs agent-driven tool calls."
)


def _tokenize(segment: str) -> list:
    """Whitespace split respecting single/double quotes (quotes stripped)."""
    tokens, cur, quote = [], [], None
    for ch in segment:
        if quote:
            if ch == quote:
                quote = None
            else:
                cur.append(ch)
        elif ch in "'\"":
            quote = ch
        elif ch.isspace():
            if cur:
                tokens.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
    if cur:
        tokens.append("".join(cur))
    return tokens


def split_segments(command: str) -> list:
    """Split a shell command into segments on &&, ||, ;, |, and newlines —
    outside quotes only."""
    segments, cur, quote = [], [], None
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "'\"":
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            segments.append("".join(cur))
            cur = []
            i += 2
            continue
        if ch in ";|\n":
            segments.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    segments.append("".join(cur))
    return [s.strip() for s in segments if s.strip()]


def _expand_home(path):
    """`~`, `$HOME` and `${HOME}` at the head of a path as the real home
    (SIMP-L3-063): the shell expands them before cd or git sees the path, so
    `cd ~/x` must not resolve to `<cwd>/~/x`. Other paths come back unchanged."""
    if not path:
        return path
    for prefix in _HOME_PREFIXES:
        if path == prefix or path.startswith(prefix + "/") or path.startswith(prefix + "\\"):
            return str(Path.home()) + path[len(prefix):]
    return path


def _shell_path(path):
    """A path as the shell hands it to cd or git: the home forms expanded and, on
    Windows, a Git Bash drive path (`/h/x`, `/cygdrive/h/x`) read as `h:/x`."""
    path = _expand_home(path)
    if path and _WINDOWS:
        path = _GIT_BASH_DRIVE_RE.sub(lambda m: m.group(1) + ":/", path, count=1)
    return path


def effective_dirs(segments: list, cwd: str) -> list:
    """Pair each segment with the directory in effect WHEN IT RUNS, tracking
    cd / Set-Location / Push-Location (a cd's own segment keeps the prior dir)."""
    pairs, current = [], _shell_path(cwd)
    for seg in segments:
        pairs.append((seg, current))
        tokens = _tokenize(seg)
        if tokens and tokens[0].lower() in ("cd", "set-location", "push-location", "sl", "pushd"):
            if len(tokens) > 1 and not tokens[1].startswith("-"):
                target = _shell_path(tokens[1])
                current = target if os.path.isabs(target) else os.path.normpath(
                    os.path.join(current, target))
    return pairs


@dataclass
class PushCommand:
    c_path: str = None
    remote: str = None
    repo: str = None
    refspecs: list = field(default_factory=list)
    delete: bool = False
    force: bool = False
    all_flag: bool = False
    mirror: bool = False
    prune: bool = False
    tags: bool = False
    ambiguous: bool = False


def parse_push(segment: str):
    """Return a PushCommand if this segment runs `git ... push ...`, else None.
    `git` must be in command position (segment head or after {, (, if, …) so
    `echo git push` stays data, while `if ($?) { git push … }` is caught."""
    tokens = _tokenize(segment)
    git_idx = None
    for i, tok in enumerate(tokens):
        if tok == "git" and (i == 0 or tokens[i - 1] in _CMD_PREFIX):
            git_idx = i
            break
    if git_idx is None:
        return None

    parsed = PushCommand()
    i = git_idx + 1
    # git global flags before the subcommand
    while i < len(tokens):
        tok = tokens[i]
        if tok == "-C":
            parsed.c_path = tokens[i + 1] if i + 1 < len(tokens) else None
            i += 2
        elif tok == "-c":
            i += 2
        elif tok.startswith("--git-dir") or tok.startswith("--work-tree"):
            i += 1 if "=" in tok else 2
        elif tok in ("-p", "--paginate", "--no-pager"):
            i += 1
        else:
            break
    if i >= len(tokens) or tokens[i] != "push":
        return None
    i += 1

    while i < len(tokens):
        tok = tokens[i]
        if tok in ("}", ")"):
            break
        if _REDIRECT_BARE_RE.match(tok):
            i += 2  # operator + its file operand
            continue
        if _REDIRECT_SELF_RE.match(tok):
            i += 1
            continue
        if tok in _ARG_FLAGS:
            i += 2
            continue
        if tok == "--repo" or tok.startswith("--repo="):   # the repository argument by another name
            parsed.repo = tok[len("--repo="):] if "=" in tok else (tokens[i + 1] if i + 1 < len(tokens) else "")
            i += 1 if "=" in tok else 2
            continue
        if tok.startswith("--push-option=") or \
                tok.startswith("--receive-pack=") or tok.startswith("--exec=") or \
                tok.startswith("--force-with-lease="):
            if tok.startswith("--force-with-lease="):
                parsed.force = True
            i += 1
            continue
        if tok in _NOARG_FLAGS:
            if tok in ("--delete", "-d"):
                parsed.delete = True
            elif tok in ("--force", "-f", "--force-with-lease", "--force-if-includes"):
                parsed.force = True
            elif tok == "--all":
                parsed.all_flag = True
            elif tok == "--mirror":
                parsed.mirror = True
            elif tok == "--prune":
                parsed.prune = True
            elif tok == "--tags":
                parsed.tags = True
            i += 1
            continue
        if tok.startswith("-"):
            parsed.ambiguous = True  # unknown flag: cannot tell if it eats the next token
            i += 1
            continue
        if parsed.remote is None:
            parsed.remote = tok
        else:
            parsed.refspecs.append(tok)
        i += 1
    if parsed.repo is not None and parsed.repo not in ALLOWED_REMOTES and parsed.remote in ALLOWED_REMOTES:
        parsed.remote = parsed.repo   # `--repo <x>` names the remote: never a way round origin-only
    return parsed


def _norm(ref: str) -> str:
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def _master_carries_develop_only(git_dir):
    """Names of DEVELOP_ONLY_DIRS present in master's tree (empty = clean).
    A missing master ref counts as clean; None only when git itself cannot
    run — treated as unknown, which denies."""
    found = []
    for d in DEVELOP_ONLY_DIRS:
        try:
            out = subprocess.run(["git", "-C", str(git_dir), "ls-tree", "-d", "master", d],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        except Exception:
            return None
        if out.returncode != 0:
            continue  # no such ref (no local master yet) — nothing it can carry
        if out.stdout.strip():
            found.append(d)
    return found


def _current_branch(git_dir):
    """`git branch --show-current` in the target dir; None on any failure."""
    try:
        out = subprocess.run(["git", "-C", str(git_dir), "branch", "--show-current"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        branch = out.stdout.strip()
        return branch if out.returncode == 0 and branch else None
    except Exception:
        return None


def _master_clean(target, probe_fn):
    """('allow'|'deny', reason, subject) for a push that lands on master."""
    found = probe_fn(target)
    if found is None:
        return ("deny", "master-probe-failed", "testing/ check")
    if found:
        return ("deny", "master-carries-develop-only",
                ", ".join(f"{d}/" for d in found) + " — run git_commit.py merge-master")
    return None


def _registered_projects():
    """projects.yaml's projects (project_resolver.load_projects); injectable for tests."""
    try:
        from . import project_resolver
    except ImportError:
        import project_resolver
    return list(project_resolver.load_projects().values())


def pushing_rule(project) -> tuple:
    """(rule, value) from the `- Pushing: <value>` line of the project's ref file
    (SIMP-D2-191, memory #585). rule is PUSHING_ALLOWED, PUSHING_NEVER or
    PUSHING_USERS, read from the words before any `(`, compared case-insensitively
    after trimming; value is the line's text, None when there is no such line. A
    missing ref file, no line or any other value is the user's."""
    ref_file = project.get("ref_file")
    value = None
    if ref_file:
        try:
            text = (Path(str(project.get("path") or "")).expanduser() / str(ref_file)).read_text(
                encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for line in text.splitlines():
            m = _PUSHING_LINE_RE.match(line)
            if m:
                value = m.group(1)
                break
    if value is None:
        return (PUSHING_USERS, None)
    words = " ".join(value.split("(", 1)[0].replace("\u2019", "'").split()).lower()
    if words == PUSHING_ALLOWED:
        return (PUSHING_ALLOWED, value)
    if words == PUSHING_NEVER:
        return (PUSHING_NEVER, value)
    return (PUSHING_USERS, value)


def _project_for(resolved: Path, repo_root):
    """(project, its resolved root) for the registered project whose path holds
    `resolved` (the deepest when paths nest), never the brain's own entry; None
    when no project's path holds it."""
    brain = Path(repo_root).resolve()
    best = None
    for project in _registered_projects():
        raw = str(project.get("path") or "")
        if project.get("name") == "simplex_mind" or raw in ("", "."):
            continue
        try:
            root = Path(_shell_path(raw)).expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if root == brain or not resolved.is_relative_to(root):
            continue
        if best is None or len(root.parts) > len(best[1].parts):
            best = (project, root)
    return best


def _decide_project(parsed: PushCommand, target: Path, project, root: Path, branch_fn):
    """A push into a registered project repo (plan rule 8, SIMP-D2-191). Returns
    (kind, reason, subject); a deny's subject is the whole message: the project,
    the rule and the way out."""
    name = project.get("name") or root.name
    path = root.as_posix()
    path = f'"{path}"' if " " in path else path

    def branch():
        for raw in parsed.refspecs:
            spec = raw.lstrip("+")
            ref = _norm(spec.split(":", 1)[1] if ":" in spec else spec)
            if ref and ref not in ("HEAD", "@"):
                return ref
        return branch_fn(target) or "<branch>"

    by_hand = "if it is meant, the user runs it by hand in a terminal"
    if parsed.ambiguous:
        return ("deny", f"project-parse-ambiguity:{name}",
                f"a push of {name} with an unrecognized flag shape cannot be checked (rule 8); "
                f"ask the user to push: git -C {path} push origin {branch()}")
    if parsed.force or parsed.mirror or any(r.startswith("+") for r in parsed.refspecs):
        return ("deny", f"project-force:{name}",
                f"a force-push of {name} is never an agent's (rule 8); {by_hand}")
    if parsed.delete or parsed.prune or any(r.lstrip("+").startswith(":") for r in parsed.refspecs):
        return ("deny", f"project-delete:{name}",
                f"deleting a branch or tag of {name} is never an agent's (rule 8); {by_hand}")
    if parsed.remote not in ALLOWED_REMOTES:
        return ("deny", f"project-remote:{name}",
                f"an agent pushes a project only to its own origin (rule 8), and this push of {name} names "
                f"'{parsed.remote}'; {by_hand}")
    if parsed.all_flag:
        return ("deny", f"project-all:{name}",
                f"an agent pushes one ordinary branch of {name}, never --all (rule 8); "
                f"push the branch: git -C {path} push origin {branch()}")
    rule, value = pushing_rule(project)
    if rule == PUSHING_ALLOWED:
        return ("allow", f"project-push-allowed:{name}", name)
    if rule == PUSHING_NEVER:
        return ("deny", f"project-push-never:{name}",
                f"{name} is not pushed: its ref file's Pushing line says {value}; "
                "only the user changes that")
    said = f"its ref file's Pushing line says {value}" if value else "its ref file has no `- Pushing:` line"
    return ("deny", f"project-push-users:{name}",
            f"pushing {name} is the user's ({said}); ask the user to push: "
            f"git -C {path} push origin {branch()}")


def decide(parsed: PushCommand, effective_dir: str, repo_root, branch_fn,
           probe_fn=_master_carries_develop_only):
    """Apply the decision matrix. Returns (kind, reason, subject) where kind is
    'allow' | 'deny' | 'allow-delete' | 'skip'. A push that lands on master is
    additionally denied while master's tree carries a develop-only dir
    (SIMP-D2-080) — probe_fn is injectable for tests. A push outside the brain
    goes to the project rules when a registered project's path holds it
    (SIMP-D2-191), else it is skipped."""
    c_path = _shell_path(parsed.c_path)
    target = Path(c_path) if c_path and os.path.isabs(c_path) \
        else Path(effective_dir) / (c_path or "")
    try:
        resolved = target.resolve()
        inside = resolved.is_relative_to(Path(repo_root).resolve())
    except Exception:
        inside = True  # resolution trouble on a possible brain push: stay suspicious
    if not inside:
        found = _project_for(resolved, repo_root)
        if found is not None:
            return _decide_project(parsed, target, found[0], found[1], branch_fn)
        return ("skip", "outside-brain", "")

    if parsed.ambiguous:  # first: an ambiguous parse makes every other field untrustworthy
        return ("deny", "parse-ambiguity", "unrecognized flag shape")
    if parsed.remote not in ALLOWED_REMOTES:
        return ("deny", "remote-not-origin", parsed.remote)
    if parsed.mirror or parsed.all_flag:
        return ("deny", "publishes-all-branches", "--mirror" if parsed.mirror else "--all")

    def resolve_ref(ref):
        ref = _norm(ref)
        if ref in ("HEAD", "@"):
            return branch_fn(target)
        return ref

    if parsed.delete:
        for ref in parsed.refspecs:
            if _norm(ref) in PROTECTED_DELETE:
                return ("deny", "delete-protected", _norm(ref))
        return ("allow-delete", "remediation-path",
                ", ".join(_norm(r) for r in parsed.refspecs) or "(unnamed)")

    if parsed.tags and not parsed.refspecs:
        return ("allow", "tags-only", "")

    if not parsed.refspecs:
        branch = branch_fn(target)
        if branch is None:
            return ("deny", "branch-unresolvable", "current branch")
        if branch not in ALLOWED_BRANCHES:
            return ("deny", "ref-not-allowed", branch)
        if parsed.force:
            return ("deny", "force-to-protected", branch)
        if branch == "master":
            verdict = _master_clean(target, probe_fn)
            if verdict:
                return verdict
        return ("allow", "allowed", branch)

    pending_delete = None
    for raw in parsed.refspecs:
        force_this = parsed.force or raw.startswith("+")
        spec = raw.lstrip("+")
        if ":" in spec:
            src, dst = spec.split(":", 1)
            if src == "":  # `:ref` colon-delete
                d = _norm(dst)
                if d in PROTECTED_DELETE:
                    return ("deny", "delete-protected", d)
                pending_delete = d
                continue
            if dst == "":
                return ("deny", "parse-ambiguity", raw)
            rdst, rsrc = resolve_ref(dst), resolve_ref(src)
            if rdst is None or rsrc is None:
                return ("deny", "branch-unresolvable", raw)
            if rdst not in ALLOWED_BRANCHES:
                return ("deny", "ref-not-allowed", rdst)
            if rsrc not in ALLOWED_BRANCHES:
                return ("deny", "cross-publish-src", f"{rsrc}:{rdst}")
            if force_this:
                return ("deny", "force-to-protected", rdst)
            if rdst == "master":
                verdict = _master_clean(target, probe_fn)
                if verdict:
                    return verdict
        else:
            r = resolve_ref(spec)
            if r is None:
                return ("deny", "branch-unresolvable", raw)
            if r not in ALLOWED_BRANCHES:
                return ("deny", "ref-not-allowed", r)
            if force_this:
                return ("deny", "force-to-protected", r)
            if r == "master":
                verdict = _master_clean(target, probe_fn)
                if verdict:
                    return verdict
    if pending_delete is not None:
        return ("allow-delete", "remediation-path", pending_delete)
    return ("allow", "allowed", "")


def main() -> int:
    t0 = time.time()
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:
        return 0  # unparseable hook payload — nothing sane to do, fail open
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]

    def _done(outcome: str, reason: str = "") -> int:
        hook_state.log_event("push_guard", session_id, "invocation", outcome,
                             reason=reason, duration_ms=int((time.time() - t0) * 1000))
        return 0

    if data.get("tool_name") not in GATED_TOOLS:
        return _done("skipped", "ungated-tool")
    command = (data.get("tool_input") or {}).get("command") or ""
    if "push" not in command:  # cheap pre-filter; full parse below
        return _done("skipped", "not-a-push")
    cwd = data.get("cwd") or "."

    try:
        deletes, pushes_seen, outside_seen, project_allowed = [], 0, 0, None
        for segment, eff_dir in effective_dirs(split_segments(command), cwd):
            parsed = parse_push(segment)
            if parsed is None:
                continue
            pushes_seen += 1
            kind, reason, subject = decide(parsed, eff_dir, _REPO_ROOT, _current_branch)
            if kind == "deny" and reason.startswith("project-"):
                print(json.dumps({
                    "systemMessage": f"[push-guard: denied — {subject}]",
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": f"Push guard (SIMP-D2-191): {subject}. The hook only "
                                                    f"governs agent-driven tool calls.",
                    },
                }))
                return _done("fired", reason)
            if kind == "deny":
                print(json.dumps({
                    "systemMessage": f"[push-guard: denied '{subject}' — only master/develop "
                                     f"go online for simplex_mind]",
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": f"Push guard (SIMP-D2-053): {reason} "
                                                    f"('{subject}'). {DENY_POLICY}",
                    },
                }))
                return _done("fired", reason)
            if kind == "allow-delete":
                deletes.append(subject)
            if reason == "outside-brain":
                outside_seen += 1
            if reason.startswith("project-push-allowed:"):
                project_allowed = reason
        if deletes:
            print(json.dumps({"systemMessage":
                              f"[push-guard: allowed delete of '{', '.join(deletes)}' — "
                              f"remediation path]"}))
            return _done("allowed-delete", "remediation-path")
        if pushes_seen and outside_seen == pushes_seen:
            return _done("skipped", "outside-brain")
        if project_allowed:
            return _done("skipped", project_allowed)
        return _done("skipped", "allowed" if pushes_seen else "no-push-segment")
    except Exception as e:
        print(json.dumps({"systemMessage":
                          f"[push-guard degraded: {type(e).__name__} — run doctor.py]"}))
        return _done("degraded", type(e).__name__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
