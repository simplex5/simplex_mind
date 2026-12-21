"""Hermes pre_tool_call adapter for delegate_task: the agent guard's launch rules
and launch log, and each role's instructions in front of its task (SIMP-D1-249).

Under Claude Code agent_guard.py (PreToolUse on Agent) refuses a sized agent
whose work ticket has no size or one the variant does not serve, refuses a
prototyper on a ticket with no fast mark, and logs each launch to hooks.db
`agent_launches` (`simplex agents`). Here the same rules run on each task of a
delegate_task call, with agent_guard's own functions (imported, never copied):
- a task's role is its `agent` task parameter (the `simplex` delegation
  provider, hermes_bridge/delegation/); its definition is its role file
  (hermes_bridge/roles.py), every role file loaded so a size's expected variant
  is chosen among all of them;
- the work ticket is the first id in the task's `goal`, else its `context`
  (agent_guard's description, then prompt), read before anything is added;
- a role rule_guard would refuse this session (its rule file is unread; never in a
  delegated child) is refused too, reason `rule-guard:<ids>` (SIMP-D1-271);
- any task refused -> the whole call is blocked with agent_guard's marker and
  message (each refused task named by its Hermes index when there are several);
- else every task naming a role gets `[role: <name>]\\n<the role's body>` in
  front of its own context (Hermes passes a child only its task's text) and the
  answer is {"action": "modify", "args": <the whole tool input>}, `tasks` a
  list (Hermes merges modify args shallowly; a JSON-string `tasks` comes back as
  the list it holds).
One agent_launches row per task, written after the answer is printed: the role
(`default` with none), the ticket ids its goal and context name, the role
file's model and effort, outcome `launched` when the task will run, `refused`
when it will not (refused here, a role the provider refuses, or a call another
task's refusal blocked).

Hermes facts (v0.22.7): the handler takes no top-level `agent`
(tools/delegate_tool.py:924-930), and the legacy single-task form becomes
{goal, context, role} (tools/delegate_tool_tasks.py:88-91): a top-level
`agent` never reaches the provider, in any form, so its tasks would run on the
default route with no role. A call that carries one is therefore blocked,
naming where `agent` goes (TOP_LEVEL_AGENT_MESSAGE), every task logged
`refused` / `single-form-agent` (the single form) or `tasks-form-agent` (a
`tasks` list or JSON string). A single form without `agent` is a `default`
launch. `action` list/steer/stop starts no child and is passed through with no
row.

Fails open, queuing `[agent-guard degraded: <error>: run doctor.py]` for the
next prompt: an error of the whole call (an import) lets it through unchanged;
a role file that raises lets its task through as sent; a ticket lookup that
fails or finds the budget spent lets its task through with the role added; a
failure to ask rule_guard (an error, no time left, an unreadable hooks.db) lets
it through too, with rule_guard's own degraded marker. A
refusal already decided for another task stands. Everything fits
bridge.GUARD_BUDGET_S, so the printed answer is never lost to the hook's
timeout: each lookup starts only with bridge.GUARD_MIN_START_S left (a lookup
waits at most agent_guard.DB_TIMEOUT_S on a lock), each row (one hooks.db
write) only with LOG_MIN_S left, each degraded marker (two writes, queued after
the rows) only with MARKER_MIN_S left. What has no time left is not written.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import (REPO_ROOT, Budget, OutOfTime, _state_session, brain_module, emit_block,
                    ensure_project_record, extra, hook_state, queue_marker_once, read_payload, session_id, tool_input)
from guard_calls import (ASK_MIN_S, RULE_DEGRADED, RULE_OUT_OF_TIME, UNREADABLE_NAME, child_type, read_first,
                         record_unreadable)

TOOL = "delegate_task"
ROLE_PARAMETER = "agent"           # the simplex provider's task parameter (delegation/__init__.py)
DEFAULT_TYPE = "default"           # the agent type logged for a task that names no role
CONTROL_ACTIONS = ("list", "steer", "stop")
GUARD_HEAD = "Agent guard (SIMP-D1-079): "   # agent_guard._deny's reason prefix
DEGRADED = "[agent-guard degraded: {name}: run doctor.py]"
LOG_MIN_S = 5   # a hooks.db write may wait this long on a lock (hook_state busy_timeout)
MARKER_MIN_S = 2 * LOG_MIN_S   # queue_marker_once: two writes (the reported list, the queue)
TOP_LEVEL_AGENT_REASONS = {"single": "single-form-agent", "list": "tasks-form-agent",
                           "string": "tasks-form-agent"}
TOP_LEVEL_AGENT_MESSAGE = (
    "Hermes ignores a top-level `agent`, so '{agent}' would not run and its size would not be "
    "checked. Put `agent` inside each task instead: "
    'tasks: [{{"goal": "...", "context": "...", "agent": "{agent}"}}], the work ticket\'s id '
    "first in the goal.")


def read_tasks(args: dict):
    """(form, tasks) as Hermes reads them (delegate_tool_tasks._normalize_task_list):
    'list' (a non-empty list), 'string' (a JSON string holding a non-empty array, that
    list), 'unparsable' (any other string: Hermes refuses the call), 'single' (no batch,
    an empty array included: the top-level goal as one task) or 'none' (nothing to spawn)."""
    tasks = args.get("tasks")
    if isinstance(tasks, str):
        try:
            parsed = json.loads(tasks.strip())
        except ValueError:
            return "unparsable", None
        if not isinstance(parsed, list):
            return "unparsable", None
        if parsed:
            return "string", parsed
        tasks = parsed   # "[]": Hermes drops an empty batch and runs the goal
    if isinstance(tasks, list) and tasks:
        return "list", tasks
    goal = args.get("goal")
    if isinstance(goal, str) and goal.strip():
        return "single", [{"goal": goal, "context": args.get("context")}]
    return "none", []


def top_level_refusal(args: dict, form: str):
    """The call's refusal, (agent, reason, message), when it carries a top-level `agent`
    (Hermes drops it in every form); None when it carries none, or spawns nothing."""
    agent = args.get(ROLE_PARAMETER)
    if agent is None or form not in TOP_LEVEL_AGENT_REASONS:
        return None
    name = _text(agent)[:80] or "(empty)"
    return name, TOP_LEVEL_AGENT_REASONS[form], TOP_LEVEL_AGENT_MESSAGE.format(agent=name)


def _text(value) -> str:
    return "" if value is None else str(value)


def role_context(name: str, body: str, context) -> str:
    """A role-named task's context: the role line and body, then the task's own context."""
    own = _text(context)
    return f"[role: {name}]\n{body}" + (f"\n\n{own}" if own else "")


def definitions(roles) -> dict:
    """agent_guard's definitions from every role file that loads: `source: project`
    (a brain definition, so size_variant treats <base>-s/-m/-l as sized), model and
    effort from load_role (parse_definition reads `effort`, the role files say
    `reasoning_effort`)."""
    found = {}
    for name in roles.role_names(REPO_ROOT):
        try:
            role = roles.load_role(REPO_ROOT, name)
        except Exception:   # left out, as agent_guard leaves out a file it cannot read
            continue
        if role is not None:
            found[name] = {"name": name, "tools": [], "model": role["model"] or None,
                           "effort": role["reasoning_effort"] or None, "path": role["path"],
                           "source": "project"}
    return found


def decide(guard, name: str, defs: dict, launch: dict, budget: Budget):
    """agent_guard's size and fast rules for one role-named task, as decide_launch
    applies them: None when it passes, else (reason, message). A lookup starts only
    with time left (OutOfTime otherwise)."""
    def timed(lookup):
        def read(tid):
            if budget.timeout(guard.DB_TIMEOUT_S) is None:
                raise OutOfTime(f"the ticket lookup of {tid}")
            return lookup(tid)
        return read

    refused = None
    variant = guard.size_variant(name, defs.get(name))
    if variant:
        refused = guard.decide_size(name, variant, launch, defs, timed(guard.ticket_size))
    if name in guard.FAST_AGENTS:
        refused = guard.decide_fast(name, launch, timed(guard.ticket_fast)) or refused
    return refused


def unread_rules(data: dict, name: str, budget: Budget, degraded: list):
    """rule_guard's refusal of this launch, (reason, message), as agent_guard's
    _rule_guard_refusal asks for it; None when it passes, when a delegated child launches
    or with no session id. When the question cannot be asked (an error, no time left, an
    unreadable hooks.db) it is None too, with rule_guard's marker added to `degraded`."""
    try:
        if not data.get("session_id"):
            return None
        rules = brain_module("rule_guard")
        if rules is None:
            raise ImportError("rule_guard")
        call = {"subagent_type": name}
        covered = rules.matched_rules("Agent", call, ".", rules._REPO_ROOT)
        if not covered:
            return None
        if not _time_to_write(budget, ASK_MIN_S):
            degraded.append(RULE_OUT_OF_TIME)
            return None
        unread = rules.unread_rule_files(data["session_id"], "Agent", call, child_type(data), data.get("cwd"))
        if not unread:
            return None
        if record_unreadable(rules, session_id(data), covered):
            degraded.append(RULE_DEGRADED.format(name=UNREADABLE_NAME))
            return None
        return "rule-guard:" + ",".join(rules.rule_ids(unread)), read_first(unread, rules._REPO_ROOT, "launch")
    except Exception as e:
        degraded.append(RULE_DEGRADED.format(name=type(e).__name__))
    return None


def _degrade(row: dict, degraded: list, error: Exception) -> None:
    """A task let through on an error of the adapter's own: its reason and marker."""
    label = "OutOfTime" if isinstance(error, OutOfTime) else type(error).__name__
    row["reason"] = f"degraded:{label}"
    degraded.append(DEGRADED.format(name=label))


def guard_call(data: dict, budget: Budget) -> int:
    """Answer one pre_tool_call payload (any tool) and log its tasks."""
    if (data.get("tool_name") or "") != TOOL:
        return 0
    args = tool_input(data)
    if str(args.get("action") or "").strip().lower() in CONTROL_ACTIONS:
        return 0   # live control of running children: nothing is spawned
    sid = session_id(data)
    form, tasks = read_tasks(args)
    rows = []   # one dict per task: agent_type, outcome, reason, goal, context, model, effort

    if form == "unparsable":
        rows.append({"agent_type": DEFAULT_TYPE, "outcome": "refused", "reason": "tasks-unparsable",
                     "goal": "", "context": _text(args.get("tasks"))})
        return _log(data, sid, rows, budget)

    guard = brain_module("agent_guard")
    import roles
    defs = None
    refusals, degraded, new_tasks = [], [], []
    top = top_level_refusal(args, form)
    for i, task in enumerate(tasks):
        row = {"agent_type": DEFAULT_TYPE, "outcome": "launched", "reason": "no-role",
               "goal": "", "context": ""}
        rows.append(row)
        new_tasks.append(task)
        if not isinstance(task, dict):
            row.update(outcome="refused", reason="not-an-object")   # Hermes refuses the call
            continue
        row.update(goal=_text(task.get("goal")), context=_text(task.get("context")))
        if top:   # the whole call is refused: no task's own rules run
            own = task.get(ROLE_PARAMETER) if form != "single" else None
            row.update(agent_type=top[0] if own is None else (_text(own)[:80] or "(empty)"),
                       outcome="refused", reason=top[1])
            continue
        if form == "single":
            continue
        name = task.get(ROLE_PARAMETER)
        if name is None:
            continue
        try:
            role = roles.load_role(REPO_ROOT, name)
        except Exception as e:   # fail open for this task: it goes as the model sent it
            row["agent_type"] = _text(name)[:80] or "(empty)"
            _degrade(row, degraded, e)
            continue
        if role is None:   # the provider refuses it, naming the roles that load
            row.update(agent_type=_text(name)[:80] or "(empty)", outcome="refused", reason="unknown-role")
            continue
        row.update(agent_type=name, reason="role-file", model=role["model"] or None,
                   effort=role["reasoning_effort"] or None)
        launch = {"description": row["goal"], "prompt": row["context"]}   # before the role is added
        try:
            if defs is None:
                defs = definitions(roles)
            refused = decide(guard, name, defs, launch, budget)
        except Exception as e:   # fail open on the rules (as agent_guard does); the role still goes in
            refused = _degrade(row, degraded, e)
        refused = refused or unread_rules(data, name, budget, degraded)
        if refused:
            row.update(outcome="refused", reason=refused[0])
            refusals.append((i, name, refused))
            continue
        new_tasks[-1] = {**task, "context": role_context(name, role["body"], task.get("context"))}

    if top:
        emit_block(f"[agent-guard: refused launch of '{top[0]}': {top[1]}] {GUARD_HEAD}{top[2]}")
        for row in rows:
            if row["outcome"] == "launched":
                row.update(outcome="refused", reason=top[1])
    elif refusals:
        several = len(tasks) > 1
        parts = []
        for i, name, (reason, message) in refusals:
            marker = f"[agent-guard: refused launch of '{name}': {reason}]"
            parts.append((f"Task {i} ('{name}'): " if several else "") + f"{marker} {GUARD_HEAD}{message}")
        emit_block("\n".join(parts))
        for row in rows:
            if row["outcome"] == "launched":
                row.update(outcome="refused", reason="call-refused")
    elif any(t is not o for t, o in zip(new_tasks, tasks)):
        print(json.dumps({"action": "modify", "args": {**args, "tasks": new_tasks}}))
    sys.stdout.flush()
    _log(data, sid, rows, budget, guard)
    for marker in dict.fromkeys(degraded):
        if not _time_to_write(budget, MARKER_MIN_S):
            break
        queue_marker_once(sid, marker)
    return 0


def _time_to_write(budget: Budget, needed: float = LOG_MIN_S) -> bool:
    """`needed` seconds are left, what the writes may take if each waits out a lock:
    Hermes drops an answer already printed when the process runs past the hook's timeout."""
    return (budget.timeout(needed) or 0) >= needed


def _log(data: dict, sid: str, rows: list, budget: Budget, guard=None) -> int:
    """One agent_launches row per task (hook_state.log_launch is fail-open), each
    only while a write still fits the budget (the rest are not written)."""
    guard = guard or brain_module("agent_guard")
    tool_call_id = extra(data).get("tool_call_id") or None
    for row in rows:
        if not _time_to_write(budget):
            break
        ticket = guard._tickets(row["goal"], row["context"]) if guard else None
        hook_state.log_launch(_state_session(sid), row["agent_type"], row["outcome"], reason=row["reason"],
                              ticket=ticket, model=row.get("model"), effort=row.get("effort"),
                              tool_use_id=tool_call_id, description=row["goal"] or None)
    return 0


def main() -> int:
    """guard_call, failing open: an error of its own lets the call through as the model
    sent it (an answer already printed stands) and queues the degraded marker."""
    budget = Budget()
    data = read_payload()
    ensure_project_record(data)   # inside the budget (SIMP-D1-260)
    try:
        return guard_call(data, budget)
    except Exception as e:
        try:
            if _time_to_write(budget, MARKER_MIN_S):
                queue_marker_once(session_id(data), DEGRADED.format(name=type(e).__name__))
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
