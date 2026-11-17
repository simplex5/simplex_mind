"""The Concepts routes (DASH-D1-080) over temporary project folders in a temporary brain
(conftest.py tmp_brain): each project's concepts/**/*.md, read only, through the docs index."""

import json
import os
import textwrap
from pathlib import Path
from urllib.parse import quote

import pytest

from server import docs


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
    """alpha with two concepts and files the concept glob leaves out; beta with one; gone has no folder."""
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
    _write(alpha / "concepts" / "structure.md", "# Business structure\n\n```\n+-----+\n| YOU |\n+-----+\n```\n")
    _write(alpha / "concepts" / "app" / "pricing.md", "# Pricing idea\nOne price.\n")
    _write(alpha / "docs" / "spec.md", "# A spec, not a concept\n")
    _write(alpha / "concept.md", "# Top-level file, not in concepts/\n")
    _write(alpha / "concepts" / "notes.txt", "not markdown\n")
    _write(alpha / "concepts" / ".work" / "draft.md", "# Skipped folder\n")
    _write(outside / "secret.md", "# Outside secret\n")
    os.symlink(outside / "secret.md", alpha / "concepts" / "out.md")
    _write(beta / "concepts" / "beta.md", "# Beta concept\n")
    return alpha


def _list(live, query: str = "") -> list[dict]:
    res = live.request("GET", "/api/concepts" + query)
    assert res.status == 200, res.text
    return json.loads(res.body)


def test_lists_every_projects_concepts_only(live, projects):
    rows = _list(live)
    assert sorted((r["project"], r["path_rel"], r["title"]) for r in rows) == [
        ("alpha", "concepts/app/pricing.md", "Pricing idea"),
        ("alpha", "concepts/structure.md", "Business structure"),
        ("beta", "concepts/beta.md", "Beta concept"),
    ]
    assert set(rows[0]) == {"id", "project", "group", "title", "path_rel", "updated"}
    assert rows[0]["id"] == rows[0]["project"] + ":" + rows[0]["path_rel"]


def test_project_filter_and_unknown_project(live, projects):
    assert {r["project"] for r in _list(live, "?project=beta")} == {"beta"}
    assert live.request("GET", "/api/concepts?project=nope").status == 404


def test_search(live, projects):
    rows = _list(live, "?q=pricing")
    assert [(r["path_rel"], r["match"]) for r in rows] == [("concepts/app/pricing.md", "title")]


def test_get_returns_the_text(live, projects):
    res = live.request("GET", "/api/concepts/alpha/" + quote("concepts/structure.md", safe=""))
    assert res.status == 200, res.text
    body = json.loads(res.body)
    assert body["title"] == "Business structure"
    assert "| YOU |" in body["text"]
    assert len(body["sha256"]) == 64


def test_get_refuses_a_doc_that_is_not_a_concept_404(live, projects):
    res = live.request("GET", "/api/concepts/alpha/" + quote("docs/spec.md", safe=""))
    assert res.status == 404
    assert "concepts index" in json.loads(res.body)["error"]


@pytest.mark.parametrize("path_rel", ["../outside/secret.md", "concepts/out.md", "/etc/passwd"])
def test_get_refuses_a_path_outside_the_project(live, projects, path_rel):
    res = live.request("GET", "/api/concepts/alpha/" + quote(path_rel, safe=""))
    assert res.status == 403, (path_rel, res.text)
    assert json.loads(res.body) == {"error": "path refused"}
    assert "Outside secret" not in res.text


def test_needs_the_token(live, projects):
    assert live.request("GET", "/api/concepts", token=False).status == 401
