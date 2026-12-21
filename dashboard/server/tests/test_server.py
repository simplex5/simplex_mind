import json
import stat

import pytest

from server import app, auth, brain
from server.__main__ import StartError, build_server, parse_args, start_line


# -- auth: the X-SM-Token header (ruling R-D8)

def test_api_without_the_header_is_401_json_and_never_shows_the_token(live):
    for path in ("/api/health", "/api/projects", "/api/nope"):
        res = live.request("GET", path, token=False)
        assert res.status == 401, path
        assert res.headers["Content-Type"] == "application/json"
        error = json.loads(res.body)["error"]
        assert "/#token=<token>" in error
        assert live.token not in res.text


def test_api_with_a_wrong_header_is_401(live):
    for bad in ("x" * 43, live.token[:-1], live.token + "x", " "):
        res = live.request("GET", "/api/health", headers={"X-SM-Token": bad})
        assert res.status == 401, bad


def test_api_with_the_right_header_is_200(live):
    res = live.request("GET", "/api/health", headers={"X-SM-Token": live.token})
    assert res.status == 200
    assert res.headers["Content-Type"] == "application/json"
    assert json.loads(res.body) == {"ok": True, "version": "0.1.0", "brain_root": str(brain.BRAIN_ROOT),
                                    "brain_found": brain.brain_found()}


def test_the_header_name_is_case_insensitive(live):
    # the Vite dev proxy lowercases every header name
    assert live.request("GET", "/api/health", headers={"x-sm-token": live.token}).status == 200


def test_a_post_needs_the_header_too(live, echo_route):
    assert live.request("POST", "/api/test/echo/a", body=b"{}", token=False).status == 401
    assert live.request("POST", "/nope", body=b"{}", token=False).status == 401


def test_static_is_served_without_a_token_but_api_is_not(live):
    for path in ("/", "/overview", "/assets/app.js"):
        assert live.request("GET", path, token=False).status == 200, path
    assert live.request("GET", "/api/health", token=False).status == 401


def test_a_token_in_the_query_string_or_a_cookie_is_ignored(live):
    t = live.token
    for path in (f"/api/health?token={t}", f"/api/health?X-SM-Token={t}", f"/api/health?x-sm-token={t}"):
        assert live.request("GET", path, token=False).status == 401, path
    assert live.request("GET", "/api/health", headers={"Cookie": f"sm_token={t}"}, token=False).status == 401


def test_auth_is_gone_and_nothing_sets_a_cookie(live, echo_route):
    t = live.token
    answers = [
        live.request("GET", f"/auth?token={t}", token=False),  # now just a client path: the SPA fallback
        live.request("GET", f"/?token={t}", token=False),
        live.request("GET", "/api/health", token=False),
        live.request("GET", "/api/health"),
        live.request("GET", "/api/nope"),
        live.request("POST", "/api/test/echo/a", body=b"{}"),
        live.request("GET", "/assets/app.js"),
        live.request("GET", "/missing.js"),
        live.request("GET", "/api/health", headers={"Host": "evil.example"}),
    ]
    assert answers[0].status == 200
    assert answers[0].text == (live.dist_dir / "index.html").read_text()
    for res in answers:
        assert "Set-Cookie" not in res.headers
        assert t not in res.text


def test_the_start_line_puts_the_token_in_the_fragment(live):
    assert start_line(live.server) == f"simplex_dashboard: http://127.0.0.1:{live.port}/#token={live.token}"


# -- Host and Origin

@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "127.0.0.1", "127.0.0.1:1",
                                  "localhost", "0.0.0.0:{port}", "[::1]:{port}"])
def test_a_foreign_host_is_403_even_with_the_token(live, host):
    res = live.request("GET", "/api/health", headers={"Host": host.format(port=live.port)})
    assert res.status == 403


def test_a_foreign_host_gets_no_static_file_either(live):
    res = live.request("GET", "/", headers={"Host": "evil.example"}, token=False)
    assert res.status == 403


def test_localhost_with_the_port_is_accepted(live):
    assert live.request("GET", "/api/health", headers={"Host": f"localhost:{live.port}"}).status == 200


@pytest.fixture
def echo_route(monkeypatch):
    """A test-only POST route; the route table is restored afterwards."""
    monkeypatch.setattr(app, "_ROUTES", list(app._ROUTES))
    app.register("POST", "/api/test/echo/:name", lambda req: (200, {"name": req.params["name"], "body": req.body}))


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:1",
                                    "https://127.0.0.1:{port}", "http://127.0.0.1:{port}.evil.example"])
def test_a_post_with_a_foreign_origin_is_403(live, echo_route, origin):
    res = live.request("POST", "/api/test/echo/a", body=b"{}",
                       headers={"Origin": origin.format(port=live.port), "Content-Type": "application/json"})
    assert res.status == 403


@pytest.mark.parametrize("origin", [None, "http://127.0.0.1:{port}", "http://localhost:{port}"])
def test_a_post_with_its_own_or_no_origin_reaches_the_route(live, echo_route, origin):
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin.format(port=live.port)
    res = live.request("POST", "/api/test/echo/a%20b", body=b'{"x": 1}', headers=headers)
    assert res.status == 200
    assert json.loads(res.body) == {"name": "a b", "body": {"x": 1}}


def test_a_post_with_a_body_that_is_not_json_is_400(live, echo_route):
    res = live.request("POST", "/api/test/echo/a", body=b"{nope")
    assert res.status == 400
    assert json.loads(res.body)["error"].startswith("body is not JSON")


# -- binding and the token file

def test_the_socket_is_bound_to_127_0_0_1(live):
    assert live.server.socket.getsockname()[0] == "127.0.0.1"
    assert auth.HOST == "127.0.0.1"


def test_the_token_file_is_0600_and_survives_a_restart(start):
    first = start()
    path = first.data_dir / "token"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text().strip() == first.token
    second = start()
    assert second.token == first.token


def test_new_token_rotates_it(start):
    first = start()
    rotated = start(["--new-token"])
    assert rotated.token != first.token
    assert (rotated.data_dir / "token").read_text().strip() == rotated.token
    assert stat.S_IMODE((rotated.data_dir / "token").stat().st_mode) == 0o600
    assert rotated.request("GET", "/api/health", headers={"X-SM-Token": first.token}).status == 401


def test_a_token_file_with_loose_permissions_is_tightened(tmp_path):
    token = auth.load_or_create_token(tmp_path)
    (tmp_path / "token").chmod(0o644)
    assert auth.load_or_create_token(tmp_path) == token
    assert stat.S_IMODE((tmp_path / "token").stat().st_mode) == 0o600


# -- static files

@pytest.mark.parametrize("path", ["/../CLAUDE.md.ref", "/%2e%2e/CLAUDE.md.ref", "/%2e%2e/%2e%2e/CLAUDE.md.ref",
                                  "/assets/../../CLAUDE.md.ref", "/%2e%2e%2f%2e%2e%2fCLAUDE.md.ref",
                                  "/..%2f..%2fsecret", "/../../secret", "/%2E%2E/%2E%2E/secret",
                                  "//" + "x/../../../secret"])
def test_static_path_traversal_never_leaves_dist(live, path):
    res = live.request("GET", path)
    assert live.secret not in res.text
    assert res.status in (200, 404)
    if res.status == 200:  # the SPA fallback is the only file it may serve
        assert res.text == (live.dist_dir / "index.html").read_text()


def test_traversal_paths_with_a_dot_are_404(live):
    for path in ("/../CLAUDE.md.ref", "/%2e%2e/CLAUDE.md.ref", "/%2e%2e/%2e%2e/CLAUDE.md.ref"):
        assert live.request("GET", path).status == 404, path


@pytest.mark.parametrize("path,ctype", [("/assets/app.js", "text/javascript; charset=utf-8"),
                                        ("/assets/app.css", "text/css; charset=utf-8"),
                                        ("/assets/font.woff2", "font/woff2"),
                                        ("/assets/mark.svg", "image/svg+xml"),
                                        ("/index.html", "text/html; charset=utf-8"),
                                        ("/", "text/html; charset=utf-8")])
def test_static_content_types(live, path, ctype):
    res = live.request("GET", path)
    assert res.status == 200
    assert res.headers["Content-Type"] == ctype


def test_spa_fallback_for_paths_without_a_dot(live):
    index = (live.dist_dir / "index.html").read_text()
    for path in ("/overview", "/checklists/simplex_mind/04-x", "/board?x=1"):
        res = live.request("GET", path)
        assert res.status == 200, path
        assert res.text == index
    assert live.request("GET", "/missing.js").status == 404


def test_the_checklist_runner_address_falls_back_although_its_name_has_a_dot(live):
    index = (live.dist_dir / "index.html").read_text()
    res = live.request("GET", "/checklists/simplex_mind/2026-10-16/01-2026-10-16_recall-battery-manual-tests.md")
    assert (res.status, res.text) == (200, index)
    for path in ("/checklists/../secret", "/checklists/%2e%2e/%2e%2e/secret", "/checklists/x/../../CLAUDE.md.ref"):
        res = live.request("GET", path)
        assert live.secret not in res.text and res.status in (200, 404), path
    assert live.request("GET", "/assets/missing.js").status == 404


def test_without_a_build_static_is_503(start):
    live = start(dist=False)
    res = live.request("GET", "/", token=False)
    assert res.status == 503
    assert "npm run build" in res.text
    assert res.text.count("\n") == 1
    assert live.request("GET", "/api/health").status == 200


# -- routes

def test_an_unknown_api_route_is_404_json(live):
    for method, path in (("GET", "/api/nope"), ("GET", "/api"), ("POST", "/api/health"), ("POST", "/nope")):
        res = live.request(method, path, body=b"" if method == "POST" else None)
        assert res.status == 404, (method, path)
        assert json.loads(res.body) == {"error": "not found"}


def test_a_handler_that_raises_is_500_json_with_a_traceback(live, monkeypatch, capsys):
    monkeypatch.setattr(app, "_ROUTES", list(app._ROUTES))

    def boom(req):
        raise RuntimeError("boom")

    app.register("GET", "/api/test/boom", boom)
    res = live.request("GET", "/api/test/boom")
    assert res.status == 500
    assert json.loads(res.body) == {"error": "RuntimeError: boom"}
    assert "Traceback" in capsys.readouterr().err


def test_register_replaces_the_same_method_and_pattern(monkeypatch, live):
    monkeypatch.setattr(app, "_ROUTES", list(app._ROUTES))
    app.register("GET", "/api/projects", lambda req: (200, [{"name": "x"}]))
    assert json.loads(live.request("GET", "/api/projects").body) == [{"name": "x"}]
    assert sum(1 for m, p, _, _ in app._ROUTES if (m, p) == ("GET", "/api/projects")) == 1


def test_the_request_carries_params_query_and_headers(monkeypatch, live):
    monkeypatch.setattr(app, "_ROUTES", list(app._ROUTES))
    seen = {}

    def grab(req):
        seen.update(method=req.method, path=req.path, params=req.params, query=req.query,
                    test=req.headers.get("X-Test"), body=req.body)
        return 200, {}

    app.register("GET", "/api/test/:project/:name", grab)
    live.request("GET", "/api/test/simplex_mind/04-x%2Fy?limit=5&q=a+b", headers={"X-Test": "yes"})
    assert seen == {"method": "GET", "path": "/api/test/simplex_mind/04-x%2Fy",
                    "params": {"project": "simplex_mind", "name": "04-x/y"},
                    "query": {"limit": "5", "q": "a b"}, "test": "yes", "body": None}


def test_handlers_read_headers_whatever_case_the_sender_used(monkeypatch, live):
    # the Vite dev proxy sends every name lowercase; a browser sends Content-Type
    monkeypatch.setattr(app, "_ROUTES", list(app._ROUTES))
    seen = []
    app.register("POST", "/api/test/ctype", lambda req: (seen.append((
        req.headers.get("Content-Type"), req.headers.get("content-type"), req.headers["X-Custom-Thing"])) or (200, {})))
    live.request("POST", "/api/test/ctype", body=b"{}",
                 headers={"content-type": "application/json", "x-custom-thing": "lower"})
    live.request("POST", "/api/test/ctype", body=b"{}",
                 headers={"Content-Type": "application/json", "X-CUSTOM-THING": "upper"})
    assert seen == [("application/json", "application/json", "lower"),
                    ("application/json", "application/json", "upper")]


# -- logging

def test_one_log_line_per_request_without_the_query_or_the_token(live, capsys):
    live.request("GET", "/overview?token=" + live.token, token=False)
    live.request("GET", "/api/health?token=" + live.token)
    live.request("GET", "/api/health", token=False)
    err = capsys.readouterr().err
    assert live.token not in err
    assert err.splitlines() == ["GET /overview 200", "GET /api/health 200", "GET /api/health 401"]


# -- start-up errors

def test_a_token_file_error_names_the_file_not_the_port(tmp_path):
    blocker = tmp_path / "data"
    blocker.write_text("a file where the data folder should be")
    with pytest.raises(StartError) as caught:
        build_server(parse_args(["--port", "0"]), data_dir=blocker, dist_dir=tmp_path)
    message = str(caught.value)
    assert message.startswith(f"simplex_dashboard: cannot use the token file {blocker / 'token'}: ")
    assert "listen" not in message


def test_a_busy_port_names_the_port(live, tmp_path):
    with pytest.raises(StartError) as caught:
        build_server(parse_args(["--port", str(live.port)]), data_dir=tmp_path / "other", dist_dir=tmp_path)
    assert str(caught.value).startswith(f"simplex_dashboard: cannot listen on 127.0.0.1:{live.port}: ")


# -- brain

def test_ensure_importable_puts_the_brain_first_once(monkeypatch, tmp_path):
    skills = tmp_path / "src" / "utils" / "agent_skills"
    skills.mkdir(parents=True)
    monkeypatch.setattr(brain, "AGENT_SKILLS", skills)
    monkeypatch.setattr(brain, "_done", False)
    monkeypatch.setattr("sys.path", ["/elsewhere", str(skills)])
    import sys
    assert brain.ensure_importable() == skills
    assert sys.path == [str(skills), "/elsewhere"]
    sys.path.append("/later")
    brain.ensure_importable()
    assert sys.path == [str(skills), "/elsewhere", "/later"]


def test_ensure_importable_names_a_missing_brain(monkeypatch, tmp_path):
    monkeypatch.setattr(brain, "AGENT_SKILLS", tmp_path / "nowhere")
    monkeypatch.setattr(brain, "_done", False)
    with pytest.raises(FileNotFoundError, match="nowhere"):
        brain.ensure_importable()


# -- security headers and JSON body cap (SIMP-D1-321)

def test_responses_send_security_headers_and_html_csp(live):
    api = live.request("GET", "/api/health")
    assert api.status == 200
    assert api.headers["X-Content-Type-Options"] == "nosniff"
    assert api.headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" not in api.headers

    page = live.request("GET", "/", token=False)
    assert page.status == 200
    assert page.headers["X-Content-Type-Options"] == "nosniff"
    assert page.headers["X-Frame-Options"] == "DENY"
    csp = page.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp

    asset = live.request("GET", "/assets/app.js", token=False)
    assert asset.status == 200
    assert asset.headers["X-Content-Type-Options"] == "nosniff"
    assert asset.headers["X-Frame-Options"] == "DENY"


def test_oversized_json_body_is_413(live, echo_route, monkeypatch):
    monkeypatch.setattr(app, "JSON_MAX_BYTES", 64)
    res = live.request("POST", "/api/test/echo/big", body=b'{"x":"' + b"a" * 100 + b'"}',
                       headers={"Content-Type": "application/json"})
    assert res.status == 413
    assert "over" in json.loads(res.body)["error"]
