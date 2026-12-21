"""The read API (DASH-D1-003) against a temporary brain: projects, tickets, checklists, memory, overview.

The world is built with the brain's own functions (ticket_db.create_ticket, memory_db.add_entry,
memory_tree.add_node/link) inside tmp_brain (conftest.py), in both memory layouts (memory_layout:
the combined file, or one store per scope); only created_at is set by hand, so the merge order has
distinct times to sort by.
"""

import json
import sqlite3
import textwrap
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import pytest

from server import paths

SECRET = "SECRET-OUTSIDE-TESTING"


@dataclass
class World:
    brain: object
    tmp: Path
    alpha: Path
    beta: Path
    gone: Path
    sha1: str
    mem: dict           # label -> memory id

    @property
    def mdb(self):
        return self.brain.modules["memory.memory_db"]


def _ticket(tdb, target: str, created_at: str, **fields) -> str:
    status = fields.pop("status", None)
    result = tdb.create_ticket(target=target, **fields)
    assert result["success"], result
    tid = result["ticket"]["id"] if "ticket" in result else result["id"]
    if status:
        assert tdb.update_ticket(tid, target=target, status=status)["success"]
    db = Path(tdb.get_ticket_db_path(target))
    con = sqlite3.connect(db)   # test rig only: distinct creation times for the merge order
    con.execute("UPDATE tickets SET created_at = ? WHERE id = ?", (created_at, tid))
    con.commit()
    con.close()
    return tid


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text))
    return path


@pytest.fixture
def world(tmp_brain, tmp_path, memory_layout) -> World:
    alpha, beta, gone = tmp_path / "alpha", tmp_path / "beta", tmp_path / "gone"
    alpha.mkdir()
    beta.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {beta}
            ticket_prefix: BETA
            branch: beta-branch
            checklists: false
          gone:
            path: {gone}
            ticket_prefix: GONE
            branch: gone-branch
    """))
    m = tmp_brain.modules
    pr, tdb, mdb, tree = m["project_resolver"], m["tickets.ticket_db"], m["memory.memory_db"], m["memory.memory_tree"]
    pr.load_projects(refresh=True)

    # tickets: alpha, beta and the brain's own database; gone has none (its folder does not exist)
    a1 = _ticket(tdb, "alpha", "2026-01-03 00:00:00", ticket_type="task", title="alpha high", priority="high")
    _ticket(tdb, "alpha", "2026-01-01 00:00:00", ticket_type="task", title="alpha low done", priority="low",
            status="done")
    _ticket(tdb, "alpha", "2026-01-04 00:00:00", ticket_type="consideration", title="alpha consideration",
            priority="medium", subject="placeholder-x", origin="agent_found")
    _ticket(tdb, "alpha", "2026-01-05 00:00:00", ticket_type="task", title="alpha parked", priority="medium",
            status="pending_user_verification")
    _ticket(tdb, "beta", "2026-01-02 00:00:00", ticket_type="task", title="beta high", priority="high")
    _ticket(tdb, "simplex_mind", "2026-01-06 00:00:00", ticket_type="task", title="brain critical",
            priority="critical")
    _ticket(tdb, "simplex_mind", "2026-01-02 00:00:00", ticket_type="task", title="brain 100% medium",
            priority="medium")
    assert tdb.append_note(a1, "HAND-OVER: piece 2 is done, P3 is next", target="alpha")["success"]
    assert tdb.add_finding(a1, "the board needs a column per status", found_by="reviewer", target="alpha")["success"]

    # alpha is a git repo: one commit under Covers since the checklist's sha
    tmp_brain.git(alpha, "init", "-q", "-b", "main")
    _write(alpha / "src" / "a.py", "x = 1\n")
    tmp_brain.git(alpha, "add", "src/a.py")
    tmp_brain.git(alpha, "commit", "-q", "-m", "one")
    sha1 = tmp_brain.git(alpha, "rev-parse", "HEAD")
    _write(alpha / "src" / "a.py", "x = 2\n")
    tmp_brain.git(alpha, "commit", "-q", "-am", "two")

    t = alpha / "testing"
    _write(t / "2026-10-15" / "01-2026-10-15_foo-manual-tests.md", f"""\
        # foo
        **Verified against:** {sha1}
        **Covers:** src/a.py
        - [ ] cites ALPH-T9-002 and ALPH-T9-001
    """)
    _write(t / "2026-10-15" / "01-2026-10-15_foo-manual-tests_reviewed.md", "# foo\n- [x] reviewed\n")
    _write(t / "2026-10-15" / "02-2026-10-15_bar-manual-tests.md", "# bar\n- [ ] ALPH-T9-001 only\n")
    _write(t / "2026-10-14" / "completed" / "01-2026-10-14_old-manual-tests.md",
           f"# old\n**Verified against:** {sha1}\n- [x] ALPH-T9-004\n")
    _write(t / "2026-10-14" / "completed" / "01-2026-10-14_old-manual-tests_reviewed.md", "# old reviewed\n")
    _write(t / "2026-10-14" / "00-REVIEW_SUMMARY.md", "summary\n")
    _write(beta / "testing" / "2026-10-15" / "01-2026-10-15_beta-manual-tests.md", "# beta\n- [ ] BETA-T9-001\n")
    # two ways out of the testing tree: a symlinked file and a symlinked day folder
    outside = _write(tmp_path / "outside" / "evil-manual-tests.md", SECRET)
    (t / "2026-10-15" / "evil-manual-tests.md").symlink_to(outside)
    _write(tmp_path / "outside_day" / "x-manual-tests.md", SECRET)
    (t / "2026-10-13").symlink_to(tmp_path / "outside_day", target_is_directory=True)

    # memory
    def add(content, entry_type, importance, scope, tags=None):
        res = mdb.add_entry(content, entry_type=entry_type, importance=importance, scope=scope, tags=tags)
        assert res["success"], res
        return res["id"] if "id" in res else res["entry"]["id"]

    mem = {
        "brain": add("The dashboard shows 100% of the brain's data", "fact", 9, "simplex_mind", ["ALPH-T9-001", "ui"]),
        "you": add("The user reads the board first, then a list", "preference", 8, "you"),
        "alpha": add("alpha_scope note about the board", "decision", 7, "alpha"),
        "beta": add("beta only memory about deployment", "fact", 5, "beta"),
        "old": add("old wording of the token rule for the server", "fact", 6, "simplex_mind"),
    }
    res = mdb.supersede_entry(mem["old"], content="new wording of the token rule for the server",
                              entry_type="fact", importance=6, scope="simplex_mind")
    assert res["success"], res
    mem["new"] = res["id"] if "id" in res else res["entry"]["id"]
    assert tree.add_node("simplex_mind/ui")["success"]
    assert tree.link(mem["brain"], "simplex_mind/ui")["success"]

    # the digest's queue files: two distiller candidates, no sweep state
    sd = m["memory.session_digest"]
    Path(sd.DISTILLER_STATE).write_text(json.dumps({"pending": [{"id": "a"}, {"id": "b"}]}))
    return World(tmp_brain, tmp_path, alpha, beta, gone, sha1, mem)


def get(live, path: str):
    res = live.request("GET", path)
    return res.status, json.loads(res.body)


# -- projects

def test_projects_lists_the_brain_first_then_by_name(world, live):
    status, body = get(live, "/api/projects")
    assert status == 200
    assert [p["name"] for p in body] == ["simplex_mind", "alpha", "beta", "gone"]
    by = {p["name"]: p for p in body}
    dates = {k: by["alpha"].pop(k) for k in ("created_at", "modified_at", "dates_estimated")}   # test_project_dates.py
    assert by["alpha"] == {"name": "alpha", "path": str(world.alpha), "prefix": "ALPH", "branch": "alpha-branch",
                           "active": True, "checklists_enabled": True, "path_exists": True}
    assert dates["dates_estimated"] is False and dates["created_at"] <= dates["modified_at"]
    assert [p["name"] for p in body if p["active"]] == ["alpha"]
    assert by["beta"]["checklists_enabled"] is False
    assert by["gone"]["path_exists"] is False
    assert by["simplex_mind"]["prefix"] == "SIMP" and by["simplex_mind"]["path"] == str(world.brain.root)


def test_projects_follow_an_edited_projects_yaml_and_a_branch_switch(world, live):
    with world.brain.projects_yaml.open("a") as f:
        f.write(f"  delta:\n    path: {world.tmp}\n    ticket_prefix: DELT\n    branch: delta-branch\n")
    world.brain.git(world.brain.root, "symbolic-ref", "HEAD", "refs/heads/beta-branch")
    _, body = get(live, "/api/projects")
    assert "delta" in [p["name"] for p in body]
    assert [p["name"] for p in body if p["active"]] == ["beta"]


# -- tickets

ALL_IN_ORDER = ["SIMP-T9-001", "BETA-T9-001", "ALPH-T9-001", "SIMP-T9-002", "ALPH-T9-003", "ALPH-T9-004",
                "ALPH-T9-002"]


def test_tickets_merge_every_project_in_the_brains_order(world, live):
    status, body = get(live, "/api/tickets")
    assert status == 200
    assert [t["id"] for t in body["tickets"]] == ALL_IN_ORDER   # priority, then oldest, across databases
    assert body["total"] == 7
    assert body["findings_summary"]["open"] == 1
    assert set(body) == {"tickets", "total", "findings_summary"}


def test_tickets_filter_by_project_status_type_and_text(world, live):
    _, body = get(live, "/api/tickets?project=alpha")
    assert [t["id"] for t in body["tickets"]] == ["ALPH-T9-001", "ALPH-T9-003", "ALPH-T9-004", "ALPH-T9-002"]
    _, body = get(live, "/api/tickets?status=open")
    assert [t["id"] for t in body["tickets"]] == ["SIMP-T9-001", "BETA-T9-001", "ALPH-T9-001", "SIMP-T9-002",
                                                  "ALPH-T9-003"]
    _, body = get(live, "/api/tickets?project=alpha&status=done")
    assert [t["id"] for t in body["tickets"]] == ["ALPH-T9-002"]
    _, body = get(live, "/api/tickets?type=consideration")
    assert [t["id"] for t in body["tickets"]] == ["ALPH-T9-003"]
    _, body = get(live, "/api/tickets?q=" + quote("100%"))
    assert [t["id"] for t in body["tickets"]] == ["SIMP-T9-002"]


def test_tickets_limit_caps_rows_but_not_the_total(world, live):
    _, body = get(live, "/api/tickets?limit=2")
    assert [t["id"] for t in body["tickets"]] == ALL_IN_ORDER[:2]
    assert body["total"] == 7


def test_tickets_refuse_bad_filters_and_unknown_projects(world, live):
    assert get(live, "/api/tickets?status=closed")[0] == 400
    assert get(live, "/api/tickets?project=alpha&status=closed")[0] == 400
    assert get(live, "/api/tickets?type=epic")[0] == 400
    assert get(live, "/api/tickets?limit=lots")[0] == 400
    assert get(live, "/api/tickets?limit=-1")[0] == 400
    status, body = get(live, "/api/tickets?project=nope")
    assert status == 404 and "nope" in body["error"]


def test_a_project_without_a_folder_is_skipped_and_never_created(world, live):
    assert get(live, "/api/tickets?project=gone") == (200, {"tickets": [], "total": 0, "findings_summary":
                                                            {"open": 0, "tickets": 0, "top": [], "closed_looking": []}})
    assert get(live, "/api/tickets/GONE-T9-001")[0] == 404
    get(live, "/api/tickets")
    get(live, "/api/overview")
    assert not world.gone.exists()


def test_a_ticket_comes_with_its_notes_and_findings(world, live):
    status, body = get(live, "/api/tickets/ALPH-T9-001")
    assert status == 200
    assert body["id"] == "ALPH-T9-001" and body["title"] == "alpha high"
    assert "HAND-OVER: piece 2 is done" in body["notes"]
    assert [(f["seq"], f["state"], f["text"]) for f in body["findings"]] == [
        (1, "open", "the board needs a column per status")]


def test_a_tickets_size_passes_through_as_the_brain_stored_it(world, live):
    """DASH-D1-079: the brain's size column (SIMP-D1-200, ticket migration v6) reaches the Board
    unchanged: "M" for a ticket created with size="M", null for an unsized one."""
    tdb = world.brain.modules["tickets.ticket_db"]
    sized = _ticket(tdb, "beta", "2026-01-07 00:00:00", ticket_type="task", title="beta sized", size="M")
    _, body = get(live, "/api/tickets?project=beta")
    by = {t["id"]: t for t in body["tickets"]}
    assert set(by) == {"BETA-T9-001", sized}
    assert by[sized]["size"] == "M"
    assert by["BETA-T9-001"]["size"] is None
    status, one = get(live, "/api/tickets/" + sized)
    assert status == 200 and one["size"] == "M"
    _, unsized = get(live, "/api/tickets/BETA-T9-001")
    assert "size" in unsized and unsized["size"] is None


def test_a_tickets_checklist_is_found_where_the_brain_accepted_it(world, live, monkeypatch):
    """R-D15: a project ticket may record a checklist that lives under the brain root (the brain's
    _validate_checklist_path tries the writer's cwd, the simplex_mind checkout, before the routed
    project). /api/tickets and /api/tickets/:id name the project whose testing tree holds the file."""
    m = world.brain.modules
    tdb = m["tickets.ticket_db"]
    root = world.brain.root
    shared = "testing/2026-10-15/01-2026-10-15_shared-manual-tests.md"
    _write(root / shared, "# shared\n- [ ] SIMP and ALPH\n")
    both = "testing/2026-10-16/01-2026-10-16_both-manual-tests.md"
    _write(root / both, "# both, brain copy\n")
    _write(world.alpha / both, "# both, alpha copy\n")
    cases = {
        "in brain": shared,                                          # cross-project shared case
        "in alpha": "testing/2026-10-15/02-2026-10-15_bar-manual-tests.md",
        "in both": both,
        "absolute": str(world.alpha / "testing/2026-10-15/02-2026-10-15_bar-manual-tests.md"),
    }
    ids = {}
    monkeypatch.chdir(root)   # brain tools run from the simplex_mind checkout, as the brain's cwd base assumes
    for label, path in cases.items():
        tid = _ticket(tdb, "alpha", "2026-02-01 00:00:00", ticket_type="task", title="checklist " + label)
        assert tdb.update_ticket(tid, target="alpha", checklist=path)["success"], label
        ids[label] = tid
    # moved under completed/ since it was recorded, and one whose file is gone: test rig, set directly
    for label, path in (("completed", "testing/2026-10-14/01-2026-10-14_old-manual-tests.md"),
                        ("missing", "testing/2026-10-15/09-2026-10-15_gone-manual-tests.md")):
        tid = _ticket(tdb, "alpha", "2026-02-01 00:00:00", ticket_type="task", title="checklist " + label)
        con = sqlite3.connect(tdb.get_ticket_db_path("alpha"))
        con.execute("UPDATE tickets SET checklist = ? WHERE id = ?", (path, tid))
        con.commit()
        con.close()
        ids[label] = tid
    monkeypatch.chdir(world.tmp)
    want = {
        "in brain": ("simplex_mind", shared),
        "in alpha": ("alpha", "testing/2026-10-15/02-2026-10-15_bar-manual-tests.md"),
        "in both": ("simplex_mind", both),                           # the brain's order: the brain root first
        "absolute": ("alpha", "testing/2026-10-15/02-2026-10-15_bar-manual-tests.md"),
        "completed": ("alpha", "testing/2026-10-14/completed/01-2026-10-14_old-manual-tests.md"),
        "missing": (None, None),
    }
    status, body = get(live, "/api/tickets?project=alpha")
    assert status == 200
    rows = {t["id"]: t for t in body["tickets"]}
    for label, tid in ids.items():
        assert (rows[tid]["checklist_project"], rows[tid]["checklist_path_rel"]) == want[label], label
        status, one = get(live, f"/api/tickets/{tid}")
        assert status == 200 and (one["checklist_project"], one["checklist_path_rel"]) == want[label], label
    no_checklist = rows["ALPH-T9-001"]
    assert (no_checklist["checklist_project"], no_checklist["checklist_path_rel"]) == (None, None)
    status, body = get(live, "/api/tickets")
    assert {t["id"]: t["checklist_project"] for t in body["tickets"]}[ids["in brain"]] == "simplex_mind"


def test_an_unknown_ticket_is_404(world, live):
    for tid in ("ALPH-T9-999", "ZZZZ-T9-001", "nonsense"):
        status, body = get(live, f"/api/tickets/{tid}")
        assert status == 404, tid
        assert tid in body["error"]


# -- checklists

def test_checklists_pending_and_completed(world, live):
    status, body = get(live, "/api/checklists")
    assert status == 200
    rows = {(r["project"], r["name"]): r for r in body}
    assert list(rows) == [
        ("alpha", "02-2026-10-15_bar-manual-tests.md"),
        ("alpha", "01-2026-10-15_foo-manual-tests.md"),
        ("alpha", "01-2026-10-14_old-manual-tests.md"),
        ("beta", "01-2026-10-15_beta-manual-tests.md"),
    ]
    assert rows["alpha", "01-2026-10-15_foo-manual-tests.md"] == {
        "project": "alpha", "name": "01-2026-10-15_foo-manual-tests.md", "date": "2026-10-15",
        "path_rel": "testing/2026-10-15/01-2026-10-15_foo-manual-tests.md", "pending": True,
        "ticket_ids": ["ALPH-T9-002", "ALPH-T9-001"], "round_ticket_ids": [],
        "verified_against": world.sha1, "commits_since": 1,
        "cites_closed": True, "reviewed_exists": True, "checklists_enabled": True,
        "machines": [], "this_machine": True}
    bar = rows["alpha", "02-2026-10-15_bar-manual-tests.md"]
    assert (bar["pending"], bar["verified_against"], bar["commits_since"], bar["cites_closed"],
            bar["reviewed_exists"]) == (True, None, None, False, False)
    old = rows["alpha", "01-2026-10-14_old-manual-tests.md"]
    assert old == {
        "project": "alpha", "name": "01-2026-10-14_old-manual-tests.md", "date": "2026-10-14",
        "path_rel": "testing/2026-10-14/completed/01-2026-10-14_old-manual-tests.md", "pending": False,
        "ticket_ids": ["ALPH-T9-004"], "round_ticket_ids": [], "verified_against": world.sha1, "commits_since": None,
        "cites_closed": None, "reviewed_exists": True, "checklists_enabled": True,
        "machines": [], "this_machine": True}
    assert SECRET not in json.dumps(body)


def test_a_project_with_checklists_off_lists_its_pending_checklist_flagged_and_counts_none(world, live):
    # DASH-D1-073: beta has `checklists: false`, alpha has no key; both have a pending checklist
    _, body = get(live, "/api/checklists")
    flags = [(r["project"], r["name"], r["pending"], r["checklists_enabled"]) for r in body]   # every row, none merged
    assert flags == [
        ("alpha", "02-2026-10-15_bar-manual-tests.md", True, True),
        ("alpha", "01-2026-10-15_foo-manual-tests.md", True, True),
        ("alpha", "01-2026-10-14_old-manual-tests.md", False, True),
        ("beta", "01-2026-10-15_beta-manual-tests.md", True, False),
    ]
    _, one = get(live, "/api/checklists?project=beta")
    assert [(r["pending"], r["checklists_enabled"]) for r in one] == [(True, False)]   # still listed, still pending
    _, overview = get(live, "/api/overview")
    counts = {p["name"]: p["pending_checklists"] for p in overview["per_project"]}
    assert (counts["alpha"], counts["beta"]) == (2, 0)


def test_other_machines_checklists_are_listed_flagged_and_left_out_of_the_overview_count(world, live):
    # DASH-D2-001: the brain's testing/ is shared, so a checklist of another machine's ticket arrives here
    t = world.alpha / "testing" / "2026-10-16"
    _write(t / "01-2026-10-16_far-manual-tests.md", """\
        # far (ALPH-D1-007)
        - [ ] step
    """)
    _write(t / "02-2026-10-16_both-manual-tests.md", """\
        # both

        Ticket ALPH-L3-002 and ALPH-T9-001 close only on your marks.
        - [ ] step
    """)
    _write(world.alpha / "testing" / "2026-10-14" / "completed" / "02-2026-10-14_mac-manual-tests.md", """\
        # mac (ALPH-L3-001)
    """)
    _, body = get(live, "/api/checklists?project=alpha")
    flags = {r["name"]: (r["pending"], r["machines"], r["this_machine"]) for r in body}
    assert flags["01-2026-10-16_far-manual-tests.md"] == (True, ["D1"], False)
    assert flags["02-2026-10-16_both-manual-tests.md"] == (True, ["L3", "T9"], True)    # one of its tickets is T9's
    assert flags["02-2026-10-14_mac-manual-tests.md"] == (False, ["L3"], False)
    assert flags["01-2026-10-15_foo-manual-tests.md"] == (True, [], True)               # names no ticket: counts here
    _, overview = get(live, "/api/overview")
    counts = {p["name"]: p["pending_checklists"] for p in overview["per_project"]}
    assert counts["alpha"] == 3        # foo, bar and both; far is D1's


def test_checklists_of_one_project(world, live):
    _, body = get(live, "/api/checklists?project=beta")
    assert [r["name"] for r in body] == ["01-2026-10-15_beta-manual-tests.md"]
    assert get(live, "/api/checklists?project=gone") == (200, [])
    assert get(live, "/api/checklists?project=nope")[0] == 404


def test_a_checklist_file_with_and_without_its_reviewed_twin(world, live):
    status, body = get(live, "/api/checklists/alpha/2026-10-15/01-2026-10-15_foo-manual-tests.md")
    assert status == 200
    assert body["project"] == "alpha"
    assert body["path_rel"] == "testing/2026-10-15/01-2026-10-15_foo-manual-tests.md"
    assert body["text"].startswith("# foo\n**Verified against:**")
    assert body["reviewed_text"] == "# foo\n- [x] reviewed\n"
    _, body = get(live, "/api/checklists/alpha/2026-10-15/02-2026-10-15_bar-manual-tests.md")
    assert body["reviewed_text"] is None
    # a completed one is found under completed/, and its twin beside it
    status, body = get(live, "/api/checklists/alpha/2026-10-14/01-2026-10-14_old-manual-tests.md")
    assert status == 200
    assert body["path_rel"] == "testing/2026-10-14/completed/01-2026-10-14_old-manual-tests.md"
    assert body["reviewed_text"] == "# old reviewed\n"
    # the twin itself opens too
    status, body = get(live, "/api/checklists/alpha/2026-10-15/01-2026-10-15_foo-manual-tests_reviewed.md")
    assert (status, body["text"], body["reviewed_text"]) == (200, "# foo\n- [x] reviewed\n", None)


def test_a_missing_checklist_or_project_is_404(world, live):
    assert get(live, "/api/checklists/alpha/2026-10-15/09-2026-10-15_none-manual-tests.md")[0] == 404
    assert get(live, "/api/checklists/alpha/2026-10-16/01-2026-10-15_foo-manual-tests.md")[0] == 404
    assert get(live, "/api/checklists/nope/2026-10-15/01-2026-10-15_foo-manual-tests.md")[0] == 404


REFUSED = [
    "/api/checklists/alpha/../01-2026-10-15_foo-manual-tests.md",                    # .. as the date
    "/api/checklists/alpha/" + quote("2026-10-15/..", safe="") + "/x-manual-tests.md",
    "/api/checklists/alpha/2026-10-15/..",                                           # .. as the name
    "/api/checklists/alpha/2026-10-15/" + quote("../../secret-manual-tests.md", safe=""),
    "/api/checklists/alpha/2026-10-15/" + quote("..", safe="") + "%2F" + "x-manual-tests.md",
    "/api/checklists/alpha/2026-10-15/" + quote("/etc/passwd", safe=""),            # absolute paths
    "/api/checklists/alpha/2026-10-15/" + quote("/tmp/outside/evil-manual-tests.md", safe=""),
    "/api/checklists/alpha/2026-10-15/evil-manual-tests.md",                         # symlink to outside
    "/api/checklists/alpha/2026-10-13/x-manual-tests.md",                            # symlinked day folder
    "/api/checklists/alpha/2026-10-15/notes.md",                                     # not checklist names
    "/api/checklists/alpha/2026-10-14/00-REVIEW_SUMMARY.md",
    "/api/checklists/alpha/2026-10-15/" + quote("x-manual-tests.md\n", safe=""),
    "/api/checklists/alpha/15-10-2026/01-2026-10-15_foo-manual-tests.md",           # not a date
]


@pytest.mark.parametrize("path", REFUSED)
def test_checklist_paths_outside_the_tree_are_refused(world, live, path):
    res = live.request("GET", path)
    assert res.status == 403, path
    assert json.loads(res.body) == {"error": "path refused"}
    assert SECRET not in res.text


def test_resolve_checklist_directly(world):
    t = world.alpha / "testing"
    assert paths.testing_root("alpha") == t
    assert paths.resolve_checklist("alpha", "2026-10-15", "01-2026-10-15_foo-manual-tests.md") == \
        (t / "2026-10-15" / "01-2026-10-15_foo-manual-tests.md").resolve()
    assert paths.resolve_checklist("alpha", "2026-10-14", "01-2026-10-14_old-manual-tests.md") == \
        (t / "2026-10-14" / "completed" / "01-2026-10-14_old-manual-tests.md").resolve()
    for date, name in [("2026-10-15", "evil-manual-tests.md"), ("2026-10-13", "x-manual-tests.md"),
                       ("..", "01-2026-10-15_foo-manual-tests.md"), ("2026-10-15", "a/../b-manual-tests.md"),
                       (str(t), "01-2026-10-15_foo-manual-tests.md")]:
        with pytest.raises(paths.PathRefused):
            paths.resolve_checklist("alpha", date, name)
    with pytest.raises(FileNotFoundError):
        paths.resolve_checklist("alpha", "2026-10-15", "nope-manual-tests.md")
    with pytest.raises(paths.UnknownProject):
        paths.testing_root("nope")


def test_a_testing_tree_outside_the_project_folder_lists_and_opens(world, live):
    """An absolute testing_dir outside the project's path: its rows carry the full path, and the
    other projects' rows still come back (the listing once raised ValueError for every project)."""
    delta, elsewhere = world.tmp / "delta", world.tmp / "elsewhere" / "testing"
    delta.mkdir()
    _write(elsewhere / "2026-10-16" / "01-2026-10-16_far-manual-tests.md", "# far\n- [ ] DELT-T9-001\n")
    with world.brain.projects_yaml.open("a") as f:
        f.write(f"  delta:\n    path: {delta}\n    ticket_prefix: DELT\n    branch: delta-branch\n"
                f"    testing_dir: {elsewhere}\n")
    status, body = get(live, "/api/checklists")
    assert status == 200
    assert [(r["project"], r["name"]) for r in body][-2:] == [("beta", "01-2026-10-15_beta-manual-tests.md"),
                                                              ("delta", "01-2026-10-16_far-manual-tests.md")]
    assert len([r for r in body if r["project"] == "alpha"]) == 3
    far = body[-1]
    full = (elsewhere / "2026-10-16" / "01-2026-10-16_far-manual-tests.md").as_posix()
    assert (far["path_rel"], far["date"], far["pending"], far["ticket_ids"]) == (full, "2026-10-16", True,
                                                                                 ["DELT-T9-001"])
    status, body = get(live, "/api/checklists/delta/2026-10-16/01-2026-10-16_far-manual-tests.md")
    assert status == 200
    assert body["path_rel"] == full and body["text"] == "# far\n- [ ] DELT-T9-001\n"


def test_the_file_route_sees_a_project_added_since_the_last_request(world, live):
    assert get(live, "/api/projects")[0] == 200            # the resolver has cached projects.yaml now
    eps = world.tmp / "eps"
    _write(eps / "testing" / "2026-10-16" / "01-2026-10-16_new-manual-tests.md", "# new\n")
    with world.brain.projects_yaml.open("a") as f:
        f.write(f"  eps:\n    path: {eps}\n    ticket_prefix: EPSI\n    branch: eps-branch\n")
    status, body = get(live, "/api/checklists/eps/2026-10-16/01-2026-10-16_new-manual-tests.md")
    assert (status, body.get("text")) == (200, "# new\n")


# -- the tmp brain itself

def test_a_closure_guard_log_lands_in_the_tmp_hooks_db(world):
    """ticket_db._log_closure_guard imports the bare `hook_state` lazily; the fixture has loaded and
    redirected it, so the denied close is logged in tmp. The row in the tmp hooks.db is the proof: a
    leak would put it in the live one instead. (The live hooks.db is not stat-compared: every live
    session's hooks write it, so such a check fails for reasons that are not this test's.)"""
    import sys
    tdb = world.brain.modules["tickets.ticket_db"]
    assert Path(sys.modules["hook_state"].DB_PATH) == world.brain.root / "database" / "hooks.db"
    result = tdb.update_ticket("ALPH-T9-001", target="alpha", status="done")   # F1 is still open
    assert not result["success"] and "F1" in result["error"]
    con = sqlite3.connect(f"file:{(world.brain.root / 'database' / 'hooks.db').as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT hook, check_name, outcome, reason FROM hook_events").fetchall()
    finally:
        con.close()
    assert ("closure_guard", "ALPH-T9-001", "denied", "findings:open") in rows


# -- memory

def ids(body) -> list:
    return [e["id"] for e in body["entries"]]


def test_memory_list_respects_the_scope(world, live, memory_layout):
    mem = world.mem
    stores = [p.name for p in world.mdb.store_files()]
    assert stores == (["you.db", "simplex_mind.db", "alpha.db", "beta.db"] if memory_layout == "split" else ["memory.db"])
    every = [mem["brain"], mem["you"], mem["alpha"], mem["new"], mem["beta"]]   # importance, then newest
    # sort=importance is the brain's own order (DASH-D1-021); the default, newest first, is tested below
    _, body = get(live, "/api/memory?sort=importance")
    assert ids(body) == every and body["total"] == 5     # every store, in the split layout
    _, body = get(live, "/api/memory?scope=*&sort=importance")
    assert ids(body) == every
    _, body = get(live, "/api/memory?scope=alpha&sort=importance")
    assert ids(body) == [mem["you"], mem["alpha"]]       # a project and you; never another project's
    _, body = get(live, "/api/memory?scope=simplex_mind&sort=importance")
    assert ids(body) == [mem["brain"], mem["you"], mem["new"]]
    # global, the name before SIMP-D1-180, reads as simplex_mind, as the brain reads it
    _, body = get(live, "/api/memory?scope=global&sort=importance")
    assert ids(body) == [mem["brain"], mem["you"], mem["new"]]
    assert ids(get(live, "/api/memory?q=the+board&scope=global")[1]) == [mem["you"]]
    _, body = get(live, "/api/memory?scope=you&sort=importance")
    assert ids(body) == [mem["you"]] and body["total"] == 1
    _, body = get(live, "/api/memory?type=decision")
    assert ids(body) == [mem["alpha"]]
    _, body = get(live, "/api/memory?limit=1&offset=1&sort=importance")
    assert ids(body) == [mem["you"]] and body["total"] == 5


def test_memory_ids_are_text_with_the_scopes_prefix(world, live):
    mem = world.mem
    assert all(isinstance(i, str) for i in mem.values())
    assert mem["brain"].startswith("SIMP-M-T9-") and mem["you"].startswith("USER-M-T9-")
    assert mem["alpha"].startswith("ALPH-M-T9-") and mem["beta"].startswith("BETA-M-T9-")
    assert {e["scope"] for e in get(live, "/api/memory")[1]["entries"]} == {"simplex_mind", "you", "alpha", "beta"}


def test_memory_entries_carry_tags_and_ticket_ids(world, live):
    _, body = get(live, "/api/memory?scope=simplex_mind&sort=importance")
    first = body["entries"][0]
    assert set(first) == {"id", "type", "importance", "scope", "content", "tags", "created_at", "updated_at",
                          "superseded_by", "ticket_ids", "source", "needs_review"}
    assert first["tags"] == ["ALPH-T9-001", "ui"]
    assert first["ticket_ids"] == ["ALPH-T9-001"]
    assert first["scope"] == "simplex_mind" and first["importance"] == 9


def test_memory_search_finds_a_like_hit_in_scope(world, live):
    mem = world.mem
    _, body = get(live, "/api/memory?q=dashboard")
    assert ids(body) == [mem["brain"]] and body["total"] == 1
    _, body = get(live, "/api/memory?q=DEPLOYMENT")                    # LIKE is case-blind for ASCII
    assert ids(body) == [mem["beta"]]
    assert ids(get(live, "/api/memory?q=deployment&scope=alpha")[1]) == []
    assert ids(get(live, "/api/memory?q=the+board&sort=importance")[1]) == [mem["you"], mem["alpha"]]   # two stores
    assert ids(get(live, "/api/memory?q=the+board&scope=you")[1]) == [mem["you"]]
    assert ids(get(live, "/api/memory?q=the+board&scope=simplex_mind")[1]) == [mem["you"]]
    assert ids(get(live, "/api/memory?q=token+rule")[1]) == [mem["new"]]   # the superseded entry is not active
    assert ids(get(live, "/api/memory?q=the&type=decision")[1]) == [mem["alpha"]]


def test_memory_search_escapes_percent_and_underscore(world, live):
    mem = world.mem
    # unescaped, `%` and `_` would match every entry
    assert ids(get(live, "/api/memory?q=" + quote("%"))[1]) == [mem["brain"]]
    assert ids(get(live, "/api/memory?q=" + quote("100%"))[1]) == [mem["brain"]]
    assert ids(get(live, "/api/memory?q=_")[1]) == [mem["alpha"]]
    assert ids(get(live, "/api/memory?q=" + quote("e_d"))[1]) == []   # unescaped, `_` would match "the dashboard"
    assert ids(get(live, "/api/memory?q=" + quote("\\"))[1]) == []


def test_memory_refuses_bad_filters(world, live):
    assert get(live, "/api/memory?type=note")[0] == 400
    assert get(live, "/api/memory?limit=x")[0] == 400
    assert get(live, "/api/memory?offset=-3")[0] == 400
    assert get(live, "/api/memory?scope=nope")[0] == 404
    assert get(live, "/api/memory?scope=auto")[0] == 404


def test_memory_entry_with_its_chain_and_tree_paths(world, live):
    mem = world.mem
    status, body = get(live, f"/api/memory/{mem['new']}")
    assert status == 200
    assert body["entry"]["id"] == mem["new"]
    assert [e["id"] for e in body["predecessors"]] == [mem["old"]]
    assert body["successors"] == [] and body["tree_paths"] == []
    assert "embedding" not in body["entry"]
    _, body = get(live, f"/api/memory/{mem['old']}")
    assert [e["id"] for e in body["successors"]] == [mem["new"]]
    assert body["entry"]["superseded_by"] == mem["new"] and body["entry"]["is_active"] == 0
    _, body = get(live, f"/api/memory/{mem['brain']}")
    assert body["tree_paths"] == ["simplex_mind/ui"]
    assert body["entry"]["ticket_ids"] == ["ALPH-T9-001"]


def test_memory_entry_by_its_text_id_in_any_case_and_by_an_old_whole_number_id(world, live):
    mem = world.mem
    store = world.mdb.locate_entry(mem["brain"])["store"]
    con = sqlite3.connect(store)   # test rig only: the id the entry had before the text ids
    con.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (mem["brain"],))
    con.commit()
    con.close()
    for raw in (mem["brain"], mem["brain"].lower(), "471", quote("#471"), quote(" #471 ")):
        status, body = get(live, "/api/memory/" + raw)
        assert status == 200 and body["entry"]["id"] == mem["brain"], raw
        assert body["tree_paths"] == ["simplex_mind/ui"], raw
    assert live.request("GET", "/api/memory/472").status == 404


def test_an_unknown_memory_id_is_404(world, live):
    for raw in ("99999", "abc", "-1", "²", "#99999", "SIMP-M-T9-999", "NOPE-M-T9-001"):
        assert live.request("GET", "/api/memory/" + quote(raw)).status == 404, raw


def _bookkeeping(mdb):
    """Every memory_access_log row and every entry's access count, from every memory file."""
    log, counts = [], []
    for path in mdb.store_files():
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            log += con.execute("SELECT * FROM memory_access_log ORDER BY id").fetchall()
            counts += con.execute("SELECT id, access_count, last_accessed FROM memory_entries ORDER BY id").fetchall()
        finally:
            con.close()
    return log, counts


def test_memory_reads_write_no_access_bookkeeping(world, live):
    """Ruling R-D3: list, search, chain and tree reads add no memory_access_log row and leave every
    access_count (and last_accessed) as it was. The world's one log row is the brain's own
    'update' row from supersede_entry(), written before any read."""
    log_before, counts_before = _bookkeeping(world.mdb)
    assert [row[2] for row in log_before] == ["update"]
    assert all(count == 0 for _, count, _ in counts_before)
    for path in ["/api/memory", "/api/memory?scope=alpha", "/api/memory?scope=simplex_mind&type=fact",
                 "/api/memory?q=dashboard", "/api/memory?q=rule&scope=simplex_mind", "/api/memory?scope=you",
                 "/api/memory?q=board", "/api/overview",
                 "/api/memory?sort=updated&dir=asc", "/api/memory?sort=importance&limit=1&offset=2",
                 "/api/memory?q=the&sort=created&dir=asc", "/api/memory?archived=1&sort=archived&dir=asc",
                 *[f"/api/memory/{i}" for i in world.mem.values()]]:
        assert live.request("GET", path).status == 200, path
    log_after, counts_after = _bookkeeping(world.mdb)
    assert log_after == log_before   # zero rows written by the reads
    assert counts_after == counts_before


# -- overview

def test_overview_counts_match_the_world(world, live):
    status, body = get(live, "/api/overview")
    assert status == 200
    assert body["per_project"] == [
        {"name": "simplex_mind", "open": 2, "awaiting_you": 0, "pending_checklists": 0},
        {"name": "alpha", "open": 1, "awaiting_you": 1, "pending_checklists": 2},   # the consideration is left out
        {"name": "beta", "open": 1, "awaiting_you": 0, "pending_checklists": 0},    # checklists: false
    ]
    assert (body["open"], body["awaiting_you"], body["pending_checklists"]) == (4, 1, 2)
    assert body["memories_active"] == 5   # every store, in the split layout
    assert body["resume_line"].startswith("RESUME: ALPH-T9-001 (alpha high), noted ")
    assert body["resume_line"].endswith("UTC: piece 2 is done, P3 is next")
    assert (body["distill_pending"], body["sweep_pending"]) == (2, 0)


def test_overview_queue_counts_unreadable_or_missing(world, live):
    sd = world.brain.modules["memory.session_digest"]
    Path(sd.SWEEP_STATE).write_text("{not json")
    Path(sd.DISTILLER_STATE).unlink()
    _, body = get(live, "/api/overview")
    assert (body["distill_pending"], body["sweep_pending"]) == (0, None)


def test_overview_has_no_resume_line_without_a_hand_over(world, live):
    world.brain.git(world.brain.root, "symbolic-ref", "HEAD", "refs/heads/beta-branch")
    assert get(live, "/api/overview")[1]["resume_line"] is None
