#!/usr/bin/env bash
# Antigravity CLI (agy) StatusLine - bash port of scripts/statusline.sh
# Layout:
#   Line 1: MODEL <name> (<effort>)  VERSION <ver>          CONTEXT <used> / <total> (<pct>%) [bar]
#   Line 2: PROJECT <active project> (session) [mode/state/sbx]   ELAPSED <hh:mm:ss>
#           (PROJECT none (brain) when no project is active)
#   Line 3: BRANCH <branch> (<dirty>)  PATH <cwd>  [subagents/tasks/artifacts]
#   Line 4: ──────────────────────────────────────────────────────────────────────
#   Line 5: IN <in>  OUT <out> •        CACHE <cache>   SESSION $<cost>
#   Line 6+: Quota buckets from .quota (e.g. GEMINI WEEK [bar] <pct>%   RESETS <reset>)
#   Line N+: TICKETS / DONE / AWAITING YOU (when workspace has database/tickets.db)

set -euo pipefail
shopt -s extglob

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
printf '%s\n' "$INPUT" > "$CACHE_DIR/agy_session_state.json" 2>/dev/null || true
[[ -z "$INPUT" ]] && printf "Antigravity" && exit 0

# ── Single-pass JSON extraction (one jq or one Python call, no eval) ─────────
PARSED_INPUT=""
if command -v jq &>/dev/null; then
    PARSED_INPUT=$(printf '%s' "$INPUT" | jq -r '
        def clean: if . == null then "" else tostring | gsub("[\r\n]"; " ") end;
        def asint: if type == "number" then (round | tostring)
                   elif type == "string" then ((tonumber? // 0) | round | tostring)
                   else "0" end;
        "F|MODEL_DISPLAY|\(.model?.display_name? | clean)",
        "F|MODEL_ID|\(.model?.id? | clean)",
        "F|EFFORT|\(.model?.effort? | clean)",
        "F|VERSION|\(.version? | clean)",
        "F|WS_CWD|\(.workspace?.current_dir? | clean)",
        "F|TOP_CWD|\(.cwd? | clean)",
        "F|AGENT_STATE|\(.agent_state? | clean)",
        "F|CYCLE_MODE|\(.cycle_mode? | clean)",
        "F|SANDBOX_ON|\(if (.sandbox?.enabled? // false) == true then "true" else "false" end)",
        "F|TASK_COUNT|\(.task_count? | asint)",
        "F|ARTIFACT_COUNT|\(.artifact_count? | asint)",
        "F|PENDING_INPUT|\(.pending_input_count? | asint)",
        "F|RUNNING_SUBAGENTS|\([.subagents[]? | select(.status == "running")] | length)",
        "F|CTX_SIZE|\(.context_window?.context_window_size? | asint)",
        "F|INPUT_TOK|\(.context_window?.current_usage?.input_tokens? | asint)",
        "F|CACHE_CREATE|\(.context_window?.current_usage?.cache_creation_input_tokens? | asint)",
        "F|CACHE_READ|\(.context_window?.current_usage?.cache_read_input_tokens? | asint)",
        "F|OUT_TOK|\(.context_window?.current_usage?.output_tokens? | asint)",
        "F|TOTAL_IN_TOK|\(.context_window?.total_input_tokens? | asint)",
        "F|TOTAL_OUT_TOK|\(.context_window?.total_output_tokens? | asint)",
        "F|RAW_USED_PCT|\(.context_window?.used_percentage? | clean)",
        "F|SESSION_COST|\(.cost?.total_usd? | clean)",
        "F|CONV_ID|\(.conversation_id? | clean)",
        "F|SESS_ID_ALT|\(.session_id? | clean)",
        (((.quota? | objects) // {}) | to_entries[] |
            select((.value | type) == "object") |
            select((.value.disabled // false) != true) |
            select(.value.remaining_fraction != null) |
            "Q|\(.key | clean)|\(((1 - .value.remaining_fraction) * 100) | round)|\(.value.reset_in_seconds // "" | clean)|\(.value.reset_time // "" | clean)")
    ' 2>/dev/null || true)
else
    PARSED_INPUT=$(printf '%s' "$INPUT" | "$PY" -c '
import json, sys

def clean(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v).replace("\r", " ").replace("\n", " ")

def asint(v):
    if isinstance(v, bool) or v is None:
        return "0"
    try:
        return str(int(round(float(v))))
    except Exception:
        return "0"

def get(d, *keys):
    cur = d
    for k in keys:
        if isinstance(cur, dict):
            cur = cur.get(k)
        else:
            return None
    return cur

try:
    d = json.loads(sys.stdin.read())
except Exception:
    sys.exit(0)
if not isinstance(d, dict):
    sys.exit(0)

subs = d.get("subagents") or []
running_subs = sum(1 for s in subs if isinstance(s, dict) and s.get("status") == "running") if isinstance(subs, list) else 0

fields = [
    ("MODEL_DISPLAY", clean(get(d, "model", "display_name"))),
    ("MODEL_ID", clean(get(d, "model", "id"))),
    ("EFFORT", clean(get(d, "model", "effort"))),
    ("VERSION", clean(get(d, "version"))),
    ("WS_CWD", clean(get(d, "workspace", "current_dir"))),
    ("TOP_CWD", clean(get(d, "cwd"))),
    ("AGENT_STATE", clean(get(d, "agent_state"))),
    ("CYCLE_MODE", clean(get(d, "cycle_mode"))),
    ("SANDBOX_ON", "true" if get(d, "sandbox", "enabled") is True else "false"),
    ("TASK_COUNT", asint(get(d, "task_count"))),
    ("ARTIFACT_COUNT", asint(get(d, "artifact_count"))),
    ("PENDING_INPUT", asint(get(d, "pending_input_count"))),
    ("RUNNING_SUBAGENTS", str(running_subs)),
    ("CTX_SIZE", asint(get(d, "context_window", "context_window_size"))),
    ("INPUT_TOK", asint(get(d, "context_window", "current_usage", "input_tokens"))),
    ("CACHE_CREATE", asint(get(d, "context_window", "current_usage", "cache_creation_input_tokens"))),
    ("CACHE_READ", asint(get(d, "context_window", "current_usage", "cache_read_input_tokens"))),
    ("OUT_TOK", asint(get(d, "context_window", "current_usage", "output_tokens"))),
    ("TOTAL_IN_TOK", asint(get(d, "context_window", "total_input_tokens"))),
    ("TOTAL_OUT_TOK", asint(get(d, "context_window", "total_output_tokens"))),
    ("RAW_USED_PCT", clean(get(d, "context_window", "used_percentage"))),
    ("SESSION_COST", clean(get(d, "cost", "total_usd"))),
    ("CONV_ID", clean(get(d, "conversation_id"))),
    ("SESS_ID_ALT", clean(get(d, "session_id"))),
]
for k, v in fields:
    print(f"F|{k}|{v}")

q = d.get("quota") or {}
if isinstance(q, dict):
    for k, v in q.items():
        if not isinstance(v, dict) or v.get("disabled"):
            continue
        rf = v.get("remaining_fraction")
        if rf is None:
            continue
        try:
            used = round((1.0 - float(rf)) * 100)
        except Exception:
            continue
        ris = v.get("reset_in_seconds")
        ris_s = "" if ris is None else clean(ris)
        rt_s = clean(v.get("reset_time"))
        print(f"Q|{clean(k)}|{used}|{ris_s}|{rt_s}")
' 2>/dev/null || true)
fi

PARSED_INPUT=${PARSED_INPUT//$'\r'/}

MODEL_DISPLAY=""; MODEL_ID=""; EFFORT=""; VERSION=""
WS_CWD=""; TOP_CWD=""; AGENT_STATE=""; CYCLE_MODE=""; SANDBOX_ON="false"
TASK_COUNT=0; ARTIFACT_COUNT=0; PENDING_INPUT=0; RUNNING_SUBAGENTS=0
CTX_SIZE=0; INPUT_TOK=0; CACHE_CREATE=0; CACHE_READ=0; OUT_TOK=0
TOTAL_IN_TOK=0; TOTAL_OUT_TOK=0; RAW_USED_PCT=""; SESSION_COST=""
CONV_ID=""; SESS_ID_ALT=""; QUOTA_ROWS=""

while IFS='|' read -r _kind _key _val; do
    if [[ "$_kind" == "F" ]]; then
        case "$_key" in
            MODEL_DISPLAY)     MODEL_DISPLAY="$_val" ;;
            MODEL_ID)          MODEL_ID="$_val" ;;
            EFFORT)            EFFORT="$_val" ;;
            VERSION)           VERSION="$_val" ;;
            WS_CWD)            WS_CWD="$_val" ;;
            TOP_CWD)           TOP_CWD="$_val" ;;
            AGENT_STATE)       AGENT_STATE="$_val" ;;
            CYCLE_MODE)        CYCLE_MODE="$_val" ;;
            SANDBOX_ON)        SANDBOX_ON="$_val" ;;
            TASK_COUNT)        TASK_COUNT="$_val" ;;
            ARTIFACT_COUNT)    ARTIFACT_COUNT="$_val" ;;
            PENDING_INPUT)     PENDING_INPUT="$_val" ;;
            RUNNING_SUBAGENTS) RUNNING_SUBAGENTS="$_val" ;;
            CTX_SIZE)          CTX_SIZE="$_val" ;;
            INPUT_TOK)         INPUT_TOK="$_val" ;;
            CACHE_CREATE)      CACHE_CREATE="$_val" ;;
            CACHE_READ)        CACHE_READ="$_val" ;;
            OUT_TOK)           OUT_TOK="$_val" ;;
            TOTAL_IN_TOK)      TOTAL_IN_TOK="$_val" ;;
            TOTAL_OUT_TOK)     TOTAL_OUT_TOK="$_val" ;;
            RAW_USED_PCT)      RAW_USED_PCT="$_val" ;;
            SESSION_COST)      SESSION_COST="$_val" ;;
            CONV_ID)           CONV_ID="$_val" ;;
            SESS_ID_ALT)       SESS_ID_ALT="$_val" ;;
        esac
    elif [[ "$_kind" == "Q" && -n "$_key" ]]; then
        QUOTA_ROWS+="${_key}|${_val}"$'\n'
    fi
done <<< "$PARSED_INPUT"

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
MODEL="$MODEL_DISPLAY"
[[ -z "$MODEL" ]] && MODEL="$MODEL_ID"
[[ -z "$MODEL" ]] && MODEL="Antigravity"

case "$EFFORT" in
    xhigh|max) EFFORT_COL="${ORANGE}" ;;
    high)      EFFORT_COL="${VAL}" ;;
    *)         EFFORT_COL="${WHT}" ;;
esac
# Avoid duplicating "(Medium)" if display_name already ends with "(...)"
if [[ -n "$EFFORT" && "$MODEL" == *"("*")" ]]; then
    EFFORT=""
fi

CWD="$WS_CWD"
[[ -z "$CWD" ]] && CWD="$TOP_CWD"
[[ -z "$CWD" ]] && CWD=$(pwd)
TILDE='~'
CWD="${CWD/#$HOME/$TILDE}"

WORKSPACE_ROOT="${CWD/#\~/$HOME}"
PROJECT=$(basename "$WORKSPACE_ROOT" 2>/dev/null || printf '%s' "$CWD")
NOW_TS=$(date +%s)
RAW_SESS_ID="$CONV_ID"
[[ -z "$RAW_SESS_ID" ]] && RAW_SESS_ID="$SESS_ID_ALT"
SESS_ID=${RAW_SESS_ID//[^a-zA-Z0-9_-]/}

# Active project resolution (SIMP-D1-341, Option B2; SIMP-D1-348 agy_tab
# fallback): per-session hooks.db only (agy_project with up to 5 follow hops,
# else SessionStart stamp, else per-tab agy_tab pointer fallback when the new
# conversation has no row yet). Never reads database/config.json active_project
# or git branch.
ACTIVE_PROJECT_NAME=""
ACTIVE_PROJECT_PATH=""
ACTIVE_SOURCE=""
PROJECTS_YAML="${WORKSPACE_ROOT}/projects.yaml"
HOOKS_DB="${WORKSPACE_ROOT}/database/hooks.db"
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

_AGY_PROJ=""
_AGY_PROJ_CACHE=""
if [[ -n "$SESS_ID" ]]; then
    _AGY_PROJ_CACHE="$CACHE_DIR/agy-statusline-session-project-${SESS_ID}"
fi
if [[ -f "$HOOKS_DB" ]]; then
    _agy_cache_fresh=false
    if [[ -n "$_AGY_PROJ_CACHE" && -f "$_AGY_PROJ_CACHE" ]] \
        && [[ "$_AGY_PROJ_CACHE" -nt "$HOOKS_DB" ]] \
        && [[ ! -f "${HOOKS_DB}-wal" || "$_AGY_PROJ_CACHE" -nt "${HOOKS_DB}-wal" ]]; then
        _ap_mtime=$(num "$(stat -c %Y "$_AGY_PROJ_CACHE" 2>/dev/null || stat -f %m "$_AGY_PROJ_CACHE" 2>/dev/null || date -r "$_AGY_PROJ_CACHE" +%s 2>/dev/null || true)")
        _ap_age=$(( NOW_TS - _ap_mtime ))
        if (( _ap_age >= 0 && _ap_age < 2 )); then
            _cached_proj=$(cat "$_AGY_PROJ_CACHE" 2>/dev/null || true)
            _cached_proj=${_cached_proj//$'\r'/}
            _cached_proj=${_cached_proj//$'\n'/}
            if [[ -z "$_cached_proj" || "$_cached_proj" =~ $_SLUG_RE ]]; then
                _AGY_PROJ="$_cached_proj"
                _agy_cache_fresh=true
            fi
        fi
    fi
    if [[ "$_agy_cache_fresh" != "true" ]]; then
        _raw_proj=$("$PY" -c '
import json, re, sqlite3, sys
from pathlib import Path
hooks, raw_sid, ws_root = sys.argv[1], sys.argv[2].strip(), sys.argv[3]
def clean(v):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(v))[:64]
if not Path(hooks).is_file():
    sys.exit(0)
try:
    con = sqlite3.connect(Path(hooks).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        def text(k, hook):
            r = con.execute(
                "SELECT state FROM hook_session_state WHERE session_id = ? AND hook = ?",
                (k, hook),
            ).fetchone()
            return r[0] if r else None
        def resolve_sid(start_key):
            key = start_key
            seen = set()
            for _ in range(6):
                if key in seen:
                    return True, ""
                seen.add(key)
                t = text(key, "agy_project")
                if t is None:
                    s = text(key, "session")
                    if s is not None:
                        d = json.loads(s)
                        if isinstance(d, dict):
                            p = d.get("project")
                            return True, p if isinstance(p, str) else ""
                    return (len(seen) > 1), ""
                d = json.loads(t)
                if not isinstance(d, dict) or (("project" in d) == ("follow" in d)):
                    return True, ""
                if "project" in d:
                    return True, d["project"] if isinstance(d["project"], str) else ""
                parent = d["follow"]
                parent = clean(parent) if isinstance(parent, str) else ""
                if not parent:
                    return True, ""
                key = parent
            return True, ""
        found = False
        proj = ""
        key = clean(raw_sid) if raw_sid else ""
        if key:
            found, proj = resolve_sid(key)
        if not found:
            tab_key = None
            try:
                skills_dir = str(Path(ws_root) / "src" / "utils" / "agent_skills")
                if (Path(skills_dir) / "memory" / "hook_state.py").is_file():
                    if skills_dir not in sys.path:
                        sys.path.insert(0, skills_dir)
                    from memory.hook_state import agy_tab_key
                    tab_key = agy_tab_key()
            except Exception:
                tab_key = None
            if tab_key:
                t_tab = text(tab_key, "agy_tab")
                if t_tab is not None:
                    d_tab = json.loads(t_tab)
                    raw_last = d_tab.get("last_root") if isinstance(d_tab, dict) else None
                    last_root = clean(raw_last.strip()) if isinstance(raw_last, str) and raw_last.strip() else ""
                    if last_root and last_root != key:
                        _, proj = resolve_sid(last_root)
        if proj:
            print(proj, end="")
    finally:
        con.close()
except Exception:
    pass
' "$HOOKS_DB" "$RAW_SESS_ID" "$WORKSPACE_ROOT" 2>/dev/null || true)
        _raw_proj=${_raw_proj//$'\r'/}
        _raw_proj=${_raw_proj//$'\n'/}
        if [[ "$_raw_proj" =~ $_SLUG_RE ]]; then
            _AGY_PROJ="$_raw_proj"
        else
            _AGY_PROJ=""
        fi
        if [[ -n "$_AGY_PROJ_CACHE" ]]; then
            printf '%s' "$_AGY_PROJ" > "$_AGY_PROJ_CACHE" 2>/dev/null || true
        fi
    fi
elif [[ -n "$_AGY_PROJ_CACHE" ]]; then
    printf '' > "$_AGY_PROJ_CACHE" 2>/dev/null || true
fi

if [[ "$_AGY_PROJ" =~ $_SLUG_RE ]] && lookup_project "$_AGY_PROJ"; then
    ACTIVE_PROJECT_NAME="$_AGY_PROJ"
    ACTIVE_PROJECT_PATH="$_LOOKUP_PATH"
    ACTIVE_SOURCE="session"
else
    ACTIVE_PROJECT_NAME="$PROJECT"
    ACTIVE_PROJECT_PATH="$WORKSPACE_ROOT"
    ACTIVE_SOURCE=""
fi

# Git info for current workspace
BRANCH=""
DIRTY=""
_CURRENT_BRANCH=""
if command -v git &>/dev/null; then
    _CURRENT_BRANCH=$(git -C "$WORKSPACE_ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || true)
    if [[ -n "$_CURRENT_BRANCH" ]]; then
        BRANCH="$_CURRENT_BRANCH"
        DIRTY_COUNT=$(num "$({ git -C "$WORKSPACE_ROOT" status --porcelain 2>/dev/null || true; } | wc -l | tr -d ' ')")
        [[ "$DIRTY_COUNT" -gt 0 ]] && DIRTY="?${DIRTY_COUNT}" || DIRTY=""
    fi
fi

# ── Antigravity state flags ──────────────────────────────────────────────────
TASK_COUNT=$(num "$TASK_COUNT")
ARTIFACT_COUNT=$(num "$ARTIFACT_COUNT")
PENDING_INPUT=$(num "$PENDING_INPUT")
RUNNING_SUBAGENTS=$(num "$RUNNING_SUBAGENTS")

# ── Context window & token usage ─────────────────────────────────────────────
CTX_SIZE=$(num "$CTX_SIZE")
INPUT_TOK=$(num "$INPUT_TOK")
CACHE_CREATE=$(num "$CACHE_CREATE")
CACHE_READ=$(num "$CACHE_READ")
OUT_TOK=$(num "$OUT_TOK")
TOTAL_IN_TOK=$(num "$TOTAL_IN_TOK")
TOTAL_OUT_TOK=$(num "$TOTAL_OUT_TOK")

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
[[ -z "$SESSION_COST" ]] && SESSION_COST="0"

# Elapsed — track via cache file keyed by conversation_id / session_id
SESS_FILE="$CACHE_DIR/agy-statusline-start-${SESS_ID:-default}"
if [[ ! -f "$SESS_FILE" ]]; then
    printf '%s\n' "$NOW_TS" > "$SESS_FILE" 2>/dev/null || true
fi
START_TS=$(num "$(cat "$SESS_FILE" 2>/dev/null || true)" "$NOW_TS")
DIFF=$(( NOW_TS - START_TS ))
(( DIFF < 0 )) && DIFF=0
ELAPSED_FMT=$(printf '%02d:%02d:%02d' $(( DIFF/3600 )) $(( (DIFF%3600)/60 )) $(( DIFF%60 )))

# ── Format helpers ───────────────────────────────────────────────────────────
fmt_tokens() {
    local n=$1 tenths
    if (( n >= 1000000 )); then
        tenths=$(( n / 100000 ))
        printf '%d.%dM' $(( tenths / 10 )) $(( tenths % 10 ))
    elif (( n >= 1000 )); then
        tenths=$(( n / 100 ))
        printf '%d.%dk' $(( tenths / 10 )) $(( tenths % 10 ))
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

# ── Quota buckets from .quota (extracted in single pass above) ───────────────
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
    stripped="${left//${E}\[*([0-9;])m/}"
    vis=${#stripped}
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
Q_LABELS=()
while IFS='|' read -r q_id _rest; do
    [[ -z "$q_id" ]] && continue
    q_lbl=$(quota_label "$q_id")
    Q_LABELS+=("$q_lbl")
    (( ${#q_lbl} > QUOTA_LBL_W )) && QUOTA_LBL_W=${#q_lbl}
done <<< "$QUOTA_ROWS"

_q_idx=0
while IFS='|' read -r q_id q_used q_ris q_rt; do
    [[ -z "$q_id" ]] && continue
    q_used=$(num "$q_used")
    (( q_used > 100 )) && q_used=100
    q_bar=$(build_bar "$q_used" 10)
    q_col=$(pct_color "$q_used")
    q_lbl=$(printf "%-${QUOTA_LBL_W}s" "${Q_LABELS[$_q_idx]}")
    _q_idx=$(( _q_idx + 1 ))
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
