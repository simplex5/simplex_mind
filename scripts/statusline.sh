#!/usr/bin/env bash
# Claude Code StatusLine - bash port matching ccstatusline-style layout
# Layout:
#   Line 1: MODEL <name> (<effort>)  VERSION <ver>          CONTEXT <used> / <total> (<pct>%) [bar]
#   Line 2: PROJECT <active project> (<session|setting|branch>)   ELAPSED <hh:mm:ss>
#           (PROJECT none (brain) when no project is active)
#   Line 3: BRANCH <branch> (<dirty>)  PATH <cwd>
#   Line 4: ─────────────────────────────────────────────────────────
#   Line 5: IN <in>  OUT <out> •        CACHE <cache>   SESSION $<cost>
#   Line 6: BLOCK [bar] <pct>%          RESETS <5h_reset>   BLOCK $<block>
#   Line 7: WEEK  [bar] <pct>%          RESETS <7d_reset>   TODAY $<today>

set -euo pipefail

# ── Portability: interpreter + state dir (Linux and Windows Git Bash) ───────
# Windows has no real python3 (the MS Store stub hijacks the name); use py.
# State files must land where Windows-native Python's tempfile.gettempdir()
# looks (%LOCALAPPDATA%\Temp), not Git Bash's internal /tmp.
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
        PY=py
        if [[ -n "${LOCALAPPDATA:-}" ]] && command -v cygpath &>/dev/null; then
            STATE_DIR="$(cygpath -u "$LOCALAPPDATA")/Temp"
        else
            STATE_DIR="${TEMP:-/tmp}"
        fi
        ;;
    *)  PY=python3; STATE_DIR=/tmp ;;
esac

# ── Cache dir + numeric guard (SIMP-D2-144) ─────────────────────────────────
# The caches are read back and fed to arithmetic, so they live where only this user
# can write: /tmp is shared on Linux/macOS, and a cache file planted there by another
# user would be evaluated by (( )). %LOCALAPPDATA%\Temp is already per-user.
# claude_session_state.json (the status JSON, written below) also lives in CACHE_DIR.
if [[ "$STATE_DIR" == /tmp ]]; then
    CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/claude-statusline"
    mkdir -p "$CACHE_DIR" 2>/dev/null || true
    chmod 700 "$CACHE_DIR" 2>/dev/null || true   # best effort; it sits under $HOME either way
    [[ -d "$CACHE_DIR" && -w "$CACHE_DIR" ]] || CACHE_DIR="$STATE_DIR"
else
    CACHE_DIR="$STATE_DIR"
fi

# num <value> [default] — the value when it is a plain non-negative integer, else the
# default. Everything read back from a file or the network passes through here before
# it reaches (( )), which evaluates its operands as expressions.
num() {
    if [[ "${1:-}" =~ ^[0-9]+$ ]]; then printf '%d' "$((10#$1))"; else printf '%s' "${2:-0}"; fi
}

# ── Read stdin ──────────────────────────────────────────────────────────────
INPUT=$(cat)
echo "$INPUT" > "$CACHE_DIR/claude_session_state.json"
[[ -z "$INPUT" ]] && printf "Claude" && exit 0

# ── JSON helpers (pure bash via python3 fallback or jq) ─────────────────────
jget() {
    # Usage: jget <json> <key_path>  e.g. jget "$JSON" '.model.display_name'
    if command -v jq &>/dev/null; then
        printf '%s' "$1" | jq -r "$2 // empty" 2>/dev/null
    else
        "$PY" -c "
import sys, json
data = json.loads(sys.argv[1])
path = sys.argv[2].split(' // ')[0].strip()  # drop jq-style '// default' suffix
keys = path.lstrip('.').split('.')
val = data
for k in keys:
    if isinstance(val, dict): val = val.get(k)
    else: val = None
print(val if val is not None else '', end='')
" "$1" "$2" 2>/dev/null
    fi
}

jget_int() {
    local v
    v=$(jget "$1" "$2")
    printf '%d' "${v:-0}" 2>/dev/null || printf '0'
}

# ── ANSI colors (magenta/pink labels, green values, cyan bars) ───────────────
E=$'\033'
RESET="${E}[0m"
BOLD="${E}[1m"
DIM="${E}[2m"

# Labels: bright magenta/pink (matching screenshot)
LABEL="${E}[38;2;255;100;200m"
# Values: bright green
VAL="${E}[38;2;0;230;100m"
# Numbers/data: white
WHT="${E}[38;2;220;220;220m"
# Cyan for context bar fill / pct
CYAN="${E}[38;2;0;200;200m"
# Session cost: green
GCOST="${E}[38;2;0;230;100m"
# Orange for warnings
ORANGE="${E}[38;2;255;176;85m"
# Red for critical
RED="${E}[38;2;255;85;85m"
# Yellow
YEL="${E}[38;2;230;200;0m"
# Separator color: dim magenta
SEP="${DIM}${E}[35m"

# ── Parse main JSON ──────────────────────────────────────────────────────────
MODEL=$(jget "$INPUT" '.model.display_name')
[[ -z "$MODEL" ]] && MODEL="Claude"

# The main session's effort level (low/medium/high/xhigh/max), shown beside the model;
# left out when Claude Code sends no effort field (SIMP-L3-015).
EFFORT=$(jget "$INPUT" '.effort.level')
case "$EFFORT" in
    xhigh|max) EFFORT_COL="${ORANGE}" ;;
    high)      EFFORT_COL="${VAL}" ;;
    *)         EFFORT_COL="${WHT}" ;;
esac

VERSION=$(jget "$INPUT" '.version // empty')
[[ -z "$VERSION" ]] && VERSION=""

CWD=$(jget "$INPUT" '.workspace.current_dir // empty')
[[ -z "$CWD" ]] && CWD=$(pwd)
# Expand ~ equivalent. The ~ comes from a variable: macOS /bin/bash 3.2 keeps the
# backslash of a \~ replacement literally, which broke every ${CWD/#\~/$HOME} below (SIMP-L3-015).
TILDE='~'
CWD="${CWD/#$HOME/$TILDE}"

PROJECT=$(basename "${CWD/#\~/$HOME}" 2>/dev/null || printf '%s' "$CWD")

# Active project resolution, in the order of project_resolver.py:_resolve() (SIMP-014,
# SIMP-D1-121, SIMP-D1-177): this session's stamp (the project the SessionStart hook
# recorded in database/hooks.db), then the active_project setting in database/config.json,
# then the project whose branch: is the simplex_mind git branch. A stamp or a setting counts
# only when it names a project in projects.yaml, and a stamp that names no project skips the
# setting (SIMP-D2-211: a session started with no project keeps none). Only SIMPLEX_PROJECT
# (step 2 there) is not visible to the status line. ACTIVE_SOURCE records the step that won:
# session, setting, branch, or empty when no project is active.
ACTIVE_PROJECT_NAME=""
ACTIVE_PROJECT_PATH=""
ACTIVE_SOURCE=""
PROJECTS_YAML="${CWD/#\~/$HOME}/projects.yaml"
CONFIG_JSON="${CWD/#\~/$HOME}/database/config.json"
HOOKS_DB="${CWD/#\~/$HOME}/database/hooks.db"
_SLUG_RE='^[A-Za-z0-9][A-Za-z0-9_.-]*$'

# lookup_project <name> — succeeds when <name> is a project in projects.yaml, with its
# path (~ expanded) in _LOOKUP_PATH.
lookup_project() {
    local want="$1" line _name="" _path=""
    _LOOKUP_PATH=""
    [[ -n "$want" && -f "$PROJECTS_YAML" ]] || return 1
    while IFS= read -r line; do
        line=${line%$'\r'}   # projects.yaml may be saved with CRLF on Windows
        if [[ "$line" =~ ^[[:space:]]{2}([a-zA-Z0-9_.-]+):$ ]]; then
            [[ "$_name" == "$want" ]] && break
            _name="${BASH_REMATCH[1]}"
            _path=""
        elif [[ "$line" =~ ^[[:space:]]+path:[[:space:]]*(.+)$ ]]; then
            _path="${BASH_REMATCH[1]}"
        fi
    done < "$PROJECTS_YAML"
    [[ "$_name" == "$want" ]] || return 1
    _LOOKUP_PATH="${_path/#\~/$HOME}"
    return 0
}

# hooks_state <hook> <session_id> — the JSON state of one hook_session_state row of hooks.db,
# empty when there is none; read with sqlite3, else with $PY. The id is sanitised by the caller.
hooks_state() {
    local _hs=""
    [[ -f "$HOOKS_DB" ]] || return 0
    if command -v sqlite3 &>/dev/null; then
        _hs=$(sqlite3 "$HOOKS_DB" "SELECT state FROM hook_session_state WHERE hook = '$1' AND session_id = '$2';" 2>/dev/null || true)
    else
        _hs=$("$PY" -c "
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    for row in conn.execute(sys.argv[4], (sys.argv[2], sys.argv[3])):
        print(row[0])
    conn.close()
except: pass
" "$HOOKS_DB" "$1" "$2" "SELECT state FROM hook_session_state WHERE hook = ? AND session_id = ?" 2>/dev/null || true)
    fi
    printf '%s' "${_hs//$'\r'/}"
}

# The session's stamp: hook_session_state row hook='session', key "project" of its JSON
# state. Read three ways (SIMP-D2-211): no stamp, a stamp naming no project, a project. A
# found name never changes for a session, nor does a stamp without a project, so both are
# cached for good (the latter as the word ":none", which is no slug); no stamp is cached as
# an empty file and re-checked after 5 s. A name read back, cache or DB, must be a slug or
# it counts as no stamp (SIMP-D2-144), as an unregistered one falls to the setting.
_STAMP=""
_STAMP_NONE=false
_SESS_ID=$(jget "$INPUT" '.session_id // empty')
_SESS_ID=${_SESS_ID//[^a-zA-Z0-9_-]/}   # it becomes part of a file name and of the query
if [[ -n "$_SESS_ID" ]]; then
    _STAMP_CACHE="$CACHE_DIR/claude-statusline-session-project-${_SESS_ID}"
    _STAMP_NEEDS_QUERY=true
    if [[ -f "$_STAMP_CACHE" ]]; then
        _cached=$(cat "$_STAMP_CACHE" 2>/dev/null || true)
        if [[ "$_cached" =~ $_SLUG_RE ]]; then
            _STAMP="$_cached"
            _STAMP_NEEDS_QUERY=false
        elif [[ "$_cached" == ":none" ]]; then
            _STAMP_NONE=true
            _STAMP_NEEDS_QUERY=false
        else
            _SC_AGE=$(( $(date +%s) - $(num "$(date -r "$_STAMP_CACHE" +%s 2>/dev/null || true)") ))
            (( _SC_AGE < 5 )) && _STAMP_NEEDS_QUERY=false
        fi
    fi
    if [[ "$_STAMP_NEEDS_QUERY" == "true" ]]; then
        _state=$(hooks_state session "$_SESS_ID")
        _stamp_re='"project"[[:space:]]*:[[:space:]]*"([^"]*)"'
        _found=""
        [[ "$_state" =~ $_stamp_re ]] && _found="${BASH_REMATCH[1]}"
        if [[ -n "$_found" ]]; then
            [[ "$_found" =~ $_SLUG_RE ]] && _STAMP="$_found"
        elif [[ "$_state" == "{"* ]]; then
            _STAMP_NONE=true    # a stamp, and it names no project
        fi
        if [[ "$_STAMP_NONE" == "true" ]]; then
            printf '%s' ":none" > "$_STAMP_CACHE" 2>/dev/null || true
        else
            printf '%s' "$_STAMP" > "$_STAMP_CACHE" 2>/dev/null || true
        fi
    fi
fi

# This tab's project before the session is stamped (SIMP-D1-268): right after a /clear or a
# compaction the status line draws before the SessionStart hook writes the new session's
# stamp, and the setting (another tab's switch) showed for those seconds. The tab's process
# row pid-<CLAUDE_PID> already says what the hook will stamp, as project_resolver's inherit
# rule reads it: "pending" when there is one, else "current"; "" means no project. Read
# only while there is no stamp, uncached, since it lasts seconds.
_TAB=""
_TAB_FOUND=false
_TAB_NONE=false
if [[ -z "$_STAMP" && "$_STAMP_NONE" != "true" && "${CLAUDE_PID:-}" =~ ^[0-9]{1,10}$ ]]; then
    _tstate=$(hooks_state process "pid-${CLAUDE_PID}")
    _tab_re=""
    _tab_pend_re='"pending"[[:space:]]*:[[:space:]]*"([^"]*)"'
    _tab_cur_re='"current"[[:space:]]*:[[:space:]]*"([^"]*)"'
    if [[ "$_tstate" =~ $_tab_pend_re ]]; then
        _tab_re="${BASH_REMATCH[1]}"; _TAB_FOUND=true
    elif [[ "$_tstate" =~ $_tab_cur_re ]]; then
        _tab_re="${BASH_REMATCH[1]}"; _TAB_FOUND=true
    fi
    if [[ "$_TAB_FOUND" == "true" ]]; then
        if [[ -z "$_tab_re" ]]; then
            _TAB_NONE=true
        elif [[ "$_tab_re" =~ $_SLUG_RE ]]; then
            _TAB="$_tab_re"
        else
            _TAB_FOUND=false
        fi
    fi
fi

# This tab's waiting switch (SIMP-D2-211): `simplex project use` run inside the tab writes
# `pending` in the process row pid-<CLAUDE_PID>; the tab's next /clear takes it. Read only
# when CLAUDE_PID is digits in the status line's environment. It can change at any time, so
# its cache (one file per pid: "P:<pending>", or "N" for none) is re-read after 10 s; the note
# appears or goes within 10 s of the command or the /clear. A switch that differs from the
# session's project shows on line 2.
_MOVES_TO=""
_CPID="${CLAUDE_PID:-}"
if [[ "$_CPID" =~ ^[0-9]{1,10}$ ]]; then
    _PEND_CACHE="$CACHE_DIR/claude-statusline-pending-${_CPID}"
    _pend_line=""
    _pend_fresh=false
    if [[ -f "$_PEND_CACHE" ]]; then
        _PC_AGE=$(( $(date +%s) - $(num "$(date -r "$_PEND_CACHE" +%s 2>/dev/null || true)") ))
        if (( _PC_AGE < 10 )); then
            _pend_line=$(cat "$_PEND_CACHE" 2>/dev/null || true)
            [[ "$_pend_line" == "N" || "$_pend_line" == P:* ]] && _pend_fresh=true
        fi
    fi
    if [[ "$_pend_fresh" != "true" ]]; then
        _pstate=$(hooks_state process "pid-${_CPID}")
        _pending_re='"pending"[[:space:]]*:[[:space:]]*"([^"]*)"'
        if [[ "$_pstate" =~ $_pending_re ]]; then
            _pend_line="P:${BASH_REMATCH[1]}"
        else
            _pend_line="N"
        fi
        printf '%s' "$_pend_line" > "$_PEND_CACHE" 2>/dev/null || true
    fi
    if [[ "$_pend_line" == P:* ]]; then
        _pending="${_pend_line#P:}"
        if [[ "$_pending" != "${_STAMP:-$_TAB}" ]] && [[ -z "$_pending" || "$_pending" =~ $_SLUG_RE ]]; then
            _MOVES_TO="${_pending:-no project}"
        fi
    fi
fi

# The setting: a slug only, as the resolver accepts (anything else falls to the branch)
_SETTING=""
if [[ -f "$CONFIG_JSON" ]]; then
    _config_text=$(cat "$CONFIG_JSON" 2>/dev/null || true)
    _setting_re='"active_project"[[:space:]]*:[[:space:]]*"([A-Za-z0-9][A-Za-z0-9_.-]*)"'
    if [[ "$_config_text" =~ $_setting_re ]]; then
        _SETTING="${BASH_REMATCH[1]}"
    fi
fi
if [[ -n "$_STAMP" ]] && lookup_project "$_STAMP"; then
    ACTIVE_PROJECT_NAME="$_STAMP"
    ACTIVE_PROJECT_PATH="$_LOOKUP_PATH"
    ACTIVE_SOURCE=session
elif [[ -n "$_TAB" ]] && lookup_project "$_TAB"; then
    ACTIVE_PROJECT_NAME="$_TAB"
    ACTIVE_PROJECT_PATH="$_LOOKUP_PATH"
    ACTIVE_SOURCE=session
elif [[ "$_STAMP_NONE" != "true" && "$_TAB_NONE" != "true" && -n "$_SETTING" ]] && lookup_project "$_SETTING"; then
    ACTIVE_PROJECT_NAME="$_SETTING"
    ACTIVE_PROJECT_PATH="$_LOOKUP_PATH"
    ACTIVE_SOURCE=setting
fi

# Current git branch of the simplex_mind workspace
_CURRENT_BRANCH=""
if command -v git &>/dev/null; then
    _CURRENT_BRANCH=$(git -C "${CWD/#\~/$HOME}" rev-parse --abbrev-ref HEAD 2>/dev/null || true)
fi

if [[ -z "$ACTIVE_PROJECT_NAME" ]] && [[ -f "$PROJECTS_YAML" ]] && [[ -n "$_CURRENT_BRANCH" ]]; then
    _current_name=""
    _current_path=""
    while IFS= read -r line; do
        line=${line%$'\r'}   # projects.yaml may be saved with CRLF on Windows
        if [[ "$line" =~ ^[[:space:]]{2}([a-zA-Z0-9_-]+):$ ]]; then
            _current_name="${BASH_REMATCH[1]}"
            _current_path=""
        elif [[ "$line" =~ ^[[:space:]]+path:[[:space:]]*(.+)$ ]]; then
            _current_path="${BASH_REMATCH[1]}"
        elif [[ "$line" =~ ^[[:space:]]+branch:[[:space:]]*(.+)$ ]]; then
            _branch_val="${BASH_REMATCH[1]}"
            if [[ "$_branch_val" == "$_CURRENT_BRANCH" ]]; then
                ACTIVE_PROJECT_NAME="$_current_name"
                ACTIVE_PROJECT_PATH="${_current_path/#\~/$HOME}"
                ACTIVE_SOURCE=branch
                break
            fi
        fi
    done < "$PROJECTS_YAML"
fi
# The TICKETS line falls back to the brain's own tickets, labelled with the folder name
ACTIVE_PROJECT_PATH="${ACTIVE_PROJECT_PATH:-${CWD/#\~/$HOME}}"
ACTIVE_PROJECT_NAME="${ACTIVE_PROJECT_NAME:-$PROJECT}"

# Git info
BRANCH=""
DIRTY=""
if command -v git &>/dev/null; then
    GIT_BRANCH=$(git -C "${CWD/#\~/$HOME}" rev-parse --abbrev-ref HEAD 2>/dev/null || true)
    if [[ -n "$GIT_BRANCH" ]]; then
        BRANCH="$GIT_BRANCH"
        # Count modified/untracked
        DIRTY_COUNT=$(git -C "${CWD/#\~/$HOME}" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
        [[ "$DIRTY_COUNT" -gt 0 ]] && DIRTY="?${DIRTY_COUNT}" || DIRTY=""
    fi
fi

# Context window
CTX_SIZE=$(jget_int "$INPUT" '.context_window.context_window_size')
[[ "$CTX_SIZE" -eq 0 ]] && CTX_SIZE=200000

INPUT_TOK=$(jget_int "$INPUT" '.context_window.current_usage.input_tokens')
CACHE_CREATE=$(jget_int "$INPUT" '.context_window.current_usage.cache_creation_input_tokens')
CACHE_READ=$(jget_int "$INPUT" '.context_window.current_usage.cache_read_input_tokens')
CURRENT_TOK=$(( INPUT_TOK + CACHE_CREATE + CACHE_READ ))

# Total cache tokens shown in CACHE field
CACHE_TOTAL=$(( CACHE_CREATE + CACHE_READ ))

# Output tokens
OUT_TOK=$(jget_int "$INPUT" '.context_window.current_usage.output_tokens')

# Cost
SESSION_COST=$(jget "$INPUT" '.cost.total_cost_usd // empty')
[[ -z "$SESSION_COST" ]] && SESSION_COST="0"

# Elapsed - from session start if available
ELAPSED=$(jget "$INPUT" '.session.elapsed_ms // empty')
if [[ "$ELAPSED" =~ ^[0-9]+$ ]]; then
    ELAPSED_S=$(( 10#$ELAPSED / 1000 ))
    ELAPSED_FMT=$(printf '%02d:%02d:%02d' $(( ELAPSED_S/3600 )) $(( (ELAPSED_S%3600)/60 )) $(( ELAPSED_S%60 )))
else
    # Fallback: track via temp file
    SESS_ID=$(jget "$INPUT" '.session_id // empty')
    SESS_ID=${SESS_ID//[^a-zA-Z0-9_-]/}   # it becomes part of a file name
    SESS_FILE="$CACHE_DIR/claude-statusline-start-${SESS_ID:-default}"
    if [[ ! -f "$SESS_FILE" ]]; then
        date +%s > "$SESS_FILE"
    fi
    NOW_TS=$(date +%s)
    START_TS=$(num "$(cat "$SESS_FILE")" "$NOW_TS")
    DIFF=$(( NOW_TS - START_TS ))
    ELAPSED_FMT=$(printf '%02d:%02d:%02d' $(( DIFF/3600 )) $(( (DIFF%3600)/60 )) $(( DIFF%60 )))
fi

# ── Format helpers ────────────────────────────────────────────────────────────
fmt_tokens() {
    local n=$1
    if (( n >= 1000000 )); then
        awk -v n="$n" 'BEGIN{printf "%.1fM", int(n/100000)/10}'
    elif (( n >= 1000 )); then
        awk -v n="$n" 'BEGIN{printf "%.1fk", int(n/100)/10}'
    else
        printf '%d' "$n"
    fi
}

fmt_cost() {
    # Format cost with 2 decimal places, prefixed $
    printf '$%.2f' "$1"
}

build_bar() {
    local pct=$1
    local width=${2:-10}
    (( pct < 0 )) && pct=0
    (( pct > 100 )) && pct=100
    local filled=$(( pct * width / 100 ))
    local empty=$(( width - filled ))

    local bar_color
    if (( pct >= 90 )); then bar_color="$RED"
    elif (( pct >= 70 )); then bar_color="$YEL"
    elif (( pct >= 50 )); then bar_color="$ORANGE"
    else bar_color="$CYAN"
    fi

    local bar=""
    local i
    for (( i=0; i<filled; i++ )); do bar+=$'\xe2\x96\x88'; done  # █
    for (( i=0; i<empty; i++ )); do  bar+=$'\xe2\x96\x91'; done  # ░

    printf '%s%s%s' "$bar_color" "$bar" "$RESET"
}

pct_color() {
    local pct=$1
    if (( pct >= 90 )); then printf '%s' "$RED"
    elif (( pct >= 70 )); then printf '%s' "$YEL"
    elif (( pct >= 50 )); then printf '%s' "$ORANGE"
    else printf '%s' "$CYAN"
    fi
}

# Context pct
if (( CTX_SIZE > 0 )); then
    CTX_PCT=$(( CURRENT_TOK * 100 / CTX_SIZE ))
else
    CTX_PCT=0
fi

USED_FMT=$(fmt_tokens "$CURRENT_TOK")
TOTAL_FMT=$(fmt_tokens "$CTX_SIZE")
IN_FMT=$(fmt_tokens "$INPUT_TOK")
OUT_FMT=$(fmt_tokens "$OUT_TOK")
CACHE_FMT=$(fmt_tokens "$CACHE_TOTAL")

# ── OAuth usage API (block/week limits) ──────────────────────────────────────
CACHE_FILE="$CACHE_DIR/claude-statusline-usage-cache.json"
CACHE_MAX_AGE=60  # seconds

USAGE_DATA=""
NEEDS_REFRESH=true

if [[ -f "$CACHE_FILE" ]]; then
    CACHE_AGE=$(( $(date +%s) - $(date -r "$CACHE_FILE" +%s 2>/dev/null || echo 0) ))
    if (( CACHE_AGE < CACHE_MAX_AGE )); then
        NEEDS_REFRESH=false
        USAGE_DATA=$(cat "$CACHE_FILE")
    fi
fi

if [[ "$NEEDS_REFRESH" == "true" ]]; then
    # Linux and Windows keep the OAuth credentials in a file; macOS keeps them in the
    # Keychain item "Claude Code-credentials" and there is no file (SIMP-L3-015).
    CREDS_PATH="$HOME/.claude/.credentials.json"
    CREDS_JSON=""
    if [[ -f "$CREDS_PATH" ]]; then
        CREDS_JSON=$(cat "$CREDS_PATH" 2>/dev/null || true)
    elif command -v security &>/dev/null; then
        CREDS_JSON=$(security find-generic-password -s "Claude Code-credentials" -w 2>/dev/null || true)
    fi
    if [[ -n "$CREDS_JSON" ]] && command -v curl &>/dev/null; then
        TOKEN=""
        # The credentials go in on stdin, never as an argument (see the header note below).
        if command -v jq &>/dev/null; then
            TOKEN=$(printf '%s' "$CREDS_JSON" | jq -r '.claudeAiOauth.accessToken // empty' 2>/dev/null || true)
        else
            TOKEN=$(printf '%s' "$CREDS_JSON" | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
print(d.get('claudeAiOauth',{}).get('accessToken',''), end='')
" 2>/dev/null || true)
        fi

        if [[ -n "$TOKEN" ]]; then
            # The Authorization header goes in on stdin (-H @-), never as an argument:
            # arguments show in the process list, printf is a builtin and does not.
            RESP=$(printf 'Authorization: Bearer %s\n' "$TOKEN" | curl -s --max-time 5 \
                -H @- \
                -H "Accept: application/json" \
                -H "anthropic-beta: oauth-2025-04-20" \
                -H "User-Agent: claude-code/2.1.34" \
                "https://api.anthropic.com/api/oauth/usage" 2>/dev/null || true)
            if [[ -n "$RESP" ]]; then
                USAGE_DATA="$RESP"
                printf '%s' "$RESP" > "$CACHE_FILE"
            fi
        fi
    fi
    # Fallback to stale cache
    if [[ -z "$USAGE_DATA" ]] && [[ -f "$CACHE_FILE" ]]; then
        USAGE_DATA=$(cat "$CACHE_FILE")
    fi
fi

# Parse usage data
FIVE_HOUR_PCT=0; FIVE_HOUR_RESET=""
SEVEN_DAY_PCT=0; SEVEN_DAY_RESET=""
BLOCK_COST="0"; TODAY_COST="0"

if [[ -n "$USAGE_DATA" ]]; then
    if command -v jq &>/dev/null; then
        FIVE_HOUR_PCT=$(printf '%s' "$USAGE_DATA" | jq -r '.five_hour.utilization // 0' | xargs printf '%.0f')
        RAW_5H=$(printf '%s' "$USAGE_DATA" | jq -r '.five_hour.resets_at // empty')
        SEVEN_DAY_PCT=$(printf '%s' "$USAGE_DATA" | jq -r '.seven_day.utilization // 0' | xargs printf '%.0f')
        RAW_7D=$(printf '%s' "$USAGE_DATA" | jq -r '.seven_day.resets_at // empty')
        BLOCK_COST=$(printf '%s' "$USAGE_DATA" | jq -r '.cost.current_block_usd // 0')
        TODAY_COST=$(printf '%s' "$USAGE_DATA" | jq -r '.cost.today_usd // 0')
    else
        FIVE_HOUR_PCT=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(round(float(d.get('five_hour',{}).get('utilization',0))),end='')
" "$USAGE_DATA" 2>/dev/null || echo 0)
        RAW_5H=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('five_hour',{}).get('resets_at',''),end='')
" "$USAGE_DATA" 2>/dev/null || true)
        SEVEN_DAY_PCT=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(round(float(d.get('seven_day',{}).get('utilization',0))),end='')
" "$USAGE_DATA" 2>/dev/null || echo 0)
        RAW_7D=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('seven_day',{}).get('resets_at',''),end='')
" "$USAGE_DATA" 2>/dev/null || true)
        BLOCK_COST=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('cost',{}).get('current_block_usd',0),end='')
" "$USAGE_DATA" 2>/dev/null || echo 0)
        TODAY_COST=$("$PY" -c "
import json,sys
d=json.loads(sys.argv[1])
print(d.get('cost',{}).get('today_usd',0),end='')
" "$USAGE_DATA" 2>/dev/null || echo 0)
    fi

    # Format reset times: block as H:MM; week as "Nd Nh" when 24h or more away, else H:MM
    fmt_reset_hours() {
        local iso="$1"
        [[ -z "$iso" ]] && printf '?' && return
        local future_ts
        future_ts=$(date -d "$iso" +%s 2>/dev/null || "$PY" -c "
from datetime import datetime,timezone
import sys
try:
    from dateutil.parser import parse
    dt=parse(sys.argv[1])
    print(int(dt.timestamp()),end='')
except:
    import re
    s=sys.argv[1]
    dt=datetime.fromisoformat(s.replace('Z','+00:00'))
    print(int(dt.timestamp()),end='')
" "$iso" 2>/dev/null || echo 0)
        future_ts=$(num "$future_ts")
        local now_ts
        now_ts=$(date +%s)
        local diff_s=$(( future_ts - now_ts ))
        (( diff_s < 0 )) && diff_s=0
        if [[ "${2:-}" == "week" ]] && (( diff_s >= 86400 )); then
            printf '%dd %dh' $(( diff_s / 86400 )) $(( diff_s % 86400 / 3600 ))
        else
            printf '%d:%02d' $(( diff_s / 3600 )) $(( diff_s % 3600 / 60 ))
        fi
    }

    FIVE_HOUR_RESET=$(fmt_reset_hours "$RAW_5H")
    SEVEN_DAY_RESET=$(fmt_reset_hours "$RAW_7D" week)
fi

# Clamp pcts (the values come from the usage cache or the network — see num)
FIVE_HOUR_PCT=$(num "$FIVE_HOUR_PCT")
SEVEN_DAY_PCT=$(num "$SEVEN_DAY_PCT")
(( FIVE_HOUR_PCT > 100 )) && FIVE_HOUR_PCT=100
(( SEVEN_DAY_PCT > 100 )) && SEVEN_DAY_PCT=100

# ── Ticket summary (database/tickets.db in workspace) ────────────────────────
TICKET_DB="${ACTIVE_PROJECT_PATH}/database/tickets.db"
TICKETS_CACHE="$CACHE_DIR/claude-tickets-cache-${ACTIVE_PROJECT_NAME//[^a-zA-Z0-9_-]/}.txt"
TICKETS_CACHE_AGE=30

TICKET_DATA=""
TICKET_NEEDS_REFRESH=true

if [[ -f "$TICKETS_CACHE" ]]; then
    TC_AGE=$(( $(date +%s) - $(date -r "$TICKETS_CACHE" +%s 2>/dev/null || echo 0) ))
    if (( TC_AGE < TICKETS_CACHE_AGE )); then
        TICKET_NEEDS_REFRESH=false
        TICKET_DATA=$(cat "$TICKETS_CACHE")
    fi
fi

if [[ "$TICKET_NEEDS_REFRESH" == "true" ]]; then
    if [[ -f "$TICKET_DB" ]]; then
        # Considerations (SIMP-D2-157) wait on placeholder content: they are counted on their own,
        # not under "active".
        QUERY="SELECT 'active', priority, COUNT(*) FROM tickets WHERE status NOT IN ('done','wont_fix','merged') AND ticket_type != 'consideration' GROUP BY priority UNION ALL SELECT 'consider', 'open', COUNT(*) FROM tickets WHERE ticket_type = 'consideration' AND status NOT IN ('done','wont_fix','merged') UNION ALL SELECT 'done', ticket_type, COUNT(*) FROM tickets WHERE status='done' GROUP BY ticket_type UNION ALL SELECT 'awaiting', ticket_type, COUNT(*) FROM tickets WHERE status='pending_user_verification' GROUP BY ticket_type;"
        if command -v sqlite3 &>/dev/null; then
            TICKET_DATA=$(sqlite3 "$TICKET_DB" "$QUERY" 2>/dev/null || true)
        else
            TICKET_DATA=$("$PY" -c "
import sqlite3, sys
try:
    conn = sqlite3.connect(sys.argv[1])
    for row in conn.execute(sys.argv[2]):
        print(f'{row[0]}|{row[1]}|{row[2]}')
    conn.close()
except: pass
" "$TICKET_DB" "$QUERY" 2>/dev/null || true)
        fi
        printf '%s' "$TICKET_DATA" > "$TICKETS_CACHE"
    else
        # No DB — write empty cache to avoid re-checking every render
        printf '' > "$TICKETS_CACHE"
    fi
fi

# Windows sqlite3.exe emits CRLF row terminators — strip CRs or the counts break arithmetic
TICKET_DATA=${TICKET_DATA//$'\r'/}

# Parse counts by priority
T_CRIT=0; T_HIGH=0; T_MED=0; T_LOW=0; T_DONE=0; T_AWAIT=0; T_CONS=0
# Per-type counts, in display order: feature bug improvement task documentation consideration other
D_FEAT=0; D_BUG=0; D_IMPR=0; D_TASK=0; D_DOCS=0; D_CONS=0; D_OTHER=0
A_FEAT=0; A_BUG=0; A_IMPR=0; A_TASK=0; A_DOCS=0; A_CONS=0; A_OTHER=0
while IFS='|' read -r tag col2 col3; do
    [[ -z "$tag" ]] && continue
    [[ "$col3" =~ ^[0-9]+$ ]] || continue   # counts only — never evaluate cache text
    if [[ "$tag" == "active" ]]; then
        case "$col2" in
            critical) T_CRIT=$col3 ;;
            high)     T_HIGH=$col3 ;;
            medium)   T_MED=$col3 ;;
            low)      T_LOW=$col3 ;;
        esac
    elif [[ "$tag" == "consider" ]]; then
        T_CONS=$col3
    elif [[ "$tag" == "done" ]]; then
        T_DONE=$(( T_DONE + col3 ))
        case "$col2" in
            feature)       D_FEAT=$col3 ;;
            bug)           D_BUG=$col3 ;;
            improvement)   D_IMPR=$col3 ;;
            task)          D_TASK=$col3 ;;
            documentation) D_DOCS=$col3 ;;
            consideration) D_CONS=$col3 ;;
            *)             D_OTHER=$(( D_OTHER + col3 )) ;;
        esac
    elif [[ "$tag" == "awaiting" ]]; then
        T_AWAIT=$(( T_AWAIT + col3 ))
        case "$col2" in
            feature)       A_FEAT=$col3 ;;
            bug)           A_BUG=$col3 ;;
            improvement)   A_IMPR=$col3 ;;
            task)          A_TASK=$col3 ;;
            documentation) A_DOCS=$col3 ;;
            consideration) A_CONS=$col3 ;;
            *)             A_OTHER=$(( A_OTHER + col3 )) ;;
        esac
    fi
done <<< "$TICKET_DATA"

T_TOTAL=$(( T_CRIT + T_HIGH + T_MED + T_LOW ))

# "feat 113 · bug 164 · impr 113 · task 63 · docs 33" — the DONE and AWAITING rows share
# column widths (the wider of the two counts), so every type lines up; zeros are kept for
# the same reason. "cons" (considerations) and "other" appear only when either row has one.
D_COUNTS=("$D_FEAT" "$D_BUG" "$D_IMPR" "$D_TASK" "$D_DOCS" "$D_CONS" "$D_OTHER")
A_COUNTS=("$A_FEAT" "$A_BUG" "$A_IMPR" "$A_TASK" "$A_DOCS" "$A_CONS" "$A_OTHER")
T_SUM_W=${#T_DONE}; (( ${#T_AWAIT} > T_SUM_W )) && T_SUM_W=${#T_AWAIT}
type_breakdown() {
    # Usage: type_breakdown D|A
    local labels=(feat bug impr task docs cons other) out="" i n w
    for (( i=0; i<7; i++ )); do
        (( i == 5 && D_CONS == 0 && A_CONS == 0 )) && continue
        (( i == 6 && D_OTHER == 0 && A_OTHER == 0 )) && continue
        w=${#D_COUNTS[$i]}; (( ${#A_COUNTS[$i]} > w )) && w=${#A_COUNTS[$i]}
        if [[ "$1" == "D" ]]; then n=${D_COUNTS[$i]}; else n=${A_COUNTS[$i]}; fi
        [[ -n "$out" ]] && out+=" ${DIM}·${RESET} "
        out+="${DIM}${labels[$i]}${RESET} ${WHT}$(printf '%*d' "$w" "$n")${RESET}"
    done
    printf '%s' "$out"
}

# ── Build bars ────────────────────────────────────────────────────────────────
CTX_BAR=$(build_bar "$CTX_PCT" 12)
BLOCK_BAR=$(build_bar "$FIVE_HOUR_PCT" 10)
WEEK_BAR=$(build_bar "$SEVEN_DAY_PCT" 10)

CTX_PCT_COL=$(pct_color "$CTX_PCT")
BLOCK_PCT_COL=$(pct_color "$FIVE_HOUR_PCT")
WEEK_PCT_COL=$(pct_color "$SEVEN_DAY_PCT")

# ── Format costs ──────────────────────────────────────────────────────────────
SESSION_COST_FMT=$(fmt_cost "$SESSION_COST")
BLOCK_COST_FMT=$(fmt_cost "$BLOCK_COST")
TODAY_COST_FMT=$(fmt_cost "$TODAY_COST")

# ── Assemble output ───────────────────────────────────────────────────────────
# Column widths for alignment
L1_PAD=40  # left column width for line 1

pad_right() {
    local s="$1" w="$2"
    printf '%-*s' "$w" "$s"
}

# Line 1
L1_EFFORT=""
[[ -n "$EFFORT" ]] && L1_EFFORT=" ${DIM}(${RESET}${EFFORT_COL}${EFFORT}${RESET}${DIM})${RESET}"
L1_LEFT="${LABEL}MODEL${RESET}  ${WHT}${MODEL}${RESET}${L1_EFFORT}   ${LABEL}VERSION${RESET} ${WHT}${VERSION}${RESET}"
L1_RIGHT="${LABEL}CONTEXT${RESET} ${WHT}${USED_FMT} / ${TOTAL_FMT}${RESET} ${DIM}(${RESET}${CTX_PCT_COL}${CTX_PCT}%${RESET}${DIM})${RESET} ${CTX_BAR}"

# Line 2
# The active project and the step that chose it (SIMP-D1-177); this tab's waiting switch
# (SIMP-D2-211) shows where its next /clear goes. A setting changed in another tab or a
# terminal moves new sessions only, so it is not shown.
if [[ -n "$ACTIVE_SOURCE" ]]; then
    L2_LEFT="${LABEL}PROJECT${RESET} ${VAL}${ACTIVE_PROJECT_NAME}${RESET} ${DIM}(${ACTIVE_SOURCE})${RESET}"
else
    L2_LEFT="${LABEL}PROJECT${RESET} ${DIM}none (brain)${RESET}"
fi
if [[ -n "$_MOVES_TO" ]]; then
    L2_LEFT+=" ${ORANGE}· moves to ${_MOVES_TO} at /clear${RESET}"
fi
L2_RIGHT="${LABEL}ELAPSED${RESET} ${WHT}${ELAPSED_FMT}${RESET}"

# Line 3
BRANCH_STR=""
if [[ -n "$BRANCH" ]]; then
    BRANCH_STR="${WHT}${BRANCH}${RESET}"
    [[ -n "$DIRTY" ]] && BRANCH_STR+=" ${DIM}(${ORANGE}${DIRTY}${RESET}${DIM})${RESET}"
else
    BRANCH_STR="${DIM}no git${RESET}"
fi
L3_LINE="${LABEL}BRANCH${RESET} ${BRANCH_STR}   ${LABEL}PATH${RESET} ${DIM}${CWD}${RESET}"

# Separator
SEP_LINE="${SEP}$(printf '─%.0s' {1..70})${RESET}"

# Line 5: IN / OUT / CACHE / SESSION
L5_LEFT="${LABEL}IN${RESET}  ${WHT}${IN_FMT}${RESET}   ${LABEL}OUT${RESET}  ${WHT}${OUT_FMT}${RESET} ${DIM}•${RESET}"
L5_RIGHT="${LABEL}CACHE${RESET}  ${WHT}${CACHE_FMT}${RESET}   ${LABEL}SESSION${RESET} ${GCOST}${SESSION_COST_FMT}${RESET}"

# Line 6: BLOCK bar / RESETS / BLOCK cost
L6_LEFT="${LABEL}BLOCK${RESET} ${BLOCK_BAR} ${BLOCK_PCT_COL}${FIVE_HOUR_PCT}%${RESET}"
L6_RIGHT="${LABEL}RESETS${RESET}  ${WHT}${FIVE_HOUR_RESET}${RESET}   ${LABEL}BLOCK${RESET}  ${GCOST}${BLOCK_COST_FMT}${RESET}"

# Line 7: WEEK bar / RESETS / TODAY cost
L7_LEFT="${LABEL}WEEK${RESET}  ${WEEK_BAR} ${WEEK_PCT_COL}${SEVEN_DAY_PCT}%${RESET}"
L7_RIGHT="${LABEL}RESETS${RESET}  ${WHT}${SEVEN_DAY_RESET}${RESET}   ${LABEL}TODAY${RESET}  ${GCOST}${TODAY_COST_FMT}${RESET}"

# Two-column layout using printf
two_col() {
    # Strips ANSI for length calculation, pads left col
    local left="$1" right="$2" col_w="${3:-45}"
    # Calculate visible length of left string
    local vis
    vis=$(printf '%s' "$left" | sed 's/\x1b\[[0-9;]*m//g' | wc -c | tr -d ' ')
    local pad=$(( col_w - vis ))
    (( pad < 2 )) && pad=2
    printf '%s%*s%s' "$left" "$pad" '' "$right"
}

printf '%s\n' "$(two_col "$L1_LEFT" "$L1_RIGHT" 46)"
printf '%s\n' "$(two_col "$L2_LEFT" "$L2_RIGHT" 46)"
printf '%s\n' "$L3_LINE"
printf '%s\n' "$SEP_LINE"
printf '%s\n' "$(two_col "$L5_LEFT" "$L5_RIGHT" 42)"
printf '%s\n' "$(two_col "$L6_LEFT" "$L6_RIGHT" 42)"
printf '%s'   "$(two_col "$L7_LEFT" "$L7_RIGHT" 42)"

# Line 8: Tickets (only if DB exists in this workspace)
if [[ -f "$TICKET_DB" ]]; then
    L8_LINE="${LABEL}TICKETS${RESET}  ${DIM}${ACTIVE_PROJECT_NAME}${RESET}  ${WHT}${T_TOTAL} active${RESET}   ${RED}C:${T_CRIT}${RESET}  ${ORANGE}H:${T_HIGH}${RESET}  ${YEL}M:${T_MED}${RESET}  ${WHT}L:${T_LOW}${RESET}"
    # Open considerations, shown only when there are some (SIMP-D2-157)
    if (( T_CONS > 0 )); then
        T_CONS_WORD=considerations; (( T_CONS == 1 )) && T_CONS_WORD=consideration
        L8_LINE+="   ${DIM}·${RESET}  ${CYAN}${T_CONS} ${T_CONS_WORD}${RESET}"
    fi
    printf '\n%s' "$L8_LINE"
    # Done and awaiting counts by ticket type, one line each (SIMP-D2-141)
    if (( T_DONE > 0 )); then
        # ✓ is one cell wide and ⏳ two, hence the extra space after ✓
        printf '\n%s' "${VAL}✓${RESET}  ${LABEL}DONE        ${RESET}  ${WHT}$(printf '%*d' "$T_SUM_W" "$T_DONE")${RESET}   $(type_breakdown D)"
    fi
    # Shipped work parks at pending_user_verification until the user's checklist marks (SIMP-D2-128)
    if (( T_AWAIT > 0 )); then
        printf '\n%s' "${YEL}⏳${RESET} ${LABEL}AWAITING YOU${RESET}  ${WHT}$(printf '%*d' "$T_SUM_W" "$T_AWAIT")${RESET}   $(type_breakdown A)"
    fi
fi