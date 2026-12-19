"""file_sweep.py (SIMP-D2-233 piece 1): the unused-file scanner, the sweep
queue and the archive mover. Every test builds its own small git repo and
archive folder under tmp; only the last test reads this checkout."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest

import file_sweep as fs
from simplex_cli import cli

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = "src/utils/agent_skills"
DAY = 86400
# The fixture's own tracked files that nothing in it names: every graph test expects them.
FIXTURE_UNREACHED = {fs.KEEP_REL, ".gitignore"}

KEEP = {"version": 1,
        "folders": [{"path": "tests/", "reason": "run by pytest"}],
        "runtime": ["venv/", "database/", "**/__pycache__/"],
        "keep": []}

BASE = {
    "pyproject.toml": ('[project.scripts]\nsimplex = "simplex_cli.cli:main"\n\n'
                       '[tool.ruff]\nextend-exclude = ["venv"]\n'),
    "src/simplex_cli/__init__.py": "",
    "src/simplex_cli/cli.py": 'COMMANDS = {\n    ("a",): ("tool_a", []),\n}\n',
    f"{SKILLS}/tool_a.py": "import json\n",
    ".claude/settings.json": json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command":
                                         'P=py; "$P" "${CLAUDE_PROJECT_DIR}/src/utils/agent_skills/hook_a.py"'}]}]}}),
    f"{SKILLS}/hook_a.py": "",
    "scripts/bootstrap.sh": 'REPO="$(pwd)"\nbash "$REPO/scripts/setup_cron.sh"\n',
    "scripts/setup_cron.sh": "echo cron\n",
    ".github/workflows/ci.yml": "steps:\n  - run: python src/utils/agent_skills/ci_tool.py\n",
    f"{SKILLS}/ci_tool.py": "",
    "CLAUDE.md": "# rules\n",
    "AGENTS.md": "# rules\n",
    "README.md": "# readme\n",
    ".gitignore": "database/*\n!database/file_keep.json\nvenv/\n__pycache__/\n",
}


def _git(root, *args, check=True):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", check=check)


def _write(root, rel, text=""):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_repo(tmp_path, files=None, keep=None, name="repo", archive=True):
    """A committed git repo with BASE plus `files` (None drops a BASE file)
    and database/file_keep.json; its archive folder is tmp_path/archive."""
    root = tmp_path / name
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "core.autocrlf", "false")
    merged = dict(BASE, **(files or {}))
    for rel, text in merged.items():
        if text is not None:
            _write(root, rel, text)
    _write(root, fs.KEEP_REL, json.dumps(keep or KEEP, indent=2))
    if archive:
        _write(root, fs.CONFIG_REL, json.dumps({"archive_dir": str(tmp_path / "archive")}))
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")
    return root


def _cands(root, rule=None):
    return {c.path: c for c in fs.scan(root) if rule is None or c.rule == rule}


def _not_in_work_tree(path):
    res = subprocess.run(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
                         capture_output=True, text=True)
    return res.returncode != 0


@pytest.fixture
def archive_ok(tmp_path):
    if not _not_in_work_tree(tmp_path):
        pytest.skip("tmp is inside a git work tree on this machine")


# ------------------------------------------------------------------ the graph

def test_each_root_kind_reaches_its_targets(tmp_path):
    root = make_repo(tmp_path, {
        ".claude/agents/helper.md": "# agent\n",
        ".claude/skills/s/run.sh": "echo\n",
        f"{SKILLS}/orphan.py": "",
    })
    graph_cands = {p: c.rule for p, c in _cands(root).items() if c.rule in ("unreached", "doc-only", "test-only")}
    # the hook script, the COMMANDS module, cli.py (pyproject), setup_cron.sh (bootstrap),
    # ci_tool.py (workflow) and the doc roots are all reached; only the orphan is not
    assert graph_cands == {f"{SKILLS}/orphan.py": "unreached", **{p: "unreached" for p in FIXTURE_UNREACHED}}


def test_agy_hooks_root_reaches_antigravity_hooks(tmp_path):
    root = make_repo(tmp_path, {
        ".agents/hooks.json": json.dumps({
            "simplex-mind": {
                "SessionStart": [{
                    "type": "command",
                    "command": (
                        "..\\venv\\Scripts\\python.exe ..\\src\\utils\\agent_skills\\antigravity_hooks.py "
                        "SessionStart || ../venv/bin/python ../src/utils/agent_skills/antigravity_hooks.py SessionStart"
                    ),
                    "timeout": 30,
                }],
            }
        }),
        f"{SKILLS}/antigravity_hooks.py": "",
    })
    unreached = set(_cands(root, "unreached"))
    assert ".agents/hooks.json" not in unreached
    assert f"{SKILLS}/antigravity_hooks.py" not in unreached


def test_import_forms_resolve(tmp_path):
    root = make_repo(tmp_path, {
        f"{SKILLS}/tool_a.py": (
            "from . import rel_a\n"
            "from pkg import sub_b\n"
            "import bare_c\n"
            "try:\n    from . import fallback_d\nexcept ImportError:\n    import fallback_d\n"
            "from tickets import t_e\n"
            "import conv_f\n"
            "from memory.deep import g\n"
            "import t_bare\n"),
        f"{SKILLS}/tickets/t_bare.py": "",
        f"{SKILLS}/rel_a.py": "",
        f"{SKILLS}/pkg/__init__.py": "",
        f"{SKILLS}/pkg/sub_b.py": "",
        f"{SKILLS}/memory/__init__.py": "",
        f"{SKILLS}/memory/bare_c.py": "from .. import up_h\n",
        f"{SKILLS}/up_h.py": "",
        f"{SKILLS}/fallback_d.py": "",
        f"{SKILLS}/tickets/t_e.py": "",
        f"{SKILLS}/conversation/conv_f.py": "",
        f"{SKILLS}/memory/deep.py": "",
        f"{SKILLS}/memory/never.py": "",
    })
    unreached = set(_cands(root, "unreached"))
    assert unreached == {f"{SKILLS}/memory/never.py"} | FIXTURE_UNREACHED


def test_path_strings_reach_scripts_and_folder_strings_reach_only_data(tmp_path):
    root = make_repo(tmp_path, {
        f"{SKILLS}/tool_a.py": ('from pathlib import Path\nROOT = Path(__file__)\n'
                                'X = ROOT / "scripts" / "joined.sh"\n'
                                'Y = "bash scripts/literal.sh --flag"\n'
                                'Z = "data/"\n'),
        "scripts/joined.sh": "",
        "scripts/literal.sh": "",
        "scripts/never.sh": "",
        "data/table.json": '{"run": "scripts/from_data.sh"}',
        "scripts/from_data.sh": "",
        "data/helper.py": "",
        "data/notes.md": "# notes\n",
    })
    unreached = set(_cands(root, "unreached"))
    assert "scripts/joined.sh" not in unreached
    assert "scripts/literal.sh" not in unreached
    assert "data/table.json" not in unreached          # a folder string reaches its data
    assert {"scripts/never.sh", "data/helper.py", "data/notes.md"} <= unreached   # never its code or docs
    assert "scripts/from_data.sh" in unreached         # and data reached that way is not read for edges


def test_a_bare_folder_word_is_not_a_reference(tmp_path):
    root = make_repo(tmp_path, {
        f"{SKILLS}/tool_a.py": ('from pathlib import Path\nQ = "scope LIKE \'docs:%\'"\n'
                                'A = Path("assets") / "img"\n'),
        "docs/page.html": "<p>x</p>",
        "assets/img/logo.svg": "<svg/>",
        "assets/other.json": "{}",
    })
    unreached = set(_cands(root, "unreached"))
    assert "docs/page.html" in unreached                # the bare word `docs` names nothing
    assert "assets/img/logo.svg" not in unreached       # a join of two literals does
    assert "assets/other.json" in unreached


def test_comments_in_shell_powershell_and_yaml_are_not_edges(tmp_path):
    root = make_repo(tmp_path, {
        "scripts/bootstrap.sh": ('# later: scripts/in_comment.sh\n'
                                 'bash scripts/setup_cron.sh  # then scripts/trailing.sh\n'
                                 'echo "a # b scripts/quoted.sh"\n'),
        "scripts/in_comment.sh": "", "scripts/trailing.sh": "", "scripts/quoted.sh": "",
        ".github/workflows/ci.yml": ("# scripts/yml_comment.sh\nsteps:\n"
                                     "  - run: powershell -File scripts/win.ps1  # scripts/yml_trailing.sh\n"),
        "scripts/yml_comment.sh": "", "scripts/yml_trailing.sh": "",
        "scripts/win.ps1": "# scripts/ps_line.sh\n<# scripts/ps_block.sh\n #>\n& scripts/ps_real.sh\n",
        "scripts/ps_line.sh": "", "scripts/ps_block.sh": "", "scripts/ps_real.sh": "",
    })
    unreached = set(_cands(root, "unreached"))
    for name in ("in_comment", "trailing", "yml_comment", "yml_trailing", "ps_line", "ps_block"):
        assert f"scripts/{name}.sh" in unreached, name
    for name in ("setup_cron", "quoted", "ps_real"):
        assert f"scripts/{name}.sh" not in unreached, name
    assert "scripts/win.ps1" not in unreached


def test_test_only_doc_only_and_unreached_are_told_apart(tmp_path):
    root = make_repo(tmp_path, {
        "tests/test_x.py": "from t_only import f\n",
        f"{SKILLS}/t_only.py": "",
        "README.md": "Run `src/utils/agent_skills/d_only.py` by hand.\n",
        f"{SKILLS}/d_only.py": "import d_helper\n",
        f"{SKILLS}/d_helper.py": "",
        f"{SKILLS}/manifest.md": "| Tool | File | Description |\n|---|---|---|\n| M | `m_only.py` | listed |\n",
        "CLAUDE.md": "See `src/utils/agent_skills/manifest.md`.\n",
        f"{SKILLS}/m_only.py": "",
        f"{SKILLS}/nobody.py": "",
    })
    rules = {p: c.rule for p, c in _cands(root).items()}
    assert rules[f"{SKILLS}/t_only.py"] == "test-only"
    assert rules[f"{SKILLS}/d_only.py"] == "doc-only"
    assert rules[f"{SKILLS}/d_helper.py"] == "doc-only"       # reached only through a doc-only script
    assert rules[f"{SKILLS}/m_only.py"] == "doc-only"         # a manifest mention counts as a doc mention
    assert rules[f"{SKILLS}/nobody.py"] == "unreached"
    assert "tests/test_x.py" not in rules                     # the tests/ folder is reached whole


def test_a_kept_folder_file_named_by_a_root_is_not_expanded(tmp_path):
    root = make_repo(tmp_path, {
        ".github/workflows/ci.yml": "steps:\n  - run: pytest tests/test_x.py\n",
        "tests/test_x.py": "import t_only\n",
        f"{SKILLS}/t_only.py": "",
    })
    assert _cands(root)[f"{SKILLS}/t_only.py"].rule == "test-only"


def test_registries_are_not_edges_and_missing_entries_fire(tmp_path):
    root = make_repo(tmp_path, {
        "src/simplex_cli/cli.py": 'COMMANDS = {\n    ("a",): ("tool_a", []),\n    ("g",): ("git_commit", []),\n}\n',
        f"{SKILLS}/git_commit.py": ('FRAMEWORK_DIRS = ["src/", "legacy_dir/"]\n'
                                    'FRAMEWORK_FILES = [\n    "CLAUDE.md",\n    "listed_only.md",\n    "gone.txt",\n]\n'
                                    'GENERATED_PATTERNS = [".mcp.json"]\n'),
        "listed_only.md": "# listed\n",
        "legacy_dir/a.json": "{}",
        f"{SKILLS}/manifest.md": "| T | `from_manifest.py` | [x](../../../linked_only.md) |\n",
        "linked_only.md": "# linked\n",
        f"{SKILLS}/from_manifest.py": "",
        "CLAUDE.md": "Rules: `docs/rules/620-file-layout.md`, `src/utils/agent_skills/manifest.md`.\n",
        "docs/rules/620-file-layout.md": ("# 620\n\n```\nrepo/\n├── tree_only.md      ← a file\n"
                                          "├── no_such_dir/      ← gone\n└── docs/\n    └── deep.md\n```\n"),
        "tree_only.md": "# tree\n",
        "docs/deep.md": "# deep\n",
        "pyproject.toml": ('[project.scripts]\nsimplex = "simplex_cli.cli:main"\n\n'
                           '[tool.ruff]\nextend-exclude = [\n    "venv",\n    "excluded_dir",\n]\n'),
        "excluded_dir/data.json": "{}",
    })
    cands = _cands(root)
    for path in ("listed_only.md", "linked_only.md", "tree_only.md", "docs/deep.md",
                 "legacy_dir/a.json", "excluded_dir/data.json"):
        assert cands[path].rule == "unreached", path
    assert cands[f"{SKILLS}/from_manifest.py"].rule == "doc-only"
    missing = {p: c for p, c in cands.items() if c.rule == "registry-names-missing"}
    assert set(missing) == {"gone.txt", "no_such_dir"}
    assert missing["gone.txt"].why.startswith(f"named in {SKILLS}/git_commit.py:5")
    assert "venv" not in missing                      # a runtime path is not reported


def test_repo_consistency_yaml_reached_without_emitting_edges(tmp_path):
    """SIMP-D1-325: docs/repo_consistency.yaml is reached from repo_consistency.py,
    but its contents are a no-edges registry so files listed inside it are not
    marked reached and missing/glob patterns inside it do not fire registry-names-missing."""
    root = make_repo(tmp_path, {
        "src/simplex_cli/cli.py": (
            'COMMANDS = {\n'
            '    ("a",): ("tool_a", []),\n'
            '    ("files", "audit"): ("repo_consistency", ["audit"]),\n'
            '}\n'
        ),
        f"{SKILLS}/repo_consistency.py": 'CONFIG_REL = "docs/repo_consistency.yaml"\n',
        "docs/repo_consistency.yaml": (
            "version: 1\n"
            "roles:\n"
            "  - name: orphan\n"
            "    audience: internal\n"
            "    patterns:\n"
            '      - "orphan_named_in_yaml.py"\n'
            '      - "nonexistent_pattern_target.md"\n'
            "chains:\n"
            "  - id: sample\n"
            '    when_changed: ["orphan_named_in_yaml.py"]\n'
            '    check_also: ["orphan_partner.md"]\n'
        ),
        "orphan_named_in_yaml.py": "x = 1\n",
        "orphan_partner.md": "# orphan\n",
    })
    cands = _cands(root)
    assert "docs/repo_consistency.yaml" not in cands
    assert f"{SKILLS}/repo_consistency.py" not in cands
    assert cands["orphan_named_in_yaml.py"].rule == "unreached"
    assert cands["orphan_partner.md"].rule == "unreached"
    assert "nonexistent_pattern_target.md" not in cands


LONG = [f"This is a long rule line number {i}, well past thirty characters." for i in range(8)]


def test_copy_of_rules_fires_at_five_lines_not_four_and_the_pair_is_exempt(tmp_path):
    rule = "# 100\n\n" + "\n".join(f"- {line}" for line in LONG) + "\n"
    root = make_repo(tmp_path, {
        "docs/rules/100-x.md": rule,
        "CLAUDE.md": "See `docs/rules/100-x.md`, `copy5.md`, `copy4.md`.\n\n" + "\n".join(LONG) + "\n",
        "AGENTS.md": "\n".join(LONG) + "\n",
        # bullets, pipes, spacing and short lines do not hide a copy
        "copy5.md": "# five\nshort\n" + "\n".join(f"|  {line}  |" for line in LONG[2:7]) + "\nok\n",
        "copy4.md": "# four\n" + "\n".join(LONG[2:6]) + "\n",
        "testing/old.md": "\n".join(LONG) + "\n",
    })
    copies = _cands(root, "copy-of-rules")
    assert set(copies) == {"copy5.md"}
    assert re.fullmatch(r"5 consecutive lines copy (AGENTS\.md|CLAUDE\.md|docs/rules/100-x\.md) "
                        r"from its line \d+ \(here line 3\)", copies["copy5.md"].why)


def _age(path, days):
    t = time.time() - days * DAY
    os.utime(path, (t, t))


def test_untracked_old_and_ignored_leftover_one_per_top_folder(tmp_path):
    root = make_repo(tmp_path, {".gitignore": BASE[".gitignore"] + "leftover/\n*.log\n"})
    for rel in ("old/a.txt", "old/sub/b.txt", "leftover/x/y.txt", "venv/lib/z.py",
                f"{SKILLS}/__pycache__/m.pyc", "young.txt", "stray.log"):
        _write(root, rel, "x")
    (root / "old_empty").mkdir()
    for rel in ("old/a.txt", "old/sub/b.txt", "old/sub", "old", "old_empty", "venv/lib/z.py"):
        _age(root / rel, 30)
    untracked = _cands(root, "untracked-old")
    assert set(untracked) == {"old", "old_empty"}
    assert untracked["old"].tracked is False and "folder" in untracked["old"].why
    ignored = _cands(root, "ignored-leftover")
    assert set(ignored) == {"leftover", "stray.log"}     # one per top folder; venv and __pycache__ are runtime


def test_keep_hides_a_path_until_review_by_then_keep_expired(tmp_path, monkeypatch):
    keep = dict(KEEP, keep=[{"path": f"{SKILLS}/kept.py", "reason": "needed for X", "review_by": "2030-01-01"}])
    root = make_repo(tmp_path, {f"{SKILLS}/kept.py": ""}, keep=keep)
    assert f"{SKILLS}/kept.py" not in _cands(root)
    monkeypatch.setattr(fs, "_today", lambda: "2030-01-02")
    cands = _cands(root)
    assert cands[f"{SKILLS}/kept.py"].rule == "keep-expired"
    assert "needed for X" in cands[f"{SKILLS}/kept.py"].why and "unreached" in cands[f"{SKILLS}/kept.py"].why


# ------------------------------------------------------------------ state

def _state(root):
    return json.loads((root / fs.STATE_REL).read_text(encoding="utf-8"))


def test_keep_goes_to_the_keep_file_for_tracked_and_to_the_state_for_untracked(tmp_path, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/orphan.py": ""})
    _write(root, "private_scratch.txt", "x")
    _age(root / "private_scratch.txt", 30)
    assert fs.run(root)["ok"]
    ids = {c["path"]: c["id"] for c in _state(root)["pending"]}
    assert fs.resolve([ids["private_scratch.txt"], ids[f"{SKILLS}/orphan.py"]], "keep",
                      reason="still reading it", until="2099-01-01", repo_root=root) == 0
    keep_text = (root / fs.KEEP_REL).read_text(encoding="utf-8")
    assert "private_scratch" not in keep_text                       # never a committed file
    assert [e["path"] for e in json.loads(keep_text)["keep"]] == [f"{SKILLS}/orphan.py"]
    assert _state(root)["local_keep"] == [{"path": "private_scratch.txt", "reason": "still reading it",
                                           "review_by": "2099-01-01"}]
    assert "private_scratch.txt" not in _cands(root) and f"{SKILLS}/orphan.py" not in _cands(root)


def test_a_local_keep_never_covers_a_tracked_path(tmp_path):
    """Ruling (piece 2): the scan, the commit gate and the repo-wide test judge a
    tracked file by the committed keep file only; a machine-local keep covers
    untracked paths, so a commit passes or fails the same on every machine."""
    root = make_repo(tmp_path, {f"{SKILLS}/orphan.py": ""})
    _write(root, "private_scratch.txt", "x")
    _age(root / "private_scratch.txt", 30)
    _write(root, f"{SKILLS}/staged.py", "")
    _git(root, "add", f"{SKILLS}/staged.py")                       # staged: tracked from now on
    local = [{"path": p, "reason": "mine", "review_by": "2099-01-01"}
             for p in (f"{SKILLS}/orphan.py", f"{SKILLS}/staged.py", "private_scratch.txt")]
    _write(root, fs.STATE_REL, json.dumps(dict(fs._empty_state(), local_keep=local)))
    cands = _cands(root)
    assert cands[f"{SKILLS}/orphan.py"].rule == "unreached" and cands[f"{SKILLS}/staged.py"].rule == "unreached"
    assert "private_scratch.txt" not in cands
    got = fs.unreached_among(root, [f"{SKILLS}/staged.py"])
    assert [(c.path, c.rule) for c in got] == [(f"{SKILLS}/staged.py", "unreached")]
    # an expired local keep on a tracked path does not replace its rule either
    _write(root, fs.STATE_REL, json.dumps(dict(fs._empty_state(), local_keep=[
        {"path": f"{SKILLS}/orphan.py", "reason": "mine", "review_by": "2000-01-01"}])))
    assert (f"{SKILLS}/orphan.py", "unreached") in {(c.path, c.rule) for c in fs.scan(root)}


def test_ids_are_never_reused_and_rejected_pairs_are_not_requeued(tmp_path):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/o2.py": ""})
    fs.run(root)
    first = {c["path"]: c["id"] for c in _state(root)["pending"]}
    assert sorted(first.values()) == ["F1", "F2", "F3", "F4"]       # o1, o2 and FIXTURE_UNREACHED
    assert fs.resolve(["all"], "reject", repo_root=root) == 0
    _write(root, f"{SKILLS}/o3.py", "")
    _git(root, "add", "-A")
    fs.run(root)
    pending = _state(root)["pending"]
    assert [(c["path"], c["id"]) for c in pending] == [(f"{SKILLS}/o3.py", "F5")]


def test_run_drops_pending_entries_that_no_longer_apply(tmp_path):
    root = make_repo(tmp_path, {f"{SKILLS}/later.py": ""})
    fs.run(root)
    assert f"{SKILLS}/later.py" in {c["path"] for c in _state(root)["pending"]}
    _write(root, f"{SKILLS}/tool_a.py", "import later\n")
    res = fs.run(root)
    assert res["dropped"] == 1
    assert f"{SKILLS}/later.py" not in {c["path"] for c in _state(root)["pending"]}


def test_the_queue_is_capped_at_twenty(tmp_path):
    root = make_repo(tmp_path, {f"{SKILLS}/o{i:02d}.py": "" for i in range(25)})
    res = fs.run(root)
    assert res["pending"] == fs.MAX_PENDING == 20
    fs.run(root)
    assert len(_state(root)["pending"]) == 20
    assert fs.pending_count(root / fs.STATE_REL) == 20
    assert fs.pending_count(root / "database" / "absent.json") == 0


def test_an_unknown_id_applies_nothing(tmp_path, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": ""})
    fs.run(root)
    before = (root / fs.STATE_REL).read_text(encoding="utf-8")
    assert fs.resolve(["F1", "F99"], "reject", repo_root=root) == 1
    out = capsys.readouterr().out
    assert "not in pending queue: F99" in out and "Nothing applied" in out
    assert (root / fs.STATE_REL).read_text(encoding="utf-8") == before
    assert fs.resolve(["F1"], "keep", reason="x", until="2001-01-01", repo_root=root) == 1   # a past date
    assert (root / fs.STATE_REL).read_text(encoding="utf-8") == before


def test_run_records_last_run_error_instead_of_raising(tmp_path, monkeypatch):
    root = make_repo(tmp_path)

    def boom(_root):
        raise RuntimeError("scan broke")
    monkeypatch.setattr(fs, "scan", boom)
    res = fs.run(root)
    assert res["ok"] is False
    state = _state(root)
    assert state["last_run_error"]["error"] == "RuntimeError: scan broke"
    assert state["last_run"] is None


def test_run_records_the_summary(tmp_path):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": ""})
    res = fs.run(root)
    state = _state(root)
    assert state["last_run"] and state["last_run_error"] is None
    assert state["last_run_summary"] == res["summary"] and "queued" in res["summary"]


def test_resolve_refreshes_last_run_summary_pending_count(tmp_path, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/o2.py": ""})
    res = fs.run(root)
    initial = res["pending"]
    assert initial >= 2
    assert _state(root)["last_run_summary"].endswith(f", {initial} pending")
    target_ids = [c["id"] for c in _state(root)["pending"] if c["path"].endswith(("o1.py", "o2.py"))]
    assert len(target_ids) == 2
    capsys.readouterr()
    assert fs.resolve([target_ids[0]], "reject", repo_root=root) == 0
    assert len(_state(root)["pending"]) == initial - 1
    assert _state(root)["last_run_summary"].endswith(f", {initial - 1} pending")
    assert fs.resolve([target_ids[1]], "reject", repo_root=root) == 0
    state = _state(root)
    assert len(state["pending"]) == initial - 2
    assert state["last_run_summary"].endswith(f", {initial - 2} pending")


def test_review_json_carries_the_recommendation(tmp_path, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/git_commit.py": 'FRAMEWORK_FILES = ["gone.txt"]\n'})
    fs.run(root)
    capsys.readouterr()
    assert fs.review(as_json=True, repo_root=root) == 0
    items = {i["path"]: i for i in json.loads(capsys.readouterr().out)["pending"]}
    assert items[f"{SKILLS}/o1.py"]["recommendation"] == "archive"
    assert items["gone.txt"]["recommendation"] == "drop the entry"
    assert fs.review(repo_root=root) == 0
    assert "recommendation" in capsys.readouterr().out


# ------------------------------------------------------------------ archive mover

def test_archive_is_refused_inside_the_repo(tmp_path, archive_ok, capsys):
    root = make_repo(tmp_path, {"old.md": "# old\n"}, archive=False)
    _write(root, fs.CONFIG_REL, json.dumps({"archive_dir": "inside_archive"}))
    res = fs.archive_paths(root, ["old.md"], "test")
    assert not res[0]["ok"] and "inside the repo" in res[0]["error"]
    assert (root / "old.md").exists() and not (root / "inside_archive").exists()


def test_archive_is_refused_inside_another_git_work_tree(tmp_path, archive_ok):
    root = make_repo(tmp_path, {"old.md": "# old\n"}, archive=False)
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q")
    _write(root, fs.CONFIG_REL, json.dumps({"archive_dir": str(other / "not" / "yet")}))
    res = fs.archive_paths(root, ["old.md"], "test")
    assert not res[0]["ok"] and "git repository" in res[0]["error"]
    assert (root / "old.md").exists() and not (other / "not").exists()


def test_the_default_archive_folder_sits_beside_the_repo(tmp_path):
    root = make_repo(tmp_path, archive=False)
    assert fs.archive_dir(root) == root.resolve().parent / "simplex_archive"


def test_archive_moves_a_tracked_file_and_stages_its_removal(tmp_path, archive_ok, monkeypatch, capsys):
    monkeypatch.setattr(fs, "_today", lambda: "2026-11-30")
    root = make_repo(tmp_path, {"docs/old.md": "# old\nbody\n", "CLAUDE.md": "see `docs/old.md`\n"})
    res = fs.archive_paths(root, ["docs/old.md"], "nothing reads it", rule="unreached")[0]
    archive = tmp_path / "archive"
    assert res["ok"] and res["tracked"] and res["files"] == 1
    copy = archive / "2026-11-30" / "docs" / "old.md"
    assert copy.read_text(encoding="utf-8") == "# old\nbody\n"
    assert not (root / "docs" / "old.md").exists()
    assert _git(root, "diff", "--cached", "--name-status").stdout.split() == ["D", "docs/old.md"]
    assert (archive / "README.md").read_text(encoding="utf-8") == fs.ARCHIVE_README
    assert not (archive / ".git").exists()
    index = (archive / "INDEX.md").read_text(encoding="utf-8").splitlines()
    head = _git(root, "rev-parse", "--short", "HEAD").stdout.strip()
    assert index[0] == "| date | path | files | rule | reason | from commit |"
    assert index[2] == f"| 2026-11-30 | docs/old.md | 1 | unreached | nothing reads it | {head} |"
    assert res["still_named_in"] == ["CLAUDE.md:1"]
    assert "still named in CLAUDE.md:1" in capsys.readouterr().out


def test_archive_moves_an_untracked_folder_whole(tmp_path, archive_ok, monkeypatch):
    monkeypatch.setattr(fs, "_today", lambda: "2026-11-30")
    root = make_repo(tmp_path)
    _write(root, "scratch/a.txt", "a")
    _write(root, "scratch/deep/b.bin", "b")
    res = fs.archive_paths(root, ["scratch"], "leftover")[0]
    assert res["ok"] and not res["tracked"] and res["files"] == 2
    assert not (root / "scratch").exists()
    dest = tmp_path / "archive" / "2026-11-30" / "scratch"
    assert (dest / "a.txt").read_text(encoding="utf-8") == "a"
    assert (dest / "deep" / "b.bin").read_text(encoding="utf-8") == "b"
    assert _git(root, "diff", "--cached", "--name-only").stdout == ""


def test_an_untracked_folder_with_read_only_files_is_moved_whole(tmp_path, archive_ok):
    root = make_repo(tmp_path)
    locked = _write(root, "clone/.git/objects/ab/cdef", "packed")      # git marks its objects read-only
    _write(root, "clone/readme.txt", "x")
    os.chmod(locked, 0o444)
    res = fs.archive_paths(root, ["clone"], "leftover clone")[0]
    assert res["ok"] and res["files"] == 2, res
    assert not (root / "clone").exists()


def test_the_index_line_is_written_before_removal_and_a_failed_removal_says_so(tmp_path, archive_ok, monkeypatch):
    monkeypatch.setattr(fs, "_today", lambda: "2026-11-30")
    root = make_repo(tmp_path)
    _write(root, "stuck/a.txt", "a")

    def locked(_path):
        index = (tmp_path / "archive" / "INDEX.md").read_text(encoding="utf-8")
        assert "| 2026-11-30 | stuck | 1 |" in index        # already written when removal starts
        raise PermissionError("file in use")
    monkeypatch.setattr(fs, "_rmtree", locked)
    res = fs.archive_paths(root, ["stuck"], "leftover")[0]
    assert not res["ok"] and "file in use" in res["error"]
    assert (root / "stuck" / "a.txt").exists()
    lines = (tmp_path / "archive" / "INDEX.md").read_text(encoding="utf-8").splitlines()[2:]
    assert len(lines) == 2
    assert lines[0].startswith("| 2026-11-30 | stuck | 1 | manual | leftover |")
    assert "original still in the repo" in lines[1] and "file in use" in lines[1]


def test_a_name_collision_gets_a_suffix(tmp_path, archive_ok, monkeypatch):
    monkeypatch.setattr(fs, "_today", lambda: "2026-11-30")
    root = make_repo(tmp_path)
    for text in ("one", "two"):
        _write(root, "note.md", text)
        assert fs.archive_paths(root, ["note.md"], "dup")[0]["ok"]
    day = tmp_path / "archive" / "2026-11-30"
    assert (day / "note.md").read_text(encoding="utf-8") == "one"
    assert (day / "note.1.md").read_text(encoding="utf-8") == "two"
    assert "note.md (stored as note.1.md)" in (tmp_path / "archive" / "INDEX.md").read_text(encoding="utf-8")


def test_a_hash_mismatch_removes_nothing(tmp_path, archive_ok, monkeypatch):
    root = make_repo(tmp_path, {"keep/a.md": "# a\n", "keep/b.md": "# b\n"})
    real_copy2 = fs.shutil.copy2

    def bad_copy(src, dst, *a, **kw):
        out = real_copy2(src, dst, *a, **kw)
        with open(out, "a", encoding="utf-8") as f:
            f.write("corrupt")
        return out
    monkeypatch.setattr(fs.shutil, "copy2", bad_copy)
    res = fs.archive_paths(root, ["keep"], "test")[0]
    assert not res["ok"] and "sha256 mismatch" in res["error"]
    assert (root / "keep" / "a.md").exists() and (root / "keep" / "b.md").exists()
    assert _git(root, "status", "--porcelain").stdout == ""
    assert not (tmp_path / "archive" / "INDEX.md").exists()


def test_archive_refuses_the_repo_itself_and_paths_outside(tmp_path, archive_ok):
    root = make_repo(tmp_path)
    (tmp_path / "outside.txt").write_text("x", encoding="utf-8")
    for bad in (".", ".git", str(tmp_path / "outside.txt"), "no_such_file"):
        res = fs.archive_paths(root, [bad], "test")
        assert not res[0]["ok"], bad
    assert (root / ".git").is_dir() and (tmp_path / "outside.txt").exists()


def test_archive_text_writes_a_file_and_an_index_line(tmp_path, archive_ok, monkeypatch):
    monkeypatch.setattr(fs, "_today", lambda: "2026-11-30")
    root = make_repo(tmp_path)
    res = fs.archive_text("setup-blocks/block-1.md", "paste-in text\n", "cut from SETUP.md", repo_root=root)
    assert res["ok"]
    assert (tmp_path / "archive" / "2026-11-30" / "setup-blocks" / "block-1.md").read_text(encoding="utf-8") \
        == "paste-in text\n"
    assert "| 2026-11-30 | setup-blocks/block-1.md | 1 | text | cut from SETUP.md |" in \
        (tmp_path / "archive" / "INDEX.md").read_text(encoding="utf-8")
    assert _git(root, "status", "--porcelain").stdout == ""


def test_resolve_archive_moves_the_candidate_and_refuses_a_registry_entry(tmp_path, archive_ok, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/git_commit.py": 'FRAMEWORK_FILES = ["gone.txt"]\n'})
    fs.run(root)
    ids = {c["path"]: c["id"] for c in _state(root)["pending"]}
    assert fs.resolve([ids["gone.txt"]], "archive", repo_root=root) == 1
    assert "drop the registry entry" in capsys.readouterr().out
    assert fs.resolve([ids[f"{SKILLS}/o1.py"]], "archive", repo_root=root) == 0
    assert not (root / SKILLS / "o1.py").exists()
    applied = _state(root)["applied"]
    assert applied[0]["action"] == "archive" and applied[0]["path"] == f"{SKILLS}/o1.py"


def test_a_bracketed_name_archives_only_itself(tmp_path, archive_ok):
    """Case A: `git rm notes/x[1].txt` as a glob would also stage notes/x1.txt."""
    root = make_repo(tmp_path, {"notes/x[1].txt": "bracket", "notes/x1.txt": "sibling"})
    res = fs.archive_paths(root, ["notes/x[1].txt"], "test")[0]
    assert res["ok"] and res["tracked"]
    assert _git(root, "diff", "--cached", "--name-only").stdout.splitlines() == ["notes/x[1].txt"]
    assert (root / "notes" / "x1.txt").read_text(encoding="utf-8") == "sibling"


def test_a_bracketed_untracked_name_never_reaches_the_keep_file(tmp_path):
    """Case B: `git ls-files scratch[1].txt` as a glob matches tracked scratch1.txt."""
    root = make_repo(tmp_path, {"scratch1.txt": "tracked"})
    _write(root, "scratch[1].txt", "untracked")
    _age(root / "scratch[1].txt", 30)
    fs.run(root)
    cid = next(c["id"] for c in _state(root)["pending"] if c["path"] == "scratch[1].txt")
    assert fs.resolve([cid], "keep", reason="mine", until="2099-01-01", repo_root=root) == 0
    assert "scratch[" not in (root / fs.KEEP_REL).read_text(encoding="utf-8")
    assert [e["path"] for e in _state(root)["local_keep"]] == ["scratch[1].txt"]


def _queue_with_every_recommendation(tmp_path, monkeypatch):
    """A queue holding unreached (archive), copy-of-rules (fix the copy) and
    keep-expired (re-decide) rows; returns (root, {path: id})."""
    keep = dict(KEEP, keep=[{"path": f"{SKILLS}/kept.py", "reason": "r", "review_by": "2030-01-01"}])
    root = make_repo(tmp_path, {
        "docs/rules/100-x.md": "\n".join(LONG) + "\n",
        "CLAUDE.md": "See `docs/rules/100-x.md` and `copy.md`.\n",
        "copy.md": "\n".join(LONG[:5]) + "\n",
        f"{SKILLS}/orphan.py": "",
        f"{SKILLS}/kept.py": "",
    }, keep=keep)
    monkeypatch.setattr(fs, "_today", lambda: "2031-01-01")
    fs.run(root)
    return root, {c["path"]: c["id"] for c in _state(root)["pending"]}


def test_resolve_all_archive_takes_only_rows_recommended_archive(tmp_path, archive_ok, monkeypatch, capsys):
    root, ids = _queue_with_every_recommendation(tmp_path, monkeypatch)
    assert fs.resolve(["all"], "archive", repo_root=root) == 0
    assert not (root / SKILLS / "orphan.py").exists()
    assert (root / "copy.md").exists() and (root / SKILLS / "kept.py").exists()
    assert {c["path"] for c in _state(root)["pending"]} == {"copy.md", f"{SKILLS}/kept.py"}
    capsys.readouterr()
    assert fs.resolve([ids["copy.md"]], "archive", repo_root=root) == 1
    assert "fix the copy, it drops off at the next sweep, or --reject" in capsys.readouterr().out
    assert (root / "copy.md").exists()
    assert fs.resolve([ids[f"{SKILLS}/kept.py"]], "archive", repo_root=root) == 0     # by its own id
    assert not (root / SKILLS / "kept.py").exists()
    assert fs.review(repo_root=root) == 0
    assert "all = every row recommended archive" in capsys.readouterr().out


def test_reject_on_keep_expired_is_refused(tmp_path, monkeypatch, capsys):
    root, ids = _queue_with_every_recommendation(tmp_path, monkeypatch)
    before = (root / fs.STATE_REL).read_text(encoding="utf-8")
    capsys.readouterr()
    assert fs.resolve([ids[f"{SKILLS}/kept.py"]], "reject", repo_root=root) == 1
    out = capsys.readouterr().out
    assert "--keep with a new --until, or --archive" in out and "Nothing applied" in out
    assert "a rule still fires (fires now: unreached)" in out
    assert (root / fs.STATE_REL).read_text(encoding="utf-8") == before


def test_reject_on_keep_expired_with_no_rule_firing_drops_the_keep(tmp_path, monkeypatch, capsys):
    """Final review minor 4 (ruling): a keep-expired row for a path no rule flags
    any more is settled by --reject, which drops the keep entry (committed or
    local) and records it; the next sweep has nothing for that path."""
    keep = dict(KEEP, keep=[{"path": "docs/used.md", "reason": "r", "review_by": "2030-01-01"},
                            {"path": "LICENSE", "reason": "r", "review_by": "2099-01-01"}])
    root = make_repo(tmp_path, {"docs/used.md": "# used\n", "LICENSE": "x\n",
                                "README.md": "See [the guide](docs/used.md).\n"}, keep=keep)
    _write(root, "young_scratch.txt", "x")                      # untracked, under 14 days: no rule fires
    state = fs._empty_state()
    state["local_keep"] = [{"path": "young_scratch.txt", "reason": "r", "review_by": "2030-01-01"}]
    fs.save_state(root / fs.STATE_REL, state)
    monkeypatch.setattr(fs, "_today", lambda: "2031-01-01")
    assert fs.run(root)["ok"]
    rows = {c["path"]: c for c in _state(root)["pending"] if c["rule"] == "keep-expired"}
    assert set(rows) == {"docs/used.md", "young_scratch.txt"}
    assert all(c["why"].endswith(fs.NO_RULE_FIRES) for c in rows.values())
    capsys.readouterr()
    assert fs.resolve([rows["docs/used.md"]["id"], rows["young_scratch.txt"]["id"]], "reject", repo_root=root) == 0
    out = capsys.readouterr().out
    assert f"REJECT {rows['docs/used.md']['id']} docs/used.md keep-expired: no rule fires now, keep entry dropped" in out
    assert [e["path"] for e in json.loads((root / fs.KEEP_REL).read_text(encoding="utf-8"))["keep"]] == ["LICENSE"]
    state = _state(root)
    assert state["local_keep"] == [] and state["rejected"] == []
    assert {(c["path"], c["action"], c["keep_dropped"]) for c in state["applied"]} == {
        ("docs/used.md", "reject", True), ("young_scratch.txt", "reject", True)}
    assert fs.run(root)["ok"]
    assert not [c for c in _state(root)["pending"] if c["path"] in rows]


def test_archiving_a_path_settles_every_row_for_it(tmp_path, archive_ok):
    root = make_repo(tmp_path, {"docs/rules/100-x.md": "\n".join(LONG) + "\n",
                                "CLAUDE.md": "See `docs/rules/100-x.md`.\n",
                                "old.md": "\n".join(LONG[:5]) + "\n"})
    fs.run(root)
    rows = [c for c in _state(root)["pending"] if c["path"] == "old.md"]
    assert {c["rule"] for c in rows} == {"unreached", "copy-of-rules"}
    unreached = next(c["id"] for c in rows if c["rule"] == "unreached")
    assert fs.resolve([unreached], "archive", repo_root=root) == 0
    state = _state(root)
    assert not [c for c in state["pending"] if c["path"] == "old.md"]
    assert sorted((c["rule"], c["action"]) for c in state["applied"] if c["path"] == "old.md") == \
        [("copy-of-rules", "archive"), ("unreached", "archive")]


def test_resolve_saves_each_applied_id_before_the_next(tmp_path, monkeypatch):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/o2.py": ""})
    fs.run(root)
    ids = {c["path"]: c["id"] for c in _state(root)["pending"]}
    calls = []

    def flaky(repo_root, paths, reason, rule="manual"):
        calls.append(paths[0])
        if len(calls) == 2:
            raise OSError("archive folder went read-only")
        return [{"ok": True, "archived_to": "x", "path": paths[0]}]
    monkeypatch.setattr(fs, "archive_paths", flaky)
    monkeypatch.setattr(fs, "check_archive_dir", lambda *a: None)
    with pytest.raises(OSError):
        fs.resolve([ids[f"{SKILLS}/o1.py"], ids[f"{SKILLS}/o2.py"]], "archive", repo_root=root)
    state = _state(root)
    assert [c["path"] for c in state["applied"]] == [f"{SKILLS}/o1.py"]
    assert f"{SKILLS}/o1.py" not in {c["path"] for c in state["pending"]}


def _under_dir(path, folder):
    return path == folder or path.startswith(folder + "/")


def _left_lines(out):
    return [ln for ln in out.splitlines() if ln.startswith("left pending:")]


def test_all_names_the_rows_it_leaves_pending(tmp_path, archive_ok, monkeypatch, capsys):
    """Minor F5 (piece 1 recheck): `all --archive` and `all --reject` skip rows
    they do not select; one `left pending:` line per rule says which."""
    root, ids = _queue_with_every_recommendation(tmp_path, monkeypatch)
    copy_id, kept_id = ids["copy.md"], ids[f"{SKILLS}/kept.py"]
    capsys.readouterr()
    assert fs.resolve(["all"], "archive", repo_root=root) == 0
    assert _left_lines(capsys.readouterr().out) == [f"left pending: {copy_id} (copy-of-rules; settle by id)",
                                                    f"left pending: {kept_id} (keep-expired; settle by id)"]
    assert fs.resolve(["all"], "reject", repo_root=root) == 0
    assert _left_lines(capsys.readouterr().out) == [f"left pending: {kept_id} (keep-expired; settle by id)"]
    assert {c["id"] for c in _state(root)["pending"]} == {kept_id}
    # an id named outright leaves nothing unsaid
    assert fs.resolve([kept_id], "keep", reason="still used", until="2099-01-01", repo_root=root) == 0
    assert _left_lines(capsys.readouterr().out) == []


def test_archiving_a_folder_settles_everything_inside_it(tmp_path, archive_ok, capsys):
    """Ruling (piece 3, round 2, reversing minor F4): archiving a folder is the
    user's decision for everything inside it. Every pending row inside it,
    keep-expired included, is applied as archive, and every keep entry for a
    path inside it, committed or local, is dropped; a keep elsewhere stays."""
    keep = dict(KEEP, keep=[{"path": "scratchdir/b.txt", "reason": "r", "review_by": "2099-01-01"},
                            {"path": "LICENSE", "reason": "r", "review_by": "2099-01-01"}])
    root = make_repo(tmp_path, keep=keep)
    for rel in ("scratchdir/a.txt", "scratchdir/b.txt"):
        _write(root, rel, "x")
        _age(root / rel, 30)
    _age(root / "scratchdir", 30)
    state = fs._empty_state()
    state["local_keep"] = [{"path": "scratchdir/a.txt", "reason": "r", "review_by": "2020-01-01"},
                           {"path": "other.txt", "reason": "r", "review_by": "2099-01-01"}]
    fs.save_state(root / fs.STATE_REL, state)
    assert fs.run(root)["ok"]
    rows = {c["path"]: c for c in _state(root)["pending"]}
    assert rows["scratchdir"]["rule"] == "untracked-old" and rows["scratchdir/a.txt"]["rule"] == "keep-expired"
    capsys.readouterr()
    assert fs.resolve([rows["scratchdir"]["id"]], "archive", repo_root=root) == 0
    out = capsys.readouterr().out
    assert not (root / "scratchdir").exists()
    state = _state(root)
    assert not [c for c in state["pending"] if _under_dir(c["path"], "scratchdir")]
    assert sorted((c["path"], c["rule"], c["action"]) for c in state["applied"]) == [
        ("scratchdir", "untracked-old", "archive"), ("scratchdir/a.txt", "keep-expired", "archive")]
    assert [e["path"] for e in state["local_keep"]] == ["other.txt"]
    assert [e["path"] for e in json.loads((root / fs.KEEP_REL).read_text(encoding="utf-8"))["keep"]] == ["LICENSE"]
    assert _left_lines(out) == []
    assert fs.run(root)["ok"]                                   # nothing comes back
    assert not [c for c in _state(root)["pending"] if _under_dir(c["path"], "scratchdir")]


def test_a_pending_row_on_a_path_that_is_gone_drops_at_the_next_sweep(tmp_path, monkeypatch):
    """Ruling (piece 3, round 2): a pending row whose path no longer exists is
    dropped by the next sweep and not queued again; a registry entry naming a
    missing path (registry-names-missing) is the exception. Round 3: the keep
    entry left behind comes back once, as registry-names-missing."""
    keep = dict(KEEP, keep=[{"path": "notes/kept.txt", "reason": "r", "review_by": "2030-01-01"}])
    root = make_repo(tmp_path, {"notes/kept.txt": "x",
                                f"{SKILLS}/git_commit.py": 'FRAMEWORK_FILES = ["gone_registry.txt"]\n'},
                     keep=keep)
    monkeypatch.setattr(fs, "_today", lambda: "2031-01-01")
    assert fs.run(root)["ok"]
    rows = {c["path"]: c["rule"] for c in _state(root)["pending"]}
    assert rows["notes/kept.txt"] == "keep-expired" and rows["gone_registry.txt"] == "registry-names-missing"
    (root / "notes" / "kept.txt").unlink()                      # gone by hand; its keep entry stays
    res = fs.run(root)
    rows = {c["path"]: c for c in _state(root)["pending"]}
    assert res["dropped"] == 1                                  # the keep-expired row
    assert rows["notes/kept.txt"]["rule"] == "registry-names-missing"
    assert rows["notes/kept.txt"]["why"] == "kept in database/file_keep.json; no such path"
    assert rows["gone_registry.txt"]["rule"] == "registry-names-missing"
    assert fs.run(root)["queued"] == []                         # nothing comes back twice


def test_a_keep_entry_whose_path_is_gone_is_registry_names_missing(tmp_path, capsys):
    """Round 3: a keep entry, committed or local, live or expired, whose path no
    longer exists is reported by scan as registry-names-missing (drop the entry);
    a keep on a path that exists is not."""
    keep = dict(KEEP, keep=[{"path": "docs/gone.md", "reason": "r", "review_by": "2099-01-01"},
                            {"path": "old/expired.py", "reason": "r", "review_by": "2020-01-01"},
                            {"path": "README.md", "reason": "r", "review_by": "2099-01-01"}])
    root = make_repo(tmp_path, keep=keep)
    state = fs._empty_state()
    state["local_keep"] = [{"path": "scratch_gone.txt", "reason": "r", "review_by": "2099-01-01"}]
    fs.save_state(root / fs.STATE_REL, state)
    cands = [c for c in fs.scan(root) if c.path in ("docs/gone.md", "old/expired.py", "README.md", "scratch_gone.txt")]
    assert [(c.path, c.rule, c.why) for c in cands] == [
        ("docs/gone.md", "registry-names-missing", "kept in database/file_keep.json; no such path"),
        ("old/expired.py", "registry-names-missing", "kept in database/file_keep.json; no such path"),
        ("scratch_gone.txt", "registry-names-missing", "kept in database/file_sweep_state.json; no such path")]
    assert fs.run(root)["ok"]
    capsys.readouterr()
    assert fs.review(as_json=True, repo_root=root) == 0
    recs = {c["path"]: c["recommendation"] for c in json.loads(capsys.readouterr().out)["pending"]}
    assert recs["docs/gone.md"] == recs["scratch_gone.txt"] == "drop the entry"


def test_a_path_word_in_markdown_emphasis_keeps_its_edge(tmp_path):
    """Minor F3 (piece 1 recheck): `**scripts/x.sh**` is a reference, not a glob;
    a lone or unbalanced `*` still makes a glob pattern."""
    assert fs._unemphasise("**scripts/x.sh**") == "scripts/x.sh"
    assert fs._unemphasise("*scripts/x.sh*") == "scripts/x.sh"
    for glob in ("docs/**", "**/x.json", "*.md", "**scripts/**", "***x.sh***", "**a*b.sh**", "**x.sh*"):
        assert fs._unemphasise(glob) == glob, glob
    root = make_repo(tmp_path, {
        f"{SKILLS}/tool_a.py": ('HELP = "run **scripts/bold.sh** or *scripts/ital.sh*"\n'
                                'GLOBS = ("docs/**", "**/t.json", "*scripts/one.sh")\n'),
        "scripts/bold.sh": "", "scripts/ital.sh": "", "scripts/one.sh": "",
        "docs/page.html": "<p>x</p>", "data/t.json": "{}",
    })
    unreached = set(_cands(root, "unreached"))
    assert "scripts/bold.sh" not in unreached and "scripts/ital.sh" not in unreached
    for path in ("docs/page.html", "data/t.json", "scripts/one.sh"):
        assert path in unreached, path


def test_docstrings_comments_and_globs_are_not_edges(tmp_path):
    root = make_repo(tmp_path, {
        f"{SKILLS}/tool_a.py": ('"""Module: see scripts/mod_doc.sh for it"""\n'
                                'class K:\n    """Class: scripts/cls_doc.sh"""\n'
                                'def f():\n    """Function: scripts/fn_doc.sh"""\n'
                                '    return "bash scripts/real.sh"\n'
                                'GLOBS = ("docs/**", "data/*.json", "scripts/?.sh")\n'),
        "scripts/mod_doc.sh": "", "scripts/cls_doc.sh": "", "scripts/fn_doc.sh": "", "scripts/real.sh": "",
        "scripts/a.sh": "",
        "docs/page.html": "<p>x</p>",
        "data/t.json": "{}",
        "pyproject.toml": BASE["pyproject.toml"] + "# scripts/toml_comment.sh\n",
        "scripts/toml_comment.sh": "",
    })
    unreached = set(_cands(root, "unreached"))
    for path in ("scripts/mod_doc.sh", "scripts/cls_doc.sh", "scripts/fn_doc.sh", "scripts/a.sh",
                 "docs/page.html", "data/t.json", "scripts/toml_comment.sh"):
        assert path in unreached, path
    assert "scripts/real.sh" not in unreached


def test_a_doc_link_reaches_a_non_doc_file_but_a_backtick_does_not(tmp_path):
    root = make_repo(tmp_path, {
        "README.md": "![logo](docs/img/logo.png) and [the diagram](docs/d.html); also `docs/other.html`.\n",
        "docs/img/logo.png": "png",
        "docs/d.html": "<p>d</p>",
        "docs/other.html": "<p>o</p>",
    })
    rules = {p: c.rule for p, c in _cands(root).items()}
    assert "docs/img/logo.png" not in rules and "docs/d.html" not in rules
    assert rules["docs/other.html"] == "doc-only"


def test_unreached_among_returns_an_expired_keep_only_for_a_path_asked_about(tmp_path, monkeypatch):
    keep = dict(KEEP, keep=[{"path": f"{SKILLS}/kept.py", "reason": "r", "review_by": "2030-01-01"}])
    root = make_repo(tmp_path, {f"{SKILLS}/kept.py": ""}, keep=keep)
    monkeypatch.setattr(fs, "_today", lambda: "2031-01-01")
    assert fs.unreached_among(root, [f"{SKILLS}/tool_a.py"]) == []
    got = fs.unreached_among(root, [f"{SKILLS}/kept.py"])
    assert [(c.path, c.rule) for c in got] == [(f"{SKILLS}/kept.py", "keep-expired")]


# ------------------------------------------------------------------ commit gate + CLI

def test_unreached_among_answers_only_for_the_given_paths(tmp_path):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": "", f"{SKILLS}/o2.py": ""})
    _write(root, f"{SKILLS}/new_unused.py", "")                     # not yet tracked
    got = fs.unreached_among(root, [f"{SKILLS}/o1.py", f"{SKILLS}/new_unused.py", f"{SKILLS}/tool_a.py"])
    assert [(c.path, c.rule) for c in got] == [(f"{SKILLS}/new_unused.py", "unreached"),
                                                (f"{SKILLS}/o1.py", "unreached")]
    assert fs.unreached_among(root, [f"{SKILLS}/tool_a.py"]) == []


def test_cli_files_commands_dispatch_to_file_sweep(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path, {f"{SKILLS}/o1.py": ""})
    monkeypatch.setattr(fs, "REPO_ROOT", root)
    for words in ("scan", "sweep", "review", "resolve", "archive"):
        assert cli.COMMANDS[("files", words)] == ("file_sweep", [words])
    assert cli.main(["files", "scan", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {"path": f"{SKILLS}/o1.py", "rule": "unreached", "tracked": True,
            "why": "no root, import or path string reaches it"} in data["candidates"]
    assert cli.main(["files", "sweep"]) == 0
    assert "QUEUE F" in capsys.readouterr().out
    assert cli.main(["files", "resolve", "F1", "--reject"]) == 0


# ------------------------------------------------------------------ this checkout

def _blocking(cands):
    """What fails the repo-wide check: a tracked file nothing uses (unreached,
    doc-only, test-only). copy-of-rules, keep-expired and registry-names-missing
    are the weekly sweep's matters, never a CI or commit failure."""
    return [c for c in cands if c.tracked and c.rule in fs.BLOCKING_RULES]


def test_an_expired_keep_never_fails_the_repo_wide_check(tmp_path, monkeypatch):
    keep = dict(KEEP, keep=[{"path": p, "reason": "r", "review_by": "2030-01-01"}
                            for p in (fs.KEEP_REL, ".gitignore")])
    root = make_repo(tmp_path, keep=keep)
    monkeypatch.setattr(fs, "_today", lambda: "2031-01-01")
    cands = fs.scan(root)
    assert {c.rule for c in cands} == {"keep-expired"} and all(c.tracked for c in cands)
    assert _blocking(cands) == []


def test_only_unused_files_fail_the_repo_wide_check(tmp_path):
    """Final review important 1 (ruling): copy-of-rules, registry-names-missing
    and keep-expired are the weekly sweep's matters; only unreached, doc-only
    and test-only fail CI and the commit gate."""
    keep = dict(KEEP, keep=[{"path": "gone.txt", "reason": "r", "review_by": "2099-01-01"}])
    root = make_repo(tmp_path, {
        "docs/rules/100-x.md": "\n".join(LONG) + "\n",
        "CLAUDE.md": "See `docs/rules/100-x.md` and `copy.md`.\n",
        "copy.md": "\n".join(LONG[:5]) + "\n",
    }, keep=keep)
    cands = fs.scan(root)
    rules = {(c.path, c.rule) for c in cands}
    assert ("copy.md", "copy-of-rules") in rules and ("gone.txt", "registry-names-missing") in rules
    assert next(c for c in cands if c.path == "copy.md").tracked                # a tracked candidate, still no failure
    assert {(c.path, c.rule) for c in _blocking(cands)} == {(p, "unreached") for p in FIXTURE_UNREACHED}
    assert fs.BLOCKING_RULES == ("unreached", "doc-only", "test-only")


JUNK = ("simplex_mind.egg-info", "pkg/sub.egg-info", ".DS_Store", "docs/.DS_Store", "Thumbs.db", "a/Thumbs.db",
        "x.swp", "src/a.swo", "notes.md~", "src/a~", "a.pyc", "src/b.pyo", "c.pyd")


def test_regenerated_junk_is_a_runtime_path_and_git_ignored():
    """Final review important 2 (ruling): editor, OS and build leftovers the
    machine makes again are runtime paths in the committed keep file, at any
    depth, as .gitignore ignores them; real files are not."""
    runtime = fs.load_keep(REPO_ROOT)["runtime"]
    for path in JUNK:
        assert fs.matches_any(REPO_ROOT, path, runtime), path
        folder = "/" if path.endswith(".egg-info") else ""        # `*.egg-info/` matches folders only
        assert subprocess.run(["git", "-C", str(REPO_ROOT), "check-ignore", "--no-index", "-q",
                               path + folder]).returncode == 0, path
    for path in ("c.py", "src/x.pyx", "notes.md", "docs/DS_Store.md"):
        assert not fs.matches_any(REPO_ROOT, path, runtime), path


def test_regenerated_junk_is_never_queued(tmp_path):
    runtime = fs.load_keep(REPO_ROOT)["runtime"]
    gitignore = "*.swp\n*.swo\n*~\n*.py[cod]\n*.egg-info/\n.DS_Store\nThumbs.db\n"
    # each junk file sits beside a tracked one, as on a real checkout (a folder of junk only is a leftover folder)
    tracked = {f"{d}/x.txt": "x\n" for d in ("docs", "a", "pkg")}
    root = make_repo(tmp_path, {".gitignore": BASE[".gitignore"] + gitignore, **tracked}, keep=dict(KEEP, runtime=runtime))
    for path in JUNK:
        _write(root, path + ("/PKG-INFO" if path.endswith(".egg-info") else ""), "x")
        _age(root / path, 30)
    _write(root, "stray.bak", "x")                               # ignored below, no runtime rule: still flagged
    (root / ".gitignore").write_text(BASE[".gitignore"] + gitignore + "*.bak\n", encoding="utf-8")
    assert set(_cands(root, "ignored-leftover")) == {"stray.bak"}


def test_every_tracked_file_is_reached_or_kept():
    assert _blocking(fs.scan(REPO_ROOT)) == []
