"""The brain's Hermes wiring list and Hermes's home folder (SIMP-D1-250).

hermes_bridge/wiring.py is the one list of what the brain needs in Hermes's
config.yaml; hermes_bridge/hermes_home.py the one lookup of Hermes's home, used
by the bridge, doctor's Hermes checks and the Hermes ingest."""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIDGE_DIR = REPO / "src" / "utils" / "agent_skills" / "hermes_bridge"
sys.path.insert(0, str(BRIDGE_DIR))
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills" / "conversation"))

import bridge  # noqa: E402
import doctor_stop_adapter  # noqa: E402
import hermes_home as hh  # noqa: E402
import hermes_ingest  # noqa: E402
import ingest_adapter  # noqa: E402
import project_relay_adapter  # noqa: E402
import session_digest_adapter  # noqa: E402
import wiring  # noqa: E402
from hermes_bridge import doctor_checks  # noqa: E402

UNKNOWN_USER = "simp_no_such_user_d1250"
TOOL_EVENTS = {"pre_tool_call", "post_tool_call"}


def _no_such_user():
    """No account UNKNOWN_USER here (POSIX only: Windows guesses ~user beside the home)."""
    try:
        import pwd
        pwd.getpwnam(UNKNOWN_USER)
    except KeyError:
        return True
    except ImportError:
        return False
    return False


# ── wiring.py ────────────────────────────────────────────────────────────────

def test_every_adapter_named_is_in_hermes_bridge():
    named = {h.adapter for h in wiring.HOOKS}
    named |= {adapter for adapter, _ in wiring.DEVELOP_HOOKS.values() if adapter}
    missing = sorted(a for a in named if not (BRIDGE_DIR / a).is_file())
    assert missing == []
    assert all(wiring.adapter_path(REPO, a) == BRIDGE_DIR / a for a in named)


def test_develop_hooks_name_real_scripts_and_cover_them_with_listed_adapters():
    listed = {h.adapter for h in wiring.HOOKS}
    for script, (adapter, reason) in wiring.DEVELOP_HOOKS.items():
        assert (REPO / script).is_file(), script
        if adapter is None:
            assert reason.strip(), f"{script}: no adapter and no reason"
        else:
            assert adapter in listed, f"{script}: {adapter} is not in HOOKS"
    assert wiring.DEVELOP_HOOKS["src/utils/agent_skills/rm_guard.py"][0] is None


def test_doctor_stop_is_wired_once_after_the_ingest_and_covers_develops_script():
    end = [h for h in wiring.HOOKS if h.event == "on_session_end"]
    assert [h.adapter for h in end] == ["ingest_adapter.py", "doctor_stop_adapter.py"]
    assert [h for h in wiring.HOOKS if h.adapter == "doctor_stop_adapter.py"] == [
        wiring.Hook("on_session_end", "doctor_stop_adapter.py", None, 27, False)]
    adapter, _ = wiring.DEVELOP_HOOKS["src/utils/agent_skills/doctor_stop.py"]
    assert adapter == "doctor_stop_adapter.py" and adapter in {h.adapter for h in wiring.HOOKS}


def test_pre_llm_call_order():
    assert [h.adapter for h in wiring.HOOKS if h.event == "pre_llm_call"] == [
        "session_digest_adapter.py", "protocol_gate_adapter.py", "memory_recall_adapter.py",
        "project_relay_adapter.py"]


def test_the_private_data_guard_is_the_first_pre_tool_call_entry():
    first = next(h for h in wiring.HOOKS if h.event == "pre_tool_call")
    assert first == wiring.Hook("pre_tool_call", "private_data_guard_adapter.py", wiring.PRIVATE_TOOLS, 25, False)


def test_one_entry_per_event_and_adapter():
    keys = [(h.event, h.adapter) for h in wiring.HOOKS]
    assert len(keys) == len(set(keys))


def test_the_relay_is_on_every_event_it_serves_with_no_matcher():
    relay = [h for h in wiring.HOOKS if h.adapter == "project_relay_adapter.py"]
    assert {h.event for h in relay} == set(project_relay_adapter.EVENTS)
    assert all(h.matcher is None for h in relay)


def test_matchers_only_on_tool_events_and_fail_closed_only_for_push_and_pip():
    assert all(h.matcher is None for h in wiring.HOOKS if h.event not in TOOL_EVENTS)
    assert {h.adapter for h in wiring.HOOKS if h.fail_closed} == {"push_guard_adapter.py", "pip_guard_adapter.py"}
    assert all(h.event == "pre_tool_call" for h in wiring.HOOKS if h.fail_closed)


@pytest.mark.parametrize("adapter, tool, fires", [
    ("ticket_gate_adapter.py", "write_file", True),
    ("ticket_gate_adapter.py", "patch", True),
    ("ticket_gate_adapter.py", "execute_code", True),
    ("ticket_gate_adapter.py", "mcp__srv__save", True),     # the gate decides which MCP tools edit
    ("ticket_gate_adapter.py", "read_file", False),
    ("ticket_gate_adapter.py", "terminal", False),
    ("push_guard_adapter.py", "terminal", True),
    ("push_guard_adapter.py", "terminal_x", False),
    ("pip_guard_adapter.py", "terminal", True),
    ("delegate_adapter.py", "delegate_task", True),
    ("write_boundary_adapter.py", "write_file", True),
    ("write_boundary_adapter.py", "patch", True),
    ("write_boundary_adapter.py", "read_file", False),
    ("write_boundary_adapter.py", "terminal", False),
    ("rule_guard_adapter.py", "terminal", True),
    ("rule_guard_adapter.py", "write_file", True),
    ("rule_guard_adapter.py", "patch", True),
    ("rule_guard_adapter.py", "delegate_task", False),        # delegate_adapter asks for a launch
    ("rule_guard_adapter.py", "read_file", False),            # the way out
    ("quick_loop_guard_adapter.py", "terminal", True),
    ("quick_loop_guard_adapter.py", "write_file", True),
    ("quick_loop_guard_adapter.py", "patch", True),
    ("quick_loop_guard_adapter.py", "execute_code", True),
    ("quick_loop_guard_adapter.py", "mcp__srv__save", True),
    ("quick_loop_guard_adapter.py", "read_file", False),
    ("quick_loop_guard_adapter.py", "search_files", False),
    ("private_data_guard_adapter.py", "search_files", True),
    ("private_data_guard_adapter.py", "web_search", False),
    ("delegate_adapter.py", "terminal", False),
    ("evidence_capture_adapter.py", "terminal", True),        # the guards' folder record
    ("evidence_capture_adapter.py", "read_file", True),
    ("evidence_capture_adapter.py", "write_file", True),
    ("evidence_capture_adapter.py", "mcp__srv__save", True),
    ("evidence_capture_adapter.py", "web_search", False),
])
def test_matchers_fire_as_hermes_matches_them(adapter, tool, fires):
    """Hermes matches the whole tool name (re.fullmatch, agent/shell_hooks.py)."""
    import re
    (hook,) = [h for h in wiring.HOOKS if h.adapter == adapter and h.event in TOOL_EVENTS]
    assert (re.fullmatch(hook.matcher, tool) is not None) is fires


def test_every_timeout_lies_above_its_adapters_budget_and_under_hermess_cap():
    budgets = {
        "session_digest_adapter.py": session_digest_adapter.DIGEST_TIMEOUT_S,
        "protocol_gate_adapter.py": 15, "memory_recall_adapter.py": 15,       # run_script(timeout=15)
        "verify_gate_adapter.py": 15, "evidence_capture_adapter.py": 15,
        "project_relay_adapter.py": project_relay_adapter.RELAY_BUDGET_S,
        "ticket_gate_adapter.py": bridge.GUARD_BUDGET_S, "push_guard_adapter.py": bridge.GUARD_BUDGET_S,
        "rule_guard_adapter.py": bridge.GUARD_BUDGET_S, "private_data_guard_adapter.py": bridge.GUARD_BUDGET_S,
        "quick_loop_guard_adapter.py": bridge.GUARD_BUDGET_S,
        "pip_guard_adapter.py": bridge.GUARD_BUDGET_S, "delegate_adapter.py": bridge.GUARD_BUDGET_S,
        "write_boundary_adapter.py": bridge.GUARD_BUDGET_S,
        "ingest_adapter.py": ingest_adapter.INGEST_TIMEOUT,
        "doctor_stop_adapter.py": doctor_stop_adapter.DOCTOR_TIMEOUT,
    }
    assert {h.adapter for h in wiring.HOOKS} == set(budgets)
    for hook in wiring.HOOKS:
        assert isinstance(hook.timeout, int)
        assert budgets[hook.adapter] < hook.timeout < 30, hook


def test_settings_take_the_repo_root_as_a_parameter(tmp_path):
    assert str(REPO) not in repr(wiring.SETTINGS)
    made = dict((s.key, (s.value, s.merge)) for s in wiring.settings(tmp_path / "brain"))
    assert made == {
        "hooks_auto_accept": (True, "set"),
        "skills.trusted_project_dirs": (str(tmp_path / "brain"), "contains_path"),
        "skills.project_discovery": (True, "set"),
        "context_file_max_chars": (100000, "at_least"),
        "hooks.output_spill.max_chars": (20000, "at_least"),
        "plugins.enabled": ("simplex", "contains"),
        "plugins.disabled": ("simplex", "lacks"),
        "delegation.backend": ("simplex", "set"),
    }
    assert {s.merge for s in wiring.SETTINGS} <= {"set", "contains", "contains_path", "lacks", "at_least"}


def test_hook_entry_writes_matcher_and_fail_closed_only_when_they_count():
    push = next(h for h in wiring.HOOKS if h.adapter == "push_guard_adapter.py")
    digest = next(h for h in wiring.HOOKS if h.adapter == "session_digest_adapter.py")
    assert wiring.hook_entry(push, "py push.py") == {"command": "py push.py", "matcher": "terminal",
                                                     "timeout": 25, "fail_closed": True}
    assert wiring.hook_entry(digest, "py d.py") == {"command": "py d.py", "timeout": 27}


# ── hermes_home() ────────────────────────────────────────────────────────────

@pytest.fixture
def home(tmp_path, monkeypatch):
    """A temp user home (HOME and USERPROFILE), no HERMES_HOME, no suffix, no LOCALAPPDATA."""
    user = tmp_path / "user"
    user.mkdir()
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    for name in ("HERMES_HOME", "HERMES_DATA_DIR_SUFFIX", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)
    return user


@pytest.mark.skipif(sys.platform == "win32", reason="the POSIX default")
def test_hermes_home_posix_default(home, monkeypatch):
    assert hh.hermes_home_status() == (home / ".hermes", "")
    monkeypatch.setenv("HERMES_DATA_DIR_SUFFIX", "-work")
    assert hh.hermes_home() == home / ".hermes-work"
    monkeypatch.setenv("HERMES_HOME", "   ")                        # blank = unset
    assert hh.hermes_home() == home / ".hermes-work"


def test_hermes_home_strips_and_expands(home, tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", f"  {tmp_path / 'h'}\n")
    assert hh.hermes_home_status() == (tmp_path / "h", "")
    monkeypatch.setenv("HERMES_HOME", " ~/hh ")
    assert hh.hermes_home() == home / "hh"
    monkeypatch.setenv("SIMP_HERMES_BASE", str(tmp_path / "base"))
    monkeypatch.setenv("HERMES_HOME", "${SIMP_HERMES_BASE}/h2")
    assert hh.hermes_home() == tmp_path / "base" / "h2"
    monkeypatch.setenv("HERMES_HOME", "$SIMP_HERMES_BASE/h3")
    assert hh.hermes_home() == tmp_path / "base" / "h3"


@pytest.mark.skipif(sys.platform == "win32" or not _no_such_user(), reason="POSIX ~user lookup")
def test_hermes_home_unknown_user_falls_back_and_says_so(home, monkeypatch):
    """SIMP-D1-250 F1: an unknown ~user never raises; the default, with the reason."""
    monkeypatch.setenv("HERMES_HOME", f" ~{UNKNOWN_USER}/hermes ")
    path, problem = hh.hermes_home_status()
    assert path == home / ".hermes"
    assert f"~{UNKNOWN_USER}/hermes" in problem and "platform default" in problem


def test_hermes_home_relative_values_are_kept_and_said(home, monkeypatch):
    """Hermes follows a relative HERMES_HOME in its working folder, where its hooks run."""
    for value in ("relative/hermes", "$SIMP_NO_SUCH_VAR_D1250/hermes"):
        monkeypatch.setenv("HERMES_HOME", value)
        path, problem = hh.hermes_home_status(platform="linux")
        assert path == Path(value) and "not an absolute folder" in problem, value


def test_hermes_home_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no home")
    monkeypatch.setenv("HERMES_HOME", "~/x")
    monkeypatch.setattr(hh.os.path, "expanduser", boom)
    path, problem = hh.hermes_home_status()
    assert isinstance(path, Path) and problem


def test_hermes_home_win32(home, tmp_path, monkeypatch):
    """%LOCALAPPDATA%\\hermes plus the suffix; ~/AppData/Local when LOCALAPPDATA is unset or blank."""
    monkeypatch.setenv("LOCALAPPDATA", f" {tmp_path / 'local'} ")
    assert hh.hermes_home_status(platform="win32") == (tmp_path / "local" / "hermes", "")
    monkeypatch.setenv("HERMES_DATA_DIR_SUFFIX", "-b")
    assert hh.hermes_home(platform="win32") == tmp_path / "local" / "hermes-b"
    monkeypatch.setenv("LOCALAPPDATA", "  ")
    assert hh.hermes_home(platform="win32") == home / "AppData" / "Local" / "hermes-b"
    monkeypatch.setenv("HERMES_HOME", f" {tmp_path / 'set'} ")       # HERMES_HOME still wins
    assert hh.hermes_home(platform="win32") == tmp_path / "set"


# ── the three callers ────────────────────────────────────────────────────────

def test_the_bridge_doctor_and_ingest_use_hermes_home(home, monkeypatch):
    """The suffix and a ~ in HERMES_HOME are only Hermes's way: each caller follows them."""
    monkeypatch.setenv("HERMES_DATA_DIR_SUFFIX", "-t")
    want = hh.hermes_home()
    assert want.name == (".hermes-t" if sys.platform != "win32" else "hermes-t")
    assert bridge._hermes_state_db() == want / "state.db"
    assert doctor_checks._hermes_config_path() == want / "config.yaml"
    assert hermes_ingest.hermes_db_path() == want / "state.db"
    monkeypatch.setenv("HERMES_HOME", " ~/hh ")
    assert bridge._hermes_state_db() == home / "hh" / "state.db"
    assert doctor_checks._hermes_config_path() == home / "hh" / "config.yaml"
    assert hermes_ingest.hermes_db_path() == home / "hh" / "state.db"


@pytest.mark.skipif(sys.platform == "win32" or not _no_such_user(), reason="POSIX ~user lookup")
def test_an_unknown_user_in_hermes_home_breaks_no_caller(home, monkeypatch):
    """SIMP-D1-250 F1: bridge._hermes_state_db raised RuntimeError on ~unknownuser, so
    every guard that reads the session chain exited unjudged."""
    monkeypatch.setenv("HERMES_HOME", f"~{UNKNOWN_USER}")
    assert bridge._hermes_state_db() == home / ".hermes" / "state.db"
    assert bridge._session_chain("sid-1") == [("sid-1", None)]
    assert doctor_checks._hermes_config_path() == home / ".hermes" / "config.yaml"
    assert hermes_ingest.hermes_db_path() == home / ".hermes" / "state.db"

