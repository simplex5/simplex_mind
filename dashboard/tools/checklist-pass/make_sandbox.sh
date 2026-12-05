#!/usr/bin/env bash
# make_sandbox.sh <K> : a throwaway copy of the brain, dashboard/ included, for walking dashboard checklists safely.
#   $SBROOT/sb<K>/brain             copy of simplex_mind (no venv, no backups), databases copied with SQLite's backup API
#   $SBROOT/sb<K>/brain/dashboard   its dashboard/ (DS; node_modules symlinked to the live one, data/ copied)
#   $SBROOT/sb<K>/shots             the sandbox's watched screenshot folder (5 recent screenshots copied)
#   $SBROOT/sb<K>/env.sh            source it: BR, DS, PORT, SIMPLEX_DASHBOARD_PORT, PYTHONPATH, PATH with sandbox python/simplex first
# The dashboard is simplex_mind's dashboard/ folder (SIMP-D2-241), so one copy holds both. SIMPLEX_DASHBOARD_PORT
# is the sandbox server's port in every sandbox command: `simplex checklist marks` there never reaches the live
# runner on 4317, though the copied data/token is the live one. A registered simplex_dashboard project (its DASH
# tickets) points at a copy in $SBROOT/sb<K>/dash-project. The live databases, the live data/ and
# ~/Pictures/Screenshots are only read.
set -euo pipefail
K="$1"
SBROOT="${SBROOT:-${TMPDIR:-/tmp}/simplex-checklist-sandbox}"
SB="$SBROOT/sb$K"; BR="$SB/brain"; DS="$BR/dashboard"; PORT=$((4400 + K))
LIVE_DS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; LIVE_BR="$(cd "$LIVE_DS/.." && pwd)"
LPY="$LIVE_BR/venv/bin/python"
rm -rf "$SB"; mkdir -p "$SB/shots" "$SB/bin"

rsync -a --exclude venv --exclude database/backups --exclude node_modules --exclude .work --exclude /dashboard/data \
  --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude '*.bak' "$LIVE_BR/" "$BR/"
mkdir -p "$DS/data"
if [ -d "$LIVE_DS/data" ]; then cp -R "$LIVE_DS/data/." "$DS/data/"; fi
ln -s "$LIVE_DS/web/node_modules" "$DS/web/node_modules"

"$LPY" - "$LIVE_BR" "$BR" "$SB" <<'PY'
import re, sqlite3, sys, pathlib
lb, sb, box = map(pathlib.Path, sys.argv[1:])
def copy_db(src, dst):
    if not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True); d = sqlite3.connect(dst)
    s.backup(d); d.close(); s.close()
for n in ("tickets.db", "conversation_history.db", "hooks.db"):
    copy_db(lb / "database" / n, sb / "database" / n)
copy_db(lb / "database/memory/memory.db", sb / "database/memory/memory.db")
# a registered simplex_dashboard project (its DASH tickets) points at a copy inside the sandbox
sys.path.insert(0, str(lb / "src/utils/agent_skills")); import project_resolver
proj = project_resolver.get_project("simplex_dashboard")
yml = sb / "projects.yaml"
if proj and yml.exists():
    dest = box / "dash-project"
    (dest / "database").mkdir(parents=True, exist_ok=True)
    copy_db(pathlib.Path(proj["path"]).expanduser() / "database/tickets.db", dest / "database/tickets.db")
    lines, inside = yml.read_text(encoding="utf-8").split("\n"), None
    for i, line in enumerate(lines):
        m = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
        inside = m.group(1) if m else (None if re.match(r"^\S", line) else inside)
        if inside == "simplex_dashboard" and re.match(r"^\s+path:", line):
            lines[i] = re.sub(r"(path:\s*).*$", lambda g: g.group(1) + dest.as_posix(), line)
    yml.write_text("\n".join(lines), encoding="utf-8")
    if dest.as_posix() not in yml.read_text(encoding="utf-8"):
        sys.exit("projects.yaml rewrite failed")
PY

ls -t "$HOME/Pictures/Screenshots"/*.png 2>/dev/null | head -5 | while read -r f; do cp "$f" "$SB/shots/"; done
printf '{"watch_folder": "%s"}\n' "$SB/shots" > "$DS/data/settings.json"

# a sandbox venv: python and simplex wrappers that load the sandbox brain's code first
mkdir -p "$BR/venv/bin"
cat > "$BR/venv/bin/python" <<EOF
#!/bin/sh
export SIMPLEX_DASHBOARD_PORT=$PORT PYTHONPATH="$BR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$LPY" "\$@"
EOF
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m simplex_cli "$@"\n' "$BR" > "$BR/venv/bin/simplex"
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m pytest "$@"\n' "$BR" > "$BR/venv/bin/pytest"
printf '#!/bin/sh\nexec "%s/venv/bin/ruff" "$@"\n' "$LIVE_BR" > "$BR/venv/bin/ruff"
cat > "$BR/venv/bin/activate" <<EOF
export SIMPLEX_DASHBOARD_PORT=$PORT PYTHONPATH="$BR/src" PATH="$BR/venv/bin:\$PATH"
EOF
chmod +x "$BR/venv/bin/"{python,simplex,pytest,ruff}
cp "$BR/venv/bin/simplex" "$SB/bin/simplex"; cp "$BR/venv/bin/python" "$SB/bin/python"; cp "$BR/venv/bin/python" "$SB/bin/python3"
printf '#!/bin/sh\nmkdir -p "%s/xdg"; export XDG_DATA_HOME="%s/xdg"\ncd "%s" && exec "%s/venv/bin/python" -m server --port %s "$@"\n' "$SB" "$SB" "$DS" "$BR" "$PORT" > "$SB/bin/simplex-dashboard"
chmod +x "$SB/bin/"*

cat > "$SB/env.sh" <<EOF
export SB="$SB" BR="$BR" DS="$DS" PORT=$PORT SIMPLEX_DASHBOARD_PORT=$PORT PYTHONPATH="$BR/src"
export PATH="$SB/bin:$BR/venv/bin:\$PATH"
export TOK="\$(cat "$DS/data/token")" BASE="http://127.0.0.1:$PORT"
EOF
echo "sandbox $K ready: $SB (server port $PORT)"
