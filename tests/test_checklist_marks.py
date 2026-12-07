"""simplex checklist marks (SIMP-D1-110): an agent checklist pass's results go
into the dashboard runner as marks, for any registered project's checklist,
never over the user's marks, and never while evidence text sits in the file.

Hermetic: every test builds its own fake runner folder (server/checklist_steps.py
with a simple fingerprint, data/token) put in place of the checkout's dashboard/
folder, and serves the marks API on an ephemeral port in a thread. Nothing
here reaches the real dashboard or port 4317."""
import hashlib
import json
import os
import socket
import sys
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import checklist_marks
import project_resolver

DAY = "2026-10-01"
NAME = "01-2026-10-01_thing-manual-tests.md"
TOKEN = "tok-test-123"

CHECKLIST = """# Thing — manual tests

- [ ] **A1. The first step.**
      Pass: one.
- [ ] **A2. The second step.**
      Pass: two.
- [ ] **A3. The third step.**
      Pass: three.
- [ ] **B1. A step for the user.**
      Pass: four.
"""

STEPS_PY = '''
import hashlib
import re

def steps(text):
    out = []
    for i, line in enumerate(text.split("\\n")):
        m = re.match(r"- \\[[ xX]\\] \\*\\*([A-Z]+[0-9]+)\\.", line)
        if m:
            fp = "fp" + hashlib.sha256(line.encode("utf-8")).hexdigest()[:12]
            out.append({"id": m.group(1), "title": "", "line": i, "end": i, "fp": fp})
    return out
'''


def fp_of(text, sid):
    for line in text.split("\n"):
        if line.startswith(f"- [ ] **{sid}."):
            return "fp" + hashlib.sha256(line.encode("utf-8")).hexdigest()[:12]
    raise KeyError(sid)


class FakeRunner:
    """The runner's marks API: GET answers the stored marks, PUT with merge lays the sent
    marks over them. Every request is recorded (method, path, token header, body)."""

    def __init__(self):
        self.store = {}
        self.requests = []
        runner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, code, body):
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                runner.requests.append(("GET", self.path, self.headers.get("X-SM-Token"), None))
                if self.headers.get("X-SM-Token") != TOKEN:
                    return self._answer(401, {"error": "token"})
                marks = runner.store.get(self.path)
                self._answer(200, {"marks": marks, "sha256": None, "saved_at": None})

            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
                runner.requests.append(("PUT", self.path, self.headers.get("X-SM-Token"), body))
                if self.headers.get("X-SM-Token") != TOKEN:
                    return self._answer(401, {"error": "token"})
                merged = dict(runner.store.get(self.path) or {})
                merged.update(body["marks"])
                runner.store[self.path] = merged
                self._answer(200, {"sha256": body["sha256"], "saved_at": body["saved_at"], "marks": merged})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()

    def puts(self):
        return [r for r in self.requests if r[0] == "PUT"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def _closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def env(fake_projects, tmp_path, monkeypatch):
    """Project alpha with one pending checklist, a fake runner in place of the
    checkout's dashboard/ folder, and a fake marks server on an ephemeral port."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    for name in [m for m in sys.modules if m == "server" or m.startswith("server.")]:
        monkeypatch.delitem(sys.modules, name)
    dash = tmp_path / "fake_runner"
    (dash / "server").mkdir(parents=True)
    (dash / "server" / "__init__.py").write_text("", encoding="utf-8")
    (dash / "server" / "checklist_steps.py").write_text(STEPS_PY, encoding="utf-8")
    (dash / "data").mkdir()
    (dash / "data" / "token").write_text(TOKEN + "\n", encoding="utf-8")
    monkeypatch.setattr(checklist_marks, "DASHBOARD", dash)
    checklist = fake_projects["proj_dir"] / "testing" / DAY / NAME
    checklist.parent.mkdir(parents=True)
    # LF on every OS: fp_of() fingerprints the LF string, and Windows text mode would write CRLF.
    checklist.write_text(CHECKLIST, encoding="utf-8", newline="\n")
    runner = FakeRunner()
    monkeypatch.setenv("SIMPLEX_DASHBOARD_PORT", str(runner.port))
    yield {"dash": dash, "checklist": checklist, "runner": runner, "tmp": tmp_path,
           "url": f"/api/checklists/alpha/{DAY}/{NAME}/marks", "yaml": fake_projects["yaml"]}
    runner.close()


def _results(env, steps, checklist=None):
    path = env["tmp"] / "results.json"
    path.write_text(json.dumps({"checklist": str(checklist or env["checklist"]), "steps": steps}), encoding="utf-8")
    return str(path)


GOOD = {"A1": {"state": "pass", "seen": "[agent] printed one"},
        "A2": {"state": "fail", "seen": "[agent] printed nothing"},
        "A3": {"state": None, "seen": "[agent] needs a screen; for you"},
        "B1": {"state": None, "seen": ""}}


# ── sending ─────────────────────────────────────────────────────────────────

def test_sends_pass_fail_note_with_fp_sha_and_merge(env, capsys):
    assert checklist_marks.main([_results(env, GOOD)]) == 0
    out = capsys.readouterr().out.splitlines()
    # A3's note has no state: the runner page's meter does not count it as marked (view.tsx markCounts).
    assert out == [f"OK {NAME} (alpha): sent pass 1, fail 1, notes 1; kept 0 user mark(s); "
                   f"1 step(s) not sent by this pass; the runner holds 2 of 4 steps marked and 1 note(s)"]
    (method, path, token, body), = env["runner"].puts()
    assert path == env["url"] and token == TOKEN
    assert body["merge"] is True
    assert body["sha256"] == hashlib.sha256(env["checklist"].read_bytes()).hexdigest()
    assert set(body["marks"]) == {"A1", "A2", "A3"}          # B1: null + empty seen stays blank
    for sid in ("A1", "A2", "A3"):
        mark = body["marks"][sid]
        assert mark["fp"] == fp_of(CHECKLIST, sid)
        assert mark["seen"] == GOOD[sid]["seen"] and mark["state"] == GOOD[sid]["state"]
        assert mark["saved_at"] == body["saved_at"]


def test_readback_counts_as_the_runner_page_does(env, capsys):
    """The page shows a stored mark only on the step whose fingerprint it carries, and its meter
    counts a step as marked only when the mark has a state; a note is named apart, and the
    suffix is left out when there is none."""
    env["runner"].store[env["url"]] = {
        "B1": {"state": None, "seen": "[agent] an old note", "fp": "fp-old-text", "saved_at": 1}}   # stale fp
    steps = {"A1": {"state": "pass", "seen": "[agent] one"}, "A2": {"state": "fail", "seen": "[agent] two"}}
    assert checklist_marks.main([_results(env, steps)]) == 0
    assert capsys.readouterr().out.splitlines()[0].endswith("the runner holds 2 of 4 steps marked")
    steps["A3"] = {"state": None, "seen": "[agent] for you: needs a screen"}
    assert checklist_marks.main([_results(env, steps)]) == 0
    assert capsys.readouterr().out.splitlines()[0].endswith("the runner holds 2 of 4 steps marked and 1 note(s)")


def test_tilde_in_the_checklist_path_is_expanded(env, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(env["tmp"]))
    monkeypatch.setenv("USERPROFILE", str(env["tmp"]))
    rel = env["checklist"].relative_to(env["tmp"]).as_posix()
    assert checklist_marks.main([_results(env, GOOD, checklist=f"~/{rel}")]) == 0
    assert len(env["runner"].puts()) == 1


def test_user_marks_kept_agent_mark_replaced_and_readback_counts_current_fp(env, capsys):
    env["runner"].store[env["url"]] = {
        "A1": {"state": "pass", "seen": "", "fp": "fp-old-text", "saved_at": 1},                 # user: state, stale fp
        "A2": {"state": None, "seen": "it looked fine", "fp": fp_of(CHECKLIST, "A2"), "saved_at": 1},  # user: own words
        "A3": {"state": "fail", "seen": "[agent] old run", "fp": fp_of(CHECKLIST, "A3"), "saved_at": 1},  # agent's
    }
    steps = {sid: {"state": "pass", "seen": f"[agent] new {sid}"} for sid in ("A1", "A2", "A3")}
    assert checklist_marks.main([_results(env, steps)]) == 0
    out = capsys.readouterr().out
    (_, _, _, body), = env["runner"].puts()
    assert set(body["marks"]) == {"A3"}
    stored = env["runner"].store[env["url"]]
    assert stored["A1"]["state"] == "pass" and stored["A1"]["fp"] == "fp-old-text"
    assert stored["A2"]["seen"] == "it looked fine"
    assert stored["A3"]["seen"] == "[agent] new A3" and stored["A3"]["state"] == "pass"
    # A1's mark carries an old fingerprint, so the runner shows it on no step; A2 is the user's note.
    assert ("sent pass 1, fail 0, notes 0; kept 2 user mark(s); 1 step(s) not sent by this pass; "
            "the runner holds 1 of 4 steps marked and 1 note(s)") in out


def test_agent_mark_linked_to_an_issue_is_the_users(env, capsys):
    """A failed [agent] mark the user logged an issue or finding from is theirs: replacing it
    would drop the link."""
    env["runner"].store[env["url"]] = {
        "A2": {"state": "fail", "seen": "[agent] old", "fp": fp_of(CHECKLIST, "A2"), "issue": "ALPH-T9-001",
               "finding": 2, "saved_at": 1}}
    assert checklist_marks.main([_results(env, GOOD)]) == 0
    (_, _, _, body), = env["runner"].puts()
    assert set(body["marks"]) == {"A1", "A3"}
    assert env["runner"].store[env["url"]]["A2"]["issue"] == "ALPH-T9-001"
    assert "kept 1 user mark(s)" in capsys.readouterr().out


def test_brain_testing_folder_resolves_to_simplex_mind(env, monkeypatch, capsys):
    brain = env["tmp"] / "brain"
    monkeypatch.setattr(project_resolver, "_SIMPLEX_MIND_ENTRY",
                        dict(project_resolver._SIMPLEX_MIND_ENTRY, path=str(brain)))
    checklist = brain / "testing" / DAY / NAME
    checklist.parent.mkdir(parents=True)
    checklist.write_text(CHECKLIST, encoding="utf-8", newline="\n")
    assert checklist_marks.main([_results(env, GOOD, checklist=checklist)]) == 0
    assert f"OK {NAME} (simplex_mind):" in capsys.readouterr().out
    (_, path, _, _), = env["runner"].puts()
    assert path == f"/api/checklists/simplex_mind/{DAY}/{NAME}/marks"


def test_dry_run_sends_nothing(env, capsys):
    assert checklist_marks.main([_results(env, GOOD), "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [f"DRY RUN {NAME} (alpha): sent pass 1, fail 1, notes 1; kept 0 user mark(s); "
                   f"1 step(s) not sent by this pass; the runner holds 2 of 4 steps marked and 1 note(s)"]
    assert env["runner"].puts() == [] and env["runner"].store == {}
    assert not (env["dash"] / "data" / "marks").exists()


# ── server not answering ────────────────────────────────────────────────────

def test_server_down_writes_the_marks_file_merged(env, monkeypatch, capsys):
    monkeypatch.setenv("SIMPLEX_DASHBOARD_PORT", str(_closed_port()))
    marks_file = env["dash"] / "data" / "marks" / "alpha" / DAY / f"{NAME}.json"
    marks_file.parent.mkdir(parents=True)
    marks_file.write_text(json.dumps({"sha256": "0" * 64, "saved_at": 5, "marks": {
        "A1": {"state": "pass", "seen": "", "fp": fp_of(CHECKLIST, "A1"), "saved_at": 5},       # user's
        "B1": {"state": None, "seen": "[agent] old", "fp": fp_of(CHECKLIST, "B1"), "saved_at": 5},  # agent's, not resent
    }}), encoding="utf-8")
    assert checklist_marks.main([_results(env, GOOD)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [f"OK {NAME} (alpha): sent pass 0, fail 1, notes 1; kept 1 user mark(s); "
                   f"1 step(s) not sent by this pass; the runner holds 2 of 4 steps marked and 2 note(s)",
                   "(server not answering: marks file written directly)"]
    stored = json.loads(marks_file.read_text(encoding="utf-8"))
    assert set(stored) == {"sha256", "saved_at", "marks"}
    assert stored["sha256"] == hashlib.sha256(env["checklist"].read_bytes()).hexdigest()
    assert stored["marks"]["A1"] == {"state": "pass", "seen": "", "fp": fp_of(CHECKLIST, "A1"), "saved_at": 5}
    assert stored["marks"]["B1"]["seen"] == "[agent] old"                      # merged, not dropped
    assert stored["marks"]["A2"]["state"] == "fail" and stored["marks"]["A3"]["state"] is None
    assert stored["saved_at"] > 5
    if os.name != "nt":
        assert marks_file.stat().st_mode & 0o777 == 0o600
    assert not [p for p in marks_file.parent.iterdir() if p.name != marks_file.name]   # no temp file left
    assert env["runner"].requests == []


# ── refusals: exit 1, nothing sent ──────────────────────────────────────────

def _refused(env, capsys, argv):
    assert checklist_marks.main(argv) == 1
    out = capsys.readouterr().out
    assert env["runner"].requests == []
    assert not (env["dash"] / "data" / "marks").exists()
    return out


def test_agent_text_in_the_file_is_refused_with_its_line(env, capsys):
    env["checklist"].write_text(CHECKLIST.replace(
        "      Pass: one.\n", "      Pass: one.\n      [agent] PASS: printed one\n").replace(
        "      Pass: three.\n", "      Pass: three.\n    [agent] For you: needs a screen\n"), encoding="utf-8")
    out = _refused(env, capsys, [_results(env, GOOD)])
    path = env["checklist"]
    assert out.splitlines() == [
        f"ERROR {path}:5 holds agent evidence; evidence goes only into the runner's marks: remove it from the file first",
        f"ERROR {path}:10 holds agent evidence; evidence goes only into the runner's marks: remove it from the file first"]


@pytest.mark.parametrize("step, expect", [
    ({"state": "maybe", "seen": "[agent] x"}, "ERROR step A1: state must be pass, fail or null, not 'maybe'"),
    ({"state": "pass", "seen": "  "}, "ERROR step A1: pass needs a seen text starting with [agent]"),
    ({"state": "fail"}, "ERROR step A1: fail needs a seen text starting with [agent]"),
    ({"state": "pass", "seen": "printed one"}, "ERROR step A1: seen must start with [agent]"),
    ({"state": None, "seen": "a note"}, "ERROR step A1: seen must start with [agent]"),
])
def test_bad_step_results_are_refused(env, capsys, step, expect):
    out = _refused(env, capsys, [_results(env, {**GOOD, "A1": step})])
    assert out.splitlines() == [expect]


def test_unknown_step_ids_are_refused(env, capsys):
    out = _refused(env, capsys, [_results(env, {**GOOD, "Z9": {"state": "pass", "seen": "[agent] x"},
                                                "C2": {"state": None, "seen": ""}})])
    assert out.splitlines() == ["ERROR unknown step id(s): Z9, C2"]


def test_completed_checklist_is_refused(env, capsys):
    done = env["checklist"].parent / "completed" / NAME
    done.parent.mkdir()
    done.write_text(CHECKLIST, encoding="utf-8")
    out = _refused(env, capsys, [_results(env, GOOD, checklist=done)])
    assert out.startswith("ERROR ") and "is a completed checklist; the runner treats it as read only" in out


def test_path_outside_every_testing_root_is_refused(env, capsys):
    stray = env["tmp"] / "elsewhere" / DAY / NAME
    stray.parent.mkdir(parents=True)
    stray.write_text(CHECKLIST, encoding="utf-8")
    out = _refused(env, capsys, [_results(env, GOOD, checklist=stray)])
    assert out.startswith("ERROR ") and "is under no registered project's testing folder" in out


def test_no_dashboard_in_the_checkout_is_refused(env, monkeypatch, capsys):
    missing = env["tmp"] / "no-dashboard"
    monkeypatch.setattr(checklist_marks, "DASHBOARD", missing)
    out = _refused(env, capsys, [_results(env, GOOD)])
    assert out.splitlines() == [f"ERROR no dashboard in this checkout ({missing} has no server/checklist_steps.py); "
                                "the runner holds the marks"]


def test_the_runner_is_this_checkouts_dashboard_folder():
    """SIMP-D2-241: the runner is found in the checkout, never through projects.yaml."""
    root = Path(checklist_marks.__file__).resolve().parents[3]
    assert checklist_marks.DASHBOARD == root / "dashboard"
    assert (root / "dashboard" / "server" / "checklist_steps.py").is_file()
