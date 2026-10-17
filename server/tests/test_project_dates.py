"""/api/projects dates (DASH-D1-015): created_at, modified_at and dates_estimated, and the 60 s git and ticket caches.

The world is a temporary brain (conftest.tmp_brain) with three projects: `repo`, a git repository
whose commits carry fixed dates; `plain`, a folder with no git and a fixed mtime; and `gone`, a
folder that does not exist. Tickets are made with the brain's own ticket_db.create_ticket; only
their timestamps are set by hand (test rig), so the newest ticket update is a known date.
"""

import json
import os
import sqlite3
import subprocess
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import pytest

from server.routes import projects as projects_route


def epoch(iso: str) -> float:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def commit(repo: Path, name: str, when: str) -> None:
    """A commit of a new file, authored and committed at `when` (UTC ISO 8601)."""
    (repo / name).write_text(name)
    env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    for args in (["add", name], ["commit", "-q", "-m", name]):
        subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *args], cwd=repo, env=env, check=True, capture_output=True)


def set_ticket_times(tdb, target: str, tid: str, **stamps: str) -> None:
    con = sqlite3.connect(Path(tdb.get_ticket_db_path(target)))   # test rig only: known update times
    for column, value in stamps.items():
        con.execute(f"UPDATE tickets SET {column} = ? WHERE id = ?", (value, tid))
    con.commit()
    con.close()


@pytest.fixture
def dated(tmp_brain, tmp_path, monkeypatch):
    monkeypatch.setattr(projects_route, "_git_cache", {})
    monkeypatch.setattr(projects_route, "_ticket_cache", {})
    repo, plain, gone = tmp_path / "repo", tmp_path / "plain", tmp_path / "gone"
    repo.mkdir()
    plain.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          repo:
            path: {repo}
            ticket_prefix: REPO
            branch: repo-branch
          plain:
            path: {plain}
            ticket_prefix: PLAN
            branch: plain-branch
          gone:
            path: {gone}
            ticket_prefix: GONE
            branch: gone-branch
    """))
    tmp_brain.modules["project_resolver"].load_projects(refresh=True)
    tmp_brain.git(repo, "init", "-q", "-b", "main")
    commit(repo, "a", "2020-01-02T03:04:05Z")
    commit(repo, "b", "2021-06-01T00:00:00Z")
    # a later commit on another branch counts too: the newest commit on any ref
    tmp_brain.git(repo, "checkout", "-q", "-b", "side")
    commit(repo, "c", "2021-07-01T00:00:00Z")
    tmp_brain.git(repo, "checkout", "-q", "main")
    mtime = epoch("2019-05-05T05:05:05Z")
    os.utime(plain, (mtime, mtime))
    return tmp_brain, repo, plain


def get_projects(live) -> dict:
    res = live.request("GET", "/api/projects")
    assert res.status == 200
    return {p["name"]: p for p in json.loads(res.body)}


def test_dates_come_from_git_and_fall_back_to_the_folder_mtime(dated, live):
    by = get_projects(live)
    assert (by["repo"]["created_at"], by["repo"]["modified_at"], by["repo"]["dates_estimated"]) == \
        ("2020-01-02T03:04:05Z", "2021-07-01T00:00:00Z", False)
    assert (by["plain"]["created_at"], by["plain"]["modified_at"], by["plain"]["dates_estimated"]) == \
        ("2019-05-05T05:05:05Z", "2019-05-05T05:05:05Z", True)
    assert (by["gone"]["created_at"], by["gone"]["modified_at"], by["gone"]["dates_estimated"]) == (None, None, False)
    # the brain's tmp root is a repository with no commit yet: no history, so its mtime
    assert by["simplex_mind"]["dates_estimated"] is True


def test_modified_is_the_later_of_the_newest_commit_and_the_newest_ticket_update(dated, live, monkeypatch):
    tmp_brain, _, _ = dated
    clock = [1000.0]
    monkeypatch.setattr(projects_route.time, "monotonic", lambda: clock[0])
    tdb = tmp_brain.modules["tickets.ticket_db"]
    old = tdb.create_ticket(target="repo", ticket_type="task", title="older than the commits", priority="low")
    old_id = old["ticket"]["id"] if "ticket" in old else old["id"]
    set_ticket_times(tdb, "repo", old_id, created_at="2020-02-01 00:00:00", updated_at="2021-01-01 00:00:00")
    assert get_projects(live)["repo"]["modified_at"] == "2021-07-01T00:00:00Z"     # the commit is later

    new = tdb.create_ticket(target="plain", ticket_type="task", title="newer than the mtime", priority="low")
    new_id = new["ticket"]["id"] if "ticket" in new else new["id"]
    set_ticket_times(tdb, "plain", new_id, created_at="2022-03-03 00:00:00", updated_at="2022-03-03 00:00:00",
                     resolved_at="2022-04-04 10:11:12")
    mtime = epoch("2019-05-05T05:05:05Z")
    os.utime(dated[2], (mtime, mtime))   # the brain made plain/database/ for the ticket, which moved the mtime
    by = get_projects(live)
    assert by["plain"]["modified_at"] == "2022-04-04T10:11:12Z"                      # the ticket is later
    assert by["plain"]["created_at"] == "2019-05-05T05:05:05Z" and by["plain"]["dates_estimated"] is True
    set_ticket_times(tdb, "repo", old_id, updated_at="2023-08-08 08:08:08")
    clock[0] += 61                                                                  # past both 60 s caches
    assert get_projects(live)["repo"]["modified_at"] == "2023-08-08T08:08:08Z"


@pytest.mark.parametrize("failure", ["raises", "refuses"])
def test_one_projects_failing_ticket_read_leaves_the_others_and_its_git_date(dated, live, monkeypatch, failure):
    tmp_brain, _, _ = dated
    tdb = tmp_brain.modules["tickets.ticket_db"]
    for target in ("repo", "plain"):   # both have a tickets.db, so both are read
        made = tdb.create_ticket(target=target, ticket_type="task", title="t", priority="low")
        tid = made["ticket"]["id"] if "ticket" in made else made["id"]
        set_ticket_times(tdb, target, tid, created_at="2025-02-02 00:00:00", updated_at="2025-02-02 00:00:00")
    mtime = epoch("2019-05-05T05:05:05Z")
    os.utime(dated[2], (mtime, mtime))   # the brain made plain/database/, which moved the mtime
    real = projects_route.ticket_db()

    class Broken:
        def __getattr__(self, name):
            return getattr(real, name)

        def list_tickets(self, **kw):
            if kw.get("target") == "repo":
                if failure == "raises":
                    raise sqlite3.OperationalError("database is locked")
                return {"success": False, "error": "no such table: tickets"}
            return real.list_tickets(**kw)

    monkeypatch.setattr(projects_route, "ticket_db", lambda: Broken())
    by = get_projects(live)                                                         # 200, not 400 or 500
    assert by["repo"]["modified_at"] == "2021-07-01T00:00:00Z"                     # git alone
    assert by["repo"]["dates_error"] == ("database is locked" if failure == "raises" else "no such table: tickets")
    assert by["plain"]["modified_at"] == "2025-02-02T00:00:00Z" and "dates_error" not in by["plain"]
    assert set(by) == {"simplex_mind", "repo", "plain", "gone"}


def test_a_folder_inside_another_repository_has_no_history_of_its_own(dated, live):
    _, repo, _ = dated
    inner = repo / "inner"
    inner.mkdir()
    assert projects_route.git_times(inner) is None


def test_git_reads_are_cached_for_60_seconds(dated, live, monkeypatch):
    _, repo, _ = dated
    clock = [1000.0]
    monkeypatch.setattr(projects_route.time, "monotonic", lambda: clock[0])
    runs = []
    real_run = subprocess.run

    def counting_run(args, **kwargs):
        if args[:1] == ["git"] and "log" in args:   # the route's own reads, not the resolver's branch call
            runs.append(args)
        return real_run(args, **kwargs)

    monkeypatch.setattr(projects_route.subprocess, "run", counting_run)
    assert get_projects(live)["repo"]["modified_at"] == "2021-07-01T00:00:00Z"
    first = len(runs)
    assert first > 0
    commit(repo, "d", "2024-01-01T00:00:00Z")
    clock[0] += 59
    assert get_projects(live)["repo"]["modified_at"] == "2021-07-01T00:00:00Z"     # still the cached read
    assert len(runs) == first                                                       # no git call at all
    clock[0] += 2
    assert get_projects(live)["repo"]["modified_at"] == "2024-01-01T00:00:00Z"     # 61 s: read again
    assert len(runs) > first


def test_ticket_reads_are_cached_for_60_seconds(dated, live, monkeypatch):
    tmp_brain, _, _ = dated
    tdb = tmp_brain.modules["tickets.ticket_db"]
    made = tdb.create_ticket(target="repo", ticket_type="task", title="t", priority="low")
    tid = made["ticket"]["id"] if "ticket" in made else made["id"]
    set_ticket_times(tdb, "repo", tid, created_at="2025-02-02 00:00:00", updated_at="2025-02-02 00:00:00")
    clock = [1000.0]
    monkeypatch.setattr(projects_route.time, "monotonic", lambda: clock[0])
    real = projects_route.ticket_db()
    reads = []

    class Counting:
        def __getattr__(self, name):
            return getattr(real, name)

        def list_tickets(self, **kw):
            reads.append(kw.get("target"))
            return real.list_tickets(**kw)

    monkeypatch.setattr(projects_route, "ticket_db", lambda: Counting())
    assert get_projects(live)["repo"]["modified_at"] == "2025-02-02T00:00:00Z"
    assert reads.count("repo") == 1
    set_ticket_times(tdb, "repo", tid, updated_at="2026-03-03 03:03:03")
    clock[0] += 59
    assert get_projects(live)["repo"]["modified_at"] == "2025-02-02T00:00:00Z"     # still the cached read
    assert reads.count("repo") == 1                                                 # no ticket read at all
    clock[0] += 2
    assert get_projects(live)["repo"]["modified_at"] == "2026-03-03T03:03:03Z"     # 61 s: read again
    assert reads.count("repo") == 2


def test_a_failed_ticket_read_is_not_cached(dated, live, monkeypatch):
    tmp_brain, _, _ = dated
    tdb = tmp_brain.modules["tickets.ticket_db"]
    made = tdb.create_ticket(target="repo", ticket_type="task", title="t", priority="low")
    tid = made["ticket"]["id"] if "ticket" in made else made["id"]
    set_ticket_times(tdb, "repo", tid, created_at="2025-02-02 00:00:00", updated_at="2025-02-02 00:00:00")
    monkeypatch.setattr(projects_route.time, "monotonic", lambda: 1000.0)   # the clock never moves
    real = projects_route.ticket_db()
    locked = [True]

    class Flaky:
        def __getattr__(self, name):
            return getattr(real, name)

        def list_tickets(self, **kw):
            if locked[0] and kw.get("target") == "repo":
                raise sqlite3.OperationalError("database is locked")
            return real.list_tickets(**kw)

    monkeypatch.setattr(projects_route, "ticket_db", lambda: Flaky())
    assert get_projects(live)["repo"]["dates_error"] == "database is locked"
    locked[0] = False
    by = get_projects(live)                                                         # read again at once
    assert by["repo"]["modified_at"] == "2025-02-02T00:00:00Z" and "dates_error" not in by["repo"]
