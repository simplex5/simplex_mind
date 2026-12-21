#!/usr/bin/env bash
# make_brain_sandbox.sh <K> <root>: a brain-only sandbox for a checklist pass (checklist-pass skill).
# <root>/sb<K>/brain is a copy of this brain (no venv, .work, backups or design), its databases copied with
# SQLite's backup API, and a venv wrapper that runs the copy's code; <root>/sb<K>/env.sh: source it in every
# Bash call (PATH, cd into the copy). The live brain and its databases are only read.
# Cut off from live data on purpose: no ANTHROPIC_API_KEY, no SIMPLEX_PROJECT, no active_project in the copy's
# config, the runner port closed (SIMPLEX_DASHBOARD_PORT=9), and the copy's dashboard/ (the runner, SIMP-D2-241)
# without its data/ folder (no live token, no live marks), so `simplex checklist marks` in a sandbox writes only
# into the copy's dashboard/data/marks and never marks the user's live checklists; node_modules is not copied.
# A leftover simplex_dashboard entry (the old separate repo) points at a folder that does not exist.
# Its commands also drop CLAUDE_CODE_SESSION_ID and CLAUDE_PID (SIMP-D2-211): a step runs as in a plain
# terminal, not as the live tab, and a step that needs a tab sets both itself.
# Every memory store is copied (SIMP-D1-180: the combined file, database/memory.db, database/memory/you.db,
# database/memory/scopes/*.db), and every other project's path: in the copy's projects.yaml is repointed to
# <root>/sb<K>/projects/<name>, which holds copies of that project's database/memory.db and tickets.db and its
# ref file (a registered simplex_mind points at the copy itself): no step can reach a live store, and a sandbox
# whose projects.yaml still names a path outside it is removed.
# macOS/Linux (bash, venv/bin, rsync) and Windows in Git Bash (venv/Scripts, a Python copy when rsync is
# missing; paths are kept in the H:/... form Python prints, SIMP-D2-225).
set -euo pipefail
K="${1:?usage: make_brain_sandbox.sh <K> <root>}"; ROOT="${2:?usage: make_brain_sandbox.sh <K> <root>}"
LIVE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)"
WIN=""; SEP=":"
if [ -f "$LIVE/venv/Scripts/python.exe" ]; then   # Windows, Git Bash
  WIN=1; SEP=";"; LIVE="$(cygpath -m "$LIVE")"; LPY="$LIVE/venv/Scripts/python.exe"; LRUFF="$LIVE/venv/Scripts/ruff.exe"
else
  LPY="$LIVE/venv/bin/python"; LRUFF="$LIVE/venv/bin/ruff"
fi
ROOT="$("$LPY" -c 'import os, sys; print(os.path.realpath(sys.argv[1]).replace(os.sep, "/"))' "$ROOT")"   # checked before anything is created
case "$ROOT/" in
  "$LIVE/.work/"*) ;;                      # the brain's git-ignored scratch folder: fine (rsync skips .work)
  "$LIVE/"*) echo "ERROR root $ROOT is inside the live brain; use $LIVE/.work/<TICKET-ID>/sandbox or a folder outside it" >&2; exit 1 ;;
esac
mkdir -p "$ROOT"
SB="$ROOT/sb$K"; BR="$SB/brain"
rm -rf "$SB"; mkdir -p "$SB"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --exclude venv --exclude database/backups --exclude .work --exclude design --exclude node_modules --exclude /dashboard/data --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude '*.bak' "$LIVE/" "$BR/"
else   # no rsync (Git Bash on Windows): the same copy, with the same exclusions, in Python
  "$LPY" - "$LIVE" "$BR" <<'PY'
import pathlib, shutil, sys
src, dst = map(pathlib.Path, sys.argv[1:])
def skip(folder, names):
    rel = pathlib.Path(folder).relative_to(src).as_posix()
    return [n for n in names if n in ("venv", ".work", "design", "node_modules") or (rel == "database" and n == "backups")
            or (rel == "dashboard" and n == "data")
            or n.endswith((".db", ".db-wal", ".db-shm", ".bak"))]
shutil.copytree(src, dst, ignore=skip, dirs_exist_ok=True)
PY
fi
"$LPY" - "$LIVE" "$BR" "$SB" <<'PY'
import json, re, shutil, sqlite3, sys, pathlib
lb, sb, box = map(pathlib.Path, sys.argv[1:])
def copy_db(src, dst):
    if not src.is_file(): return
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close()
stores = ["database/tickets.db", "database/hooks.db", "database/conversation_history.db",
          "database/memory/memory.db", "database/memory.db", "database/memory/you.db"]   # the combined file and the brain's stores
stores += sorted(p.relative_to(lb).as_posix() for p in (lb / "database/memory/scopes").glob("*.db"))
for rel in stores:
    copy_db(lb/rel, sb/rel)
# every registered project, read with the live brain's own resolver: its sandbox folder gets copies of its stores
sys.path.insert(0, str(lb / "src/utils/agent_skills")); import project_resolver
projects = project_resolver.load_projects()
def home(name):
    if name == "simplex_dashboard": return box / "no-dashboard"   # a folder that does not exist: the runner is cut off
    if name == "simplex_mind": return sb                           # the copy itself
    return box / "projects" / name
for name, proj in projects.items():
    if name in ("simplex_dashboard", "simplex_mind"): continue
    live, dest = pathlib.Path(proj["path"]), home(name)
    (dest / "database").mkdir(parents=True, exist_ok=True)
    for rel in ("database/memory.db", "database/tickets.db"):
        copy_db(live/rel, dest/rel)
    ref = live / (proj.get("ref_file") or "CLAUDE.md.ref")
    if ref.is_file(): shutil.copyfile(ref, dest / ref.name)
# no project setting in the copy: an untargeted write must not route to a live project's tickets.db
cfg = sb / "database" / "config.json"
if cfg.exists():
    data = json.loads(cfg.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.pop("active_project", None) is not None:
        cfg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
# every path: in the copy points into the sandbox; the runner entry points nowhere, so marks from a sandbox never
# reach the user's live runner
yml = sb / "projects.yaml"
if yml.exists():
    lines, out, inside, seen, cut = yml.read_text(encoding="utf-8").split("\n"), [], None, False, False
    for line in lines:
        m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
        if m:
            inside = m.group(1)
            seen = seen or inside == "simplex_dashboard"
        elif re.match(r"^\S", line):
            inside = None
        elif inside and re.match(r"^\s+path:", line):
            line = re.sub(r"(path:\s*).*$", lambda g: g.group(1) + home(inside).as_posix(), line)
            cut = cut or inside == "simplex_dashboard"
        out.append(line)
    yml.write_text("\n".join(out), encoding="utf-8")
    if seen and not cut:   # a sandbox that could still reach the live runner is not made
        sys.exit("ERROR the copy's simplex_dashboard entry has no path: line to cut off; sandbox not usable")
PY
mkdir -p "$BR/venv/bin"
cat > "$BR/venv/bin/python" <<W
#!/bin/sh
export PYTHONPATH="$BR/src\${PYTHONPATH:+$SEP\$PYTHONPATH}"
exec "$LPY" "\$@"
W
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m simplex_cli "$@"\n' "$BR" > "$BR/venv/bin/simplex"
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m pytest "$@"\n' "$BR" > "$BR/venv/bin/pytest"
cp "$BR/venv/bin/python" "$BR/venv/bin/python3"
chmod +x "$BR/venv/bin/python" "$BR/venv/bin/python3" "$BR/venv/bin/simplex" "$BR/venv/bin/pytest"
if [ -n "$WIN" ]; then printf '#!/bin/sh
exec "%s" "$@"
' "$LRUFF" > "$BR/venv/bin/ruff"; chmod +x "$BR/venv/bin/ruff"
else ln -sf "$LRUFF" "$BR/venv/bin/ruff"; fi
BRP="$BR"; [ -n "$WIN" ] && BRP="$(cygpath -u "$BR")"   # PATH entries need the /h/... form in Git Bash
cat > "$SB/env.sh" <<E
export SB="$SB" BR="$BR"
export PATH="$BRP/venv/bin:\$PATH"
export SIMPLEX_DASHBOARD_PORT=9
unset ANTHROPIC_API_KEY SIMPLEX_PROJECT CLAUDE_CODE_SESSION_ID CLAUDE_PID
cd "$BR"
E
# Fail closed: read the copy's projects.yaml with the brain's own resolver; if a simplex_dashboard entry still points
# anywhere but the missing folder (a format the line edit above did not recognise), the sandbox is removed.
D="$(cd "$BR" && env -u SIMPLEX_PROJECT -u CLAUDE_CODE_SESSION_ID -u CLAUDE_PID "$BR/venv/bin/python" -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import project_resolver as r; p = r.get_project("simplex_dashboard"); print(str(p["path"]).replace(chr(92), "/") if p else "-")')"
if [ "$D" != "-" ] && [ "$D" != "$SB/no-dashboard" ]; then
  rm -rf "$SB"; echo "ERROR the copy's simplex_dashboard entry still points at $D; sandbox removed" >&2; exit 1
fi
# Fail closed for the in-repo runner: the copy's dashboard/ must hold no data/ (the live token and marks).
if [ -e "$BR/dashboard/data" ]; then
  rm -rf "$SB"; echo "ERROR the copy's dashboard/data exists (the live token or marks); sandbox removed" >&2; exit 1
fi
# Fail closed for every store: each project path and each memory store the copy's resolver names lies inside the
# sandbox (a projects.yaml shape the line edit did not recognise keeps a live path), or the sandbox is removed.
O="$(cd "$BR" && env -u SIMPLEX_PROJECT -u CLAUDE_CODE_SESSION_ID -u CLAUDE_PID "$BR/venv/bin/python" - "$SB" <<'PY'
import os, sys
sys.path.insert(0, "src/utils/agent_skills"); import project_resolver as r
box = os.path.realpath(sys.argv[1]) + os.sep
names = ["you", "simplex_mind"] + list(r.load_projects())
paths = [p["path"] for p in r.load_projects().values()] + [str(r.get_memory_db_path(n)) for n in names]
print(" ".join(p for p in paths if not os.path.realpath(p).startswith(box)))
PY
)"
if [ -n "$O" ]; then
  rm -rf "$SB"; echo "ERROR the copy's projects.yaml still names paths outside the sandbox: $O; sandbox removed" >&2; exit 1
fi
# Branch mode: on a registered project's brain branch, untargeted ticket and memory writes in the copy route to
# that project's sandbox folder (its copies, not its live folder).
P="$(cd "$BR" && env -u SIMPLEX_PROJECT -u CLAUDE_CODE_SESSION_ID -u CLAUDE_PID "$BR/venv/bin/python" -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import project_resolver as r; a = r.get_active_project(); print(a["name"] if a else "")' 2>/dev/null || true)"
[ -n "$P" ] && echo "NOTE the copy is on project $P's branch: untargeted writes go to its sandbox folder $SB/projects/$P" >&2
echo "sandbox $K ready: $SB"
