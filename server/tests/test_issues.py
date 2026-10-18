"""Issues (DASH-D1-009): the write-up format of server/issues.py, and the routes over the user-reported
bug tickets of a temporary brain (conftest.py tmp_brain). The world is built with the brain's own
functions; the checks of a stored ticket read it back through ticket_db.get_ticket."""

import json
import random
import struct
import textwrap
import zlib
from dataclasses import dataclass
from pathlib import Path

import pytest

from server import captures, issues
from server.routes import issues as issue_routes

EVIL = {"Origin": "http://evil.example"}


# -- the write-up format

EXAMPLE = {
    "area": "Pass panel",
    "expected": "Countdown stays on the same row as the pass name at every width from 1024px up.",
    "actual": "At 1280px the header takes the full row ...",
    "repro": ["Open the pass panel", "Resize to 1280px"],
    "capture": "c1a2b3c4d5e6f",
    "pins": [{"x": 74, "y": 16, "note": "Countdown clipped by panel edge"},
             {"x": 28.5, "y": 16, "note": "Header spans the full row"}],
    "docs": ["docs/specs/pass-panel.md"],
}


def test_the_example_is_written_in_the_packet_shape():
    text = issues.format_writeup(EXAMPLE, "/abs/path/to/data/captures/c1a2b3c4d5e6f.png")
    assert text == textwrap.dedent("""\
        Area: Pass panel

        Expected
        Countdown stays on the same row as the pass name at every width from 1024px up.

        Actual
        At 1280px the header takes the full row ...

        Repro steps
        1. Open the pass panel
        2. Resize to 1280px

        Screenshot: /abs/path/to/data/captures/c1a2b3c4d5e6f.png
          [1] at 74%, 16% - Countdown clipped by panel edge
          [2] at 28.5%, 16% - Header spans the full row

        Context
          docs/specs/pass-panel.md""")
    assert "—" not in text and "–" not in text
    assert issues.parse_writeup(text) == EXAMPLE


def test_empty_sections_are_left_out():
    w = {**issues.empty_writeup(), "actual": "only this"}
    assert issues.format_writeup(w) == "Actual\nonly this"
    assert issues.format_writeup(issues.empty_writeup()) == ""
    assert issues.parse_writeup("") == issues.empty_writeup()
    w = {**issues.empty_writeup(), "capture": "c0123456789ab"}   # a screenshot with no pins
    assert issues.format_writeup(w, "/x/c0123456789ab.webp") == "Screenshot: /x/c0123456789ab.webp"
    assert issues.parse_writeup("Screenshot: /x/c0123456789ab.webp") == w


def test_the_parser_takes_an_en_or_em_dash_in_a_pin_line_and_a_crlf_text():
    text = issues.format_writeup(EXAMPLE, "/a/c1a2b3c4d5e6f.png")
    for dash in ("–", "—"):
        assert issues.parse_writeup(text.replace("16% - ", f"16% {dash} ")) == EXAMPLE
    assert issues.parse_writeup(text.replace("\n", "\r\n") + "\r\n") == EXAMPLE


LINES = ["Expected", "Actual", "Repro steps", "Context", "Screenshot: /x/c0123456789ab.png", "Screenshot:",
         "\\Actual", "\\", "\\\\x", "Area: q", "1. a step", "  [1] at 1%, 2% - n", "  indented", "50% - done",
         "a — b", "x - y", "%", "-", "–", "plain words", "Expected ", " Actual"]
WORDS = ["alpha", "50%", "-", " - ", "—", "–", "x%y", "[1]", "at", "1.", "Context", "Actual", "a\\b"]


def _phrase(rnd: random.Random, may_be_empty: bool = False) -> str:
    n = rnd.randint(0 if may_be_empty else 1, 5)
    return " ".join(rnd.choice(WORDS) for _ in range(n)).strip() or ("" if may_be_empty else "w")


def _text(rnd: random.Random) -> str:
    if rnd.random() < 0.2:
        return ""
    lines = [rnd.choice(LINES + [""] * 3) if rnd.random() < 0.6 else _phrase(rnd, True)
             for _ in range(rnd.randint(1, 7))]
    return "\n".join(lines).strip()


def _coord(rnd: random.Random):
    return rnd.randint(0, 100) if rnd.random() < 0.5 else round(rnd.uniform(0, 100), 1)


def _writeup(rnd: random.Random) -> dict:
    capture = "c" + "".join(rnd.choice("0123456789abcdef") for _ in range(12)) if rnd.random() < 0.6 else None
    return {
        "area": _phrase(rnd, True) if rnd.random() < 0.7 else "",
        "expected": _text(rnd),
        "actual": _text(rnd),
        "repro": [rnd.choice([_phrase(rnd), "Expected", "2. x", "Screenshot: y"]) for _ in range(rnd.randint(0, 4))],
        "capture": capture,
        "pins": [{"x": _coord(rnd), "y": _coord(rnd), "note": _phrase(rnd, True)}
                 for _ in range(rnd.randint(0, 4))] if capture else [],
        "docs": [rnd.choice(["docs/a.md", "a b/c-d%.md", "Actual", "x"]) for _ in range(rnd.randint(0, 3))],
    }


def test_parse_of_format_is_the_write_up_for_many_generated_ones():
    rnd = random.Random(20261017)
    multi_line = escaped = 0
    for _ in range(3000):
        w = _writeup(rnd)
        assert issues.writeup_error(w) is None, w
        path = f"/data/captures/{w['capture']}.png" if w["capture"] and rnd.random() < 0.5 else None
        text = issues.format_writeup(w, path)
        assert issues.parse_writeup(text) == w, (w, text)
        multi_line += "\n" in w["expected"] + w["actual"]
        escaped += "\n\\" in text
    assert multi_line > 1000 and escaped > 300   # the generator does reach the hard cases


def test_a_text_not_in_the_shape_is_kept_whole_in_actual():
    for cli in ("Steps: open the panel\nThen resize it.", "Expected\nno blank line after\nActual\nx",
                "Area: x\nunder the area", "Screenshot: /home/me/Pictures/shot.png\n  [1] at 5%, 5% - n",
                "Repro steps\nfirst without a number", "Expected\nx\n\nExpected\ny", "Actual\nx\n\nExpected\ny",
                "Context", "Screenshot: /x/c0123456789ab.png\n  [1] at 200%, 5%",
                "Area: x\n\nRepro steps\n2. starts at two", "Area:  padded", "  leading spaces are trimmed"):
        w = issues.parse_writeup(cli + "\n")
        assert w == {**issues.empty_writeup(), "actual": cli.strip()}, cli
        assert issues.parse_writeup(issues.format_writeup(w)) == w


def test_writeup_error_names_what_is_wrong():
    bad = [({"area": "two\nlines"}, "area"), ({"expected": " padded"}, "expected"),
           ({"repro": [""]}, "repro"), ({"docs": ["a\nb"]}, "docs"), ({"capture": "nope"}, "capture"),
           ({"pins": [{"x": 1.25, "y": 1, "note": ""}]}, "pin 1"),
           ({"pins": [{"x": 101, "y": 1, "note": ""}]}, "pin 1"),
           ({"capture": None, "pins": [{"x": 1, "y": 1, "note": ""}]}, "pins need a screenshot")]
    for change, words in bad:
        error = issues.writeup_error({**EXAMPLE, **change})
        assert error and words in error, (change, error)
    assert issues.writeup_error(EXAMPLE) is None


# -- templates

def test_templates_default_without_a_file_and_no_file_is_written(tmp_path):
    got = issues.load_templates(tmp_path)
    assert [t["id"] for t in got] == ["fix", "investigate", "checklist", "explain"]
    assert got[1] == {"id": "investigate", "name": "Investigate only",
                      "intro": "Investigate the issue below. Do not change any files. Report the root cause, "
                               "the files involved, and a proposed fix.",
                      "outro": "Stop after the report."}
    assert not any("—" in v for t in got for v in t.values())
    assert not (tmp_path / issues.TEMPLATES_FILE).exists()


# -- the routes, over a temporary brain

def png(w: int = 2, h: int = 2, pad: int = 0) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x80" * w for _ in range(h))
    return (captures.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"") + b"\x00" * pad)


@dataclass
class World:
    tdb: object
    alpha: Path
    beta: Path
    data: Path
    live: object
    ids: dict

    def store(self) -> captures.CaptureStore:
        return captures.CaptureStore(self.data)

    def capture(self) -> str:
        return self.store().add(png(), "shot.png", 1760000000.0)["id"]

    def ticket(self, tid: str) -> dict:
        target = "alpha" if tid.startswith("ALPH") else "beta"
        got = self.tdb.get_ticket(tid, target=target)
        assert got["success"], got
        return got["ticket"]

    def call(self, method: str, path: str, body=None, headers: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        res = self.live.request(method, path, body=data, headers={"Content-Type": "application/json", **(headers or {})})
        return res.status, (json.loads(res.body) if res.body[:1] in (b"{", b"[") else res.text)


@pytest.fixture(autouse=True)
def no_cached_heads(monkeypatch):
    monkeypatch.setattr(issue_routes, "_git_cache", {})


@pytest.fixture
def world(tmp_brain, tmp_path, live) -> World:
    alpha, beta = tmp_path / "alpha", tmp_path / "beta"
    alpha.mkdir()
    beta.mkdir()
    tmp_brain.projects_yaml.write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {alpha}
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {beta}
            ticket_prefix: BETA
            branch: beta-branch
    """))
    m = tmp_brain.modules
    m["project_resolver"].load_projects(refresh=True)
    tdb = m["tickets.ticket_db"]
    tmp_brain.git(alpha, "init", "-q", "-b", "feat/pass-panel")
    (alpha / "docs").mkdir()
    (alpha / "docs" / "spec.md").write_text("spec\n")
    tmp_brain.git(alpha, "add", "docs/spec.md")
    tmp_brain.git(alpha, "commit", "-q", "-m", "one")

    def make(target, **fields):
        res = tdb.create_ticket(target=target, **fields)
        assert res["success"], res
        return res["id"]

    ids = {
        "cli": make("alpha", ticket_type="bug", origin="user_report", title="cli bug", priority="low",
                    description="Steps: open the panel\nThen resize it."),
        "agent": make("alpha", ticket_type="bug", origin="agent_found", title="agent bug"),
        "task": make("alpha", ticket_type="task", title="a task"),
        "child": make("alpha", ticket_type="bug", origin="user_report", title="merged bug"),
        "beta": make("beta", ticket_type="bug", origin="user_report", title="beta bug", priority="critical"),
    }
    assert tdb.merge_ticket(ids["child"], ids["cli"], reason="same thing", target="alpha")["success"]
    return World(tdb, alpha, beta, live.data_dir, live, ids)


def create(world: World, **over):
    body = {"project": "alpha", "title": "Pass panel clips", "severity": "major", "area": "Pass panel",
            "expected": "Stays on one row.", "actual": "Wraps at 1280px.", "repro": ["Open it", "Resize"],
            "docs": ["docs/spec.md"], **over}
    return world.call("POST", "/api/issues", body)


def test_create_makes_a_user_reported_bug_ticket_with_the_write_up(world):
    cid = world.capture()
    status, issue = create(world, capture=cid, pins=[{"x": 74.04, "y": 16, "note": " clipped "}])
    assert status == 201, issue
    t = world.ticket(issue["id"])
    assert (t["ticket_type"], t["origin"], t["priority"], t["title"]) == ("bug", "user_report", "high", "Pass panel clips")
    assert t["how_discovered"] == "reported by the user in the dashboard"
    path = world.store().get(cid)["path"]
    assert t["description"] == ("Area: Pass panel\n\nExpected\nStays on one row.\n\nActual\nWraps at 1280px.\n\n"
                                f"Repro steps\n1. Open it\n2. Resize\n\nScreenshot: {path}\n  [1] at 74%, 16% - clipped\n\n"
                                "Context\n  docs/spec.md")
    assert issue["pins"] == [{"x": 74, "y": 16, "note": "clipped"}]
    assert issue["capture"] == cid and issue["capture_path"] == path
    assert (issue["severity"], issue["priority"], issue["status"], issue["project"]) == ("major", "high", "open", "alpha")
    assert world.store().get(cid)["issue"] == issue["id"]
    assert world.call("GET", f"/api/issues/{issue['id']}") == (200, issue)


def test_create_refuses_a_blank_title_an_unknown_project_or_severity(world):
    assert create(world, title="  ")[0] == 400
    assert create(world, severity="huge")[0] == 400
    assert create(world, project="nope")[0] == 404
    assert create(world, extra=1)[0] == 400
    assert create(world, pins=[{"x": 1, "y": 1}])[0] == 400          # pins without a screenshot
    assert create(world, area="two\nlines")[0] == 400
    before = world.tdb.list_tickets(target="alpha", show_all=True, limit=0)["total"]
    assert before == 3   # nothing was created by the refusals (cli, agent, task; the merged one hidden)


@pytest.mark.parametrize("severity,priority", list(issue_routes.SEVERITY_TO_PRIORITY.items()))
def test_severity_maps_to_priority_and_back(world, severity, priority):
    status, issue = create(world, severity=severity)
    assert status == 201 and world.ticket(issue["id"])["priority"] == priority
    other = next(s for s in issue_routes.SEVERITY_TO_PRIORITY if s != severity)
    assert world.call("PATCH", f"/api/issues/{issue['id']}", {"severity": other})[1]["severity"] == other
    assert world.call("PATCH", f"/api/issues/{issue['id']}", {"severity": severity})[0] == 200
    assert world.ticket(issue["id"])["priority"] == priority
    tid = world.tdb.create_ticket(target="alpha", ticket_type="bug", origin="user_report", title="t",
                                  priority=priority)["id"]
    assert world.call("GET", f"/api/issues/{tid}")[1]["severity"] == severity


def test_a_patch_of_one_field_keeps_the_others(world):
    _, issue = create(world, capture=world.capture(), pins=[{"x": 1, "y": 2, "note": "a"}])
    status, after = world.call("PATCH", f"/api/issues/{issue['id']}", {"expected": "Line one\n\nActual\nline three"})
    assert status == 200, after
    assert after["expected"] == "Line one\n\nActual\nline three"
    for key in ("title", "severity", "area", "actual", "repro", "capture", "pins", "docs"):
        assert after[key] == issue[key], key
    assert "\n\\Actual\n" in world.ticket(issue["id"])["description"]
    status, again = world.call("PATCH", f"/api/issues/{issue['id']}", {"title": "  New title "})
    assert status == 200 and again["title"] == "New title" and again["expected"] == after["expected"]


def test_a_cli_ticket_opens_in_actual_and_a_save_writes_the_shape(world):
    tid = world.ids["cli"]
    status, issue = world.call("GET", f"/api/issues/{tid}")
    assert status == 200 and issue["actual"] == "Steps: open the panel\nThen resize it." and issue["expected"] == ""
    world.call("PATCH", f"/api/issues/{tid}", {"title": "renamed"})
    assert world.ticket(tid)["description"] == "Steps: open the panel\nThen resize it."   # no write-up field sent
    assert world.call("PATCH", f"/api/issues/{tid}", {"area": "Panel"})[0] == 200
    assert world.ticket(tid)["description"] == "Area: Panel\n\nActual\nSteps: open the panel\nThen resize it."


def test_editor_statuses_pass_through(world):
    _, issue = create(world)
    for status in ("in_progress", "blocked", "open"):
        code, got = world.call("PATCH", f"/api/issues/{issue['id']}", {"status": status})
        assert code == 200 and got["status"] == status and world.ticket(issue["id"])["status"] == status


def test_wont_fix_needs_a_reason_and_keeps_it_in_the_notes(world):
    _, issue = create(world)
    url = f"/api/issues/{issue['id']}"
    assert world.call("PATCH", url, {"status": "wont_fix"})[0] == 400
    assert world.call("PATCH", url, {"status": "wont_fix", "reason": "   "})[0] == 400
    assert world.call("PATCH", url, {"reason": "why"})[0] == 400
    assert world.ticket(issue["id"])["status"] == "open"
    code, got = world.call("PATCH", url, {"status": "wont_fix", "reason": " Works as designed "})
    assert code == 200 and got["status"] == "wont_fix"
    assert ('CLOSURE CONFIRMED BY USER (verbatim): "Works as designed (Won\'t fix, set by the user in the dashboard)"'
            in world.ticket(issue["id"])["notes"])
    assert got["notes"] == world.ticket(issue["id"])["notes"]


def test_done_and_pending_user_verification_are_refused(world):
    _, issue = create(world)
    code, got = world.call("PATCH", f"/api/issues/{issue['id']}", {"status": "done"})
    assert code == 400 and "done is set by Verify" in got["error"]
    assert world.call("PATCH", f"/api/issues/{issue['id']}", {"status": "pending_user_verification"})[0] == 400
    assert world.call("PATCH", f"/api/issues/{issue['id']}", {"status": "merged"})[0] == 400
    assert world.ticket(issue["id"])["status"] == "open"


def test_a_closure_guard_refusal_is_409_with_the_brains_text_and_changes_nothing(world):
    _, issue = create(world)
    assert world.tdb.add_finding(issue["id"], "still clips at 1100px", target="alpha")["success"]
    code, got = world.call("PATCH", f"/api/issues/{issue['id']}",
                           {"status": "wont_fix", "reason": "no", "title": "changed", "actual": "changed"})
    assert code == 409 and got["error"].startswith("[closure-guard]") and "F1" in got["error"]
    t = world.ticket(issue["id"])
    assert (t["status"], t["title"]) == ("open", "Pass panel clips") and "Wraps at 1280px." in t["description"]


def test_a_new_capture_is_linked_and_the_old_one_cleared(world):
    c1, c2, c3 = world.capture(), world.capture(), world.capture()
    _, issue = create(world, capture=c1)
    tid = issue["id"]
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"capture": c2})
    assert code == 200 and got["capture"] == c2
    assert world.store().get(c1)["issue"] is None and world.store().get(c2)["issue"] == tid
    world.store().set_issue(c2, "ALPH-T9-999")   # the capture was given to another issue since
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": c3})[0] == 200
    assert world.store().get(c2)["issue"] == "ALPH-T9-999" and world.store().get(c3)["issue"] == tid
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": None})[1]["capture"] is None
    assert world.store().get(c3)["issue"] is None


def test_a_capture_that_does_not_exist_is_400(world):
    _, issue = create(world)
    for bad in ("c0123456789ab", "../etc", 7):
        code, got = world.call("PATCH", f"/api/issues/{issue['id']}", {"capture": bad})
        assert code == 400 and "no such capture" in got["error"], bad
    assert create(world, capture="c0123456789ab")[0] == 400


def test_docs_must_be_files_inside_the_project_folder(world, tmp_path):
    (tmp_path / "outside.md").write_text("secret")
    (world.alpha / "docs" / "link.md").symlink_to(tmp_path / "outside.md")
    _, issue = create(world)
    url = f"/api/issues/{issue['id']}"
    for bad in ("../outside.md", "docs/../../outside.md", "docs/link.md", str(world.alpha / "docs" / "spec.md"),
                "docs/missing.md", "docs"):
        code, got = world.call("PATCH", url, {"docs": [bad]})
        assert code == 400 and bad in got["error"], bad
    assert world.call("PATCH", url, {"docs": ["docs/spec.md", " ", "docs/../docs/spec.md"]})[1]["docs"] == [
        "docs/spec.md", "docs/../docs/spec.md"]


def test_the_list_holds_only_user_reported_bugs_and_no_merged_ones(world):
    _, made = create(world)
    code, body = world.call("GET", "/api/issues")
    assert code == 200
    assert [i["id"] for i in body["issues"]] == [world.ids["beta"], made["id"], world.ids["cli"]]   # critical, high, low
    # the tmp brain root is a git repo with no commit yet: git cannot name HEAD, so both are null
    assert {(p["name"], p["branch"]) for p in body["projects"]} == {
        ("simplex_mind", None), ("alpha", "feat/pass-panel"), ("beta", None)}
    alpha_head = next(p for p in body["projects"] if p["name"] == "alpha")
    assert alpha_head["commit"] and len(alpha_head["commit"]) >= 7
    assert next(p for p in body["projects"] if p["name"] == "beta")["commit"] is None   # not a git repo
    code, body = world.call("GET", "/api/issues?project=alpha")
    assert [i["id"] for i in body["issues"]] == [made["id"], world.ids["cli"]]
    assert [p["name"] for p in body["projects"]] == ["alpha"]
    assert body["issues"][0] == world.call("GET", f"/api/issues/{made['id']}")[1]
    assert world.call("GET", "/api/issues?project=nope")[0] == 404


def test_a_ticket_that_is_not_an_issue_is_404(world):
    for key in ("agent", "task", "child"):
        tid = world.ids[key]
        assert world.call("GET", f"/api/issues/{tid}")[0] == 404, key
        assert world.call("PATCH", f"/api/issues/{tid}", {"title": "x"})[0] == 404, key
    assert world.ticket(world.ids["agent"])["title"] == "agent bug"
    assert world.call("GET", "/api/issues/NOPE-T9-001")[0] == 404


def drawn_for(world: World, tid: str) -> dict:
    """The X-Pinned-For header for the issue as it is now: what a browser drawing it would send."""
    issue = world.call("GET", f"/api/issues/{tid}")[1]
    return {"X-Pinned-For": f"{issue['capture']}:{issue['pins_fingerprint']}"}


def test_the_pinned_image_is_written_and_shown(world):
    _, issue = create(world, capture=world.capture(), pins=[{"x": 10, "y": 20, "note": "here"}])
    url = f"/api/issues/{issue['id']}/pinned-image"
    data = png(30, 20)
    res = world.live.request("PUT", url, body=data, headers={"Content-Type": "image/png", **drawn_for(world, issue["id"])})
    assert res.status == 200, res.text
    path = Path(json.loads(res.body)["path"])
    assert path == (world.data / "issues" / f"{issue['id']}-pins.png").resolve() and path.read_bytes() == data
    assert world.call("GET", f"/api/issues/{issue['id']}")[1]["pinned_image_path"] == str(path)
    # beside it, what it was drawn for; no temp file stays
    assert sorted(p.name for p in path.parent.iterdir()) == sorted([path.name, f"{issue['id']}-pins.for"])
    assert (path.parent / f"{issue['id']}-pins.for").read_text() == drawn_for(world, issue["id"])["X-Pinned-For"]


def test_a_write_up_changed_outside_the_dashboard_drops_the_stale_pinned_copy_from_the_answer(world):
    """DASH-D1-009 F23: the CLI edits the description (the pins, or the Screenshot line); the old
    pinned file stays on disk, but the issue no longer names it, so the packet never shows it."""
    c1, c2 = world.capture(), world.capture()
    _, issue = create(world, capture=c1, pins=[{"x": 10, "y": 20, "note": "here"}])
    tid = issue["id"]
    image = world.data / "issues" / f"{tid}-pins.png"
    assert world.live.request("PUT", f"/api/issues/{tid}/pinned-image", body=png(), headers=drawn_for(world, tid)).status == 200

    def cli_edit(**change):
        w = {**issues.parse_writeup(world.ticket(tid)["description"]), **change}
        capture = world.store().get(w["capture"]) if w["capture"] else None
        description = issues.format_writeup(w, capture["path"] if capture else None)
        assert world.tdb.update_ticket(tid, target="alpha", description=description)["success"]

    def shown():
        listed = next(i for i in world.call("GET", "/api/issues")[1]["issues"] if i["id"] == tid)
        detail = world.call("GET", f"/api/issues/{tid}")[1]
        assert listed["pinned_image_path"] == detail["pinned_image_path"]
        return detail["pinned_image_path"]

    assert shown() == str(image.resolve())
    for change in ({"pins": [{"x": 50, "y": 20, "note": "here"}]}, {"pins": [{"x": 10, "y": 20, "note": "moved"}]},
                   {"capture": c2}):
        cli_edit(capture=c1, pins=[{"x": 10, "y": 20, "note": "here"}])
        assert shown() == str(image.resolve()), change                            # back to what it was drawn for
        cli_edit(**change)
        assert image.is_file() and shown() is None, change                         # on disk, not in the answer
    # a fresh upload for the write-up as it is now is shown again
    assert world.live.request("PUT", f"/api/issues/{tid}/pinned-image", body=png(), headers=drawn_for(world, tid)).status == 200
    assert shown() == str(image.resolve())


def test_a_pinned_image_without_its_drawn_for_file_is_not_shown(world):
    _, issue = create(world, capture=world.capture(), pins=[{"x": 10, "y": 20, "note": "here"}])
    tid = issue["id"]
    assert world.live.request("PUT", f"/api/issues/{tid}/pinned-image", body=png(), headers=drawn_for(world, tid)).status == 200
    (world.data / "issues" / f"{tid}-pins.for").unlink()                           # an image from before the file existed
    assert world.call("GET", f"/api/issues/{tid}")[1]["pinned_image_path"] is None


def test_the_pinned_image_refuses_other_types_size_and_tickets(world):
    _, issue = create(world)
    url = f"/api/issues/{issue['id']}/pinned-image"
    jpeg = b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" \
        + b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 2, 2, 3) + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9"
    for bad in (jpeg, b"hello, not an image"):
        assert world.live.request("PUT", url, body=bad).status == 415
    assert world.live.request("PUT", url, body=png(pad=captures.MAX_BYTES)).status == 413
    assert world.live.request("PUT", f"/api/issues/{world.ids['task']}/pinned-image", body=png()).status == 404
    assert world.live.request("PUT", "/api/issues/ALPH-T9-999/pinned-image", body=png()).status == 404
    assert not (world.data / "issues").exists()


def test_templates_route_default_custom_and_broken(world):
    code, got = world.call("GET", "/api/templates")
    assert code == 200 and [t["id"] for t in got] == ["fix", "investigate", "checklist", "explain"]
    assert not (world.data / "templates.json").exists()
    world.data.mkdir(parents=True, exist_ok=True)
    (world.data / "templates.json").write_text(json.dumps([{"id": "mine", "name": "Mine", "intro": "i", "outro": ""}]))
    assert world.call("GET", "/api/templates") == (200, [{"id": "mine", "name": "Mine", "intro": "i", "outro": ""}])
    for broken in ("not json", json.dumps({"id": "x"}), json.dumps([{"id": "x", "name": "X", "intro": "i"}]),
                   json.dumps([{"id": "", "name": "X", "intro": "i", "outro": ""}])):
        (world.data / "templates.json").write_text(broken)
        code, got = world.call("GET", "/api/templates")
        assert code == 500 and str(world.data / "templates.json") in got["error"], broken


def test_writes_need_the_origin_and_every_route_the_token(world):
    _, issue = create(world)
    tid = issue["id"]
    assert world.call("POST", "/api/issues", {"project": "alpha", "title": "t", "severity": "minor"}, EVIL)[0] == 403
    assert world.call("PATCH", f"/api/issues/{tid}", {"title": "evil"}, EVIL)[0] == 403
    assert world.live.request("PUT", f"/api/issues/{tid}/pinned-image", body=png(), headers=EVIL).status == 403
    assert world.ticket(tid)["title"] == "Pass panel clips"
    assert not (world.data / "issues").exists()
    for method, path in (("GET", "/api/issues"), ("GET", f"/api/issues/{tid}"), ("GET", "/api/templates"),
                         ("PATCH", f"/api/issues/{tid}")):
        assert world.live.request(method, path, token=False).status == 401
    ok = {"Origin": f"http://127.0.0.1:{world.live.port}"}
    assert world.call("PATCH", f"/api/issues/{tid}", {"title": "fine"}, ok)[0] == 200


# -- fix round 1

def test_an_unchanged_status_is_accepted_whatever_it_is(world):
    _, issue = create(world)
    tid = issue["id"]
    url = f"/api/issues/{tid}"
    assert world.tdb.update_ticket(tid, target="alpha", status="pending_user_verification")["success"]
    code, got = world.call("PATCH", url, {"status": "pending_user_verification", "title": "edited while parked"})
    assert code == 200 and got["title"] == "edited while parked" and got["status"] == "pending_user_verification"
    assert world.call("PATCH", url, {"status": "pending_user_verification", "reason": "x"})[0] == 400
    assert world.call("PATCH", url, {"status": "done"})[0] == 400                 # a change is still refused
    assert world.tdb.update_ticket(tid, target="alpha", status="done", user_confirmed="it works")["success"]
    code, got = world.call("PATCH", url, {"status": "done", "actual": "edited when done"})
    assert code == 200 and got["actual"] == "edited when done" and got["status"] == "done"
    assert world.call("PATCH", url, {"status": "open"})[0] == 200
    assert world.call("PATCH", url, {"status": "wont_fix", "reason": "nope"})[0] == 200
    notes = world.ticket(tid)["notes"]
    code, got = world.call("PATCH", url, {"status": "wont_fix", "title": "edited when won't fix"})   # no reason
    assert code == 200 and got["title"] == "edited when won't fix" and got["status"] == "wont_fix"
    assert world.ticket(tid)["notes"] == notes                                     # no second confirmation


def test_a_change_of_capture_or_pins_drops_the_pinned_image(world):
    c1, c2 = world.capture(), world.capture()
    _, issue = create(world, capture=c1, pins=[{"x": 1, "y": 2, "note": "a"}])
    tid = issue["id"]
    url = f"/api/issues/{tid}"
    image = world.data / "issues" / f"{tid}-pins.png"

    def put():
        assert world.live.request("PUT", f"{url}/pinned-image", body=png(), headers=drawn_for(world, tid)).status == 200
        assert image.is_file()

    put()
    for unchanged in ({"title": "t"}, {"pins": [{"x": 1, "y": 2, "note": "a"}], "capture": c1}, {"area": "B"}):
        code, got = world.call("PATCH", url, unchanged)
        assert code == 200 and got["pinned_image_path"] == str(image.resolve()), unchanged
    for change in ({"pins": [{"x": 5, "y": 2, "note": "a"}]}, {"pins": [{"x": 5, "y": 2, "note": "moved"}]},
                   {"capture": c2}, {"capture": None, "pins": []}):
        put()
        code, got = world.call("PATCH", url, change)
        assert code == 200 and got["pinned_image_path"] is None and not image.exists(), change
        assert not (world.data / "issues" / f"{tid}-pins.for").exists(), change
    assert world.call("PATCH", url, {"capture": c1, "pins": [{"x": 1, "y": 2, "note": "a"}]})[0] == 200
    put()
    assert world.tdb.add_finding(tid, "open finding", target="alpha")["success"]
    code, _ = world.call("PATCH", url, {"capture": c1, "status": "wont_fix", "reason": "r"})
    assert code == 409 and image.is_file()                                         # a refused PATCH keeps it


def test_a_pinned_image_says_what_it_was_drawn_for_and_a_stale_one_is_409(world):
    """6c review, finding 1: an upload drawn before a later save changed the pins or the screenshot
    is refused and writes nothing, so the packet never names a copy of pins that are gone."""
    c1, c2 = world.capture(), world.capture()
    pins = [{"x": 74, "y": 16, "note": "clipped"}, {"x": 28.5, "y": 16, "note": ""}]
    _, issue = create(world, capture=c1, pins=pins)
    tid = issue["id"]
    url = f"/api/issues/{tid}"
    image = world.data / "issues" / f"{tid}-pins.png"
    # the fingerprint is of the pins as stored, and the same on the list, the detail and the save answer
    assert issue["pins_fingerprint"] == issues.pins_fingerprint(issue["pins"])
    assert len(issue["pins_fingerprint"]) == 16
    listed = next(i for i in world.call("GET", "/api/issues")[1]["issues"] if i["id"] == tid)
    assert listed["pins_fingerprint"] == world.call("GET", url)[1]["pins_fingerprint"] == issue["pins_fingerprint"]

    def put(headers):
        return world.live.request("PUT", f"{url}/pinned-image", body=png(), headers=headers)

    # a match is written
    match = drawn_for(world, tid)
    assert match == {"X-Pinned-For": f"{c1}:{issue['pins_fingerprint']}"}
    assert put(match).status == 200 and image.is_file()
    # no header, or one not naming what the issue has
    image.unlink()
    assert put({}).status == 400 and not image.exists()
    assert put({"X-Pinned-For": "nonsense"}).status == 409 and not image.exists()
    # drawn before a pin change
    code, moved = world.call("PATCH", url, {"pins": [{"x": 75, "y": 16, "note": "clipped"}]})
    assert code == 200 and moved["pins_fingerprint"] != issue["pins_fingerprint"]
    res = put(match)
    assert res.status == 409 and not image.exists()
    assert json.loads(res.body) == {"error": f"the image was drawn for {c1}:{issue['pins_fingerprint']}; "
                                             f"the issue now has {c1}:{moved['pins_fingerprint']}"}
    # drawn before a screenshot change (the same pins on another capture)
    before = drawn_for(world, tid)
    assert world.call("PATCH", url, {"capture": c2})[0] == 200
    assert put(before).status == 409 and not image.exists()
    assert put(drawn_for(world, tid)).status == 200 and image.is_file()
    # the last pin removed: no pinned copy, whatever the header says
    before = drawn_for(world, tid)
    code, got = world.call("PATCH", url, {"pins": []})
    assert code == 200 and got["pinned_image_path"] is None and not image.exists()
    for headers in (before, drawn_for(world, tid)):
        res = put(headers)
        assert res.status == 409 and not image.exists(), headers
    assert json.loads(res.body) == {"error": "the issue has no screenshot or no pins, so it has no pinned copy"}
    # and no screenshot at all
    assert world.call("PATCH", url, {"capture": None})[0] == 200
    assert put(drawn_for(world, tid)).status == 409 and not image.exists()


def test_a_pin_save_during_a_pinned_image_write_still_drops_the_copy(world, monkeypatch):
    """The PUT's check and write and the PATCH's write and removal hold one lock: a PATCH arriving
    while an upload is being written removes the copy after it, never before it."""
    import threading
    import time
    _, issue = create(world, capture=world.capture(), pins=[{"x": 1, "y": 2, "note": "a"}])
    tid = issue["id"]
    image = world.data / "issues" / f"{tid}-pins.png"
    header = drawn_for(world, tid)
    real = captures._write_atomic
    writing = threading.Event()

    def slow_write(path, data):
        writing.set()
        time.sleep(0.4)
        real(path, data)

    monkeypatch.setattr(captures, "_write_atomic", slow_write)
    got = {}
    upload = threading.Thread(target=lambda: got.setdefault(
        "put", world.live.request("PUT", f"/api/issues/{tid}/pinned-image", body=png(), headers=header).status))
    upload.start()
    assert writing.wait(5)
    code, after = world.call("PATCH", f"/api/issues/{tid}", {"pins": []})
    upload.join(5)
    assert got["put"] == 200 and code == 200
    assert after["pinned_image_path"] is None and not image.exists()


def test_a_capture_attached_to_another_issue_is_409_and_nothing_changes(world):
    _, issue = create(world)
    tid = issue["id"]
    taken = world.capture()
    world.store().set_issue(taken, "ALPH-T9-999")
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"capture": taken, "title": "changed"})
    assert (code, got) == (409, {"error": "capture is attached to ALPH-T9-999"})
    assert world.ticket(tid)["title"] == "Pass panel clips" and world.store().get(taken)["issue"] == "ALPH-T9-999"
    before = world.tdb.list_tickets(target="alpha", show_all=True, limit=0)["total"]
    assert create(world, capture=taken) == (409, {"error": "capture is attached to ALPH-T9-999"})
    assert world.tdb.list_tickets(target="alpha", show_all=True, limit=0)["total"] == before
    mine = world.capture()
    world.store().set_issue(mine, tid)                  # already names this ticket: fine
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"capture": mine})
    assert code == 200 and got["capture"] == mine and world.store().get(mine)["issue"] == tid


def test_a_coordinate_too_big_for_a_float_is_400(world):
    _, issue = create(world, capture=world.capture())
    for huge in (10 ** 400, -(10 ** 400)):
        code, got = world.call("PATCH", f"/api/issues/{issue['id']}", {"pins": [{"x": huge, "y": 1}]})
        assert code == 400 and "pin 1" in got["error"]


def test_git_heads_are_cached_for_60_seconds(world, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(issue_routes.time, "monotonic", lambda: clock[0])
    calls = []
    real_run = issue_routes.subprocess.run

    def counting_run(args, **kw):
        if "-C" in args and args[-3:-1] in (["rev-parse", "--abbrev-ref"], ["rev-parse", "--short"]):
            calls.append(args)   # git_head's reads only, not the resolver's own branch read
        return real_run(args, **kw)

    monkeypatch.setattr(issue_routes.subprocess, "run", counting_run)
    first = world.call("GET", "/api/issues")[1]["projects"]
    spawned = len(calls)
    assert spawned == 3 * 2      # the brain root, alpha and beta (a folder, not a repo): two reads each
    clock[0] += 59
    assert world.call("GET", "/api/issues")[1]["projects"] == first and len(calls) == spawned
    clock[0] += 2
    assert world.call("GET", "/api/issues")[1]["projects"] == first and len(calls) == 2 * spawned


def stale(world: World) -> tuple[str, str]:
    """Piece 5's bare Unassigned: issue A's write-up names capture c, and c's own link is empty."""
    cid = world.capture()
    _, issue = create(world, capture=cid)
    code, _ = world.call("PATCH", f"/api/captures/{cid}", {"issue": None})
    assert code == 200 and world.store().get(cid)["issue"] is None
    assert issues.parse_writeup(world.ticket(issue["id"])["description"])["capture"] == cid
    return issue["id"], cid


def test_naming_the_capture_the_write_up_already_names_sets_the_link(world):
    tid, cid = stale(world)
    before = world.ticket(tid)["description"]
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"capture": cid})
    assert code == 200 and got["capture"] == cid
    assert world.store().get(cid)["issue"] == tid                 # relinked though nothing was written
    assert world.ticket(tid)["description"] == before


def test_naming_a_capture_clears_another_capture_left_linked_to_the_ticket(world):
    _, issue = create(world)
    tid = issue["id"]
    old, new, elsewhere = world.capture(), world.capture(), world.capture()
    world.store().set_issue(old, tid)                              # a link the write-up does not name
    world.store().set_issue(elsewhere, "ALPH-T9-999")
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": new})[0] == 200
    assert [world.store().get(c)["issue"] for c in (old, new, elsewhere)] == [None, tid, "ALPH-T9-999"]
    world.store().set_issue(old, tid)
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"capture": None, "pins": []})
    assert code == 200 and got["capture"] is None
    assert [world.store().get(c)["issue"] for c in (old, new, elsewhere)] == [None, None, "ALPH-T9-999"]


def test_a_capture_an_open_issues_write_up_names_is_held_by_it(world):
    tid, cid = stale(world)
    _, other = create(world, title="Another")
    code, got = world.call("PATCH", f"/api/issues/{other['id']}", {"capture": cid, "title": "changed"})
    assert (code, got) == (409, {"error": f"capture is attached to {tid}"})
    assert world.ticket(other["id"])["title"] == "Another" and world.store().get(cid)["issue"] is None
    before = world.tdb.list_tickets(target="beta", show_all=True, limit=0)["total"]
    assert create(world, capture=cid, project="beta", docs=[]) == (409, {"error": f"capture is attached to {tid}"})
    assert world.tdb.list_tickets(target="beta", show_all=True, limit=0)["total"] == before
    # the holder itself may name it, and then the link follows
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": cid})[0] == 200
    assert world.store().get(cid)["issue"] == tid


@pytest.mark.parametrize("status", ["in_progress", "blocked", "pending_user_verification"])
def test_a_write_up_holds_its_capture_while_the_issue_is_not_closed(world, status):
    tid, cid = stale(world)
    assert world.tdb.update_ticket(tid, target="alpha", status=status)["success"]
    _, other = create(world, title="Another")
    assert world.call("PATCH", f"/api/issues/{other['id']}", {"capture": cid})[0] == 409


@pytest.mark.parametrize("status", ["done", "wont_fix"])
def test_a_closed_issues_write_up_does_not_hold_its_capture(world, status):
    tid, cid = stale(world)
    fields = {"status": status, "user_confirmed": "closed in the test"}
    assert world.tdb.update_ticket(tid, target="alpha", **fields)["success"], fields
    _, other = create(world, title="Another")
    code, got = world.call("PATCH", f"/api/issues/{other['id']}", {"capture": cid})
    assert code == 200 and got["capture"] == cid and world.store().get(cid)["issue"] == other["id"]


def test_the_write_ups_are_read_only_for_a_request_naming_a_capture_not_linked_to_the_ticket(world, monkeypatch):
    _, issue = create(world)
    tid = issue["id"]
    mine = world.capture()
    world.store().set_issue(mine, tid)
    calls = []
    real = issue_routes.writeup_holder
    monkeypatch.setattr(issue_routes, "writeup_holder", lambda *a: calls.append(a) or real(*a))
    assert world.call("PATCH", f"/api/issues/{tid}", {"title": "only a title"})[0] == 200
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": mine})[0] == 200
    assert calls == []
    free = world.capture()
    assert world.call("PATCH", f"/api/issues/{tid}", {"capture": free})[0] == 200
    assert len(calls) == 1


# -- the brain's rule: a bug with no origin recorded is one the user reported (memory #426)

@pytest.mark.parametrize("ticket_type", ["bug", "feature", "task", "consideration"])
@pytest.mark.parametrize("origin", ["user_report", None, "agent_found", "checklist_review", "automated", "missing"])
def test_is_issue_is_the_brains_user_reported_rule_for_bugs(tmp_brain, ticket_type, origin):
    tdb = tmp_brain.modules["tickets.ticket_db"]
    t = {"ticket_type": ticket_type, "status": "open", **({} if origin == "missing" else {"origin": origin})}
    assert issue_routes.is_issue(t) == (ticket_type == "bug" and tdb._is_user_reported(t))
    assert issue_routes.is_issue(t) == (ticket_type == "bug" and origin in ("user_report", None, "missing"))
    assert not issue_routes.is_issue({**t, "status": tdb.MERGED_STATUS})


OLD_TEXT = "Pass panel clips at 1280px.\nSeen on the laptop, 2026-03.\n\nExpected\nStays on one row"


def old_bug(world: World, **over) -> str:
    """A bug as the brain filed it before it recorded origins: no origin, a free-text description."""
    got = world.tdb.create_ticket(target="alpha", ticket_type="bug", title="old bug", priority="medium",
                                  description=OLD_TEXT, **over)
    assert got["success"], got
    assert got["ticket"]["origin"] is None
    return got["id"]


def test_a_bug_with_no_origin_is_listed_with_origin_null_and_opens_with_its_text_in_actual(world):
    tid = old_bug(world)
    feature = world.tdb.create_ticket(target="alpha", ticket_type="feature", title="old feature")["id"]
    code, body = world.call("GET", "/api/issues")
    assert code == 200
    rows = {i["id"]: i for i in body["issues"]}
    assert set(rows) == {world.ids["beta"], world.ids["cli"], tid}            # no agent_found bug, task, feature
    assert rows[tid]["origin"] is None
    assert rows[world.ids["cli"]]["origin"] == rows[world.ids["beta"]]["origin"] == "user_report"
    code, issue = world.call("GET", f"/api/issues/{tid}")
    assert code == 200 and issue == rows[tid]
    assert issue["actual"] == OLD_TEXT and (issue["expected"], issue["area"], issue["repro"]) == ("", "", [])
    assert world.call("GET", f"/api/issues/{feature}")[0] == 404
    assert world.call("GET", f"/api/issues/{world.ids['agent']}")[0] == 404


def test_a_save_on_a_bug_with_no_origin_keeps_its_free_text(world):
    tid = old_bug(world)
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"severity": "major"})
    assert code == 200 and got["severity"] == "major" and got["origin"] is None
    assert world.ticket(tid)["description"] == OLD_TEXT                       # no write-up field sent: untouched
    code, got = world.call("PATCH", f"/api/issues/{tid}", {"area": "Pass panel"})
    assert code == 200 and got["actual"] == OLD_TEXT and got["area"] == "Pass panel"
    stored = world.ticket(tid)
    # the shape now, the old text whole under Actual (its "Expected" line escaped, and read back unescaped)
    assert stored["description"] == "Area: Pass panel\n\nActual\n" + OLD_TEXT.replace("\nExpected\n", "\n\\Expected\n")
    assert stored["origin"] is None                                           # the brain's column is left alone
    assert issues.parse_writeup(stored["description"])["actual"] == OLD_TEXT


def test_two_hundred_old_bugs_list_with_one_read_per_project_and_one_board_spend_read(world, monkeypatch):
    """About 200 no-origin bugs over three projects (the brain, alpha, beta): a spend=1 poll reads each
    project's tickets once, every issue's spend in one spend.of_board call and never of_ticket (ruling
    R-D43: of_ticket is about 1.1 s a ticket on a live history), and the circle limits once."""
    from server import settings, spend
    monkeypatch.setattr(spend, "_cache", {})
    monkeypatch.setattr(spend, "_tickets_of", {})
    monkeypatch.setattr(spend, "_board", [])
    made = []
    for k in range(198):
        target = ("simplex_mind", "alpha", "beta")[k % 3]
        got = world.tdb.create_ticket(target=target, ticket_type="bug", title=f"old bug {k}", description=f"free text {k}")
        assert got["success"], got
        made.append(got["id"])
    conv = spend.agent_usage().conversation_db
    conn = conv.get_connection()
    try:   # a history that names two of them: one session with usage, one with none
        for sid, prompt, tokens in (("s-1", f"fix {made[0]} and {made[1]}", 1000), ("s-2", f"look at {made[0]}", 0)):
            conv.upsert_session(conn, sid, first_message_at="2026-10-01T10:00:00.000Z",
                                last_message_at="2026-10-01T10:00:00.000Z", message_count=1)
            conv.insert_message(conn, f"{sid}-u", sid, "user", prompt, "2026-10-01T10:00:00.000Z", sequence_num=0)
            if tokens:
                conv.insert_usage(conn, f"{sid}-m", sid, "2026-10-01T10:00:00.000Z", input_tokens=tokens,
                                  message_id=f"{sid}-mm")
            conv.build_session_header(conn, sid)
        conn.commit()
    finally:
        conn.close()
    counts = {"list": 0, "board": 0, "ticket": 0, "limits": 0, "limit": 0}

    def counted(key, real):
        def wrapper(*a, **kw):
            counts[key] += 1
            return real(*a, **kw)
        return wrapper

    tdb = world.tdb
    monkeypatch.setattr(tdb, "list_tickets", counted("list", tdb.list_tickets))
    monkeypatch.setattr(spend, "of_board", counted("board", spend.of_board))
    monkeypatch.setattr(spend, "of_ticket", counted("ticket", spend.of_ticket))
    monkeypatch.setattr(settings, "circle_limits", counted("limits", settings.circle_limits))
    monkeypatch.setattr(settings, "circle_limit", counted("limit", settings.circle_limit))
    for poll in (1, 2):
        code, body = world.call("GET", "/api/issues?spend=1")
        assert code == 200
        n = len(body["issues"])
        assert n == 198 + 2 and set(made) <= {i["id"] for i in body["issues"]}   # and the world's cli and beta bugs
        assert counts == {"list": 3 * poll, "board": poll, "ticket": 0, "limits": poll, "limit": 0}, counts
    rows = {i["id"]: i for i in body["issues"]}
    assert {rows[t]["origin"] for t in made} == {None}
    assert (rows[made[0]]["main_tokens"], rows[made[0]]["sessions"]) == (500, 2)   # s-2 has no usage and still counts
    assert (rows[made[1]]["main_tokens"], rows[made[1]]["sessions"]) == (500, 1)
    assert (rows[made[2]]["tokens"], rows[made[2]]["sessions"], rows[made[2]]["circling"]) == (0, 0, False)
    # the open issue's own spend keeps of_ticket, and agrees with its row
    code, own = world.call("GET", f"/api/issues/{made[0]}/spend")
    assert code == 200 and counts["ticket"] == 1
    assert (own["tokens"], own["main_tokens"], own["sessions"]) == (500, 500, 2)
