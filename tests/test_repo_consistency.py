"""Repo consistency checks (SIMP-D1-325): tracked file roles, scoped consistency
rules (with comment stripping and allowlists), file-chain couplings, CLI dispatch,
doctor integration, git_commit non-blocking warnings, and repo-wide invariants."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import doctor
import git_commit
import repo_consistency as rc
from conftest import REPO_ROOT
from simplex_cli import cli


def _write(root: Path, rel: str, text: str = "") -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _write_config(root: Path, cfg: dict) -> Path:
    return _write(root, rc.CONFIG_REL, yaml.safe_dump(cfg, sort_keys=False))


def _minimal_config(**overrides) -> dict:
    base = {
        "version": 1,
        "roles": [
            {"name": "tests", "audience": "test", "patterns": ["tests/**", "**/*.test.tsx"], "description": "Tests"},
            {"name": "ui", "audience": "user-facing", "patterns": ["web/src/**"], "description": "UI"},
            {"name": "docs", "audience": "user-facing", "patterns": ["README.md", "docs/**"], "description": "Docs"},
            {"name": "code", "audience": "internal", "patterns": ["src/**"], "description": "Code"},
        ],
        "overrides": {},
        "rules": [],
        "chains": [],
    }
    base.update(overrides)
    return base


def _init_git_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=root, check=True)


# ── glob_match ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "path, pattern, expected",
    [
        ("docs/a.md", "docs/*.md", True),
        ("docs/rules/a.md", "docs/*.md", False),
        ("docs/rules/a.md", "docs/**", True),
        ("docs/a/b/c.md", "docs/**", True),
        ("docs_other/a.md", "docs/**", False),
        ("foo.test.ts", "**/*.test.ts", True),
        ("a/foo.test.ts", "**/*.test.ts", True),
        ("a/b/c/foo.test.ts", "**/*.test.ts", True),
        ("a/foo.test.tsx", "**/*.test.ts", False),
        ("tests/test_a.py", "**/tests/**", True),
        ("dashboard/server/tests/test_a.py", "**/tests/**", True),
        ("mytests/test_a.py", "**/tests/**", False),
        ("dashboard/web/src/__fixtures__/a.md", "dashboard/web/src/**/__fixtures__/**", True),
        ("dashboard/web/src/checklist/__fixtures__/a.md", "dashboard/web/src/**/__fixtures__/**", True),
        ("dashboard/web/src/checklist/other/a.md", "dashboard/web/src/**/__fixtures__/**", False),
        ("src\\utils\\a.py", "src/**", True),
        ("src/a.py", "src\\?.py", True),
        ("src/ab.py", "src/?.py", False),
        ("anything/at/all.txt", "**", True),
    ],
)
def test_glob_match(path, pattern, expected):
    assert rc.glob_match(path, pattern) is expected


# ── load_config validation ───────────────────────────────────────────────────


def test_load_config_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        rc.load_config(tmp_path)

    _write(tmp_path, rc.CONFIG_REL, "version: [unclosed\n")
    with pytest.raises(ValueError, match="malformed YAML"):
        rc.load_config(tmp_path)

    _write_config(tmp_path, {"version": 2, "roles": [{"name": "a", "audience": "internal", "patterns": ["**"]}]})
    with pytest.raises(ValueError, match="version"):
        rc.load_config(tmp_path)

    _write_config(tmp_path, _minimal_config(overrides={"src/a.py": "no-such-role"}))
    with pytest.raises(ValueError, match="unknown role"):
        rc.load_config(tmp_path)

    _write_config(tmp_path, _minimal_config(rules=[{
        "id": "bad-sev", "severity": "error", "pattern": "foo", "roles": ["code"],
    }]))
    with pytest.raises(ValueError, match="severity"):
        rc.load_config(tmp_path)

    _write_config(tmp_path, _minimal_config(rules=[{
        "id": "bad-rx", "severity": "fail", "pattern": "[unclosed", "roles": ["code"],
    }]))
    with pytest.raises(ValueError, match="invalid regex"):
        rc.load_config(tmp_path)

    _write_config(tmp_path, _minimal_config(rules=[{
        "id": "bad-role", "severity": "fail", "pattern": "foo", "roles": ["ghost"],
    }]))
    with pytest.raises(ValueError, match="unknown role"):
        rc.load_config(tmp_path)


# ── classify_files ───────────────────────────────────────────────────────────


def test_classify_files_order_overrides_and_unclassified():
    cfg = _minimal_config(overrides={"web/src/special.tsx": "code"})
    files = [
        "web/src/App.test.tsx",
        "web/src/App.tsx",
        "web/src/special.tsx",
        "README.md",
        "orphan.txt",
    ]
    roles, unclassified = rc.classify_files(files, cfg)
    assert roles == {
        "web/src/App.test.tsx": "tests",      # first matching role wins over web/src/**
        "web/src/App.tsx": "ui",
        "web/src/special.tsx": "code",        # override wins over roles
        "README.md": "docs",
    }
    assert unclassified == ["orphan.txt"]


# ── strip_comments ───────────────────────────────────────────────────────────


def test_strip_comments_tsx_preserves_lines_strings_and_regex():
    src = (
        'const url = "https://example.com /* Claude */";\n'
        "// Claude single-line comment\n"
        "/* multiline\n"
        " * Claude comment\n"
        " */\n"
        "const plain = (t: string) => t.replace(/\\*\\*|`/g, '');\n"
        "const tpl = `hello ${plain('x')} // keep`;\n"
        "/** Claude JSDoc after regex-with-backtick */\n"
        "export const label = 'User\\'s Claude label';\n"
        "<p>User's item</p> // Claude trailing comment\n"
    )
    lines = dict(rc.strip_comments(src, "Screen.tsx"))
    assert len(lines) == 10
    assert "https://example.com /* Claude */" in lines[1]
    assert "Claude" not in lines[2]
    assert "Claude" not in lines[3]
    assert "Claude" not in lines[4]
    assert "Claude" not in lines[5]
    assert "// keep" in lines[7]
    assert "Claude" not in lines[8]
    assert "Claude" in lines[9]
    assert "Claude" not in lines[10]
    assert "<p>User's item</p>" in lines[10]


def test_strip_comments_python_keeps_strings_and_handles_fallback():
    py_src = (
        'x = "keep # Claude in string"\n'
        "y = 1  # Claude comment\n"
        "# full line Claude\n"
    )
    lines = dict(rc.strip_comments(py_src, "mod.py"))
    assert "Claude" in lines[1]
    assert "Claude" not in lines[2]
    assert "y = 1" in lines[2]
    assert "Claude" not in lines[3]

    # Broken indentation/token still falls back cleanly without raising
    broken = 'msg = "keep # Claude"\n  unterminated = (\n# Claude comment\n'
    fb_lines = dict(rc.strip_comments(broken, "broken.py"))
    assert "Claude" in fb_lines[1]
    assert "Claude" not in fb_lines[3]


def test_strip_comments_yaml_sh_and_markdown():
    yml = 'key: "keep # Claude"\n# Claude comment\nother: 1 # Claude\n'
    yml_lines = dict(rc.strip_comments(yml, "cfg.yaml"))
    assert "Claude" in yml_lines[1]
    assert "Claude" not in yml_lines[2]
    assert "Claude" not in yml_lines[3]

    md = "Line 1\n<!-- Claude\nstill Claude\n-->\nLine 5 Claude\n"
    md_lines = dict(rc.strip_comments(md, "doc.md"))
    assert len(md_lines) == 5
    assert "Claude" not in md_lines[2]
    assert "Claude" not in md_lines[3]
    assert "Line 5 Claude" == md_lines[5]

    other = "// Claude # Claude <!-- Claude -->\n"
    assert rc.strip_comments(other, "notes.txt") == [(1, "// Claude # Claude <!-- Claude -->")]


def test_strip_comments_js_escaped_newline_in_string_and_template():
    src = (
        "const tpl = `line1 \\\n"
        "line2`;\n"
        "// Claude comment after template literal\n"
        'const dq = "part1 \\\n'
        'part2";\n'
        "// Claude comment after double-quoted string\n"
        "const sq = 'part1 \\\n"
        "part2';\n"
        "// Claude comment after single-quoted string\n"
        "export const visible = 'Claude';\n"
    )
    lines = dict(rc.strip_comments(src, "mod.ts"))
    assert len(lines) == 10
    assert "Claude" not in lines[3]
    assert "Claude" not in lines[6]
    assert "Claude" not in lines[9]
    assert "Claude" in lines[10]


def test_strip_comments_and_check_staged_eof_block_comment_no_newline(tmp_path):
    ts_src = "export const ok = 1;\n/* multiline\n * Claude at EOF */"
    ts_lines = rc.strip_comments(ts_src, "eof.ts")
    assert len(ts_lines) == 3
    assert dict(ts_lines)[3] == ""

    md_src = "Hello\n<!-- multiline\nClaude at EOF -->"
    md_lines = rc.strip_comments(md_src, "eof.md")
    assert len(md_lines) == 3
    assert dict(md_lines)[3] == ""

    html_src = "<p>Hi</p>\n<!-- multiline\nClaude at EOF -->"
    html_lines = rc.strip_comments(html_src, "eof.html")
    assert len(html_lines) == 3
    assert dict(html_lines)[3] == ""

    cfg = _minimal_config(
        rules=[
            {
                "id": "no-claude",
                "description": "No Claude outside comments",
                "severity": "fail",
                "pattern": r"\bClaude\b",
                "skip_comments": True,
                "roles": ["ui", "docs"],
            }
        ]
    )
    _write_config(tmp_path, cfg)
    (tmp_path / "web" / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "web" / "src" / "eof.ts").write_bytes(ts_src.encode("utf-8"))
    (tmp_path / "docs" / "eof.md").write_bytes(md_src.encode("utf-8"))
    (tmp_path / "docs" / "eof.html").write_bytes(html_src.encode("utf-8"))

    res = rc.check_staged(
        tmp_path,
        ["web/src/eof.ts", "docs/eof.md", "docs/eof.html"],
        [
            ("web/src/eof.ts", 3, " * Claude at EOF */"),
            ("docs/eof.md", 3, "Claude at EOF -->"),
            ("docs/eof.html", 3, "Claude at EOF -->"),
        ],
    )
    assert res["rule_hits"] == []


def test_scan_rules_crlf_dollar_anchor(tmp_path):
    cfg = _minimal_config(
        rules=[
            {
                "id": "eol-term",
                "description": "Anchored end-of-line match",
                "severity": "fail",
                "pattern": r"Claude$",
                "skip_comments": False,
                "roles": ["docs"],
            },
            {
                "id": "eol-term-comments",
                "description": "Anchored end-of-line match with skip_comments",
                "severity": "fail",
                "pattern": r"Claude$",
                "skip_comments": True,
                "roles": ["ui"],
            },
        ]
    )
    _write_config(tmp_path, cfg)
    (tmp_path / "README.md").write_bytes(b"first line\r\nends with Claude\r\n")
    (tmp_path / "web" / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "web" / "src" / "a.ts").write_bytes(b"// ends with Claude\r\nconst x = Claude\r\n")

    report = rc.audit(tmp_path)
    assert [(h["rule_id"], h["path"], h["line"]) for h in report["hits"]] == [
        ("eol-term", "README.md", 2),
        ("eol-term-comments", "web/src/a.ts", 2),
    ]


# ── scan_rules ───────────────────────────────────────────────────────────────


def test_scan_rules_filters_allowlists_and_binary(tmp_path):
    cfg = _minimal_config(
        rules=[
            {
                "id": "no-legacy",
                "description": "No legacy term",
                "severity": "fail",
                "pattern": r"\blegacy\b",
                "ignore_case": True,
                "skip_comments": True,
                "roles": ["ui"],
                "paths": ["README.md"],
                "exclude_paths": ["web/src/excluded.tsx"],
                "allow_patterns": ["legacy_api_key"],
                "allow_paths": [{"path": "web/src/allowed.tsx", "reason": "explicit exception"}],
            },
            {
                "id": "warn-todo",
                "description": "TODO warning",
                "severity": "warn",
                "pattern": r"\bTODO\b",
                "ignore_case": False,
                "skip_comments": False,
                "roles": ["code"],
            },
        ]
    )
    _write_config(tmp_path, cfg)
    _write(tmp_path, "web/src/App.tsx", (
        "// LEGACY comment skipped\n"
        "const k = legacy_api_key;\n"
        "export const title = 'Legacy screen';\n"
    ))
    _write(tmp_path, "web/src/excluded.tsx", "export const x = 'Legacy';\n")
    _write(tmp_path, "web/src/allowed.tsx", "export const x = 'Legacy';\n")
    _write(tmp_path, "README.md", "No mention here.\n")
    _write(tmp_path, "src/app.py", "x = 'TODO fix'\ny = 'todo lower'\n")
    # Binary file by NUL byte and by suffix should be skipped cleanly
    bin_path = tmp_path / "web/src/blob.dat"
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    bin_path.write_bytes(b"\x00\x01legacy\x02")
    png_path = tmp_path / "web/src/icon.png"
    png_path.write_bytes(b"legacy binary png")

    loaded = rc.load_config(tmp_path)
    files = rc.tracked_files(tmp_path)
    file_roles, _ = rc.classify_files(files, loaded)
    hits = rc.scan_rules(tmp_path, files, file_roles, loaded)

    assert [(h["rule_id"], h["severity"], h["path"], h["line"]) for h in hits] == [
        ("warn-todo", "warn", "src/app.py", 1),
        ("no-legacy", "fail", "web/src/App.tsx", 3),
    ]


# ── chains_for ───────────────────────────────────────────────────────────────


def test_chains_for_asymmetric_and_symmetric():
    cfg = _minimal_config(
        chains=[
            {
                "id": "mirrors",
                "description": "Mirrored docs",
                "when_changed": ["AGENTS.md"],
                "check_also": ["CLAUDE.md"],
                "symmetric": True,
            },
            {
                "id": "cli-docs",
                "description": "CLI docs",
                "when_changed": ["src/cli.py"],
                "check_also": ["docs/cli.md", "docs/manifest.md"],
                "symmetric": False,
            },
        ]
    )

    # Asymmetric forward trigger with partial partner
    res = rc.chains_for(["src/cli.py", "docs/cli.md"], cfg)
    assert len(res) == 1
    assert res[0]["id"] == "cli-docs"
    assert res[0]["matched"] == ["src/cli.py"]
    assert res[0]["missing"] == ["docs/manifest.md"]

    # Asymmetric reverse does NOT trigger
    assert rc.chains_for(["docs/cli.md"], cfg) == []

    # Symmetric reverse triggers
    sym = rc.chains_for(["CLAUDE.md"], cfg)
    assert len(sym) == 1
    assert sym[0]["id"] == "mirrors"
    assert sym[0]["matched"] == ["CLAUDE.md"]
    assert sym[0]["missing"] == ["AGENTS.md"]

    # Symmetric both present -> triggered with empty missing, no duplicate entry
    both = rc.chains_for(["AGENTS.md", "CLAUDE.md"], cfg)
    assert len(both) == 1
    assert both[0]["missing"] == []


# ── CLI and simplex dispatch ─────────────────────────────────────────────────


def test_cli_subcommands_json_and_exit_codes(tmp_path, capsys):
    cfg = _minimal_config(
        rules=[
            {
                "id": "warn-rule",
                "description": "Warn hit",
                "severity": "warn",
                "pattern": r"\bWARNME\b",
                "roles": ["code"],
            },
            {
                "id": "fail-rule",
                "description": "Fail hit",
                "severity": "fail",
                "pattern": r"\bFAILME\b",
                "roles": ["ui"],
            },
        ],
        chains=[
            {
                "id": "code-doc",
                "description": "Code and doc",
                "when_changed": ["src/a.py"],
                "check_also": ["README.md"],
                "symmetric": False,
            }
        ],
    )
    _write_config(tmp_path, cfg)
    _write(tmp_path, "src/a.py", "x = 'WARNME'\n")
    _write(tmp_path, "web/src/ok.tsx", "export const ok = 1;\n")
    _write(tmp_path, "README.md", "hi\n")

    # roles --counts --json
    assert rc.main(["roles", "--counts", "--json", "--root", str(tmp_path)]) == 0
    roles_data = json.loads(capsys.readouterr().out)
    assert roles_data["unclassified_count"] == 0
    assert {r["role"] for r in roles_data["roles"]} == {"code", "ui", "docs"}

    # chains --for --json
    assert rc.main(["chains", "--for", "src/a.py", "--json", "--root", str(tmp_path)]) == 0
    chains_data = json.loads(capsys.readouterr().out)
    assert chains_data["chains"][0]["missing"] == ["README.md"]

    # audit with only warn hits -> exit 0
    assert rc.main(["audit", "--json", "--root", str(tmp_path)]) == 0
    audit_data = json.loads(capsys.readouterr().out)
    assert audit_data["fail_count"] == 0
    assert audit_data["warn_count"] == 1

    # Add fail hit -> audit exits 1
    _write(tmp_path, "web/src/ok.tsx", "export const bad = 'FAILME';\n")
    assert rc.main(["audit", "--json", "--root", str(tmp_path)]) == 1
    fail_data = json.loads(capsys.readouterr().out)
    assert fail_data["fail_count"] == 1

    # Remove fail hit, add unclassified file -> audit exits 1
    _write(tmp_path, "web/src/ok.tsx", "export const ok = 1;\n")
    _write(tmp_path, "stray.txt", "unclassified\n")
    assert rc.main(["audit", "--json", "--root", str(tmp_path)]) == 1
    un_data = json.loads(capsys.readouterr().out)
    assert un_data["unclassified"] == ["stray.txt"]


def test_simplex_cli_dispatch_and_help():
    for sub in ("roles", "chains", "audit"):
        assert cli.COMMANDS[("files", sub)] == ("repo_consistency", [sub])
        assert cli.main(["files", sub, "--help"]) == 0


# ── doctor.check_repo_consistency ────────────────────────────────────────────


def test_doctor_check_repo_consistency_states(tmp_path):
    # Registered in CHECKS right after check_file_sweep, before check_generation_record and check_hermes
    names = [c.__name__ for c in doctor.CHECKS]
    assert doctor.check_repo_consistency in doctor.CHECKS
    assert names[names.index("check_file_sweep") + 1] == "check_repo_consistency"
    assert names.index("check_repo_consistency") < names.index("check_generation_record")
    assert doctor.CHECKS[-1] is doctor.check_hermes

    # 1. Missing config -> OK
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.OK
    assert res["detail"] == "no consistency config"

    # 2. Invalid YAML -> FAIL
    _write(tmp_path, rc.CONFIG_REL, "version: [bad\n")
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.FAIL
    assert "config invalid" in res["detail"]

    # 3. Clean -> OK
    cfg = _minimal_config(
        rules=[
            {"id": "w-rule", "description": "Warn", "severity": "warn", "pattern": r"\bW\b", "roles": ["code"]},
            {"id": "f-rule", "description": "Fail", "severity": "fail", "pattern": r"\bF\b", "roles": ["ui"]},
        ],
        chains=[
            {"id": "c1", "description": "C1", "when_changed": ["src/a.py"], "check_also": ["README.md"], "symmetric": False}
        ],
    )
    _write_config(tmp_path, cfg)
    _write(tmp_path, "src/a.py", "x = 1\n")
    _write(tmp_path, "web/src/ok.tsx", "export const x = 1;\n")
    _write(tmp_path, "README.md", "ok\n")
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.OK
    assert "tracked files classified, 0 violations" in res["detail"]

    # 4. Warn rule hit -> WARN
    _write(tmp_path, "src/a.py", "x = 'W'\n")
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.WARN
    assert "w-rule" in res["detail"]

    # 5. Unclassified file -> WARN
    _write(tmp_path, "src/a.py", "x = 1\n")
    _write(tmp_path, "unmapped.txt", "hi\n")
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.WARN
    assert "unclassified" in res["detail"]
    (tmp_path / "unmapped.txt").unlink()

    # 6. Fail rule hit -> FAIL
    _write(tmp_path, "web/src/ok.tsx", "export const bad = 'F';\n")
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.FAIL
    assert "f-rule" in res["detail"]


# ── git_commit consistency warnings (non-blocking, fail-open) ────────────────


@pytest.fixture
def git_repo(tmp_path, monkeypatch):
    root = tmp_path / "brain"
    root.mkdir()
    _init_git_repo(root)
    monkeypatch.setattr(git_commit, "_PROJECT_ROOT", root)
    monkeypatch.setattr(git_commit, "_file_gate", lambda added: [])
    return root


def _git_log_count(root: Path) -> int:
    res = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=root, capture_output=True, text=True)
    return int(res.stdout.strip()) if res.returncode == 0 else 0


def test_git_commit_stages_config_and_warns_without_blocking(git_repo, capsys):
    assert "docs/repo_consistency.yaml" in git_commit.FRAMEWORK_FILES

    # Quiet when config is absent
    _write(git_repo, "src/a.py", "x = 1\n")
    git_commit.cmd_commit(SimpleNamespace(message="initial without config", paths=None))
    out = capsys.readouterr().out
    assert "WARN chain" not in out
    assert "WARN consistency" not in out
    assert _git_log_count(git_repo) == 1

    # Add config with a chain and a skip_comments rule
    cfg = _minimal_config(
        rules=[
            {
                "id": "no-bad-ui",
                "description": "Keep UI clean",
                "severity": "fail",
                "pattern": r"\bClaude\b",
                "skip_comments": True,
                "roles": ["ui"],
            }
        ],
        chains=[
            {
                "id": "src-to-doc",
                "description": "Update README with src/a.py",
                "when_changed": ["src/a.py"],
                "check_also": ["README.md"],
                "symmetric": False,
            }
        ],
    )
    _write_config(git_repo, cfg)
    _write(git_repo, "README.md", "docs\n")
    git_commit.cmd_commit(SimpleNamespace(message="add config", paths=None))
    out = capsys.readouterr().out
    assert "Committed" in out
    assert _git_log_count(git_repo) == 2
    tracked = subprocess.run(["git", "ls-files"], cwd=git_repo, capture_output=True, text=True).stdout.splitlines()
    assert "docs/repo_consistency.yaml" in tracked

    # Trigger missed chain + consistency hit in added line -> prints WARN lines AND still commits!
    _write(git_repo, "src/a.py", "x = 2\n")
    _write(git_repo, "web/src/view.tsx", "/*\n * Claude in comment\n */\nexport const title = 'Claude';\n")
    git_commit.cmd_commit(
        SimpleNamespace(message="missed partner and bad term", paths=["src/a.py", "web/src/view.tsx"])
    )
    out = capsys.readouterr().out
    assert "WARN chain (src-to-doc): src/a.py changed without partner(s): README.md" in out
    assert "WARN consistency (no-bad-ui, fail): web/src/view.tsx:4 - Keep UI clean" in out
    assert "web/src/view.tsx:2" not in out  # multiline block comment line skipped
    assert "[git_commit] Committed:" in out
    assert _git_log_count(git_repo) == 3

    # Fail-open when YAML is broken -> prints degraded marker AND still commits!
    _write(git_repo, rc.CONFIG_REL, "version: [broken\n")
    git_commit.cmd_commit(SimpleNamespace(message="broken yaml still commits", paths=["docs/repo_consistency.yaml"]))
    out = capsys.readouterr().out
    assert "[consistency-warn degraded:" in out
    assert "[git_commit] Committed:" in out
    assert _git_log_count(git_repo) == 4


# ── Repo-wide invariants on real REPO_ROOT ───────────────────────────────────


def test_repo_all_tracked_files_classified():
    assert rc.audit(REPO_ROOT)["unclassified"] == []


def test_repo_no_fail_consistency_violations():
    assert rc.audit(REPO_ROOT)["fail_count"] == 0


def test_repo_chains_match_real_files():
    assert rc.audit(REPO_ROOT)["broken_chains"] == []


def test_repo_js_tests_classified_as_tests():
    cfg = rc.load_config(REPO_ROOT)
    files = rc.tracked_files(REPO_ROOT)
    file_roles, _ = rc.classify_files(files, cfg)
    assert file_roles["dashboard/extension/test/body.test.js"] == "tests"


def test_repo_no_subconscious_refs_catches_identifiers_typo_and_active_configs(tmp_path):
    cfg = rc.load_config(REPO_ROOT)
    _write(tmp_path, "src/utils/agent_skills/probe.py", "import subconscious_recall\n")
    _write(tmp_path, "scripts/probe.sh", "echo SimplexMind-SubconsciousAudit\n")
    _write(tmp_path, ".claude/settings.json", '{"hook": "subconscious_recall.py"}\n')
    _write(tmp_path, ".agents/hooks.json", '{"note": "old subconcious hook"}\n')
    _write(tmp_path, "docs/guide.md", "Do not use subconscious here.\n")
    _write(tmp_path, ".github/workflows/ci.yml", "# subconscious_audit\n")
    _write(tmp_path, "pyproject.toml", 'name = "subconscious"\n')
    # Excluded / out-of-scope historical and meta paths stay quiet
    _write(tmp_path, "docs/repo_consistency.yaml", "id: no-subconscious-refs\n")
    _write(tmp_path, "database/memory/systems.md", "Subconscious was retired.\n")
    _write(tmp_path, "testing/2026-10-07/old.md", "subconscious_audit\n")
    _write(tmp_path, "tests/test_sample.py", "# subconscious_recall\n")

    files = rc.tracked_files(tmp_path)
    file_roles, _ = rc.classify_files(files, cfg)
    hits = rc.scan_rules(tmp_path, files, file_roles, cfg, rule_id="no-subconscious-refs")
    assert sorted(h["path"] for h in hits) == [
        ".agents/hooks.json",
        ".claude/settings.json",
        ".github/workflows/ci.yml",
        "docs/guide.md",
        "pyproject.toml",
        "scripts/probe.sh",
        "src/utils/agent_skills/probe.py",
    ]


def test_doctor_check_repo_consistency_parses_config_once(tmp_path, monkeypatch):
    _write_config(tmp_path, _minimal_config())
    _write(tmp_path, "src/a.py", "x = 1\n")
    calls = 0
    real_load = rc.load_config

    def counted_load(root):
        nonlocal calls
        calls += 1
        return real_load(root)

    monkeypatch.setattr(rc, "load_config", counted_load)
    res = doctor.check_repo_consistency(tmp_path)
    assert res["level"] == doctor.OK
    assert calls == 1


def test_repo_runtime_prompts_cli_agnostic_flags_banned_phrases_and_is_clean_on_repo(tmp_path):
    cfg = rc.load_config(REPO_ROOT)
    assert rc.audit(REPO_ROOT, rule_id="runtime-prompts-cli-agnostic")["hits"] == []

    _write(
        tmp_path,
        "scripts/bootstrap.sh",
        'echo "Next: restart Claude Code in this folder"\n'
        'echo "To add a project, tell Claude its path"\n'
        '# comment: restart Claude Code and tell Claude\n',
    )
    _write(
        tmp_path,
        "src/simplex_cli/cli.py",
        'print("start a fresh claude")\n'
        'print("the setting: a new claude starts on it")\n'
        '# a new claude comment\n',
    )
    _write(
        tmp_path,
        "src/utils/agent_skills/doctor.py",
        'msg = "put tool on Claude Code\'s PATH"\n',
    )
    _write(
        tmp_path,
        "src/utils/agent_skills/agent_guard.py",
        'msg = "then /clear (or start a fresh claude)."\n',
    )
    _write(
        tmp_path,
        "src/utils/agent_skills/memory/session_digest.py",
        'SHORTENED = "fit Claude Code\'s 10,000-character hook limit"\n',
    )
    _write(
        tmp_path,
        "src/utils/agent_skills/memory/protocol_gate.py",
        'msg = "branch-drift — restart Claude Code"\n',
    )
    # Out-of-scope Claude-specific translator stays untouched by this rule
    _write(
        tmp_path,
        "src/utils/agent_skills/project_relay/claude_code.py",
        'CUT_NOTE = "cut to fit Claude Code\'s 10,000-character hook limit"\n',
    )

    files = rc.tracked_files(tmp_path)
    file_roles, _ = rc.classify_files(files, cfg)
    hits = rc.scan_rules(tmp_path, files, file_roles, cfg, rule_id="runtime-prompts-cli-agnostic")
    assert sorted((h["path"], h["line"], h["severity"]) for h in hits) == [
        ("scripts/bootstrap.sh", 1, "fail"),
        ("scripts/bootstrap.sh", 2, "fail"),
        ("src/simplex_cli/cli.py", 1, "fail"),
        ("src/simplex_cli/cli.py", 2, "fail"),
        ("src/utils/agent_skills/agent_guard.py", 1, "fail"),
        ("src/utils/agent_skills/doctor.py", 1, "fail"),
        ("src/utils/agent_skills/memory/protocol_gate.py", 1, "fail"),
        ("src/utils/agent_skills/memory/session_digest.py", 1, "fail"),
    ]


def test_repo_no_hardcoded_claude_cli_flags_bare_which_and_is_clean_on_repo(tmp_path):
    cfg = rc.load_config(REPO_ROOT)
    assert rc.audit(REPO_ROOT, rule_id="no-hardcoded-claude-cli")["hits"] == []

    _write(tmp_path, "src/utils/agent_skills/memory/distiller.py", "path = shutil.which('claude')\n")
    _write(tmp_path, "src/utils/agent_skills/headless_llm.py", "path = shutil.which('claude')\n")
    files = rc.tracked_files(tmp_path)
    file_roles, _ = rc.classify_files(files, cfg)
    hits = rc.scan_rules(tmp_path, files, file_roles, cfg, rule_id="no-hardcoded-claude-cli")
    assert [(h["path"], h["line"], h["severity"]) for h in hits] == [
        ("src/utils/agent_skills/memory/distiller.py", 1, "fail"),
    ]


def test_repo_docs_cli_agnostic_prompts_catches_widened_roles_and_patterns(tmp_path):
    cfg = rc.load_config(REPO_ROOT)
    assert rc.audit(REPO_ROOT, rule_id="docs-cli-agnostic-prompts")["hits"] == []

    # Hits across original and newly covered roles/paths and patterns (SIMP-D2-290)
    _write(tmp_path, "README.md", "tools stay Claude-only.\n")
    _write(tmp_path, "PRIVACY.md", "Reads files Claude Code writes under ~/.claude.\n")
    _write(tmp_path, "docs/project-layer-spec.md", "Today that is only Claude Code.\n")
    _write(tmp_path, "docs/rules/320-memory-upkeep.md", "Then restart Claude Code.\n")
    _write(tmp_path, ".claude/agents/verifier.md", "No `claude -p`, no paid API.\n")
    _write(tmp_path, "src/utils/agent_skills/manifest.md", "Runs headless (`claude -p --agent`).\n")
    _write(tmp_path, "database/memory/systems.md", "Uses headless `claude -p` per message.\n")
    _write(tmp_path, "src/utils/agent_skills/agent_bench.py", '"""The child `claude -p` runs here."""\n')
    _write(tmp_path, "src/utils/agent_skills/memory/distiller.py", '"""Calls `claude -p --output-format json`."""\n')
    _write(tmp_path, "src/utils/agent_skills/memory/recall_eval.py", '"""One headless `claude -p` call."""\n')
    _write(tmp_path, "src/utils/agent_skills/agent_office/agent_watch.py", '"""Claude Code writes per-agent files."""\n')

    # Allowed / excluded lines must stay clean
    _write(tmp_path, "database/memory/MEMORY.md", "Old entry mentioning headless `claude -p`.\n")
    _write(tmp_path, "src/utils/agent_skills/headless_llm.py", '"""Decouples from hardcoded `claude -p`."""\n')
    _write(tmp_path, "AGENTS.md", "A headless CLI run (`claude -p`, `agy -p`, or `hermes chat --oneshot`).\n")
    _write(tmp_path, ".claude/skills/checklist-pass/verifier-brief.md", "- Claude Code: `claude -p --model opus`.\n")

    files = rc.tracked_files(tmp_path)
    file_roles, _ = rc.classify_files(files, cfg)
    hits = rc.scan_rules(tmp_path, files, file_roles, cfg, rule_id="docs-cli-agnostic-prompts")
    assert sorted((h["path"], h["line"], h["severity"]) for h in hits) == [
        (".claude/agents/verifier.md", 1, "fail"),
        ("PRIVACY.md", 1, "fail"),
        ("README.md", 1, "fail"),
        ("database/memory/systems.md", 1, "fail"),
        ("docs/project-layer-spec.md", 1, "fail"),
        ("docs/rules/320-memory-upkeep.md", 1, "fail"),
        ("src/utils/agent_skills/agent_bench.py", 1, "fail"),
        ("src/utils/agent_skills/agent_office/agent_watch.py", 1, "fail"),
        ("src/utils/agent_skills/manifest.md", 1, "fail"),
        ("src/utils/agent_skills/memory/distiller.py", 1, "fail"),
        ("src/utils/agent_skills/memory/recall_eval.py", 1, "fail"),
    ]
