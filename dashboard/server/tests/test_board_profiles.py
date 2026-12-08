"""Board filter profiles (DASH-D1-065, ruling R-D49): the routes over a temporary data/board-profiles.json.
No brain is needed: the routes read and write only the dashboard's own data folder (conftest.py live)."""

import json

import pytest

from server.routes import board_profiles as bp

EVIL = {"Origin": "http://evil.example"}


def call(live, method: str, path: str, body=None, headers: dict | None = None, token: bool = True):
    data = None if body is None else json.dumps(body).encode()
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    res = live.request(method, path, body=data, headers=hdrs, token=token)
    try:
        return res.status, json.loads(res.body)
    except json.JSONDecodeError:
        return res.status, res.text


def stored(live) -> list:
    return json.loads((live.data_dir / bp.PROFILES_FILE).read_text())


def create(live, name="Bugs", query="priority=high&type=bug", project=None) -> dict:
    status, got = call(live, "POST", "/api/board-profiles", {"name": name, "query": query, "project": project})
    assert status == 201, got
    return got


def names(live) -> list:
    status, got = call(live, "GET", "/api/board-profiles")
    assert status == 200 and "error" not in got, got
    return [p["name"] for p in got["profiles"]]


def test_no_file_lists_none_and_writes_nothing(live):
    assert call(live, "GET", "/api/board-profiles") == (200, {"profiles": []})
    assert not (live.data_dir / bp.PROFILES_FILE).exists()


def test_create_stores_the_profile_and_answers_it(live):
    got = create(live, name="  Debug alpha  ", query="q=drag&open.sort=updated", project="alpha")
    assert bp.PROFILE_ID_RE.fullmatch(got["id"])
    assert got == {"id": got["id"], "name": "Debug alpha", "query": "q=drag&open.sort=updated", "project": "alpha"}
    assert stored(live) == [got]
    without = create(live, name="Anywhere", query="", project=None)
    assert without["project"] is None and without["query"] == ""
    # project left out of the body is null
    status, got = call(live, "POST", "/api/board-profiles", {"name": "No project key", "query": "type=bug"})
    assert status == 201 and got["project"] is None


def test_list_is_sorted_by_name_case_blind(live):
    for name in ("zeta", "Alpha", "beta", "Gamma"):
        create(live, name=name)
    assert names(live) == ["Alpha", "beta", "Gamma", "zeta"]


@pytest.mark.parametrize("name", ["", "   ", "x" * (bp.NAME_MAX + 1), 7, None])
def test_a_bad_name_is_400_and_writes_nothing(live, name):
    status, got = call(live, "POST", "/api/board-profiles", {"name": name, "query": ""})
    assert status == 400 and "name" in got["error"]
    assert not (live.data_dir / bp.PROFILES_FILE).exists()


def test_a_name_of_sixty_characters_is_taken(live):
    assert create(live, name="x" * bp.NAME_MAX)["name"] == "x" * bp.NAME_MAX


def test_a_duplicate_name_is_400_case_blind(live):
    create(live, name="Bugs")
    status, got = call(live, "POST", "/api/board-profiles", {"name": " bUGS ", "query": "type=task"})
    assert (status, got) == (400, {"error": "a profile named Bugs exists already"})
    assert len(stored(live)) == 1


@pytest.mark.parametrize("query", [5, None, ["a"], {"q": "x"}])
def test_a_query_that_is_not_a_string_is_400(live, query):
    status, got = call(live, "POST", "/api/board-profiles", {"name": "N", "query": query})
    assert (status, got) == (400, {"error": "query must be a string"})


@pytest.mark.parametrize("query", ["ticket=SIMP-1", "type=bug&ticket=", "?ticket=X&q=a"])
def test_a_query_naming_ticket_is_400(live, query):
    status, got = call(live, "POST", "/api/board-profiles", {"name": "N", "query": query})
    assert status == 400 and "ticket" in got["error"]
    assert not (live.data_dir / bp.PROFILES_FILE).exists()
    # a key that merely contains the word is not the open item
    assert create(live, name="N", query="q=ticket")["query"] == "q=ticket"


@pytest.mark.parametrize("project", ["", 3, ["alpha"]])
def test_a_bad_project_is_400(live, project):
    status, got = call(live, "POST", "/api/board-profiles", {"name": "N", "query": "", "project": project})
    assert status == 400 and "project" in got["error"]


def test_an_unknown_field_or_a_body_that_is_not_an_object_is_400(live):
    assert call(live, "POST", "/api/board-profiles", {"name": "N", "query": "", "ticket": "X"}) == (
        400, {"error": "unknown field(s): ticket"})
    assert call(live, "POST", "/api/board-profiles", ["N"])[0] == 400
    p = create(live)
    assert call(live, "PATCH", f"/api/board-profiles/{p['id']}", {})[0] == 400
    assert call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"id": "other"})[0] == 400


def test_the_query_cap_is_four_kilobytes(live):
    at_cap = "q=" + "a" * (bp.QUERY_MAX - 2)
    assert create(live, name="Big", query=at_cap)["query"] == at_cap
    status, got = call(live, "POST", "/api/board-profiles", {"name": "Bigger", "query": at_cap + "a"})
    assert status == 400 and f"at most {bp.QUERY_MAX}" in got["error"]
    # counted in bytes: 2-byte characters reach the cap at half the length
    status, got = call(live, "POST", "/api/board-profiles", {"name": "Wide", "query": "q=" + "é" * (bp.QUERY_MAX // 2)})
    assert status == 400


def test_the_profile_cap_is_two_hundred(live, monkeypatch):
    live.data_dir.mkdir(parents=True, exist_ok=True)
    full = [{"id": f"bp20261018T000000-{i:06x}", "name": f"P{i}", "query": "", "project": None} for i in range(bp.PROFILES_MAX)]
    (live.data_dir / bp.PROFILES_FILE).write_text(json.dumps(full))
    status, got = call(live, "POST", "/api/board-profiles", {"name": "One more", "query": ""})
    assert status == 400 and f"at most {bp.PROFILES_MAX}" in got["error"]
    assert len(stored(live)) == bp.PROFILES_MAX
    call(live, "DELETE", f"/api/board-profiles/{full[0]['id']}")
    assert create(live, name="One more")["name"] == "One more"


def test_rename_keeps_query_and_project_and_may_change_its_own_case(live):
    p = create(live, name="Bugs", query="type=bug", project="alpha")
    other = create(live, name="Tasks", query="type=task")
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"name": "Open bugs"})
    assert (status, got) == (200, {**p, "name": "Open bugs"})
    assert call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"name": "OPEN BUGS"})[1]["name"] == "OPEN BUGS"
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"name": "tasks"})
    assert (status, got) == (400, {"error": "a profile named Tasks exists already"})
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"name": " "})
    assert status == 400
    assert {q["id"]: q["name"] for q in stored(live)} == {p["id"]: "OPEN BUGS", other["id"]: "Tasks"}


def test_update_replaces_query_and_project(live):
    p = create(live, name="Bugs", query="type=bug", project="alpha")
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"query": "type=bug&circling=yes", "project": "beta"})
    assert (status, got) == (200, {**p, "query": "type=bug&circling=yes", "project": "beta"})
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"project": None})
    assert got["project"] is None and got["query"] == "type=bug&circling=yes"
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"query": "ticket=X"})
    assert status == 400 and stored(live)[0]["query"] == "type=bug&circling=yes"
    status, got = call(live, "PATCH", f"/api/board-profiles/{p['id']}", {"query": "q=" + "a" * bp.QUERY_MAX})
    assert status == 400


def test_delete_removes_one_and_an_unknown_id_is_404(live):
    a = create(live, name="A")
    b = create(live, name="B")
    assert call(live, "DELETE", f"/api/board-profiles/{a['id']}") == (200, a)
    assert stored(live) == [b]
    assert names(live) == ["B"]
    for method, body in (("DELETE", None), ("PATCH", {"name": "X"})):
        status, got = call(live, method, f"/api/board-profiles/{a['id']}", body)
        assert (status, got) == (404, {"error": f"no profile {a['id']}"})
    assert call(live, "DELETE", "/api/board-profiles/..%2F..%2Fsettings")[0] == 404
    assert stored(live) == [b]


@pytest.mark.parametrize("content", ["[{oops", '{"profiles": []}', '[{"id": "bp1", "name": "A"}]',
                                     '[{"id": "bp20261018T000000-abcdef", "name": 5, "query": "", "project": null}]'])
def test_an_unreadable_file_is_reported_and_never_overwritten(live, content):
    live.data_dir.mkdir(parents=True, exist_ok=True)
    before = sorted(p.name for p in live.data_dir.iterdir())
    path = live.data_dir / bp.PROFILES_FILE
    path.write_text(content)
    status, got = call(live, "GET", "/api/board-profiles")
    assert status == 200 and got["profiles"] == [] and got["error"].startswith(f"{path} ")
    assert got["error"].endswith("fix it by hand or remove it; until then the Board saves no profile to it")
    for method, url, body in (("POST", "/api/board-profiles", {"name": "N", "query": ""}),
                              ("PATCH", "/api/board-profiles/bp20261018T000000-abcdef", {"name": "N"}),
                              ("DELETE", "/api/board-profiles/bp20261018T000000-abcdef", None)):
        status, answer = call(live, method, url, body)
        assert (status, answer) == (409, {"error": got["error"]}), method
    assert path.read_text() == content
    assert sorted(p.name for p in live.data_dir.iterdir()) == sorted([*before, bp.PROFILES_FILE])   # no temp file left
    # fixed by hand, it reads and saves again
    path.write_text("[]")
    assert create(live)["name"] == "Bugs"


def test_writes_need_the_token_and_pass_the_origin_check(live):
    assert call(live, "GET", "/api/board-profiles", token=False)[0] == 401
    assert call(live, "POST", "/api/board-profiles", {"name": "N", "query": ""}, token=False)[0] == 401
    assert call(live, "POST", "/api/board-profiles", {"name": "N", "query": ""}, headers=EVIL)[0] == 403
    assert not (live.data_dir / bp.PROFILES_FILE).exists()


def test_the_store_writes_only_its_own_file(live):
    live.data_dir.mkdir(parents=True, exist_ok=True)
    before = sorted(p.name for p in live.data_dir.iterdir())
    create(live)
    call(live, "PATCH", f"/api/board-profiles/{stored(live)[0]['id']}", {"name": "Renamed"})
    assert sorted(p.name for p in live.data_dir.iterdir()) == sorted([*before, bp.PROFILES_FILE])
