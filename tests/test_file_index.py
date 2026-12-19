"""Per-file SQLite index DB tests (SIMP-D1-326): critical_terms validation,
deterministic summaries & tagging, incremental sync & OSError resilience,
manual/LLM preservation semantics, queries, manual tagging, mocked on-demand
LLM summarization, read-only health checks, fail-open related-file lookups,
and CLI dispatch."""

import json
import sqlite3
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import file_index as fi
import headless_llm
import repo_consistency as rc
from conftest import REPO_ROOT
from simplex_cli import cli


def _write(root: Path, rel: str, text: str = "") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _write_bytes(root: Path, rel: str, data: bytes) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def _sample_config(**overrides) -> dict:
    base = {
        "version": 1,
        "roles": [
            {"name": "archive/docs", "audience": "archive", "patterns": ["docs/archive/**"], "description": "Archive"},
            {"name": "tests", "audience": "test", "patterns": ["tests/**"], "description": "Tests"},
            {"name": "user-docs", "audience": "user-facing", "patterns": ["README.md", "PRIVACY.md"], "description": "User docs"},
            {"name": "docs", "audience": "internal", "patterns": ["docs/**"], "description": "Internal docs"},
            {"name": "scripts", "audience": "internal", "patterns": ["scripts/**"], "description": "Scripts"},
            {"name": "code", "audience": "internal", "patterns": ["src/**"], "description": "Code"},
        ],
        "overrides": {},
        "rules": [
            {
                "id": "no-bad-term",
                "description": "No forbidden term in user docs",
                "severity": "fail",
                "pattern": r"\bFORBIDDEN\b",
                "ignore_case": False,
                "skip_comments": False,
                "roles": ["user-docs"],
            },
            {
                "id": "warn-todo",
                "description": "TODO warning in code",
                "severity": "warn",
                "pattern": r"\bTODO\b",
                "ignore_case": False,
                "skip_comments": False,
                "roles": ["code"],
            },
        ],
        "chains": [
            {
                "id": "code-to-readme",
                "description": "Code changes check README",
                "when_changed": ["src/app.py"],
                "check_also": ["README.md"],
                "symmetric": False,
            },
            {
                "id": "doc-mirrors",
                "description": "Mirrored docs",
                "when_changed": ["README.md"],
                "check_also": ["PRIVACY.md"],
                "symmetric": True,
            },
        ],
        "critical_terms": [
            {
                "tag": "claude",
                "pattern": "claude",
                "ignore_case": True,
                "match_path": True,
                "description": "Claude mentions or paths",
            },
            {
                "tag": "claude-ref",
                "pattern": r"CLAUDE\.md\.ref",
                "ignore_case": True,
                "match_path": True,
                "description": "Legacy ref filename",
            },
            {
                "tag": "sqlite",
                "pattern": r"sqlite3?|connect_db",
                "ignore_case": True,
                "match_path": False,
                "description": "SQLite usage in content only",
            },
        ],
    }
    base.update(overrides)
    return base


def _write_config(root: Path, cfg: dict) -> Path:
    return _write(root, rc.CONFIG_REL, yaml.safe_dump(cfg, sort_keys=False))


def _seed_repo(tmp_path: Path, cfg: dict | None = None) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _write_config(root, cfg if cfg is not None else _sample_config())
    _write(
        root,
        "src/app.py",
        '"""Core app entry point for SQLite helper.\n\nMore details."""\n'
        "def run():\n"
        "    # TODO: wire sqlite3 via connect_db\n"
        "    return 'claude'\n",
    )
    _write(
        root,
        "README.md",
        "---\ntitle: Demo\n---\n\n# Simplex Demo Guide\n\nMentions Claude once.\n",
    )
    _write(
        root,
        "PRIVACY.md",
        "# Privacy Notes\n\nNo telemetry.\n",
    )
    _write(
        root,
        "scripts/setup.sh",
        "#!/usr/bin/env bash\n# Bootstrap local environment\necho hi\n",
    )
    _write(
        root,
        "tests/fixtures/readiness-project/CLAUDE.md.ref",
        "# readiness-demo\n\nFixture body without the word.\n",
    )
    _write_bytes(root, "docs/archive/icon.png", b"\x89PNG\r\n\x1a\n\x00\x01claude")
    return root


# ── critical_terms validation in repo_consistency.load_config ────────────────


def test_load_config_critical_terms_validation(tmp_path):
    # Omitted critical_terms defaults to []
    cfg_no_terms = _sample_config()
    cfg_no_terms.pop("critical_terms")
    _write_config(tmp_path, cfg_no_terms)
    loaded = rc.load_config(tmp_path)
    assert loaded["critical_terms"] == []

    # Valid entries preserve defaults for ignore_case / match_path / description
    _write_config(
        tmp_path,
        _sample_config(
            critical_terms=[{"tag": "hermes", "pattern": "hermes"}]
        ),
    )
    loaded = rc.load_config(tmp_path)
    assert loaded["critical_terms"] == [{
        "tag": "hermes",
        "pattern": "hermes",
        "ignore_case": True,
        "match_path": True,
        "description": "",
    }]

    # Duplicate tag rejected
    _write_config(
        tmp_path,
        _sample_config(
            critical_terms=[
                {"tag": "dup", "pattern": "a"},
                {"tag": "dup", "pattern": "b"},
            ]
        ),
    )
    with pytest.raises(ValueError, match="duplicate critical_term tag"):
        rc.load_config(tmp_path)

    # Invalid regex rejected
    _write_config(
        tmp_path,
        _sample_config(
            critical_terms=[{"tag": "broken", "pattern": "[unclosed"}]
        ),
    )
    with pytest.raises(ValueError, match="invalid regex"):
        rc.load_config(tmp_path)

    # Non-slug tag rejected
    _write_config(
        tmp_path,
        _sample_config(
            critical_terms=[{"tag": "Bad Tag!", "pattern": "foo"}]
        ),
    )
    with pytest.raises(ValueError, match="lowercase slug"):
        rc.load_config(tmp_path)

    # Non-bool flags rejected
    _write_config(
        tmp_path,
        _sample_config(
            critical_terms=[{"tag": "ok", "pattern": "foo", "match_path": "yes"}]
        ),
    )
    with pytest.raises(ValueError, match="match_path must be a boolean"):
        rc.load_config(tmp_path)


# ── deterministic summary extraction ─────────────────────────────────────────


def test_extract_summary_formats():
    py_doc = b'"""First docstring line.\n\nSecond line."""\nx = 1\n'
    assert fi.extract_summary("src/a.py", py_doc, False) == "First docstring line."

    py_broken = b"#!/usr/bin/env python3\n# Fallback header comment\ndef broken(:\n"
    assert fi.extract_summary("src/broken.py", py_broken, False) == "Fallback header comment"

    md_fm = b"---\nname: test\n---\n\n<!-- note -->\n# Heading Title\nBody.\n"
    assert fi.extract_summary("docs/a.md", md_fm, False) == "Heading Title"

    ref_md = b"# readiness-demo\n\nBody.\n"
    assert fi.extract_summary("tests/CLAUDE.md.ref", ref_md, False) == "readiness-demo"

    sh_src = b"#!/bin/bash\n# Install hooks cleanly\nset -e\n"
    assert fi.extract_summary("scripts/install.sh", sh_src, False) == "Install hooks cleanly"

    js_src = b"/**\n * Dashboard panel renderer\n */\nexport const x = 1;\n"
    assert fi.extract_summary("web/App.tsx", js_src, False) == "Dashboard panel renderer"

    js_line = b"// Lightweight relay helper\nexport {};\n"
    assert fi.extract_summary("web/relay.ts", js_line, False) == "Lightweight relay helper"

    json_src = b'{"name": "demo", "description": "JSON package description"}\n'
    assert fi.extract_summary("package.json", json_src, False) == "JSON package description"

    assert fi.extract_summary("assets/logo.png", b"\x89PNG\x00\x01", True) == "binary asset (png, 6 bytes)"
    assert fi.extract_summary("assets/blob", b"\x00\x01\x02", True) == "binary asset (file, 3 bytes)"


# ── sync_index, idempotency, cascades, OSError guard ─────────────────────────


def test_sync_index_skips_without_config_and_does_not_create_db(tmp_path):
    res = fi.sync_index(tmp_path)
    assert res["skipped"] is True
    assert res["reason"] == "no config"
    assert res["tracked"] == 0
    assert not (tmp_path / "database" / "file_index.db").exists()


def test_sync_index_full_and_incremental_lifecycle(tmp_path):
    root = _seed_repo(tmp_path)
    first = fi.sync_index(root)
    assert first["skipped"] is False
    assert first["tracked"] == 7  # 6 seeded files + docs/repo_consistency.yaml
    assert first["added"] == 7
    assert first["updated"] == 0
    assert first["removed"] == 0
    assert first["unchanged"] == 0
    assert first["config_rebuilt"] is True
    db = Path(first["db_path"])
    assert db.is_file()

    # Verify summaries, tags, chains, and audit hits were stored
    rows = {r["path"]: r for r in fi.query_files(root)}
    assert rows["src/app.py"]["summary"] == "Core app entry point for SQLite helper."
    assert rows["src/app.py"]["summary_source"] == "auto"
    assert rows["src/app.py"]["warn_hits"] == 1
    assert rows["src/app.py"]["fail_hits"] == 0
    assert "sqlite" in rows["src/app.py"]["tags"]
    assert "claude" in rows["src/app.py"]["tags"]
    assert rows["src/app.py"]["chains"] == ["README.md"]

    assert rows["README.md"]["summary"] == "Simplex Demo Guide"
    assert rows["README.md"]["chains"] == ["PRIVACY.md"]
    assert rows["PRIVACY.md"]["chains"] == ["README.md"]  # symmetric chain

    assert rows["scripts/setup.sh"]["summary"] == "Bootstrap local environment"
    assert rows["docs/archive/icon.png"]["summary"].startswith("binary asset (png,")

    # Path matching tags CLAUDE.md.ref even though its body doesn't contain "claude"
    ref_row = rows["tests/fixtures/readiness-project/CLAUDE.md.ref"]
    assert "claude" in ref_row["tags"]
    assert "claude-ref" in ref_row["tags"]

    # Second run is completely idempotent
    second = fi.sync_index(root)
    assert second["added"] == 0
    assert second["updated"] == 0
    assert second["removed"] == 0
    assert second["unchanged"] == 7
    assert second["config_rebuilt"] is False

    # Editing one file updates only that file
    _write(root, "PRIVACY.md", "# Privacy Policy Updated\n\nStill clean.\n")
    third = fi.sync_index(root)
    assert third["added"] == 0
    assert third["updated"] == 1
    assert third["removed"] == 0
    assert third["unchanged"] == 6
    assert third["config_rebuilt"] is False
    updated_priv = fi.query_files(root, search="Privacy Policy Updated")
    assert [r["path"] for r in updated_priv] == ["PRIVACY.md"]

    # Deleting a file removes it and cascades its tags/chains/hits
    (root / "scripts/setup.sh").unlink()
    fourth = fi.sync_index(root)
    assert fourth["removed"] == 1
    assert fourth["tracked"] == 6
    con = sqlite3.connect(db)
    try:
        assert con.execute("SELECT COUNT(*) FROM files WHERE path = 'scripts/setup.sh'").fetchone()[0] == 0
        assert con.execute("SELECT COUNT(*) FROM file_tags WHERE path = 'scripts/setup.sh'").fetchone()[0] == 0
    finally:
        con.close()

    # Changing docs/repo_consistency.yaml triggers config_rebuilt=True
    cfg = _sample_config()
    cfg["critical_terms"].append({"tag": "privacy", "pattern": "privacy", "ignore_case": True, "match_path": True})
    _write_config(root, cfg)
    fifth = fi.sync_index(root)
    assert fifth["config_rebuilt"] is True
    priv_rows = fi.query_files(root, tags=["privacy"])
    assert any(r["path"] == "PRIVACY.md" for r in priv_rows)


def test_sync_index_guards_oserror_race(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    real_tracked = rc.tracked_files

    def tracked_with_ghost(r):
        return sorted(real_tracked(r) + ["src/vanished_mid_sync.py"])

    monkeypatch.setattr(rc, "tracked_files", tracked_with_ghost)
    res = fi.sync_index(root)
    assert res["skipped"] is False
    assert res["tracked"] == 7
    paths = [r["path"] for r in fi.query_files(root)]
    assert "src/vanished_mid_sync.py" not in paths


# ── preservation semantics (manual tags + llm summaries/tags) ────────────────


def test_preservation_manual_and_llm_across_config_and_content_changes(tmp_path):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)

    # Add manual tag to src/app.py
    fi.modify_tags(root, "src/app.py", add=["core-entry", "critical-path"])

    # Simulate an LLM summary + LLM tags on src/app.py
    db = fi.db_path_for(root)
    con = sqlite3.connect(db)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute(
            "UPDATE files SET summary = 'Rich LLM summary of app.', summary_source = 'llm' WHERE path = 'src/app.py'"
        )
        con.execute(
            "INSERT INTO file_tags (path, tag, source, match_count) VALUES ('src/app.py', 'semantic-tag', 'llm', 1)"
        )
        con.commit()
    finally:
        con.close()

    # 1. Config rebuild with UNCHANGED content_hash -> preserves BOTH manual tags AND llm summary/tags
    cfg = _sample_config()
    cfg["critical_terms"].append({"tag": "demo", "pattern": "demo", "ignore_case": True, "match_path": True})
    _write_config(root, cfg)
    res_cfg = fi.sync_index(root)
    assert res_cfg["config_rebuilt"] is True

    app = fi.query_files(root, search="src/app.py")[0]
    assert app["summary"] == "Rich LLM summary of app."
    assert app["summary_source"] == "llm"
    assert app["manual_tags"] == ["core-entry", "critical-path"]
    assert app["llm_tags"] == ["semantic-tag"]

    # 2. Content edit -> resets summary to 'auto' and clears stale 'llm' tags, while KEEPING 'manual' tags!
    _write(root, "src/app.py", '"""Updated deterministic docstring."""\nx = 2\n')
    res_edit = fi.sync_index(root)
    assert res_edit["updated"] == 1

    app_after = fi.query_files(root, search="src/app.py")[0]
    assert app_after["summary"] == "Updated deterministic docstring."
    assert app_after["summary_source"] == "auto"
    assert app_after["llm_tags"] == []
    assert app_after["manual_tags"] == ["core-entry", "critical-path"]
    assert "core-entry" in app_after["tags"]


# ── query_files & real-repo smoke check ──────────────────────────────────────


def test_query_files_filters_and_auto_sync(tmp_path):
    root = _seed_repo(tmp_path)

    # Missing DB + auto_sync=False -> empty, no DB created
    assert fi.query_files(root, auto_sync=False) == []
    assert not fi.db_path_for(root).exists()

    # auto_sync=True builds DB
    all_rows = fi.query_files(root, auto_sync=True)
    assert len(all_rows) == 7

    # Single tag
    claude_paths = [r["path"] for r in fi.query_files(root, tags=["claude"])]
    assert "src/app.py" in claude_paths
    assert "README.md" in claude_paths
    assert "tests/fixtures/readiness-project/CLAUDE.md.ref" in claude_paths

    # Multiple tags: any vs all
    any_rows = [r["path"] for r in fi.query_files(root, tags=["claude-ref", "sqlite"], match_all_tags=False)]
    assert set(any_rows) == {
        "docs/repo_consistency.yaml",
        "src/app.py",
        "tests/fixtures/readiness-project/CLAUDE.md.ref",
    }
    all_tags_rows = fi.query_files(root, tags=["claude", "claude-ref"], match_all_tags=True)
    assert [r["path"] for r in all_tags_rows] == ["tests/fixtures/readiness-project/CLAUDE.md.ref"]

    # Role, audience, summary_source, substring search, limit
    assert [r["path"] for r in fi.query_files(root, role="user-docs")] == ["PRIVACY.md", "README.md"]
    assert [r["path"] for r in fi.query_files(root, audience="test")] == [
        "tests/fixtures/readiness-project/CLAUDE.md.ref"
    ]
    assert len(fi.query_files(root, summary_source="auto", limit=2)) == 2
    assert [r["path"] for r in fi.query_files(root, search="simplex demo")] == ["README.md"]


def test_real_repo_smoke_claude_ref_fixture_tagged():
    # conftest isolates file_index.DB_PATH into tmp_path so live database/ is untouched
    assert fi.db_path_for(REPO_ROOT).resolve() != (REPO_ROOT / "database" / "file_index.db").resolve()
    res = fi.sync_index(REPO_ROOT)
    assert res["skipped"] is False
    assert res["tracked"] > 50
    matches = fi.query_files(REPO_ROOT, tags=["claude-ref", "claude"], match_all_tags=True)
    paths = [r["path"] for r in matches]
    assert "tests/fixtures/readiness-project/CLAUDE.md.ref" in paths


# ── modify_tags ──────────────────────────────────────────────────────────────


def test_modify_tags_add_remove_and_validation(tmp_path):
    root = _seed_repo(tmp_path)

    # Auto-syncs when DB is missing
    added = fi.modify_tags(root, "README.md", add=["Onboarding", "top-doc"])
    assert added["manual_tags"] == ["onboarding", "top-doc"]
    assert "onboarding" in added["tags"]

    removed = fi.modify_tags(root, "README.md", remove=["onboarding"])
    assert removed["manual_tags"] == ["top-doc"]

    # Removing an auto tag via manual remove does not delete auto tags
    after = fi.modify_tags(root, "README.md", remove=["claude"])
    assert "claude" in after["auto_tags"]

    with pytest.raises(ValueError, match="not in file index"):
        fi.modify_tags(root, "does/not/exist.py", add=["ok"])

    with pytest.raises(ValueError, match="invalid tag"):
        fi.modify_tags(root, "README.md", add=["not valid!"])


# ── summarize_files (dry-run + mocked headless_llm) ──────────────────────────


def test_summarize_files_dry_run_makes_zero_subprocess_calls(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)

    def _boom(*args, **kwargs):
        raise AssertionError("subprocess.run must never be called during dry_run")

    monkeypatch.setattr(subprocess, "run", _boom)
    res = fi.summarize_files(root, role="user-docs", dry_run=True)
    assert res["dry_run"] is True
    assert res["selected"] == ["PRIVACY.md", "README.md"]
    assert res["count"] == 2
    assert res["skipped_already_llm"] == 0


def test_summarize_files_mocked_backend_stores_llm_summary_and_skips_second_run(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)

    monkeypatch.setattr(
        headless_llm,
        "resolve_backend",
        lambda backend=None, **kw: ("agy", "/fake/agy", backend or "auto"),
    )
    calls: list[list[str]] = []

    def _fake_run(cmd, *, input, capture_output, text, timeout, encoding, errors, cwd):
        calls.append(cmd)
        assert Path(cwd).is_dir()
        if "PRIVACY.md" in input:
            payload = {"summary": "Documents local-only data privacy guarantees.", "tags": ["privacy", "local-only"]}
        else:
            payload = {"summary": "Main README introducing the demo repository.", "tags": ["overview", "Bad Tag!"]}
        envelope = json.dumps({"result": json.dumps(payload), "is_error": False})
        return SimpleNamespace(returncode=0, stdout=envelope, stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)

    res = fi.summarize_files(root, role="user-docs", limit=5, backend="agy", effort="low")
    assert res["dry_run"] is False
    assert res["backend"] == "agy"
    assert len(res["summarized"]) == 2
    assert res["errors"] == []
    assert len(calls) == 2

    rows = {r["path"]: r for r in fi.query_files(root, role="user-docs")}
    assert rows["PRIVACY.md"]["summary"] == "Documents local-only data privacy guarantees."
    assert rows["PRIVACY.md"]["summary_source"] == "llm"
    assert rows["PRIVACY.md"]["llm_tags"] == ["local-only", "privacy"]
    # Invalid tag filtered out, valid tag kept
    assert rows["README.md"]["llm_tags"] == ["overview"]

    # Second run skips already-llm files
    res2 = fi.summarize_files(root, role="user-docs", limit=5, backend="agy")
    assert res2["count"] == 0
    assert res2["skipped_already_llm"] == 2
    assert len(calls) == 2  # no additional subprocess calls

    # force=True re-summarizes them
    res3 = fi.summarize_files(root, paths=["PRIVACY.md"], backend="agy", force=True)
    assert res3["count"] == 1
    assert len(res3["summarized"]) == 1
    assert len(calls) == 3


def test_summarize_files_records_per_file_errors_without_crashing(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)
    monkeypatch.setattr(
        headless_llm,
        "resolve_backend",
        lambda backend=None, **kw: ("codex", "/fake/codex", "codex"),
    )

    def _flaky_run(cmd, *, input, **kw):
        if "PRIVACY.md" in input:
            return SimpleNamespace(returncode=1, stdout="", stderr="backend failure")
        return SimpleNamespace(
            returncode=0,
            stdout='{"summary": "Good summary.", "tags": ["docs"]}',
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", _flaky_run)
    res = fi.summarize_files(root, role="user-docs", backend="codex")
    assert len(res["summarized"]) == 1
    assert res["summarized"][0]["path"] == "README.md"
    assert len(res["errors"]) == 1
    assert res["errors"][0]["path"] == "PRIVACY.md"


def test_summarize_files_preserves_after_edit_and_reselects_stale_llm(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)

    monkeypatch.setattr(
        headless_llm,
        "resolve_backend",
        lambda backend=None, **kw: ("agy", "/fake/agy", backend or "auto"),
    )
    replies = iter([
        {"summary": "LLM v1 summary after edit.", "tags": ["privacy-v1"]},
        {"summary": "LLM v2 summary after second edit.", "tags": ["privacy-v2"]},
    ])

    def _fake_run(cmd, *, input, **kw):
        payload = next(replies)
        envelope = json.dumps({"result": json.dumps(payload), "is_error": False})
        return SimpleNamespace(returncode=0, stdout=envelope, stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)

    # Path A: edit file without syncing -> summarize -> sync_index preserves LLM summary & tags
    _write(root, "PRIVACY.md", "# Privacy v1\n\nUpdated text before summarize.\n")
    res_a = fi.summarize_files(root, paths=["PRIVACY.md"], backend="agy")
    assert len(res_a["summarized"]) == 1
    assert res_a["errors"] == []

    sync_after_a = fi.sync_index(root)
    assert sync_after_a["updated"] == 0
    row_a = fi.query_files(root, search="PRIVACY.md")[0]
    assert row_a["summary"] == "LLM v1 summary after edit."
    assert row_a["summary_source"] == "llm"
    assert row_a["llm_tags"] == ["privacy-v1"]

    # Path B: LLM-summarized file edited -> dry_run treats it as eligible without mutating DB
    _write(root, "PRIVACY.md", "# Privacy v2\n\nSecond edit after LLM summary.\n")
    dry = fi.summarize_files(root, paths=["PRIVACY.md"], dry_run=True)
    assert dry["selected"] == ["PRIVACY.md"]
    assert dry["count"] == 1
    assert dry["skipped_already_llm"] == 0
    assert fi.index_health(root)["stale_count"] == 1  # dry_run did not mutate DB

    # Real summarize re-syncs, re-selects, updates content_hash, and survives next sync_index
    res_b = fi.summarize_files(root, paths=["PRIVACY.md"], backend="agy")
    assert res_b["selected"] == ["PRIVACY.md"]
    assert len(res_b["summarized"]) == 1
    assert fi.sync_index(root)["updated"] == 0
    row_b = fi.query_files(root, search="PRIVACY.md")[0]
    assert row_b["summary"] == "LLM v2 summary after second edit."
    assert row_b["summary_source"] == "llm"
    assert row_b["llm_tags"] == ["privacy-v2"]


def test_summarize_files_limit_zero_and_negative(tmp_path, monkeypatch, capsys):
    root = _seed_repo(tmp_path)
    fi.sync_index(root)

    def _boom(*args, **kwargs):
        raise AssertionError("backend must never be called when limit == 0 or < 0")

    monkeypatch.setattr(headless_llm, "resolve_backend", _boom)
    monkeypatch.setattr(subprocess, "run", _boom)

    # limit == 0 selects 0 files and makes 0 backend calls
    res_dry = fi.summarize_files(root, limit=0, dry_run=True)
    assert res_dry["selected"] == []
    assert res_dry["count"] == 0

    res_live = fi.summarize_files(root, limit=0, dry_run=False)
    assert res_live["selected"] == []
    assert res_live["count"] == 0
    assert res_live["summarized"] == []

    # limit < 0 raises ValueError in Python API and exits 2 in CLI
    with pytest.raises(ValueError, match="limit must be >= 0"):
        fi.summarize_files(root, limit=-1)

    assert fi.main(["summarize", "--limit", "-1", "--root", str(root)]) == 2
    assert "limit must be >= 0" in capsys.readouterr().err

    assert cli.main(["files", "summarize", "--limit", "-1", "--root", str(root)]) == 2
    assert "limit must be >= 0" in capsys.readouterr().err


def test_extract_auto_tags_prefilter_matches_naive_regex():
    import re

    cfg = rc.load_config(REPO_ROOT)
    terms = list(cfg["critical_terms"]) + [
        {"tag": "inline-ic", "pattern": r"(?i)SpecialToken", "ignore_case": False, "match_path": True},
    ]
    sample_path = "tests/fixtures/readiness-project/CLAUDE.md.ref"
    sample_text = (
        "Claude and HERMES and agy_statusline.sh plus .agents/rules/x.md\n"
        "headless_llm runs claude -p or hermes chat --oneshot with .mcp.json\n"
        "connect_db opens database/tickets.db and memory.db; dashboard & office/src\n"
        "checklist, subagent implementer-m, privacy, bootstrap, config.json, project_relay\n"
        "repo_consistency file_index specialtoken\n"
    )
    got = fi.extract_auto_tags(sample_path, sample_text, terms)
    expected = []
    for t in terms:
        rx = re.compile(t["pattern"], re.IGNORECASE if t.get("ignore_case", True) else 0)
        cnt = len(rx.findall(sample_text)) + (len(rx.findall(sample_path)) if t.get("match_path", True) else 0)
        if cnt > 0:
            expected.append((t["tag"], cnt))
    expected.sort()
    assert got == expected


def test_extract_auto_tags_brace_quantifiers_named_groups_and_char_ranges():
    import re

    terms = [
        {"tag": "sha-hex", "pattern": r"sha[0-9a-f]{7,40}", "ignore_case": True, "match_path": False},
        {"tag": "opt-brace", "pattern": r"ab{,2}c", "ignore_case": True, "match_path": False},
        {"tag": "named-backref", "pattern": r"(?P<x>a)(?P=x)", "ignore_case": True, "match_path": False},
        {"tag": "ascii-range", "pattern": r"[A-_]+", "ignore_case": True, "match_path": False},
    ]
    sample_text = "commit sha1234567 and ac plus abc and AA and [Z_]"
    got = fi.extract_auto_tags("src/sample.py", sample_text, terms)
    expected = []
    for t in terms:
        rx = re.compile(t["pattern"], re.IGNORECASE if t.get("ignore_case", True) else 0)
        cnt = len(rx.findall(sample_text))
        if cnt > 0:
            expected.append((t["tag"], cnt))
    expected.sort()
    assert got == expected
    assert dict(got)["sha-hex"] == 1
    assert dict(got)["opt-brace"] == 2
    assert dict(got)["named-backref"] == 1
    assert dict(got)["ascii-range"] > 0


# ── index_health ─────────────────────────────────────────────────────────────


def test_index_health_states_and_readonly(tmp_path):
    root = _seed_repo(tmp_path)

    # 1. Missing DB -> status 'missing', does not create DB
    h_missing = fi.index_health(root)
    assert h_missing["status"] == "missing"
    assert h_missing["db_exists"] is False
    assert h_missing["tracked_count"] == 7
    assert h_missing["indexed_count"] == 0
    assert len(h_missing["missing_paths"]) == 7
    assert not fi.db_path_for(root).exists()

    # 2. Freshly synced -> status 'ok'
    fi.sync_index(root)
    h_ok = fi.index_health(root)
    assert h_ok["status"] == "ok"
    assert h_ok["db_exists"] is True
    assert h_ok["tracked_count"] == 7
    assert h_ok["indexed_count"] == 7
    assert h_ok["missing_paths"] == []
    assert h_ok["extra_paths"] == []
    assert h_ok["stale_count"] == 0
    assert h_ok["config_stale"] is False
    assert h_ok["unclassified_count"] == 0
    assert h_ok["fail_hits"] == 0
    assert h_ok["warn_hits"] == 1
    assert h_ok["tag_count"] > 0

    # 3. Modified tracked file -> status 'stale' (stale_count == 1)
    _write(root, "PRIVACY.md", "# Changed on disk\n")
    h_stale = fi.index_health(root)
    assert h_stale["status"] == "stale"
    assert h_stale["stale_count"] == 1

    # Sync back to ok, then add new unindexed file -> 'stale' (missing_paths)
    fi.sync_index(root)
    _write(root, "src/new_file.py", "x = 1\n")
    h_missing_file = fi.index_health(root)
    assert h_missing_file["status"] == "stale"
    assert h_missing_file["missing_paths"] == ["src/new_file.py"]

    # Sync then edit config -> 'stale' (config_stale)
    fi.sync_index(root)
    cfg = _sample_config()
    cfg["critical_terms"].append({"tag": "extra", "pattern": "extra"})
    _write_config(root, cfg)
    h_cfg_stale = fi.index_health(root)
    assert h_cfg_stale["status"] == "stale"
    assert h_cfg_stale["config_stale"] is True

    # 4. Fail hit -> status 'unhealthy'
    _write(root, "README.md", "# Guide\n\nContains FORBIDDEN phrase.\n")
    fi.sync_index(root)
    h_fail = fi.index_health(root)
    assert h_fail["status"] == "unhealthy"
    assert h_fail["fail_hits"] == 1

    # Clear fail hit, add unclassified file -> status 'unhealthy'
    _write(root, "README.md", "# Clean Guide\n")
    _write(root, "orphan.txt", "no role matches\n")
    fi.sync_index(root)
    h_unclass = fi.index_health(root)
    assert h_unclass["status"] == "unhealthy"
    assert h_unclass["unclassified_count"] == 1


def test_index_health_handles_corrupt_and_partial_db_cleanly(tmp_path):
    root = _seed_repo(tmp_path)
    db = fi.db_path_for(root)
    db.parent.mkdir(parents=True, exist_ok=True)

    # 1. Corrupt/truncated garbage bytes
    db.write_bytes(b"not a valid sqlite database file at all")
    h_corrupt = fi.index_health(root)
    assert h_corrupt["status"] == "stale"
    assert h_corrupt["db_exists"] is True
    assert h_corrupt["config_stale"] is True
    assert h_corrupt["indexed_count"] == 0
    assert len(h_corrupt["missing_paths"]) == 7
    assert set(h_corrupt.keys()) == {
        "status", "db_exists", "tracked_count", "indexed_count", "missing_paths",
        "extra_paths", "stale_count", "config_stale", "unclassified_count",
        "fail_hits", "warn_hits", "tag_count", "llm_summary_count", "manual_tag_count",
    }

    # 2. Partial schema (files table exists, secondary tables missing)
    db.unlink()
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE files (path TEXT PRIMARY KEY)")
        con.commit()
    finally:
        con.close()
    h_partial = fi.index_health(root)
    assert h_partial["status"] == "stale"
    assert h_partial["db_exists"] is True
    assert h_partial["config_stale"] is True
    assert h_partial["indexed_count"] == 0


def test_sync_index_self_heals_corrupt_and_partial_db(tmp_path, monkeypatch, capsys):
    root = _seed_repo(tmp_path)
    db = fi.db_path_for(root)
    db.parent.mkdir(parents=True, exist_ok=True)

    # 1. Corrupt non-SQLite DB bytes + stray sidecars -> sync_index self-heals cleanly
    db.write_bytes(b"corrupt non-sqlite garbage bytes" * 20)
    Path(f"{db}-wal").write_bytes(b"stale wal")
    Path(f"{db}-shm").write_bytes(b"stale shm")
    res_corrupt = fi.sync_index(root)
    assert res_corrupt["skipped"] is False
    assert res_corrupt["config_rebuilt"] is True
    assert res_corrupt["tracked"] == 7
    assert fi.index_health(root)["status"] == "ok"

    # 2. Partial-schema DB (`files` missing required columns) -> sync_index self-heals cleanly
    fi._unlink_db_family(db)
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE files (path TEXT)")
        con.commit()
    finally:
        con.close()
    res_partial = fi.sync_index(root)
    assert res_partial["skipped"] is False
    assert res_partial["config_rebuilt"] is True
    assert res_partial["tracked"] == 7
    assert fi.index_health(root)["status"] == "ok"

    # 3. CLI main() catches unhandled sqlite3.Error cleanly (exit 1, stderr ERROR, no traceback)
    def _boom_sqlite(*args, **kwargs):
        raise sqlite3.DatabaseError("simulated disk I/O error")

    monkeypatch.setattr(fi, "sync_index", _boom_sqlite)
    rc_code = fi.main(["sync", "--root", str(root)])
    assert rc_code == 1
    assert "ERROR simulated disk I/O error" in capsys.readouterr().err


def test_index_health_staleness_precedes_unhealthy(tmp_path):
    root = _seed_repo(tmp_path)
    _write(root, "README.md", "# Guide\n\nContains FORBIDDEN phrase.\n")
    fi.sync_index(root)

    # Fresh DB with a recorded fail hit -> unhealthy
    h_before = fi.index_health(root)
    assert h_before["status"] == "unhealthy"
    assert h_before["fail_hits"] == 1

    # Fix the violation on disk without re-syncing -> stale (not trapped in unhealthy)
    _write(root, "README.md", "# Guide\n\nClean text now.\n")
    h_after_fix = fi.index_health(root)
    assert h_after_fix["status"] == "stale"
    assert h_after_fix["stale_count"] == 1
    assert h_after_fix["fail_hits"] == 1

    # After sync_index -> ok
    fi.sync_index(root)
    h_clean = fi.index_health(root)
    assert h_clean["status"] == "ok"
    assert h_clean["fail_hits"] == 0


def test_summarize_files_dry_run_without_db_does_not_create_db(tmp_path, monkeypatch):
    root = _seed_repo(tmp_path)
    db = fi.db_path_for(root)
    assert not db.exists()

    def _boom(*args, **kwargs):
        raise AssertionError("subprocess.run must never be called during dry_run")

    monkeypatch.setattr(subprocess, "run", _boom)

    # Role filter + binary exclusion (assets/logo.png is binary and must be excluded)
    res_role = fi.summarize_files(root, role="user-docs", dry_run=True)
    assert res_role == {
        "dry_run": True,
        "selected": ["PRIVACY.md", "README.md"],
        "count": 2,
        "skipped_already_llm": 0,
    }
    assert not db.exists()

    # Path filter + limit + binary skip across whole repo
    res_all = fi.summarize_files(root, limit=100, dry_run=True)
    assert "assets/logo.png" not in res_all["selected"]
    assert "src/app.py" in res_all["selected"]
    assert not db.exists()

    res_path = fi.summarize_files(root, paths=["src/app.py", "assets/logo.png"], dry_run=True)
    assert res_path["selected"] == ["src/app.py"]
    assert res_path["count"] == 1
    assert not db.exists()

    res_lim = fi.summarize_files(root, limit=1, dry_run=True)
    assert res_lim["count"] == 1
    assert not db.exists()


# ── related_files_for_paths ──────────────────────────────────────────────────


def test_related_files_for_paths_fail_open_and_lookup(tmp_path):
    root = _seed_repo(tmp_path)

    # Fail-open when DB does not exist
    empty = fi.related_files_for_paths(root, ["src/app.py"])
    assert empty == {"changed_tags": {}, "shared_by_tag": {}, "chains": [], "hits": []}
    assert not fi.db_path_for(root).exists()

    # Add an archive doc mentioning claude + a fail hit on README.md
    _write(root, "docs/archive/old_notes.md", "# Old notes\nMentions Claude.\n")
    _write(root, "README.md", "# Demo\nClaude and FORBIDDEN.\n")
    fi.sync_index(root)

    rel = fi.related_files_for_paths(root, ["src/app.py"])
    assert rel["changed_tags"] == {"src/app.py": ["claude", "sqlite"]}
    # README.md (user-facing) is ranked before tests/ and archive/
    claude_peers = rel["shared_by_tag"]["claude"]
    assert "src/app.py" not in claude_peers
    assert claude_peers[0] == "README.md"
    assert claude_peers.index("README.md") < claude_peers.index("docs/archive/old_notes.md")
    # Missing chain partner README.md reported
    assert rel["chains"] == [{
        "chain_id": "code-to-readme",
        "changed": ["src/app.py"],
        "missing": ["README.md"],
    }]
    # Active warn hit on src/app.py reported
    assert len(rel["hits"]) == 1
    assert rel["hits"][0]["rule_id"] == "warn-todo"

    # When both chain partners are changed, chain has no missing partners and is omitted
    both = fi.related_files_for_paths(root, ["src/app.py", "README.md"])
    assert all(c["chain_id"] != "code-to-readme" for c in both["chains"])
    assert any(h["rule_id"] == "no-bad-term" for h in both["hits"])

    # Respects max_per_tag cap
    capped = fi.related_files_for_paths(root, ["src/app.py"], max_per_tag=1)
    assert len(capped["shared_by_tag"]["claude"]) == 1


# ── CLI subcommands & simplex dispatch ───────────────────────────────────────


def test_file_index_cli_subcommands_and_simplex_dispatch(tmp_path, capsys):
    root = _seed_repo(tmp_path)

    # sync --json
    assert fi.main(["sync", "--json", "--root", str(root)]) == 0
    sync_out = json.loads(capsys.readouterr().out)
    assert sync_out["tracked"] == 7

    # query --tag --json
    assert fi.main(["query", "--tag", "claude-ref", "--json", "--root", str(root)]) == 0
    q_out = json.loads(capsys.readouterr().out)
    assert [f["path"] for f in q_out["files"]] == ["tests/fixtures/readiness-project/CLAUDE.md.ref"]

    # tag --add / --remove --json
    assert fi.main(["tag", "README.md", "--add", "entry", "docs-top", "--json", "--root", str(root)]) == 0
    t_out = json.loads(capsys.readouterr().out)
    assert t_out["manual_tags"] == ["docs-top", "entry"]

    assert fi.main(["tag", "README.md", "--remove", "entry", "--json", "--root", str(root)]) == 0
    t_out2 = json.loads(capsys.readouterr().out)
    assert t_out2["manual_tags"] == ["docs-top"]

    # summarize --dry-run --json
    assert fi.main(["summarize", "--role", "user-docs", "--dry-run", "--json", "--root", str(root)]) == 0
    s_out = json.loads(capsys.readouterr().out)
    assert s_out["dry_run"] is True
    assert s_out["selected"] == ["PRIVACY.md", "README.md"]

    # simplex CLI registration and --help
    for sub in ("sync", "query", "tag", "summarize"):
        assert cli.COMMANDS[("files", sub)] == ("file_index", [sub])
        assert cli.main(["files", sub, "--help"]) == 0
        capsys.readouterr()
