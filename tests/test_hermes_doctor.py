"""Doctor's Hermes checks on develop (SIMP-L3-004, SIMP-D1-198, SIMP-D1-246, SIMP-D1-250, SIMP-D1-319):
doctor.py keeps Claude Code's check_hooks and check_relay_registration intact and appends
check_hermes at the end of CHECKS. When Hermes is not wired in $HERMES_HOME, check_hermes
returns a single OK line ("not wired (optional)"). When any brain Hermes wiring exists (or
HERMES_HOME / config.yaml is invalid or unparseable), check_hermes returns five lines:
"hermes hooks", "hermes relay", "hermes settings", "hermes plugin", and "hermes widget"."""
import copy
import os
import sys
from pathlib import Path

import pytest
import yaml

import doctor
from hermes_bridge import doctor_checks, wiring

BRIDGE_DIR = Path(doctor_checks.__file__).resolve().parent     # this checkout's adapters
SETUP_TAIL = os.path.join("scripts", "hermes_setup.py") + " --apply"   # the remedy, with this OS's separator


def command(adapter: str, python: str = sys.executable, folder: Path = BRIDGE_DIR) -> str:
    """A hook command line: an interpreter that exists and this checkout's adapter, quoted."""
    return f'"{python}" "{Path(folder) / adapter}"'


def names(entry: dict, adapter: str) -> bool:
    match = doctor_checks._ADAPTER_RE.search(str(entry.get("command") or ""))
    return bool(match) and match.group(1) == adapter


def full_config(root) -> dict:
    """A config.yaml built from wiring.py: every HOOKS entry and every SETTINGS key."""
    config = {}
    for hook in wiring.HOOKS:
        config.setdefault("hooks", {}).setdefault(hook.event, []).append(
            wiring.hook_entry(hook, command(hook.adapter)))
    for setting in wiring.settings(root):
        if setting.merge == "lacks":
            continue
        *parents, last = setting.key.split(".")
        node = config
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = [setting.value] if setting.merge in ("contains", "contains_path") else setting.value
    return config


def problems(result: dict) -> list:
    """The entries a "not as wiring.py lists them: a; b; c" detail names, in order."""
    return result["detail"].split(": ", 1)[1].split("; ")


def drop(config: dict, event: str, adapter: str) -> dict:
    """A copy of `config` without `adapter` on `event`."""
    config = copy.deepcopy(config)
    config["hooks"][event] = [e for e in config["hooks"][event] if not names(e, adapter)]
    if not config["hooks"][event]:
        del config["hooks"][event]
    return config


def check_relay_registration(root):
    return doctor_checks.relay_line(doctor)


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """$HERMES_HOME/config.yaml in tmp; write it with cfg.write_text(...) or write(cfg, dict)."""
    home = tmp_path / "hermes-home"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    return home / "config.yaml"


def write(cfg, config: dict):
    cfg.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def lines(root):
    """{name: result} of hermes_lines (hermes hooks + hermes settings)."""
    return {r["name"]: r for r in doctor_checks.hermes_lines(doctor, root)}


# ── optional check_hermes in doctor.CHECKS ───────────────────────────────────

def test_doctor_keeps_claude_checks_and_appends_check_hermes():
    """Claude Code's check_hooks and check_relay_registration stay in CHECKS beside check_hermes."""
    assert doctor.check_hooks in doctor.CHECKS
    assert doctor.check_relay_registration in doctor.CHECKS
    assert doctor.CHECKS[-1] is doctor.check_hermes


def test_the_config_path_follows_hermes_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", f"  {tmp_path / 'h'}  ")
    assert doctor_checks._hermes_config_path() == tmp_path / "h" / "config.yaml"
    monkeypatch.delenv("HERMES_HOME")
    monkeypatch.delenv("HERMES_DATA_DIR_SUFFIX", raising=False)
    assert doctor_checks._hermes_config_path().parent.name == ("hermes" if sys.platform == "win32" else ".hermes")


def test_check_hermes_is_ok_not_wired_when_absent_or_unwired(fake_repo, cfg, monkeypatch):
    """Unwired HERMES_HOME (non-existent, empty, or standalone Hermes config with no brain
    entries) returns a single OK line: not wired (optional)."""
    root = fake_repo()
    assert doctor.check_hermes(root) == [doctor._result("hermes", doctor.OK, "not wired (optional)")]

    monkeypatch.setenv("HERMES_HOME", str(cfg.parent / "does-not-exist"))
    assert doctor.check_hermes(root) == [doctor._result("hermes", doctor.OK, "not wired (optional)")]

    monkeypatch.setenv("HERMES_HOME", str(cfg.parent))
    write(cfg, {"model": {"default": "x"}, "hooks": {"pre_tool_call": [{"command": "~/mine.sh"}]}})
    assert doctor.check_hermes(root) == [doctor._result("hermes", doctor.OK, "not wired (optional)")]


def test_run_checks_runs_claude_and_hermes_checks_together(fake_repo, monkeypatch):
    """doctor's run keeps Claude hooks/relay and includes optional check_hermes."""
    monkeypatch.setattr(doctor, "CHECKS", [doctor.check_hooks, doctor.check_relay_registration, doctor.check_hermes])
    results = {r["name"]: r for r in doctor.run_checks(fake_repo())}
    assert "hooks" in results and "relay" in results
    assert results["hermes"] == doctor._result("hermes", doctor.OK, "not wired (optional)")


def test_check_hermes_returns_all_five_lines_when_wired_or_partially_wired(tmp_path, cfg):
    if not _links_ok(tmp_path):
        pytest.skip("this machine makes no symlinks")
    write(cfg, full_config(tmp_path))
    p_link = cfg.parent / "plugins" / "simplex"
    p_link.parent.mkdir()
    os.symlink(BRIDGE_DIR / "delegation", p_link, target_is_directory=True)
    w_link = cfg.parent / wiring.WIDGET_HOME / wiring.WIDGETS[0]
    w_link.parent.mkdir()
    os.symlink(BRIDGE_DIR / "tui_widgets" / wiring.WIDGETS[0], w_link)

    got = {r["name"]: r for r in doctor.check_hermes(tmp_path)}
    assert list(got) == ["hermes hooks", "hermes relay", "hermes settings", "hermes plugin", "hermes widget"]
    assert all(r["level"] == doctor.OK for r in got.values()), got

    # Removing config.yaml while plugin/widget remain is partially wired -> still returns all 5 lines
    cfg.unlink()
    partial = {r["name"]: r for r in doctor.check_hermes(tmp_path)}
    assert list(partial) == ["hermes hooks", "hermes relay", "hermes settings", "hermes plugin", "hermes widget"]
    assert partial["hermes hooks"]["level"] == doctor.WARN
    assert partial["hermes plugin"]["level"] == doctor.OK
    assert partial["hermes widget"]["level"] == doctor.OK


def test_check_hermes_triggers_on_broken_widget_link_or_unparseable_config(tmp_path, cfg):
    cfg.write_text("hooks: [unclosed\n", encoding="utf-8")
    got = {r["name"]: r for r in doctor.check_hermes(tmp_path)}
    assert list(got) == ["hermes hooks", "hermes relay", "hermes settings", "hermes plugin", "hermes widget"]
    assert got["hermes hooks"]["level"] == doctor.FAIL
    assert got["hermes relay"]["level"] == doctor.FAIL

    cfg.unlink()
    if _links_ok(tmp_path):
        w_link = cfg.parent / wiring.WIDGET_HOME / wiring.WIDGETS[0]
        w_link.parent.mkdir(parents=True)
        os.symlink(tmp_path / "gone.mjs", w_link)
        got2 = {r["name"]: r for r in doctor.check_hermes(tmp_path)}
        assert list(got2) == ["hermes hooks", "hermes relay", "hermes settings", "hermes plugin", "hermes widget"]
        assert got2["hermes widget"]["level"] == doctor.FAIL


# ── SIMP-L3-004, SIMP-D1-250: the hooks block against wiring.py, by adapter name ──

def test_check_hooks_ok_on_a_config_built_from_wiring(tmp_path, cfg):
    write(cfg, full_config(tmp_path))
    got = lines(tmp_path)
    assert got["hermes hooks"]["level"] == doctor.OK, got["hermes hooks"]
    assert "hermes" in got["hermes hooks"]["detail"] and "push-guard, pip-guard" in got["hermes hooks"]["detail"]
    assert f"{len(wiring.HOOKS)} entries as wiring.py lists them" in got["hermes hooks"]["detail"]
    assert got["hermes settings"]["level"] == doctor.OK, got["hermes settings"]


def test_a_users_own_hooks_and_the_spill_section_are_fine(tmp_path, cfg):
    config = full_config(tmp_path)
    config["hooks"]["pre_tool_call"].insert(0, {"command": "~/.hermes/agent-hooks/mine.sh", "matcher": "terminal"})
    config["hooks"]["output_spill"] = {"max_chars": 20000}     # Hermes's own sub-section, not an event
    write(cfg, config)
    assert lines(tmp_path)["hermes hooks"]["level"] == doctor.OK


def test_an_adapter_is_found_by_name_with_either_separator():
    found = doctor_checks.brain_entries({"on_session_end": [
        {"command": r"C:\brain\venv\Scripts\python.exe C:\brain\src\utils\agent_skills\hermes_bridge\ingest_adapter.py"},
        {"command": "/b/venv/bin/python /b/src/utils/agent_skills/hermes_bridge/ingest_adapter.py"},
        {"command": "/b/venv/bin/python /b/hermes_bridge/delegation/__init__.py"}]})
    assert [(e, a) for e, a, _ in found] == [("on_session_end", "ingest_adapter.py")] * 2


def test_a_stale_deleted_adapter_fails_by_name(tmp_path, cfg):
    """SIMP-D1-198 F13: a config that still runs a deleted adapter
    passed the old count check."""
    config = full_config(tmp_path)
    config["hooks"]["pre_llm_call"].append({"command": command("retired_recall_adapter.py")})
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert ("retired_recall_adapter.py on pre_llm_call (no such adapter in this checkout, not in wiring.py)"
            in res["detail"])
    # one line per entry: the name problem and the command problem together (re-check minor 3)
    stale = [p for p in problems(res) if p.startswith("retired_recall_adapter.py")]
    assert stale == [
        "retired_recall_adapter.py on pre_llm_call (no such adapter in this checkout, not in wiring.py) runs "
        f"{BRIDGE_DIR / 'retired_recall_adapter.py'}, which does not exist: the interpreter exits 2 and the "
        "hook does nothing"]


def test_an_adapter_on_an_event_wiring_does_not_list_fails(tmp_path, cfg):
    config = full_config(tmp_path)
    config["hooks"]["post_tool_call"].append({"command": command("push_guard_adapter.py")})
    config["hooks"]["pre_tool_call"].append({"command": command("pip_guard_adapter.py"), "matcher": "terminal"})
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert "push_guard_adapter.py on post_tool_call (not in wiring.py)" in res["detail"]
    assert "pip_guard_adapter.py on pre_tool_call (listed twice)" in res["detail"]


def test_a_bare_config_warns_with_the_setup_remedy(tmp_path, cfg):
    for text in ("hooks: {}\n", "model: x\n", "hooks:\n  pre_tool_call:\n    - command: ~/mine.sh\n"):
        cfg.write_text(text, encoding="utf-8")
        res = lines(tmp_path)["hermes hooks"]
        assert res["level"] == doctor.WARN and "no brain hook entries" in res["detail"], text
        assert res["remedy"].endswith(SETUP_TAIL)


def test_a_half_wired_block_fails_naming_what_is_missing(tmp_path, cfg):
    config = full_config(tmp_path)
    for event in ("pre_tool_call", "post_tool_call", "pre_verify", "subagent_stop", "on_session_end"):
        del config["hooks"][event]
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    for hook in wiring.HOOKS:
        assert (f"{hook.adapter} on {hook.event} missing" in res["detail"]) is (hook.event != "pre_llm_call"), hook


def test_a_matcher_other_than_wirings_fails(tmp_path, cfg):
    config = full_config(tmp_path)
    _entry(config, "pre_tool_call", "ticket_gate_adapter.py")["matcher"] = "write_file|patch"
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert ("ticket_gate_adapter.py on pre_tool_call has matcher 'write_file|patch', wiring.py says "
            f"{wiring.EDIT_TOOLS!r}") in res["detail"]


def test_a_matcher_hermes_ignores_is_not_a_failure(tmp_path, cfg):
    """Hermes drops a matcher on a non-tool event (agent/shell_hooks.py) and runs the hook on every event."""
    config = full_config(tmp_path)
    _entry(config, "pre_verify", "project_relay_adapter.py")["matcher"] = ".*"
    _entry(config, "pre_llm_call", "session_digest_adapter.py")["matcher"] = "terminal"
    write(cfg, config)
    got = lines(tmp_path)
    assert got["hermes hooks"]["level"] == doctor.OK, got["hermes hooks"]
    assert check_relay_registration(tmp_path)["level"] == doctor.OK


@pytest.mark.parametrize("event, adapter", [(h.event, h.adapter) for h in wiring.HOOKS])
def test_each_missing_entry_fails_by_name(tmp_path, cfg, event, adapter):
    """Moved from test_pip_guard.py, test_push_guard.py and test_verification_stop.py:
    dropping one adapter names it; the full config is OK again."""
    write(cfg, drop(full_config(tmp_path), event, adapter))
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL and res["detail"].endswith(f"{adapter} on {event} missing")
    write(cfg, full_config(tmp_path))
    assert lines(tmp_path)["hermes hooks"]["level"] == doctor.OK


def test_check_hooks_hermes_no_config(tmp_path, cfg):
    """SIMP-L3-009: no config on the machine = not wired yet (WARN), not broken."""
    got = lines(tmp_path)
    assert got["hermes hooks"]["level"] == doctor.WARN and "missing" in got["hermes hooks"]["detail"]
    assert got["hermes hooks"]["remedy"].endswith(SETUP_TAIL)
    assert got["hermes settings"]["level"] == doctor.WARN


def test_check_hooks_hermes_unparseable_config(tmp_path, cfg):
    for text in ("hooks: [unclosed\n", "- a list\n"):
        cfg.write_text(text, encoding="utf-8")
        res = lines(tmp_path)["hermes hooks"]
        assert res["level"] == doctor.FAIL and "config.yaml unparseable" in res["detail"], text


def test_a_hooks_block_that_is_not_a_mapping_fails(tmp_path, cfg):
    cfg.write_text("hooks: [a, b]\n", encoding="utf-8")
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL and "is not a mapping" in res["detail"]


def test_malformed_entries_do_not_crash_the_check(tmp_path, cfg):
    config = full_config(tmp_path)
    config["hooks"]["pre_verify"].append("not a mapping")
    config["hooks"]["subagent_stop"].append({"command": None})
    config["hooks"]["on_turn_start"] = "not a list"
    write(cfg, config)
    assert lines(tmp_path)["hermes hooks"]["level"] == doctor.OK


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX ~user lookup")
def test_a_hermes_home_that_cannot_be_followed_is_said(tmp_path, monkeypatch):
    """SIMP-D1-250 F1: an unknown ~user falls back to the platform default and the line says so."""
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("HERMES_HOME", "~simp_no_such_user_d1250")
    monkeypatch.delenv("HERMES_DATA_DIR_SUFFIX", raising=False)
    (tmp_path / "user" / ".hermes").mkdir(parents=True)
    write(tmp_path / "user" / ".hermes" / "config.yaml", full_config(tmp_path))
    got = {r["name"]: r for r in doctor.check_hermes(tmp_path)}
    res = got["hermes hooks"]
    assert res["level"] == doctor.WARN
    assert res["detail"].startswith("HERMES_HOME='~simp_no_such_user_d1250' names a home folder that cannot be found")
    assert res["remedy"] == "set HERMES_HOME to an absolute folder, or unset it"


# ── SIMP-D1-250 review finding 2: each command runs this checkout's adapter ──

def _recommand(config: dict, event: str, adapter: str, line: str) -> dict:
    _entry(config, event, adapter)["command"] = line
    return config


def test_a_script_that_is_gone_under_a_live_interpreter_fails(tmp_path, cfg):
    """The interpreter exits 2 on a missing script, and on pre_tool_call Hermes reads
    exit 2 as a block: every tool call is blocked (seen live 2026-11-14)."""
    gone = tmp_path / "removed-worktree" / "src" / "utils" / "agent_skills" / "hermes_bridge"
    config = full_config(tmp_path)
    for hook in wiring.HOOKS:
        _recommand(config, hook.event, hook.adapter, command(hook.adapter, folder=gone))
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    relay = f"project_relay_adapter.py on pre_tool_call runs {gone / 'project_relay_adapter.py'}, which does not exist"
    assert f"{relay}: the interpreter exits 2, so Hermes blocks every tool call" in res["detail"]
    assert (f"push_guard_adapter.py on pre_tool_call runs {gone / 'push_guard_adapter.py'}, which does not exist: "
            "the interpreter exits 2, so Hermes blocks every 'terminal' call") in res["detail"]
    assert (f"session_digest_adapter.py on pre_llm_call runs {gone / 'session_digest_adapter.py'}, which does not "
            "exist: the interpreter exits 2 and the hook does nothing") in res["detail"]
    pre_tool = sum(1 for h in wiring.HOOKS if h.event == "pre_tool_call")
    assert pre_tool == 8
    blocking = problems(res)[:pre_tool]                                   # every blocking one leads the line
    assert all(b.split(" on ", 1)[1].startswith("pre_tool_call ") for b in blocking), blocking
    assert all("so Hermes blocks every" in b for b in blocking), blocking
    relay_res = check_relay_registration(tmp_path)
    assert relay_res["level"] == doctor.FAIL and "exits 2, so Hermes blocks every tool call" in relay_res["detail"]


def test_an_interpreter_that_is_gone_fails(tmp_path, cfg):
    """Hermes cannot start the hook: a fail_closed entry blocks, any other is skipped without a word."""
    python = str(tmp_path / "moved" / "venv" / "bin" / "python")
    config = full_config(tmp_path)
    _recommand(config, "pre_tool_call", "push_guard_adapter.py", command("push_guard_adapter.py", python=python))
    _recommand(config, "pre_tool_call", "ticket_gate_adapter.py", command("ticket_gate_adapter.py", python=python))
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    detail = res["detail"]
    assert (f"push_guard_adapter.py on pre_tool_call: interpreter {python} not found, so Hermes cannot start it "
            "and blocks every 'terminal' call (fail_closed)") in detail
    assert (f"ticket_gate_adapter.py on pre_tool_call: interpreter {python} not found, so Hermes cannot start it "
            "and skips it without a word") in detail
    assert problems(res)[0].startswith("push_guard_adapter.py on pre_tool_call: interpreter")   # it blocks: first


def test_a_relative_script_or_interpreter_path_fails(tmp_path, cfg, monkeypatch):
    """Hermes starts a hook with no cwd (agent/shell_hooks.py _spawn), so a relative
    path is read in Hermes's own folder: doctor FAILs it wherever doctor runs."""
    repo = BRIDGE_DIR.parents[3]
    monkeypatch.chdir(repo)                                   # where the relative paths do exist
    script = "src/utils/agent_skills/hermes_bridge/ingest_adapter.py"
    python = Path(sys.executable)
    relative_python = Path(os.path.relpath(python, repo)) if python.drive == Path(repo).drive else None
    write(cfg, _recommand(full_config(tmp_path), "on_session_end", "ingest_adapter.py",
                          f'"{sys.executable}" {script}'))
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert (f"ingest_adapter.py on on_session_end: script path {script} is not absolute (Hermes starts hooks in "
            "its own working folder)") in res["detail"]
    if relative_python is not None:
        write(cfg, _recommand(full_config(tmp_path), "pre_verify", "verify_gate_adapter.py",
                              f'"{relative_python}" "{BRIDGE_DIR / "verify_gate_adapter.py"}"'))
        res = lines(tmp_path)["hermes hooks"]
        assert res["level"] == doctor.FAIL
        assert (f"verify_gate_adapter.py on pre_verify: interpreter path {relative_python} is not absolute (Hermes "
                "starts hooks in its own working folder)") in res["detail"]


def test_a_command_for_another_checkout_fails(tmp_path, cfg):
    other = tmp_path / "other-checkout" / "src" / "utils" / "agent_skills" / "hermes_bridge"
    other.mkdir(parents=True)
    (other / "verify_gate_adapter.py").write_text("", encoding="utf-8")
    config = _recommand(full_config(tmp_path), "pre_verify", "verify_gate_adapter.py",
                        command("verify_gate_adapter.py", folder=other))
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert (f"verify_gate_adapter.py on pre_verify runs {other / 'verify_gate_adapter.py'}, not this checkout's "
            f"{BRIDGE_DIR / 'verify_gate_adapter.py'}") in res["detail"]


def test_a_bare_interpreter_and_a_leading_tilde_are_read_as_hermes_reads_them(tmp_path, cfg, monkeypatch):
    """Hermes finds a bare interpreter on PATH and expands ~ only at the start of the
    command (os.path.expanduser on the whole line, agent/shell_hooks.py _spawn)."""
    import shutil
    python = Path(sys.executable)
    bare = python.name
    if shutil.which(bare) is None:
        monkeypatch.setenv("PATH", str(python.parent) + os.pathsep + os.environ.get("PATH", ""))
    script = BRIDGE_DIR / "ingest_adapter.py"
    for home, line, level in (
            (tmp_path, f'{bare} "{script}"', doctor.OK),
            (python.parent, f'~/{bare} "{script}"', doctor.OK),
            (BRIDGE_DIR.parent, f"{bare} ~/hermes_bridge/ingest_adapter.py", doctor.FAIL)):  # not expanded
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.setenv("USERPROFILE", str(home))
        write(cfg, _recommand(full_config(tmp_path), "on_session_end", "ingest_adapter.py", line))
        res = lines(tmp_path)["hermes hooks"]
        assert res["level"] == level, (line, res)


def test_a_command_that_cannot_be_split_fails(tmp_path, cfg):
    config = _recommand(full_config(tmp_path), "pre_verify", "verify_gate_adapter.py",
                        f'"{sys.executable} {BRIDGE_DIR / "verify_gate_adapter.py"}')
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL and "verify_gate_adapter.py on pre_verify: command cannot be split" in res["detail"]


# ── SIMP-D1-250 review ruling: timeout and fail_closed against wiring.py ─────

def _entry(config: dict, event: str, adapter: str) -> dict:
    (entry,) = [e for e in config["hooks"][event] if names(e, adapter)]
    return entry


def test_a_timeout_other_than_wirings_warns_with_both_values(tmp_path, cfg):
    config = full_config(tmp_path)
    _entry(config, "pre_tool_call", "ticket_gate_adapter.py")["timeout"] = 60
    del _entry(config, "pre_verify", "verify_gate_adapter.py")["timeout"]     # Hermes's default, 60 s
    _entry(config, "on_session_end", "ingest_adapter.py")["timeout"] = "soon"  # not an int: Hermes uses 60
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.WARN, res
    assert "ticket_gate_adapter.py on pre_tool_call has timeout 60, wiring.py says 25" in res["detail"]
    assert "verify_gate_adapter.py on pre_verify has timeout 60, wiring.py says 20" in res["detail"]
    assert "ingest_adapter.py on on_session_end has timeout 60, wiring.py says 27" in res["detail"]
    assert res["remedy"].endswith(SETUP_TAIL)


def test_fail_closed_on_an_adapter_wiring_keeps_open_warns(tmp_path, cfg):
    config = full_config(tmp_path)
    _entry(config, "pre_tool_call", "delegate_adapter.py")["fail_closed"] = True
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.WARN
    assert res["detail"].endswith("delegate_adapter.py on pre_tool_call has fail_closed True, wiring.py says False")


@pytest.mark.parametrize("adapter", ["push_guard_adapter.py", "pip_guard_adapter.py"])
def test_a_guard_that_does_not_fail_closed_fails(tmp_path, cfg, adapter):
    """A guard Hermes kills at its timeout, cannot start or that exits non-zero must block:
    without fail_closed Hermes lets the push or install through."""
    for value in (None, False, "yes"):         # missing, false, not a boolean (Hermes: false)
        config = full_config(tmp_path)
        entry = _entry(config, "pre_tool_call", adapter)
        if value is None:
            del entry["fail_closed"]
        else:
            entry["fail_closed"] = value
        write(cfg, config)
        res = lines(tmp_path)["hermes hooks"]
        assert res["level"] == doctor.FAIL, value
        assert f"{adapter} on pre_tool_call has fail_closed False, wiring.py says True" in res["detail"]


def test_failclosed_is_read_as_hermes_reads_it(tmp_path, cfg):
    """Hermes takes failClosed (Claude Code's spelling) when fail_closed is absent."""
    config = full_config(tmp_path)
    entry = _entry(config, "pre_tool_call", "push_guard_adapter.py")
    entry["failClosed"] = entry.pop("fail_closed")
    write(cfg, config)
    assert lines(tmp_path)["hermes hooks"]["level"] == doctor.OK


def test_a_fail_beats_a_warn_and_both_are_named(tmp_path, cfg):
    config = drop(full_config(tmp_path), "pre_verify", "verify_gate_adapter.py")
    _entry(config, "pre_tool_call", "ticket_gate_adapter.py")["timeout"] = 29
    write(cfg, config)
    res = lines(tmp_path)["hermes hooks"]
    assert res["level"] == doctor.FAIL
    assert "verify_gate_adapter.py on pre_verify missing" in res["detail"]
    assert "ticket_gate_adapter.py on pre_tool_call has timeout 29, wiring.py says 25" in res["detail"]


# ── SIMP-D1-250: the other settings against wiring.SETTINGS ──────────────────

def _unset(config: dict, key: str) -> dict:
    config = copy.deepcopy(config)
    *parents, last = key.split(".")
    node = config
    for part in parents:
        node = node[part]
    del node[last]
    return config


@pytest.mark.parametrize("key", [s.key for s in wiring.SETTINGS if s.merge != "lacks"])
def test_each_missing_setting_warns_naming_it(tmp_path, cfg, key):
    write(cfg, _unset(full_config(tmp_path), key))
    got = lines(tmp_path)
    assert got["hermes settings"]["level"] == doctor.WARN
    assert got["hermes settings"]["detail"] == f"{key} missing"
    assert SETUP_TAIL in got["hermes settings"]["remedy"]
    assert ("hermes plugins enable simplex" in got["hermes settings"]["remedy"]) is key.startswith("plugins.")
    assert got["hermes hooks"]["level"] == doctor.OK


def test_settings_with_other_values_warn(tmp_path, cfg):
    config = full_config(tmp_path)
    config["delegation"]["backend"] = "default"
    config["plugins"]["enabled"] = ["other"]
    config["context_file_max_chars"] = 50000
    config["skills"]["trusted_project_dirs"] = [str(tmp_path / "elsewhere")]
    config["skills"]["project_discovery"] = "true"            # a string is not true
    write(cfg, config)
    detail = lines(tmp_path)["hermes settings"]["detail"]
    assert "delegation.backend is 'default', wiring.py says 'simplex'" in detail
    assert "plugins.enabled is not a list holding 'simplex': Hermes does not load it" in detail
    assert "context_file_max_chars is 50000, wiring.py asks at least 100000" in detail
    assert f"skills.trusted_project_dirs does not hold {str(tmp_path)!r}" in detail
    assert "skills.project_discovery is 'true', wiring.py says True" in detail


def test_settings_merge_as_hermes_reads_them(tmp_path, cfg, monkeypatch):
    """A lone string is a one-item list; the repo root may be written with ~ or a
    variable; other list items and larger limits are kept."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    root = tmp_path / "brain"
    root.mkdir()
    config = full_config(root)
    config["skills"]["trusted_project_dirs"] = "~/brain"
    config["plugins"]["enabled"] = ["mine", "simplex"]
    config["hooks"]["output_spill"]["max_chars"] = 50000
    write(cfg, config)
    assert lines(root)["hermes settings"]["level"] == doctor.OK
    monkeypatch.setenv("SIMP_BRAIN_D1250", str(root))
    config["skills"]["trusted_project_dirs"] = ["/elsewhere", "${SIMP_BRAIN_D1250}"]
    write(cfg, config)
    assert lines(root)["hermes settings"]["level"] == doctor.OK


def test_a_disabled_simplex_plugin_fails(tmp_path, cfg):
    """plugins.disabled wins over plugins.enabled (hermes_cli/plugins_discovery.py gate_manifest)."""
    config = full_config(tmp_path)
    config["plugins"]["disabled"] = ["other", "simplex"]
    write(cfg, config)
    res = lines(tmp_path)["hermes settings"]
    assert res["level"] == doctor.FAIL
    assert "plugins.disabled holds 'simplex': Hermes does not load it" in res["detail"]
    assert res["remedy"] == f"{doctor_checks._setup_remedy()} (or hermes plugins enable simplex)"


@pytest.mark.parametrize("enabled", ["simplex", [" simplex "], ["Simplex"], {"simplex": True}])
def test_plugins_enabled_counts_only_as_a_list_of_exact_names(tmp_path, cfg, enabled):
    """Hermes reads plugins.enabled only as a list (anything else: nothing enabled), names as they are."""
    config = full_config(tmp_path)
    config["plugins"]["enabled"] = enabled
    write(cfg, config)
    res = lines(tmp_path)["hermes settings"]
    assert res["level"] == doctor.WARN
    assert res["detail"] == "plugins.enabled is not a list holding 'simplex': Hermes does not load it"
    assert res["remedy"] == f"{doctor_checks._setup_remedy()} (or hermes plugins enable simplex)"


def test_a_disabled_key_hermes_ignores_is_fine(tmp_path, cfg):
    """A plugins.disabled that is not a list is no deny-list to Hermes."""
    config = full_config(tmp_path)
    config["plugins"]["disabled"] = "simplex"
    write(cfg, config)
    assert lines(tmp_path)["hermes settings"]["level"] == doctor.OK


# ── the relay check reads wiring.py's project_relay entries (SIMP-D1-250 review ruling) ──

RELAY = "project_relay_adapter.py"


def test_relay_ok_on_a_config_built_from_wiring(tmp_path, cfg):
    write(cfg, full_config(tmp_path))
    res = check_relay_registration(tmp_path)
    assert (res["name"], res["level"]) == ("hermes relay", doctor.OK)
    for event in ("pre_llm_call", "pre_tool_call", "post_tool_call", "pre_verify", "subagent_stop"):
        assert event in res["detail"]


@pytest.mark.parametrize("event", [h.event for h in wiring.HOOKS if h.adapter == "project_relay_adapter.py"])
def test_relay_fails_naming_a_missing_entry(tmp_path, cfg, event):
    write(cfg, drop(full_config(tmp_path), event, RELAY))
    res = check_relay_registration(tmp_path)
    assert res["level"] == doctor.FAIL and res["detail"].endswith(f"{RELAY} on {event} missing")


def test_relay_fails_on_a_matcher(tmp_path, cfg):
    config = full_config(tmp_path)
    _entry(config, "pre_tool_call", RELAY)["matcher"] = "terminal"
    write(cfg, config)
    res = check_relay_registration(tmp_path)
    assert res["level"] == doctor.FAIL
    assert f"{RELAY} on pre_tool_call has matcher 'terminal', wiring.py says None" in res["detail"]


def test_relay_warns_when_no_relay_entry_is_there(tmp_path, cfg):
    config = full_config(tmp_path)
    for hook in wiring.HOOKS:
        if hook.adapter == RELAY:
            config = drop(config, hook.event, RELAY)
    for c in (config, {"hooks": {}}):
        write(cfg, c)
        res = check_relay_registration(tmp_path)
        assert res["level"] == doctor.WARN and "no brain hook entries" in res["detail"]
        assert res["remedy"].endswith(SETUP_TAIL)


def test_relay_without_a_config_warns_and_ignores_claude_settings(fake_repo):
    """relay_line reads Hermes's config only: a broken .claude/settings.json is never read."""
    root = fake_repo()
    (root / ".claude").mkdir()
    (root / ".claude" / "settings.json").write_text("{nope", encoding="utf-8")
    res = check_relay_registration(root)
    assert res["level"] == doctor.WARN and "missing — relay not wired" in res["detail"]
    assert "not applicable" not in res["detail"]


def test_relay_on_an_unparseable_config_fails(tmp_path, cfg):
    cfg.write_text("hooks: [unclosed\n", encoding="utf-8")
    res = check_relay_registration(tmp_path)
    assert res["level"] == doctor.FAIL and "config.yaml unparseable" in res["detail"]


# ── checkout / plugin / widget helpers ───────────────────────────────────────

def _links_ok(tmp_path) -> bool:
    try:
        os.symlink(tmp_path / "absent", tmp_path / "probe-link")
        os.unlink(tmp_path / "probe-link")
        return True
    except OSError:
        return False


# ── SIMP-D1-250 piece 2, coordinator's rulings 3-5 ──

def _git(cwd, *args):
    import subprocess
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


def test_the_setup_remedy_names_the_interpreter_that_exists(tmp_path, monkeypatch):
    """Ruling 3: a worktree has no venv; the remedy names the main checkout's, absolute, and the
    script by its absolute path, quoted as the hook commands are."""
    from hermes_bridge import bridge
    main, wt = tmp_path / "main dir", tmp_path / "wt dir"
    main.mkdir()
    (main / "f").write_text("x", encoding="utf-8")
    _git(main, "init", "-q")
    _git(main, "add", "-A")
    _git(main, "commit", "-qm", "base")
    _git(main, "worktree", "add", "-q", "-b", "h", str(wt))
    python = bridge._venv_py_path(main)
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    monkeypatch.setattr(doctor_checks, "REPO_ROOT", wt)
    script = wt / "scripts" / "hermes_setup.py"
    assert doctor_checks._setup_remedy() == doctor_checks.command_line([python, script]) + " --apply"
    own = bridge._venv_py_path(wt)                  # a checkout with its own venv names that one
    own.parent.mkdir(parents=True)
    own.write_text("", encoding="utf-8")
    assert doctor_checks._setup_remedy() == doctor_checks.command_line([own, script]) + " --apply"
    import shlex
    if os.name != "nt":
        assert shlex.split(doctor_checks._setup_remedy()) == [str(own), str(script), "--apply"]


@pytest.mark.parametrize("text", ["OPENROUTER_API_KEY: sk-test-secret-123 : broken\n",
                                  "a: 1\nkey: 'sk-test-secret-123\n"])
def test_an_unparseable_config_prints_its_path_and_line_only(tmp_path, cfg, text):
    """Ruling 4: PyYAML's message quotes the broken line, which may hold a key."""
    cfg.write_text(text, encoding="utf-8")
    for res in (lines(tmp_path)["hermes hooks"], check_relay_registration(tmp_path)):
        assert res["level"] == doctor.FAIL and "config.yaml unparseable" in res["detail"]
        assert "sk-test-secret-123" not in res["detail"] + res["remedy"]
        assert str(cfg) in res["detail"] and ", line " in res["detail"]


def plugin(cfg) -> dict:
    return doctor_checks.plugin_line(doctor)


def widget(cfg) -> dict:
    return doctor_checks.widget_line(doctor)


def test_the_plugin_link_to_this_checkout_is_ok(cfg):
    if not _links_ok(cfg.parent):
        pytest.skip("this machine makes no symlinks")
    link = cfg.parent / "plugins" / "simplex"
    link.parent.mkdir()
    os.symlink(BRIDGE_DIR / "delegation", link, target_is_directory=True)
    res = plugin(cfg)
    assert res["level"] == doctor.OK and str(BRIDGE_DIR / "delegation") in res["detail"]


def test_a_missing_plugin_link_warns_with_the_setup_remedy(cfg):
    res = plugin(cfg)
    assert res["level"] == doctor.WARN and "missing" in res["detail"]
    assert res["remedy"] == doctor_checks._setup_remedy()


def test_a_plugin_link_elsewhere_broken_or_a_foreign_folder_fails(cfg, tmp_path):
    link = cfg.parent / "plugins" / "simplex"
    link.parent.mkdir()
    link.mkdir()                                     # a real folder that is not this checkout's plugin
    (link / "plugin.yaml").write_text("name: other\n", encoding="utf-8")
    assert plugin(cfg)["level"] == doctor.FAIL
    if not _links_ok(tmp_path):
        return
    (link / "plugin.yaml").unlink()
    link.rmdir()
    other = tmp_path / "other-plugin"
    other.mkdir()
    os.symlink(other, link, target_is_directory=True)
    res = plugin(cfg)
    assert res["level"] == doctor.FAIL and str(other) in res["detail"]
    os.unlink(link)
    os.symlink(tmp_path / "gone", link, target_is_directory=True)
    res = plugin(cfg)
    assert res["level"] == doctor.FAIL and "does not exist" in res["detail"]


def test_a_copy_of_this_checkouts_plugin_warns(cfg):
    """Where no link could be made the setup copies the folder: loaded, but stale after a change."""
    import shutil
    shutil.copytree(BRIDGE_DIR / "delegation", cfg.parent / "plugins" / "simplex",
                    ignore=shutil.ignore_patterns("__pycache__"))
    res = plugin(cfg)
    assert res["level"] == doctor.WARN and "a copy of" in res["detail"]


def test_widget_line_states(cfg, tmp_path):
    """hermes widget: symlink to tui_widgets/simplex.mjs is OK, missing or matching copy is WARN,
    differing file or foreign/broken symlink is FAIL."""
    import shutil
    res = widget(cfg)
    assert res["level"] == doctor.WARN and "missing" in res["detail"]
    assert res["remedy"] == doctor_checks._setup_remedy()

    w_link = cfg.parent / wiring.WIDGET_HOME / wiring.WIDGETS[0]
    w_link.parent.mkdir(parents=True)
    target = BRIDGE_DIR / "tui_widgets" / wiring.WIDGETS[0]
    shutil.copyfile(target, w_link)
    copy_res = widget(cfg)
    assert copy_res["level"] == doctor.WARN and "is a copy of" in copy_res["detail"]

    w_link.write_text("// edited\n", encoding="utf-8")
    diff_res = widget(cfg)
    assert diff_res["level"] == doctor.FAIL and "is not this checkout's widget" in diff_res["detail"]

    if not _links_ok(tmp_path):
        return
    w_link.unlink()
    os.symlink(target, w_link)
    ok_res = widget(cfg)
    assert ok_res["level"] == doctor.OK and str(target) in ok_res["detail"]

    other = tmp_path / "other.mjs"
    other.write_text("// other\n", encoding="utf-8")
    w_link.unlink()
    os.symlink(other, w_link)
    assert widget(cfg)["level"] == doctor.FAIL

    w_link.unlink()
    os.symlink(tmp_path / "gone.mjs", w_link)
    gone_res = widget(cfg)
    assert gone_res["level"] == doctor.FAIL and "does not exist" in gone_res["detail"]


def test_remedies_have_no_retired_branch_or_sync_references(tmp_path, cfg):
    cfg.write_text("hooks: {}\n", encoding="utf-8")
    for res in doctor.check_hermes(tmp_path):
        text = res["detail"] + " " + res["remedy"]
        for forbidden in ("develop-hermesTUI", "--share-with", "hermes_sync.py"):
            assert forbidden not in text, (res, forbidden)
