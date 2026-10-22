#!/usr/bin/env bash
# make_brain_sandbox.sh <K> <root>: a brain-only sandbox for a checklist pass (checklist-pass skill).
# <root>/sb<K>/brain is a copy of this brain (no venv, .work, backups or design), its databases copied with
# SQLite's backup API, and a venv wrapper that runs the copy's code; <root>/sb<K>/env.sh: source it in every
# Bash call (PATH, cd into the copy). The live brain and its databases are only read.
# Cut off from live data on purpose: no ANTHROPIC_API_KEY, no SIMPLEX_PROJECT, no active_project in the copy's
# config, and the copy's simplex_dashboard entry points at a folder that does not exist with the runner port
# closed, so `simplex checklist marks` in a sandbox fails instead of marking the user's live checklists.
# macOS/Linux (bash, venv/bin); on Windows adapt the venv paths.
set -euo pipefail
K="${1:?usage: make_brain_sandbox.sh <K> <root>}"; ROOT="${2:?usage: make_brain_sandbox.sh <K> <root>}"
LIVE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)"; LPY="$LIVE/venv/bin/python"
ROOT="$("$LPY" -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$ROOT")"   # checked before anything is created
case "$ROOT/" in
  "$LIVE/.work/"*) ;;                      # the brain's git-ignored scratch folder: fine (rsync skips .work)
  "$LIVE/"*) echo "ERROR root $ROOT is inside the live brain; use $LIVE/.work/<TICKET-ID>/sandbox or a folder outside it" >&2; exit 1 ;;
esac
mkdir -p "$ROOT"
SB="$ROOT/sb$K"; BR="$SB/brain"
rm -rf "$SB"; mkdir -p "$SB"
rsync -a --exclude venv --exclude database/backups --exclude .work --exclude design --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude '*.bak' "$LIVE/" "$BR/"
"$LPY" - "$LIVE" "$BR" "$SB" <<'PY'
import json, re, sqlite3, sys, pathlib
lb, sb, box = map(pathlib.Path, sys.argv[1:])
for rel in ("database/tickets.db", "database/hooks.db", "database/memory/memory.db", "database/conversation_history.db"):
    src, dst = lb/rel, sb/rel
    if not src.exists(): continue
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close()
# no project setting in the copy: an untargeted write must not route to a live project's tickets.db
cfg = sb / "database" / "config.json"
if cfg.exists():
    data = json.loads(cfg.read_text(encoding="utf-8"))
    if isinstance(data, dict) and data.pop("active_project", None) is not None:
        cfg.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
# the copy's runner entry points nowhere: marks from a sandbox never reach the user's live runner
yml = sb / "projects.yaml"
if yml.exists():
    lines, out, inside, seen, cut = yml.read_text(encoding="utf-8").split("\n"), [], False, False, False
    for line in lines:
        m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
        if m:
            inside = m.group(1) == "simplex_dashboard"
            seen = seen or inside
        elif inside and re.match(r"^\s+path:", line):
            line = re.sub(r"(path:\s*).*$", lambda g: g.group(1) + str(box / "no-dashboard"), line)
            cut = True
        out.append(line)
    yml.write_text("\n".join(out), encoding="utf-8")
    if seen and not cut:   # a sandbox that could still reach the live runner is not made
        sys.exit("ERROR the copy's simplex_dashboard entry has no path: line to cut off; sandbox not usable")
PY
mkdir -p "$BR/venv/bin"
cat > "$BR/venv/bin/python" <<W
#!/bin/sh
export PYTHONPATH="$BR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$LPY" "\$@"
W
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m simplex_cli "$@"\n' "$BR" > "$BR/venv/bin/simplex"
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m pytest "$@"\n' "$BR" > "$BR/venv/bin/pytest"
cp "$BR/venv/bin/python" "$BR/venv/bin/python3"
chmod +x "$BR/venv/bin/python" "$BR/venv/bin/python3" "$BR/venv/bin/simplex" "$BR/venv/bin/pytest"
ln -sf "$LIVE/venv/bin/ruff" "$BR/venv/bin/ruff"
cat > "$SB/env.sh" <<E
export SB="$SB" BR="$BR"
export PATH="$BR/venv/bin:\$PATH"
export SIMPLEX_DASHBOARD_PORT=9
unset ANTHROPIC_API_KEY SIMPLEX_PROJECT
cd "$BR"
E
# Fail closed: read the copy's projects.yaml with the brain's own resolver; if a simplex_dashboard entry still points
# anywhere but the missing folder (a format the line edit above did not recognise), the sandbox is removed.
D="$(cd "$BR" && env -u SIMPLEX_PROJECT "$BR/venv/bin/python" -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import project_resolver as r; p = r.get_project("simplex_dashboard"); print(p["path"] if p else "-")')"
if [ "$D" != "-" ] && [ "$D" != "$SB/no-dashboard" ]; then
  rm -rf "$SB"; echo "ERROR the copy's simplex_dashboard entry still points at $D; sandbox removed" >&2; exit 1
fi
# Branch mode: on a registered project's brain branch, untargeted ticket and memory writes in the copy route to
# that project's live folder. Say so; copy the project in and repoint it before any write step (verifier brief).
P="$(cd "$BR" && env -u SIMPLEX_PROJECT "$BR/venv/bin/python" -c 'import sys; sys.path.insert(0, "src/utils/agent_skills"); import project_resolver as r; a = r.get_active_project(); print(a["name"] if a else "")' 2>/dev/null || true)"
[ -n "$P" ] && echo "WARN the copy is on project $P's branch: untargeted writes reach $P's live folder; copy it into $SB and repoint its path: line first" >&2
echo "sandbox $K ready: $SB"
