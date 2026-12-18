"""Verify and spend (DASH-D1-010): an issue's spend and session history from a temporary
conversation_history.db built with the brain's own schema and writers, the circle limit setting,
Verified and Still broken through the brain's ticket functions, the auto-picked after screenshot, the
failed steps of pending checklists, and the step parser the failed steps rely on (checked against
values the web parser computed). Every database, capture and mark is under tmp (conftest tmp_brain)."""

import hashlib
import json
import re
import sqlite3
import struct
import sys
import textwrap
import time
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pytest

from server import captures, checklist_steps, spend
from server.routes import issues as issue_routes

EVIL = {"Origin": "http://evil.example"}


def png() -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (captures.PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\x80\x80" * 2)) + chunk(b"IEND", b""))


# -- the step parser: the web runner's ids, titles, lines and fingerprints (parse.ts, marks.ts)

# The golden is one file the web's checklist.test.ts asserts too: what web/src/checklist parseChecklist() and
# stepFingerprints() give for each text (node, 2026-10-17), as [id, title, line, end, fingerprint]. Its
# cases: a synthetic checklist, a CRLF one, and the rare characters where Python's and JavaScript's regex
# classes differ (a BOM, U+0085, U+001C-001F, U+2028, a mid-line CR).
GOLDEN = json.loads((Path(__file__).resolve().parents[2] / "web" / "src" / "checklist" / "__fixtures__"
                     / "step-golden.json").read_text(encoding="utf-8"))["cases"]


def test_the_step_golden_holds_its_four_cases():
    assert [c["name"] for c in GOLDEN] == ["synthetic", "crlf", "edge", "comments"]


def test_visible_lines_keeps_a_marker_in_code_a_tilde_fence_and_an_unclosed_one_as_text():
    """The Docs reader's comment rule, the one helper (DASH-D1-046): parse.ts visibleLines in step."""
    assert checklist_steps.visible_lines(["- [ ] **A1. Inline `<!--` marker**", "      Pass: shown."]) == [
        "- [ ] **A1. Inline `<!--` marker**", "      Pass: shown."]
    assert checklist_steps.visible_lines(["`<!-- src: a.py -->` shown, <!-- b --> hidden"]) == ["`<!-- src: a.py -->` shown,  hidden"]
    assert checklist_steps.visible_lines(["      ~~~", "      <!-- kept -->", "      ~~~", "<!-- gone -->"]) == [
        "      ~~~", "      <!-- kept -->", "      ~~~", None]
    assert checklist_steps.visible_lines(["A <!-- never closed", "- [ ] **A2. Next**"]) == ["A <!-- never closed", "- [ ] **A2. Next**"]


def test_visible_lines_closes_a_code_span_at_a_run_of_exactly_as_many_backticks():
    """DASH-D1-051: CommonMark's code span, as parse.ts codeSpanAt; checklist.test.ts asserts the same lines."""
    # a shorter or longer run inside does not close the span, so the comment in it is code
    assert checklist_steps.visible_lines(["`a```<!-- c -->` after <!-- gone -->"]) == ["`a```<!-- c -->` after"]
    assert checklist_steps.visible_lines(["Pass: ``echo '<!--'`` prints <!--."]) == ["Pass: ``echo '<!--'`` prints <!--."]
    # an unmatched run is text and the scan goes on after it
    assert checklist_steps.visible_lines(["``a <!-- x --> `b`"]) == ["``a  `b`"]
    assert checklist_steps.code_span_at("`a``b```c`", 0) == (1, 9)
    assert checklist_steps.code_span_at("``a`", 0) == (2, -1)
    # the step title the server reads agrees with the web's
    assert [s["title"] for s in checklist_steps.steps("- [ ] **A1. Run `a```<!-- c -->` now**\n")] == ["Run `a```<!-- c -->` now"]


@pytest.mark.parametrize("case", GOLDEN, ids=[c["name"] for c in GOLDEN])
def test_steps_are_named_titled_and_fingerprinted_as_the_web_runner_does(case):
    got = [[s["id"], s["title"], s["line"], s["end"], s["fp"]] for s in checklist_steps.steps(case["text"])]
    assert got == case["steps"]


def test_the_steps_of_the_runners_fixture_checklists_have_the_web_fingerprints():
    fixtures = Path(__file__).resolve().parents[2] / "web" / "src" / "checklist" / "__fixtures__"
    text = (fixtures / "04-2026-10-13_statusline-live-copy-manual-tests.md").read_bytes().decode("utf-8")
    got = [(s["id"], s["title"]) for s in checklist_steps.steps(text)]
    assert got[:5] == [("P1", "A terminal in the repo"), ("P2", "`git branch --show-current` prints `develop`."),
                       ("S1", "The live copy is byte for byte the repo copy"), ("S2", "The old copy is kept."),
                       ("S3", "The statusline works in Claude Code.")]


# -- the world: two projects, issues as user-reported bug tickets, a conversation history

@dataclass
class World:
    tdb: object
    conv: object          # conversation.conversation_db, the copy agent_usage reads through
    alpha: Path
    data: Path
    live: object
    brain_root: Path

    def store(self) -> captures.CaptureStore:
        return captures.CaptureStore(self.data)

    def ticket(self, tid: str) -> dict:
        got = self.tdb.get_ticket(tid, target="beta" if tid.startswith("BETA") else "alpha")
        assert got["success"], got
        return got["ticket"]

    def call(self, method: str, path: str, body=None, headers: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        res = self.live.request(method, path, body=data, headers={"Content-Type": "application/json", **(headers or {})})
        return res.status, (json.loads(res.body) if res.body[:1] in (b"{", b"[") else res.text)

    def issue(self, project: str = "alpha", **over) -> str:
        body = {"project": project, "title": "Pass panel clips", "severity": "major", "area": "Pass panel",
                "expected": "Stays on one row.", "actual": "Wraps at 1280px.", "repro": ["Open it", "Resize"], **over}
        code, got = self.call("POST", "/api/issues", body)
        assert code == 201, got
        return got["id"]

    def park(self, tid: str) -> None:
        """The fix handed over for the user's check: pending_user_verification."""
        got = self.tdb.update_ticket(tid, target="beta" if tid.startswith("BETA") else "alpha",
                                     status="pending_user_verification")
        assert got["success"], got

    def session(self, sid: str, first: str, last: str, prompt: str, edits=(), main=(), sub=(), extra=(),
                creation: int = 0) -> None:
        """A session as the ingester stores it: messages (the prompt first, then an edit per file, then
        `extra` (role, kind, content) rows), its header, and usage rows: `main` input token counts as
        main-session responses (the first also with `creation` cache-creation tokens), `sub` as (ticket,
        output tokens) subagent responses. Every usage row also carries CACHE_READ cache-read tokens,
        which spend never counts."""
        conn = self.conv.get_connection()
        try:
            self.conv.upsert_session(conn, sid, first_message_at=first, last_message_at=last,
                                     message_count=1 + len(edits))
            self.conv.insert_message(conn, f"{sid}-u", sid, "user", prompt, first, sequence_num=0)
            for k, path in enumerate(edits, 1):
                self.conv.insert_message(conn, f"{sid}-e{k}", sid, "assistant",
                                         f"[tool_use: Edit] file_path: {path}", last, sequence_num=k, kind="tool_use")
            for k, (role, kind, content) in enumerate(extra, 1 + len(edits)):
                self.conv.insert_message(conn, f"{sid}-x{k}", sid, role, content, last, sequence_num=k, kind=kind)
            for k, tokens in enumerate(main):
                self.conv.insert_usage(conn, f"{sid}-m{k}", sid, last, input_tokens=tokens, message_id=f"{sid}-mm{k}",
                                       cache_creation_tokens=creation if k == 0 else 0, cache_read_tokens=CACHE_READ)
            for k, (ticket, tokens) in enumerate(sub):
                self.conv.insert_usage(conn, f"{sid}-s{k}", sid, last, output_tokens=tokens, message_id=f"{sid}-sm{k}",
                                       cache_read_tokens=CACHE_READ, agent_id=f"{sid}-agent",
                                       agent_type="implementer", ticket=ticket)
            self.conv.build_session_header(conn, sid)
            conn.commit()
        finally:
            conn.close()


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
    conv = sys.modules["conversation.conversation_db"]
    assert m["agent_usage"].conversation_db is conv
    assert Path(conv.DB_PATH).is_relative_to(tmp_path)
    return World(m["tickets.ticket_db"], conv, alpha, live.data_dir, live, tmp_brain.root)


T0 = "2026-10-01T10:00:00.000Z"
CACHE_READ = 777_000


def spend_of(world: World, tid: str) -> dict:
    code, got = world.call("GET", f"/api/issues/{tid}/spend")
    assert code == 200, got
    return got


# -- spend

def test_spend_is_the_fresh_tokens_of_sessions_whose_prompts_or_agent_text_mention_the_ticket(world):
    tid, other = world.issue(), world.issue(title="another")
    world.session("s-one", T0, "2026-10-01T10:30:00.000Z", f"Fix {tid} please", main=(1000, 200), creation=50)
    world.session("s-two", "2026-10-02T09:00:00.000Z", "2026-10-02T09:40:00.000Z", "again", main=(300,),
                  sub=((tid, 5000), (other, 700)), extra=(("assistant", "text", f"Working on {tid} now"),))
    world.session("s-tool", "2026-10-02T11:00:00.000Z", "2026-10-02T11:10:00.000Z", "list the tickets", main=(9999,),
                  extra=(("assistant", "tool_use", f"[tool_use: Bash] command: simplex ticket read {tid}"),
                         ("user", "tool_result", f"[tool_result] {tid} Pass panel clips")))
    world.session("s-harness", "2026-10-02T12:00:00.000Z", "2026-10-02T12:10:00.000Z", "hello", main=(8888,),
                  extra=(("user", "text", f"<task-notification> the implementer finished {tid}"),))
    world.session("s-not", "2026-10-03T09:00:00.000Z", "2026-10-03T09:10:00.000Z", f"only {other} and {tid}1",
                  main=(90000,), sub=((tid, 40),))
    world.session("s-quiet", "2026-10-04T09:00:00.000Z", "2026-10-04T09:10:00.000Z", f"thinking about {tid}")
    got = spend_of(world, tid)
    # fresh only (every usage row also holds CACHE_READ, never counted): the subagents whose brief names
    # the ticket (output 5000 in s-two, 40 in s-not), and the main responses of the three sessions whose
    # prompt or agent text mentions it (s-one 1000 + 200 + 50 cache creation, s-two 300, s-quiet none).
    # s-tool mentions it only in a tool call and its output, s-harness only in a task notification.
    assert (got["tokens"], got["sessions"], got["attempts"]) == (5040 + 1250 + 300, 3, 0)   # never handed over
    assert got["limit"] == {"attempts": 3, "tokens_k": 80} and got["circling"] is False
    assert [(h["session"], h["tokens"]) for h in got["history"]] == [("s-quiet", 0), ("s-two", 300), ("s-one", 1250)]
    assert spend_of(world, other)["sessions"] == 1   # s-not mentions it; `{tid}1` is not tid


def test_history_entries_carry_the_header_prompt_files_and_tokens(world):
    tid = world.issue()
    long_prompt = f"Work on {tid} " + "word " * 80
    world.session("s-a", T0, "2026-10-01T11:00:00.000Z", long_prompt, edits=("/x/src/PassPanel.tsx", "/x/a.css"),
                  main=(400,))
    (entry,) = spend_of(world, tid)["history"]
    assert entry == {"session": "s-a", "when": "2026-10-01T10:00:00Z", "tokens": 400, "result": "worked on",
                     "summary": " ".join(long_prompt.split())[:200], "files": ["PassPanel.tsx", "a.css"]}


def test_the_list_adds_spend_only_when_asked(world):
    tid = world.issue()
    world.session("s-a", T0, T0, f"see {tid}", main=(2500,))
    code, got = world.call("GET", "/api/issues")
    assert code == 200 and "tokens" not in got["issues"][0]
    code, got = world.call("GET", "/api/issues?project=alpha&spend=1")
    row = next(r for r in got["issues"] if r["id"] == tid)
    assert (row["tokens"], row["attempts"], row["sessions"], row["circling"]) == (2500, 0, 1, False)


def test_the_lists_sessions_count_every_session_naming_the_issue_as_its_own_spend_does(world):
    """The list's figures are spend.of_board's (R-D43, R-D44): a session with no usage recorded still
    counts in sessions, as of_ticket counts it; one that does not name the issue does not."""
    tid, other = world.issue(), world.issue(title="other")
    world.session("s-a", T0, T0, f"see {tid}", main=(2500,))
    world.session("s-quiet", "2026-10-02T10:00:00.000Z", "2026-10-02T10:00:00.000Z", f"thinking about {tid}")
    world.session("s-other", "2026-10-03T10:00:00.000Z", "2026-10-03T10:00:00.000Z", f"only {other}", main=(10,))
    rows = {r["id"]: r for r in world.call("GET", "/api/issues?spend=1")[1]["issues"]}
    assert (rows[tid]["tokens"], rows[tid]["sessions"]) == (2500, 2)
    assert (rows[other]["tokens"], rows[other]["sessions"]) == (10, 1)
    own = spend_of(world, tid)
    assert (own["tokens"], own["sessions"]) == (rows[tid]["tokens"], rows[tid]["sessions"])
    assert spend.of_board(frozenset({"ALPH"}))[tid] == {"tokens": 2500, "main_tokens": 2500, "subagent_tokens": 0,
                                                        "sessions": 2}


def test_spend_is_cached_for_60_seconds_per_ticket(world):
    tid = world.issue()
    world.session("s-a", T0, T0, f"see {tid}", main=(100,))
    assert spend_of(world, tid)["tokens"] == 100
    world.session("s-b", "2026-10-02T10:00:00.000Z", "2026-10-02T10:00:00.000Z", f"see {tid}", main=(50,))
    assert spend_of(world, tid)["tokens"] == 100   # the cached figure
    stamp, value = spend._cache[tid]
    spend._cache[tid] = (stamp - 59, value)
    assert spend_of(world, tid)["tokens"] == 100   # 59 s old: still cached
    spend._cache[tid] = (stamp - 61, value)
    assert (spend_of(world, tid)["tokens"], spend_of(world, tid)["sessions"]) == (150, 2)


def test_a_sessions_tokens_are_split_evenly_among_the_tickets_it_mentions(world):
    tid, other, third = world.issue(), world.issue(title="other"), world.issue(title="third")
    world.session("s-two", T0, T0, f"Fix {tid} and {other}", main=(3000,))
    world.session("s-three", "2026-10-02T10:00:00.000Z", "2026-10-02T10:00:00.000Z", f"{tid} first",
                  main=(901,), extra=(("assistant", "text", f"then {other} and {third}"),))
    # a ticket named only in tool output or by the harness does not take a share
    world.session("s-own", "2026-10-03T10:00:00.000Z", "2026-10-03T10:00:00.000Z", f"only {tid}", main=(1000,),
                  extra=(("user", "tool_result", f"[tool_result] {other} {third}"),
                         ("user", "text", f"<task-notification> {other} done"),
                         ("assistant", "text", "and SIMP-D1-077 too, not ISO-8601-1 or ZZZ-T9-001")))
    # another registered project's id takes a share too
    world.session("s-beta", "2026-10-04T10:00:00.000Z", "2026-10-04T10:00:00.000Z", f"{tid} and BETA-T9-042",
                  main=(800,))
    got = spend_of(world, tid)
    # s-own: tid and SIMP-D1-077 (the brain's prefix); ISO-8601-1 and the unregistered ZZZ take no share
    assert [(h["session"], h["tokens"]) for h in got["history"]] == [("s-beta", 400), ("s-own", 500),
                                                                     ("s-three", 300), ("s-two", 1500)]
    assert got["tokens"] == got["main_tokens"] == 400 + 500 + round(901 / 3) + 1500
    assert spend_of(world, third)["tokens"] == round(901 / 3)
    shares = {e["session"]: e for e in spend.of_ticket(tid, frozenset())["sessions"]}   # the cached figures
    assert (shares["s-two"]["shared_with"], shares["s-three"]["shared_with"], shares["s-own"]["shared_with"]) == (2, 3, 2)


def test_circling_on_tokens_compares_only_the_main_session_share(world):
    tid = world.issue()
    world.session("s-a", T0, T0, f"Fix {tid}", main=(1000,), sub=((tid, 150_000),))
    got = spend_of(world, tid)
    assert (got["tokens"], got["main_tokens"], got["subagent_tokens"]) == (151_000, 1000, 150_000)
    assert got["circling"] is False   # 151k shown, but subagent work is not circling
    row = next(r for r in world.call("GET", "/api/issues?spend=1")[1]["issues"] if r["id"] == tid)
    assert (row["tokens"], row["main_tokens"], row["subagent_tokens"], row["circling"]) == (151_000, 1000, 150_000, False)
    world.session("s-b", "2026-10-02T10:00:00.000Z", "2026-10-02T10:00:00.000Z", f"again {tid}", main=(79_000,))
    spend._cache.clear()
    got = spend_of(world, tid)
    assert (got["main_tokens"], got["circling"]) == (80_000, True)   # the main share at the limit


def test_a_sessions_ticket_set_is_read_once_until_the_session_grows(world, monkeypatch):
    tid, other = world.issue(), world.issue(title="other")
    world.session("s-a", T0, T0, f"Fix {tid}", main=(1000,))
    au = spend.agent_usage()
    real, texts = au._usage, []

    def counting(sql, params=()):
        if "SELECT session_id, role, content FROM messages" in sql:
            texts.append(params)
        return real(sql, params)

    monkeypatch.setattr(au, "_usage", counting)
    assert spend_of(world, tid)["tokens"] == 1000 and len(texts) == 1
    spend._cache.clear()   # the ticket's 60 s figure gone; the session's ticket set is kept
    assert spend_of(world, tid)["tokens"] == 1000 and len(texts) == 1
    conn = world.conv.get_connection()
    world.conv.insert_message(conn, "s-a-more", "s-a", "assistant", f"also {other}", T0, sequence_num=9)
    conn.commit()
    conn.close()
    spend._cache.clear()
    assert spend_of(world, tid)["tokens"] == 500 and len(texts) == 2   # the session grew: read again


def test_attempts_are_the_fix_rounds_the_user_saw(world):
    tid = world.issue()
    url = f"/api/issues/{tid}/verify"
    assert spend_of(world, tid)["attempts"] == 0           # never handed over
    world.park(tid)
    assert spend_of(world, tid)["attempts"] == 1           # the first fix, waiting for the check
    assert world.call("POST", url, {"result": "still broken", "note": "wraps"})[0] == 200
    assert spend_of(world, tid)["attempts"] == 2           # open again after one still broken
    world.park(tid)
    assert world.call("POST", url, {"result": "still broken"})[0] == 200
    world.park(tid)
    got = spend_of(world, tid)
    assert (got["attempts"], got["circling"]) == (3, True)  # 3 == the default limit
    assert world.call("POST", url, {"result": "verified"})[0] == 200
    assert spend_of(world, tid)["attempts"] == 3           # verified: no new round
    row = next(r for r in world.call("GET", "/api/issues?spend=1")[1]["issues"] if r["id"] == tid)
    assert (row["attempts"], row["circling"]) == (3, True)


def test_circling_at_each_limit_and_the_per_project_setting(world):
    tid, btid = world.issue(), world.issue(project="beta")
    world.session("s-a", T0, T0, f"{tid} {btid}", main=(6000,))
    world.session("s-b", "2026-10-02T10:00:00.000Z", "2026-10-02T10:00:00.000Z", f"{tid} {btid}", main=(4000,))
    world.park(tid)
    assert world.call("POST", f"/api/issues/{tid}/verify", {"result": "still broken"})[0] == 200
    got = spend_of(world, tid)
    assert (got["attempts"], got["tokens"], got["circling"]) == (2, 5000, False)   # under the default 3 / 80k

    def limit(attempts, tokens_k):
        code, got = world.call("PUT", "/api/settings", {"circle_limit": {"alpha": {"attempts": attempts,
                                                                                   "tokens_k": tokens_k}}})
        assert code == 200, got
        return got

    assert limit(2, 80)["circle_limit"]["alpha"] == {"attempts": 2, "tokens_k": 80}
    got = spend_of(world, tid)
    assert got["circling"] is True and got["limit"] == {"attempts": 2, "tokens_k": 80}   # attempts == limit
    limit(3, 5)
    assert spend_of(world, tid)["circling"] is True    # 5000 tokens == 5k
    limit(3, 6)
    assert spend_of(world, tid)["circling"] is False   # 5000 < 6k and 2 < 3
    limit(3, 5)
    rows = {r["id"]: r for r in world.call("GET", "/api/issues?spend=1")[1]["issues"]}
    assert rows[tid]["circling"] is True and rows[btid]["circling"] is False   # beta keeps the default
    assert (rows[btid]["tokens"], rows[btid]["attempts"]) == (5000, 0)
    assert spend_of(world, btid)["limit"] == {"attempts": 3, "tokens_k": 80}


def test_the_circle_limit_setting_defaults_saves_resets_and_refuses(world, tmp_path):
    code, got = world.call("GET", "/api/settings")
    default = {"attempts": 3, "tokens_k": 80}
    assert code == 200 and got["circle_limit"] == {"simplex_mind": default, "alpha": default, "beta": default}
    assert not (world.data / "settings.json").exists()
    for bad in ({"alpha": {"attempts": 0, "tokens_k": 80}}, {"alpha": {"attempts": 3}},
                {"alpha": {"attempts": "3", "tokens_k": 80}}, {"alpha": {"attempts": True, "tokens_k": 80}},
                {"alpha": {"attempts": 3, "tokens_k": 80, "x": 1}}, {"nosuch": default}, ["alpha"]):
        assert world.call("PUT", "/api/settings", {"circle_limit": bad})[0] == 400, bad
    assert world.call("PUT", "/api/settings", {})[0] == 400
    assert world.call("PUT", "/api/settings", {"circle_limit": {}, "other": 1})[0] == 400
    # a bad folder beside a good limit: nothing is written
    assert world.call("PUT", "/api/settings", {"watch_folder": str(tmp_path / "missing"),
                                               "circle_limit": {"alpha": {"attempts": 5, "tokens_k": 9}}})[0] == 400
    assert world.call("PUT", "/api/settings", {"circle_limit": {"alpha": {"attempts": 5, "tokens_k": 9}}},
                      EVIL)[0] == 403
    assert not (world.data / "settings.json").exists()
    code, got = world.call("PUT", "/api/settings", {"circle_limit": {"alpha": {"attempts": 5, "tokens_k": 9}}})
    assert code == 200 and got["circle_limit"]["alpha"] == {"attempts": 5, "tokens_k": 9}
    assert got["circle_limit"]["beta"] == default
    shots = tmp_path / "shots"
    shots.mkdir()
    assert world.call("PUT", "/api/settings", {"watch_folder": str(shots)})[0] == 200   # keeps the limit
    stored = json.loads((world.data / "settings.json").read_text())
    assert stored == {"circle_limit": {"alpha": {"attempts": 5, "tokens_k": 9}}, "watch_folder": str(shots.resolve())}
    code, got = world.call("PUT", "/api/settings", {"circle_limit": {"alpha": None}})
    assert code == 200 and got["circle_limit"]["alpha"] == default
    assert world.live.request("GET", "/api/settings", token=False).status == 401


# -- verify

def test_verify_needs_pending_user_verification_and_a_good_body(world):
    tid = world.issue()
    url = f"/api/issues/{tid}/verify"
    code, got = world.call("POST", url, {"result": "verified"})
    assert code == 409 and "is open" in got["error"]
    world.park(tid)
    for bad in ({"result": "fixed"}, {}, {"result": "verified", "x": 1}, {"result": "verified", "note": 5}):
        assert world.call("POST", url, bad)[0] == 400, bad
    assert world.call("POST", url, {"result": "verified"}, EVIL)[0] == 403
    assert world.live.request("POST", url, token=False).status == 401
    assert world.ticket(tid)["status"] == "pending_user_verification"
    assert world.call("POST", "/api/issues/ALPH-T9-999/verify", {"result": "verified"})[0] == 404


def test_verified_closes_with_the_users_words_and_writes_its_own_note(world):
    tid = world.issue()
    world.park(tid)
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified", "note": " Countdown fits now "})
    assert code == 200 and got["status"] == "done"
    notes = world.ticket(tid)["notes"]
    assert 'CLOSURE CONFIRMED BY USER (verbatim): "Countdown fits now"' in notes   # the brain's audit note
    assert re.search(r"\] Verified in the dashboard \(\d{4}-\d\d-\d\d \d\d:\d\d\): Countdown fits now$", notes)
    assert got["notes"] == notes
    tid2 = world.issue(title="second")
    world.park(tid2)
    assert world.call("POST", f"/api/issues/{tid2}/verify", {"result": "verified", "note": None})[1]["status"] == "done"
    default = "Verified by the user in the dashboard after comparing before and after"
    assert issue_routes.VERIFIED_DEFAULT == default
    assert f'"{default}"' in world.ticket(tid2)["notes"] and world.ticket(tid2)["notes"].endswith(f"): {default}")
    assert world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified"})[0] == 409   # done now


def test_still_broken_reopens_notes_and_puts_the_text_first_in_actual(world):
    tid = world.issue()
    world.park(tid)
    before = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    code, got = world.call("POST", f"/api/issues/{tid}/verify",
                           {"result": "still broken", "note": "Countdown still wraps at 1280px\r\nand at 1100px"})
    after = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    assert code == 200 and got["status"] == "open"
    assert got["actual"] == "Countdown still wraps at 1280px\nand at 1100px\n\nWraps at 1280px."
    assert (got["expected"], got["repro"], got["area"]) == ("Stays on one row.", ["Open it", "Resize"], "Pass panel")
    t = world.ticket(tid)
    assert t["status"] == "open" and "Countdown still wraps at 1280px\nand at 1100px\n\nWraps at 1280px." in t["description"]
    assert any(f"Still broken ({stamp}): Countdown still wraps at 1280px\nand at 1100px" in t["notes"]
               for stamp in {before, after})
    # an issue with no Actual gets the text alone
    tid2 = world.issue(title="no actual", actual="")
    world.park(tid2)
    assert world.call("POST", f"/api/issues/{tid2}/verify", {"result": "still broken", "note": "x"})[1]["actual"] == "x"


def test_still_broken_without_text_reopens_and_leaves_actual(world):
    tid = world.issue()
    world.park(tid)
    description = world.ticket(tid)["description"]
    for note in ("   ", None):
        code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "still broken", "note": note})
        assert code == 200 and got["status"] == "open" and got["actual"] == "Wraps at 1280px."
        t = world.ticket(tid)
        assert t["description"] == description
        assert re.search(r"\] Still broken \(\d{4}-\d\d-\d\d \d\d:\d\d\)$", t["notes"])
        world.park(tid)
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "still broken"})
    assert code == 200
    entries = spend_of(world, tid)["history"]
    assert [(h["result"], h["summary"]) for h in entries] == [("still broken", "")] * 3


def test_the_note_is_retried_once_after_the_status_is_written(world, monkeypatch):
    monkeypatch.setattr(issue_routes, "NOTE_RETRY_S", 0)
    real, calls = world.tdb.append_note, []

    def locked_once(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise sqlite3.OperationalError("database is locked")
        return real(*args, **kwargs)

    tid = world.issue()
    world.park(tid)
    monkeypatch.setattr(world.tdb, "append_note", locked_once)
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified", "note": "fits"})
    assert code == 200 and "warning" not in got and len(calls) == 2
    assert world.ticket(tid)["notes"].endswith("): fits") and got["notes"] == world.ticket(tid)["notes"]


def test_a_note_that_cannot_be_written_is_a_warning_and_the_status_stays(world, monkeypatch):
    monkeypatch.setattr(issue_routes, "NOTE_RETRY_S", 0)
    calls = []

    def refused(*args, **kwargs):
        calls.append(args)
        return {"success": False, "error": "database is locked"}

    tid, tid2 = world.issue(), world.issue(title="second")
    world.park(tid)
    world.park(tid2)
    monkeypatch.setattr(world.tdb, "append_note", refused)
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified", "note": "fits"})
    assert code == 200 and got["status"] == "done" and len(calls) == 2
    assert got["warning"] == (f"{tid} is done, but its Verified history entry could not be written to the ticket's notes; "
                              "the attempt count will not include this round")
    assert world.ticket(tid)["status"] == "done" and "Verified in the dashboard" not in world.ticket(tid)["notes"]
    code, got = world.call("POST", f"/api/issues/{tid2}/verify", {"result": "still broken", "note": "wraps"})
    assert code == 200 and got["status"] == "open" and got["actual"].startswith("wraps\n\n")
    assert got["warning"] == (f"{tid2} is open, but its Still broken history entry could not be written to the ticket's "
                              "notes; the attempt count will not include this round")


def test_an_open_findings_refusal_is_409_with_a_sentence_and_the_brains_text_and_changes_nothing(world):
    tid = world.issue()
    world.park(tid)
    assert world.tdb.add_finding(tid, "still clips at 1100px", target="alpha")["success"]
    before = world.ticket(tid)
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified", "note": "fine"})
    assert code == 409 and set(got) == {"error", "detail"}
    assert got["error"] == (f"{tid} has an open finding F1: resolve it first: fixed, accepted as a limit, or moved "
                            f"to its own ticket (ask your agent), then verify again")
    assert "--resolve-finding" not in got["error"] and "--resolve-finding" in got["detail"]
    assert got["detail"].startswith("[closure-guard]") and "F1" in got["detail"] and "still clips at 1100px" in got["detail"]
    after = world.ticket(tid)
    assert (after["status"], after["notes"], after["description"], after["updated_at"]) == \
        (before["status"], before["notes"], before["description"], before["updated_at"])


def test_the_sentence_names_only_the_open_findings(world):
    tid = world.issue()
    for text in ("one", "two", "three"):
        assert world.tdb.add_finding(tid, text, target="alpha")["success"]
    for seq in (1, 2, 3):
        assert world.tdb.resolve_finding(tid, seq, "fixed", target="alpha")["success"]
    world.park(tid)
    for text in ("four", "five"):
        assert world.tdb.add_finding(tid, text, target="alpha")["success"]
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified"})
    assert code == 409 and got["error"] == (f"{tid} has open findings F4, F5: resolve them first: fixed, accepted as a limit, "
                                       f"or moved to their own ticket (ask your agent), then verify again")


def test_any_other_refusal_is_409_with_the_brains_own_text(world, monkeypatch):
    tid = world.issue()
    world.park(tid)
    text = f"[closure-guard] {tid} is user-facing and has no checklist recorded"
    monkeypatch.setattr(world.tdb, "update_ticket", lambda *a, **k: {"success": False, "error": text})
    code, got = world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified"})
    assert (code, got) == (409, {"error": text})


def test_history_is_newest_first_with_the_verify_notes(world):
    tid = world.issue()
    world.session("s-old", T0, "2026-10-01T10:20:00.000Z", f"fix {tid}", main=(10,))
    world.session("s-future", "2030-01-01T00:00:00.000Z", "2030-01-01T01:00:00.000Z", f"later {tid}", main=(20,))
    world.park(tid)
    assert world.call("POST", f"/api/issues/{tid}/verify", {"result": "still broken", "note": "wraps"})[0] == 200
    time.sleep(1.1)   # the brain stamps notes to the second
    world.park(tid)
    assert world.call("POST", f"/api/issues/{tid}/verify", {"result": "verified", "note": "fits"})[0] == 200
    got = spend_of(world, tid)["history"]
    assert [(h["session"], h["result"], h["summary"]) for h in got] == [
        ("s-future", "worked on", f"later {tid}"), (None, "verified", "fits"), (None, "still broken", "wraps"),
        ("s-old", "worked on", f"fix {tid}")]
    assert got[1]["tokens"] == 0 and got[1]["files"] == [] and got[1]["when"].endswith("Z")
    # a Won't fix the dashboard set is not a Verified entry
    tid2 = world.issue(title="won't")
    assert world.call("PATCH", f"/api/issues/{tid2}", {"status": "wont_fix", "reason": "by design"})[0] == 200
    assert spend_of(world, tid2)["history"] == []


def test_closures_confirmed_from_the_cli_are_not_verified_entries(world):
    wont, done = world.issue(title="cli won't"), world.issue(title="cli done")
    for tid in (wont, done):
        world.park(tid)
    got = world.tdb.update_ticket(wont, target="alpha", status="wont_fix", user_confirmed="not a bug, leave it")
    assert got["success"] and 'CLOSURE CONFIRMED BY USER (verbatim): "not a bug, leave it"' in got["ticket"]["notes"]
    got = world.tdb.update_ticket(done, target="alpha", status="done", user_confirmed="works now")
    assert got["success"]
    assert spend_of(world, wont)["history"] == [] and spend_of(world, done)["history"] == []


# -- the after screenshot

def capture_at(world: World, ts: float, issue: str | None = None) -> str:
    cid = world.store().add(png(), f"shot-{ts}.png", ts)["id"]
    if issue:
        world.store().set_issue(cid, issue)
    return cid


def test_after_is_the_newest_capture_after_the_before_screenshot_not_attached_elsewhere(world):
    base = datetime(2026, 10, 2, 9, 40, tzinfo=timezone.utc).timestamp()
    before = capture_at(world, base)
    tid, other = world.issue(capture=before), world.issue(title="other")
    capture_at(world, base - 5)                  # older than the before screenshot
    capture_at(world, base + 3)
    pick = capture_at(world, base + 4)
    capture_at(world, base + 9, issue=other)     # attached to another issue
    # a session that mentions the ticket and is still running: its times are not read (R-D31 amended)
    world.session("s-late", "2026-10-02T09:41:00.000Z", "2026-10-02T23:00:00.000Z", f"{tid}", main=(1,))
    code, got = world.call("GET", f"/api/issues/{tid}/after")
    assert code == 200 and got["since"] == "2026-10-02T09:40:00Z"
    assert got["capture"]["id"] == pick and got["capture"] == world.store().get(pick)
    mine = capture_at(world, base + 5, issue=tid)   # attached to this issue: may be picked
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["capture"]["id"] == mine


def test_after_skips_a_capture_another_open_issues_write_up_holds(world, monkeypatch):
    """A capture with no link that another open issue's write-up names (piece 5's bare Unassigned) is
    that issue's, so it is not picked; a done issue's write-up holds nothing (DASH-D1-009)."""
    base = datetime(2026, 10, 2, 9, 40, tzinfo=timezone.utc).timestamp()
    tid = world.issue(capture=capture_at(world, base))
    free = capture_at(world, base + 3)
    named = capture_at(world, base + 6)
    other = world.issue(title="other", capture=named)
    assert world.call("PATCH", f"/api/captures/{named}", {"issue": None})[0] == 200   # the link left empty
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["capture"]["id"] == free
    got = world.tdb.update_ticket(other, target="alpha", status="done", user_confirmed="works now")
    assert got["success"], got
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["capture"]["id"] == named
    # the write-ups are read only when a candidate has no link
    calls = []
    real = issue_routes.writeup_holders
    monkeypatch.setattr(issue_routes, "writeup_holders", lambda *a: calls.append(a) or real(*a))
    world.store().set_issue(free, tid)
    world.store().set_issue(named, tid)
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["capture"]["id"] == named
    assert calls == []


def test_after_without_a_before_screenshot_counts_from_the_tickets_creation(world):
    tid = world.issue()
    created = spend.instant(world.ticket(tid)["created_at"])
    code, got = world.call("GET", f"/api/issues/{tid}/after")
    assert code == 200 and got == {"capture": None, "since": spend.iso(created)}
    capture_at(world, created.timestamp() - 30)
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["capture"] is None
    capture_at(world, created.timestamp() + 30)
    later = capture_at(world, created.timestamp() + 60)
    time.sleep(1.1)   # the brain stamps to the second
    world.park(tid)   # updated_at moves on; the anchor stays the creation
    assert world.ticket(tid)["updated_at"] != world.ticket(tid)["created_at"]
    got = world.call("GET", f"/api/issues/{tid}/after")[1]
    assert got["capture"]["id"] == later and got["since"] == spend.iso(created)
    # a before screenshot whose capture is gone counts from the creation too
    gone = capture_at(world, created.timestamp() + 90)
    tid2 = world.issue(title="gone", capture=gone)
    (world.store().root / f"{gone}.json").unlink()
    assert world.call("GET", f"/api/issues/{tid2}/after")[1]["since"] == spend.iso(spend.instant(world.ticket(tid2)["created_at"]))


# -- no conversation database, and one from before the token measure

def test_no_conversation_database_is_zero_spend_and_nothing_is_created(world):
    tid = world.issue()
    path = Path(world.conv.DB_PATH)
    assert not path.exists()
    got = spend_of(world, tid)
    assert (got["tokens"], got["attempts"], got["sessions"], got["circling"], got["history"]) == (0, 0, 0, False, [])
    row = world.call("GET", "/api/issues?spend=1")[1]["issues"][0]
    assert (row["tokens"], row["attempts"], row["sessions"], row["circling"]) == (0, 0, 0, False)
    assert world.call("GET", f"/api/issues/{tid}/after")[1]["since"] == spend.iso(spend.instant(world.ticket(tid)["created_at"]))
    assert not path.exists()


def test_a_conversation_database_from_before_the_token_measure_is_503(world):
    tid = world.issue()
    path = Path(world.conv.DB_PATH)
    con = sqlite3.connect(path)
    con.execute("PRAGMA user_version = 4")
    con.close()
    code, got = world.call("GET", f"/api/issues/{tid}/spend")
    assert code == 503 and "simplex history ingest" in got["error"]
    assert world.call("GET", "/api/issues?spend=1")[0] == 503
    assert world.call("GET", "/api/issues")[0] == 200
    assert world.call("GET", f"/api/issues/{tid}/after")[0] == 200   # the after-pick reads no session


# -- failed steps

CHECKLIST = textwrap.dedent("""\
    # Round

    ## A

    - [ ] **A1. First step**
          Pass: ok
    - [ ] **A2. Second step**
    - [ ] **A3. Third step**
    - [ ] **A4. Fourth step**
    """)


def put_marks(world: World, date: str, name: str, marks: dict) -> None:
    text = (world.alpha / "testing" / date / name).read_bytes()
    body = {"marks": marks, "sha256": hashlib.sha256(text).hexdigest(), "saved_at": 1}
    code, got = world.call("PUT", f"/api/checklists/alpha/{date}/{name}/marks", body)
    assert code == 200, got


def test_failed_steps_are_the_fail_marks_of_pending_checklists(world):
    old, new = "01-2026-10-16_one-manual-tests.md", "02-2026-10-17_two-manual-tests.md"
    for date, name in (("2026-10-16", old), ("2026-10-17", new)):
        (world.alpha / "testing" / date).mkdir(parents=True)
        (world.alpha / "testing" / date / name).write_text(CHECKLIST)
    fp = {s["id"]: s["fp"] for s in checklist_steps.steps(CHECKLIST)}
    put_marks(world, "2026-10-16", old, {
        "A1": {"state": "fail", "seen": "broke", "fp": fp["A1"], "issue": "ALPH-T9-001"},
        "A2": {"state": "pass", "seen": "", "fp": fp["A2"]},
        "A3": {"state": "fail", "seen": "", "fp": "00000000000000"},   # made on another text of A3
        "A4": {"state": "fail", "seen": "also", "fp": fp["A4"]},
        "Z9": {"state": "fail", "seen": "", "fp": fp["A1"]},           # no such step
    })
    put_marks(world, "2026-10-17", new, {"A2": {"state": "fail", "seen": "", "fp": fp["A2"]}})
    # a completed checklist's marks are never listed
    done = world.alpha / "testing" / "2026-10-15" / "completed"
    done.mkdir(parents=True)
    (done / "03-2026-10-15_done-manual-tests.md").write_text(CHECKLIST)
    marks_dir = world.data / "marks" / "alpha" / "2026-10-15"
    marks_dir.mkdir(parents=True)
    (marks_dir / "03-2026-10-15_done-manual-tests.md.json").write_text(json.dumps(
        {"sha256": "0" * 64, "saved_at": 1, "marks": {"A1": {"state": "fail", "seen": "", "fp": fp["A1"]}}}))
    code, got = world.call("GET", "/api/verify/failed-steps")
    assert code == 200
    assert got == [
        {"project": "alpha", "date": "2026-10-17", "name": new, "path_rel": f"testing/2026-10-17/{new}",
         "step_id": "A2", "title": "Second step", "seen": "", "issue": None},
        {"project": "alpha", "date": "2026-10-16", "name": old, "path_rel": f"testing/2026-10-16/{old}",
         "step_id": "A1", "title": "First step", "seen": "broke", "issue": "ALPH-T9-001"},
        {"project": "alpha", "date": "2026-10-16", "name": old, "path_rel": f"testing/2026-10-16/{old}",
         "step_id": "A4", "title": "Fourth step", "seen": "also", "issue": None},
    ]
    assert world.live.request("GET", "/api/verify/failed-steps", token=False).status == 401


def test_failed_steps_name_the_path_as_the_checklist_list_does_through_a_symlinked_project(world, tmp_brain,
                                                                                         tmp_path):
    link = tmp_path / "alpha-link"
    link.symlink_to(world.alpha, target_is_directory=True)
    text = tmp_brain.projects_yaml.read_text().replace(f"path: {world.alpha}\n", f"path: {link}\n")
    tmp_brain.projects_yaml.write_text(text)
    name = "01-2026-10-16_one-manual-tests.md"
    (world.alpha / "testing" / "2026-10-16").mkdir(parents=True)
    (world.alpha / "testing" / "2026-10-16" / name).write_text(CHECKLIST)
    fp = {s["id"]: s["fp"] for s in checklist_steps.steps(CHECKLIST)}
    put_marks(world, "2026-10-16", name, {"A1": {"state": "fail", "seen": "", "fp": fp["A1"]}})
    (row,) = world.call("GET", "/api/verify/failed-steps")[1]
    listed = next(r for r in world.call("GET", "/api/checklists?project=alpha")[1] if r["name"] == name)
    assert row["path_rel"] == listed["path_rel"] == f"testing/2026-10-16/{name}"


def test_new_routes_need_the_token(world):
    tid = world.issue()
    for method, path in (("GET", f"/api/issues/{tid}/spend"), ("GET", f"/api/issues/{tid}/after"),
                         ("POST", f"/api/issues/{tid}/verify"), ("GET", "/api/issues?spend=1")):
        assert world.live.request(method, path, token=False).status == 401
