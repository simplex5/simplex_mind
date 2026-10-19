"""Add finding on a failed checklist step (DASH-D1-009 F29, ruling R-D51): the checklist's own tickets in
the file route's finding_tickets, and POST .../finding, which adds a finding to one of them through the
brain's add_finding. Every checklist, ticket and capture is under tmp (conftest tmp_brain)."""

import json
import struct
import textwrap
import time
import zlib
from pathlib import Path
from urllib.parse import quote

import pytest

from server import captures

DAY = "2026-10-19"
NAME = "05-2026-10-19_finding-manual-tests.md"


def png() -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (captures.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\x80\x80" * 2)) + chunk(b"IEND", b""))


class World:
    """Project alpha (ALPH) with tickets ALPH-T9-001..008: 001 is named in the checklist's title, 002 records
    the checklist, 003 is only mentioned in a step, 004 (done), 005 (parked) and 007 (merged into 003) are
    named in the title, 006 records the checklist and is won't-fix, and 008 is an Issue (a bug the user
    reported) that records the checklist."""

    def __init__(self, tmp_brain, tmp_path, live):
        self.alpha = tmp_path / "alpha"
        (self.alpha / "testing" / DAY).mkdir(parents=True)
        tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
            machine: T9
            projects:
              alpha:
                path: {self.alpha}
                ticket_prefix: ALPH
                branch: alpha-branch
        """))
        tmp_brain.modules["project_resolver"].load_projects(refresh=True)
        self.live = live
        self.tdb = tmp_brain.modules["tickets.ticket_db"]
        self.ids = [self._ticket(f"ticket {n}") for n in range(1, 8)]
        got = self.tdb.create_ticket(target="alpha", ticket_type="bug", origin="user_report", title="the issue")
        self.ids.append(got["ticket"]["id"] if "ticket" in got else got["id"])
        assert self.ids == [f"ALPH-T9-00{n}" for n in range(1, 9)]
        self.text = textwrap.dedent("""\
            # Finding test — manual tests (ALPH-T9-001, ALPH-T9-004, ALPH-T9-005, ALPH-T9-007)

            Ticket ALPH-T9-001 closes only on your marks.

            ## A. Steps (ALPH-T9-001)

            - [ ] **A1. The first step, after ALPH-T9-003.**
                  Pass: it works.
            - [ ] **A2. The second step.**
                  Pass: it works too.
        """)
        self.path = self.alpha / "testing" / DAY / NAME
        self.path.write_text(self.text)
        for tid in ("ALPH-T9-002", "ALPH-T9-006", "ALPH-T9-008"):
            assert self.tdb.update_ticket(tid, target="alpha", checklist=str(self.path))["success"]
        assert self.tdb.update_ticket("ALPH-T9-004", target="alpha", status="done")["success"]
        assert self.tdb.update_ticket("ALPH-T9-005", target="alpha", status="pending_user_verification")["success"]
        assert self.tdb.update_ticket("ALPH-T9-006", target="alpha", status="wont_fix")["success"]
        assert self.tdb.merge_ticket("ALPH-T9-007", "ALPH-T9-003", reason="test", target="alpha")["success"]
        self.store = captures.CaptureStore(live.data_dir)

    def _ticket(self, title: str) -> str:
        got = self.tdb.create_ticket(target="alpha", ticket_type="task", title=title)
        return got["ticket"]["id"] if "ticket" in got else got["id"]

    def findings(self, tid: str) -> list[dict]:
        return self.tdb.get_ticket(tid, target="alpha")["ticket"]["findings"]

    def url(self, suffix: str = "", name: str = NAME, day: str = DAY) -> str:
        return f"/api/checklists/alpha/{day}/{quote(name, safe='')}{suffix}"

    def call(self, method: str, path: str, body=None):
        res = self.live.request(method, path, body=None if body is None else json.dumps(body).encode(),
                                headers={"Content-Type": "application/json"})
        return res.status, json.loads(res.body)

    def post(self, **over):
        body = {"step": "A2", "ticket": "ALPH-T9-001", "title": "The second step.", "expected": "it works too.",
                "actual": "it broke\n  with this", "capture": None, **over}
        return self.call("POST", self.url("/finding"), body)


@pytest.fixture
def world(tmp_brain, tmp_path, live) -> World:
    return World(tmp_brain, tmp_path, live)


def test_the_file_route_names_the_checklists_own_tickets_title_first_then_the_recording_ones(world):
    status, got = world.call("GET", world.url())
    assert status == 200, got
    # ALPH-T9-003 is only mentioned in a step: never one of the checklist's own tickets; done 004, won't-fix
    # 006 and merged 007 are left out (R-D52: the brain would refuse their finding); parked 005 stays
    assert got["finding_tickets"] == ["ALPH-T9-001", "ALPH-T9-005", "ALPH-T9-002", "ALPH-T9-008"]


def test_a_finding_lands_on_the_ticket_with_the_text_of_the_ruling(world):
    status, got = world.post()
    assert status == 201, got
    assert got == {"ticket": "ALPH-T9-001", "seq": 1, "warning": None, "capture": None}
    (finding,) = world.findings("ALPH-T9-001")
    assert finding["text"] == (f"Checklist {NAME}, step A2 failed: The second step. Saw: it broke with this. "
                               "Expected: it works too. Screenshot: none.")
    assert (finding["seq"], finding["state"], finding["found_by"]) == (1, "open", "user")
    # a second one is F2; a recording ticket takes one too; blank parts read none
    status, got = world.post(step="A1", ticket="ALPH-T9-002", title="The first step", expected="", actual=" ")
    assert (status, got["seq"]) == (201, 1), got
    assert world.findings("ALPH-T9-002")[0]["text"] == (f"Checklist {NAME}, step A1 failed: The first step. "
                                                       "Saw: none. Expected: none. Screenshot: none.")
    assert world.post()[1]["seq"] == 2


CANDIDATES = "ALPH-T9-001, ALPH-T9-005, ALPH-T9-002, ALPH-T9-008"


def test_a_ticket_that_is_not_one_of_the_checklists_is_400_and_writes_nothing(world):
    before = len(world.findings("ALPH-T9-003"))   # 007's merge left one there
    status, got = world.post(ticket="ALPH-T9-003")
    assert (status, got) == (400, {"error": f"ALPH-T9-003 is not one of this checklist's tickets: {CANDIDATES}"})
    assert len(world.findings("ALPH-T9-003")) == before


@pytest.mark.parametrize("closed", ["ALPH-T9-004", "ALPH-T9-006", "ALPH-T9-007"])
def test_a_done_wont_fix_or_merged_ticket_is_no_candidate_and_is_400(world, closed):
    """R-D52: named in the title (004 done, 007 merged) or recording the checklist (006 won't-fix), a closed
    ticket is no candidate, so the route refuses it as one, and nothing is written."""
    status, got = world.post(ticket=closed)
    assert (status, got) == (400, {"error": f"{closed} is not one of this checklist's tickets: {CANDIDATES}"})
    assert world.findings(closed) == []


def test_a_checklist_naming_no_ticket_is_400(world):
    name = "06-2026-10-19_plain-manual-tests.md"
    (world.alpha / "testing" / DAY / name).write_text("# Plain\n\n## A\n\n- [ ] **A1. One**\n      Pass: ok\n")
    assert world.call("GET", world.url(name=name))[1]["finding_tickets"] == []
    status, got = world.call("POST", world.url("/finding", name=name),
                             {"step": "A1", "ticket": "ALPH-T9-001", "title": "One", "expected": "ok", "actual": "", "capture": None})
    assert (status, got) == (400, {"error": "this checklist names no ticket to add the finding to"})


def test_a_brain_refusal_is_409_with_its_own_text_and_leaves_the_chosen_capture_unlinked(world, monkeypatch):
    """A ticket closed after the candidates were read: add_finding refuses, the answer is its text, and the
    chosen screenshot is not linked (review F3)."""
    shot = world.store.add(png(), "shot.png", 1760000000.0)["id"]
    refusal = "ALPH-T9-001 is done — a finding belongs to a ticket being worked."
    monkeypatch.setattr(world.tdb, "add_finding", lambda *a, **k: {"success": False, "error": refusal})
    status, got = world.post(capture=shot)
    assert (status, got) == (409, {"error": refusal})
    assert world.store.get(shot)["issue"] is None and "finding" not in world.store.get(shot)
    assert world.findings("ALPH-T9-001") == []


def test_a_parked_ticket_takes_the_finding_and_passes_the_brains_warning(world):
    status, got = world.post(ticket="ALPH-T9-005")
    assert status == 201, got
    assert got["seq"] == 1 and got["warning"].startswith("ALPH-T9-005 is parked at pending_user_verification")
    assert len(world.findings("ALPH-T9-005")) == 1


def test_the_chosen_capture_is_named_and_linked_to_the_ticket_and_the_tickets_other_links_stay(world):
    first = world.store.add(png(), "first.png", 1760000000.0)["id"]
    shot = world.store.add(png(), "shot.png", 1760000001.0)["id"]
    world.store.set_issue(first, "ALPH-T9-001")   # an earlier finding's screenshot
    status, got = world.post(capture=shot)
    assert status == 201, got
    assert got["capture"] == shot
    assert world.findings("ALPH-T9-001")[0]["text"].endswith("Screenshot: shot.png.")
    assert (world.store.get(shot)["issue"], world.store.get(shot)["finding"]) == ("ALPH-T9-001", 1)   # F1's own (R-D52)
    assert world.store.get(first)["issue"] == "ALPH-T9-001" and "finding" not in world.store.get(first)


def test_a_capture_another_issue_holds_is_409_and_nothing_is_written(world):
    shot = world.store.add(png(), "shot.png", 1760000000.0)["id"]
    world.store.set_issue(shot, "ALPH-T9-002")
    status, got = world.post(capture=shot)
    assert (status, got) == (409, {"error": "capture is attached to ALPH-T9-002"})
    assert world.findings("ALPH-T9-001") == []
    assert world.store.get(shot)["issue"] == "ALPH-T9-002"
    status, got = world.post(capture="c000000000099")
    assert (status, got) == (400, {"error": "no capture c000000000099"})
    assert world.findings("ALPH-T9-001") == []


@pytest.mark.parametrize("over", [{"step": 1}, {"capture": 5}, {"title": None}, {"extra": "x"}])
def test_a_body_of_the_wrong_shape_is_400(world, over):
    status, got = world.post(**over)
    assert status == 400 and got["error"].startswith("body must be {")


def test_a_missing_key_or_an_unknown_step_is_400(world):
    status, got = world.call("POST", world.url("/finding"), {"step": "A2", "ticket": "ALPH-T9-001"})
    assert status == 400 and got["error"].startswith("body must be {")
    status, got = world.post(step="Z9")
    assert (status, got) == (400, {"error": f"'Z9' is not a step of {NAME}"})


def test_a_completed_checklist_is_read_only_and_a_path_outside_testing_is_refused(world):
    done = world.alpha / "testing" / DAY / "completed"
    done.mkdir()
    world.path.rename(done / NAME)
    status, got = world.post()
    assert (status, got) == (403, {"error": "a completed checklist is read only"})
    assert world.findings("ALPH-T9-001") == []
    status, _ = world.call("POST", world.url("/finding", name="..%2F..%2Fsecret-manual-tests.md"),
                           {"step": "A2", "ticket": "ALPH-T9-001", "title": "", "expected": "", "actual": "", "capture": None})
    assert status in (403, 404)


def test_finding_text_keeps_every_word_on_one_line():
    from server.routes.checklist_write import finding_text
    assert finding_text("x.md", "B1", "Run it!", "line one\n\nline two.", "prints ok", "a b.png") == (
        "Checklist x.md, step B1 failed: Run it! Saw: line one line two. Expected: prints ok. Screenshot: a b.png.")


def test_the_finding_route_writes_no_file_under_testing(world):
    before = sorted(p.name for p in Path(world.alpha / "testing" / DAY).iterdir())
    assert world.post()[0] == 201
    assert sorted(p.name for p in Path(world.alpha / "testing" / DAY).iterdir()) == before


# -- a finding's screenshot on a ticket that is an Issue (review F1, ruling R-D52)

def _finding_shot(world, name: str = "failed.png", ts: float | None = None) -> str:
    shot = world.store.add(png(), name, ts if ts is not None else time.time())["id"]
    status, got = world.post(ticket="ALPH-T9-008", capture=shot)
    assert status == 201, got
    assert (world.store.get(shot)["issue"], world.store.get(shot)["finding"]) == ("ALPH-T9-008", got["seq"])
    return shot


def test_the_issues_relink_never_clears_a_findings_screenshot(world):
    shot = _finding_shot(world)
    own = world.store.add(png(), "own.png", time.time())["id"]
    # the user picks the issue's own screenshot on Issues (PATCH names capture: relink), then removes it
    for capture in (own, None):
        status, got = world.call("PATCH", "/api/issues/ALPH-T9-008", {"capture": capture})
        assert status == 200, got
        assert (world.store.get(shot)["issue"], world.store.get(shot)["finding"]) == ("ALPH-T9-008", 1)
    assert world.store.get(own)["issue"] is None   # the issue's own screenshot is relinked as before


def test_a_capture_reassigned_on_captures_stops_being_a_findings(world):
    shot = _finding_shot(world)
    status, got = world.call("PATCH", f"/api/captures/{shot}", {"issue": None})
    assert status == 200, got
    assert world.store.get(shot)["issue"] is None and "finding" not in world.store.get(shot)


def test_verifys_after_suggestion_never_offers_a_findings_screenshot(world):
    now = time.time()
    own = world.store.add(png(), "after.png", now + 10)["id"]
    world.store.set_issue(own, "ALPH-T9-008")
    _finding_shot(world, ts=now + 20)   # newer than the issue's own after shot: it would win without R-D52
    status, got = world.call("GET", "/api/issues/ALPH-T9-008/after")
    assert status == 200, got
    assert got["capture"]["id"] == own
