#!/usr/bin/env bash
# Antigravity CLI (agy) StatusLine - bash port of scripts/statusline.sh
# Layout:
#   Line 1: MODEL <name> (<effort>)  VERSION <ver>          CONTEXT <used> / <total> (<pct>%) [bar]
#   Line 2: PROJECT <active project> (<setting|branch>) [mode/state/sbx]   ELAPSED <hh:mm:ss>
#           (PROJECT none (brain) when no project is active)
#   Line 3: BRANCH <branch> (<dirty>)  PATH <cwd>  [subagents/tasks/artifacts]
#   Line 4: ──────────────────────────────────────────────────────────────────────
#   Line 5: IN <in>  OUT <out> •        CACHE <cache>   SESSION $<cost>
#   Line 6+: Quota buckets from .quota (e.g. GEMINI WEEK [bar] <pct>%   RESETS <reset>)
#   Line N+: TICKETS / DONE / AWAITING YOU (when workspace has database/tickets.db)

set -euo pipefail

# ── Portability: interpreter + state dir (macOS/Linux and Windows Git Bash) ───
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
        PY=py
        if [[ -n "${LOCALAPPDATA:-}" ]] && command -v cygpath &>/dev/null; then
            STATE_DIR="$(cygpath -u "$LOCALAPPDATA")/Temp"
        else
            STATE_DIR="${TEMP:-/tmp}"
        fi
        ;;
    *)  PY=python3; STATE_DIR="${AGY_STATUSLINE_STATE_DIR:-/tmp}" ;;
esac

# ── Cache dir + numeric guard ────────────────────────────────────────────────
# Caches are read back and fed to arithmetic, so keep them user-private on POSIX.
if [[ "$STATE_DIR" == /tmp ]]; then
    CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/agy-statusline"
    mkdir -p "$CACHE_DIR" 2>/dev/null || true
    chmod 700 "$CACHE_DIR" 2>/dev/null || true
    [[ -d "$CACHE_DIR" && -w "$CACHE_DIR" ]] || CACHE_DIR="$STATE_DIR"
else
    CACHE_DIR="${XDG_CACHE_HOME:-$STATE_DIR}"
    mkdir -p "$CACHE_DIR" 2>/dev/null || true
fi

# num <value> [default] — plain non-negative integer, else default (safe for (( ))).
num() {
    if [[ "${1:-}" =~ ^[0-9]+$ ]]; then printf '%d' "$((10#$1))"; else printf '%s' "${2:-0}"; fi
}

# ── Read stdin ───────────────────────────────────────────────────────────────
INPUT=$(cat)
printf '%s\n' "$INPUT" > "$STATE_DIR/agy_session_state.json" 2>/dev/null || true
[[ -z "$INPUT" ]] && printf "Antigravity" && exit 0

# ── JSON helpers (jq or python3 fallback) ────────────────────────────────────
jget() {
    # Usage: jget <json> <key_path>  e.g. jget "$JSON" '.model.display_name'
    if command -v jq &>/dev/null; then
        printf '%s' "$1" | jq -r "$2 // empty" 2>/dev/null || true
    else
        "$PY" -c "
import sys, json
data = json.loads(sys.argv[1])
path = sys.argv[2].split(' // ')[0].strip()
keys = [k for k in path.lstrip('.').split('.') if k]
val = data
for k in keys:
    if isinstance(val, dict): val = val.get(k)
    else: val = None
if isinstance(val, bool):
    print('true' if val else 'false', end='')
elif val is not None:
    print(val, end='')
" "$1" "$2" 2>/dev/null || true
    fi
}

jget_bool() {
    if command -v jq &>/dev/null; then
        printf '%s' "$1" | jq -r "if ($2) == true then \"true\" else \"false\" end" 2>/dev/null || printf 'false'
    else
        local v
        v=$(jget "$1" "$2")
        [[ "$v" == "true" ]] && printf 'true' || printf 'false'
    fi
}

jget_int() {
    local v
    v=$(jget "$1" "$2")
    if [[ "$v" =~ ^-?[0-9]+(\.[0-9]+)?$ ]]; then
        printf '%.0f' "$v" 2>/dev/null || printf '0'
    else
        printf '0'
    fi
}

# ── ANSI colors (magenta/pink labels, green values, cyan bars) ───────────────
E=$'\033'
RESET="${E}[0m"
DIM="${E}[2m"

LABEL="${E}[38;2;255;100;200m"
VAL="${E}[38;2;0;230;100m"
WHT="${E}[38;2;220;220;220m"
CYAN="${E}[38;2;0;200;200m"
GCOST="${E}[38;2;0;230;100m"
ORANGE="${E}[38;2;255;176;85m"
RED="${E}[38;2;255;85;85m"
YEL="${E}[38;2;230;200;0m"
SEP="${DIM}${E}[35m"

# ── Parse main JSON ──────────────────────────────────────────────────────────
MODEL=$(jget "$INPUT" '.model.display_name')
[[ -z "$MODEL" ]] && MODEL=$(jget "$INPUT" '.model.id')
[[ -z "$MODEL" ]] && MODEL="Antigravity"

EFFORT=$(jget "$INPUT" '.model.effort')
case "$EFFORT" in
    xhigh|max) EFFORT_COL="${ORANGE}" ;;
    high)      EFFORT_COL="${VAL}" ;;
    *)         EFFORT_COL="${WHT}" ;;
esac
# Avoid duplicating "(Medium)" if display_name already ends with "(...)"
if [[ -n "$EFFORT" && "$MODEL" == *"("*")" ]]; then
    EFFORT=""
fi

VERSION=$(jget "$INPUT" '.version')

CWD=$(jget "$INPUT" '.workspace.current_dir')
[[ -z "$CWD" ]] && CWD=$(jget "$INPUT" '.cwd')
[[ -z "$CWD" ]] && CWD=$(pwd)
TILDE='~'
CWD="${CWD/#$HOME/$TILDE}"

PROJECT=$(basename "${CWD/#\~/$HOME}" 2>/dev/null || printf '%s' "$CWD")

# Active project resolution: config.json active_project -> git branch in projects.yaml -> brain fallback
ACTIVE_PROJECT_NAME=""
ACTIVE_PROJECT_PATH=""
ACTIVE_SOURCE=""
PROJECTS_YAML="${CWD/#\~/$HOME}/projects.yaml"
CONFIG_JSON="${CWD/#\~/$HOME}/database/config.json"
_SLUG_RE='^[A-Za-z0-9][A-Za-z0-9_.-]*$'

lookup_project() {
    local want="$1" line _name="" _path=""
    _LOOKUP_PATH=""
    [[ -n "$want" && -f "$PROJECTS_YAML" ]] || return 1
    while IFS= read -r line; do
        line=${line%$'\r'}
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

_SETTING=""
if [[ -f "$CONFIG_JSON" ]]; then
    _config_text=$(cat "$CONFIG_JSON" 2>/dev/null || true)
    _setting_re='"active_project"[[:space:]]*:[[:space:]]*"([A-Za-z0-9][A-Za-z0-9_.-]*)"'
    if [[ "$_config_text" =~ $_setting_re ]]; then
        _SETTING="${BASH_REMATCH[1]}"
    fi
fi
if [[ -n "$_SETTING" ]] && lookup_project "$_SETTING"; then
    ACTIVE_PROJECT_NAME="$_SETTING"
    ACTIVE_PROJECT_PATH="$_LOOKUP_PATH"
    ACTIVE_SOURCE=setting
fi

# Git info for current workspace
BRANCH=""
DIRTY=""
_CURRENT_BRANCH=""
if command -v git &>/dev/null; then
    _CURRENT_BRANCH=$(git -C "${CWD/#\~/$HOME}" rev-parse --abbrev-ref HEAD 2>/dev/null || true)
    if [[ -n "$_CURRENT_BRANCH" ]]; then
        BRANCH="$_CURRENT_BRANCH"
        DIRTY_COUNT=$(git -C "${CWD/#\~/$HOME}" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
        [[ "$DIRTY_COUNT" -gt 0 ]] && DIRTY="?${DIRTY_COUNT}" || DIRTY=""
    fi
fi

if [[ -z "$ACTIVE_PROJECT_NAME" ]] && [[ -f "$PROJECTS_YAML" ]] && [[ -n "$_CURRENT_BRANCH" ]]; then
    _current_name=""
    _current_path=""
    while IFS= read -r line; do
        line=${line%$'\r'}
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

ACTIVE_PROJECT_PATH="${ACTIVE_PROJECT_PATH:-${CWD/#\~/$HOME}}"
ACTIVE_PROJECT_NAME="${ACTIVE_PROJECT_NAME:-$PROJECT}"

# ── Antigravity state flags ──────────────────────────────────────────────────
AGENT_STATE=$(jget "$INPUT" '.agent_state')
CYCLE_MODE=$(jget "$INPUT" '.cycle_mode')
SANDBOX_ON=$(jget_bool "$INPUT" '.sandbox.enabled')
TASK_COUNT=$(num "$(jget_int "$INPUT" '.task_count')")
ARTIFACT_COUNT=$(num "$(jget_int "$INPUT" '.artifact_count')")
PENDING_INPUT=$(num "$(jget_int "$INPUT" '.pending_input_count')")

RUNNING_SUBAGENTS=0
if command -v jq &>/dev/null; then
    RUNNING_SUBAGENTS=$(num "$(printf '%s' "$INPUT" | jq '[.subagents[]? | select(.status == "running")] | length' 2>/dev/null || echo 0)")
else
    RUNNING_SUBAGENTS=$(num "$("$PY" -c "
import json, sys
d = json.loads(sys.argv[1])
subs = d.get('subagents') or []
print(sum(1 for s in subs if isinstance(s, dict) and s.get('status') == 'running'), end='')
" "$INPUT" 2>/dev/null || echo 0)")
fi

# ── Context window & token usage ─────────────────────────────────────────────
CTX_SIZE=$(num "$(jget_int "$INPUT" '.context_window.context_window_size')")
INPUT_TOK=$(num "$(jget_int "$INPUT" '.context_window.current_usage.input_tokens')")
CACHE_CREATE=$(num "$(jget_int "$INPUT" '.context_window.current_usage.cache_creation_input_tokens')")
CACHE_READ=$(num "$(jget_int "$INPUT" '.context_window.current_usage.cache_read_input_tokens')")
OUT_TOK=$(num "$(jget_int "$INPUT" '.context_window.current_usage.output_tokens')")
TOTAL_IN_TOK=$(num "$(jget_int "$INPUT" '.context_window.total_input_tokens')")
TOTAL_OUT_TOK=$(num "$(jget_int "$INPUT" '.context_window.total_output_tokens')")

CURRENT_TOK=$(( INPUT_TOK + CACHE_CREATE + CACHE_READ ))
CACHE_TOTAL=$(( CACHE_CREATE + CACHE_READ ))

# If current_usage is null/zero before first turn or mid-turn, fall back to session totals for IN/OUT display
if (( INPUT_TOK == 0 && OUT_TOK == 0 && TOTAL_IN_TOK > 0 )); then
    IN_DISP=$TOTAL_IN_TOK
    OUT_DISP=$TOTAL_OUT_TOK
else
    IN_DISP=$INPUT_TOK
    OUT_DISP=$OUT_TOK
fi

RAW_USED_PCT=$(jget "$INPUT" '.context_window.used_percentage')
if [[ "$RAW_USED_PCT" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
    CTX_PCT=$(num "$(printf '%.0f' "$RAW_USED_PCT" 2>/dev/null || echo 0)")
elif (( CTX_SIZE > 0 )); then
    CTX_PCT=$(( CURRENT_TOK * 100 / CTX_SIZE ))
else
    CTX_PCT=0
fi
(( CTX_PCT > 100 )) && CTX_PCT=100

# If current_usage is empty while used_percentage > 0, derive approximate used tokens for display
if (( CURRENT_TOK == 0 && CTX_PCT > 0 && CTX_SIZE > 0 )); then
    CURRENT_TOK=$(( CTX_SIZE * CTX_PCT / 100 ))
fi

# Cost (total_usd in Antigravity)
SESSION_COST=$(jget "$INPUT" '.cost.total_usd')
[[ -z "$SESSION_COST" ]] && SESSION_COST="0"

# Elapsed — track via cache file keyed by conversation_id / session_id
SESS_ID=$(jget "$INPUT" '.conversation_id')
[[ -z "$SESS_ID" ]] && SESS_ID=$(jget "$INPUT" '.session_id')
SESS_ID=${SESS_ID//[^a-zA-Z0-9_-]/}
SESS_FILE="$CACHE_DIR/agy-statusline-start-${SESS_ID:-default}"
if [[ ! -f "$SESS_FILE" ]]; then
    date +%s > "$SESS_FILE" 2>/dev/null || true
fi
NOW_TS=$(date +%s)
START_TS=$(num "$(cat "$SESS_FILE" 2>/dev/null || true)" "$NOW_TS")
DIFF=$(( NOW_TS - START_TS ))
(( DIFF < 0 )) && DIFF=0
ELAPSED_FMT=$(printf '%02d:%02d:%02d' $(( DIFF/3600 )) $(( (DIFF%3600)/60 )) $(( DIFF%60 )))

# ── Format helpers ───────────────────────────────────────────────────────────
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
    printf '$%.2f' "$1" 2>/dev/null || printf '$0.00'
}

fmt_duration() {
    local s
    s=$(num "$1")
    if (( s >= 86400 )); then
        printf '%dd %dh' $(( s / 86400 )) $(( s % 86400 / 3600 ))
    else
        printf '%d:%02d' $(( s / 3600 )) $(( s % 3600 / 60 ))
    fi
}

fmt_reset_iso() {
    local iso="$1"
    [[ -z "$iso" ]] && printf '?' && return
    local future_ts
    future_ts=$(date -d "$iso" +%s 2>/dev/null || "$PY" -c "
from datetime import datetime
import sys
s = sys.argv[1]
try:
    dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
    print(int(dt.timestamp()), end='')
except Exception:
    print(0, end='')
" "$iso" 2>/dev/null || echo 0)
    future_ts=$(num "$future_ts")
    local diff_s=$(( future_ts - NOW_TS ))
    (( diff_s < 0 )) && diff_s=0
    fmt_duration "$diff_s"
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

    local bar="" i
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

USED_FMT=$(fmt_tokens "$CURRENT_TOK")
if (( CTX_SIZE > 0 )); then
    TOTAL_FMT=$(fmt_tokens "$CTX_SIZE")
else
    TOTAL_FMT="?"
fi
IN_FMT=$(fmt_tokens "$IN_DISP")
OUT_FMT=$(fmt_tokens "$OUT_DISP")
CACHE_FMT=$(fmt_tokens "$CACHE_TOTAL")

CTX_BAR=$(build_bar "$CTX_PCT" 12)
CTX_PCT_COL=$(pct_color "$CTX_PCT")
SESSION_COST_FMT=$(fmt_cost "$SESSION_COST")

# ── Quota buckets from .quota ────────────────────────────────────────────────
# Emits lines: <bucket_id>|<used_pct>|<reset_in_seconds>|<reset_time>
QUOTA_ROWS=""
if command -v jq &>/dev/null; then
    QUOTA_ROWS=$(printf '%s' "$INPUT" | jq -r '
        (.quota // {}) | to_entries[] |
        select((.value.disabled // false) != true) |
        select(.value.remaining_fraction != null) |
        "\(.key)|\(((1 - .value.remaining_fraction) * 100) | round)|\(.value.reset_in_seconds // "")|\(.value.reset_time // "")"
    ' 2>/dev/null || true)
else
    QUOTA_ROWS=$("$PY" -c "
import json, sys
d = json.loads(sys.argv[1])
q = d.get('quota') or {}
if isinstance(q, dict):
    for k, v in q.items():
        if not isinstance(v, dict) or v.get('disabled'):
            continue
        rf = v.get('remaining_fraction')
        if rf is None:
            continue
        used = round((1.0 - float(rf)) * 100)
        ris = v.get('reset_in_seconds')
        rt = v.get('reset_time') or ''
        print(f'{k}|{used}|{ris if ris is not None else \"\"}|{rt}')
" "$INPUT" 2>/dev/null || true)
fi

quota_label() {
    local id="$1" lower pool="" win=""
    lower=$(printf '%s' "$id" | tr '[:upper:]' '[:lower:]')
    case "$lower" in
        *-weekly|*_weekly) win="WEEK";  pool="${lower%[-_]weekly}" ;;
        weekly)            win="WEEK";  pool="" ;;
        *-5h|*_5h)         win="BLOCK"; pool="${lower%[-_]5h}" ;;
        5h)                win="BLOCK"; pool="" ;;
        *-block|*_block)   win="BLOCK"; pool="${lower%[-_]block}" ;;
        block)             win="BLOCK"; pool="" ;;
        *-hourly|*_hourly) win="BLOCK"; pool="${lower%[-_]hourly}" ;;
        hourly)            win="BLOCK"; pool="" ;;
        *weekly*)          win="WEEK";  pool=$(printf '%s' "$lower" | sed 's/[-_]*weekly[-_]*//') ;;
        *5h*|*block*|*hourly*)
                           win="BLOCK"; pool=$(printf '%s' "$lower" | sed -E 's/[-_]*(5h|block|hourly)[-_]*//') ;;
        *)                 printf '%s' "$(printf '%s' "$id" | tr '[:lower:]' '[:upper:]')"; return ;;
    esac
    case "$pool" in
        "") printf '%s' "$win" ;;
        3p) printf '3RD-PARTY %s' "$win" ;;
        *)  printf '%s %s' "$(printf '%s' "$pool" | tr '[:lower:]' '[:upper:]')" "$win" ;;
    esac
}

# ── Ticket summary (database/tickets.db in active project) ───────────────────
TICKET_DB="${ACTIVE_PROJECT_PATH}/database/tickets.db"
TICKETS_CACHE="$CACHE_DIR/agy-tickets-cache-${ACTIVE_PROJECT_NAME//[^a-zA-Z0-9_-]/}.txt"
TICKETS_CACHE_AGE=30

TICKET_DATA=""
TICKET_NEEDS_REFRESH=true

if [[ -f "$TICKETS_CACHE" ]]; then
    TC_AGE=$(( NOW_TS - $(num "$(date -r "$TICKETS_CACHE" +%s 2>/dev/null || true)") ))
    if (( TC_AGE < TICKETS_CACHE_AGE )); then
        TICKET_NEEDS_REFRESH=false
        TICKET_DATA=$(cat "$TICKETS_CACHE" 2>/dev/null || true)
    fi
fi

if [[ "$TICKET_NEEDS_REFRESH" == "true" ]]; then
    if [[ -f "$TICKET_DB" ]]; then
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
except Exception:
    pass
" "$TICKET_DB" "$QUERY" 2>/dev/null || true)
        fi
        printf '%s' "$TICKET_DATA" > "$TICKETS_CACHE" 2>/dev/null || true
    else
        printf '' > "$TICKETS_CACHE" 2>/dev/null || true
    fi
fi

TICKET_DATA=${TICKET_DATA//$'\r'/}

T_CRIT=0; T_HIGH=0; T_MED=0; T_LOW=0; T_DONE=0; T_AWAIT=0; T_CONS=0
D_FEAT=0; D_BUG=0; D_IMPR=0; D_TASK=0; D_DOCS=0; D_CONS=0; D_OTHER=0
A_FEAT=0; A_BUG=0; A_IMPR=0; A_TASK=0; A_DOCS=0; A_CONS=0; A_OTHER=0
while IFS='|' read -r tag col2 col3; do
    [[ -z "$tag" ]] && continue
    [[ "$col3" =~ ^[0-9]+$ ]] || continue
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

D_COUNTS=("$D_FEAT" "$D_BUG" "$D_IMPR" "$D_TASK" "$D_DOCS" "$D_CONS" "$D_OTHER")
A_COUNTS=("$A_FEAT" "$A_BUG" "$A_IMPR" "$A_TASK" "$A_DOCS" "$A_CONS" "$A_OTHER")
T_SUM_W=${#T_DONE}; (( ${#T_AWAIT} > T_SUM_W )) && T_SUM_W=${#T_AWAIT}
type_breakdown() {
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

# ── Assemble output ──────────────────────────────────────────────────────────
two_col() {
    local left="$1" right="$2" col_w="${3:-48}"
    local stripped vis pad
    stripped=$(printf '%s' "$left" | sed "s/${E}\[[0-9;]*m//g")
    vis=$(printf '%s' "$stripped" | wc -m | tr -d ' ')
    pad=$(( col_w - vis ))
    (( pad < 2 )) && pad=2
    printf '%s%*s%s' "$left" "$pad" '' "$right"
}

# Line 1: MODEL / VERSION / CONTEXT
L1_EFFORT=""
[[ -n "$EFFORT" ]] && L1_EFFORT=" ${DIM}(${RESET}${EFFORT_COL}${EFFORT}${RESET}${DIM})${RESET}"
L1_VER=""
[[ -n "$VERSION" ]] && L1_VER="   ${LABEL}VERSION${RESET} ${WHT}${VERSION}${RESET}"
L1_LEFT="${LABEL}MODEL${RESET}  ${WHT}${MODEL}${RESET}${L1_EFFORT}${L1_VER}"
L1_RIGHT="${LABEL}CONTEXT${RESET} ${WHT}${USED_FMT} / ${TOTAL_FMT}${RESET} ${DIM}(${RESET}${CTX_PCT_COL}${CTX_PCT}%${RESET}${DIM})${RESET} ${CTX_BAR}"

# Line 2: PROJECT + Antigravity mode/state/sandbox + ELAPSED
if [[ -n "$ACTIVE_SOURCE" ]]; then
    L2_LEFT="${LABEL}PROJECT${RESET} ${VAL}${ACTIVE_PROJECT_NAME}${RESET} ${DIM}(${ACTIVE_SOURCE})${RESET}"
else
    L2_LEFT="${LABEL}PROJECT${RESET} ${DIM}none (brain)${RESET}"
fi
if [[ -n "$CYCLE_MODE" ]]; then
    case "$CYCLE_MODE" in
        auto) L2_LEFT+=" ${DIM}·${RESET} ${ORANGE}${CYCLE_MODE}${RESET}" ;;
        *)    L2_LEFT+=" ${DIM}·${RESET} ${CYAN}${CYCLE_MODE}${RESET}" ;;
    esac
fi
if [[ "$SANDBOX_ON" == "true" ]]; then
    L2_LEFT+=" ${DIM}·${RESET} ${YEL}SBX${RESET}"
fi
if [[ -n "$AGENT_STATE" && "$AGENT_STATE" != "idle" ]]; then
    case "$AGENT_STATE" in
        error) L2_LEFT+=" ${DIM}·${RESET} ${RED}${AGENT_STATE}${RESET}" ;;
        *)     L2_LEFT+=" ${DIM}·${RESET} ${ORANGE}${AGENT_STATE}${RESET}" ;;
    esac
fi
L2_RIGHT="${LABEL}ELAPSED${RESET} ${WHT}${ELAPSED_FMT}${RESET}"

# Line 3: BRANCH / PATH (+ live subagents/tasks/artifacts/queued when > 0)
BRANCH_STR=""
if [[ -n "$BRANCH" ]]; then
    BRANCH_STR="${WHT}${BRANCH}${RESET}"
    [[ -n "$DIRTY" ]] && BRANCH_STR+=" ${DIM}(${ORANGE}${DIRTY}${RESET}${DIM})${RESET}"
else
    BRANCH_STR="${DIM}no git${RESET}"
fi
L3_LINE="${LABEL}BRANCH${RESET} ${BRANCH_STR}   ${LABEL}PATH${RESET} ${DIM}${CWD}${RESET}"
EXTRA_ITEMS=""
(( RUNNING_SUBAGENTS > 0 )) && EXTRA_ITEMS+=" ${CYAN}${RUNNING_SUBAGENTS} sub${RESET}"
(( TASK_COUNT > 0 ))        && EXTRA_ITEMS+=" ${YEL}${TASK_COUNT} task${RESET}"
(( ARTIFACT_COUNT > 0 ))    && EXTRA_ITEMS+=" ${DIM}${ARTIFACT_COUNT} art${RESET}"
(( PENDING_INPUT > 0 ))     && EXTRA_ITEMS+=" ${ORANGE}${PENDING_INPUT} queued${RESET}"
[[ -n "$EXTRA_ITEMS" ]] && L3_LINE+="  ${DIM}│${RESET}${EXTRA_ITEMS}"

# Separator
SEP_LINE="${SEP}$(printf '─%.0s' {1..70})${RESET}"

# Line 5: IN / OUT / CACHE / SESSION
L5_LEFT="${LABEL}IN${RESET}  ${WHT}${IN_FMT}${RESET}   ${LABEL}OUT${RESET}  ${WHT}${OUT_FMT}${RESET} ${DIM}•${RESET}"
L5_RIGHT="${LABEL}CACHE${RESET}  ${WHT}${CACHE_FMT}${RESET}   ${LABEL}SESSION${RESET} ${GCOST}${SESSION_COST_FMT}${RESET}"

printf '%s\n' "$(two_col "$L1_LEFT" "$L1_RIGHT" 52)"
printf '%s\n' "$(two_col "$L2_LEFT" "$L2_RIGHT" 52)"
printf '%s\n' "$L3_LINE"
printf '%s\n' "$SEP_LINE"
printf '%s'   "$(two_col "$L5_LEFT" "$L5_RIGHT" 44)"

# Line 6+: Quota buckets (align bars across all rows by widest label)
QUOTA_LBL_W=5
while IFS='|' read -r q_id _rest; do
    [[ -z "$q_id" ]] && continue
    q_lbl=$(quota_label "$q_id")
    (( ${#q_lbl} > QUOTA_LBL_W )) && QUOTA_LBL_W=${#q_lbl}
done <<< "$QUOTA_ROWS"

while IFS='|' read -r q_id q_used q_ris q_rt; do
    [[ -z "$q_id" ]] && continue
    q_used=$(num "$q_used")
    (( q_used > 100 )) && q_used=100
    q_bar=$(build_bar "$q_used" 10)
    q_col=$(pct_color "$q_used")
    q_lbl=$(printf "%-${QUOTA_LBL_W}s" "$(quota_label "$q_id")")
    if [[ "$q_ris" =~ ^[0-9]+$ ]]; then
        q_reset=$(fmt_duration "$q_ris")
    elif [[ -n "$q_rt" ]]; then
        q_reset=$(fmt_reset_iso "$q_rt")
    else
        q_reset="?"
    fi
    q_left="${LABEL}${q_lbl}${RESET} ${q_bar} ${q_col}${q_used}%${RESET}"
    q_right="${LABEL}RESETS${RESET}  ${WHT}${q_reset}${RESET}"
    printf '\n%s' "$(two_col "$q_left" "$q_right" 44)"
done <<< "$QUOTA_ROWS"

# Line N+: Tickets (only if DB exists in this workspace)
if [[ -f "$TICKET_DB" ]]; then
    L8_LINE="${LABEL}TICKETS${RESET}  ${DIM}${ACTIVE_PROJECT_NAME}${RESET}  ${WHT}${T_TOTAL} active${RESET}   ${RED}C:${T_CRIT}${RESET}  ${ORANGE}H:${T_HIGH}${RESET}  ${YEL}M:${T_MED}${RESET}  ${WHT}L:${T_LOW}${RESET}"
    if (( T_CONS > 0 )); then
        T_CONS_WORD=considerations; (( T_CONS == 1 )) && T_CONS_WORD=consideration
        L8_LINE+="   ${DIM}·${RESET}  ${CYAN}${T_CONS} ${T_CONS_WORD}${RESET}"
    fi
    printf '\n%s' "$L8_LINE"
    if (( T_DONE > 0 )); then
        printf '\n%s' "${VAL}✓${RESET}  ${LABEL}DONE        ${RESET}  ${WHT}$(printf '%*d' "$T_SUM_W" "$T_DONE")${RESET}   $(type_breakdown D)"
    fi
    if (( T_AWAIT > 0 )); then
        printf '\n%s' "${YEL}⏳${RESET} ${LABEL}AWAITING YOU${RESET}  ${WHT}$(printf '%*d' "$T_SUM_W" "$T_AWAIT")${RESET}   $(type_breakdown A)"
    fi
fi
