"""Agent office server and command (SIMP-D2-161): the page, the event stream,
loopback-only access, a clean stop — against a fake reader and a temp office
folder, on a free port. Plus one real background start, and the committed page
bundle matching its source."""
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from agent_office import bundle_info, office_cmd, office_server
from simplex_cli import cli


class FakeWatcher:
    def __init__(self, dirs=("watched",)):
        self.dirs = list(dirs)
        self.pending = []
        self.room = []
        self.errors = 0
        self.last_error = ""

    def poll(self):
        events, self.pending = self.pending, []
        return events

    def alive(self):
        return list(self.room)


@pytest.fixture
def office_dir(tmp_path):
    root = tmp_path / "office"
    (root / "dist" / "assets").mkdir(parents=True)
    (root / "public" / "sprites" / "characters").mkdir(parents=True)
    (root / "public" / "rooms").mkdir(parents=True)
    (root / "dist" / "index.html").write_text("<!doctype html><title>office</title>", encoding="utf-8")
    (root / "dist" / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (root / "public" / "sprites" / "characters" / "dev-1-front-left.png").write_bytes(b"\x89PNG1")
    (root / "public" / "rooms" / "office-day.png").write_bytes(b"\x89PNG2")
    (root / "secret.txt").write_text("outside both roots", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the office", encoding="utf-8")
    return root


@pytest.fixture
def running(office_dir):
    """A live server on a free port with a fake reader, served the way main()
    serves it (the port is freed when it stops)."""
    watcher = FakeWatcher()
    office = office_server.Office(watcher, office_dir=office_dir, instance_id="test-instance")
    httpd = office_server.build_server(office, 0)
    thread = threading.Thread(target=office_server.serve, args=(httpd, 0.05), daemon=True)
    thread.start()
    yield SimpleNamespace(office=office, watcher=watcher, port=httpd.server_address[1],
                          thread=thread, httpd=httpd)
    office.close()
    httpd.shutdown()
    thread.join(timeout=5)


def _request(port, method, path, headers=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def _free_port():
    """A free port below every OS's ephemeral range (Linux from 32768, Windows and macOS from 49152): a port the
    OS hands out for bind(0) could be taken by a parallel test's server between this check and the office's own
    bind, which failed the real-office test with 'busy' once the dashboard's server tests joined the run
    (SIMP-D2-241)."""
    import random
    for port in random.sample(range(20000, 32000), 200):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("no free port in 20000-31999")


class _Stranger:
    """Something that is not the office, listening on a port. `reply` is what
    it sends back to each connection (None = accept and say nothing)."""

    def __init__(self, reply):
        self.reply = reply
        self.requests = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self._held = []
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            if self.reply is None:
                self._held.append(conn)  # keep it open, never answer
                continue
            try:
                self.requests.append(conn.recv(4096))
                conn.sendall(self.reply)
            finally:
                conn.close()

    def close(self):
        for conn in self._held:
            conn.close()
        self.sock.close()


@pytest.fixture
def stranger():
    made = []

    def make(reply):
        made.append(_Stranger(reply))
        return made[-1]

    yield make
    for s in made:
        s.close()


# ── page and images ─────────────────────────────────────────────────────────

def test_health(running):
    running.watcher.room = [{"id": "agent-a", "name": "x", "role": "x", "task": "t"}]
    running.office.tick()
    status, _, body = _request(running.port, "GET", "/health")
    payload = json.loads(body)
    assert status == 200
    assert payload["app"] == "simplex-office" and payload["agents"] == 1 and payload["watching"] == 1
    assert "test-instance" not in json.dumps(payload)


def test_health_answers_while_a_reader_pass_is_running(running):
    """`up`, `down` and `status` read /health; a slow pass must not make the office look stopped."""
    with running.office._lock:
        assert _request(running.port, "GET", "/health")[0] == 200


def test_page_comes_from_dist_with_a_same_origin_policy(running):
    for path in ("/", "/?sim", "/index.html"):
        status, headers, body = _request(running.port, "GET", path)
        assert status == 200 and b"<title>office</title>" in body
        assert headers["Content-Type"].startswith("text/html")
        assert "default-src 'self'" in headers["Content-Security-Policy"]
        assert "connect-src 'self'" in headers["Content-Security-Policy"]
    status, headers, _ = _request(running.port, "GET", "/assets/app.js")
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")


def test_images_come_from_public(running):
    status, headers, body = _request(running.port, "GET", "/sprites/characters/dev-1-front-left.png")
    assert (status, body, headers["Content-Type"]) == (200, b"\x89PNG1", "image/png")
    assert "max-age" in headers["Cache-Control"]
    status, _, body = _request(running.port, "GET", "/rooms/office-day.png?v=2")
    assert (status, body) == (200, b"\x89PNG2")


@pytest.mark.parametrize("path", [
    "/../secret.txt", "/sprites/../../secret.txt", "/%2e%2e/secret.txt", "/sprites/%2e%2e/%2e%2e/secret.txt",
    "/..%5csecret.txt", "/sprites/..%2f..%2fsecret.txt", "/secret.txt", "/assets/", "/sprites",
    "/nothing-here.js", "/C:%5cWindows%5cwin.ini", "/assets/app.js%00.png", "/" + "a" * 300,
])
def test_nothing_outside_dist_and_public_is_served(running, path):
    status, _, body = _request(running.port, "GET", path)
    assert status == 404
    assert b"outside" not in body


def test_resolve_static_unit(office_dir):
    assert office_server.resolve_static(office_dir, "/").name == "index.html"
    assert office_server.resolve_static(office_dir, "/rooms/office-day.png").parent.name == "rooms"
    assert office_server.resolve_static(office_dir, "/rooms/../../secret.txt") is None
    assert office_server.resolve_static(office_dir, "/dist/index.html") is None


def test_missing_bundle_says_how_to_build_it(running, office_dir):
    (office_dir / "dist" / "index.html").unlink()
    status, _, body = _request(running.port, "GET", "/")
    assert status == 503 and b"npm run build" in body


# ── loopback only ───────────────────────────────────────────────────────────

def test_foreign_host_header_is_refused(running):
    for path in ("/", "/health", "/events"):
        status, _, _ = _request(running.port, "GET", path, headers={"Host": "evil.example"})
        assert status == 403
    status, _, _ = _request(running.port, "GET", "/health",
                            headers={"Host": f"localhost:{running.port}"})
    assert status == 200


def test_requests_another_site_makes_through_the_browser_are_refused(running):
    for path in ("/health", "/events", "/"):
        assert _request(running.port, "GET", path, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert _request(running.port, "GET", path, headers={"Origin": "http://evil.example"})[0] == 403
    assert _request(running.port, "GET", "/health", headers={"Sec-Fetch-Site": "same-origin"})[0] == 200
    assert _request(running.port, "GET", "/", headers={"Sec-Fetch-Site": "none"})[0] == 200


def test_server_binds_loopback_only(running):
    assert running.httpd.server_address[0] == "127.0.0.1"


def test_server_binds_without_a_reverse_dns_lookup(office_dir, monkeypatch):
    """HTTPServer.server_bind calls socket.getfqdn() between bind and listen; where
    reverse DNS is slow the port refuses every connection meanwhile (SIMP-D2-173)."""
    def no_dns(*_):
        raise AssertionError("socket.getfqdn was called")

    monkeypatch.setattr(socket, "getfqdn", no_dns)
    office = office_server.Office(FakeWatcher(), office_dir=office_dir, instance_id="test-instance")
    httpd = office_server.build_server(office, 0)
    thread = threading.Thread(target=office_server.serve, args=(httpd, 0.05), daemon=True)
    thread.start()
    try:
        assert httpd.server_name == "127.0.0.1"
        assert httpd.server_port == httpd.server_address[1]
        assert _request(httpd.server_address[1], "GET", "/health")[0] == 200
    finally:
        office.close()
        httpd.shutdown()
        thread.join(timeout=5)


# ── the event stream ────────────────────────────────────────────────────────

def _open_stream(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/events")
    response = conn.getresponse()
    assert response.status == 200
    assert response.getheader("Content-Type").startswith("text/event-stream")
    return conn, response


def _next_event(response):
    while True:
        line = response.fp.readline()
        assert line, "stream closed"
        if line.startswith(b"data: "):
            return json.loads(line[len(b"data: "):])


def test_stream_starts_with_a_snapshot_then_carries_events(running):
    running.watcher.room = [{"id": "agent-old", "name": "Explore", "role": "Explore",
                             "task": "Map the repo", "status": "reading a.py"}]
    conn, response = _open_stream(running.port)
    try:
        snapshot = _next_event(response)
        assert snapshot["type"] == "snapshot" and snapshot["mcpServers"] == []
        assert [(a["id"], a["role"], a["task"], a["status"]) for a in snapshot["activeAgents"]] == [
            ("agent-old", "Explore", "Map the repo", "reading a.py")]
        assert isinstance(snapshot["activeAgents"][0]["spawnedAt"], int)

        running.watcher.pending = [
            {"type": "agent_spawned", "agent": {"id": "agent-new", "name": "scribe",
                                                "role": "scribe", "task": "File tickets"}},
            {"type": "agent_working", "agentId": "agent-new", "status": "running: simplex ticket list"},
            {"type": "agent_completed", "agentId": "agent-new", "result": "done"},
        ]
        running.office.tick()
        spawned, working, completed = (_next_event(response) for _ in range(3))
        assert spawned["agent"]["state"] == "new-hire" and spawned["agent"]["id"] == "agent-new"
        assert isinstance(spawned["agent"]["spawnedAt"], int) and isinstance(spawned["timestamp"], int)
        assert working == {"type": "agent_working", "agentId": "agent-new",
                           "status": "running: simplex ticket list", "timestamp": working["timestamp"]}
        assert completed["result"] == "done"
    finally:
        conn.close()


def test_every_open_page_gets_every_event(running):
    first, second = _open_stream(running.port), _open_stream(running.port)
    try:
        _next_event(first[1]), _next_event(second[1])  # snapshots
        running.watcher.pending = [{"type": "agent_working", "agentId": "agent-a", "status": "x"}]
        running.office.tick()
        assert _next_event(first[1])["status"] == "x"
        assert _next_event(second[1])["status"] == "x"
        assert json.loads(_request(running.port, "GET", "/health")[2])["clients"] == 2
    finally:
        first[0].close(), second[0].close()


def test_a_page_that_stops_reading_is_told_to_reconnect(office_dir, monkeypatch):
    """Its queue fills, it leaves the roster, and its stream is flagged to close —
    the page then reconnects and gets a fresh snapshot instead of missing events."""
    monkeypatch.setattr(office_server, "CLIENT_QUEUE_MAX", 3)
    watcher = FakeWatcher()
    office = office_server.Office(watcher, office_dir=office_dir)
    stuck, reading = office.subscribe(), office.subscribe()
    for n in range(4):
        reading.events.get_nowait()  # this page keeps up
        watcher.pending = [{"type": "agent_working", "agentId": "agent-a", "status": str(n)}]
        office.tick()
    assert stuck.dropped.is_set() and not reading.dropped.is_set()
    assert office.health()["clients"] == 1


def test_reader_trouble_shows_in_health_and_the_office_keeps_running(running):
    running.watcher.errors, running.watcher.last_error = 2, "RuntimeError on agent-x"
    running.office.tick()
    assert json.loads(_request(running.port, "GET", "/health")[2])["reader_errors"] == 2


# ── stopping ────────────────────────────────────────────────────────────────

def test_shutdown_needs_the_instance_id_and_the_same_origin(running):
    headers = {office_server.INSTANCE_HEADER: "wrong"}
    assert _request(running.port, "POST", "/shutdown", headers=headers)[0] == 403
    assert _request(running.port, "POST", "/shutdown")[0] == 403
    headers = {office_server.INSTANCE_HEADER: "test-instance", "Origin": "http://evil.example"}
    assert _request(running.port, "POST", "/shutdown", headers=headers)[0] == 403
    assert _request(running.port, "POST", "/anything-else",
                    headers={office_server.INSTANCE_HEADER: "test-instance"})[0] == 404
    assert _request(running.port, "GET", "/health")[0] == 200  # still up

    headers = {office_server.INSTANCE_HEADER: "test-instance"}
    assert _request(running.port, "POST", "/shutdown", headers=headers)[0] == 200
    running.thread.join(timeout=5)
    assert not running.thread.is_alive()
    assert office_cmd.probe(running.port)[0] == office_cmd.FREE  # the port is really released


# ── simplex office up | down | status ───────────────────────────────────────

@pytest.fixture
def cmd_env(tmp_path, monkeypatch):
    monkeypatch.setattr(office_cmd, "STATE_FILE", tmp_path / "state" / "office_state.json")
    monkeypatch.setattr(office_cmd, "LOG_FILE", tmp_path / "logs" / "office.log")
    monkeypatch.setattr(office_cmd, "PROBE_TIMEOUT_S", 0.5)

    def run(*argv):
        monkeypatch.setattr(sys, "argv", ["simplex office"] + list(argv))
        return office_cmd.main()

    def set_state(**state):
        office_cmd.write_state(state)

    return SimpleNamespace(run=run, state=office_cmd.STATE_FILE, set_state=set_state, tmp=tmp_path)


def test_cli_entries():
    assert cli.COMMANDS[("office", "up")] == ("agent_office.office_cmd", ["up"])
    assert cli.COMMANDS[("office", "down")] == ("agent_office.office_cmd", ["down"])
    assert cli.COMMANDS[("office", "status")] == ("agent_office.office_cmd", ["status"])


def test_probe_tells_office_stranger_busy_and_free_apart(running, stranger):
    what, health = office_cmd.probe(running.port)
    assert what == office_cmd.OFFICE and health["app"] == "simplex-office"
    assert office_cmd.probe(_free_port()) == (office_cmd.FREE, {})
    other_http = stranger(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\n{}")
    assert office_cmd.probe(other_http.port) == (office_cmd.OTHER, {})
    not_http = stranger(b"SSH-2.0-OpenSSH_9.6\r\n")
    assert office_cmd.probe(not_http.port) == (office_cmd.OTHER, {})
    silent = stranger(None)
    assert office_cmd.probe(silent.port, timeout=0.3) == (office_cmd.BUSY, {})


def test_status_and_up_against_a_running_office(running, cmd_env, capsys):
    assert cmd_env.run("status", "--port", str(running.port)) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"RUNNING http://127.0.0.1:{running.port} - 0 agent(s) in the room, "
                          f"0 page(s) open, watching 1 folder(s), pid {os.getpid()}")
    assert "WARN" not in out
    assert cmd_env.run("up", "--port", str(running.port)) == 0
    assert "already running" in capsys.readouterr().out
    assert not cmd_env.state.exists()  # nothing was started, nothing recorded


def test_an_office_watching_no_folder_says_so(running, cmd_env, capsys):
    running.watcher.dirs = []
    assert cmd_env.run("status", "--port", str(running.port)) == 0
    out = capsys.readouterr().out
    assert "watching 0 folder(s)" in out and "WARN the office is watching 0 folders" in out
    assert "simplex office up --all" in out


def test_status_when_nothing_is_running(cmd_env, capsys):
    port = _free_port()
    assert cmd_env.run("status", "--port", str(port)) == 0
    assert capsys.readouterr().out.startswith(f"STOPPED nothing on port {port}")


def test_a_listener_that_does_not_answer_is_never_reported_as_stopped(cmd_env, stranger, capsys):
    silent = stranger(None)
    cmd_env.set_state(port=silent.port, instance="x")
    assert cmd_env.run("status") == 0
    assert capsys.readouterr().out.startswith("BUSY ")
    assert cmd_env.run("down") == 1
    assert "did not answer" in capsys.readouterr().err
    assert cmd_env.state.exists()  # still the only way to stop a busy office
    assert cmd_env.run("up", "--port", str(silent.port)) == 1
    assert "nothing was started" in capsys.readouterr().err
    assert json.loads(cmd_env.state.read_text(encoding="utf-8"))["instance"] == "x"


def test_up_refuses_without_a_bundle(cmd_env, capsys):
    assert cmd_env.run("up", "--port", str(_free_port()),
                       "--office-dir", str(cmd_env.tmp / "no-office-here")) == 1
    assert "page bundle is missing" in capsys.readouterr().err
    assert not cmd_env.state.exists()


def test_up_refuses_a_second_office_for_the_same_checkout(running, cmd_env, office_dir, capsys):
    cmd_env.set_state(port=running.port, instance="test-instance")
    assert cmd_env.run("up", "--port", str(_free_port()), "--office-dir", str(office_dir)) == 1
    assert f"already running on port {running.port}" in capsys.readouterr().err
    assert json.loads(cmd_env.state.read_text(encoding="utf-8"))["port"] == running.port


def test_down_stops_the_office_it_has_the_id_for(running, cmd_env, capsys):
    cmd_env.set_state(port=running.port, instance="not-the-id")
    assert cmd_env.run("down") == 1
    assert "refused to stop" in capsys.readouterr().err
    assert running.thread.is_alive() and cmd_env.state.exists()

    cmd_env.set_state(port=running.port, instance="test-instance")
    assert cmd_env.run("down") == 0
    # the server shares this test's stdout, so its own log line comes first
    assert capsys.readouterr().out.strip().endswith("OK office stopped")
    assert not cmd_env.state.exists()
    running.thread.join(timeout=5)
    assert not running.thread.is_alive()


def test_down_when_nothing_is_running_clears_stale_state(cmd_env, capsys):
    cmd_env.set_state(port=_free_port(), instance="x")
    assert cmd_env.run("down") == 0
    assert "not running" in capsys.readouterr().out
    assert not cmd_env.state.exists()


def test_down_never_sends_the_instance_id_to_a_stranger(cmd_env, stranger, capsys):
    other = stranger(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\n{}")
    cmd_env.set_state(port=other.port, instance="secret-instance-id")
    assert cmd_env.run("down") == 0
    assert "not the office" in capsys.readouterr().out
    assert not cmd_env.state.exists()
    sent = b"".join(other.requests)
    assert b"GET /health" in sent
    assert b"shutdown" not in sent and b"secret-instance-id" not in sent


def test_spawn_starts_a_detached_process_that_writes_to_the_log(tmp_path):
    """The background-start flags are valid on this OS (the only OS-specific code)."""
    log_path = tmp_path / "spawn.log"
    with open(log_path, "ab") as log:
        process = office_cmd._spawn([sys.executable, "-c", "print('office-spawn-ok')"],
                                    dict(os.environ), log)
    assert process.wait(timeout=30) == 0
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and b"office-spawn-ok" not in log_path.read_bytes():
        time.sleep(0.1)
    assert b"office-spawn-ok" in log_path.read_bytes()


def _office_log_tail(lines: int = 40) -> str:
    """The background office's own output, so a failed start shows why on CI."""
    try:
        text = office_cmd.LOG_FILE.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return f"no log written ({office_cmd.LOG_FILE})"
    tail = text.splitlines()[-lines:]
    if not tail:
        return f"the log is empty ({office_cmd.LOG_FILE})"
    return f"last {len(tail)} line(s) of {office_cmd.LOG_FILE}:\n" + "\n".join(tail)


def test_up_status_down_with_a_real_background_office(cmd_env, office_dir, capsys, monkeypatch):
    """The whole path once for real: spawn, state file, /health, stop. --only
    keeps the child off this machine's real transcript folders."""
    watched = cmd_env.tmp / "transcripts"
    watched.mkdir()
    port = _free_port()
    spawned = []
    real_spawn = office_cmd._spawn

    def spawn(*args):
        spawned.append(real_spawn(*args))
        return spawned[-1]

    monkeypatch.setattr(office_cmd, "_spawn", spawn)
    try:
        code = cmd_env.run("up", "--port", str(port), "--office-dir", str(office_dir),
                           "--dir", str(watched), "--only")
        assert code == 0, _office_log_tail()
        out = capsys.readouterr().out
        assert f"OK office running at http://127.0.0.1:{port} (pid " in out and "WARN" not in out
        state = json.loads(cmd_env.state.read_text(encoding="utf-8"))
        assert state["port"] == port and len(state["instance"]) == 32
        what, health = office_cmd.probe(port)
        assert what == office_cmd.OFFICE and health["pid"] == state["pid"] and health["watching"] == 1
        assert _request(port, "GET", "/")[0] == 200
        assert b"office listening on" in office_cmd.LOG_FILE.read_bytes()

        assert cmd_env.run("up", "--port", str(port), "--office-dir", str(office_dir)) == 0
        assert "already running" in capsys.readouterr().out

        assert cmd_env.run("down") == 0
        assert capsys.readouterr().out.strip() == "OK office stopped"
        assert not cmd_env.state.exists()
        assert office_cmd.probe(port)[0] == office_cmd.FREE
    finally:  # a failed assert must not leave it running
        if office_cmd.probe(port)[0] != office_cmd.FREE:
            office_cmd._request_shutdown(port, str(office_cmd.read_state().get("instance", "")))
        # A child that never answered (bound but not listening reads as FREE) gets no
        # shutdown request: end the process `up` started. On Windows that is the venv
        # launcher, and ending it ends the server under it.
        for process in spawned:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


# ── the committed page bundle ───────────────────────────────────────────────

def test_source_hash_ignores_line_endings_and_os_litter_and_sees_edits(tmp_path):
    def make(root, body, litter=False):
        (root / "src").mkdir(parents=True)
        (root / "src" / "App.tsx").write_bytes(body)
        (root / "index.html").write_bytes(b"<html></html>\n")
        if litter:
            (root / "src" / ".DS_Store").write_bytes(b"\0finder")
            (root / "src" / "Thumbs.db").write_bytes(b"\0explorer")
        return bundle_info.compute_source_hash(root)

    lf = make(tmp_path / "lf", b"line one\nline two\n")
    crlf = make(tmp_path / "crlf", b"line one\r\nline two\r\n")
    littered = make(tmp_path / "littered", b"line one\nline two\n", litter=True)
    edited = make(tmp_path / "edited", b"line one\nline 2\n")
    assert lf == crlf == littered and lf != edited


def test_committed_bundle_was_built_from_the_committed_source():
    """Editing office/src without rebuilding office/dist fails here — no Node needed."""
    office = bundle_info.OFFICE_DIR
    assert (office / "dist" / "index.html").is_file(), "office/dist is missing: npm run build in office/"
    assert bundle_info.recorded_hash(office) == bundle_info.compute_source_hash(office), (
        "office/dist is stale: run `npm run build` in office/, then "
        "`python src/utils/agent_skills/agent_office/bundle_info.py --write`")
