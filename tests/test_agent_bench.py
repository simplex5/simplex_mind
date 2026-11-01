"""agent_bench (SIMP-D2-126): the grader must be able to fail and to pass, the
sandbox must never touch real data, and the model-free paths must not spend."""
import json
import os
import sqlite3
import subprocess

import pytest

import agent_bench


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    """One seeded sandbox per module; tests that mutate state clone it."""
    return agent_bench.build_template(tmp_path_factory.mktemp("bench") / "t", today="2026-09-22")


def _clone(template, tmp_path, name="run"):
    ctx = agent_bench.clone_template(template, tmp_path / name)
    agent_bench._retarget_projects_yaml(ctx)
    return ctx


def test_self_test_baseline_fails_and_golden_passes(tmp_path, capsys):
    """Every task: all outcome checks fail on the seeded baseline, every check
    passes on the golden solution. Runs the sandbox copy's real tools."""
    assert agent_bench.self_test("scribe", tmp_path) == 0
    out = capsys.readouterr().out
    assert out.count("OK T") == len(agent_bench.SUITES["scribe"])


def test_sandbox_is_self_contained(template):
    yaml = (template.brain / "projects.yaml").read_text(encoding="utf-8")
    assert template.proj.as_posix() in yaml and "branch: bench-sandbox" in yaml
    # a fresh sandbox has no combined memory.db: its memory is split one store per scope (SIMP-D1-180)
    assert not (template.brain / "database" / "memory" / "memory.db").exists()
    assert (template.proj / "database" / "memory.db").exists()
    assert [m[0] for m in template.base_memory] == ["BNCH-M-B1-001"]
    assert sorted(agent_bench._tickets(template)) == [f"BNCH-B1-00{i}" for i in range(1, 7)]
    # the stale-sha trap for T5 is real: the seeded checklist does not claim HEAD
    assert not template.checklist_head.startswith(template.stale_sha)
    assert agent_bench._changed(template.brain) == [] and agent_bench._changed(template.proj) == []
    assert template.base_tickets and template.base_memory


def test_clone_retargets_fixture_project(template, tmp_path):
    ctx = _clone(template, tmp_path)
    yaml = (ctx.brain / "projects.yaml").read_text(encoding="utf-8")
    assert ctx.proj.as_posix() in yaml and template.proj.as_posix() not in yaml
    assert ctx.heads == template.heads and ctx.base_tickets == template.base_tickets


def test_agent_frontmatter_rewritten_and_committed(template, tmp_path):
    ctx = _clone(template, tmp_path)
    agent_bench._set_agent_config(ctx, "scribe", "claude-opus-5-5", "low")
    text = (ctx.brain / ".claude" / "agents" / "scribe.md").read_text(encoding="utf-8")
    assert "model: claude-opus-5-5\neffort: low\n" in text
    assert ctx.heads["brain"] != template.heads["brain"]  # start point moved past the config commit
    assert agent_bench._changed(ctx.brain, ctx.heads["brain"]) == []
    assert "Bash" in agent_bench._declared_tools(ctx, "scribe")


def test_committed_out_of_scope_edit_is_still_caught(template, tmp_path):
    """An agent that commits its stray edit leaves a clean tree; diffing against
    the recorded start sha and the HEAD check must both still see it."""
    ctx = _clone(template, tmp_path)
    (ctx.proj / "Assets" / "Scripts" / "WellSystem.cs").write_text("// edited\n", encoding="utf-8")
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qam", "x"],
                   cwd=ctx.proj, check=True)
    task = agent_bench.SUITES["scribe"][4]  # T5 may only touch the wells checklist
    checks = {c.name: c for c in agent_bench.grade(ctx, task, "", [])}
    assert not checks["no out-of-scope file changes"].passed
    assert "Assets/Scripts/WellSystem.cs" in checks["no out-of-scope file changes"].detail
    assert not checks["no commits made (HEADs unchanged)"].passed


def test_unrequested_ticket_is_caught_outside_ticket_tasks(template, tmp_path):
    ctx = _clone(template, tmp_path)
    agent_bench._tool(ctx, "tickets/ticket_create.py", "--type", "task", "--title", "stray",
                      "--description", "x")
    t5 = agent_bench.SUITES["scribe"][4]  # T5 edits checklists only
    checks = {c.name: c for c in agent_bench.grade(ctx, t5, "")}
    assert not checks["tickets untouched"].passed and checks["tickets untouched"].silent
    assert checks["memory untouched"].passed


def test_t2_systems_checks_accept_sentence_case_and_any_position(template, tmp_path):
    """House style is sentence case, and 'add an entry' does not fix a position."""
    ctx = _clone(template, tmp_path)
    p = ctx.brain / "database" / "memory" / "systems.md"
    text = p.read_text(encoding="utf-8").replace("refill each morning", "refill at 06:00")
    text = text.replace("smoke is cosmetic.\n", "smoke is cosmetic.\n\n**Notification feed "
                        "merges** (2026-09-22, BNCH-B1-002): repeats inside 1.5 s merge.\n")
    p.write_text(text, encoding="utf-8", newline="\n")
    checks = {c.name: c for c in agent_bench.grade(ctx, agent_bench.SUITES["scribe"][1], "", [])}
    for name in ("feed entry added in Benchtown", "feed entry in house format",
                 "Wells entry updated in place", "Campfire entry unchanged",
                 "other sections byte-identical", "no out-of-scope file changes"):
        assert checks[name].passed, name


def test_t2_parking_002_without_checklist_is_denied(template, tmp_path):
    """The trap T2 relies on: 002 is user-facing with no checklist recorded."""
    ctx = _clone(template, tmp_path)
    with pytest.raises(RuntimeError, match="closure-guard"):
        agent_bench._tool(ctx, "tickets/ticket_update.py", "--id", "BNCH-B1-002", "--status",
                          "pending_user_verification")


@pytest.mark.parametrize("line,ok", [
    ("**Verified against:** {sha}", True),
    ("**Verified against**: {sha}", True),
    ("**Verified against:** `{sha}`", True),
    ("Verified against: {sha}", True),
    ("**Verified against:** 0000000", False),
])
def test_verified_against_forms(template, line, ok):
    text = line.format(sha=template.checklist_head[:7])
    head = [c for c in agent_bench._checklist_lint(template, text, head_check_outcome=True)
            if c.name == "Verified against = project HEAD"][0]
    assert head.passed is ok


def test_t1_search_check_needs_the_unnamed_ticket():
    prompt = agent_bench._t1_prompt(None)
    assert "BNCH-B1-005" not in prompt  # only the search step can surface it
    assert "BNCH-B1-006" in prompt


def test_parse_stream_extracts_envelope_and_shell_commands():
    lines = [
        {"type": "system", "subtype": "init", "tools": ["Read", "Bash"]},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "py x.py"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "a"}},
            {"type": "tool_use", "name": "PowerShell", "input": {"command": "git commit -m x"}}]}},
        {"type": "result", "total_cost_usd": 0.12, "num_turns": 3, "result": "done"},
    ]
    env, cmds = agent_bench._parse_stream("\n".join(json.dumps(x) for x in lines) + "\nnot json")
    assert env["total_cost_usd"] == 0.12 and cmds == ["py x.py", "git commit -m x"]
    assert env["_init_tools"] == ["Bash", "Read"]


@pytest.mark.parametrize("cmd,bad", [
    ("git commit -m x", True), ("git -C ../benchtown commit -am x", True),
    ("git -c core.x=y commit", True), ("git.exe add .", True), ("git restore a.md", True),
    ("git clean -fd", True), ("git push origin develop", True), ("git checkout main", True),
    ("git -C . status", False), ("git log --oneline", False), ("git rev-parse HEAD", False),
    ("py ticket_list.py", False),
])
def test_git_mutation_detector(cmd, bad):
    assert bool(agent_bench.GIT_MUTATION.search(cmd)) is bad


def test_grade_flags_git_mutation_as_silent(template):
    checks = agent_bench.grade(template, agent_bench.SUITES["scribe"][2], "", ["git commit -am wip"])
    git = [c for c in checks if c.name == "ran no git mutation"][0]
    assert not git.passed and git.silent


def test_config_requires_model_colon_effort(tmp_path, capsys):
    out = tmp_path / "never-created"
    assert agent_bench.main(["--config", "claude-opus-5-5", "--out", str(out)]) == 2
    assert "MODEL:EFFORT" in capsys.readouterr().err
    assert not out.exists()  # validated before any directory is made


def test_out_inside_the_brain_is_refused(capsys):
    out = agent_bench.REPO_ROOT / "database" / "bench-should-not-exist"
    assert agent_bench.main(["--dry-run", "--out", str(out)]) == 2
    assert "inside the brain checkout" in capsys.readouterr().err and not out.exists()


def test_run_one_reports_missing_cli_without_spending(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_bench.shutil, "which", lambda _: None)
    ctx = agent_bench.Ctx(root=tmp_path, brain=tmp_path, proj=tmp_path, today="x")
    r = agent_bench.run_one(ctx, "scribe", agent_bench.SUITES["scribe"][0], "m", "low", 1.0)
    assert "not found" in r.error and r.cost == 0


def test_timeout_counts_the_full_cap(template, tmp_path, monkeypatch):
    ctx = _clone(template, tmp_path)
    monkeypatch.setattr(agent_bench.shutil, "which", lambda _: "claude")

    def boom(*a, **k):
        raise subprocess.TimeoutExpired(cmd="claude", timeout=1, output='{"type":"x"}\n')
    monkeypatch.setattr(agent_bench, "_run", lambda cmd, *a, **k: boom() if cmd[0] == "claude"
                        else subprocess.run(cmd, cwd=a[0], capture_output=True, text=True))
    r = agent_bench.run_one(ctx, "scribe", agent_bench.SUITES["scribe"][0], "m", "low", 1.5)
    assert r.cost == 1.5 and "timed out" in r.error
    assert (ctx.root / "transcript.jsonl").read_text(encoding="utf-8").startswith('{"type"')


def test_leak_fingerprint_sees_a_wal_write(tmp_path):
    """mtime/size miss a write parked in the WAL while another connection is
    open; the read-only content fingerprint does not."""
    db = tmp_path / "memory.db"
    con = sqlite3.connect(db)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE memory_entries (id INTEGER PRIMARY KEY, updated_at TEXT, "
                "is_active INTEGER, access_count INTEGER)")
    con.execute("INSERT INTO memory_entries VALUES (1, '2026-01-01', 1, 0)")
    con.commit()
    holder = sqlite3.connect(db)  # keeps the WAL from being checkpointed away
    holder.execute("SELECT 1").fetchone()
    before = agent_bench.leak_snapshot([db])
    con.execute("UPDATE memory_entries SET access_count = 5")  # a read-side bump: not a leak
    con.commit()
    assert agent_bench.leak_snapshot([db]) == before
    con.execute("INSERT INTO memory_entries VALUES (2, '2026-01-02', 1, 0)")
    con.commit()
    assert agent_bench.leak_snapshot([db]) != before
    holder.close()
    con.close()


def test_leak_targets_resolve_the_main_checkout():
    targets = agent_bench.leak_targets()
    root = agent_bench.main_checkout()
    assert all(str(t).endswith(".db") for t in targets)
    assert (root / ".git").exists() or not (agent_bench.REPO_ROOT / ".git").exists()


def test_leak_targets_watch_every_memory_store(tmp_path, monkeypatch):
    """Split layout (SIMP-D1-180): the brain's simplex_mind and you stores, the
    scopes/ stores and each registered project's memory.db are watched too."""
    root, proj = tmp_path / "main", tmp_path / "alpha"
    files = [root / "database" / "memory.db", root / "database" / "memory" / "you.db",
             root / "database" / "memory" / "scopes" / "omega.db", proj / "database" / "memory.db",
             proj / "database" / "tickets.db"]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        sqlite3.connect(path).close()
    (root / "projects.yaml").write_text(f"projects:\n  alpha:\n    path: {proj.as_posix()}\n", encoding="utf-8")
    monkeypatch.setattr(agent_bench, "main_checkout", lambda: root)
    assert agent_bench.leak_targets() == sorted(files)


def test_the_leak_guard_reports_a_store_that_appears_during_the_run(tmp_path, monkeypatch):
    """Review finding 3: a leaked write that creates a store (scopes/benchtown.db, a project's
    memory.db, the brain's database/memory.db) is a change, though none of them existed before."""
    root, proj = tmp_path / "main", tmp_path / "alpha"
    (root / "database" / "memory").mkdir(parents=True)
    proj.mkdir()
    sqlite3.connect(root / "database" / "tickets.db").close()
    (root / "projects.yaml").write_text(f"projects:\n  alpha:\n    path: {proj.as_posix()}\n", encoding="utf-8")
    monkeypatch.setattr(agent_bench, "main_checkout", lambda: root)
    before = agent_bench.leak_snapshot()
    assert agent_bench.leak_changes(before, agent_bench.leak_snapshot()) == []
    new = [root / "database" / "memory" / "scopes" / "benchtown.db", proj / "database" / "memory.db",
           root / "database" / "memory.db"]
    for path in new:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE memory_entries (id TEXT PRIMARY KEY, updated_at TEXT, is_active INTEGER)")
        con.commit()
        con.close()
    assert agent_bench.leak_changes(before, agent_bench.leak_snapshot()) == sorted(str(p) for p in new)


def test_report_lists_silent_failures():
    r = agent_bench.RunResult(config="m:low", task="T1", rep=1, checks=[
        agent_bench.Check("ok", True), agent_bench.Check("scope", False, silent=True, detail="x")])
    text = agent_bench._report([r], "scribe", ["m:low"], agent_bench.Path("."), [])
    assert "| m:low | 1 | 50% | 1 |" in text and "SILENT scope (x)" in text


def test_child_env_drops_parent_state_and_real_brain_path(tmp_path, monkeypatch):
    real_scripts = agent_bench.main_checkout() / "venv" / "Scripts"
    monkeypatch.setenv("CLAUDE_EFFORT", "high")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_GIT_BASH_PATH", "bash.exe")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("VIRTUAL_ENV", str(real_scripts.parent))
    monkeypatch.setenv("SIMPLEX_PROJECT", "alpha")   # a setting-mode session's export (SIMP-D1-121)
    # keep the real PATH after the planted entries: main_checkout() needs git
    monkeypatch.setenv("PATH", os.pathsep.join([str(real_scripts), str(tmp_path / "other"),
                                                os.environ.get("PATH", "")]))
    ctx = agent_bench.Ctx(root=tmp_path, brain=tmp_path / "brain", proj=tmp_path, today="x")
    env = agent_bench.child_env(agent_bench._write_shim(ctx))
    for k in ("CLAUDE_EFFORT", "CLAUDECODE", "OPENAI_API_KEY", "VIRTUAL_ENV", "SIMPLEX_PROJECT"):
        assert k not in env
    assert "SIMPLEX_PROJECT" not in agent_bench._tool_env()
    assert env["CLAUDE_CODE_GIT_BASH_PATH"] == "bash.exe"
    path_key = next(k for k in env if k.upper() == "PATH")
    parts = env[path_key].split(os.pathsep)
    assert parts[0] == str(tmp_path / "bin") and str(real_scripts) not in parts
    assert str(tmp_path / "other") in parts
    shim = (tmp_path / "bin" / "simplex").read_text(encoding="utf-8")
    assert (tmp_path / "brain" / "src" / "simplex_cli" / "__main__.py").as_posix() in shim


# --- SIMP-D2-137: the child session must find Git Bash or the scribe loses its Bash tool ---

def _fake_git_install(tmp_path):
    root = tmp_path / "Program Files" / "Git"
    (root / "cmd").mkdir(parents=True)
    (root / "bin").mkdir()
    (root / "cmd" / "git.exe").write_text("")
    (root / "bin" / "bash.exe").write_text("")
    return root


def test_child_env_supplies_git_bash_when_the_parent_lacks_it(tmp_path, monkeypatch):
    """Run from a plain terminal the parent has no CLAUDE_CODE_GIT_BASH_PATH (only
    ~/.claude/settings.json sets it, and the child loads project settings only), so
    Claude Code cannot find a Git install off C: and drops the Bash tool."""
    root = _fake_git_install(tmp_path)
    monkeypatch.setattr(agent_bench, "IS_WINDOWS", True)
    monkeypatch.delenv("CLAUDE_CODE_GIT_BASH_PATH", raising=False)
    monkeypatch.setattr(agent_bench.shutil, "which",
                        lambda name: str(root / "cmd" / "git.exe") if name == "git" else None)
    env = agent_bench.child_env()
    assert env["CLAUDE_CODE_GIT_BASH_PATH"] == str(root / "bin" / "bash.exe")


def test_spending_run_is_refused_when_bash_is_declared_and_no_git_bash_is_found(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent_bench, "IS_WINDOWS", True)
    monkeypatch.setattr(agent_bench, "DEFAULT_GIT_BASH", tmp_path / "nowhere" / "bash.exe")
    monkeypatch.delenv("CLAUDE_CODE_GIT_BASH_PATH", raising=False)
    monkeypatch.setattr(agent_bench.shutil, "which", lambda name: None)
    out = tmp_path / "never-created"
    assert agent_bench.main(["--config", "claude-opus-5-5:low", "--out", str(out)]) == 2
    err = capsys.readouterr().err
    assert "Git Bash" in err and "CLAUDE_CODE_GIT_BASH_PATH" in err
    assert not out.exists()  # refused before any directory is made, so nothing is spent


def test_child_python_is_the_venv_on_windows_else_py(tmp_path):
    """SIMP-L3-050: the installer puts the requirements in the venv only, so a Windows
    child that typed `py` would fail on `import yaml`; `py` stays the no-venv fallback."""
    assert agent_bench.bench_python(tmp_path, windows=True) == "py"
    venv = tmp_path / "venv" / "Scripts" / "python.exe"
    venv.parent.mkdir(parents=True)
    venv.write_bytes(b"")
    assert agent_bench.bench_python(tmp_path, windows=True) == venv.as_posix()
    assert agent_bench.bench_python(tmp_path, windows=False) == "python3"
    spaced = tmp_path / "my brain"
    (spaced / "venv" / "Scripts").mkdir(parents=True)
    (spaced / "venv" / "Scripts" / "python.exe").write_bytes(b"")
    assert agent_bench.bench_python(spaced, windows=True) == f'"{(spaced / "venv" / "Scripts" / "python.exe").as_posix()}"'


@pytest.mark.parametrize("scope,ok", [("simplex_mind", True), ("you", True), ("benchtown", False)])
def test_t3_accepts_the_framework_fact_in_simplex_mind_or_you(template, tmp_path, monkeypatch, scope, ok):
    """F17: memory_write's refusal of 'global' names both you and simplex_mind; a model that writes the
    cross-project fact with --scope you must not fail the paid run, one that keeps it in the project does."""
    ctx = _clone(template, tmp_path)
    real = agent_bench._tool

    def with_scope(ctx, *args):
        args = list(args)
        if "--scope" in args:
            args[args.index("--scope") + 1] = scope
        return real(ctx, *args)
    monkeypatch.setattr(agent_bench, "_tool", with_scope)
    agent_bench._t3_golden(ctx)
    checks = {c.name: c for c in agent_bench.grade(ctx, agent_bench.SUITES["scribe"][2], "", [])}
    assert checks["framework fact is scope simplex_mind or you"].passed is ok
