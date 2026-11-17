"""The docs index and its routes (DASH-D1-032) over temporary project folders in a temporary brain
(conftest.py tmp_brain). Open in editor never opens a file here: launch() is replaced, or its
subprocess.Popen / os.startfile, or xdg-open is a stand-in script."""

import hashlib
import json
import os
import textwrap
from pathlib import Path
from urllib.parse import quote

import pytest

from server import docs
from server.routes import docs as doc_routes

EVIL = {"Origin": "http://evil.example"}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text))
    return path


@pytest.fixture(autouse=True)
def fresh_index():
    docs.clear()
    yield
    docs.clear()


@pytest.fixture
def alpha(tmp_brain, tmp_path) -> Path:
    """Project alpha with a doc of every group, files the globs leave out, and a beta beside it."""
    root, beta, outside = tmp_path / "alpha", tmp_path / "beta", tmp_path / "outside"
    for folder in (root, beta, outside):
        folder.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {root}
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {beta}
            ticket_prefix: BETA
            branch: beta-branch
          gone:
            path: {tmp_path / "gone"}
            ticket_prefix: GONE
            branch: gone-branch
    """))
    _write(root / "docs" / "specs" / "pass-panel.md", "Intro line\n\n# Pass panel layout ##\n\nThe header row holds the countdown.\n")
    _write(root / "docs" / "elevation.md", "```\n# not a title\n```\n# Elevation chart\nY axis 0-90.\n")
    _write(root / "notes" / "todo.md", "# Todo\nRemember the countdown.\n")
    _write(root / "sessions" / "2026-10-17.md", "# Session of the 17th\n")
    _write(root / "CHANGELOG.md", "# Changelog\n")
    _write(root / "README.md", "no heading here\n")
    _write(root / "src" / "notes.md", "# Not indexed: src/ is in no glob\n")
    _write(root / "testing" / "2026-10-17" / "01-2026-10-17_x-manual-tests.md", "# A checklist\n")
    for skipped in ("node_modules", ".git", ".work", "venv", "dist"):
        _write(root / "docs" / skipped / "hidden.md", "# Skipped\n")
    big = root / "docs" / "big.md"
    big.write_bytes(b"# Big\n" + b"x" * (docs.MAX_BYTES))
    _write(outside / "secret.md", "# Outside secret\n")
    os.symlink(outside / "secret.md", root / "docs" / "out.md")              # a symlink out: never listed
    os.symlink(outside, root / "docs" / "outdir")                           # a folder out: never walked
    os.symlink(root / "notes" / "todo.md", root / "docs" / "todo-link.md")  # a symlink inside: listed
    _write(beta / "docs" / "beta.md", "# Beta spec\n")
    return root


def _list(live, query: str = "") -> list[dict]:
    res = live.request("GET", "/api/docs" + query)
    assert res.status == 200, res.text
    return json.loads(res.body)


def _paths(rows: list[dict]) -> list[str]:
    return [r["path_rel"] for r in rows]


# -- the index

def test_globs_groups_titles_and_skips(live, alpha):
    rows = _list(live, "?project=alpha")
    assert sorted(_paths(rows)) == sorted([
        "docs/specs/pass-panel.md", "docs/elevation.md", "docs/todo-link.md", "notes/todo.md",
        "sessions/2026-10-17.md", "CHANGELOG.md", "README.md",
    ])
    by = {r["path_rel"]: r for r in rows}
    assert {p: r["group"] for p, r in by.items()} == {
        "docs/specs/pass-panel.md": "Specs", "docs/elevation.md": "Specs", "docs/todo-link.md": "Specs",
        "notes/todo.md": "Notes", "sessions/2026-10-17.md": "Session logs", "CHANGELOG.md": "Records", "README.md": "Records",
    }
    # the first # heading, its closing #s dropped; one inside a code fence is not a title; none: the file name
    assert by["docs/specs/pass-panel.md"]["title"] == "Pass panel layout"
    assert by["docs/elevation.md"]["title"] == "Elevation chart"
    assert by["README.md"]["title"] == "README.md"
    row = by["notes/todo.md"]
    assert set(row) == {"id", "project", "group", "title", "path_rel", "updated"}
    assert row["id"] == "alpha:notes/todo.md" and row["project"] == "alpha"
    assert row["updated"].endswith("Z") and len(row["updated"]) == 20
    # group order: Specs, Notes, Records, Session logs
    groups = [r["group"] for r in rows]
    assert groups == sorted(groups, key=docs.GROUPS.index)


def test_title_of_skips_headings_in_fences_and_comments():
    assert docs.title_of("~~~sh\n# install deps\n~~~\n# Real title\n", "f.md") == "Real title"
    assert docs.title_of("```\n# not this\n```\n# Real title\n", "f.md") == "Real title"
    assert docs.title_of("<!--\n# Old title\n-->\n# Real title\n", "f.md") == "Real title"
    assert docs.title_of("<!-- # inline old --> text\n\n# Real title\n", "f.md") == "Real title"
    # a `<!--` in inline code, or one never closed in its paragraph, hides nothing
    assert docs.title_of("Use `<!--` here\n\n# Real title\n", "f.md") == "Real title"
    assert docs.title_of("<!-- never closed\n\n# Real title\n", "f.md") == "Real title"
    assert docs.title_of("no heading\n", "f.md") == "f.md"


def test_visible_lines_matches_the_readers_rules():
    assert docs.visible_lines(["x <!-- a --> y <!-- b --> z", "<!-- whole line -->", "`<!--` and <!-- c -->"]) == ["x  y  z", None, "`<!--` and"]
    assert docs.visible_lines(["Before <!-- one", "two", "three --> after", "next"]) == ["Before", None, " after", "next"]
    assert docs.visible_lines(["~~~html", "<!-- a", "b -->", "~~~"]) == ["~~~html", "<!-- a", "b -->", "~~~"]
    assert docs.visible_lines(["A <!-- never closed", "", "then --> here"]) == ["A <!-- never closed", "", "then --> here"]


def test_a_line_start_comment_runs_to_its_close_whatever_the_blank_lines():
    """DASH-D1-032 F3: a commented-out block of paragraphs (CommonMark's HTML block) stays hidden, and
    title_of does not take its title from inside one; web/src/docs/markdownParse.ts hideComments in step."""
    block = ["<!--", "# Old title", "", "Old paragraph", "", "```", "old code", "```", "--> kept", "# Real title"]
    assert docs.visible_lines(block) == [None, None, None, None, None, None, None, None, " kept", "# Real title"]
    assert docs.title_of("\n".join(block) + "\n", "f.md") == "Real title"
    assert docs.visible_lines(["   <!-- three spaces", "", "-->", "x"]) == [None, None, None, "x"]
    # not at the line's start (four spaces is code; text before it): its paragraph only, as before
    assert docs.visible_lines(["    <!-- a", "", "-->"]) == ["    <!-- a", "", "-->"]
    assert docs.visible_lines(["A <!-- b", "", "-->"]) == ["A <!-- b", "", "-->"]
    # with no --> after it at all it hides nothing
    assert docs.visible_lines(["<!-- never closed", "", "# Real title"]) == ["<!-- never closed", "", "# Real title"]


def test_group_of_and_glob_regex():
    assert docs.group_of("docs/a/b.md") == "Specs"
    assert docs.group_of("notes/x.md") == "Notes"
    assert docs.group_of("sessions/x.md") == "Session logs"
    assert docs.group_of(".simplex/sessions/x.md") == "Session logs"
    assert docs.group_of("CHANGELOG.md") == "Records"
    assert docs.group_of("guides/x.md") == "Records"
    rx = docs.glob_regex("docs/**/*.md")
    assert rx.match("docs/a.md") and rx.match("docs/a/b/c.md") and not rx.match("docsx/a.md") and not rx.match("docs/a.txt")
    top = docs.glob_regex("*.md")
    assert top.match("README.md") and not top.match("docs/a.md")


def test_the_1mb_cap_counts_bytes(tmp_brain, tmp_path, live):
    root = tmp_path / "p"
    tmp_brain.projects_yaml.write_text(f"machine: T9\nprojects:\n  p:\n    path: {root}\n    ticket_prefix: PP\n    branch: p\n")
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "at.md").write_bytes(b"a" * docs.MAX_BYTES)
    (root / "docs" / "over.md").write_bytes(b"a" * (docs.MAX_BYTES + 1))
    assert _paths(_list(live, "?project=p")) == ["docs/at.md"]


def test_every_project_without_a_project_and_unknown_is_404(live, alpha):
    rows = _list(live)
    assert {r["project"] for r in rows} == {"alpha", "beta"}   # gone's folder is missing; the brain's tmp root has no docs
    assert live.request("GET", "/api/docs?project=nope").status == 404


def test_the_index_is_walked_again_at_most_every_refresh(live, alpha, monkeypatch):
    assert "docs/new.md" not in _paths(_list(live, "?project=alpha"))
    _write(alpha / "docs" / "new.md", "# New\n")
    assert "docs/new.md" not in _paths(_list(live, "?project=alpha"))   # within REFRESH_S: the cached walk
    monkeypatch.setattr(docs, "REFRESH_S", 0)
    assert "docs/new.md" in _paths(_list(live, "?project=alpha"))
    # a changed file is read again (its mtime moved)
    (alpha / "docs" / "new.md").write_text("# Renamed\n")
    os.utime(alpha / "docs" / "new.md", (1_900_000_000, 1_900_000_000))
    assert {r["path_rel"]: r["title"] for r in _list(live, "?project=alpha")}["docs/new.md"] == "Renamed"


def test_settings_doc_globs(live, alpha):
    (live.data_dir / "settings.json").write_text(json.dumps({"doc_globs": {"alpha": ["src/*.md", "CHANGELOG.md"], "beta": ["../outside/*.md"]}}))
    assert sorted(_paths(_list(live, "?project=alpha"))) == ["CHANGELOG.md", "src/notes.md"]
    # a bad entry (a .. folder) reads as not set: the defaults
    assert _paths(_list(live, "?project=beta")) == ["docs/beta.md"]


def test_the_testing_tree_is_left_out_even_when_a_glob_names_it(live, alpha):
    (live.data_dir / "settings.json").write_text(json.dumps({"doc_globs": {"alpha": ["**/*.md"]}}))
    found = _paths(_list(live, "?project=alpha"))
    assert "src/notes.md" in found
    assert not [p for p in found if p.startswith("testing/")]
    assert not [p for p in found if "/node_modules/" in p or "/outdir/" in p or p == "docs/out.md" or p == "docs/big.md"]


# -- search

def test_search_ranks_title_hits_first_then_path_then_text(live, alpha):
    rows = _list(live, "?project=alpha&q=COUNTDOWN")
    # "countdown" is in pass-panel's text and todo's text; in no title or path
    assert {r["path_rel"] for r in rows} == {"docs/specs/pass-panel.md", "notes/todo.md", "docs/todo-link.md"}
    assert {r["match"] for r in rows} == {"text"}
    rows = _list(live, "?project=alpha&q=todo")
    # "Todo" is notes/todo.md's title and docs/todo-link.md's title too (the link's text); then path-only hits
    assert [r["match"] for r in rows] == sorted([r["match"] for r in rows], key=["title", "path", "text"].index)
    rows = _list(live, "?project=alpha&q=elevation")
    assert [(r["path_rel"], r["match"]) for r in rows] == [("docs/elevation.md", "title")]
    rows = _list(live, "?project=alpha&q=specs")
    assert [(r["path_rel"], r["match"]) for r in rows] == [("docs/specs/pass-panel.md", "path")]
    # every word must be found; one word in the title and one in the text is a text hit
    rows = _list(live, "?project=alpha&q=" + quote("pass header"))
    assert [(r["path_rel"], r["match"]) for r in rows] == [("docs/specs/pass-panel.md", "text")]
    assert _list(live, "?project=alpha&q=nowhere-at-all") == []


def test_search_orders_title_path_text():
    made = [{"title": "Other", "path_rel": "x/a.md", "text": "panel"},
            {"title": "Other", "path_rel": "panel/b.md", "text": ""},
            {"title": "Panel", "path_rel": "c.md", "text": ""}]
    assert [(d["path_rel"], w) for d, w in docs.search(made, "panel")] == [("c.md", "title"), ("panel/b.md", "path"), ("x/a.md", "text")]


# -- reading one doc: the path guard

def _get(live, project: str, path_rel: str):
    return live.request("GET", f"/api/docs/{quote(project, safe='')}/{quote(path_rel, safe='')}")


def test_get_reads_an_indexed_doc_with_its_sha(live, alpha):
    res = _get(live, "alpha", "docs/specs/pass-panel.md")
    assert res.status == 200, res.text
    got = json.loads(res.body)
    data = (alpha / "docs" / "specs" / "pass-panel.md").read_bytes()
    assert got["text"] == data.decode() and got["sha256"] == hashlib.sha256(data).hexdigest()
    assert got["title"] == "Pass panel layout" and got["group"] == "Specs" and got["id"] == "alpha:docs/specs/pass-panel.md"
    # a path with a .. that stays inside reads the same doc
    assert _get(live, "alpha", "docs/x/../specs/pass-panel.md").status == 200


@pytest.mark.parametrize("path_rel", ["../outside/secret.md", "docs/../../outside/secret.md", "/etc/passwd", "docs/out.md",
                                      "docs/outdir/secret.md"])
def test_get_refuses_a_path_outside_the_project_403(live, alpha, path_rel):
    res = _get(live, "alpha", path_rel)
    assert res.status == 403, (path_rel, res.text)
    assert json.loads(res.body) == {"error": "path refused"}
    assert "Outside secret" not in res.text


def test_the_normalised_path_that_is_read_is_the_path_checked(live, alpha, tmp_path):
    """review minor 1: `docs/sub/../x.md` with docs/sub a link to a/b resolves inside (a/x.md), but the
    file read is docs/x.md; swapped for a symlink out within the cached index, it must be refused."""
    _write(alpha / "a" / "b" / "keep.md", "kept\n")
    _write(alpha / "a" / "x.md", "# Inside a\n")
    os.symlink(alpha / "a" / "b", alpha / "docs" / "sub")
    _write(alpha / "docs" / "x.md", "# X\n")
    assert _get(live, "alpha", "docs/x.md").status == 200            # indexed and cached
    (alpha / "docs" / "x.md").unlink()
    os.symlink(tmp_path / "outside" / "secret.md", alpha / "docs" / "x.md")
    res = _get(live, "alpha", "docs/sub/../x.md")
    assert res.status == 403, res.text
    assert "Outside secret" not in res.text


def test_absolute_path_inside_the_project_is_refused_too(live, alpha):
    assert _get(live, "alpha", str(alpha / "notes" / "todo.md")).status == 403


@pytest.mark.parametrize("path_rel", ["src/notes.md", "testing/2026-10-17/01-2026-10-17_x-manual-tests.md", "docs/big.md",
                                      "docs/node_modules/hidden.md", "docs/missing.md"])
def test_get_a_path_inside_that_is_not_indexed_is_404(live, alpha, path_rel):
    assert _get(live, "alpha", path_rel).status == 404


def test_get_unknown_project_and_no_token(live, alpha):
    assert _get(live, "nope", "README.md").status == 404
    assert live.request("GET", "/api/docs/alpha/README.md", token=False).status == 401


# -- open in editor

@pytest.fixture
def launched(monkeypatch) -> list[Path]:
    calls: list[Path] = []
    monkeypatch.setattr(doc_routes, "launch", calls.append)
    monkeypatch.setattr(doc_routes, "opener_available", lambda: True)
    return calls


def _open(live, body, headers=None):
    return live.request("POST", "/api/docs/open", headers={"Content-Type": "application/json", **(headers or {})},
                        body=json.dumps(body).encode())


def test_open_runs_xdg_open_on_the_file(live, alpha, launched):
    res = _open(live, {"project": "alpha", "path_rel": "notes/todo.md"})
    assert res.status == 200, res.text
    assert json.loads(res.body) == {"opened": "notes/todo.md"}
    assert launched == [alpha / "notes" / "todo.md"]


@pytest.fixture
def popen_seen(monkeypatch) -> dict:
    """subprocess.Popen replaced: records the command and its options; the process exits 0 at once."""
    seen: dict = {}

    class FakeProc:
        def wait(self, timeout):
            seen["timeout"] = timeout
            return 0

    def fake_popen(args, **kw):
        seen["args"], seen["kw"] = args, kw
        return FakeProc()
    monkeypatch.setattr(doc_routes.subprocess, "Popen", fake_popen)
    return seen


def test_launch_starts_xdg_open_in_its_own_session(monkeypatch, tmp_path, popen_seen):
    monkeypatch.setattr(doc_routes.sys, "platform", "linux")
    doc_routes.launch(tmp_path / "a.md")
    assert popen_seen["args"] == ["xdg-open", str(tmp_path / "a.md")]
    assert popen_seen["kw"]["start_new_session"] is True
    assert popen_seen["timeout"] == doc_routes.OPEN_WAIT_S == 2


def test_launch_on_macos_starts_open_in_its_own_session_and_waits(monkeypatch, tmp_path, popen_seen):
    monkeypatch.setattr(doc_routes.sys, "platform", "darwin")
    monkeypatch.setattr(doc_routes.os, "startfile", lambda *a: pytest.fail("os.startfile on macOS"), raising=False)
    doc_routes.launch(tmp_path / "a.md")
    assert popen_seen["args"] == ["open", str(tmp_path / "a.md")]
    assert popen_seen["kw"]["start_new_session"] is True
    assert popen_seen["timeout"] == doc_routes.OPEN_WAIT_S


def test_launch_on_macos_reports_opens_failure_without_xdg_open_words(monkeypatch, tmp_path):
    monkeypatch.setattr(doc_routes.sys, "platform", "darwin")

    class FakeProc:
        def __init__(self, err):
            err.write(b"The file /x/a.md does not exist.\n")

        def wait(self, timeout):
            return 1
    monkeypatch.setattr(doc_routes.subprocess, "Popen", lambda args, **kw: FakeProc(kw["stderr"]))
    with pytest.raises(doc_routes.OpenFailed) as caught:
        doc_routes.launch(tmp_path / "a.md")
    assert str(caught.value) == "open exited with status 1 (it failed): The file /x/a.md does not exist."


def test_launch_on_windows_calls_startfile_and_starts_no_process(monkeypatch, tmp_path, popen_seen):
    monkeypatch.setattr(doc_routes.sys, "platform", "win32")
    started: list[str] = []
    monkeypatch.setattr(doc_routes.os, "startfile", started.append, raising=False)
    doc_routes.launch(tmp_path / "a.md")
    assert started == [str(tmp_path / "a.md")]
    assert popen_seen == {}   # no process, so nothing waited on


@pytest.mark.parametrize("error", [OSError(22, "No application is associated with the specified file"),
                                   FileNotFoundError(2, "The system cannot find the file specified")])
def test_launch_on_windows_turns_a_startfile_error_into_open_failed(monkeypatch, tmp_path, error):
    """Even a FileNotFoundError: on Windows it is the file that is missing, never the opener (no 501)."""
    monkeypatch.setattr(doc_routes.sys, "platform", "win32")

    def failing(path):
        raise error
    monkeypatch.setattr(doc_routes.os, "startfile", failing, raising=False)
    with pytest.raises(doc_routes.OpenFailed) as caught:
        doc_routes.launch(tmp_path / "a.md")
    assert str(caught.value) == f"os.startfile failed: {error.strerror}"


def _fake_xdg_open(monkeypatch, tmp_path, script: str) -> Path:
    """A stand-in xdg-open first on PATH (a real child process; nothing is opened)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    tool = bin_dir / "xdg-open"
    tool.write_text("#!/bin/sh\n" + script + "\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    return tool


def test_launch_reports_an_early_failure_with_xdg_opens_words(monkeypatch, tmp_path):
    monkeypatch.setattr(doc_routes.sys, "platform", "linux")
    _fake_xdg_open(monkeypatch, tmp_path, 'echo "xdg-open: no method available for opening \'$1\'" >&2; exit 3')
    with pytest.raises(doc_routes.OpenFailed) as caught:
        doc_routes.launch(tmp_path / "a.md")
    assert str(caught.value) == (f"xdg-open exited with status 3 (no program to open it was found): "
                                 f"xdg-open: no method available for opening '{tmp_path / 'a.md'}'")


def test_launch_exit_0_and_a_child_still_running_are_success(monkeypatch, tmp_path):
    import time
    monkeypatch.setattr(doc_routes.sys, "platform", "linux")
    _fake_xdg_open(monkeypatch, tmp_path, "exit 0")
    doc_routes.launch(tmp_path / "a.md")
    _fake_xdg_open(monkeypatch, tmp_path, "sleep 5; exit 4")
    monkeypatch.setattr(doc_routes, "OPEN_WAIT_S", 0.3)
    started = time.monotonic()
    doc_routes.launch(tmp_path / "a.md")   # still running when the wait ends: no error
    assert time.monotonic() - started < 2


def test_open_answers_502_when_xdg_open_fails(live, alpha, monkeypatch):
    monkeypatch.setattr(doc_routes, "opener_available", lambda: True)

    def failing(file):
        raise doc_routes.OpenFailed("xdg-open exited with status 4 (the program failed to open it)")
    monkeypatch.setattr(doc_routes, "launch", failing)
    res = _open(live, {"project": "alpha", "path_rel": "notes/todo.md"})
    assert res.status == 502
    assert json.loads(res.body) == {"error": "Could not open notes/todo.md: xdg-open exited with status 4 (the program failed to open it)"}


@pytest.mark.parametrize("path_rel", ["../outside/secret.md", "/etc/passwd", "docs/out.md"])
def test_open_refuses_a_path_outside_403(live, alpha, launched, path_rel):
    res = _open(live, {"project": "alpha", "path_rel": path_rel})
    assert res.status == 403
    assert launched == []


def test_open_is_501_on_a_platform_without_an_opener(live, alpha, launched, monkeypatch):
    monkeypatch.setattr(doc_routes, "opener_available", lambda: False)
    res = _open(live, {"project": "alpha", "path_rel": "notes/todo.md"})
    assert res.status == 501
    assert json.loads(res.body)["error"].startswith("Open in editor has no program to open files with on this platform")
    assert launched == []


@pytest.mark.parametrize("platform, program", [("linux", "xdg-open"), ("darwin", "open"),
                                               ("win32", doc_routes.STARTFILE), ("freebsd14", None)])
def test_the_opener_is_the_platforms(monkeypatch, platform, program):
    monkeypatch.setattr(doc_routes.sys, "platform", platform)
    assert doc_routes.opener() == program
    assert doc_routes.opener_available() is (program is not None)


def test_open_on_macos_without_open_installed_names_open_501(live, alpha, monkeypatch):
    monkeypatch.setattr(doc_routes.sys, "platform", "darwin")

    def missing(file):
        raise FileNotFoundError("open")
    monkeypatch.setattr(doc_routes, "launch", missing)
    res = _open(live, {"project": "alpha", "path_rel": "notes/todo.md"})
    assert res.status == 501
    assert json.loads(res.body) == {"error": "Open in editor runs open, which is not installed on this machine"}


def test_open_without_xdg_open_installed_is_501(live, alpha, monkeypatch):
    monkeypatch.setattr(doc_routes.sys, "platform", "linux")

    def missing(file):
        raise FileNotFoundError("xdg-open")
    monkeypatch.setattr(doc_routes, "launch", missing)
    assert _open(live, {"project": "alpha", "path_rel": "notes/todo.md"}).status == 501


def test_open_checks_body_origin_and_token(live, alpha, launched):
    assert _open(live, {"project": "alpha"}).status == 400
    assert _open(live, {"project": "alpha", "path_rel": "notes/todo.md", "x": 1}).status == 400
    assert _open(live, {"project": "alpha", "path_rel": "notes/todo.md"}, EVIL).status == 403
    res = live.request("POST", "/api/docs/open", headers={"Content-Type": "application/json"},
                       body=json.dumps({"project": "alpha", "path_rel": "notes/todo.md"}).encode(), token=False)
    assert res.status == 401
    assert _open(live, {"project": "alpha", "path_rel": "src/notes.md"}).status == 404
    assert launched == []


def test_nothing_is_written_to_a_project(live, alpha, launched):
    before = {p: p.stat().st_mtime_ns for p in alpha.rglob("*") if p.is_file() and not p.is_symlink()}
    _list(live)
    _list(live, "?q=countdown")
    _get(live, "alpha", "notes/todo.md")
    _open(live, {"project": "alpha", "path_rel": "notes/todo.md"})
    after = {p: p.stat().st_mtime_ns for p in alpha.rglob("*") if p.is_file() and not p.is_symlink()}
    assert before == after
