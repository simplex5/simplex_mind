#!/usr/bin/env bash
# simplex_mind — cron jobs for macOS/Linux (the POSIX sibling of setup_windows_tasks.ps1).
#
# Installs a managed block in the current user's crontab (idempotent — re-run to update;
# every line outside the block is preserved untouched):
#   every 5 min   conversation_ingest.py --quiet --log   (transcript history safety net)
#   Sun 04:30     memory_sweep.py                        (weekly retire proposal, local only)
#   Sun 04:00     subconscious_audit.py                  (ONLY with --with-audit: runs headless
#                                                          `claude -p`, max 5 calls/run — spends usage)
#
# Usage:
#   scripts/setup_cron.sh                 # install/update ingest + sweep
#   scripts/setup_cron.sh --with-audit    # also install the weekly subconscious audit
#   scripts/setup_cron.sh --print         # show the block that would be installed, change nothing
#   scripts/setup_cron.sh --remove        # remove the managed block
#
# Bash 3.2-compatible (macOS ships bash 3.2). No PATH= line is written: a PATH assignment in a
# crontab applies to every later line, including entries that are not ours.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$REPO/venv/bin/python"
SK="$REPO/src/utils/agent_skills"
LOGS="$REPO/logs"
# The markers carry the checkout path so two clones on one machine keep separate blocks.
BEGIN="# >>> simplex_mind $REPO (managed by scripts/setup_cron.sh — edit there, not here) >>>"
END="# <<< simplex_mind $REPO <<<"

mode=install
with_audit=0
for arg in "$@"; do
    case "$arg" in
        --with-audit) with_audit=1 ;;
        --print) mode=print ;;
        --remove) mode=remove ;;
        -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
        *) echo "setup_cron: unknown option '$arg' (try --help)" >&2; exit 2 ;;
    esac
done

if ! command -v crontab >/dev/null 2>&1; then
    echo "setup_cron: 'crontab' not found." >&2
    echo "  Debian/Ubuntu: sudo apt install cron && sudo systemctl enable --now cron" >&2
    echo "  Fedora/Arch:   install 'cronie' and enable 'crond'" >&2
    echo "  Conversation history is still captured by the Stop hook; only the 5-min backfill is missing." >&2
    exit 3
fi

if [ "$mode" != remove ] && [ ! -x "$PY" ]; then
    echo "setup_cron: $PY missing — run scripts/bootstrap.sh first (cron jobs use the venv)." >&2
    exit 4
fi

claude_bin=""
if [ "$with_audit" = 1 ] && [ "$mode" != remove ]; then
    claude_bin="$(command -v claude || true)"
    if [ -z "$claude_bin" ]; then
        echo "setup_cron: --with-audit needs the 'claude' CLI on PATH" >&2
        exit 5
    fi
fi

block() {
    echo "$BEGIN"
    echo "*/5 * * * * \"$PY\" \"$SK/conversation/conversation_ingest.py\" --quiet --log >> \"$LOGS/conversation_ingest.log\" 2>&1"
    echo "30 4 * * 0 \"$PY\" \"$SK/memory/memory_sweep.py\" >> \"$LOGS/memory_sweep.cron.log\" 2>&1"
    if [ -n "$claude_bin" ]; then
        # env PATH scoped to this one entry: the audit shells out to `claude`.
        echo "0 4 * * 0 env PATH=\"$(dirname "$claude_bin"):/usr/local/bin:/usr/bin:/bin\" \"$PY\" \"$SK/subconscious/subconscious_audit.py\" >> \"$LOGS/subconscious_audit.cron.log\" 2>&1"
    fi
    echo "$END"
}

if [ "$mode" = print ]; then
    block
    exit 0
fi

# Current crontab minus our block ("no crontab for user" exits 1 — treat as empty).
# Also drops legacy hand-added entries that run this checkout's scripts (the pre-script
# SETUP.md told users to paste them), so a re-run never duplicates a job.
current="$(crontab -l 2>/dev/null || true)"
legacy="$(printf '%s\n' "$current" | awk -v b="$BEGIN" -v e="$END" -v sk="$SK/" '
    $0 == b { skip = 1; next }
    $0 == e { skip = 0; next }
    !skip && index($0, sk) && $0 !~ /^[[:space:]]*#/' | grep -c . || true)"
others="$(printf '%s\n' "$current" | awk -v b="$BEGIN" -v e="$END" -v sk="$SK/" '
    $0 == b { skip = 1; next }
    $0 == e { skip = 0; next }
    !skip && !(index($0, sk) && $0 !~ /^[[:space:]]*#/)' | sed -e '/^$/N;/^\n$/D')"
if [ "$legacy" != 0 ]; then
    echo "setup_cron: replaced $legacy hand-added simplex_mind cron line(s) with the managed block"
fi
if printf '%s\n' "$others" | grep -q '^[[:space:]]*PATH='; then
    echo "setup_cron: note — your crontab has a PATH= line outside the managed block. It applies to" \
         "every entry below it; if it was only added for simplex_mind (old SETUP.md), delete it with 'crontab -e'."
fi

mkdir -p "$LOGS"
if [ "$mode" = remove ]; then
    new="$others"
else
    new="$(printf '%s\n%s\n' "$others" "$(block)" | sed -e '/./,$!d')"
fi

if [ -z "$(printf '%s' "$new" | tr -d '[:space:]')" ]; then
    crontab -r 2>/dev/null || true
else
    printf '%s\n' "$new" | crontab -
fi

if [ "$mode" = remove ]; then
    echo "OK removed the simplex_mind cron block"
else
    echo "OK simplex_mind cron block installed:"
    block | sed -e '1d;$d' -e 's/^/  /'
fi
