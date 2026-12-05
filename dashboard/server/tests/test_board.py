"""The Board (DASH-D1-035): PATCH /api/tickets/:id changes a ticket's status through ticket_db.update_ticket
and its closure guard, and /api/tickets?meta=1 adds the card meta (captures, attempts, tokens, circling).
The world is built with the brain's own functions in a temporary brain (conftest tmp_brain), the
conversation history with the brain's own writers; a stored ticket is read back through ticket_db."""

import json
import re
import sqlite3
import struct
import sys
import textwrap
import zlib
from dataclasses import dataclass
from pathlib import Path

import pytest

from server import captures, settings, spend
from server.routes import issues as issue_routes

EVIL = {"Origin": "http://evil.example"}
SUFFIX = " (moved to {} by the user on the dashboard Board)"


def png() -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    raw = b"\x00\x80\x80" * 2
    return (captures.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@dataclass
class World:
    tdb: object
    conv: object
    data: Path
    live: object
    ids: dict

    def ticket(self, tid: str) -> dict:
        got = self.tdb.get_ticket(tid, target="beta" if tid.startswith("BETA") else "alpha")
        assert got["success"], got
        return got["ticket"]

    def call(self, method: str, path: str, body=None, headers: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        res = self.live.request(method, path, body=data, headers={"Content-Type": "application/json", **(headers or {})})
        return res.status, (json.loads(res.body) if res.body[:1] in (b"{", b"[") else res.text)

    def move(self, tid: str, body: dict, headers: dict | None = None):
        return self.call("PATCH", f"/api/tickets/{tid}", body, headers)

    def session(self, sid: str, prompt: str, main=(), sub=()) -> None:
        """A session as the ingester stores it: the prompt, `main` main-session input tokens, `sub`
        (ticket, output tokens) subagent responses."""
        conn = self.conv.get_connection()
        try:
            self.conv.upsert_session(conn, sid, first_message_at=T0, last_message_at=T0, message_count=1)
            self.conv.insert_message(conn, f"{sid}-u", sid, "user", prompt, T0, sequence_num=0)
            for k, tokens in enumerate(main):
                self.conv.insert_usage(conn, f"{sid}-m{k}", sid, T0, input_tokens=tokens, message_id=f"{sid}-mm{k}",
                                       cache_read_tokens=999)
            for k, (ticket, tokens) in enumerate(sub):
                self.conv.insert_usage(conn, f"{sid}-s{k}", sid, T0, output_tokens=tokens, message_id=f"{sid}-sm{k}",
                                       agent_id=f"{sid}-agent", agent_type="implementer", ticket=ticket)
            self.conv.build_session_header(conn, sid)
            conn.commit()
        finally:
            conn.close()

    def board(self, query: str = "meta=1") -> dict:
        code, got = self.call("GET", "/api/tickets?" + query)
        assert code == 200, got
        return got


T0 = "2026-10-01T10:00:00.000Z"


@pytest.fixture(autouse=True)
def fresh_caches(monkeypatch):
    monkeypatch.setattr(spend, "_cache", {})
    monkeypatch.setattr(spend, "_tickets_of", {})
    monkeypatch.setattr(spend, "_board", [])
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

    def make(target, **fields):
        res = tdb.create_ticket(target=target, **fields)
        assert res["success"], res
        return res["id"]

    ids = {
        "task": make("alpha", ticket_type="task", title="a task"),
        "reported": make("alpha", ticket_type="bug", origin="user_report", title="user bug"),
        "agent": make("alpha", ticket_type="bug", origin="agent_found", title="agent bug"),
        "facing": make("alpha", ticket_type="feature", title="a user-facing feature", user_facing=True),
        "child": make("alpha", ticket_type="task", title="merged away"),
        "beta": make("beta", ticket_type="task", title="beta task"),
    }
    assert tdb.merge_ticket(ids["child"], ids["task"], reason="same thing", target="alpha")["success"]
    conv = sys.modules["conversation.conversation_db"]
    assert Path(conv.DB_PATH).is_relative_to(tmp_path)
    return World(tdb, conv, live.data_dir, live, ids)


def unchanged(world: World, tid: str, before: dict) -> None:
    after = world.ticket(tid)
    assert {k: after[k] for k in ("status", "notes", "updated_at", "resolved_at")} == \
        {k: before[k] for k in ("status", "notes", "updated_at", "resolved_at")}


# -- PATCH

def test_a_plain_move_changes_the_status_through_the_brain(world):
    tid = world.ids["task"]
    code, got = world.move(tid, {"status": "in_progress"})
    assert code == 200 and got["id"] == tid and got["status"] == "in_progress"
    assert world.ticket(tid)["status"] == "in_progress"
    agent = world.ids["agent"]
    code, got = world.move(agent, {"status": "done"})   # an agent-found bug closes without the user's words
    assert code == 200 and world.ticket(agent)["status"] == "done" and world.ticket(agent)["resolved_at"]
    assert "CLOSURE CONFIRMED" not in (world.ticket(agent)["notes"] or "")
    assert world.move(world.ids["beta"], {"status": "blocked"})[0] == 200   # the other project's database
    assert world.tdb.get_ticket(world.ids["beta"], target="beta")["ticket"]["status"] == "blocked"


@pytest.mark.parametrize("status", ["done", "wont_fix"])
def test_a_user_reported_bug_closes_only_with_the_users_words(world, status):
    tid = world.ids["reported"]
    before = world.ticket(tid)
    code, got = world.move(tid, {"status": status})
    assert code == 409 and got["error"].startswith("[closure-guard]") and "user-confirmed" in got["error"]
    unchanged(world, tid, before)
    code, got = world.move(tid, {"status": status, "confirmed": "  It works on my machine now  "})
    assert code == 200 and got["status"] == status
    stored = world.ticket(tid)
    assert stored["status"] == status
    assert (f'CLOSURE CONFIRMED BY USER (verbatim): "It works on my machine now{SUFFIX.format(status)}"'
            in stored["notes"])


def test_the_guards_text_comes_back_unchanged(world, monkeypatch):
    tid = world.ids["agent"]
    assert world.tdb.add_finding(tid, "still slow", target="alpha")["success"]
    before = world.ticket(tid)
    seen = {}
    real = world.tdb.update_ticket

    def spy(*a, **kw):
        seen["result"] = real(*a, **kw)
        return seen["result"]
    monkeypatch.setattr(world.tdb, "update_ticket", spy)
    code, got = world.move(tid, {"status": "done"})
    assert code == 409 and got == {"error": seen["result"]["error"]} and "F1" in got["error"]
    unchanged(world, tid, before)


def test_a_park_without_a_checklist_is_refused(world):
    tid = world.ids["facing"]
    before = world.ticket(tid)
    code, got = world.move(tid, {"status": "pending_user_verification"})
    assert code == 409 and got["error"].startswith("[closure-guard]") and "checklist" in got["error"]
    unchanged(world, tid, before)


def test_merged_is_neither_set_nor_left_and_the_brain_is_not_asked(world, monkeypatch):
    calls = []
    monkeypatch.setattr(world.tdb, "update_ticket", lambda *a, **kw: calls.append((a, kw)) or {"success": True})
    code, got = world.move(world.ids["task"], {"status": "merged"})
    assert code == 409 and "merge tool" in got["error"]
    child = world.ids["child"]
    for status in ("open", "done"):
        code, got = world.move(child, {"status": status})
        assert code == 409 and f"merged into {world.ids['task']}" in got["error"] and "merge tool" in got["error"]
    assert calls == []
    assert world.ticket(child)["status"] == "merged" and world.ticket(world.ids["task"])["status"] == "open"


def test_only_the_status_changes_here(world, monkeypatch):
    tid = world.ids["task"]
    before = world.ticket(tid)
    for body in ({"status": "in_progress", "title": "renamed"}, {"title": "renamed"}, {"priority": "high"}):
        code, got = world.move(tid, body)
        assert code == 400 and "only the status" in got["error"], body
    for body in ({}, {"status": "sent"}, {"status": None}, {"status": "done", "confirmed": "   "},
                 {"status": "done", "confirmed": 3}, [1]):
        assert world.move(tid, body)[0] == 400, body
    unchanged(world, tid, before)
    assert world.ticket(tid)["title"] == "a task"
    assert world.move("ALPH-T9-999", {"status": "open"})[0] == 404
    assert world.move("ZZZ-T9-001", {"status": "open"})[0] == 404


@pytest.mark.parametrize("status", ["open", "in_progress", "blocked"])
def test_still_broken_on_a_drop_out_of_awaiting_is_verifys_round_to_the_dropped_status(world, status):
    """DASH-D1-048 item 3 (ruling memory #412): the issue lands where it was dropped, with Verify's own
    Still broken write (routes/issues.py still_broken): the note at the top of Actual and the round the
    attempts count. A plain move of the same issue writes no round."""
    bug = world.ids["reported"]
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    assert row(world.board(), bug)["attempts"] == 1
    code, got = world.move(bug, {"status": status, "still_broken": "  The sort still drops the newest row  "})
    assert code == 200 and got["status"] == status and "warning" not in got, got
    stored = world.ticket(bug)
    assert stored["status"] == status
    assert re.search(r"Still broken \(\d{4}-\d{2}-\d{2} \d{2}:\d{2}\): The sort still drops the newest row$", stored["notes"])
    assert "The sort still drops the newest row" in stored["description"]
    assert row(world.board(), bug)["attempts"] == 2          # the round counted, out of Awaiting you too
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    assert row(world.board(), bug)["attempts"] == 2          # parked again: 1 + one Still broken
    # blank: the round without a note text, Actual as it was
    before = world.ticket(bug)["description"]
    assert world.move(bug, {"status": status, "still_broken": ""})[0] == 200
    assert world.ticket(bug)["description"] == before and world.ticket(bug)["notes"].rstrip().endswith(")")
    assert row(world.board(), bug)["attempts"] == 3


def test_still_broken_whose_note_cannot_be_written_is_a_warning_and_the_status_stays(world, monkeypatch):
    """DASH-D1-050: the Board's Still broken answers as Verify's does when its round note cannot be written
    after the status change (a locked tickets.db): 200, the issue at the dropped status with Actual
    written, and the `warning` the web shows as a toast."""
    monkeypatch.setattr(issue_routes, "NOTE_RETRY_S", 0)
    calls = []

    def refused(*args, **kwargs):
        calls.append(args)
        return {"success": False, "error": "database is locked"}

    bug = world.ids["reported"]
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    monkeypatch.setattr(world.tdb, "append_note", refused)
    code, got = world.move(bug, {"status": "in_progress", "still_broken": "  wraps\r\nagain  "})
    assert code == 200 and got["status"] == "in_progress" and len(calls) == 2, got
    assert got["warning"] == (f"{bug} is in_progress, but its Still broken history entry could not be written to the "
                              "ticket's notes; the attempt count will not include this round")
    stored = world.ticket(bug)
    assert stored["status"] == "in_progress" and "Still broken" not in (stored["notes"] or "")
    assert "wraps\nagain" in stored["description"]           # the text cleaned as Verify's note is (_text)
    assert row(world.board(), bug)["attempts"] == 0          # no round note, so no round counted


def test_a_plain_move_out_of_awaiting_writes_no_round(world):
    bug = world.ids["reported"]
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    assert world.move(bug, {"status": "blocked"})[0] == 200
    assert "Still broken" not in (world.ticket(bug)["notes"] or "") and row(world.board(), bug)["attempts"] == 0


def test_still_broken_is_refused_where_verify_would_refuse_it_and_writes_nothing(world):
    bug, task = world.ids["reported"], world.ids["agent"]   # an agent-found bug is not an issue
    assert world.tdb.update_ticket(task, target="alpha", status="pending_user_verification")["success"]
    before = world.ticket(task)
    code, got = world.move(task, {"status": "open", "still_broken": "x"})   # not an issue
    assert code == 404 and "not an issue" in got["error"], got
    unchanged(world, task, before)
    before = world.ticket(bug)                                             # an issue, but open
    code, got = world.move(bug, {"status": "blocked", "still_broken": "x"})
    assert code == 409 and "only for an issue at pending_user_verification" in got["error"], got
    unchanged(world, bug, before)
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    before = world.ticket(bug)
    for body in ({"status": "done", "still_broken": "x"}, {"status": "pending_user_verification", "still_broken": "x"},
                 {"status": "open", "still_broken": "x", "confirmed": "words"}, {"status": "open", "still_broken": None},
                 {"status": "open", "still_broken": 3}):
        assert world.move(bug, body)[0] == 400, body
    unchanged(world, bug, before)


def test_the_same_status_writes_nothing(world):
    tid = world.ids["task"]
    before = world.ticket(tid)
    code, got = world.move(tid, {"status": "open"})
    assert code == 200 and got["status"] == "open"
    unchanged(world, tid, before)


def test_the_write_needs_the_token_and_the_origin(world):
    tid = world.ids["task"]
    body = json.dumps({"status": "blocked"}).encode()
    assert world.live.request("PATCH", f"/api/tickets/{tid}", body=body, token=False,
                              headers={"Content-Type": "application/json"}).status == 401
    assert world.move(tid, {"status": "blocked"}, EVIL)[0] == 403
    assert world.ticket(tid)["status"] == "open"
    assert world.move(tid, {"status": "blocked"}, {"Origin": f"http://127.0.0.1:{world.live.port}"})[0] == 200


# -- card meta

def row(board: dict, tid: str) -> dict:
    return next(t for t in board["tickets"] if t["id"] == tid)


def test_meta_only_when_asked(world):
    got = world.board("")
    assert "spend_error" not in got and "captures" not in got["tickets"][0]
    got = world.board("project=alpha&meta=1")
    assert got["spend_error"] is None and {t["id"] for t in got["tickets"]} == {
        world.ids[k] for k in ("task", "reported", "agent", "facing")}


def test_meta_captures_attempts_and_origin(world):
    store = captures.CaptureStore(world.data)
    tid, bug = world.ids["task"], world.ids["reported"]
    for k in range(3):
        cid = store.add(png(), f"shot{k}.png", 1760000000.0 + k)["id"]
        store.set_issue(cid, tid if k < 2 else bug)
    store.add(png(), "free.png", 1760000100.0)
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    assert world.tdb.append_note(bug, "Still broken (2026-10-01 10:00): no", target="alpha")["success"]
    got = world.board()
    assert (row(got, tid)["captures"], row(got, bug)["captures"], row(got, world.ids["agent"])["captures"]) == (2, 1, 0)
    assert (row(got, tid)["attempts"], row(got, bug)["attempts"]) == (0, 2)   # parked: 1, and one Still broken
    assert (row(got, bug)["origin"], row(got, world.ids["agent"])["origin"], row(got, tid)["origin"]) == (
        "user_report", "agent_found", None)


def test_meta_tokens_are_the_issue_spend_in_one_pass(world):
    tid, bug, other = world.ids["task"], world.ids["reported"], world.ids["beta"]
    world.session("s-one", f"Fix {tid} please", main=(1000, 200))
    world.session("s-two", f"{tid} and {bug} and {other}", main=(3000,), sub=((bug, 5000),))
    world.session("s-three", f"only {bug}, not {tid}1 nor ISO-8601-1", main=(901,))
    got = world.board()
    for t in (tid, bug, other):
        expected = spend._read(t, issue_routes.registered_prefixes(sys.modules["project_resolver"]))
        assert {k: row(got, t)[k] for k in ("tokens", "main_tokens", "subagent_tokens")} == {
            k: expected[k] for k in ("tokens", "main_tokens", "subagent_tokens")}, t
    # s-two splits three ways; s-three two ways, {tid}1 being another ALPH id (ISO-8601-1 is no ticket)
    assert (row(got, tid)["main_tokens"], row(got, bug)["tokens"]) == (1200 + 1000, round(1000 + 901 / 2) + 5000)
    assert row(got, world.ids["agent"])["tokens"] == 0   # never named
    # the Board takes the token figures only: of_board's sessions count is the Issues list's (R-D44)
    assert all("sessions" not in t for t in got["tickets"])
    assert spend.of_board(issue_routes.registered_prefixes(sys.modules["project_resolver"]))[tid]["sessions"] == 2
    # cached as one answer for 60 s
    world.session("s-four", f"again {tid}", main=(50,))
    assert row(world.board(), tid)["main_tokens"] == 2200
    stamp, value = spend._board[0]
    spend._board[:] = [(stamp - 61, value)]
    assert row(world.board(), tid)["main_tokens"] == 2250


def test_meta_circling_uses_the_projects_limit_on_attempts_or_main_tokens(world):
    tid, bug = world.ids["task"], world.ids["reported"]
    world.session("s-a", f"Fix {tid}", main=(2000,), sub=((bug, 900_000),))
    got = world.board()
    assert (row(got, tid)["circling"], row(got, bug)["circling"]) == (False, False)   # 80k default; subagents never circle
    settings.save_circle_limits(world.data, {"alpha": {"attempts": 1, "tokens_k": 2}})
    assert world.tdb.update_ticket(bug, target="alpha", status="pending_user_verification")["success"]
    spend.clear_cache()
    got = world.board()
    assert (row(got, tid)["circling"], row(got, bug)["circling"]) == (True, True)   # 2000 main tokens; 1 attempt
    assert row(got, world.ids["agent"])["circling"] is False
    assert row(got, world.ids["beta"])["circling"] is False   # beta keeps the default


def test_an_old_conversation_database_leaves_tokens_blank_and_the_board_loads(world):
    tid = world.ids["reported"]
    path = Path(world.conv.DB_PATH)
    world.session("s-a", f"Fix {tid}", main=(100,))
    con = sqlite3.connect(path)
    con.execute("PRAGMA user_version = 4")
    con.close()
    assert world.tdb.update_ticket(tid, target="alpha", status="pending_user_verification")["success"]
    settings.save_circle_limits(world.data, {"alpha": {"attempts": 1, "tokens_k": 80}})
    got = world.board()
    assert "simplex history ingest" in got["spend_error"]
    r = row(got, tid)
    assert (r["tokens"], r["main_tokens"], r["subagent_tokens"], r["attempts"], r["circling"]) == (None, None, None, 1, True)


def test_no_conversation_database_is_zero_tokens_and_nothing_is_created(world):
    path = Path(world.conv.DB_PATH)
    assert not path.exists()
    got = world.board()
    assert got["spend_error"] is None and {t["tokens"] for t in got["tickets"]} == {0}
    assert not path.exists()
