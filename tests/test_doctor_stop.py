"""doctor_stop Stop hook (SIMP-D2-207): after a reply in a brain session, or
after a reply that edited a brain file in a project session, one line with
doctor's result. doctor.run_checks is always stubbed here: the real checks
never run in a unit test."""
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import pytest

import doctor
import doctor_stop
from memory import hook_state


def _r(name, level):
    return {"name": name, "level": level, "detail": "", "remedy": ""}


@pytest.fixture
def env(tmp_path, monkeypatch, fake_projects, on_branch):
    """Temp hooks.db; the fake project alpha is registered; the brain root is a
    temp folder. on_branch("develop") is a brain session, on_branch("alpha-branch")
    a project session."""
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    brain = tmp_path / "brainroot"
    brain.mkdir()
    monkeypatch.setattr(doctor_stop, "REPO_ROOT", brain)
    on_branch("develop")
    calls = []
    results = {"value": [_r("hooks", doctor.OK)]}

    def fake_run_checks(root=None, skip=()):
        calls.append({"root": root, "skip": tuple(skip)})
        if isinstance(results["value"], Exception):
            raise results["value"]
        return results["value"]

    monkeypatch.setattr(doctor, "run_checks", fake_run_checks)

    def run(session_id="s1", stop_hook_active=False, raw=None):
        payload = raw if raw is not None else json.dumps(
            {"session_id": session_id, "stop_hook_active": stop_hook_active}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = doctor_stop.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None), out

    def outcomes():
        con = sqlite3.connect(tmp_path / "hooks.db")
        rows = [tuple(x) for x in con.execute(
            "SELECT outcome, reason FROM hook_events WHERE hook='doctor_stop' ORDER BY id")]
        con.close()
        return rows

    return SimpleNamespace(run=run, outcomes=outcomes, calls=calls, results=results, brain=brain,
                           on_branch=on_branch, proj_dir=fake_projects["proj_dir"])


@pytest.mark.parametrize("warns, marker", [(0, "[doctor: healthy, 0 warnings]"),
                                           (1, "[doctor: healthy, 1 warning]"),
                                           (3, "[doctor: healthy, 3 warnings]")])
def test_brain_session_prints_the_health_line(env, warns, marker):
    env.results["value"] = ([_r("hooks", doctor.OK), _r("venv", doctor.INFO)]
                            + [_r(f"w{i}", doctor.WARN) for i in range(warns)])
    rc, out, _ = env.run()
    assert rc == 0 and out == {"systemMessage": marker}
    assert env.outcomes() == [("fired", marker[len("[doctor: "):-1])]


@pytest.mark.parametrize("fails, names", [(1, "f0"), (3, "f0, f1, f2"), (5, "f0, f1, f2 +2 more")])
def test_failing_checks_are_named_up_to_three(env, fails, names):
    env.results["value"] = [_r("ok", doctor.OK), _r("w", doctor.WARN)] + [_r(f"f{i}", doctor.FAIL)
                                                                          for i in range(fails)]
    rc, out, _ = env.run()
    assert out == {"systemMessage": f"[doctor: DEGRADED - {names}; run simplex doctor]"}
    assert env.outcomes() == [("fired", f"DEGRADED: {names}")]     # never the outcome degraded


def test_the_network_check_is_left_out(env):
    env.run()
    assert env.calls == [{"root": env.brain, "skip": (doctor.check_local_ci,)}]


def test_stop_hook_active_is_silent(env):
    rc, out, _ = env.run(stop_hook_active=True)
    assert rc == 0 and out is None and env.calls == []
    assert env.outcomes() == [("skipped", "stop-hook-active")]


def test_a_project_session_with_no_brain_edit_is_silent(env):
    env.on_branch("alpha-branch")
    rc, out, _ = env.run("p1")
    assert out is None and env.calls == []
    assert env.outcomes() == [("skipped", "no-brain-edit")]


def test_a_project_session_after_a_brain_edit_runs_and_clears_the_flag(env):
    env.on_branch("alpha-branch")
    hook_state.set_state(hook_state.BRAIN_EDIT_HOOK, "p2", {"edited_at": "2026-11-16 10:00:00"})
    rc, out, _ = env.run("p2")
    assert out == {"systemMessage": "[doctor: healthy, 0 warnings]"}
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, "p2") == {}
    rc, out, _ = env.run("p2")                                     # no edit since: silent again
    assert out is None and len(env.calls) == 1


def test_a_project_session_whose_run_raises_keeps_the_flag_and_runs_again(env):
    env.on_branch("alpha-branch")
    hook_state.set_state(hook_state.BRAIN_EDIT_HOOK, "p5", {"edited_at": "2026-11-16 10:00:00"})
    env.results["value"] = ImportError("no doctor")
    rc, out, _ = env.run("p5")
    assert out == {"systemMessage": "[doctor: could not run (ImportError) - run simplex doctor]"}
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, "p5") == {"edited_at": "2026-11-16 10:00:00"}
    env.results["value"] = [_r("hooks", doctor.OK)]
    rc, out, _ = env.run("p5")                                     # the next Stop runs again
    assert out == {"systemMessage": "[doctor: healthy, 0 warnings]"} and len(env.calls) == 2
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, "p5") == {}
    assert env.outcomes() == [("degraded", "ImportError"), ("fired", "healthy, 0 warnings")]


def test_a_brain_session_clears_the_flag_too(env):
    hook_state.set_state(hook_state.BRAIN_EDIT_HOOK, "b1", {"edited_at": "2026-11-16 10:00:00"})
    env.run("b1")
    assert hook_state.get_state(hook_state.BRAIN_EDIT_HOOK, "b1") == {}


def test_the_brain_registered_as_the_active_project_is_a_brain_session(env, monkeypatch):
    env.on_branch("alpha-branch")
    monkeypatch.setattr(doctor_stop, "REPO_ROOT", env.proj_dir)     # alpha's path is the brain root
    rc, out, _ = env.run("p3")
    assert out == {"systemMessage": "[doctor: healthy, 0 warnings]"}


def test_a_raising_resolver_counts_as_a_brain_session(env, monkeypatch):
    import project_resolver

    def boom():
        raise RuntimeError("broken")
    monkeypatch.setattr(project_resolver, "get_active_project", boom)
    env.on_branch("alpha-branch")
    rc, out, _ = env.run("p4")
    assert out == {"systemMessage": "[doctor: healthy, 0 warnings]"}


def test_checks_that_cannot_run_report_once_and_log_degraded_each_time(env):
    env.results["value"] = ImportError("no doctor")
    rc, out, _ = env.run("x1")
    assert rc == 0 and out == {"systemMessage": "[doctor: could not run (ImportError) - run simplex doctor]"}
    rc, out, _ = env.run("x1")
    assert rc == 0 and out is None
    assert env.outcomes() == [("degraded", "ImportError")] * 2


def test_malformed_stdin_exits_0(env, tmp_path):
    rc, out, _ = env.run(raw=b"not json")
    assert rc == 0 and out is None and env.calls == []
    assert not (tmp_path / "hooks.db").exists()                    # nothing logged


def test_a_check_that_prints_does_not_break_the_one_object(env, monkeypatch):
    def noisy(root=None, skip=()):
        print("a check talking on stdout")
        print("and on stderr", file=sys.stderr)
        return [_r("hooks", doctor.WARN)]
    monkeypatch.setattr(doctor, "run_checks", noisy)
    rc, out, raw = env.run()
    assert json.loads(raw) == {"systemMessage": "[doctor: healthy, 1 warning]"}


def test_settings_registers_doctor_stop_on_stop_in_its_own_entry():
    from conftest import REPO_ROOT
    data = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entries = [e for e in data["hooks"]["Stop"] if any("doctor_stop.py" in h["command"] for h in e["hooks"])]
    assert len(entries) == 1
    (entry,) = entries
    assert entry["matcher"] == "" and len(entry["hooks"]) == 1
    assert entry["hooks"][0]["timeout"] == 30 and entry["hooks"][0]["shell"] == "bash"
    order = [json.dumps(e) for e in data["hooks"]["Stop"]]
    assert "verification_stop.py" in order[0] and "doctor_stop.py" in order[1] and "project_relay" in order[2]


def test_doctor_stop_has_no_shebang():
    from pathlib import Path
    assert not Path(doctor_stop.__file__).read_text(encoding="utf-8").startswith("#!")
