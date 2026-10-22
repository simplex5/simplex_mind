#!/usr/bin/env bash
# simplex_mind — the project-layer readiness check in a bootstrapped CI clone (SIMP-L3-050, plan step C14).
# Run by CI's bootstrap job and by `simplex ci --bootstrap` after scripts/bootstrap.sh --machine C1;
# runs in Git Bash on Windows too.
#
# Usage (from anywhere; the script finds its own checkout):
#   scripts/readiness_check.sh
#
# It switches a real project on and off: copies tests/fixtures/readiness-project to a temp folder
# (git init, no remote), `simplex project add readiness-demo`, `simplex project use readiness-demo`,
# doctor must pass with the project's lines OK; then `simplex project use --clear` and
# `simplex project clean --all`, doctor must pass with no project. Ends with one line,
# READINESS: PASS (exit 0) or READINESS: FAIL - <step> (exit 1).
#
# Refuses unless this clone's projects.yaml says machine: C1 (the CI machine id), so it never
# touches a real brain. projects.yaml is put back as it was and the temp folder removed on exit.

set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

NAME=readiness-demo
PREFIX=RDY
FIXTURE=tests/fixtures/readiness-project

fail() { printf 'READINESS: FAIL - %s\n' "$*"; exit 1; }

# ── guard: a CI clone only ──────────────────────────────────────────────────
machine=""
if [ -f projects.yaml ]; then
    machine="$(sed -n 's/^machine:[[:space:]]*\([A-Za-z0-9]*\).*/\1/p' projects.yaml | head -1)"
fi
if [ "$machine" != C1 ]; then
    echo "readiness_check: refused — projects.yaml says machine: ${machine:-<none>}, not C1. This check"
    echo "registers a project and switches it on and off, so it runs only in a CI clone bootstrapped"
    echo "with scripts/bootstrap.sh --machine C1, never in a real brain."
    fail "refused: machine ${machine:-<none>}, not C1"
fi

case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) PY="$REPO/venv/Scripts/python.exe" ;;
    *) PY="$REPO/venv/bin/python" ;;
esac
[ -f "$PY" ] || fail "no venv interpreter at $PY (run scripts/bootstrap.sh --machine C1 first)"
[ -d "$FIXTURE" ] || fail "fixture $FIXTURE missing"

# Windows Python writes cp1252 to a pipe without this (doctor's em dashes), and \r\n line ends.
export PYTHONUTF8=1
unset SIMPLEX_PROJECT

tmp="$(mktemp -d)" || fail "make a temp folder"
cleanup() {
    [ -f "$tmp/projects.yaml.saved" ] && cp -p "$tmp/projects.yaml.saved" projects.yaml
    rm -rf "$tmp"
}
trap cleanup EXIT
cp -p projects.yaml "$tmp/projects.yaml.saved" || fail "save projects.yaml"

simplex() { "$PY" -m simplex_cli "$@"; }

# doctor's output, \r removed; its exit code in $doctor_rc.
run_doctor() {
    doctor_out="$("$PY" src/utils/agent_skills/doctor.py 2>&1)"
    doctor_rc=$?
    doctor_out="$(printf '%s\n' "$doctor_out" | tr -d '\r')"
    printf '%s\n' "$doctor_out"
}

# require <step> <extended regex>: one doctor line matches, else FAIL naming the step.
require() {
    printf '%s\n' "$doctor_out" | grep -Eq "$2" || fail "$1 (no doctor line matching: $2)"
}

# ── the project folder: the fixture, a git repo with no remote ─────────────
proj="$tmp/$NAME"
mkdir -p "$proj"
cp -R "$FIXTURE/." "$proj/" || fail "copy the fixture"
git -C "$proj" init -q || fail "git init the project folder"
proj_arg="$proj"
if command -v cygpath >/dev/null 2>&1; then
    proj_arg="$(cygpath -m "$proj")"   # a path Windows Python reads (C:/...)
fi

echo "==> simplex project add $NAME --path $proj_arg --prefix $PREFIX"
simplex project add "$NAME" --path "$proj_arg" --prefix "$PREFIX" || fail "simplex project add"
echo "==> simplex project use $NAME"
simplex project use "$NAME" || fail "simplex project use"

echo "==> doctor with $NAME on"
run_doctor
[ "$doctor_rc" -eq 0 ] || fail "doctor with $NAME on exited $doctor_rc"
# On a brain branch other than develop (a dispatch on master) doctor warns that the setting
# overrides the branch: accepted on purpose, doctor's exit 0 is the bar and the project is still on.
require "active project with $NAME on" \
    "^(\[ OK \] active project: $NAME \(from database/config.json\)|\[WARN\] active project: $NAME is set while the brain is on )"
require "generation record with $NAME on" \
    "^\[ OK \] generation record: 1 project\(s\) generated \($NAME\) - every file and key matches"
require "generated paths ignored with $NAME on" "^\[ OK \] generated paths ignored: "
require "relay with $NAME on" "^\[ OK \] relay: "

echo "==> simplex project use --clear"
simplex project use --clear || fail "simplex project use --clear"
echo "==> simplex project clean --all"
simplex project clean --all || fail "simplex project clean --all"

echo "==> doctor with no project"
run_doctor
[ "$doctor_rc" -eq 0 ] || fail "doctor with no project exited $doctor_rc"
require "generation record with no project" "^\[ OK \] generation record: none"
require "active project with no project" "^\[ OK \] active project: none"

echo "READINESS: PASS"
exit 0
