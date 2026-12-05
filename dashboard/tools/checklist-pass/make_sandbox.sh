#!/usr/bin/env bash
# make_sandbox.sh <K> : a throwaway copy of the brain and the dashboard for walking checklists safely.
#   $SBROOT/sb<K>/brain   copy of simplex_mind (no venv, no backups), databases copied with SQLite's backup API
#   $SBROOT/sb<K>/dash    copy of simplex_dashboard (node_modules symlinked to the live one, data/ copied)
#   $SBROOT/sb<K>/shots   the sandbox's watched screenshot folder (5 recent screenshots copied)
#   $SBROOT/sb<K>/env.sh  source it: BR, DS, PORT, SIMPLEX_MIND_ROOT, PYTHONPATH, PATH with sandbox python/simplex first
# The live databases, the live data/ and ~/Pictures/Screenshots are only read.
set -euo pipefail
K="$1"
SBROOT="${SBROOT:-${TMPDIR:-/tmp}/simplex-checklist-sandbox}"
SB="$SBROOT/sb$K"; BR="$SB/brain"; DS="$SB/dash"; PORT=$((4400 + K))
LIVE_BR="${SIMPLEX_MIND_ROOT:-$HOME/projects/simplex_mind}"; LIVE_DS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LPY="$LIVE_BR/venv/bin/python"
rm -rf "$SB"; mkdir -p "$SB/shots" "$SB/bin"

rsync -a --exclude venv --exclude database/backups --exclude node_modules --exclude .work \
  --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' --exclude '*.bak' "$LIVE_BR/" "$BR/"
rsync -a --exclude node_modules --exclude .work --exclude '*.db' --exclude '*.db-wal' --exclude '*.db-shm' \
  "$LIVE_DS/" "$DS/"
ln -s "$LIVE_DS/web/node_modules" "$DS/web/node_modules"

"$LPY" - "$LIVE_BR" "$BR" "$LIVE_DS" "$DS" <<'EOF'
import sqlite3, sys, pathlib
lb, sb, ld, sd = map(pathlib.Path, sys.argv[1:])
pairs = [(lb / "database" / n, sb / "database" / n) for n in ("tickets.db", "conversation_history.db", "hooks.db")]
pairs += [(lb / "database/memory/memory.db", sb / "database/memory/memory.db"), (ld / "database/tickets.db", sd / "database/tickets.db")]
for src, dst in pairs:
    if not src.exists():
        continue
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True); d = sqlite3.connect(dst)
    s.backup(d); d.close(); s.close()
EOF

# projects.yaml: simplex_dashboard points at the sandbox copy
sed -i "s#^\(\s*path:\s*\)~/projects/simplex_dashboard\s*\$#\1$DS#" "$BR/projects.yaml"
grep -q "$DS" "$BR/projects.yaml" || { echo "projects.yaml rewrite failed" >&2; exit 1; }

ls -t "$HOME/Pictures/Screenshots"/*.png 2>/dev/null | head -5 | while read -r f; do cp "$f" "$SB/shots/"; done
printf '{"watch_folder": "%s"}\n' "$SB/shots" > "$DS/data/settings.json"

# a sandbox venv: python and simplex wrappers that load the sandbox brain's code first
mkdir -p "$BR/venv/bin"
cat > "$BR/venv/bin/python" <<EOF
#!/bin/sh
export SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$LPY" "\$@"
EOF
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m simplex_cli "$@"\n' "$BR" > "$BR/venv/bin/simplex"
printf '#!/bin/sh\nexec "%s/venv/bin/python" -m pytest "$@"\n' "$BR" > "$BR/venv/bin/pytest"
printf '#!/bin/sh\nexec "%s/venv/bin/ruff" "$@"\n' "$LIVE_BR" > "$BR/venv/bin/ruff"
cat > "$BR/venv/bin/activate" <<EOF
export SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src" PATH="$BR/venv/bin:\$PATH"
EOF
chmod +x "$BR/venv/bin/"{python,simplex,pytest,ruff}
cp "$BR/venv/bin/simplex" "$SB/bin/simplex"; cp "$BR/venv/bin/python" "$SB/bin/python"; cp "$BR/venv/bin/python" "$SB/bin/python3"
printf '#!/bin/sh\nmkdir -p "%s/xdg"; export XDG_DATA_HOME="%s/xdg"\ncd "%s" && exec "%s/venv/bin/python" -m server --port %s "$@"\n' "$SB" "$SB" "$DS" "$BR" "$PORT" > "$SB/bin/simplex-dashboard"
chmod +x "$SB/bin/"*

cat > "$SB/env.sh" <<EOF
export SB="$SB" BR="$BR" DS="$DS" PORT=$PORT SIMPLEX_MIND_ROOT="$BR" PYTHONPATH="$BR/src"
export PATH="$SB/bin:$BR/venv/bin:\$PATH"
export TOK="\$(cat "$DS/data/token")" BASE="http://127.0.0.1:$PORT"
EOF
echo "sandbox $K ready: $SB (server port $PORT)"
