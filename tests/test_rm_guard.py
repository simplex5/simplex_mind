"""Rm guard hook contract (SIMP-D1-206): a delete Claude Code would stop to ask the user
about is DENIED at PreToolUse in every permission mode, with advice on how to rewrite it;
a delete of files named in full runs untouched. In a bypassPermissions session the
PermissionRequest hook answers any Bash/Monitor prompt with a deny, so nothing waits on a
user who may not be there; in every other mode it stays silent. Both fail open and log to
hooks.db. The commands below are strings handed to the parser: none is ever run."""
import contextlib
import io
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import rm_guard
from memory import hook_state

AGENT_SKILLS = Path(rm_guard.__file__).resolve().parent


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A fake home with a project folder in it; the hook's cwd is a folder of the project.
    Paths go into commands with forward slashes, as the Bash tool writes them."""
    home = tmp_path / "home"
    cwd = home / "proj" / "sub"
    cwd.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    names = {"H": home.as_posix(), "C": cwd.as_posix(), "P": (home / "proj").as_posix(),
             "O": (tmp_path / "other").as_posix()}

    def fill(command):
        """{H} {C} {P} {O} filled in; every other brace ({}, ${D}) left as written."""
        for key, value in names.items():
            command = command.replace("{%s}" % key, value)
        return command

    def evaluate(command):
        return rm_guard.evaluate(fill(command), str(cwd))

    def run(payload):
        payload = {"session_id": "s1", "cwd": str(cwd), **payload}
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(payload).encode())))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rm_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def pre(command, tool_name="Bash"):
        return run({"hook_event_name": "PreToolUse", "tool_name": tool_name,
                    "tool_input": {"command": fill(command)}})

    def request(mode, tool_name="Bash", command="rm -rf x"):
        payload = {"hook_event_name": "PermissionRequest", "tool_name": tool_name,
                   "tool_input": {"command": command}}
        if mode is not None:
            payload["permission_mode"] = mode
        return run(payload)

    return SimpleNamespace(evaluate=evaluate, run=run, pre=pre, request=request, names=names)


def _events(check=None):
    if not Path(hook_state.DB_PATH).exists():
        return []
    con = sqlite3.connect(hook_state.DB_PATH)
    rows = con.execute("SELECT check_name, outcome, reason FROM hook_events WHERE hook='rm_guard'").fetchall()
    con.close()
    return [(o, r) for c, o, r in rows if check is None or c == check]


# ------------------------------------------------------------------ decisions

DENY = [
    # a glob or a trailing slash after a variable or a command substitution
    ("rm -f $D/*.tsx", "variable-glob"),
    ("rm -rf ${D}/", "variable-glob"),
    ('rm -rf "$D"/*', "variable-glob"),
    ("rm -rf $(pwd)/x/*", "variable-glob"),
    ("rm -f $D/a?.tsx", "variable-glob"),
    ("rm -f $D/[ab].tsx", "variable-glob"),
    ("rm -rf $D/", "variable-glob"),
    ("rmdir $D/", "variable-glob"),
    ("rm -f `pwd`/*.o", "variable-glob"),
    # protected targets
    ("rm -rf /", "protected-target"),
    ("rm -rf /*", "protected-target"),
    ("rm -rf ~", "protected-target"),
    ("rm -rf ~/", "protected-target"),
    ("rm -rf $HOME", "protected-target"),
    ("rm -rf ${HOME}", "protected-target"),
    ("rm -rf .", "protected-target"),
    ("rm -rf ./", "protected-target"),
    ("rm -rf ..", "protected-target"),
    ("rm -rf ../", "protected-target"),
    ("rm -f *", "protected-target"),
    ("rm -rf .*", "protected-target"),
    ('rm -rf "."', "protected-target"),
    ("rm -rf -- .", "protected-target"),
    # the working folder or a parent of it (literal paths only)
    ("rm -rf {C}", "working-folder"),
    ("rm -rf {C}/", "working-folder"),
    ("rm -rf {P}", "working-folder"),
    ("rm -rf {H}", "working-folder"),
    ("rm -rf ~/proj", "working-folder"),
    ("rm -rf $HOME/proj", "working-folder"),
    ("rm -rf ../../proj", "working-folder"),
    ("cd {O} && rm -rf ../other", "working-folder"),
    # Claude Code's mounted-drive paths (memory SIMP-M-D1-257), each placeholder one segment
    ("rm -rf /mnt", "mount-root"),
    ("rm -rf /mnt/data", "mount-root"),
    ("rm -rf /mnt/c/Users", "mount-root"),
    ("rm -rf /media", "mount-root"),
    ("rm -rf /media/usb", "mount-root"),
    ("rm -rf /media/simplex/USB", "mount-root"),
    ("rm -rf /media/simplex/USB/build", "mount-root"),
    ("rm -rf /run/media", "mount-root"),
    ("rm -rf /run/media/stick", "mount-root"),
    ("rm -rf /run/media/simplex/USB", "mount-root"),
    ("rm -rf /run/media/simplex/USB/build", "mount-root"),
    ("rm -rf /Volumes", "mount-root"),
    ("rm -rf /Volumes/Backup", "mount-root"),
    ("rm -rf /Volumes/USB/build", "mount-root"),
    ("rm -rf /System/Volumes", "mount-root"),
    ("rm -rf /System/Volumes/Data", "mount-root"),
    ("rm -rf /System/Volumes/Data/x", "mount-root"),
    # a trailing /* or /.* removes the folder before it, which goes through the same checks
    ("rm -rf ./*", "protected-target"),
    ("rm -rf ./.*", "protected-target"),
    ("rm -rf ~/*", "protected-target"),
    ("rm -rf ../*", "protected-target"),
    ("rm -rf {C}/*", "working-folder"),
    ("rm -rf {P}/*", "working-folder"),
    ("rm -rf {P}/.*", "working-folder"),
    ("rm -rf ~/proj/*", "working-folder"),
    ("rm /Volumes/USB/build/*", "mount-root"),
    ("rm -rf /media/simplex/USB/*", "mount-root"),
    ("rm -rf /mnt/data/*", "mount-root"),
    # deletes Claude Code's check cannot follow
    ("echo $(rm -f a.txt)", "rm-in-subshell"),
    ('echo "$(rm -f a.txt)"', "rm-in-subshell"),
    ("echo `rm -f a.txt`", "rm-in-subshell"),
    ("(rm -f a.txt)", "rm-in-subshell"),
    ("(cd build && rm -f a.o)", "rm-in-subshell"),
    ("bash -c 'rm -f a.txt'", "rm-in-shell-string"),
    ('sh -c "rm -f a.txt"', "rm-in-shell-string"),
    ("bash -lc 'cd x; rm -f a.txt'", "rm-in-shell-string"),
    ("eval rm -f a.txt", "rm-in-shell-string"),
    ("cd a && rm -f x.txt && cd b", "several-cd"),
    ("cd a; cd b; rm -f x.txt", "several-cd"),
    # rm reached through a launcher, xargs or find -exec
    ("sudo rm -rf /", "protected-target"),
    ("sudo -u root rm -rf /", "protected-target"),
    ("env A=1 rm -rf .", "protected-target"),
    ("command rm -rf .", "protected-target"),
    ("nohup rm -rf .", "protected-target"),
    ("time rm -rf .", "protected-target"),
    ("/bin/rm -rf .", "protected-target"),
    ("ls | xargs rm -f $D/*", "variable-glob"),
    ("find . -name x -exec rm -rf . \\;", "protected-target"),
    # every separator, and a joined line continuation
    ("ls; rm -f $D/*.tsx", "variable-glob"),
    ("ls && rm -f $D/*.tsx", "variable-glob"),
    ("false || rm -f $D/*.tsx", "variable-glob"),
    ("ls | rm -f $D/*.tsx", "variable-glob"),
    ("ls\nrm -f $D/*.tsx", "variable-glob"),
    ("rm -f a.txt \\\n  $D/*.tsx", "variable-glob"),
    # a delete after a here-document is still read
    ("cat > a.txt <<'EOF'\nplain text\nEOF\nrm -f $D/*.tsx", "variable-glob"),
]

PASS = [
    "rm -f dir/a.tsx dir/b.tsx",
    "rm -f build/*.o",
    'rm -f "$D/a.tsx"',
    "rm -f $D/a.tsx",
    "rm -rf $D",
    "rm -rf node_modules",
    "rm -rf {O}/build",
    "rm -rf /mnt/data/proj/build",
    "rm -rf /mnt/c/Users/me",
    "rm -rf /media/simplex/USB/build/out",
    "rm -rf /Volumes/USB/build/out",
    "rm -rf /System/Volumes/Data/x/y",
    "rm -rf build/*",
    "rm -rf {C}/build/*",
    "rm -f {P}/*.log",
    "rm /Volumes/USB/build/out/*",
    "rm -f a.txt 2>/dev/null",
    "rmdir empty",
    "cd build && rm -f a.o",
    "find . -name '*.o' -exec rm {} \\;",
    "ls | xargs rm -f",
    "command -v rm",
    "grep rm file.txt",
    "git rm --cached x",
    "npm run rm",
    "cat rm.txt",
    "echo rm -rf /",
    "ls && echo 'rm -rf /'",
    # a here-document's body is data (SIMP-D1-206: the guard's own build tripped on one)
    "venv/bin/python - <<'EOF'\nprint('(rm -rf /)', `rm -f $D/*`)\nEOF",
    "cat <<-EOF > notes.txt\n\trm -rf .\n\techo $(rm -f x)\n\tEOF\nls",
    "cat <<EOF\nrm -f $D/*.tsx\nEOF",
]


@pytest.mark.parametrize("command,reason", DENY)
def test_denied(env, command, reason):
    decision = env.evaluate(command)
    assert decision is not None and decision[0] == reason, decision


@pytest.mark.parametrize("command", PASS)
def test_allowed(env, command):
    assert env.evaluate(command) is None


def test_the_reported_segment_is_the_delete(env):
    assert env.evaluate("ls -la && rm -f $D/*.tsx; echo done") == ("variable-glob", "rm -f $D/*.tsx")


# ------------------------------------------------------------------ PreToolUse output

@pytest.mark.parametrize("tool_name", ["Bash", "Monitor"])
def test_pre_tool_use_deny_json(env, tool_name):
    rc, out = env.pre("rm -f $D/*.tsx", tool_name)
    assert rc == 0
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse" and hso["permissionDecision"] == "deny"
    reason = hso["permissionDecisionReason"]
    assert reason.startswith("[rm-guard: denied 'rm -f $D/*.tsx' — a wildcard or trailing slash after a variable]")
    assert "`rm -f dir/a.tsx dir/b.tsx`" in reason and "one `cd` per command" in reason
    assert reason.rstrip().endswith("Or leave scratch files where they are.")
    assert len(rm_guard.ADVICE.splitlines()) == 2
    assert out["systemMessage"].startswith("[rm-guard: denied")
    assert _events("invocation") == [("fired", "variable-glob")]


def test_pre_tool_use_allows_silently_and_logs(env):
    assert env.pre("rm -f dir/a.tsx dir/b.tsx") == (0, None)
    assert _events("invocation") == [("skipped", "allowed")]


def test_ungated_tool_is_ignored(env):
    assert env.pre("rm -rf /", tool_name="PowerShell") == (0, None)
    assert env.pre("rm -rf /", tool_name="Read") == (0, None)
    assert _events() == []


def test_prefilter_miss_prints_nothing_and_logs_nothing(env):
    assert env.pre("ls -la && git status") == (0, None)
    assert _events() == []


def test_prefilter_miss_imports_nothing_heavy(env):
    """Every shell call reaches the hook; a miss must not import hook_state."""
    probe = ("import sys; sys.path.insert(0, sys.argv[1]); import rm_guard; rc = rm_guard.main(); "
             "print(rc, any(m.endswith('hook_state') for m in sys.modules))")
    payload = json.dumps({"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                          "tool_input": {"command": "ls -la"}, "cwd": env.names["C"]})
    out = subprocess.run([sys.executable, "-c", probe, str(AGENT_SKILLS)], input=payload,
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.stdout.strip() == "0 False", out.stderr


def test_a_broken_decision_is_degraded_and_exits_zero(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(rm_guard, "evaluate", boom)
    rc, out = env.pre("rm -f $D/*.tsx")
    assert rc == 0
    assert out == {"systemMessage": "[rm-guard degraded: RuntimeError — run doctor.py]"}
    assert _events("invocation") == [("degraded", "RuntimeError")]


@pytest.mark.parametrize("raw", [b"not json", b"[1, 2]", b""])
def test_unparseable_payload_fails_open(env, monkeypatch, raw):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(raw)))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert rm_guard.main() == 0
    assert buf.getvalue() == ""


# ------------------------------------------------------------------ PermissionRequest

@pytest.mark.parametrize("tool_name", ["Bash", "Monitor"])
def test_permission_request_denied_in_bypass_mode(env, tool_name):
    command = "rm -rf " + "x" * 300
    rc, out = env.request("bypassPermissions", tool_name, command)
    assert rc == 0
    assert set(out) == {"hookSpecificOutput"}
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PermissionRequest"
    assert set(hso["decision"]) == {"behavior", "message"}          # no interrupt
    assert hso["decision"]["behavior"] == "deny"
    message = hso["decision"]["message"]
    assert f"'{command[:200]}'" in message and command[:201] not in message
    assert message.endswith(rm_guard.ADVICE)
    assert _events("permission_request") == [("fired", f"bypassPermissions:{tool_name}")]


@pytest.mark.parametrize("mode", ["default", "acceptEdits", "plan", "auto", "dontAsk", None])
def test_permission_request_silent_in_other_modes(env, mode):
    assert env.request(mode) == (0, None)
    assert _events("permission_request") == [("skipped", f"{mode or 'no-mode'}:Bash")]


def test_permission_request_ignores_other_tools_but_logs_them(env):
    assert env.request("bypassPermissions", tool_name="Write") == (0, None)
    assert _events("permission_request") == [("skipped", "bypassPermissions:Write")]


def _break_logging(monkeypatch):
    def boom():
        raise RuntimeError("forced")
    monkeypatch.setattr(rm_guard, "_hook_state", boom)


def test_permission_request_denies_when_logging_fails(env, monkeypatch):
    """Logging decides nothing: a broken hook_state still leaves the bypass prompt answered."""
    _break_logging(monkeypatch)
    rc, out = env.request("bypassPermissions")
    assert rc == 0
    assert out["hookSpecificOutput"]["decision"]["behavior"] == "deny"
    assert out["systemMessage"] == "[rm-guard degraded: RuntimeError — run doctor.py]"
    assert env.request("default") == (0, {"systemMessage": "[rm-guard degraded: RuntimeError — run doctor.py]"})


def test_pre_tool_use_denies_when_logging_fails(env, monkeypatch):
    _break_logging(monkeypatch)
    rc, out = env.pre("rm -f $D/*.tsx")
    assert rc == 0
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert out["systemMessage"].endswith("[rm-guard degraded: RuntimeError — run doctor.py]")
    assert env.pre("rm -f a.txt") == (0, {"systemMessage": "[rm-guard degraded: RuntimeError — run doctor.py]"})


def test_doctor_requires_the_registration(tmp_path):
    import doctor
    root = tmp_path / "brainroot"
    (root / ".claude").mkdir(parents=True)
    names = ("session_digest.py protocol_gate.py conversation_ingest.py pretooluse_gate.py push_guard.py "
             "pip_guard.py memory_recall.py evidence_capture.py verification_stop.py agent_guard.py doctor_stop.py "
             "private_data_guard.py rule_guard.py quick_loop_guard.py")
    settings = root / ".claude" / "settings.json"
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names}]}]}}), encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.FAIL and "rm_guard.py" in res["detail"]
    settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": names + " rm_guard.py"}]}]}}),
                        encoding="utf-8")
    res = doctor.check_hooks(root)
    assert res["level"] == doctor.OK and "rm-guard" in res["detail"]
