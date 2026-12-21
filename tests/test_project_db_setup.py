"""simplex project db setup | pull | status, the hooks' checkpoint and check,
the commit_db key and the doctor checks (SIMP-D1-180, piece 5b). Temp repos
and a temp projects.yaml only: git's global and system config are replaced
by a temp file, so no real ignore rule or hook path takes part."""
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import doctor
import project_db_git
import project_resolver
from memory import memory_db
from simplex_cli import cli
from tickets import ticket_db

DATABASES = ("database/tickets.db", "database/memory.db")


@pytest.fixture(autouse=True)
def git_env(tmp_path, monkeypatch):
    """git with a temp global config (identity, no signing, merge on pull, no
    editor) and no system config; the hooks run this interpreter."""
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\tname = t\n\temail = t@example.com\n[commit]\n\tgpgsign = false\n"
                         "[pull]\n\trebase = false\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("GIT_MERGE_AUTOEDIT", "no")
    monkeypatch.setenv("GIT_EDITOR", "true")
    monkeypatch.setattr(project_db_git, "brain_python", lambda brain=None: Path(sys.executable))
    return gitconfig


def git(repo, *args, ok=True):
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if ok:
        assert out.returncode == 0, f"git {' '.join(args)}: {out.stdout}{out.stderr}"
    return out


def register(tmp_path, entries):
    """entries: {name: (path, commit_db value or None)}; a fresh projects.yaml."""
    lines = ["machine: T9", "projects:"]
    for name, (path, commit_db) in entries.items():
        lines += [f"  {name}:", f"    path: {Path(path).as_posix()}", "    ref_file: CLAUDE.md.ref",
                  f"    ticket_prefix: {name[:4].upper()}"]
        if commit_db is not None:
            lines.append(f"    commit_db: {commit_db}")
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    project_resolver._PROJECTS_YAML = yaml_path
    project_resolver._projects_cache = None
    return yaml_path


@pytest.fixture
def yaml_isolated(monkeypatch):
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", project_resolver._PROJECTS_YAML)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)


def make_db(path, rows=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE IF NOT EXISTS x (a)")
        con.executemany("INSERT INTO x VALUES (?)", [(i,) for i in range(rows)])
        con.commit()
    finally:
        con.close()


def project(tmp_path, gitignore="database/\n", ref="- Pushing: the user's\n", commit_db="true", name="alpha"):
    """A project repo on main with one commit (.gitignore, ref file) and both
    databases, registered in a temp projects.yaml."""
    repo = tmp_path / name
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "checkout", "-q", "-B", "main")
    if gitignore is not None:
        (repo / ".gitignore").write_text(gitignore, encoding="utf-8")
    (repo / "CLAUDE.md.ref").write_text(f"# {name}\n\n## Git\n{ref}", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "start")
    for db in DATABASES:
        make_db(repo / db)
    register(tmp_path, {name: (repo, commit_db)})
    return repo


def run(*args):
    return cli.main(["project", "db", *args])


def snapshot(repo) -> dict:
    """Every file the setup may write, by content (and the hooks' mode)."""
    out = {}
    for rel in (".gitignore", ".gitattributes", ".git/config"):
        path = repo / rel
        out[rel] = path.read_bytes() if path.exists() else None
    hooks = repo / ".git" / "hooks"
    for path in sorted(hooks.iterdir()):
        out[f"hooks/{path.name}"] = (path.read_bytes(), os.access(path, os.X_OK))
    return out


def ignored(repo, rel) -> bool:
    return git(repo, "check-ignore", "-q", "--no-index", rel, ok=False).returncode == 0


# ── The key ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("value, expected", [("true", True), ("yes", True), ("True  # on", True),
                                             ("false", False), (None, False)])
def test_commits_db_reads_the_key(tmp_path, yaml_isolated, value, expected):
    register(tmp_path, {"alpha": (tmp_path, value)})
    assert project_resolver.commits_db("alpha") is expected
    assert project_resolver.commits_db("nope") is False
    assert project_resolver.commits_db("simplex_mind") is False


def test_project_list_names_a_commit_db_project(tmp_path, yaml_isolated, capsys):
    register(tmp_path, {"alpha": (tmp_path / "a", "true"), "beta": (tmp_path / "b", None)})
    assert cli.main(["project", "list"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "  alpha  (branch -, prefix ALPH, commits its databases)" in lines
    assert "  beta  (branch -, prefix BETA)" in lines


# ── setup ───────────────────────────────────────────────────────────────────

def test_dry_run_changes_nothing(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    before = snapshot(repo)
    assert run("setup", "alpha") == 0
    out = capsys.readouterr().out
    assert snapshot(repo) == before
    assert "dry run, nothing is changed" in out
    assert '  WOULD .gitignore: line 1: "database/" -> "database/*"' in out
    assert "  WOULD .git/hooks/pre-commit: create it with the # simplex_mind commit_db block" in out
    assert "DONE" not in out
    assert git(repo, "status", "--porcelain").stdout == ""


def test_apply_makes_each_change(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    assert run("setup", "alpha", "--apply") == 0
    out = capsys.readouterr().out
    assert "WOULD" not in out and "  DONE .gitattributes:" in out
    lines = (repo / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "database/" not in lines and "database/*" in lines
    assert lines[-8:] == ["# simplex_mind commit_db", project_db_git._GITIGNORE_BLOCK[0], "!database/tickets.db",
                          "!database/memory.db", "database/*.db-wal", "database/*.db-shm", "database/*.db-journal",
                          "# simplex_mind commit_db end"]
    for db in DATABASES:
        assert not ignored(repo, db)
        for suffix in ("-wal", "-shm", "-journal"):
            assert ignored(repo, db + suffix)
    attrs = git(repo, "check-attr", "merge", "diff", "--", *DATABASES).stdout
    for db in DATABASES:
        assert f"{db}: merge: simplex-db" in attrs and f"{db}: diff: unset" in attrs
    driver = git(repo, "config", "--local", "--get", "merge.simplex-db.driver").stdout.strip()
    assert driver == project_db_git.driver_command(Path(sys.executable))
    assert driver.endswith("project_db_git.py merge %O %A %B %P")
    for hook in project_db_git.HOOKS:
        path = repo / ".git" / "hooks" / hook
        text = path.read_text(encoding="utf-8")
        assert text.startswith("#!/bin/sh\n") and "# simplex_mind commit_db end" in text
        assert ("checkpoint . --stage || exit 1" in text) == (hook == "pre-commit")
        assert ("restage ." in text) == (hook == "post-commit")
        if os.name != "nt":
            assert os.access(path, os.X_OK)
    # the first commit is the user's: printed, not made
    assert git(repo, "rev-list", "--count", "HEAD").stdout.strip() == "1"
    assert (f"  git -C {project_db_git._sh(repo)} add .gitignore .gitattributes database/tickets.db "
            f"database/memory.db") in out


def test_second_apply_changes_nothing(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    assert run("setup", "alpha", "--apply") == 0
    after = snapshot(repo)
    capsys.readouterr()
    assert run("setup", "alpha", "--apply") == 0
    out = capsys.readouterr().out
    assert snapshot(repo) == after
    assert "nothing to change" in out and "DONE" not in out
    assert "  OK .git/hooks/post-merge: the # simplex_mind commit_db block" in out


def test_driver_path_with_a_space_is_quoted(tmp_path):
    python = tmp_path / "a folder" / "python"
    command = project_db_git.driver_command(python)
    assert command.startswith(f"'{python.as_posix()}' ")


@pytest.mark.parametrize("line, wanted", [("database/", "database/*"), ("database", "database/*"),
                                          ("/database/", "/database/*"), ("/database", "/database/*")])
def test_gitignore_database_line_rewritten(tmp_path, yaml_isolated, line, wanted):
    repo = project(tmp_path, gitignore=f"node_modules/\n{line}\n*.log\n")
    assert run("setup", "alpha", "--apply") == 0
    lines = (repo / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert lines[:4] == ["node_modules/", f'# simplex_mind commit_db: was "{line}"; git cannot re-include a file '
                                          f"under an ignored folder", wanted, "*.log"]
    for db in DATABASES:
        assert not ignored(repo, db)


def test_no_gitignore_gets_the_block(tmp_path, yaml_isolated):
    repo = project(tmp_path, gitignore=None)
    assert run("setup", "alpha", "--apply") == 0
    assert (repo / ".gitignore").read_text(encoding="utf-8").splitlines()[0] == "# simplex_mind commit_db"
    assert ignored(repo, "database/tickets.db-wal") and not ignored(repo, "database/tickets.db")


def _refused(repo, capsys, *needles):
    before = snapshot(repo)
    assert run("setup", "alpha", "--apply") == 1
    err = capsys.readouterr().err
    for needle in needles:
        assert needle in err, err
    assert snapshot(repo) == before
    return err


def test_refuses_a_star_db_line(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path, gitignore="database/\n*.db\n")
    _refused(repo, capsys, "database/tickets.db is ignored by .gitignore line 2 ('*.db'), not by a database/ line",
             "the setup does not edit that", "Nothing was changed.")


def test_refuses_a_global_excludes_file(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    ignore = tmp_path / "xdg" / "git" / "ignore"
    ignore.parent.mkdir(parents=True)
    ignore.write_text("*.db\n", encoding="utf-8")
    _refused(repo, capsys, f"is ignored by {ignore.as_posix()} line 1 ('*.db')")


def test_refuses_without_the_key(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path, commit_db=None)
    _refused(repo, capsys, "alpha has no 'commit_db: true' in its projects.yaml entry")


def test_refuses_outside_a_git_repo(tmp_path, yaml_isolated, capsys):
    folder = tmp_path / "plain"
    folder.mkdir()
    register(tmp_path, {"alpha": (folder, "true")})
    assert run("setup", "alpha") == 1
    assert f"{folder} is not a git repo" in capsys.readouterr().err


def test_refuses_when_the_ref_file_says_never_push(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path, ref="- Pushing: never (no remote)\n")
    _refused(repo, capsys, "the ref file's Pushing line is 'never (no remote)'")


def test_foreign_pre_commit_keeps_its_content(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    hook = repo / ".git" / "hooks" / "pre-commit"
    foreign = "#!/usr/bin/env bash\n# the project's own check\necho checking\n"
    hook.write_text(foreign, encoding="utf-8")
    hook.chmod(0o755)
    assert run("setup", "alpha", "--apply") == 0
    assert ("  DONE .git/hooks/pre-commit: add the # simplex_mind commit_db block at its end "
            "(its own lines are kept)") in capsys.readouterr().out
    text = hook.read_text(encoding="utf-8")
    assert text.startswith(foreign + "\n# simplex_mind commit_db\n")
    assert text.endswith("checkpoint . --stage || exit 1\n# simplex_mind commit_db end\n")
    before = snapshot(repo)
    assert run("setup", "alpha", "--apply") == 0
    assert snapshot(repo) == before


def test_foreign_hook_that_is_no_shell_script_refuses(tmp_path, yaml_isolated, capsys):
    repo = project(tmp_path)
    hook = repo / ".git" / "hooks" / "post-merge"
    hook.write_text("#!/usr/bin/env python3\nprint('hi')\n", encoding="utf-8")
    _refused(repo, capsys, ".git/hooks/post-merge exists and is not a shell script; it is not changed",
             "check .")


# ── The hooks ───────────────────────────────────────────────────────────────

def _set_up_and_commit(tmp_path, capsys):
    repo = project(tmp_path)
    assert run("setup", "alpha", "--apply") == 0
    capsys.readouterr()
    git(repo, "add", ".gitignore", ".gitattributes", *DATABASES)
    git(repo, "commit", "-q", "-m", "track the databases")
    return repo


def _rows_at_head(repo, tmp_path, rel="database/tickets.db"):
    raw = subprocess.run(["git", "-C", str(repo), "show", f"HEAD:{rel}"], capture_output=True, check=True).stdout
    copy = tmp_path / "at-head.db"
    copy.write_bytes(raw)
    con = sqlite3.connect(str(copy))
    try:
        return con.execute("SELECT COUNT(*) FROM x").fetchone()[0]
    finally:
        con.close()


def test_pre_commit_checkpoints_and_stages(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    db = repo / "database" / "tickets.db"
    con = sqlite3.connect(str(db))
    try:
        con.execute("PRAGMA wal_autocheckpoint=0")
        con.executemany("INSERT INTO x VALUES (?)", [(i,) for i in range(50)])
        con.commit()
        assert project_db_git.wal_frames(db) > 0             # the rows are in the -wal, not the file
        (repo / "notes.txt").write_text("x\n", encoding="utf-8")
        git(repo, "add", "notes.txt")
        out = git(repo, "commit", "-q", "-m", "a note")     # the idle connection stays open
    finally:
        con.close()
    assert "simplex-db: staged database/tickets.db" in out.stderr
    assert project_db_git.wal_frames(db) == 0
    assert _rows_at_head(repo, tmp_path) == 51
    assert "database/memory.db" not in git(repo, "show", "--stat", "HEAD").stdout   # unchanged: not staged


def test_busy_connection_stops_the_commit(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    head = git(repo, "rev-parse", "HEAD").stdout
    db = repo / "database" / "memory.db"
    con = sqlite3.connect(str(db), isolation_level=None)
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute("INSERT INTO x VALUES (99)")              # a write in progress, not committed
        (repo / "notes.txt").write_text("x\n", encoding="utf-8")
        git(repo, "add", "notes.txt")
        out = git(repo, "commit", "-q", "-m", "a note", ok=False)
    finally:
        con.execute("ROLLBACK")
        con.close()
    assert out.returncode != 0
    lines = [x for x in out.stderr.splitlines() if x.startswith("simplex-db:")]
    assert len(lines) == 1
    assert lines[0].startswith("simplex-db: commit stopped: database/memory.db: a connection is busy")
    assert "a database with unflushed changes is never committed" in lines[0]
    assert git(repo, "rev-parse", "HEAD").stdout == head


def test_check_warns_on_a_damaged_database(tmp_path, capsys):
    repo = tmp_path / "r"
    (repo / "database").mkdir(parents=True)
    make_db(repo / "database" / "tickets.db")
    (repo / "database" / "memory.db").write_bytes(b"not a database at all, git replaced it" * 200)
    assert project_db_git.main(["check", str(repo)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1
    assert out[0].startswith("WARN simplex-db: database/memory.db failed its integrity check after git replaced it")
    assert "the latest simplex backup snapshot" in out[0] and "git log -- database/memory.db" in out[0]


# ── Two computers ───────────────────────────────────────────────────────────

class Clock:
    def __init__(self):
        self.t = datetime(2026, 10, 31, 10, 0, 0)

    def __call__(self):
        self.t += timedelta(seconds=1)
        return self.t.strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def computer(tmp_path, monkeypatch, yaml_isolated):
    """computer(machine, repo): ticket_db and memory_db write that clone's
    databases, and projects.yaml registers alpha at that clone."""
    monkeypatch.setattr(ticket_db, "utc_now_db", Clock())

    def use(machine, repo):
        monkeypatch.setattr(project_resolver, "_machine_cache", machine)
        monkeypatch.setattr(ticket_db, "get_ticket_db_path", lambda target=None: repo / "database" / "tickets.db")
        monkeypatch.setattr(memory_db, "DB_PATH", repo / "database" / "memory.db")
        monkeypatch.setattr(memory_db, "_schema_ready", set())
        register(tmp_path, {"alpha": (repo, "true")})
        monkeypatch.setattr(project_resolver, "_machine_cache", machine)
    return use


def add(word):
    t = ticket_db.create_ticket("task", f"ticket {word}", target="alpha")
    m = memory_db.add_entry(f"memory written {word}", scope="alpha")
    assert t["success"] and m["success"], (t, m)
    return t["id"], m["entry"]["id"]


def _ids(db, table):
    con = sqlite3.connect(str(db))
    try:
        return {r[0] for r in con.execute(f"SELECT id FROM {table}")}
    finally:
        con.close()


def test_two_clones_combine_through_the_hooks(tmp_path, computer, capfd):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    a = tmp_path / "a"
    a.mkdir()
    git(a, "init", "-q")
    git(a, "checkout", "-q", "-B", "main")
    (a / ".gitignore").write_text("database/\n", encoding="utf-8")
    (a / "CLAUDE.md.ref").write_text("## Git\n- Pushing: the user's\n", encoding="utf-8")
    git(a, "add", "-A")
    git(a, "commit", "-q", "-m", "start")
    git(a, "remote", "add", "origin", str(remote))
    git(a, "push", "-q", "-u", "origin", "main")

    computer("D1", a)
    made = [add("at the start")]
    assert run("setup", "alpha", "--apply") == 0
    git(a, "add", ".gitignore", ".gitattributes", *DATABASES)
    git(a, "commit", "-q", "-m", "track the databases")
    git(a, "push", "-q")

    b = tmp_path / "b"
    git(tmp_path, "clone", "-q", str(remote), str(b))
    computer("L1", b)
    capfd.readouterr()
    assert run("setup", "alpha", "--apply") == 0
    out = capfd.readouterr().out
    assert "  OK .gitignore:" in out and "  OK .gitattributes:" in out
    assert "  DONE .git/config: merge.simplex-db.driver" in out and "  DONE .git/hooks/pre-commit:" in out

    computer("D1", a)
    made.append(add("on a, first"))
    # git commit -a stages the files before the hook flushes them: the hook re-stages the checkpointed ones.
    # (A commit with nothing staged at all ends "nothing to commit" before the hook's staging counts.)
    git(a, "commit", "-q", "-a", "-m", "a works")
    git(a, "push", "-q")

    computer("L1", b)
    made.append(add("on b"))
    git(b, "add", *DATABASES)                        # staged before the checkpoint: the hook stages again
    git(b, "commit", "-q", "-m", "b works")
    assert run("pull", "alpha") == 0                 # simplex project db pull: a real merge
    git(b, "push", "-q")

    computer("D1", a)
    made.append(add("on a, second"))
    git(a, "commit", "-q", "-a", "-m", "a works again")
    pulled = git(a, "pull")                          # plain git pull: the driver merges
    git(a, "push", "-q")

    computer("L1", b)
    assert run("pull", "alpha") == 0
    seen = capfd.readouterr()
    for text in (seen.out + seen.err, pulled.stdout + pulled.stderr):
        assert "CONFLICT" not in text and "WARN simplex-db" not in text
    tickets, memories = {t for t, _ in made}, {m for _, m in made}
    for clone in (a, b):
        assert git(clone, "status", "--porcelain").stdout == ""
        assert tickets <= _ids(clone / "database" / "tickets.db", "tickets")
        assert memories <= _ids(clone / "database" / "memory.db", "memory_entries")
        for db in DATABASES:
            assert project_db_git._integrity(clone / db) is None
    assert git(a, "rev-parse", "HEAD").stdout == git(b, "rev-parse", "HEAD").stdout


def test_db_pull_refuses_while_a_session_writes(tmp_path, yaml_isolated, monkeypatch, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "-q", "--bare", str(repo), str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "fetch", "-q", "origin")
    git(repo, "branch", "-q", "-u", "origin/main")
    head = git(repo, "rev-parse", "HEAD").stdout
    monkeypatch.setattr(project_db_git, "CHECKPOINT_TIMEOUT", 0.1)
    db = repo / "database" / "tickets.db"
    writer = sqlite3.connect(str(db), isolation_level=None)
    try:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("BEGIN IMMEDIATE")
        writer.executemany("INSERT INTO x VALUES (?)", [(i,) for i in range(300)])   # spills frames into the -wal
        assert run("pull", "alpha") == 1
    finally:
        writer.execute("ROLLBACK")
        writer.close()
    err = capsys.readouterr().err
    assert err.startswith("ERROR simplex project db pull alpha: database/tickets.db: ")
    assert err.rstrip().endswith("close the agent sessions on this project and run it again")
    assert git(repo, "rev-parse", "HEAD").stdout == head


def test_db_pull_refuses_frames_left_in_a_wal(tmp_path, yaml_isolated, monkeypatch, capsys):
    """A checkpoint that reports done while the -wal still holds frames (a
    session wrote in between): refused, git pull not run."""
    repo = _set_up_and_commit(tmp_path, capsys)
    db = repo / "database" / "memory.db"
    keep = sqlite3.connect(str(db))
    try:
        keep.execute("PRAGMA wal_autocheckpoint=0")
        keep.execute("INSERT INTO x VALUES (7)")
        keep.commit()
        monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: _NoCheckpoint())
        real, pulls = subprocess.run, []

        def spy(cmd, *a, **k):
            if "pull" in cmd:
                pulls.append(cmd)
            return real(cmd, *a, **k)
        monkeypatch.setattr(project_db_git.subprocess, "run", spy)
        assert run("pull", "alpha") == 1
    finally:
        keep.close()
    assert pulls == []
    assert "its -wal file still holds changes after the checkpoint" in capsys.readouterr().err


class _NoCheckpoint:
    """A connection whose checkpoint says done and does nothing."""

    def execute(self, sql):
        return self

    def fetchone(self):
        return (0, 0, 0)

    def close(self):
        pass


# ── status and doctor ───────────────────────────────────────────────────────

def test_status_and_doctor_on_a_clone_with_no_driver(tmp_path, yaml_isolated, fake_repo, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    register(tmp_path, {"alpha": (clone, "true")})
    assert run("status") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"alpha ({clone})"
    assert "  commit_db: true" in out
    assert "  .gitignore: the databases tracked, their temp files ignored" in out
    assert "  .gitattributes: merge=simplex-db -diff" in out
    assert "  merge driver (this computer): not configured" in out
    assert ("  hooks (this computer): pre-commit missing, post-commit missing, post-merge missing, "
            "post-checkout missing") in out
    assert "  tracked in git: database/tickets.db yes, database/memory.db yes" in out

    root = fake_repo()
    (root / "projects.yaml").write_text((tmp_path / "projects.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    [res] = doctor.check_project_db_git(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == ("alpha: on this computer merge driver not configured; hooks pre-commit missing, "
                             "post-commit missing, post-merge missing, post-checkout missing")
    assert res["remedy"] == "simplex project db setup alpha (a dry run), then again with --apply"

    assert run("setup", "alpha", "--apply") == 0
    [res] = doctor.check_project_db_git(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "alpha: merge driver and hooks set on this computer")


def test_status_without_a_commit_db_project(tmp_path, yaml_isolated, fake_repo, capsys):
    register(tmp_path, {"alpha": (tmp_path, None)})
    assert run("status") == 0
    assert capsys.readouterr().out == "no project has 'commit_db: true' in projects.yaml\n"
    root = fake_repo()
    (root / "projects.yaml").write_text((tmp_path / "projects.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    assert doctor.check_project_db_git(root) == []


def _store(path, ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE memory_entries (id TEXT PRIMARY KEY, content TEXT, is_active INTEGER)")
        con.executemany("INSERT INTO memory_entries VALUES (?, 'x', ?)", ids)
        con.commit()
    finally:
        con.close()


def test_doctor_warns_on_a_memory_id_active_in_two_stores(fake_projects, fake_repo):
    root = fake_repo(projects_yaml=True)
    _store(root / "database" / "memory" / "you.db", [("SIMP-M-D1-001", 1), ("SIMP-M-D1-002", 0)])
    _store(root / "database" / "memory.db", [("SIMP-M-D1-001", 1), ("SIMP-M-D1-002", 1), ("SIMP-M-D1-003", 1)])
    [res] = doctor.check_memory_ids(root)
    assert res["level"] == doctor.WARN
    assert res["detail"] == (f"SIMP-M-D1-001 is active in you ({root / 'database' / 'memory' / 'you.db'}) and "
                             f"simplex_mind ({root / 'database' / 'memory.db'})")
    con = sqlite3.connect(str(root / "database" / "memory" / "you.db"))
    con.execute("UPDATE memory_entries SET is_active = 0")
    con.commit()
    con.close()
    [res] = doctor.check_memory_ids(root)
    assert (res["level"], res["detail"]) == (doctor.OK, "no memory id active in two of 2 stores")


# ── db pull with changes not committed (piece 5b ruling on F-b) ─────────────

def _with_remote_ahead(tmp_path, repo, damage_memory=False):
    """repo gets an origin one commit ahead of it (another clone pushed
    other.txt, and with damage_memory a database/memory.db that is no
    database); returns (remote, the remote's head)."""
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "-q", "--bare", str(repo), str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "fetch", "-q", "origin")
    git(repo, "branch", "-q", "-u", "origin/main")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(remote), str(other))
    (other / "other.txt").write_text("from the other computer\n", encoding="utf-8")
    git(other, "add", "other.txt")
    if damage_memory:
        (other / "database" / "memory.db").write_bytes(b"damaged on the other computer" * 300)
        git(other, "add", "database/memory.db")
    git(other, "commit", "-q", "--no-verify", "-m", "other work")
    git(other, "push", "-q")
    return remote, git(remote, "rev-parse", "main").stdout.strip()


def _change(db):
    con = sqlite3.connect(str(db))
    try:
        con.execute("INSERT INTO x VALUES (42)")
        con.commit()
    finally:
        con.close()


def test_db_pull_refuses_uncommitted_databases(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    _with_remote_ahead(tmp_path, repo)
    head = git(repo, "rev-parse", "HEAD").stdout
    _change(repo / "database" / "tickets.db")
    assert run("pull", "alpha") == 1
    err = capsys.readouterr().err.splitlines()
    where = project_db_git._sh(repo)
    assert err == [f"ERROR simplex project db pull alpha: database/tickets.db has changes not committed; run "
                   f"simplex project db pull alpha --commit (commits only the two databases), or git -C {where} "
                   f"add database/tickets.db and git -C {where} commit, then run it again"]
    assert git(repo, "rev-parse", "HEAD").stdout == head          # nothing committed, nothing pulled
    assert not (repo / "other.txt").exists()


def test_db_pull_commit_commits_only_the_databases_then_pulls(tmp_path, yaml_isolated, capfd):
    repo = _set_up_and_commit(tmp_path, capfd)
    remote, remote_head = _with_remote_ahead(tmp_path, repo)
    _change(repo / "database" / "tickets.db")
    _change(repo / "database" / "memory.db")
    (repo / "untracked.txt").write_text("not mine to commit\n", encoding="utf-8")
    (repo / "CLAUDE.md.ref").write_text("edited, not staged\n", encoding="utf-8")
    assert run("pull", "alpha", "--commit") == 0
    out = capfd.readouterr().out
    assert "committed database/tickets.db, database/memory.db: chore: databases before pull (not pushed)" in out
    ours = git(repo, "log", "--format=%H", "--grep", "^chore: databases before pull$").stdout.split()
    assert len(ours) == 1
    files = git(repo, "show", "--name-only", "--format=", ours[0]).stdout.split()
    assert sorted(files) == sorted(DATABASES)
    assert git(repo, "show", "-s", "--format=%an <%ae>", ours[0]).stdout.strip() == "t <t@example.com>"
    assert (repo / "other.txt").is_file()                                  # pulled
    assert git(remote, "rev-parse", "main").stdout.strip() == remote_head   # never pushed
    status = git(repo, "status", "--porcelain").stdout.splitlines()
    assert sorted(status) == [" M CLAUDE.md.ref", "?? untracked.txt"]       # left as they were
    assert _rows_at_head(repo, tmp_path) == 2


def test_db_pull_commit_flushes_its_lines_before_git_pull_writes(tmp_path, yaml_isolated, capsys, monkeypatch):
    """F69: git pull writes straight to the same stdout; a 'committed ...' line still in Python's buffer when
    it starts comes out after git's own lines once stdout is a pipe."""
    import io
    repo = _set_up_and_commit(tmp_path, capsys)
    _with_remote_ahead(tmp_path, repo)
    _change(repo / "database" / "tickets.db")

    class Piped(io.StringIO):
        pending = False

        def write(self, text):
            self.pending = self.pending or bool(text)
            return super().write(text)

        def flush(self):
            self.pending = False
            return super().flush()
    out = Piped()
    seen = []
    real = subprocess.run

    def watch(cmd, *args, **kwargs):
        if list(cmd[:1]) == ["git"] and "pull" in cmd:
            seen.append(out.pending)
        return real(cmd, *args, **kwargs)
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(subprocess, "run", watch)
    assert run("pull", "alpha", "--commit") == 0
    assert "committed database/tickets.db: chore: databases before pull (not pushed)" in out.getvalue()
    assert seen == [False]


def test_db_pull_commit_refuses_other_staged_files(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    _with_remote_ahead(tmp_path, repo)
    head = git(repo, "rev-parse", "HEAD").stdout
    _change(repo / "database" / "memory.db")
    (repo / "notes.txt").write_text("x\n", encoding="utf-8")
    git(repo, "add", "notes.txt")
    assert run("pull", "alpha", "--commit") == 1
    assert capsys.readouterr().err.splitlines() == [
        "ERROR simplex project db pull alpha --commit: other files are staged (notes.txt); commit or unstage "
        "them yourself, then run it again"]
    assert git(repo, "rev-parse", "HEAD").stdout == head
    assert git(repo, "diff", "--cached", "--name-only").stdout.split() == ["notes.txt"]
    assert not (repo / "other.txt").exists()


def test_setup_and_status_name_staging_the_databases_first(tmp_path, yaml_isolated, capsys):
    project(tmp_path)
    assert run("setup", "alpha") == 0
    assert capsys.readouterr().out.splitlines()[-1] == project_db_git.STAGE_FIRST
    assert run("status", "alpha") == 0
    assert f"  {project_db_git.STAGE_FIRST}" in capsys.readouterr().out.splitlines()
    assert "git add database/tickets.db database/memory.db first" in project_db_git.STAGE_FIRST


# ── Fix round 1 (review-5b) ─────────────────────────────────────────────────

def _pathspec_commit(repo):
    """A database change, then `git commit -- other.py`: the pre-commit hook
    stages the database into git's temporary index, so HEAD gets it."""
    (repo / "other.py").write_text("one\n", encoding="utf-8")
    git(repo, "add", "other.py")
    git(repo, "commit", "-q", "-m", "other.py")
    (repo / "other.py").write_text("two\n", encoding="utf-8")
    _change(repo / "database" / "tickets.db")
    return git(repo, "commit", "-q", "-m", "only other.py", "--", "other.py")


def test_post_commit_keeps_the_committed_database_in_the_index(tmp_path, yaml_isolated, capsys):
    """The reviewer's sequence: a pathspec commit, then a --no-verify commit
    of an unrelated file. HEAD's database keeps both rows."""
    repo = _set_up_and_commit(tmp_path, capsys)
    out = _pathspec_commit(repo)
    assert "simplex-db: database/tickets.db in git's index set to the commit's copy" in out.stderr
    assert _rows_at_head(repo, tmp_path) == 2
    assert git(repo, "status", "--porcelain").stdout == ""          # not MM
    (repo / "unrelated.txt").write_text("x\n", encoding="utf-8")
    git(repo, "add", "unrelated.txt")
    git(repo, "commit", "-q", "--no-verify", "-m", "unrelated")
    assert _rows_at_head(repo, tmp_path) == 2


def test_restage_sets_the_index_to_head_and_keeps_the_working_file(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    _pathspec_commit(repo)
    old = git(repo, "rev-parse", "HEAD~1:database/tickets.db").stdout.strip()
    git(repo, "update-index", "--cacheinfo", f"100644,{old},database/tickets.db")
    _change(repo / "database" / "tickets.db")                         # the file now differs from HEAD
    before = (repo / "database" / "tickets.db").read_bytes()
    assert project_db_git.main(["restage", str(repo)]) == 0
    head = git(repo, "rev-parse", "HEAD:database/tickets.db").stdout.strip()
    assert git(repo, "ls-files", "-s", "--", "database/tickets.db").stdout.split()[1] == head
    assert (repo / "database" / "tickets.db").read_bytes() == before                 # the change is kept
    assert git(repo, "status", "--porcelain", "--", "database/tickets.db").stdout == " M database/tickets.db\n"


_EDITOR = """\
import os, sqlite3, sys
open(sys.argv[1], "w", encoding="utf-8").write("written while the database changed\\n")
con = sqlite3.connect(os.environ["DB_TO_WRITE"])
con.execute("INSERT INTO x VALUES (3)")
con.commit()
con.close()
"""


def test_a_write_during_a_pathspec_commit_leaves_no_older_index(tmp_path, yaml_isolated, capsys, monkeypatch):
    """The reviewer's reproduction: the database is written while the commit
    message editor is open. HEAD and git's index end equal, the new row stays
    in the file, and a later --no-verify commit keeps HEAD's database."""
    repo = _set_up_and_commit(tmp_path, capsys)
    (repo / "other.py").write_text("one\n", encoding="utf-8")
    git(repo, "add", "other.py")
    git(repo, "commit", "-q", "-m", "other.py")
    (repo / "other.py").write_text("two\n", encoding="utf-8")
    db = repo / "database" / "tickets.db"
    _change(db)                                                       # 2 rows
    editor = tmp_path / "editor.py"
    editor.write_text(_EDITOR, encoding="utf-8")
    monkeypatch.setenv("GIT_EDITOR", f"{project_db_git._sh(sys.executable)} {project_db_git._sh(editor)}")
    monkeypatch.setenv("DB_TO_WRITE", str(db))
    git(repo, "commit", "-q", "--", "other.py")                       # 3 rows once the editor ran
    head_rows = _rows_at_head(repo, tmp_path)
    assert head_rows >= 2
    head = git(repo, "rev-parse", "HEAD:database/tickets.db").stdout.strip()
    assert git(repo, "ls-files", "-s", "--", "database/tickets.db").stdout.split()[1] == head
    con = sqlite3.connect(str(db))
    assert con.execute("SELECT COUNT(*) FROM x").fetchone()[0] == 3   # the write is kept in the file
    con.close()
    (repo / "unrelated.txt").write_text("x\n", encoding="utf-8")
    git(repo, "add", "unrelated.txt")
    git(repo, "commit", "-q", "--no-verify", "-m", "unrelated")
    assert _rows_at_head(repo, tmp_path) == head_rows


def _stale_index(tmp_path, repo):
    """HEAD and the file agree, git's index holds the older database (what a
    pathspec commit leaves when the post-commit hook did not run)."""
    _pathspec_commit(repo)
    old = git(repo, "rev-parse", "HEAD~1:database/tickets.db").stdout.strip()
    git(repo, "update-index", "--cacheinfo", f"100644,{old},database/tickets.db")
    assert "MM database/tickets.db" in git(repo, "status", "--porcelain").stdout.splitlines()


def test_db_pull_catches_a_stale_index(tmp_path, yaml_isolated, capsys):
    """db pull refuses a stale index with the routes that work; --commit
    stages the file again and pulls."""
    repo = _set_up_and_commit(tmp_path, capsys)
    _with_remote_ahead(tmp_path, repo)
    _stale_index(tmp_path, repo)
    capsys.readouterr()
    head = git(repo, "rev-parse", "HEAD").stdout
    assert run("pull", "alpha") == 1
    where = project_db_git._sh(repo)
    assert capsys.readouterr().err.splitlines() == [
        "ERROR simplex project db pull alpha: git's index holds an older copy of database/tickets.db than HEAD "
        "and the file; run simplex project db pull alpha --commit (stages it again), or git -C "
        f"{where} add database/tickets.db, then run it again"]
    assert git(repo, "rev-parse", "HEAD").stdout == head

    assert run("pull", "alpha", "--commit") == 0
    out = capsys.readouterr().out
    assert ("staged database/tickets.db again: git's index held an older copy than HEAD and the file "
            "(nothing to commit)") in out
    assert "committed" not in out
    assert git(repo, "status", "--porcelain").stdout == ""
    assert (repo / "other.txt").is_file()                             # pulled
    index = git(repo, "ls-files", "-s", "--", "database/tickets.db").stdout.split()[1]
    assert index == git(repo, "rev-parse", "HEAD:database/tickets.db").stdout.strip()


def test_the_git_route_of_the_stale_index_refusal_works(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    _with_remote_ahead(tmp_path, repo)
    _stale_index(tmp_path, repo)
    git(repo, "add", "database/tickets.db")                           # the route the refusal names
    assert run("pull", "alpha") == 0
    assert (repo / "other.txt").is_file()


def test_db_pull_names_a_damaged_database_once(tmp_path, yaml_isolated, capfd):
    repo = _set_up_and_commit(tmp_path, capfd)
    _with_remote_ahead(tmp_path, repo, damage_memory=True)
    capfd.readouterr()
    assert run("pull", "alpha") == 0
    seen = capfd.readouterr()
    warns = [x for x in (seen.out + seen.err).splitlines() if x.startswith("WARN simplex-db:")]
    assert len(warns) == 1 and warns[0].startswith("WARN simplex-db: database/memory.db failed its integrity check")


def test_db_pull_refuses_a_computer_not_set_up(tmp_path, yaml_isolated, capsys):
    repo = _set_up_and_commit(tmp_path, capsys)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    register(tmp_path, {"alpha": (clone, "true")})
    head = git(clone, "rev-parse", "HEAD").stdout
    _change(clone / "database" / "tickets.db")
    assert run("pull", "alpha", "--commit") == 1
    assert capsys.readouterr().err.splitlines() == [
        "ERROR simplex project db pull alpha: this computer is not set up for it (merge driver not configured; "
        "hooks pre-commit missing, post-commit missing, post-merge missing, post-checkout missing); run simplex "
        "project db setup "
        "alpha (a dry run), then again with --apply"]
    assert git(clone, "rev-parse", "HEAD").stdout == head            # nothing committed


def test_doctor_on_a_folder_that_is_no_git_repo(tmp_path, yaml_isolated, fake_repo):
    folder = tmp_path / "copy"
    folder.mkdir()
    (folder / "main.py").write_text("x\n", encoding="utf-8")
    register(tmp_path, {"alpha": (folder, "true")})
    root = fake_repo()
    (root / "projects.yaml").write_text((tmp_path / "projects.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    [res] = doctor.check_project_db_git(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, f"alpha: {folder} is not a git repo")
    assert res["remedy"] == (f"git cannot clone into a folder that is not empty: move {folder} aside, clone the "
                             f"project's repo to {folder}, copy back what the clone lacks, then simplex project db "
                             f"setup alpha (a dry run), then again with --apply")


def test_doctor_on_an_empty_folder_says_clone(tmp_path, yaml_isolated, fake_repo):
    folder = tmp_path / "empty"
    folder.mkdir()
    register(tmp_path, {"alpha": (folder, "true")})
    root = fake_repo()
    (root / "projects.yaml").write_text((tmp_path / "projects.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    [res] = doctor.check_project_db_git(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, f"alpha: {folder} is not a git repo")
    assert res["remedy"].startswith(f"clone the project's repo to {folder} (or correct its path in projects.yaml)")


def test_doctor_names_a_missing_project_folder(tmp_path, yaml_isolated, fake_repo):
    gone = tmp_path / "nowhere"
    register(tmp_path, {"alpha": (gone, "true")})
    root = fake_repo()
    (root / "projects.yaml").write_text((tmp_path / "projects.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    [res] = doctor.check_project_db_git(root)
    assert (res["level"], res["detail"]) == (doctor.WARN, f"alpha: the project folder {gone} is not there on this "
                                                          f"computer")
    assert res["remedy"].startswith(f"clone the project's repo to {gone} (or correct its path in projects.yaml), "
                                    f"then simplex project db setup alpha")
