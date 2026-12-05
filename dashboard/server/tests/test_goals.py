"""The Goals screen's server half (DASH-D1-076): server/goals.py and GET /api/goals.

The parser and the status rule are pure functions, tested on literals (the alpaca-ship goal's section 9
is copied here as it was on 2026-11-02; the live file is never read). The finder runs real git on temp
repositories. The route runs on a temporary brain (conftest.tmp_brain) with tickets made by the brain's
own ticket_db functions.
"""

import json
import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

from server import goals

ALPACA_GOAL = textwrap.dedent("""\
    # Goal: the Ship

    ## 8. Dashboard
    - Tests: `tests/test_ship_*.py` (the sandbox world, no network) and `tests/test_dashboard_ship.py` (pattern:
      `tests/test_dashboard_system.py`); vitest beside each screen; `npm run build` rebuilds `dist/`.

    ## 9. Phases and their exit tests
    - **Phase 0, setup.** Branch and worktree; one call checks Alpaca news on our plan; Ollama and Qwen3 8B
      installed (the user); the SEC User-Agent contact chosen. Exit: each source answers once.
    - **Phase 1, the map (read only).** Universe from EDGAR; supplier links from 10-K customer notes.
      Exit: the user spot-checks 30 random links against their filings; at least 25 correct.
    - **Phase 2, the daily report.** Probes, relay, plan, the test universe, the Ship screens (read only).
      Exit: the scripted test universe drives every function and the report runs 5 days in a row on real data.
    - **Phase 3, the replay.** Customer news from April 2025 on, supplier returns 1 to 20 days after,
      against matched non-suppliers, after costs. Exit: a go or no-go decision with Dr.Q.
    - **Phase 4, approved paper trades.** Approve in the dashboard; drones trade on Alpaca paper; cargo
      ledger simulated. Exit: 60 trading days of record, measured against SPY.
    - **Phase 5, weather and automation.** Regime detection and strategy switching (minimum time per
      weapon, a cost per switch, walk-forward tests only); then the ship dispatches without approval.

    ## 10. Version 1 answers to Dr.Q's questions (defaults until Dr.Q confirms)
    1. Buy the supplier's stock, not the material.
    """)


# -- the parser

def test_the_alpaca_goal_parses_into_its_six_phases():
    got = goals.parse_goal(ALPACA_GOAL, "TBOT")
    assert got["title"] == "Goal: the Ship" and got["phases_found"] is True
    phases = got["phases"]
    assert [p["index"] for p in phases] == [0, 1, 2, 3, 4, 5]
    assert [p["title"] for p in phases] == [
        "Phase 0, setup.", "Phase 1, the map (read only).", "Phase 2, the daily report.", "Phase 3, the replay.",
        "Phase 4, approved paper trades.", "Phase 5, weather and automation."]
    assert [p["finish_line"] for p in phases] == [
        "each source answers once.",
        "the user spot-checks 30 random links against their filings; at least 25 correct.",
        "the scripted test universe drives every function and the report runs 5 days in a row on real data.",
        "a go or no-go decision with Dr.Q.",
        "60 trading days of record, measured against SPY.",
        None]
    assert [p["epic"] for p in phases] == [None] * 6
    assert phases[0]["description"] == ("Branch and worktree; one call checks Alpaca news on our plan; Ollama and "
                                        "Qwen3 8B installed (the user); the SEC User-Agent contact chosen.")
    assert phases[1]["description"] == "Universe from EDGAR; supplier links from 10-K customer notes."
    assert phases[3]["description"] == ("Customer news from April 2025 on, supplier returns 1 to 20 days after, "
                                        "against matched non-suppliers, after costs.")


def test_the_alpaca_goal_with_its_epic_ids_gives_the_same_text_and_each_epic():
    # the file as it was later on 2026-11-02: a prose line under the heading, `(TBOT-D1-0NN) ` after each title
    with_ids = ALPACA_GOAL.replace(
        "## 9. Phases and their exit tests\n",
        "## 9. Phases and their exit tests\nEach phase names its epic ticket; the work for a phase is the tickets\n")
    with_ids = re.sub(r"(- \*\*Phase (\d), [^*]+\*\* )", lambda m: f"{m.group(1)}(TBOT-D1-{55 + int(m.group(2)):03d}) ",
                      with_ids)
    plain, tied = goals.parse_goal(ALPACA_GOAL, "TBOT")["phases"], goals.parse_goal(with_ids, "TBOT")["phases"]
    assert [p["epic"] for p in tied] == [f"TBOT-D1-0{n}" for n in range(55, 61)]
    assert [{**p, "epic": None} for p in tied] == plain


def test_a_phase_with_no_exit_has_no_finish_line_and_keeps_all_its_text():
    phase = goals.parse_goal(ALPACA_GOAL, "TBOT")["phases"][5]
    assert phase["finish_line"] is None
    assert phase["description"] == ("Regime detection and strategy switching (minimum time per weapon, a cost per "
                                    "switch, walk-forward tests only); then the ship dispatches without approval.")


def test_the_epic_id_is_taken_and_removed_from_the_description():
    text = ("## Phases\n"
            "- **Phase 0, setup.** Branch and worktree (TBOT-D1-060). Exit: each source answers once.\n"
            "- **Phase 1, map.** Universe, epic TBOT-D1-061 then\n"
            "  links (OTHER-D1-001). Exit: 30 links checked.\n")
    first, second = goals.parse_goal(text, "TBOT")["phases"]
    assert first["epic"] == "TBOT-D1-060" and first["description"] == "Branch and worktree."
    assert second["epic"] == "TBOT-D1-061" and second["description"] == "Universe, epic then links (OTHER-D1-001)."
    assert second["finish_line"] == "30 links checked."
    assert goals.parse_goal(text, "OTHER")["phases"][1]["epic"] == "OTHER-D1-001"   # only the project's prefix
    assert goals.parse_goal(text, None)["phases"][0]["epic"] is None


def test_no_phases_heading_means_phases_not_found():
    got = goals.parse_goal("# A goal\n\n## Plan\n- **Phase 0, setup.** x. Exit: y.\n", "TBOT")
    assert got == {"title": "A goal", "phases_found": False, "phases": []}
    assert goals.parse_goal("no heading at all\n", "TBOT") == {"title": None, "phases_found": False, "phases": []}


def test_only_phase_bullets_of_the_first_phases_section_count():
    text = ("## 3. phases\n"
            "Intro line.\n"
            "- A note that is no phase. Exit: not one.\n"
            "  still the note\n"
            "- **Phase 0, a.** First\n"
            "  continued. Exit: done.\n"
            "  - a nested bullet joins the phase\n"
            "\n"
            "  an indented line after a blank does not\n"
            "### Sub heading\n"
            "- **Phase 1, b.** Second.\n"
            "## 4. Phases again\n"
            "- **Phase 9, c.** Not this section.\n")
    got = goals.parse_goal(text, "TBOT")
    assert got["title"] is None
    assert [p["title"] for p in got["phases"]] == ["Phase 0, a.", "Phase 1, b."]
    assert got["phases"][0]["finish_line"] == "done. - a nested bullet joins the phase"
    assert got["phases"][0]["description"] == "First continued."


# -- the finder

def git(cwd: Path, *args: str) -> str:
    res = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.name=t", "-c", "user.email=t@t",
                          "-c", "commit.gpgsign=false", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


@pytest.fixture
def repo(tmp_path) -> Path:
    root = tmp_path / "proj"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    (root / "goal.md").write_text("# Main goal\n")
    git(root, "add", "goal.md")
    git(root, "commit", "-q", "-m", "goal")
    return root


def real(path) -> str:
    return os.path.realpath(path)


def test_the_folder_and_each_worktree_give_their_own_goal_file(repo, tmp_path):
    ship = tmp_path / "proj-ship"
    git(repo, "worktree", "add", "-q", "-b", "feature/ship", str(ship))
    (ship / "goal.md").write_text("# Ship goal\n")
    loose = tmp_path / "proj-loose"
    git(repo, "worktree", "add", "-q", "--detach", str(loose))
    bare = tmp_path / "proj-nogoal"
    git(repo, "worktree", "add", "-q", "-b", "nogoal", str(bare))
    (bare / "goal.md").unlink()
    got = goals.find_goal_files(repo)
    expected = {real(ship): "feature/ship", real(loose): None}
    order = [real(line[len("worktree "):]) for line in git(repo, "worktree", "list", "--porcelain").splitlines()
             if line.startswith("worktree ") and real(line[len("worktree "):]) in expected]   # git's order
    assert [(real(g["file"]), real(g["worktree"]), g["branch"]) for g in got] == [
        (real(repo / "goal.md"), real(repo), "main"),
        *((real(Path(tree) / "goal.md"), tree, expected[tree]) for tree in order),
    ]
    assert got[0]["worktree"] == str(repo)   # the project folder as registered


def test_a_worktree_under_the_scratch_folder_is_skipped(repo):
    scratch = repo / ".work" / "DASH-D1-076" / "tryout"
    scratch.parent.mkdir(parents=True)
    git(repo, "worktree", "add", "-q", "-b", "scratch", str(scratch))
    assert (scratch / "goal.md").is_file()
    assert [g["branch"] for g in goals.find_goal_files(repo)] == ["main"]


def test_the_same_file_twice_is_listed_once(repo, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(repo)
    got = goals.find_goal_files(link)
    assert len(got) == 1 and got[0]["worktree"] == str(link) and got[0]["branch"] == "main"


@pytest.fixture
def locked(tmp_path):
    """lock(folder): the folder made unreadable (chmod 000) until the test ends."""
    if not hasattr(os, "geteuid") or os.geteuid() == 0:
        pytest.skip("needs a POSIX user that file permissions apply to")
    folders: list[Path] = []

    def lock(folder: Path) -> None:
        folder.chmod(0)
        folders.append(folder)
    yield lock
    for folder in folders:
        folder.chmod(0o755)


def test_an_unreadable_worktree_is_left_out_and_reported_never_raised(repo, tmp_path, locked):
    shut = tmp_path / "proj-shut"
    git(repo, "worktree", "add", "-q", "-b", "shut", str(shut))
    locked(shut)
    with pytest.raises(PermissionError):
        (shut / "goal.md").is_file()   # what the finder meets
    problems: list[str] = []
    assert [g["branch"] for g in goals.find_goal_files(repo, problems)] == ["main"]
    assert [p.split(": ", 1)[1].split(":")[0] for p in problems] == ["PermissionError"]
    assert problems[0].startswith(f"{real(shut)}/goal.md: ") or problems[0].startswith(f"{shut}/goal.md: ")
    assert [g["branch"] for g in goals.find_goal_files(repo)] == ["main"]   # no list given: still no raise


def test_a_folder_that_is_no_repo_gives_its_own_file_only(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert goals.find_goal_files(plain) == []
    (plain / "goal.md").write_text("# g\n")
    assert goals.find_goal_files(plain) == [{"file": str(plain / "goal.md"), "worktree": str(plain), "branch": None}]


# -- the status rule, one test per line of the contract (first match wins)

def t(status: str) -> dict:
    return {"status": status}


def test_rule_1_no_epic_id_is_no_ticket():
    assert goals.phase_status(None, [], None) == ("no_ticket", 0, 0)


def test_rule_2_an_epic_not_in_the_database_is_epic_missing():
    assert goals.phase_status(None, [], "TBOT-D1-060") == ("epic_missing", 0, 0)


def test_rule_2b_a_merged_epic_is_epic_missing_whatever_its_work():
    assert goals.phase_status(t("merged"), [t("in_progress"), t("done")], "E") == ("epic_missing", 1, 2)


def test_rule_3_a_done_epic_is_done_whatever_its_work():
    assert goals.phase_status(t("done"), [t("blocked"), t("done")], "E") == ("done", 1, 2)


def test_rule_4_a_wont_fix_epic_is_dropped():
    assert goals.phase_status(t("wont_fix"), [t("pending_user_verification")], "E") == ("dropped", 0, 1)


def test_rule_5_anything_parked_is_waiting_before_blocked():
    assert goals.phase_status(t("open"), [t("blocked"), t("pending_user_verification")], "E") == ("waiting", 0, 2)
    assert goals.phase_status(t("pending_user_verification"), [], "E")[0] == "waiting"


def test_rule_6_anything_blocked_is_blocked_before_in_progress():
    assert goals.phase_status(t("open"), [t("in_progress"), t("blocked")], "E") == ("blocked", 0, 2)
    assert goals.phase_status(t("blocked"), [t("done")], "E")[0] == "blocked"


def test_rule_7_in_progress_or_any_work_done_is_in_progress():
    assert goals.phase_status(t("in_progress"), [], "E") == ("in_progress", 0, 0)
    assert goals.phase_status(t("open"), [t("in_progress")], "E") == ("in_progress", 0, 1)
    assert goals.phase_status(t("open"), [t("done"), t("open")], "E") == ("in_progress", 1, 2)


def test_rule_8_else_not_started():
    assert goals.phase_status(t("open"), [t("open"), t("wont_fix")], "E") == ("not_started", 0, 1)
    assert goals.phase_status(t("open"), [], "E") == ("not_started", 0, 0)


# -- the route

@pytest.fixture
def world(tmp_brain, tmp_path):
    alpha, beta, gone = tmp_path / "alpha", tmp_path / "beta", tmp_path / "gone"
    alpha.mkdir()
    beta.mkdir()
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
            path: {gone}
            ticket_prefix: GONE
    """))
    pr = tmp_brain.modules["project_resolver"]
    pr.load_projects(refresh=True)
    tdb = tmp_brain.modules["tickets.ticket_db"]

    def make(**fields) -> str:
        res = tdb.create_ticket(target="alpha", **fields)
        assert res["success"], res
        return res["id"]

    def move(tid: str, status: str) -> None:
        assert tdb.update_ticket(tid, target="alpha", status=status)["success"]

    epic = make(ticket_type="feature", title="phase 0 epic", priority="high")
    low = make(ticket_type="task", title="low work", priority="low", epic=epic)
    crit = make(ticket_type="task", title="critical work", priority="critical", epic=epic)
    dropped = make(ticket_type="task", title="dropped work", priority="medium", epic=epic)
    merged = make(ticket_type="task", title="merged work", priority="medium", epic=epic)
    move(low, "done")
    move(crit, "in_progress")
    move(dropped, "wont_fix")
    assert tdb.merge_ticket(merged, crit, reason="same thing", target="alpha")["success"]
    done_epic = make(ticket_type="feature", title="phase 1 epic")
    move(done_epic, "done")
    make(ticket_type="task", title="unrelated")
    (alpha / "goal.md").write_text(textwrap.dedent(f"""\
        # Goal: alpha

        ## Phases
        - **Phase 0, build.** The work ({epic}). Exit: it runs.
        - **Phase 1, ship.** {done_epic} shipped. Exit: shipped.
        - **Phase 2, missing.** Points at ALPH-T9-999. Exit: never.
        - **Phase 3, loose.** No ticket yet.
        """))
    (beta / "goal.md").write_text("# Goal: beta\n\n## Phases\n- **Phase 0, b.** Tied to BETA-T9-001. Exit: x.\n")
    ids = {"epic": epic, "low": low, "crit": crit, "dropped": dropped, "merged": merged, "done_epic": done_epic}
    return tmp_brain, pr, alpha, beta, ids


def get(live, path: str) -> tuple[int, dict]:
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


def test_the_route_answers_the_contract_shape(world, live):
    _, pr, alpha, beta, ids = world
    status, body = get(live, "/api/goals")
    assert status == 200 and body["errors"] == []
    assert [g["project"] for g in body["goals"]] == ["alpha", "beta"]   # simplex_mind has no goal.md, gone no folder
    goal = body["goals"][0]
    assert {k: goal[k] for k in ("project", "prefix", "file", "worktree", "branch", "title", "phases_found")} == {
        "project": "alpha", "prefix": "ALPH", "file": str(alpha / "goal.md"), "worktree": str(alpha),
        "branch": None, "title": "Goal: alpha", "phases_found": True}
    build, ship, missing, loose = goal["phases"]
    assert list(build) == ["index", "title", "description", "finish_line", "epic", "epic_ticket", "status",
                           "done_count", "total_count", "work"]
    assert (build["index"], build["title"], build["description"], build["finish_line"], build["epic"]) == \
        (0, "Phase 0, build.", "The work.", "it runs.", ids["epic"])
    assert build["epic_ticket"] == {"id": ids["epic"], "title": "phase 0 epic", "status": "open", "priority": "high"}
    assert (build["status"], build["done_count"], build["total_count"]) == ("in_progress", 1, 2)
    assert [w["id"] for w in build["work"]] == [ids["crit"], ids["dropped"], ids["low"]]   # priority; merged left out
    assert set(build["work"][0]) == {"id", "title", "status", "priority", "ticket_type", "created_at", "updated_at",
                                     "findings_open"}
    assert build["work"][0]["findings_open"] == 1   # the merged ticket became a finding on it
    assert (ship["epic"], ship["status"], ship["description"], ship["work"]) == \
        (ids["done_epic"], "done", "shipped.", [])
    assert (missing["epic"], missing["epic_ticket"], missing["status"]) == ("ALPH-T9-999", None, "epic_missing")
    assert (loose["epic"], loose["epic_ticket"], loose["status"], loose["finish_line"]) == \
        (None, None, "no_ticket", None)


def test_a_project_with_no_tickets_db_is_epic_missing_and_gets_none(world, live):
    _, pr, _, beta, _ = world
    db = Path(pr.get_ticket_db_path("beta"))
    assert not db.exists()
    status, body = get(live, "/api/goals?project=beta")
    assert status == 200 and body["errors"] == []
    [goal] = body["goals"]
    [phase] = goal["phases"]
    assert (phase["epic"], phase["epic_ticket"], phase["status"], phase["work"]) == \
        ("BETA-T9-001", None, "epic_missing", [])
    assert not db.exists() and not (beta / "database").exists()


def test_the_project_filter_and_an_unknown_project(world, live):
    status, body = get(live, "/api/goals?project=alpha")
    assert status == 200 and [g["project"] for g in body["goals"]] == ["alpha"]
    assert get(live, "/api/goals?project=gone") == (200, {"goals": [], "errors": []})
    assert get(live, "/api/goals?project=nope") == (404, {"error": "unknown project 'nope'"})


def test_a_goal_that_cannot_be_read_is_an_error_and_the_others_answer(world, live):
    _, _, alpha, _, _ = world
    (alpha / "goal.md").write_bytes(b"# Goal\n\xff\xfe not text\n")
    status, body = get(live, "/api/goals")
    assert status == 200 and [g["project"] for g in body["goals"]] == ["beta"]
    [error] = body["errors"]
    assert error["project"] == "alpha" and error["error"].startswith(f"{alpha / 'goal.md'}: UnicodeDecodeError")


def test_a_byte_order_mark_does_not_hide_the_title(world, live):
    _, _, alpha, _, _ = world
    (alpha / "goal.md").write_bytes("# Goal: alpha\n\n## Phases\n- **Phase 0, a.** x. Exit: y.\n".encode("utf-8-sig"))
    status, body = get(live, "/api/goals?project=alpha")
    assert status == 200 and body["errors"] == []
    assert body["goals"][0]["title"] == "Goal: alpha" and len(body["goals"][0]["phases"]) == 1


def test_a_merged_epic_is_epic_missing_and_still_shown(world, live, tmp_brain):
    _, _, alpha, _, ids = world
    tdb = tmp_brain.modules["tickets.ticket_db"]
    old = tdb.create_ticket(target="alpha", ticket_type="feature", title="an old epic")["id"]
    assert tdb.merge_ticket(old, ids["epic"], reason="same epic", target="alpha")["success"]
    (alpha / "goal.md").write_text(f"# G\n\n## Phases\n- **Phase 0, a.** Still names {old}. Exit: y.\n")
    [phase] = get(live, "/api/goals?project=alpha")[1]["goals"][0]["phases"]
    assert (phase["epic"], phase["status"]) == (old, "epic_missing")
    assert phase["epic_ticket"] == {"id": old, "title": "an old epic", "status": "merged", "priority": "medium"}


def stat_denied(monkeypatch, *paths: Path) -> None:
    """goals._stat raises PermissionError for these paths, as a dropped mount or a chmod would, on any Python."""
    denied = {str(p) for p in paths}
    real_stat = goals._stat

    def _stat(path):
        if str(path) in denied:
            raise PermissionError(13, "Permission denied", str(path))
        return real_stat(path)
    monkeypatch.setattr(goals, "_stat", _stat)


def test_a_goal_file_that_cannot_be_looked_at_is_reported_on_any_python(tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "goal.md").write_text("# g\n")
    stat_denied(monkeypatch, plain / "goal.md")
    problems: list[str] = []
    assert goals.find_goal_files(plain, problems) == []
    assert problems == [f"{plain / 'goal.md'}: PermissionError: [Errno 13] Permission denied: '{plain / 'goal.md'}'"]


def test_the_checks_tell_absent_from_unreadable(tmp_path, monkeypatch):
    (tmp_path / "f").write_text("x")
    assert (goals.is_file(tmp_path / "f"), goals.is_dir(tmp_path / "f")) == (True, False)
    assert (goals.is_file(tmp_path), goals.is_dir(tmp_path)) == (False, True)
    assert goals.is_file(tmp_path / "none") is False and goals.is_file(tmp_path / "f" / "under-a-file") is False
    stat_denied(monkeypatch, tmp_path / "f")
    with pytest.raises(PermissionError):
        goals.is_file(tmp_path / "f")


def test_a_project_that_cannot_be_looked_at_is_an_error_and_the_others_answer(world, live, monkeypatch):
    _, _, alpha, _, _ = world
    stat_denied(monkeypatch, alpha)
    status, body = get(live, "/api/goals")
    assert status == 200 and [g["project"] for g in body["goals"]] == ["beta"]
    assert body["errors"] == [{"project": "alpha", "error": f"{alpha}: PermissionError: [Errno 13] Permission denied: "
                                                            f"'{alpha}'"}]


def test_a_tickets_db_that_cannot_be_looked_at_is_an_error_not_epic_missing(world, live, monkeypatch):
    _, pr, alpha, _, _ = world
    db = Path(pr.get_ticket_db_path("alpha"))
    assert db.is_file()
    stat_denied(monkeypatch, db)
    status, body = get(live, "/api/goals")
    assert status == 200 and [g["project"] for g in body["goals"]] == ["beta"]
    assert body["errors"] == [{"project": "alpha", "error": f"{alpha}: PermissionError: [Errno 13] Permission denied: "
                                                            f"'{db}'"}]


def test_an_unreadable_worktree_is_an_error_and_the_rest_answer(world, live, locked):
    _, _, alpha, _, _ = world
    git(alpha, "init", "-q", "-b", "main")
    git(alpha, "add", "goal.md")
    git(alpha, "commit", "-q", "-m", "goal")
    shut = alpha.parent / "alpha-shut"
    git(alpha, "worktree", "add", "-q", "-b", "shut", str(shut))
    locked(shut)
    status, body = get(live, "/api/goals")
    assert status == 200
    assert [(g["project"], g["branch"]) for g in body["goals"]] == [("alpha", "main"), ("beta", None)]
    [error] = body["errors"]
    assert error["project"] == "alpha" and "goal.md: PermissionError" in error["error"]
