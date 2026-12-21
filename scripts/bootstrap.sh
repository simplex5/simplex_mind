#!/usr/bin/env bash
# simplex_mind — one-command setup for a fresh clone on macOS, Linux or Windows (SIMP-L3-005).
# Windows: run it in Git Bash (Git for Windows), with Python from python.org and its py launcher
# (SETUP-WINDOWS.md Prerequisites); the scheduled jobs are Task Scheduler tasks there (SIMP-L3-050).
#
# Usage (from anywhere; the script finds its own checkout):
#   scripts/bootstrap.sh --machine L1               # full setup
#   scripts/bootstrap.sh --machine L1 --no-cron     # skip the cron jobs
#   scripts/bootstrap.sh --machine L1 --hermes      # also wire Hermes Agent
#
# Options:
#   --machine ID       this machine's ticket-ID segment: a letter + number, e.g. L1 (laptop 1),
#                      D2 (desktop 2). Must differ from every other machine you use.
#   --no-cron          do not install the scheduled jobs (later: scripts/setup_cron.sh, or on
#                      Windows scripts/setup_windows_tasks.ps1)
#   --hermes           wire Hermes Agent (runs scripts/hermes_setup.py --apply); automatic when
#                      HERMES_SESSION_ID is set
#   --no-hermes        skip Hermes Agent wiring even when HERMES_SESSION_ID is set
#   --stay-on-branch   do not switch a fresh master checkout to develop
#   --python PATH      use this interpreter (must be Python >= 3.10); otherwise python3.13 ...
#                      python3 on macOS/Linux, the py launcher (py -3.13 ... py -3) on Windows
#   --git-name NAME / --git-email EMAIL
#                      repo-local commit identity (default: simplex5 / dev@simplex5.com).
#                      An identity already set in this repo's .git/config is never overwritten.
#
# Idempotent: every step checks before it acts, so re-running repairs a half-finished setup.
# Bash 3.2-compatible (macOS ships bash 3.2).

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

machine=""
cron=1
hermes="auto"
stay=0
python_arg=""
git_name="simplex5"
git_email="dev@simplex5.com"
reexec=0

while [ $# -gt 0 ]; do
    case "$1" in
        --machine) machine="${2:-}"; shift ;;
        --machine=*) machine="${1#*=}" ;;
        --no-cron) cron=0 ;;
        --hermes) hermes=1 ;;
        --no-hermes) hermes=0 ;;
        --stay-on-branch) stay=1 ;;
        --python) python_arg="${2:-}"; shift ;;
        --python=*) python_arg="${1#*=}" ;;
        --git-name) git_name="${2:-}"; shift ;;
        --git-email) git_email="${2:-}"; shift ;;
        --_reexec) reexec=1 ;;
        -h|--help) sed -n '2,27p' "$0"; exit 0 ;;
        *) echo "bootstrap: unknown option '$1' (try --help)" >&2; exit 2 ;;
    esac
    shift
done

step() { printf '\n==> %s\n' "$*"; }
ok() { printf '    OK  %s\n' "$*"; }
die() { printf '\nbootstrap: FAILED — %s\n' "$*" >&2; exit 1; }

os="$(uname -s)"
windows=0
case "$os" in
    MINGW*|MSYS*|CYGWIN*) windows=1 ;;
esac
# Windows Python ends its printed lines with \r\n: every captured value goes through this.
nocr() { tr -d '\r'; }
# A Windows path (C:\...\python.exe) has no '/', so bash would look it up on PATH instead of
# running it: turn it into a path bash runs (/c/.../python.exe). cygpath ships with Git Bash;
# when it is missing the backslashes become slashes (C:/.../python.exe): the '/' makes bash run
# it as a path, and the MSYS/Cygwin runtime opens a drive-letter path.
winpath() {
    if command -v cygpath >/dev/null 2>&1; then
        cygpath -u "$1"
    else
        printf '%s\n' "$1" | tr '\\' '/'
    fi
}

# ── 1. machine id ───────────────────────────────────────────────────────────
existing_machine=""
if [ -f projects.yaml ]; then
    existing_machine="$(sed -n 's/^machine:[[:space:]]*\([A-Za-z0-9]*\).*/\1/p' projects.yaml | head -1)"
fi
if [ -z "$machine" ] && [ -n "$existing_machine" ]; then
    machine="$existing_machine"
fi
if [ -z "$machine" ] && [ -t 0 ]; then
    printf 'Machine ID for this computer (letter + number, e.g. L1 = laptop 1, D1 = desktop 1): '
    read -r machine
fi
machine="$(printf '%s' "$machine" | tr '[:lower:]' '[:upper:]')"
case "$machine" in
    [A-Z][0-9]|[A-Z][0-9][0-9]) ;;
    "") die "--machine is required (e.g. --machine L1)" ;;
    *) die "machine ID '$machine' must be one letter + 1-2 digits, e.g. L1" ;;
esac
if [ -n "$existing_machine" ] && [ "$existing_machine" != "$machine" ]; then
    die "projects.yaml already says machine: $existing_machine — not changing it to $machine (ticket IDs depend on it)"
fi

# ── 2. branch ───────────────────────────────────────────────────────────────
if [ "$reexec" = 0 ]; then
    step "1/10  git branch"
    branch="$(git branch --show-current 2>/dev/null || true)"
    if [ "$branch" = master ] && [ "$stay" = 0 ]; then
        if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
            die "on master with uncommitted changes — commit/stash them or pass --stay-on-branch"
        fi
        git fetch --quiet origin develop || die "could not fetch origin/develop"
        if git show-ref --verify --quiet refs/heads/develop; then
            git checkout --quiet develop
            git merge --quiet --ff-only origin/develop || true
        else
            git checkout --quiet -b develop --track origin/develop
        fi
        ok "switched master -> develop (the working branch; master is the stable merge target)"
        # The checkout may have changed this very script: continue with develop's copy.
        args=(--_reexec --machine "$machine" --git-name "$git_name" --git-email "$git_email")
        [ "$cron" = 0 ] && args+=(--no-cron)
        [ "$hermes" = 1 ] && args+=(--hermes)
        [ "$hermes" = 0 ] && args+=(--no-hermes)
        [ -n "$python_arg" ] && args+=(--python "$python_arg")
        exec bash "$REPO/scripts/bootstrap.sh" "${args[@]}"
    fi
    ok "on ${branch:-a detached HEAD}"
fi

# ── 3. python >= 3.10 ───────────────────────────────────────────────────────
step "2/10  Python >= 3.10"
is_ok_python() { [ -n "$1" ] && "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; }
PYBASE=""
if [ -n "$python_arg" ] && [ "$windows" = 1 ]; then
    python_arg="$(winpath "$python_arg")"
fi
if [ -n "$python_arg" ]; then
    is_ok_python "$python_arg" || die "--python $python_arg is not a working Python >= 3.10"
    PYBASE="$python_arg"
elif [ "$windows" = 1 ]; then
    # The py launcher names the real interpreter; a bare python3/python on Windows is often
    # the Microsoft Store stub, so it is never taken on trust.
    for ver in -3.13 -3.12 -3.11 -3.10 -3; do
        path="$(py "$ver" -c 'import sys; print(sys.executable)' 2>/dev/null | nocr || true)"
        [ -n "$path" ] && path="$(winpath "$path")"
        if is_ok_python "$path"; then PYBASE="$path"; break; fi
    done
else
    for cand in python3.13 python3.12 python3.11 python3.10 python3 \
                /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        path="$(command -v "$cand" 2>/dev/null || true)"
        if is_ok_python "$path"; then PYBASE="$path"; break; fi
    done
fi
if [ -z "$PYBASE" ]; then
    found="$(command -v python3 2>/dev/null || echo none)"
    if [ "$windows" = 1 ]; then
        die "no Python >= 3.10 found through the py launcher (py -3.13 ... py -3).
    Install Python 3.10+ from https://www.python.org/downloads/windows/ with the \"py launcher\"
    component selected (SETUP-WINDOWS.md Prerequisites), then re-run in a new Git Bash
    (or pass --python /path/to/python.exe)."
    elif [ "$os" = Darwin ]; then
        die "no Python >= 3.10 found (python3 = $found; the Xcode one is 3.9).
    Install one:  brew install python@3.12   (or the python.org installer), then re-run."
    else
        die "no Python >= 3.10 found (python3 = $found).
    Debian/Ubuntu: sudo apt install python3 python3-venv   Fedora: sudo dnf install python3
    Then re-run (or pass --python /path/to/python3.X)."
    fi
fi
ok "$PYBASE ($("$PYBASE" -c 'import platform; print(platform.python_version())' | nocr))"

# ── 4. venv + dependencies ──────────────────────────────────────────────────
step "3/10  virtual environment (venv/) + dependencies"
if [ "$windows" = 1 ]; then
    PY="$REPO/venv/Scripts/python.exe"
else
    PY="$REPO/venv/bin/python"
fi
if [ -x "$PY" ] && ! is_ok_python "$PY"; then
    echo "    venv/ uses Python < 3.10 or is broken — rebuilding it"
    rm -rf "$REPO/venv"
fi
if [ ! -x "$PY" ]; then
    if ! "$PYBASE" -m venv "$REPO/venv"; then
        rm -rf "$REPO/venv"
        ver="$("$PYBASE" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
        die "could not create the venv.
    Debian/Ubuntu: sudo apt install python3-venv  (or python${ver}-venv), then re-run."
    fi
fi
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r requirements.txt -r requirements-dev.txt -e . \
    || die "pip install failed (see the output above)"
ok "venv/ ready — $("$PY" -c 'import sys; print(sys.version.split()[0])' | nocr), requirements + dev tools + simplex CLI"

# ── 5. projects.yaml ────────────────────────────────────────────────────────
step "4/10  projects.yaml (local, gitignored)"
if [ ! -f projects.yaml ]; then
    printf '# Local config: gitignored, never committed. See docs/rules/120-projects.md.\nmachine: %s\nprojects: {}\n' \
        "$machine" > projects.yaml
    ok "created with machine: $machine and no projects"
elif [ -z "$existing_machine" ]; then
    printf '\nmachine: %s\n' "$machine" >> projects.yaml
    ok "added machine: $machine"
else
    ok "exists, machine: $machine"
fi

# ── 6. git identity ─────────────────────────────────────────────────────────
step "5/10  git identity for this repo"
if [ -n "$(git config --local user.email 2>/dev/null || true)" ]; then
    ok "kept existing repo-local identity: $(git config --local user.name) <$(git config --local user.email)>"
else
    git config --local user.name "$git_name"
    git config --local user.email "$git_email"
    ok "set repo-local identity: $git_name <$git_email> (your global identity is untouched)"
fi

# ── 7. runtime + databases ──────────────────────────────────────────────────
step "6/10  databases and runtime directories"
"$PY" src/utils/agent_skills/init.py | sed -E -n 's/^  (create|skip|write) +/    \1 /p'
ok "database/ ready"

# ── 8. embedding model ──────────────────────────────────────────────────────
# Memory search and the memory-recall hook embed text with a local model that is downloaded
# on first use (~130 MB). Loading it here, through the memory code itself, keeps that download
# out of the first memory write or recall hook call. Cached, so a re-run loads it from disk;
# a failure never fails the install (the first memory write downloads it then).
step "7/10  embedding model (first run downloads about 130 MB)"
if emb_out="$("$PY" src/utils/agent_skills/memory/embed_memory.py --content warm-up 2>&1)"; then
    ok "embedding model ready (memory/embed_memory.py)"
else
    emb_err="$(printf '%s\n' "$emb_out" | nocr | sed -n 's/^ERROR //p' | head -n 1)"
    echo "    WARN embedding model not loaded (${emb_err:-no error line; try: src/utils/agent_skills/memory/embed_memory.py --content warm-up}) — setup continues; the first memory write downloads it"
fi

# ── 9. cron / Task Scheduler ────────────────────────────────────────────────
step "8/10  scheduled jobs (cron / Task Scheduler)"
if [ "$cron" = 1 ] && [ "$windows" = 1 ]; then
    tasks=(-NoProfile -ExecutionPolicy Bypass -File scripts/setup_windows_tasks.ps1)
    powershell "${tasks[@]}" 2>&1 | nocr | sed 's/^/    /' \
        || echo "    WARN scheduled tasks not registered (see above) — setup continues"
elif [ "$cron" = 1 ]; then
    bash scripts/setup_cron.sh | sed 's/^/    /' || echo "    WARN cron not installed (see above) — setup continues"
else
    if [ "$windows" = 1 ]; then
        ok "skipped (--no-cron); install later with scripts/setup_windows_tasks.ps1"
    else
        ok "skipped (--no-cron); install later with scripts/setup_cron.sh"
    fi
fi

# ── 10. Hermes Agent wiring (optional) ──────────────────────────────────────
step "9/10  Hermes Agent wiring (optional)"
hermes_sid="$(printf '%s' "${HERMES_SESSION_ID:-}" | tr -d ' \t\r\n')"
want_hermes=0
hermes_why=""
if [ "$hermes" = 1 ]; then
    want_hermes=1
    hermes_why="--hermes"
elif [ "$hermes" = auto ] && [ -n "$hermes_sid" ]; then
    want_hermes=1
    hermes_why="HERMES_SESSION_ID detected"
fi
if [ "$want_hermes" = 1 ]; then
    echo "    wiring Hermes ($hermes_why)"
    if "$PY" scripts/hermes_setup.py --apply 2>&1 | nocr | sed 's/^/    /'; then
        ok "Hermes wired (scripts/hermes_setup.py --apply)"
    else
        echo "    WARN Hermes wiring did not complete (see above) — setup continues"
    fi
elif [ "$hermes" = 0 ]; then
    if [ "$windows" = 1 ]; then
        ok "skipped (--no-hermes); wire later with venv/Scripts/python.exe scripts/hermes_setup.py --apply"
    else
        ok "skipped (--no-hermes); wire later with venv/bin/python scripts/hermes_setup.py --apply"
    fi
else
    if [ "$windows" = 1 ]; then
        ok "skipped (not a Hermes session; pass --hermes or run venv/Scripts/python.exe scripts/hermes_setup.py --apply later)"
    else
        ok "skipped (not a Hermes session; pass --hermes or run venv/bin/python scripts/hermes_setup.py --apply later)"
    fi
fi

# ── 11. mark onboarded + verify ─────────────────────────────────────────────
step "10/10  mark onboarded + health check"
"$PY" src/utils/agent_skills/init.py --mark-onboarded >/dev/null
ok "database/config.json: onboarding_complete = true"
# The memory tree upkeep once (SIMP-D1-147): nothing on a fresh clone; a re-run on a
# machine with memories builds the tree (or files into a built one). Never fails the install.
"$PY" src/utils/agent_skills/memory/memory_tree_cli.py maintain 2>&1 | nocr | sed 's/^/    /' \
    || echo "    WARN memory tree upkeep failed (see above) — setup continues"
set +e
"$PY" src/utils/agent_skills/doctor.py
rc=$?
set -e

echo
if [ $rc -eq 0 ]; then
    echo "simplex_mind is initialized on machine $machine."
else
    echo "simplex_mind setup finished, but the health check above reports a FAIL — fix that line first."
fi
echo "Next: restart your AI CLI in this folder so the hooks and the venv take effect."
echo "      To add a project, tell the agent its path (see SETUP.md \"Add a project\"); for a project"
echo "      already in use on another machine, see SETUP.md \"Use an existing project on this machine\"."
exit $rc
