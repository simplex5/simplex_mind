"""The Research routes (DASH-D1-082) over temporary project folders in a temporary brain
(conftest.py tmp_brain): each project's research/**/*.md and *.html, read only, through the docs index."""

import json
import os
import textwrap
from pathlib import Path
from urllib.parse import quote

import pytest

from server import docs
from server.routes.research import html_title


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
def projects(tmp_brain, tmp_path) -> Path:
    """alpha with research files and files the globs leave out; beta with one; gone has no folder."""
    alpha, beta, outside = tmp_path / "alpha", tmp_path / "beta", tmp_path / "outside"
    for folder in (alpha, beta, outside):
        folder.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ticket_prefix: ALPH
          beta:
            path: {beta}
            ticket_prefix: BETA
          gone:
            path: {tmp_path / "gone"}
            ticket_prefix: GONE
    """))
    _write(alpha / "research" / "money.md", "# Money\n\nBanks.\n")
    _write(alpha / "research" / "deep" / "law.md", "# AI law\n")
    _write(alpha / "research" / "options.html", "<!DOCTYPE html><html><head><title>LLC &amp; S-corp\n  options</title></head><body>x</body></html>")
    _write(alpha / "research" / "untitled.html", "<html><body>no title</body></html>")
    _write(alpha / "research" / "export.xlsx", "not a research file\n")
    _write(alpha / "research" / "search.pdf", "not a research file\n")
    _write(alpha / "research" / "tool.py", "print('x')\n")
    _write(alpha / "research" / ".work" / "draft.md", "# Skipped folder\n")
    _write(alpha / "docs" / "spec.md", "# A spec, not research\n")
    _write(alpha / "research.md", "# Top-level file, not in research/\n")
    _write(outside / "secret.md", "# Outside secret\n")
    os.symlink(outside / "secret.md", alpha / "research" / "out.md")
    _write(beta / "research" / "beta.md", "# Beta research\n")
    return alpha


def _list(live, query: str = "") -> list[dict]:
    res = live.request("GET", "/api/research" + query)
    assert res.status == 200, res.text
    return json.loads(res.body)


def test_lists_every_projects_research_files_only(live, projects):
    rows = _list(live)
    assert sorted((r["project"], r["path_rel"], r["title"]) for r in rows) == [
        ("alpha", "research/deep/law.md", "AI law"),
        ("alpha", "research/money.md", "Money"),
        ("alpha", "research/options.html", "LLC & S-corp options"),
        ("alpha", "research/untitled.html", "untitled.html"),
        ("beta", "research/beta.md", "Beta research"),
    ]
    assert set(rows[0]) == {"id", "project", "group", "title", "path_rel", "updated"}
    assert rows[0]["id"] == rows[0]["project"] + ":" + rows[0]["path_rel"]


def test_the_index_cache_keeps_its_own_titles(live, projects):
    _list(live)
    cached = docs.project_docs({"name": "alpha", "path": str(projects)}, ("research/**/*.md", "research/**/*.html"))
    assert next(d for d in cached if d["path_rel"] == "research/options.html")["title"] == "options.html"


def test_project_filter_and_unknown_project(live, projects):
    assert {r["project"] for r in _list(live, "?project=beta")} == {"beta"}
    assert live.request("GET", "/api/research?project=nope").status == 404


def test_search_matches_an_html_title(live, projects):
    rows = _list(live, "?q=s-corp")
    assert [(r["path_rel"], r["match"]) for r in rows] == [("research/options.html", "title")]


def test_get_returns_the_text(live, projects):
    res = live.request("GET", "/api/research/alpha/" + quote("research/options.html", safe=""))
    assert res.status == 200, res.text
    body = json.loads(res.body)
    assert body["title"] == "LLC & S-corp options"
    assert "<body>x</body>" in body["text"]
    assert len(body["sha256"]) == 64


@pytest.mark.parametrize("path_rel", ["docs/spec.md", "research/export.xlsx", "research/tool.py"])
def test_get_refuses_a_file_that_is_not_research_404(live, projects, path_rel):
    res = live.request("GET", "/api/research/alpha/" + quote(path_rel, safe=""))
    assert res.status == 404
    assert "research index" in json.loads(res.body)["error"]


@pytest.mark.parametrize("path_rel", ["../outside/secret.md", "research/out.md", "/etc/passwd"])
def test_get_refuses_a_path_outside_the_project(live, projects, path_rel):
    res = live.request("GET", "/api/research/alpha/" + quote(path_rel, safe=""))
    assert res.status == 403, (path_rel, res.text)
    assert json.loads(res.body) == {"error": "path refused"}
    assert "Outside secret" not in res.text


def test_needs_the_token(live, projects):
    assert live.request("GET", "/api/research", token=False).status == 401


@pytest.mark.parametrize("text, title", [
    ("<TITLE>Plain</TITLE>", "Plain"),
    ("<title lang='en'> a &lt;b&gt; </title>", "a <b>"),
    ("<title>   </title>", None),
    ("<h1>No title</h1>", None),
])
def test_html_title(text, title):
    assert html_title(text) == title
