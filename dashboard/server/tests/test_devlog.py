"""The Devlog and Known issues screens' server half (DASH-D2-003): server/devlog.py, the build mark in
server/settings.py, GET /api/devlog and PUT /api/devlog/build.

The rules are pure functions, tested on literal ticket rows. The route runs on a temporary brain
(conftest.tmp_brain) with tickets made by the brain's own ticket_db functions.
"""

import json
import textwrap

import pytest

from server import devlog, settings

BUILD = "2026-11-16 01:46:00"


def t(tid: str, ticket_type: str, status: str, updated: str, resolved: str | None = None) -> dict:
    return {"id": tid, "title": "Title " + tid, "ticket_type": ticket_type, "status": status, "priority": "high",
            "subject": None, "origin": None, "created_at": "2026-11-15 10:00:00", "updated_at": updated,
            "resolved_at": resolved}


# runrunrun's tickets around build 8 as they were on 2026-11-17 (ids and times, titles replaced)
TICKETS = [
    t("RUN-D2-031", "bug", "done", "2026-11-17 08:01:54", "2026-11-17 08:01:54"),
    t("RUN-D2-035", "feature", "pending_user_verification", "2026-11-17 09:01:00"),
    t("RUN-D2-039", "bug", "pending_user_verification", "2026-11-17 09:01:00"),
    t("RUN-D2-040", "bug", "done", "2026-11-17 09:22:49", "2026-11-17 09:22:49"),
    t("RUN-D2-036", "bug", "done", "2026-11-17 07:26:22", "2026-11-17 07:26:22"),
    t("RUN-D2-029", "feature", "pending_user_verification", "2026-11-16 01:05:14"),   # in build 8
    t("RUN-D2-028", "task", "done", "2026-11-16 00:27:55", "2026-11-16 00:27:55"),     # a task, before the build
    t("RUN-D2-016", "task", "in_progress", "2026-11-17 09:22:59"),
    t("RUN-D2-099", "task", "done", "2026-11-17 09:00:00", "2026-11-17 09:00:00"),     # a task, after the build
    t("RUN-D2-008", "feature", "wont_fix", "2026-11-17 09:00:00", "2026-11-17 09:00:00"),
    t("RUN-D2-037", "improvement", "open", "2026-11-16 01:44:16"),
    t("RUN-D2-038", "bug", "open", "2026-11-17 08:01:49"),
    t("RUN-D2-032", "feature", "open", "2026-11-16 01:16:56"),
    t("RUN-D2-050", "bug", "blocked", "2026-11-16 01:16:56"),
    t("RUN-D2-051", "consideration", "open", "2026-11-16 01:16:56"),
]


def test_changes_since_build_8_are_the_player_facing_tickets_finished_after_it_newest_first():
    got = devlog.changes_since(TICKETS, BUILD)
    assert [c["id"] for c in got] == ["RUN-D2-040", "RUN-D2-039", "RUN-D2-035", "RUN-D2-031", "RUN-D2-036"]
    assert {c["id"]: c["state"] for c in got} == {
        "RUN-D2-040": "confirmed", "RUN-D2-039": "waiting", "RUN-D2-035": "waiting", "RUN-D2-031": "confirmed",
        "RUN-D2-036": "confirmed"}
    assert got[0]["changed_at"] == "2026-11-17 09:22:49"


def test_a_done_ticket_counts_from_its_resolved_time_not_a_later_note():
    late_note = t("X-1", "bug", "done", "2026-11-17 10:00:00", "2026-11-15 10:00:00")
    assert devlog.changes_since([late_note], BUILD) == []
    assert devlog.changed_at(late_note) == "2026-11-15 10:00:00"


def test_with_no_build_mark_every_finished_player_facing_ticket_is_a_change():
    ids = {c["id"] for c in devlog.changes_since(TICKETS, None)}
    assert ids == {"RUN-D2-031", "RUN-D2-035", "RUN-D2-039", "RUN-D2-040", "RUN-D2-036", "RUN-D2-029"}


def test_known_issues_are_unresolved_bugs_and_improvements_only():
    assert [k["id"] for k in devlog.known_issues(TICKETS)] == ["RUN-D2-037", "RUN-D2-038", "RUN-D2-050"]
    assert set(devlog.known_issues(TICKETS)[0]) == {*devlog.FIELDS, "player_line"}


def test_the_player_line_is_the_newest_player_note_with_its_lines_joined():
    notes = ("[2026-11-16 01:00:00] PLAYER: Resolution is not a drop-down.\n\n"
             "[2026-11-16 02:00:00] Built and committed abc.\n\n"
             "[2026-11-17 08:00:00] PLAYER: Resolution is now a drop-down\nin Settings > Display.\n\n"
             "[2026-11-17 09:00:00] HAND-OVER: next is the font.")
    assert devlog.player_line(notes) == "Resolution is now a drop-down in Settings > Display."
    assert devlog.player_line("[2026-11-16 01:00:00] A note that says PLAYER: inside it.") is None
    assert devlog.player_line(None) is None
    assert devlog.player_line("[2026-11-16 01:00:00] PLAYER:   ") is None
    assert devlog.row({**TICKETS[0], "notes": notes})["player_line"].startswith("Resolution is now")


# -- the build mark in data/settings.json

def test_a_build_mark_is_stored_cleared_and_a_bad_one_refused(tmp_path):
    assert settings.build_marks(tmp_path) == {}
    assert settings.save_build_mark(tmp_path, "alpha", BUILD) == {"alpha": BUILD}
    assert settings.save_build_mark(tmp_path, "beta", "2026-11-01 00:00:00") == {"alpha": BUILD, "beta": "2026-11-01 00:00:00"}
    assert settings.save_build_mark(tmp_path, "alpha", None) == {"beta": "2026-11-01 00:00:00"}
    for bad in ("2026-11-16", "yesterday", 5, "2026-13-01 00:00:00"):
        with pytest.raises(settings.BadMark):
            settings.check_build_mark(bad)
    assert settings.check_build_mark(None) is None


def test_a_stored_mark_that_is_not_a_time_reads_as_not_set(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"build_mark": {"a": "soon", "b": BUILD}, "watch_folder": "/x"}))
    assert settings.build_marks(tmp_path) == {"b": BUILD}
    settings.save_build_mark(tmp_path, "c", BUILD)
    assert json.loads((tmp_path / "settings.json").read_text())["watch_folder"] == "/x"   # other settings kept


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

    fixed = make(ticket_type="bug", title="the mouse stops turning the camera", origin="user_report")
    assert tdb.update_ticket(fixed, target="alpha", status="pending_user_verification")["success"]
    assert tdb.append_note(fixed, "PLAYER: The mouse keeps turning the camera in every race.", target="alpha")["success"]
    shipped = make(ticket_type="feature", title="new running wind")
    assert tdb.update_ticket(shipped, target="alpha", status="done")["success"]
    issue = make(ticket_type="bug", title="resolution is not a drop-down", origin="agent_found")
    make(ticket_type="task", title="ship prep")
    return tmp_brain, pr, alpha, beta, {"fixed": fixed, "shipped": shipped, "issue": issue}


def get(live, path: str) -> tuple[int, dict]:
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


def put(live, body) -> tuple[int, dict]:
    res = live.request("PUT", "/api/devlog/build", headers={"Content-Type": "application/json"},
                       body=json.dumps(body).encode())
    return res.status, json.loads(res.body)


def test_the_route_answers_every_project_and_creates_no_tickets_db(world, live):
    _, pr, _, beta, ids = world
    status, body = get(live, "/api/devlog")
    assert status == 200 and body["errors"] == []
    by = {p["project"]: p for p in body["projects"]}
    assert set(by) == {"simplex_mind", "alpha", "beta", "gone"}   # the brain's own tickets are a project too
    alpha = by["alpha"]
    assert alpha["prefix"] == "ALPH" and alpha["build_mark"] is None
    assert {c["id"]: c["state"] for c in alpha["changes"]} == {ids["fixed"]: "waiting", ids["shipped"]: "confirmed"}
    assert [k["id"] for k in alpha["known"]] == [ids["issue"]]
    lines = {c["id"]: c["player_line"] for c in alpha["changes"]}
    assert lines == {ids["fixed"]: "The mouse keeps turning the camera in every race.", ids["shipped"]: None}
    assert by["beta"]["changes"] == [] and by["beta"]["known"] == []
    assert not (beta / "database" / "tickets.db").exists()


def test_one_project_by_name_and_an_unknown_one_is_404(world, live):
    status, body = get(live, "/api/devlog?project=alpha")
    assert status == 200 and [p["project"] for p in body["projects"]] == ["alpha"]
    assert get(live, "/api/devlog?project=nope")[0] == 404


def test_a_build_mark_put_now_hides_what_finished_before_it_and_null_brings_it_back(world, live):
    status, entry = put(live, {"project": "alpha", "at": "now"})
    assert status == 200 and entry["project"] == "alpha" and entry["build_mark"]
    assert entry["changes"] == [] and len(entry["known"]) == 1
    assert settings.build_marks(live.data_dir) == {"alpha": entry["build_mark"]}
    status, entry = put(live, {"project": "alpha", "at": "2000-01-01 00:00:00"})
    assert status == 200 and len(entry["changes"]) == 2
    status, entry = put(live, {"project": "alpha", "at": None})
    assert status == 200 and entry["build_mark"] is None and settings.build_marks(live.data_dir) == {}


def test_a_bad_put_is_refused_and_writes_nothing(world, live):
    assert put(live, {"project": "alpha", "at": "tomorrow"})[0] == 400
    assert put(live, {"project": "alpha"})[0] == 400
    assert put(live, {"project": "nope", "at": "now"})[0] == 404
    assert not (live.data_dir / "settings.json").exists()
