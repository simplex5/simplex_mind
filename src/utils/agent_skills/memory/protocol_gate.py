"""
Tool: Protocol Gate (UserPromptSubmit hook)
Purpose: Deterministic enforcement of the protocol items that instructions alone
         demonstrably fail to enforce (2026-07-26 breakdown, SIMP-D2-017).
         Principle: instructions carry routing; hooks carry enforcement.
         Response-shaped instructions fire ~100% of the time, condition-shaped
         ones ~0% — so the conditions are detected here, by code, and injected
         into context as demands at the moment they hold.

Nine read-only checks per prompt:

1. Ticket cadence — 5+ tickets resolved in the active project since the last
   memory.db write -> demand a progress summary. Machine-counted via
   tickets.resolved_at vs MAX(memory_entries.created_at), scoped to entries
   tagged 'project:<name>' when a project is active (global fallback until the
   first tagged write); the agent-counted version fired 0 times in 8 closures.
2. Pending subconscious trigger candidates from the weekly miss audit
   (SIMP-D2-130; replaced autotune) — re-surface mid-session. Anything announced
   only in the t=0 digest competes with the user's first request and loses.
3. Substitution detector — the harness's own auto-memory directory received a
   write more recently than memory.db while memory.db has been silent for
   hours: project facts are leaking into the wrong memory system (the exact
   failure of 2026-07-26).
4. Diagnosis reframe — an in_progress user-reported bug had tickets split
   from it this session (split_from, SIMP-D2-063): demand the reframe be
   surfaced to the user before implementation. Split-variant coverage ONLY —
   a reframe implemented under the original ticket is invisible here; the
   ticket_db closure guard is the net for that shape.
5. Ref-file drift — the active project's ref file was modified after this
   session started (SIMP-D2-062): the SessionStart injection is a snapshot
   (prompt-cache law forbids re-injecting it), so demand a re-read once.
6. Branch drift — the simplex_mind checkout is on a different branch than
   the one this session started on (SIMP-D2-061): ticket/memory routing now
   follows the new branch while the session's context (and any subagent
   definitions loaded at launch) belong to the old one. Fires EVERY prompt
   while drifted, with a `[branch-drift: …]` marker — branch switches are
   session boundaries.
7. Pending distiller candidates — the memory distiller queued candidates
   that await the user's approve/reject (SIMP-D2-046); same shape as the
   subconscious audit check, once per session.
8. Pending retire candidates — the weekly memory sweep queued entries to
   retire (SIMP-D2-102); re-surfaced once per session, never applied.
9. Preference/correction detector — the user's own words carry a directive
   or correction and memory.db has not been written since (SIMP-D2-095):
   demand the write.
8. Preference / correction detector (SIMP-D2-095) — the user's own words
   match a directive shape ("from now on", "i'd prefer", "stop doing",
   "don't push …", "you keep …") -> demand the memory.db write now; on the
   NEXT prompt, if no write followed, re-demand once. Pasted documents,
   harness-composed prompts and slash commands never count; one detection
   per PREF_THROTTLE prompts; the matched phrase is the hooks.db reason.
   Replay over 635 user-authored prompts on 2026-09-06: 2.8% fire rate.
Plus one measurement that never demands: cadence_followup logs whether a
cadence demand was followed by a memory write within two prompts (the
evidence a Stop-hook block mode would need).

Registered in .claude/settings.json under hooks.UserPromptSubmit, after
subconscious_recall.py.

Guarantees:
- Always exits 0 (fail-open) — a broken gate must never block a prompt.
- Read-only on all protocol databases (sqlite URI mode=ro); its only writes go
  to database/hooks.db — durable session throttle state plus an append-only
  event log, replacing the leaked temp-dir JSON files (SIMP-D2-038).
- Throttled: the cadence nag repeats at most every CADENCE_NAG_EVERY prompts
  while the condition holds; the subconscious audit and substitution nag once per session.
- Background-task notifications and harness-sent prompts are not the user's
  turn (SIMP-D2-148): the gate returns before loading its state, so they count
  toward no prompt window and consume no once-per-session demand — whatever
  would have fired waits for the next real prompt. Logged `skipped` with the
  reason (`task-notification` / `harness-prompt`), like the recall hooks.
- Prints a visible `[protocol-gate: <check names>]` marker line (systemMessage)
  so the user can see in the terminal when enforcement fires (SIMP-D2-019).
- A check that raises is reported once per session as a visible
  `[protocol-gate degraded: ...]` marker (SIMP-D2-022) — fail-open must never
  mean fail-silent: a permanently broken check and a quiet healthy one are
  different states and must look different.
"""

import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from .._common import REPO_ROOT as _REPO_ROOT, claude_project_folder
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, claude_project_folder

try:
    from . import hook_state
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hook_state

try:
    from .. import project_resolver
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import project_resolver

MEMORY_DB = _REPO_ROOT / "database" / "memory" / "memory.db"
AUDIT_STATE = _REPO_ROOT / "database" / "memory" / "subconscious_audit_state.json"
DISTILLER_STATE = _REPO_ROOT / "database" / "memory" / "distiller_state.json"
SWEEP_STATE = _REPO_ROOT / "database" / "memory" / "memory_sweep_state.json"

CADENCE_THRESHOLD = 5        # resolved tickets since last memory write that trigger the nag
CADENCE_NAG_EVERY = 10       # min prompts between repeated cadence nags
SUBSTITUTION_STALE_HOURS = 2   # memory.db must be at least this silent
SUBSTITUTION_FRESH_HOURS = 24  # auto-memory write must be at most this old
EPOCH = "1970-01-01 00:00:00"

PREAMBLE = (
    "<protocol-gate> Deterministic protocol checks fired — these conditions were "
    "detected by code just now (database queries and file timestamps, not "
    "conversational inference). Act on each demand as part of handling this "
    "prompt; they are not optional.\n"
)


def _read_only(db_path: Path):
    """Open a SQLite DB read-only; raises if missing (caller catches)."""
    return sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)


def _last_memory_write(project: str = None) -> str:
    """UTC 'YYYY-MM-DD HH:MM:SS' of the newest memory.db entry, or EPOCH.
    With a project name, prefer entries tagged 'project:<name>' (memory_write
    auto-tags them, SIMP-D2-022) so a write about another project can't
    suppress this project's cadence. Falls back to the global max while no
    tagged entries exist yet — the transition period before the first tagged
    write per project."""
    con = _read_only(MEMORY_DB)
    try:
        if project:
            row = con.execute(
                "SELECT MAX(created_at) FROM memory_entries WHERE tags LIKE ?",
                (f'%"project:{project}"%',),
            ).fetchone()
            if row[0]:
                return row[0]
        row = con.execute("SELECT MAX(created_at) FROM memory_entries").fetchone()
        return row[0] or EPOCH
    finally:
        con.close()


def check_cadence(last_mem: str, state: dict) -> str:
    """5+ tickets resolved since the last memory write -> progress-summary demand."""
    if state["prompts"] - state.get("cadence_last_nag", -CADENCE_NAG_EVERY) < CADENCE_NAG_EVERY:
        return ""
    tickets_db = project_resolver.get_ticket_db_path(None)
    con = _read_only(Path(tickets_db))
    try:
        n = con.execute(
            "SELECT COUNT(*) FROM tickets WHERE resolved_at IS NOT NULL AND resolved_at > ?",
            (last_mem,),
        ).fetchone()[0]
    finally:
        con.close()
    if n < CADENCE_THRESHOLD:
        return ""
    state["cadence_last_nag"] = state["prompts"]
    # Stamp the demand so cadence_followup() can measure whether a write
    # followed within CADENCE_FOLLOWUP_PROMPTS — the evidence a future
    # Stop-hook block mode would need (SIMP-D2-095, H).
    state["cadence_fired_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    state["cadence_fired_prompt"] = state["prompts"]
    return (
        f"- CADENCE: {n} tickets have been resolved since the last memory.db write. "
        f"Write a session progress summary NOW via memory_write.py (decisions, "
        f"corrections, systems touched), then continue with the user's request."
    )


CADENCE_FOLLOWUP_PROMPTS = 2   # prompts a cadence demand gets before it counts as ignored


def cadence_followup(session_id: str, last_mem, state: dict) -> None:
    """Measurement only, never a demand: after a cadence demand, log ONE
    hooks.db row — 'written' as soon as memory.db has a write newer than the
    demand, 'ignored' once CADENCE_FOLLOWUP_PROMPTS prompts passed without
    one — then clear the stamp. Read at retune time to decide whether the
    demand needs a Stop-hook block (plan item H). Fail-open."""
    fired_at = state.get("cadence_fired_at")
    if not fired_at:
        return
    elapsed = state["prompts"] - int(state.get("cadence_fired_prompt", state["prompts"]))
    if last_mem and last_mem >= fired_at:
        outcome = "written"
    elif elapsed >= CADENCE_FOLLOWUP_PROMPTS:
        outcome = "ignored"
    else:
        return
    state["cadence_fired_at"] = None
    hook_state.log_event("protocol_gate", session_id, "cadence_followup", outcome,
                         reason=f"prompts_after={elapsed}")


def check_subconscious_audit(state: dict) -> str:
    """Pending subconscious trigger candidates -> surface them, once per session."""
    if "subconscious_audit" in state["once"]:
        return ""
    if not AUDIT_STATE.exists():
        return ""  # the audit never ran on this machine — nothing pending, not an error
    pending = json.loads(AUDIT_STATE.read_text(encoding="utf-8")).get("pending", [])
    if not pending:
        return ""
    state["once"].append("subconscious_audit")
    return (
        f"- PENDING CANDIDATES: {len(pending)} subconscious trigger candidates from the "
        f"weekly miss audit await review. Propose them to the user this session as the "
        f"proposal table (simplex subconscious audit --review --json, then --approve/--reject <id|all>)."
    )


def check_distiller(state: dict) -> str:
    """Pending memory candidates from the distiller -> surface them, once per session."""
    if "distiller" in state["once"]:
        return ""
    if not DISTILLER_STATE.exists():
        return ""  # distiller never ran on this machine
    pending = json.loads(DISTILLER_STATE.read_text(encoding="utf-8")).get("pending", [])
    if not pending:
        return ""
    state["once"].append("distiller")
    return (
        f"- PENDING MEMORY CANDIDATES: {len(pending)} distilled memory candidates await "
        f"the user's review. Propose them this session (simplex distill --review, then "
        f"--approve/--reject <id>) — nothing is written to memory.db until approved."
    )


def check_sweep(state: dict) -> str:
    """Pending retire candidates from the weekly memory sweep -> surface them,
    once per session (SIMP-D2-102). The user decided retirement is a
    conversation, not a chore: the session renders the MANDATORY proposal
    table (SIMP-D2-109) from `--review --json`."""
    if "sweep" in state["once"]:
        return ""
    if not SWEEP_STATE.exists():
        return ""  # the sweep never ran on this machine
    pending = json.loads(SWEEP_STATE.read_text(encoding="utf-8")).get("pending", [])
    if not pending:
        return ""
    state["once"].append("sweep")
    return (
        f"- PENDING RETIRE CANDIDATES: {len(pending)} memory entries were proposed for "
        f"retirement by the weekly sweep. Render the MANDATORY proposal table for the user "
        f"this session (simplex memory sweep --review --json, then --approve/--reject <id|all>) "
        f"— nothing is retired until the user approves; simplex memory restore reverses a mistake."
    )


def check_substitution(last_mem: str, state: dict) -> str:
    """Harness auto-memory written more recently than a stale memory.db -> routing demand."""
    if "substitution" in state["once"]:
        return ""
    # The harness's auto-memory dir sits in the launch dir's project folder
    # (naming rule shared with the ingester — _common.claude_project_folder).
    folder = claude_project_folder(_REPO_ROOT)
    if folder is None:
        return ""  # launch path past 200 chars: hashed folder name, not computable here
    automem = Path.home() / ".claude" / "projects" / folder / "memory"
    newest = max((f.stat().st_mtime for f in automem.glob("*.md")), default=0.0)
    last_mem_ts = (
        datetime.strptime(last_mem, "%Y-%m-%d %H:%M:%S")
        .replace(tzinfo=timezone.utc)
        .timestamp()
    )
    now = time.time()
    stale = (now - last_mem_ts) > SUBSTITUTION_STALE_HOURS * 3600
    fresh_automem = newest > 0 and (now - newest) < SUBSTITUTION_FRESH_HOURS * 3600
    if not (stale and fresh_automem and newest > last_mem_ts):
        return ""
    state["once"].append("substitution")
    hours = int((now - last_mem_ts) / 3600)
    return (
        f"- MEMORY ROUTING (file-mtime evidence — the timestamps are measured, the "
        f"routing conclusion is inferred): the harness auto-memory directory was "
        f"written more recently than memory.db, and memory.db has been silent for "
        f"{hours}h. Auto-memory is for agent-workflow notes only — check whether "
        f"project facts, decisions, corrections or preferences were routed there, "
        f"and mirror anything project-related into memory.db via memory_write.py now."
    )


def check_reframe(state: dict) -> str:
    """In_progress user-reported bug with tickets split from it this session
    -> demand the reframe be presented to the user (SIMP-D2-063).

    Split-variant coverage only: fires on faithful --split-from usage; a
    reframe implemented under the original ticket never trips this. Reads the
    ROUTED ticket DB, which may predate migration v2 — a missing column is a
    legitimate un-migrated state, silently skipped (not degraded)."""
    if "reframe" in state["once"]:
        return ""
    tickets_db = project_resolver.get_ticket_db_path(None)
    con = _read_only(Path(tickets_db))
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(tickets)").fetchall()}
        if "split_from" not in cols or "origin" not in cols:
            return ""
        rows = con.execute(
            "SELECT DISTINCT p.id FROM tickets c JOIN tickets p ON p.id = c.split_from "
            "WHERE p.origin = 'user_report' AND p.status = 'in_progress' "
            "AND c.created_at >= ?",
            (state.get("session_start", EPOCH),),
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return ""
    parents = ", ".join(sorted(r[0] for r in rows))
    state["once"].append("reframe")
    return (
        f"- DIAGNOSIS REFRAME: this session split new tickets from user-reported "
        f"bug(s) {parents}. If your diagnosis reframed the user's reported symptom "
        f"into different root causes, STOP and present the reframe to the user "
        f"before implementing. The user's symptom, reproduced end-to-end, is the "
        f"only acceptance test for {parents}."
    )


def check_ref_drift(state: dict, active) -> str:
    """Active project's ref file modified after session start -> re-read demand, once."""
    if "ref_drift" in state["once"]:
        return ""
    if not active or not active.get("ref_file"):
        return ""
    path = Path(active["path"]) / active["ref_file"]
    if not path.exists():
        return ""  # doctor/digest report a missing ref file; nothing to drift from
    start = (datetime.strptime(state["session_start"], "%Y-%m-%d %H:%M:%S")
             .replace(tzinfo=timezone.utc).timestamp())
    if path.stat().st_mtime <= start:
        return ""
    state["once"].append("ref_drift")
    return (
        f"- REF FILE CHANGED: {path.as_posix()} was modified after this session started. "
        f"The copy injected at SessionStart is a snapshot — Read the file now and follow "
        f"the current version for the rest of the session."
    )


def check_branch_drift(state: dict) -> str:
    """Checkout branch differs from the session's starting branch -> demand every prompt."""
    current = project_resolver._get_current_branch()
    if not current:
        return ""
    start_branch = state.get("session_branch")
    if not start_branch:
        state["session_branch"] = current  # first prompt stamps the starting branch
        return ""
    if current == start_branch:
        return ""
    state["branch_drift"] = [start_branch, current]
    return (
        f"- BRANCH DRIFT: this session started on simplex_mind branch '{start_branch}' but "
        f"the checkout is now on '{current}'. Ticket and memory writes route by the CURRENT "
        f"branch, while your context (and any subagent definitions loaded at launch) belong "
        f"to '{start_branch}'. Branch switches are session boundaries: return to "
        f"'{start_branch}', or start a new session on '{current}'. Until then pass explicit "
        f"--target/--scope on every write and expect recall to differ."
    )


# Preference / correction detector (SIMP-D2-095; the MemPalace preference-regex
# idea, re-aimed at the one memory rule with no enforcement: "write a memory
# when the user corrects your approach or states a preference"). Directive
# shapes only — bare "never"/"always" are spec language ("must never return
# null"), not preferences, and are excluded on purpose. Fire rate measured by
# replay over stored prompts before shipping; outcomes logged with the phrase.
_APOS = "['’]"
PREFERENCE_PATTERNS = [re.compile(p, re.I) for p in (
    r"\bfrom now on\b",
    r"\bgoing forward\b",
    r"\bi(?:" + _APOS + r"d| would) (?:prefer|rather)\b",
    r"\bi prefer\b",
    r"\bi (?:don" + _APOS + r"?t|do not) (?:want|like) (?:you|it|that|this)\b",
    r"\bplease (?:don" + _APOS + r"?t|stop)\b",   # before the bare don't/never shape: the fuller phrase is the reason
    r"\b(?:stop|quit) (?:doing|asking|using|adding|making|saying|creating)\b",
    r"\b(?:don" + _APOS + r"?t|do not|never) (?:ever )?(?:do|ask|use|add|create|push|commit|run|assume|touch|edit|delete|write) ",
    r"\b(?:always|every time) (?:ask|use|run|check|write|create|verify) ",
    r"\byou (?:keep|always|never|shouldn" + _APOS + r"?t|should not)\b",
    r"\bthat(?:" + _APOS + r"s| is) (?:wrong|not what i)\b",
    r"\bi (?:told|asked) you\b",
)]
# Dropped after the 2026-09-06 replay: "in the future" and "remember that"
# matched narrative ("more complicated in the future") more than directives.
PREF_THROTTLE = 3          # prompts between two detections
PREF_MAX_PROMPT_CHARS = 1200   # longer = pasted document / skill body, not the user's words
# Prompts the harness composes and hands over as "user" text: skill bodies,
# review templates, plan-mode wrappers, command output. Replay 2026-09-06:
# these produced most false fires (6.3% -> 2.8% of user-authored prompts).
PREF_SKIP_PREFIXES = ("/", "<", "[", "Base directory for this skill", "Review this change", "You are a")


def match_preference(prompt: str):
    """The first directive phrase in the prompt, or None. Pasted documents
    and harness-composed prompts never count."""
    s = (prompt or "").lstrip()
    if not s or s.startswith(PREF_SKIP_PREFIXES) or len(s) > PREF_MAX_PROMPT_CHARS:
        return None
    for pat in PREFERENCE_PATTERNS:
        m = pat.search(s)
        if m:
            return m.group(0).strip()
    return None


def check_preference(prompt: str, last_mem, state: dict, reasons: dict) -> str:
    """Two halves. (1) Follow-up: a detection at an earlier prompt with no
    memory.db write since -> re-demand once, then clear. (2) Detection: the
    prompt matches a directive shape -> demand the write now, stamp
    pref_flagged_at for (1). Throttled to one detection per PREF_THROTTLE
    prompts. The phrase goes into the hooks.db reason so precision is
    measurable."""
    out = []
    flagged = state.get("pref_flagged_at")
    if flagged:
        state["pref_flagged_at"] = None
        if not last_mem or last_mem < flagged:
            reasons["preference"] = "not-recorded"
            out.append(
                f"- PREFERENCE NOT RECORDED: the correction/preference detected at prompt "
                f"{state.get('pref_flagged_prompt')} (\"{state.get('pref_phrase', '')}\") was not recorded "
                f"— no memory.db write followed it. If it was a durable preference or correction, write it "
                f"now via memory_write.py; if it was not, ignore this line.")
    if prompt and state["prompts"] - state.get("pref_last_fire", -PREF_THROTTLE) >= PREF_THROTTLE:
        phrase = match_preference(prompt)
        if phrase:
            state["pref_last_fire"] = state["prompts"]
            state["pref_flagged_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            state["pref_flagged_prompt"] = state["prompts"]
            state["pref_phrase"] = phrase
            reasons["preference"] = f"matched {phrase!r}"
            out.append(
                f"- PREFERENCE/CORRECTION DETECTED (regex match on this prompt: \"{phrase}\"): if this "
                f"prompt corrects your approach or states a durable preference, write it to memory.db NOW "
                f"via memory_write.py (type preference or decision, declarative phrasing, --scope global "
                f"if it applies beyond this project) before continuing. If it is not one, ignore this line.")
    return "\n".join(out)


def main() -> int:
    t0 = time.time()
    # utf-8-sig: some Windows pipe paths prepend a BOM, which json.load rejects
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    prompt = str(data.get("prompt") or data.get("user_input") or "").strip()
    if prompt.startswith("/"):
        prompt = ""  # slash commands are not the user's words

    # Not the user's turn (SIMP-D2-148). Measured 2026-10-06: one session's
    # state read prompts=30 for 2 human prompts, and 18 of 86 demands in 30 days
    # landed on a notification turn. Returning before the state is loaded keeps
    # every counter and once-guard untouched, so nothing is lost — the demand
    # fires on the next real prompt.
    not_user = ("task-notification" if hook_state.is_task_notification(prompt)
                else "harness-prompt" if hook_state.is_harness_prompt(prompt) else "")
    if not_user:
        hook_state.log_event("protocol_gate", session_id, "invocation", "skipped",
                             reason=not_user, duration_ms=int((time.time() - t0) * 1000))
        return 0

    state = {"prompts": 0, "once": []}
    loaded = hook_state.get_state("protocol_gate", session_id)
    if isinstance(loaded, dict):
        state.update(loaded)
    state["prompts"] = int(state.get("prompts", 0)) + 1
    # The SessionStart stamp is the session start (SIMP-D2-108); the first
    # prompt stamps it only for sessions that predate that hook. The reframe
    # and ref-drift checks scope "this session" with it (SIMP-D2-063).
    state.setdefault("session_start",
                     hook_state.get_session_start(session_id)
                     or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))

    # last_mem = None means memory.db itself is unreadable: the checks that
    # depend on it are skipped (their preconditions are unmeasurable) and the
    # failure is surfaced as a degraded marker instead of vanishing.
    # Cadence scopes to the active project's tagged entries; substitution is
    # about the whole DB being silent, so it stays global (SIMP-D2-022).
    last_mem_global = None
    last_mem_cadence = None
    errors = []  # (check name, error type)
    active = None
    try:
        active = project_resolver.get_active_project()
        project = active["name"] if active else None
    except Exception:
        project = None
    try:
        last_mem_global = _last_memory_write()
        last_mem_cadence = _last_memory_write(project) if project else last_mem_global
    except Exception as e:
        errors.append(("memory", type(e).__name__))

    try:
        cadence_followup(session_id, last_mem_global, state)
    except Exception as e:
        errors.append(("cadence_followup", type(e).__name__))

    demands = []  # (check name, message)
    reasons = {}  # check name -> hooks.db reason (checks that have one)
    for name, check in (
        ("cadence", lambda: check_cadence(last_mem_cadence, state) if last_mem_cadence else ""),
        ("subconscious_audit", lambda: check_subconscious_audit(state)),
        ("distiller", lambda: check_distiller(state)),
        ("sweep", lambda: check_sweep(state)),
        ("substitution", lambda: check_substitution(last_mem_global, state) if last_mem_global else ""),
        ("reframe", lambda: check_reframe(state)),
        ("ref_drift", lambda: check_ref_drift(state, active)),
        ("branch_drift", lambda: check_branch_drift(state)),
        ("preference", lambda: check_preference(prompt, last_mem_global, state, reasons)),
    ):
        try:
            msg = check()
            if msg:
                demands.append((name, msg))
        except Exception as e:  # each check fails open independently — but visibly
            errors.append((name, type(e).__name__))

    # A permanently-broken check must be distinguishable from a quiet one:
    # surface each erroring check once per session (SIMP-D2-022).
    reported = state.setdefault("errors_reported", [])
    fresh_errors = [(n, t) for n, t in errors if n not in reported]
    reported.extend(n for n, _ in fresh_errors)

    hook_state.set_state("protocol_gate", session_id, state)

    # Observability rows (SIMP-D2-038): one per check outcome + one invocation
    # summary carrying duration. All fail-open inside hook_state.
    for n, _ in demands:
        hook_state.log_event("protocol_gate", session_id, n, "fired", reason=reasons.get(n, ""))
    for n, t in errors:
        hook_state.log_event("protocol_gate", session_id, n, "degraded", reason=t)
    hook_state.log_event(
        "protocol_gate", session_id, "invocation",
        "fired" if demands else "skipped",
        reason=",".join(n for n, _ in demands),
        duration_ms=int((time.time() - t0) * 1000))

    out = {}
    if demands:
        out["systemMessage"] = "[protocol-gate: " + ", ".join(n for n, _ in demands) + "]"
        if any(n == "branch_drift" for n, _ in demands):
            a, b = state.get("branch_drift", ["?", "?"])
            # The marker names the remedy and the risk (SIMP-D2-160): a user who
            # did not build the guard cannot know a restart clears it.
            out["systemMessage"] += (
                f" [branch-drift: session started on {a}, now on {b} — restart Claude Code,"
                f" or tickets and memory may be filed under the wrong project]")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                PREAMBLE + "\n".join(m for _, m in demands) + "\n</protocol-gate>"
            ),
        }
    if fresh_errors:
        degraded = ("[protocol-gate degraded: "
                    + ", ".join(f"{n} check failed ({t})" for n, t in fresh_errors)
                    + " — run doctor.py]")
        out["systemMessage"] = (out.get("systemMessage", "") + " " + degraded).strip()
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)  # fail-open, always
