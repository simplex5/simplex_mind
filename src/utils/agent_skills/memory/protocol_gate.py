"""
Tool: Protocol Gate (UserPromptSubmit hook)
Purpose: Deterministic enforcement of the protocol items that instructions alone
         demonstrably fail to enforce (2026-07-26 breakdown, SIMP-D2-017).
         Principle: instructions carry routing; hooks carry enforcement.
         Response-shaped instructions fire ~100% of the time, condition-shaped
         ones ~0% — so the conditions are detected here, by code, and injected
         into context as demands at the moment they hold.

Seventeen checks per prompt, read-only on every protocol database:

1. Ticket cadence — 5+ tickets resolved in the active project since the last
   memory.db write -> demand a progress summary. Machine-counted via
   tickets.resolved_at vs MAX(memory_entries.created_at), scoped to entries
   tagged 'project:<name>' when a project is active (global fallback until the
   first tagged write); the agent-counted version fired 0 times in 8 closures.
2. (Removed on 2026-10-27, SIMP-D2-197; the numbering below is kept.)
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
   When the file was too large to inject (5b), the demand says so instead.
5b. Ref file unread (SIMP-D2-176) — SessionStart left the ref file out
   because it was too large for the 10,000-character hook limit
   (hooks.db REF_FILE_HOOK mode 'read') and evidence capture has recorded no
   whole Read of it yet -> demand the read EVERY prompt, with a
   `[ref-file-unread: …]` marker. A new SessionStart (a compaction included)
   writes the state afresh, so the demand returns after one.
6. Branch drift — the simplex_mind checkout is on a different branch than
   the one this session started on (SIMP-D2-061): ticket/memory routing now
   follows the new branch while the session's context (and any subagent
   definitions loaded at launch) belong to the old one. Fires EVERY prompt
   while drifted, with a `[branch-drift: …]` marker — branch switches are
   session boundaries. When the session's stamp names a project
   (SIMP-D1-121), routing stays with that project and the demand says so.
6b. Setting drift (SIMP-D1-121) — the project this session's SessionStart
   stamp recorded is not where this tab goes next. In a tab with a readable
   process record (SIMP-D2-211): its waiting switch (`simplex project use`
   run inside the tab) names another project than the stamp, and the marker
   is `[setting-drift: this tab moves to <Y|no project> at /clear]`; a switch
   made in another tab or a terminal says nothing here. Without a record
   (no CLAUDE_PID, none yet, unreadable): the active_project setting in
   database/config.json differs from the stamp, since a /clear takes the
   setting then. Fires EVERY prompt while drifted. A setting that names no
   registered project counts as none here; instead it gets a
   once-per-session demand with a `[setting-invalid: …]` marker.
7. Pending distiller candidates — the memory distiller queued candidates
   that await the user's approve/reject (SIMP-D2-046) -> re-surface them
   once per session. Anything announced only in the t=0 digest competes
   with the user's first request and loses.
8. Pending retire candidates — the weekly memory sweep queued entries to
   retire (SIMP-D2-102); re-surfaced once per session, never applied.
8b. Pending file candidates — the weekly file sweep (chained to the memory
   sweep, SIMP-D2-233) queued files nothing uses; re-surfaced once per
   session as a demand for the file proposal table (rule 640). Reads
   database/file_sweep_state.json directly, never imports file_sweep.
9. Preference / correction detector (SIMP-D2-095) — the user's own words
   match a directive shape ("from now on", "i'd prefer", "stop doing",
   "don't push …", "you keep …") -> demand the memory.db write now; on the
   NEXT prompt, if no write followed, re-demand once. Pasted documents,
   harness-composed prompts and slash commands never count; one detection
   per PREF_THROTTLE prompts; the matched phrase is the hooks.db reason.
   Replay over 635 user-authored prompts on 2026-09-06: 2.8% fire rate.
10. Delegation (SIMP-D1-079) — 3+ agents launched in this session (hooks.db
   agent_launches, written by agent_guard.py; the allow-list types
   `agent_guard.ALLOW_WITHOUT_FILE` (`Explore`, `Plan`, `claude-code-guide`,
   `browser`, `image-generator`) left out) later than the newest write to the
   routed tickets.db or to the DB of a ticket a launch names -> demand a
   dispatch note on each work ticket. Repeats at most every
   DELEGATION_NAG_EVERY prompts while it holds.
11. Clear due (SIMP-D1-079) — a piece of work was completed since the last
   mark (a commit that happened, from hooks.db evidence; or a ticket in the
   routed tickets.db resolved since the mark, or parked now and not parked
   when the gate last looked) and the session's context is large
   (the last response's input + cache tokens, read from the tail of the
   transcript the payload names; CLEAR_CONTEXT_TOKENS, or config.json
   `clear_context_tokens`) -> demand the HAND-OVER: note and tell the user
   to /clear. No hook can run /clear itself. Once per completed piece; an
   unreadable transcript is silent.
12. Mode word (SIMP-D2-207, not a demand) — reads only the start of the
   prompt's first line. A mode word (careful, debug, talk, quick, optionally
   followed by "mode") with a colon or the end of the line after it switches
   the session's mode: stored in hooks.db MODE_HOOK ({"mode", "set_at"}) for
   the ticket gate, marker `[mode: <word> - you typed it]` and one context
   line. The word followed by anything else gets `[mode: unchanged - …]` and
   switches nothing; a mode word later in the message, or one typed in ALL
   CAPITALS (`DEBUG: connection refused`, a pasted log line), does nothing. Its
   marker and line come before the demands' and its name is never in
   `[protocol-gate: …]`.
13. Reading step (SIMP-D1-297, not a demand) — every user prompt outside Talk
   mode (the stored hooks.db MODE_HOOK, read after the mode word of this
   prompt is stored) gets the `<reading-step>` context block READING_STEP,
   after the mode line and before the demands. No marker, no systemMessage;
   one hooks.db `reading` row per prompt (`fired`, or `skipped` reason talk).
14. Memory audit toggle (SIMP-D2-285, not a demand) — line 1 only:
   `memory audit on` / `memory audit off` (optional `: <prompt>`,
   case-insensitive except ALL CAPS ignored), parsed via
   `memory_audit.parse_toggle_command`. Persists the per-session toggle in
   hooks.db `MEMORY_AUDIT_HOOK`, emits `[memory-audit: ON]` /
   `[memory-audit: OFF]` right after any mode marker (never inside
   `[protocol-gate: ...]`), and injects `<memory-audit-toggle>`.
15. Memory audit status (SIMP-D2-285, not a demand) — runs after check 14 on
   every user prompt while audit is ON, in ALL work modes (including Talk).
   Reads the live unreviewed tally fail-open via `memory_audit.unreviewed_tally`
   and injects `<memory-audit-status>` carrying `memory_audit.format_footer_line`
   and the quiet-body rule for zero-recall turns. No marker, no systemMessage.
Plus one measurement that never demands: cadence_followup logs whether a
cadence demand was followed by a memory write within two prompts (the
evidence a Stop-hook block mode would need).

Registered in .claude/settings.json under hooks.UserPromptSubmit, before
memory_recall.py.

Guarantees:
- Always exits 0 (fail-open) — a broken gate must never block a prompt.
- Read-only on all protocol databases (sqlite URI mode=ro); its only writes go
  to database/hooks.db — durable session throttle state plus an append-only
  event log, replacing the leaked temp-dir JSON files (SIMP-D2-038).
- Throttled: the cadence nag repeats at most every CADENCE_NAG_EVERY prompts
  while the condition holds, the delegation demand every DELEGATION_NAG_EVERY;
  the distiller, sweep, file sweep and substitution nags once per session; clear-due
  once per completed piece.
- Background-task notifications and harness-sent prompts are not the user's
  turn (SIMP-D2-148): the gate returns before loading its state, so they count
  toward no prompt window and consume no once-per-session demand — whatever
  would have fired waits for the next real prompt. Logged `skipped` with the
  reason (`task-notification` / `harness-prompt`), like the memory recall hook.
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
    from .._common import REPO_ROOT as _REPO_ROOT, claude_project_folder, connect_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _common import REPO_ROOT as _REPO_ROOT, claude_project_folder, connect_db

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

try:
    from . import memory_db
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_db

try:
    from . import memory_audit
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import memory_audit

# The combined memory file (SIMP-D1-180): read while it holds memories,
# otherwise every memory store (_memory_files).
MEMORY_DB = _REPO_ROOT / "database" / "memory" / "memory.db"
DISTILLER_STATE = _REPO_ROOT / "database" / "memory" / "distiller_state.json"
SWEEP_STATE = _REPO_ROOT / "database" / "memory" / "memory_sweep_state.json"
# file_sweep.STATE_PATH, read here directly: the gate never imports the scanner
FILE_SWEEP_STATE = _REPO_ROOT / "database" / "file_sweep_state.json"

CADENCE_THRESHOLD = 5        # resolved tickets since last memory write that trigger the nag
CADENCE_NAG_EVERY = 10       # min prompts between repeated cadence nags
SUBSTITUTION_STALE_HOURS = 2   # memory.db must be at least this silent
SUBSTITUTION_FRESH_HOURS = 24  # auto-memory write must be at most this old
DELEGATION_THRESHOLD = 3     # launches since the last ticket write that trigger the demand
DELEGATION_NAG_EVERY = 3     # min prompts between repeated delegation demands
DELEGATION_NAMED = 5         # launches named in the demand; the rest are counted
CLEAR_CONTEXT_TOKENS = 500_000   # a context this size is "large"; config.json clear_context_tokens overrides
CLEAR_NAMED = 4              # completed things named in the demand; the rest are counted
# How much of the transcript's end is read for the last response's usage: a
# first look, then a wider one for a transcript that ends in large tool results
# (the reader and its windows live in hook_state since SIMP-L3-033).
TRANSCRIPT_TAIL_BYTES = hook_state.TRANSCRIPT_TAIL_BYTES
EPOCH = "1970-01-01 00:00:00"

PREAMBLE = (
    "<protocol-gate> Deterministic protocol checks fired — these conditions were "
    "detected by code just now (database queries and file timestamps, not "
    "conversational inference). Act on each demand as part of handling this "
    "prompt; they are not optional.\n"
)


def _read_only(db_path: Path):
    """Open a SQLite DB read-only; raises if missing (caller catches)."""
    return connect_db(f"file:{db_path.as_posix()}?mode=ro", uri=True)


def _memory_files() -> list:
    """The memory files the gate reads (SIMP-D1-180): MEMORY_DB, the combined
    file, while it exists and holds memories (memory_db's layout rule: a file
    that cannot be read counts as one, so its error still reaches the
    degraded marker); otherwise every memory store that exists
    (memory_db.store_files()), [] on a machine with none yet."""
    if memory_db._store_exists(MEMORY_DB) and memory_db._holds_memories(Path(MEMORY_DB)):
        return [Path(MEMORY_DB)]
    return memory_db.store_files()


def _last_memory_write(project: str = None) -> str:
    """UTC 'YYYY-MM-DD HH:MM:SS' of the newest memory.db entry, or EPOCH,
    over every memory file (_memory_files). With a project name, prefer
    entries tagged 'project:<name>' (memory_write auto-tags them,
    SIMP-D2-022) so a write about another project can't suppress this
    project's cadence. Falls back to the global max while no tagged entries
    exist yet — the transition period before the first tagged write per
    project. The combined file's read error is raised (the degraded marker);
    in the split layout a store that cannot be read is skipped."""
    tagged, newest = [], []
    files = _memory_files()
    combined = files == [Path(MEMORY_DB)] or memory_db.layout() == memory_db.COMBINED
    for path in files:
        try:
            con = _read_only(path)
            try:
                if project:
                    tagged.append(con.execute(
                        "SELECT MAX(created_at) FROM memory_entries WHERE tags LIKE ?",
                        (f'%"project:{project}"%',),
                    ).fetchone()[0])
                newest.append(con.execute("SELECT MAX(created_at) FROM memory_entries").fetchone()[0])
            finally:
                con.close()
        except sqlite3.Error:
            if combined:
                raise
    tagged = [t for t in tagged if t]
    if tagged:
        return max(tagged)
    return max((t for t in newest if t), default=None) or EPOCH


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


def check_file_sweep(state: dict) -> str:
    """Pending file candidates from the weekly file sweep (SIMP-D2-233) -> surface
    them, once per session. Reads the state file itself (file_sweep.pending_count's
    logic) so the scanner is never imported on a prompt."""
    if "file_sweep" in state["once"]:
        return ""
    if not FILE_SWEEP_STATE.exists():
        return ""  # the file sweep never ran on this machine
    pending = json.loads(FILE_SWEEP_STATE.read_text(encoding="utf-8")).get("pending") or []
    if not pending:
        return ""
    state["once"].append("file_sweep")
    return (
        f"- PENDING FILE CANDIDATES: {len(pending)} files in simplex_mind look unused (weekly file "
        f"sweep). Render the MANDATORY file proposal table for the user this session (rule 640: "
        f"simplex files review --json, then simplex files resolve <ids> --archive | --keep "
        f"\"<reason>\" --until <date> | --reject) — nothing leaves the repo until the user decides; "
        f"archived files go to simplex_archive outside the repo, never deleted."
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


def check_ref_drift(state: dict, active, session_id: str = None) -> str:
    """Active project's ref file modified after session start -> re-read demand, once.
    In read mode (SIMP-D2-176) nothing was injected, so the demand says the
    file must be read again rather than calling the copy a snapshot.
    After a Hermes switch (a ref-file row with reason `switch`, SIMP-D1-260)
    the file is the new project's, read since the switch: its mtime is
    compared with the row's `switched_at`, once per switch, with switch wording."""
    ref = hook_state.get_state(hook_state.REF_FILE_HOOK, session_id) if session_id else None
    switch = ref if isinstance(ref, dict) and ref.get("reason") == "switch" else None
    since = (switch or {}).get("switched_at") or state["session_start"]
    once = f"ref_drift@{since}" if switch else "ref_drift"
    if once in state["once"]:
        return ""
    if not active or not active.get("ref_file"):
        return ""
    path = Path(active["path"]) / active["ref_file"]
    if not path.exists():
        return ""  # doctor/digest report a missing ref file; nothing to drift from
    start = (datetime.strptime(since, "%Y-%m-%d %H:%M:%S")
             .replace(tzinfo=timezone.utc).timestamp())
    if path.stat().st_mtime <= start:
        return ""
    state["once"].append(once)
    if switch:
        return (
            f"- REF FILE CHANGED: {path.as_posix()} was modified after this session switched to "
            f"{switch.get('project') or active.get('name')} (`simplex project use`, {since} UTC). A read of "
            f"it from before the change is out of date: Read the whole file again now and follow the "
            f"current version for the rest of the session."
        )
    if isinstance(ref, dict) and ref.get("mode") == "read":
        return (
            f"- REF FILE CHANGED: {path.as_posix()} was modified after this session started. "
            f"It was too large to inject at SessionStart, so a read of it from before the change "
            f"is out of date — Read the whole file again now and follow the current version for "
            f"the rest of the session."
        )
    return (
        f"- REF FILE CHANGED: {path.as_posix()} was modified after this session started. "
        f"The copy injected at SessionStart is a snapshot — Read the file now and follow "
        f"the current version for the rest of the session."
    )


def check_ref_unread(session_id: str, state: dict) -> str:
    """The ref file SessionStart could not inject has not been Read yet ->
    demand every prompt until evidence capture records the read (SIMP-D2-176).
    A row with reason `switch` was written by `simplex project use` inside a
    Hermes session (SIMP-D1-260): the session switched to that project, so its
    ref file is demanded the same way, with its own wording."""
    ref = hook_state.get_state(hook_state.REF_FILE_HOOK, session_id)
    if not isinstance(ref, dict) or ref.get("mode") != "read" or ref.get("read_at"):
        return ""
    state["ref_unread"] = ref.get("path")
    if ref.get("reason") == "switch":
        return (
            f"- REF FILE NOT READ: this session switched to {ref.get('project')} (`simplex project use`), "
            f"and {ref.get('path')} ({ref.get('lines')} lines) is that project's ref file. Read the whole "
            f"file now with the Read tool, before anything else, and follow it for the rest of the session."
        )
    limit_label = ref.get("budget_label") or "10,000-character hook limit"
    return (
        f"- REF FILE NOT READ: {ref.get('path')} ({ref.get('lines')} lines) was too large for "
        f"the {limit_label}, so it was not injected at session start. "
        f"Read the whole file now with the Read tool, before anything else, and follow it for "
        f"the rest of the session."
    )


def stamped_project(session_id: str):
    """The project this session's SessionStart stamp recorded (SIMP-D1-121),
    or None: branch mode, or a session that started before the setting."""
    stamp = hook_state.get_state(hook_state.SESSION_HOOK, session_id)
    return (stamp.get("project") or None) if isinstance(stamp, dict) else None


def check_branch_drift(state: dict, stamped: str = None, hermes: bool = False,
                       agy: bool = False) -> str:
    """Checkout branch differs from the session's starting branch -> demand every prompt.
    For a Hermes (SIMP-D1-260) or Antigravity (SIMP-D1-341) session `stamped` is
    its current project (None: no project): routing follows its own record,
    never the branch."""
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
    if hermes or agy:
        kind = "a Hermes" if hermes else "an Antigravity"
        here = f"'{stamped}'" if stamped else "no project"
        return (
            f"- BRANCH DRIFT: this session started on simplex_mind branch '{start_branch}' but "
            f"the checkout is now on '{current}'. This is {kind} session: ticket and memory routing "
            f"follows this session's own project ({here}), never the branch, so it did not move. The "
            f"brain code that runs changed with the checkout, while your context belongs to "
            f"'{start_branch}'. Return to '{start_branch}' unless the switch was meant."
        )
    if stamped:
        # Setting mode: tickets and memory route by the session's stamp, not
        # the branch (SIMP-D1-121); only the brain code changed with the checkout.
        return (
            f"- BRANCH DRIFT: this session started on simplex_mind branch '{start_branch}' but "
            f"the checkout is now on '{current}'. Ticket and memory routing stays with this "
            f"session's project '{stamped}', but the brain code that runs changed with the "
            f"checkout, while your context (and any subagent definitions loaded at launch) belong "
            f"to '{start_branch}'. Return to '{start_branch}', or start a new session (/clear or a "
            f"fresh session; a resumed session keeps its project and its starting branch)."
        )
    return (
        f"- BRANCH DRIFT: this session started on simplex_mind branch '{start_branch}' but "
        f"the checkout is now on '{current}'. Ticket and memory writes route by the CURRENT "
        f"branch, while your context (and any subagent definitions loaded at launch) belong "
        f"to '{start_branch}'. Branch switches are session boundaries: return to "
        f"'{start_branch}', or start a new session on '{current}'. Until then pass explicit "
        f"--target/--scope on every write and expect recall to differ."
    )


def check_setting_drift(state: dict, stamped: str = None, process_key: str = None,
                        hermes: bool = False, agy: bool = False) -> str:
    """Where this tab goes next differs from the project this session was
    stamped with -> demand every prompt, like branch drift.
    With a process key and a readable process record (SIMP-D2-211): only the
    tab's own waiting switch (`pending`, written by `simplex project use` run
    inside the tab) counts, compared with the stamp ("" and no project are
    equal), never with the record's `current`, so a record holding `pending`
    alone needs no special case. A switch made elsewhere moves new sessions
    only, so it is not this tab's drift. With no key, no record or an
    unreadable one: the active_project setting, which a /clear then takes
    (SIMP-D1-121). A setting that names no registered project counts as none:
    sessions ignore it, so a restart would not change anything
    (check_setting_invalid says so instead). state["setting_drift"] is
    [start, target, "tab" | "setting"]. Never for a Hermes (SIMP-D1-260) or
    Antigravity (SIMP-D1-341) session: its project is its own record, which
    `simplex project use` changes at once, and the shared setting is not its
    project."""
    if hermes or agy:
        return ""
    start = stamped or None
    status, record = hook_state.read_process_record(process_key) if process_key else ("none", {})
    if status == "ok":
        if "pending" not in record:
            return ""
        target = record["pending"] or None
        if target == start:
            return ""
        state["setting_drift"] = [start, target, "tab"]
        here = f"'{start}'" if start else "no project"
        return (
            f"- SETTING DRIFT: this tab has a waiting switch to {target or 'no project'} "
            f"(`simplex project use` was run in it). It takes effect at /clear: the next session in "
            f"this tab starts on {target or 'no project'}. Until then tickets, memory and hooks stay "
            f"with this session's project, {here}, and the context (its ref file, its agents) "
            f"belongs to it. Other open tabs keep their project."
        )
    live = project_resolver.get_active_setting()
    if not project_resolver.is_valid_project_name(live):
        live = None
    if start == live:
        return ""
    state["setting_drift"] = [start, live, "setting"]
    if start:
        routing = (f"Hooks and shell-run brain tools keep routing tickets and memory to this "
                   f"session's project '{start}' for as long as this session lasts, a resumed "
                   f"session included.")
    else:
        routing = ("This session started with no project and keeps none: its hooks and shell-run "
                   "brain tools do not follow the new setting.")
    return (
        f"- SETTING DRIFT: the active_project setting changed after this session started "
        f"(started with {start or 'no project'}, setting now {live or 'none'}). The session's "
        f"context (its ref file, its agents) belongs to its start. {routing} Start a new "
        f"session to pick up the new setting (/clear or a fresh session; a resumed session "
        f"keeps its project)."
    )


def check_setting_invalid(state: dict) -> str:
    """The active_project setting names something that is not a registered
    project (renamed or removed in projects.yaml, or a hand edit): every
    session and brain tool ignores it (SIMP-D1-121) -> demand once per session."""
    if "setting_invalid" in state["once"]:
        return ""
    live = project_resolver.get_active_setting()
    if not live or project_resolver.is_valid_project_name(live):
        return ""
    state["once"].append("setting_invalid")
    state["setting_invalid"] = live
    return (
        f"- SETTING INVALID: the active_project setting in database/config.json names "
        f"'{live}', which is not a registered project in projects.yaml. Sessions and brain "
        f"tools ignore it and fall back to the next source (the branch, when nothing else "
        f"names a project); restarting does not change that. Tell the user, and run simplex "
        f"doctor: either register the project in projects.yaml or point the setting at a "
        f"registered project."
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
                f"via memory_write.py (type preference or decision, declarative phrasing, --scope you "
                f"if it is about how the user works everywhere) before continuing. If it is not one, ignore "
                f"this line.")
    return "\n".join(out)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


# Mode words (SIMP-D2-206/207, user ruling 2026-11-16): only the start of the
# first line counts. The word (optionally followed by "mode") switches when a
# colon or the end of the line comes next; any other continuation of the word
# as a whole word is ordinary speech and only gets a hint.
MODE_WORDS = ("careful", "debug", "talk", "quick")
_MODE_SWITCH_RE = re.compile(r"(" + "|".join(MODE_WORDS) + r")(?:\s+mode)?\s*(?::|$)")
_MODE_WORD_RE = re.compile(r"(" + "|".join(MODE_WORDS) + r")(?!\w)")


def match_mode(prompt: str):
    """("switch", word), ("hint", word) or None for the prompt's first line,
    case-insensitive except that a word in ALL CAPITALS (DEBUG: ..., a pasted
    log line) is None. A mode word anywhere but the start of the first line is
    None."""
    lines = (prompt or "").strip().splitlines()
    if not lines:
        return None
    raw = lines[0].strip()
    first = raw.lower()
    m = _MODE_SWITCH_RE.match(first) or _MODE_WORD_RE.match(first)
    if not m:
        return None
    word = m.group(1)
    if raw[:len(word)].isupper():
        return None   # DEBUG:, TALK - a pasted log line or a shout, never a command (review of SIMP-D2-207)
    return ("switch" if m.re is _MODE_SWITCH_RE else "hint", word)


def check_mode(session_id: str, prompt: str):
    """The mode word that starts the user's message (SIMP-D2-207): a switch is
    stored in hooks.db MODE_HOOK for the ticket gate and announced; a hint
    switches nothing. Not a demand. Returns (marker, context line, outcome,
    reason) or None. Raises when the switch cannot be stored, so no "you typed
    it" marker is shown for a mode that was not set."""
    found = match_mode(prompt)
    if not found:
        return None
    kind, word = found
    if kind == "switch":
        if not hook_state.set_state(hook_state.MODE_HOOK, session_id, {"mode": word, "set_at": _now()}):
            raise RuntimeError("mode state not written")
        return (f"[mode: {word} - you typed it]",
                f"<mode> The user's message starts with the mode word \"{word}\": this session's mode is now "
                f"{word}, typed by the user, and stays on until they type another mode word (CLAUDE.md, "
                f"Modes). The rest of the message is the request. </mode>",
                "fired", f"set:{word}")
    return (f"[mode: unchanged - \"{word}\" starts this message but not as a command; to switch, "
            f"type \"{word}:\" first]",
            f"<mode> The message starts with the word \"{word}\" but not as a mode command (no colon): "
            f"the session's mode is unchanged. </mode>",
            "skipped", f"unchanged:{word}")


# The reading step (SIMP-D1-297; refined 2026-12-18 in SIMP-D2-283: filter out
# nonsensical readings, build when only one sensible reading exists, ask with
# clear working options when 2+ sensible readings or real costs exist). Not a
# demand: no systemMessage, no PREAMBLE; its own context block on every user
# prompt outside Talk mode.
READING_STEP = (
    "<reading-step> Before the first change this message leads to (a file, a setting, a record the user"
    " will see, a dispatch): write a note on the ticket you work under with \"Reading:\" (what you take "
    "the request to mean) and \"Other readings:\" (every other sensible meaning that would be built "
    "differently, or \"none\"). Never follow literal wording into a broken or useless result, and never"
    " offer an option that produces a result that does not make sense. If only one sensible reading "
    "exists, build it and say in one line what you decided. If two or more sensible readings exist, or "
    "a wrong guess would waste a build/review, change a standing rule/hook, or alter a mating spec or "
    "user workflow (reversible in git does not make it cheap; the user's mood never decides), ask first"
    " with clear, working options stating what each builds, leads to, and its explicit Pros and Cons;"
    " never recommend an option for smaller edit size/effort or when another option closes a gap it"
    " leaves on the user. Never hand over a result "
    "nobody would want. The reply's footer carries the same reading line. A message that asks for no "
    "change needs none of this. </reading-step>"
)


def check_reading(session_id: str) -> str:
    """READING_STEP, or "" when the session's stored mode (hooks.db MODE_HOOK,
    the record the ticket gate reads) is talk. Called after check_mode, so a
    mode word typed in this message counts."""
    row = hook_state.get_state(hook_state.MODE_HOOK, session_id)
    if isinstance(row, dict) and row.get("mode") == "talk":
        return ""
    return READING_STEP


def check_memory_audit(session_id: str, prompt: str):
    """Line-1 chat toggle for Memory Audit (SIMP-D2-285): 'memory audit on|off'
    with optional ': <prompt>' (ALL CAPS ignored). Not a demand. Persists the
    per-session toggle in hooks.db and returns (marker, context_line, outcome,
    reason) or None. Raises when the state cannot be stored so no ON/OFF marker
    is shown for a write that failed."""
    parsed = memory_audit.parse_toggle_command(prompt)
    if parsed is None:
        return None
    enabled, _remainder = parsed
    if not hook_state.set_memory_audit(session_id, enabled, by="chat"):
        raise RuntimeError("memory audit state not written")
    if enabled:
        return (
            "[memory-audit: ON]",
            "<memory-audit-toggle> Memory Audit is now ON for this session (resets on /clear; "
            "works inside any work mode). If the user sent only the toggle command with no other "
            "request, confirm briefly with the footer status line; on turns that recall memories, "
            "append the Memory Audit proposal table at the end of your reply. </memory-audit-toggle>",
            "fired",
            "set:on",
        )
    return (
        "[memory-audit: OFF]",
        "<memory-audit-toggle> Memory Audit is now OFF for this session. Resume normal replies "
        "without the Memory Audit proposal table or audit footer line. </memory-audit-toggle>",
        "fired",
        "set:off",
    )


def check_memory_audit_status(session_id: str) -> str:
    """Standing status block while Memory Audit is ON (SIMP-D2-285). Runs after
    check_memory_audit in ALL work modes (including Talk). Returns '' when OFF.
    Fails open to 'tally unavailable' if counting unreviewed memories fails."""
    if not hook_state.is_memory_audit_on(session_id):
        return ""
    try:
        tally = memory_audit.unreviewed_tally("auto")
    except Exception:
        tally = None
    footer = memory_audit.format_footer_line(tally)
    return (
        "<memory-audit-status> Memory Audit is ON for this session (works in any work mode, resets on /clear).\n"
        f"Include this line in your Response Summary footer: {footer}\n"
        "If no <memory-audit> block appears below (0 memories recalled this turn), keep the reply body quiet "
        "(no audit table) — the user can run `simplex memory audit last` or ask for a miss check or `next 10` "
        "on demand. </memory-audit-status>"
    )


def _ticket_columns(con) -> set:
    return {r[1] for r in con.execute("PRAGMA table_info(tickets)").fetchall()}


def _allow_without_file() -> tuple:
    """The agent guard's allow list. Imported when the check runs, inside its
    own try: a broken agent_guard degrades this one check, not the gate."""
    try:
        from ..agent_guard import ALLOW_WITHOUT_FILE
    except ImportError:
        from agent_guard import ALLOW_WITHOUT_FILE
    return tuple(ALLOW_WITHOUT_FILE)


def _ticket_dbs(launches) -> list:
    """The routed tickets.db first, then the DB of every ticket the launches
    name (by its prefix: a project in projects.yaml, or the brain itself).
    A work ticket may live outside the routed DB (--target, a brain ticket
    worked from a project branch); its note must quiet the demand too."""
    paths = [Path(project_resolver.get_ticket_db_path(None))]
    for row in launches:
        for ticket_id in (row["ticket"] or "").split(","):
            ticket_id = ticket_id.strip()
            if not ticket_id:
                continue
            name = project_resolver.infer_project_from_prefix(ticket_id)
            if not name:
                continue
            path = Path(project_resolver.get_ticket_db_path(name))
            if path not in paths:
                paths.append(path)
    return paths


def _newest_ticket_write(paths: list):
    """Newest created_at/updated_at over the ticket DBs, or None when the
    routed one (the first) lacks the columns: an un-migrated state, skipped.
    Another DB that is missing or unreadable is left out."""
    newest = EPOCH
    for i, path in enumerate(paths):
        try:
            con = _read_only(path)
            try:
                if not {"created_at", "updated_at"} <= _ticket_columns(con):
                    if i == 0:
                        return None
                    continue
                row = con.execute("SELECT MAX(created_at), MAX(updated_at) FROM tickets").fetchone()
            finally:
                con.close()
        except sqlite3.Error:
            if i == 0:
                raise
            continue
        newest = max(newest, row[0] or EPOCH, row[1] or EPOCH)
    return newest


def check_delegation(session_id: str, state: dict, reasons: dict) -> str:
    """3+ agents launched this session after the newest ticket write -> demand
    the dispatch notes (SIMP-D1-079: a dispatch is recorded when it happens).

    Counts launches the agent guard let through, the allow-list types left out
    (a search or a plan is not a dispatch of work). "Ticket write" is the newest
    created_at/updated_at in the routed tickets.db and in the DB of any ticket a
    launch names: notes, findings and status changes all move updated_at.

    When no counted launch names a ticket (lookups in a `question:` session,
    which has no ticket to write on) the demand is made once and again only
    after a further launch; it always ends with the way out."""
    if state["prompts"] - state.get("delegation_last_nag", -DELEGATION_NAG_EVERY) < DELEGATION_NAG_EVERY:
        return ""
    allow = _allow_without_file()
    marks = ",".join("?" * len(allow))
    con = hook_state.get_connection()
    try:
        launches = con.execute(
            "SELECT id, agent_type, ticket, created_at FROM agent_launches "
            f"WHERE session_id = ? AND outcome = 'launched' AND agent_type NOT IN ({marks}) "
            "ORDER BY id", (session_id, *allow)).fetchall()
    finally:
        con.close()
    if len(launches) < DELEGATION_THRESHOLD:
        return ""
    last_write = _newest_ticket_write(_ticket_dbs(launches))
    if last_write is None:
        return ""
    unrecorded = [r for r in launches if r["created_at"] > last_write]
    if len(unrecorded) < DELEGATION_THRESHOLD:
        return ""
    newest = unrecorded[-1]["id"]
    if not any(r["ticket"] for r in unrecorded) and newest <= state.get("delegation_nagged_id", 0):
        return ""
    state["delegation_nagged_id"] = newest
    state["delegation_last_nag"] = state["prompts"]
    reasons["delegation"] = f"{len(unrecorded)} launches since {last_write}"
    named = ", ".join(
        f"{r['agent_type']} for {r['ticket']}" if r["ticket"] else f"{r['agent_type']} (no ticket named)"
        for r in unrecorded[:DELEGATION_NAMED])
    if len(unrecorded) > DELEGATION_NAMED:
        named += f", +{len(unrecorded) - DELEGATION_NAMED} more"
    return (
        f"- DELEGATION: {len(unrecorded)} agents were launched in this session after the last "
        f"write to the ticket database ({named}). A dispatch is recorded when it happens: write "
        f"a note on each work ticket NOW (the agent's id, its scratch folder, the base commit) "
        f"via ticket_update.py --id <ID> --note \"...\", then continue. `simplex agents "
        f"--session {session_id}` lists the launches. If none of them was a dispatch of "
        f"ticketed work (lookups in a question: session), ignore this line."
    )


def context_tokens(transcript_path):
    """Tokens in the main session's context at its last response: input +
    cache_creation + cache_read of the newest assistant record that carries a
    usage, read from the tail of the transcript. None when it cannot be read
    (no path, no file, no such record) — the caller stays silent then.

    The transcript can lag the live turn; at UserPromptSubmit that makes the
    figure the context as the previous turn ended, which is the one wanted.
    Subagent records (isSidechain) and zero-usage records (synthetic error
    messages) are passed over."""
    for rec in hook_state.transcript_tail_records(transcript_path, want=b'"usage"',
                                                  windows=TRANSCRIPT_TAIL_BYTES):
        if rec.get("type") != "assistant":
            continue
        message = rec.get("message")
        usage = message.get("usage") if isinstance(message, dict) else None
        if not isinstance(usage, dict):
            continue
        total = 0
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            val = usage.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                total += val
        if total > 0:
            return total
    return None


def clear_threshold() -> int:
    """Context size that counts as large: config.json `clear_context_tokens`
    when it is a positive whole number, else CLEAR_CONTEXT_TOKENS."""
    try:
        cfg = json.loads((_REPO_ROOT / "database" / "config.json").read_text(encoding="utf-8"))
        val = cfg.get("clear_context_tokens")
        if isinstance(val, int) and not isinstance(val, bool) and val > 0:
            return val
    except Exception:
        pass
    return CLEAR_CONTEXT_TOKENS


def _completed_since(session_id: str, mark: str, parked_before):
    """(what was completed, the ids parked now): commits this session made
    after `mark`, tickets in the routed tickets.db resolved after it, and
    tickets parked now that were not in `parked_before`.

    Parking has no timestamp of its own (updated_at moves with every note and
    finding, also on a ticket parked weeks ago), so it is read as a change
    between two looks. `parked_before` None is the session's first look: it
    sets the baseline and counts nothing. The ids are None when the table
    lacks the columns."""
    done = []
    con = hook_state.get_connection()
    try:
        commits = con.execute(
            "SELECT COUNT(*) FROM evidence WHERE session_id = ? AND kind = 'commit' "
            "AND passed = 1 AND created_at > ?", (session_id, mark)).fetchone()[0]
    finally:
        con.close()
    if commits:
        done.append(f"{commits} commit" + ("s" if commits != 1 else ""))
    con = _read_only(Path(project_resolver.get_ticket_db_path(None)))
    try:
        if not {"id", "status", "resolved_at"} <= _ticket_columns(con):
            return done, None
        resolved = [r[0] for r in con.execute(
            "SELECT id FROM tickets WHERE status IN ('done', 'wont_fix') AND resolved_at > ? "
            "ORDER BY resolved_at, id", (mark,)).fetchall()]
        parked_now = [r[0] for r in con.execute(
            "SELECT id FROM tickets WHERE status = 'pending_user_verification' ORDER BY id").fetchall()]
    finally:
        con.close()
    done.extend(f"{ticket_id} resolved" for ticket_id in resolved)
    if parked_before is not None:
        done.extend(f"{ticket_id} parked" for ticket_id in parked_now if ticket_id not in parked_before)
    return done, parked_now


def check_clear_due(session_id: str, transcript_path, state: dict, reasons: dict) -> str:
    """A piece of work was completed since the last mark and the context is
    large -> demand the HAND-OVER: note and the /clear (SIMP-D1-079).

    The mark starts at the session start and moves to now whenever a completed
    piece was weighed against a measured context, demand or not: clearing
    belongs between pieces, so a piece that finished in a small context must
    not raise the demand later, in the middle of the next one. With an
    unreadable transcript nothing is weighed: the mark and the list of parked
    tickets stay as they were, so the piece is weighed at the next prompt."""
    mark = state.get("clear_mark") or state.get("session_start") or EPOCH
    parked_before = state.get("clear_parked")
    done, parked_now = _completed_since(session_id, mark, parked_before)
    if not done:
        state["clear_parked"] = parked_now
        return ""
    tokens = context_tokens(transcript_path)
    if tokens is None:
        if parked_before is None:
            state["clear_parked"] = parked_now   # the first look still sets the baseline
        return ""
    state["clear_mark"] = _now()
    state["clear_parked"] = parked_now
    threshold = clear_threshold()
    if tokens < threshold:
        return ""
    what = ", ".join(done[:CLEAR_NAMED])
    if len(done) > CLEAR_NAMED:
        what += f", +{len(done) - CLEAR_NAMED} more"
    reasons["clear_due"] = f"tokens={tokens} threshold={threshold} {what}"
    return (
        f"- CLEAR DUE: a piece of work was completed since the last check ({what}) and this "
        f"session's context is about {tokens:,} tokens (large from {threshold:,}). Before any "
        f"further work: make sure a note starting \"HAND-OVER:\" (what is done, what is next, "
        f"the last dispatch) is on the ticket that carries the work still to do, via "
        f"ticket_update.py --id <ID> --note \"HAND-OVER: ...\", then tell the user to type "
        f"/clear. The next session's digest shows the newest such note on its RESUME line; it "
        f"reads open, in-progress, blocked and parked tickets, so a note on a closed ticket is "
        f"not shown."
    )


def seed_process_record(session_id: str, process_key: str) -> bool:
    """Give a Claude Code process with no record one (SIMP-D2-211): a tab that
    was open before records existed has none, so its next /clear would take the
    setting. Seeded with the project of this session's SessionStart stamp (""
    when it names none); an existing row is never changed. Returns True when
    the seed was attempted for a stamped session (seeded or the row already
    there), False when the session has no stamp yet (nothing seeded; tried
    again at the next prompt). Raises on a failed write: main() lists it as
    `process_seed`."""
    stamp = hook_state.get_state(hook_state.SESSION_HOOK, session_id)
    if not isinstance(stamp, dict) or not stamp.get("session_start"):
        return False
    project = stamp.get("project")
    if not hook_state.seed_process_record(process_key, project if isinstance(project, str) else ""):
        raise RuntimeError("hooks.db write failed")
    return True


def main() -> int:
    t0 = time.time()
    # utf-8-sig: some Windows pipe paths prepend a BOM, which json.load rejects
    data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    session_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(data.get("session_id", "unknown")))[:64]
    project_resolver.use_session(session_id)   # resolve through this session's stamp (SIMP-D1-121)
    # A Hermes (SIMP-D1-260) or Antigravity (SIMP-D1-341) session: the
    # resolver's own rule for the pinned session. Its project is its record,
    # which a switch changes mid-session, so "this session's project" below is
    # the resolver's answer, not the stamp.
    hermes = project_resolver._hermes_session() is not None
    agy = (not hermes) and (project_resolver._agy_session() is not None)
    per_session = hermes or agy
    raw_prompt = str(data.get("prompt") or data.get("user_input") or "").strip()
    is_slash = raw_prompt.startswith("/")
    prompt = "" if is_slash else raw_prompt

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
    # User-turn boundary for quick_loop_guard (SIMP-D2-304): any non-empty real
    # user prompt (never task-notification, harness-prompt, or slash command)
    # resets Quick-mode same-check failure streaks via latest_evidence_id.
    if raw_prompt and not is_slash:
        hook_state.set_state(
            hook_state.TURN_HOOK,
            session_id,
            {
                "turn": state["prompts"],
                "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "evidence_id": hook_state.latest_evidence_id(session_id),
            },
        )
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
    # This Claude Code process's key for its record (SIMP-D2-211), computed once:
    # the seed below uses it, and the checks run where it is in scope.
    process_key = hook_state.process_key(session_id)
    if process_key and not per_session and not state.get("process_seeded"):
        try:
            if seed_process_record(session_id, process_key):
                state["process_seeded"] = True
        except Exception as e:
            errors.append(("process_seed", type(e).__name__))
    active = None
    stamped = None
    try:
        stamped = stamped_project(session_id)
    except Exception as e:
        errors.append(("setting_drift", type(e).__name__))
    try:
        active = project_resolver.get_active_project()
        project = active["name"] if active else None
    except Exception:
        project = None
    if per_session:
        stamped = project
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
        ("distiller", lambda: check_distiller(state)),
        ("sweep", lambda: check_sweep(state)),
        ("file_sweep", lambda: check_file_sweep(state)),
        ("substitution", lambda: check_substitution(last_mem_global, state) if last_mem_global else ""),
        ("reframe", lambda: check_reframe(state)),
        ("ref_drift", lambda: check_ref_drift(state, active, session_id)),
        ("ref_unread", lambda: check_ref_unread(session_id, state)),
        ("branch_drift", lambda: check_branch_drift(state, stamped, hermes, agy)),
        ("setting_drift", lambda: check_setting_drift(state, stamped, process_key, hermes, agy)),
        ("setting_invalid", lambda: check_setting_invalid(state)),
        ("preference", lambda: check_preference(prompt, last_mem_global, state, reasons)),
        ("delegation", lambda: check_delegation(session_id, state, reasons)),
        ("clear_due", lambda: check_clear_due(session_id, data.get("transcript_path"), state, reasons)),
    ):
        try:
            msg = check()
            if msg:
                demands.append((name, msg))
        except Exception as e:  # each check fails open independently — but visibly
            errors.append((name, type(e).__name__))

    # The mode word (SIMP-D2-207): not a demand, its own marker and context line.
    mode = None
    try:
        mode = check_mode(session_id, prompt)
    except Exception as e:
        errors.append(("mode", type(e).__name__))

    # Memory Audit toggle (SIMP-D2-285): not a demand, its own marker and context line.
    audit_toggle = None
    try:
        audit_toggle = check_memory_audit(session_id, prompt)
    except Exception as e:
        errors.append(("memory_audit", type(e).__name__))

    # Memory Audit status (SIMP-D2-285): runs after check_memory_audit, in all modes (including Talk).
    audit_status = ""
    try:
        audit_status = check_memory_audit_status(session_id)
    except Exception as e:
        errors.append(("memory_audit_status", type(e).__name__))

    # The reading step (SIMP-D1-297): not a demand, its own context block.
    reading = None   # None: the check failed; "": Talk mode suppressed it
    try:
        reading = check_reading(session_id)
    except Exception as e:
        errors.append(("reading", type(e).__name__))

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
    if mode:
        hook_state.log_event("protocol_gate", session_id, "mode", mode[2], reason=mode[3])
    if audit_toggle:
        hook_state.log_event("protocol_gate", session_id, "memory_audit", audit_toggle[2], reason=audit_toggle[3])
    if audit_status:
        hook_state.log_event("protocol_gate", session_id, "memory_audit_status", "fired")
    if reading:
        hook_state.log_event("protocol_gate", session_id, "reading", "fired")
    elif reading == "":
        hook_state.log_event("protocol_gate", session_id, "reading", "skipped", reason="talk")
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
        if any(n == "ref_unread" for n, _ in demands):
            out["systemMessage"] += f" [ref-file-unread: {state.get('ref_unread')}]"
        if any(n == "branch_drift" for n, _ in demands):
            a, b = state.get("branch_drift", ["?", "?"])
            # The marker names the remedy and the risk (SIMP-D2-160): a user who
            # did not build the guard cannot know a restart clears it.
            if hermes or agy:
                # A Hermes (SIMP-D1-260) or Antigravity (SIMP-D1-341) session:
                # routing follows its own record.
                label = "Hermes" if hermes else "Antigravity"
                out["systemMessage"] += (
                    f" [branch-drift: session started on {a}, now on {b}; the brain code changed with the"
                    f" checkout; tickets and memory stay with this {label} session's project"
                    f" {stamped or '(no project)'}]")
            elif stamped:
                # Setting mode: routing follows the stamp, not the branch (SIMP-D1-121).
                out["systemMessage"] += (
                    f" [branch-drift: session started on {a}, now on {b} — start a new session;"
                    f" tickets and memory stay with this session's project {stamped}]")
            else:
                out["systemMessage"] += (
                    f" [branch-drift: session started on {a}, now on {b} — start a new session,"
                    f" or tickets and memory may be filed under the wrong project]")
        if any(n == "setting_drift" for n, _ in demands):
            a, b, by = (list(state.get("setting_drift") or []) + [None, None, None])[:3]
            if by == "tab":
                out["systemMessage"] += f" [setting-drift: this tab moves to {b or 'no project'} at /clear]"
            else:
                out["systemMessage"] += (
                    f" [setting-drift: session started with {a or 'no project'}, setting now"
                    f" {b or 'none'} — start a new session (/clear or a fresh session; a resumed"
                    f" session keeps its project)]")
        if any(n == "setting_invalid" for n, _ in demands):
            out["systemMessage"] += (
                f" [setting-invalid: {state.get('setting_invalid')} is not a registered project;"
                f" sessions ignore it — run simplex doctor]")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": (
                PREAMBLE + "\n".join(m for _, m in demands) + "\n</protocol-gate>"
            ),
        }
    if reading:
        # After the mode and audit blocks, before the demands (SIMP-D1-297); no marker.
        ctx = out.get("hookSpecificOutput", {}).get("additionalContext")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": reading + ("\n" + ctx if ctx else ""),
        }
    if audit_status:
        # After audit_toggle (and mode), before reading and demands (SIMP-D2-285); no marker.
        ctx = out.get("hookSpecificOutput", {}).get("additionalContext")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": audit_status + ("\n" + ctx if ctx else ""),
        }
    if audit_toggle:
        # Marker right after mode (if present) and before [protocol-gate: ...]; never inside it.
        out["systemMessage"] = (audit_toggle[0] + " " + out.get("systemMessage", "")).strip()
        ctx = out.get("hookSpecificOutput", {}).get("additionalContext")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": audit_toggle[1] + ("\n" + ctx if ctx else ""),
        }
    if mode:
        # The mode marker and line come first, before audit and demands (SIMP-D2-207).
        out["systemMessage"] = (mode[0] + " " + out.get("systemMessage", "")).strip()
        ctx = out.get("hookSpecificOutput", {}).get("additionalContext")
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": mode[1] + ("\n" + ctx if ctx else ""),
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
