"""What the brain needs in Hermes's config.yaml, as data (SIMP-D1-250, SIMP-D1-319).

The one list of the brain's Hermes wiring: doctor's Hermes checks
(doctor_checks.py) compare the config with it entry by entry, and the setup
script writes exactly it. Nothing here imports an adapter; every value is
literal, so a reader needs no knowledge of the adapters.

HOOKS: the shell-hook entries, in the order they go under each event. Hermes
v0.22.7 (agent/shell_hooks.py): `matcher` is a regex that must match the whole
tool name and counts only on pre_tool_call and post_tool_call; `fail_closed`
counts only on pre_tool_call; `timeout` defaults to 60 s. Every timeout here
lies above the adapter's own time budget and under Hermes's 30 s hook cap
(plugins.hook_callback_timeout): 25 over GUARD_BUDGET_S (20 s, bridge.py),
27 over the digest's 25 s run (DIGEST_TIMEOUT_S), RELAY_BUDGET_S (25 s),
INGEST_TIMEOUT (25 s) and DOCTOR_TIMEOUT (20 s), 20 over a 15 s brain-script
run. Only the push and pip guards fail closed (their adapters block a parsed push or install when out of
time; a hook Hermes kills must block too).

SETTINGS: every other key the brain needs, as (dotted key, value, merge):
- "set": the key holds exactly this value;
- "contains": the key is a list holding exactly this item (Hermes reads
  plugins.enabled only as a list, names as they are: a lone string or any other
  form enables nothing); other items stay;
- "contains_path": the key is a list, or a lone string (Hermes's
  _config_str_list, skills.trusted_project_dirs), holding this folder once
  expanded and resolved; other items stay;
- "lacks": the key, when it is a list, does not hold this item; a missing key
  is fine (plugins.disabled, Hermes's deny-list, wins over plugins.enabled;
  `hermes plugins enable simplex` takes the name out of it and puts it in);
- "at_least": the key is a number no smaller than this.
The value REPO_ROOT stands for the brain checkout's root folder; settings()
puts the real one in.

DEVELOP_HOOKS: every hook script registered in .claude/settings.json,
by path, with the adapter that covers it under Hermes, or None and why not.

PLUGIN_NAME is the delegation plugin's folder name under $HERMES_HOME/plugins/;
PLUGIN_DIR is the folder it links to.

WIDGETS: the Hermes TUI widget files the brain ships (SIMP-D1-305), each a file
in WIDGET_DIR that the setup script links into $HERMES_HOME/WIDGET_HOME/ under
the same name. The TUI lists that folder by name and imports each *.mjs, so a
link loads like a file; its folder watcher does not see a change behind a
link, which shows after a TUI restart.
"""
from collections import namedtuple
from pathlib import Path

ADAPTER_DIR = Path("src") / "utils" / "agent_skills" / "hermes_bridge"   # under the repo root

Hook = namedtuple("Hook", "event adapter matcher timeout fail_closed")
Setting = namedtuple("Setting", "key value merge")

EDIT_TOOLS = "write_file|patch|execute_code|mcp__.*"   # the ticket gate: file edits; the gate decides which MCP tools edit
TERMINAL = "terminal"
QUICK_LOOP_TOOLS = "terminal|write_file|patch|execute_code|mcp__.*"   # mutations + check runs; read_file/search_files stay open
# every Hermes tool that can name a local path (private_data_guard_adapter.CLAUDE_CALLS)
PRIVATE_TOOLS = ("terminal|process_manage|execute_code|browser_exec|browser_cdp|read_file|write_file|patch|search_files|"
                 "vision_analyze|video_analyze|image_generate|video_generate|delegate_task|text_to_speech|"
                 "cronjob_manage|desktop_project|desktop_preview")

HOOKS = (
    Hook("pre_llm_call", "session_digest_adapter.py", None, 27, False),
    Hook("pre_llm_call", "protocol_gate_adapter.py", None, 20, False),
    Hook("pre_llm_call", "memory_recall_adapter.py", None, 20, False),
    Hook("pre_llm_call", "project_relay_adapter.py", None, 27, False),
    Hook("pre_tool_call", "private_data_guard_adapter.py", PRIVATE_TOOLS, 25, False),   # first (SIMP-D1-271)
    Hook("pre_tool_call", "ticket_gate_adapter.py", EDIT_TOOLS, 25, False),
    Hook("pre_tool_call", "quick_loop_guard_adapter.py", QUICK_LOOP_TOOLS, 25, False),
    Hook("pre_tool_call", "push_guard_adapter.py", TERMINAL, 25, True),
    Hook("pre_tool_call", "pip_guard_adapter.py", TERMINAL, 25, True),
    Hook("pre_tool_call", "delegate_adapter.py", "delegate_task", 25, False),
    Hook("pre_tool_call", "write_boundary_adapter.py", "write_file|patch", 25, False),
    Hook("pre_tool_call", "rule_guard_adapter.py", "terminal|write_file|patch", 25, False),
    Hook("pre_tool_call", "project_relay_adapter.py", None, 27, False),
    # terminal too: its result's cwd is the session folder the guards judge in (bridge.remember_cwd)
    Hook("post_tool_call", "evidence_capture_adapter.py", "write_file|patch|execute_code|terminal|read_file|mcp__.*",
         20, False),
    Hook("post_tool_call", "project_relay_adapter.py", None, 27, False),
    Hook("pre_verify", "verify_gate_adapter.py", None, 20, False),
    Hook("pre_verify", "project_relay_adapter.py", None, 27, False),
    Hook("subagent_stop", "project_relay_adapter.py", None, 27, False),
    Hook("on_session_end", "ingest_adapter.py", None, 27, False),
    Hook("on_session_end", "doctor_stop_adapter.py", None, 27, False),
)

REPO_ROOT = "<repo root>"   # SETTINGS' stand-in for the checkout's root folder
SPILL_MAX_CHARS = 20000     # hooks.output_spill.max_chars, and the bridge's own cut of a hook's context

SETTINGS = (
    Setting("hooks_auto_accept", True, "set"),                    # hooks run without a consent prompt
    Setting("skills.trusted_project_dirs", REPO_ROOT, "contains_path"),  # Hermes loads the repo's .hermes/skills/
    Setting("skills.project_discovery", True, "set"),
    Setting("context_file_max_chars", 100000, "at_least"),        # the whole AGENTS.md (75,150 characters)
    Setting("hooks.output_spill.max_chars", SPILL_MAX_CHARS, "at_least"),   # a hook's context up to this is not spilled to a file
    Setting("plugins.enabled", "simplex", "contains"),            # the delegation provider (hermes_bridge/delegation/)
    Setting("plugins.disabled", "simplex", "lacks"),              # the deny-list wins over plugins.enabled
    Setting("delegation.backend", "simplex", "set"),
)

DEVELOP_HOOKS = {
    "src/utils/agent_skills/memory/session_digest.py": ("session_digest_adapter.py", ""),
    "src/utils/agent_skills/memory/protocol_gate.py": ("protocol_gate_adapter.py", ""),
    "src/utils/agent_skills/memory/memory_recall.py": ("memory_recall_adapter.py", ""),
    "src/utils/agent_skills/project_relay/claude_code.py": ("project_relay_adapter.py", ""),
    "src/utils/agent_skills/tickets/pretooluse_gate.py": ("ticket_gate_adapter.py", ""),
    "src/utils/agent_skills/push_guard.py": ("push_guard_adapter.py", ""),
    "src/utils/agent_skills/pip_guard.py": ("pip_guard_adapter.py", ""),
    "src/utils/agent_skills/rm_guard.py": (
        None, "Hermes's approval flow does not stall delegated subagents, and pre_tool_call blocks first"),
    "src/utils/agent_skills/agent_guard.py": (
        "delegate_adapter.py",
        "launch rules and log in delegate_adapter.py; scratch-root Write/patch boundary in write_boundary_adapter.py; "
        "Skill and report-name rules have no Hermes twin"),
    "src/utils/agent_skills/rule_guard.py": (
        "rule_guard_adapter.py", "a launch is judged by delegate_adapter.py"),
    "src/utils/agent_skills/private_data_guard.py": ("private_data_guard_adapter.py", ""),
    "src/utils/agent_skills/quick_loop_guard.py": ("quick_loop_guard_adapter.py", ""),
    "src/utils/agent_skills/evidence_capture.py": ("evidence_capture_adapter.py", ""),
    "src/utils/agent_skills/verification_stop.py": ("verify_gate_adapter.py", ""),
    "src/utils/agent_skills/conversation/conversation_ingest.py": ("ingest_adapter.py", ""),
    "src/utils/agent_skills/doctor_stop.py": ("doctor_stop_adapter.py", ""),
}


PLUGIN_NAME = "simplex"
PLUGIN_DIR = ADAPTER_DIR / "delegation"   # under the repo root: the plugin.yaml Hermes discovers

WIDGET_HOME = "tui-widgets"               # under $HERMES_HOME: the Hermes TUI loads every *.mjs there
WIDGET_DIR = ADAPTER_DIR / "tui_widgets"  # under the repo root
WIDGETS = ("simplex.mjs",)                # the brain's statusline, docked in the TUI (SIMP-D1-258)


def adapter_path(repo_root, adapter: str) -> Path:
    """The adapter's file in the checkout at `repo_root`."""
    return Path(repo_root) / ADAPTER_DIR / adapter


def settings(repo_root) -> tuple:
    """SETTINGS with REPO_ROOT replaced by `repo_root` (as a string)."""
    return tuple(s._replace(value=str(repo_root)) if s.value == REPO_ROOT else s for s in SETTINGS)


def hook_entry(hook: Hook, command: str) -> dict:
    """The config.yaml mapping of one HOOKS entry, given its command line;
    `matcher` and `fail_closed` only when they count."""
    entry = {"command": command}
    if hook.matcher is not None:
        entry["matcher"] = hook.matcher
    entry["timeout"] = hook.timeout
    if hook.fail_closed:
        entry["fail_closed"] = True
    return entry
