"""Sessions (DASH-D1-030, DASH-D1-033): /api/sessions, /api/sessions/:id and /events over a temporary
brain (conftest.py tmp_brain).

The conversation history is written the way the brain writes it: Claude Code transcripts (JSONL) in
a temporary home's ~/.claude/projects/<launch folder>/, read in by the brain's own ingester
(conversation_ingest.ingest_file, ingest_subagent_file). Hooks.db and memory.db are written through
hook_state.log_recall / set_state and memory_db.add_entry. Only a row's launch folder is cleared by
hand, to stand for a row ingested before the ingester recorded it (test rig)."""

import hashlib
import json
import sqlite3
import sys
import textwrap
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pytest

from server import sessions
from server.routes import sessions as session_routes

NOW = datetime(2026, 10, 17, 12, 0, 0, tzinfo=timezone.utc)


def at(seconds_before: float) -> str:
    """A transcript timestamp `seconds_before` NOW."""
    t = NOW.timestamp() - seconds_before
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "000Z"


# -- transcript records, in Claude Code's shape (the fields conversation_ingest reads)

def prompt(sid: str, uuid: str, when: str, text, branch: str, cwd: Path) -> dict:
    return {"type": "user", "sessionId": sid, "uuid": uuid, "timestamp": when, "gitBranch": branch,
            "cwd": str(cwd), "message": {"role": "user", "content": text}}


def reply(sid: str, uuid: str, when: str, branch: str, msg_id: str, usage: tuple, text: str = "",
          tools: tuple = (), model: str = "claude-opus-5-5") -> dict:
    """An assistant record: `usage` is (input, output, cache creation, cache read)."""
    content = ([{"type": "text", "text": text}] if text else []) + [
        {"type": "tool_use", "id": tid, "name": name, "input": inp} for tid, name, inp in tools]
    i, o, cc, cr = usage
    return {"type": "assistant", "sessionId": sid, "uuid": uuid, "timestamp": when, "gitBranch": branch,
            "message": {"id": msg_id, "role": "assistant", "model": model, "content": content,
                        "usage": {"input_tokens": i, "output_tokens": o, "cache_creation_input_tokens": cc,
                                  "cache_read_input_tokens": cr}}}


def result(sid: str, uuid: str, when: str, branch: str, tool_id: str, text: str, error: bool = False) -> dict:
    return {"type": "user", "sessionId": sid, "uuid": uuid, "timestamp": when, "gitBranch": branch,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_id,
                                                     "content": text, "is_error": error}]}}


@dataclass
class World:
    tmp_brain: object
    live: object
    home: Path
    alpha: Path
    beta: Path
    conv: object        # conversation.conversation_db (the copy agent_usage reads through)
    ingest: object      # the bare conversation_ingest (memory_tree._conversation_modules)

    def folder(self, cwd: Path) -> Path:
        """The transcript folder Claude Code names after a launch folder (every non-alphanumeric -> '-')."""
        name = "".join(c if c.isascii() and c.isalnum() else "-" for c in str(cwd.resolve()))
        return self.home / ".claude" / "projects" / name

    def transcript(self, cwd: Path, sid: str, records: list[dict]) -> Path:
        path = self.folder(cwd) / f"{sid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for r in records:
                fh.write(json.dumps(r) + "\n")
        conn = self.conv.get_connection()
        try:
            self.ingest.ingest_file(conn, str(path))
        finally:
            conn.close()
        return path

    def subagent(self, cwd: Path, sid: str, agent: str, agent_type: str, records: list[dict]) -> None:
        path = self.folder(cwd) / sid / "subagents" / f"agent-{agent}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(".meta.json").write_text(json.dumps({"agentType": agent_type}))
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        conn = self.conv.get_connection()
        try:
            self.ingest.ingest_subagent_file(conn, str(path))
        finally:
            conn.close()

    def forget_folder(self, sid: str) -> None:
        """Test rig: the session's ingest_state row as a row ingested before the launch folder was kept."""
        conn = self.conv.get_connection()
        try:
            conn.execute("UPDATE ingest_state SET source_dir = '' WHERE file_name = ?", (f"{sid}.jsonl",))
            conn.commit()
        finally:
            conn.close()

    def get(self, path: str):
        res = self.live.request("GET", path)
        body = json.loads(res.body) if res.body[:1] in (b"{", b"[") else res.text
        return res.status, body


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(sessions, "_rows_cache", {})
    monkeypatch.setattr(sessions, "_session_cache", {})
    monkeypatch.setattr(session_routes, "now", lambda: NOW)


@pytest.fixture
def world(tmp_brain, tmp_path, live, monkeypatch) -> World:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))          # Path.home(): where ~/.claude/projects is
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
    tmp_brain.modules["project_resolver"].load_projects(refresh=True)
    conv = sys.modules["conversation.conversation_db"]
    assert Path(conv.DB_PATH).is_relative_to(tmp_path)
    ingest, bare = tmp_brain.modules["memory.memory_tree"]._conversation_modules()
    assert Path(bare.DB_PATH).is_relative_to(tmp_path)
    return World(tmp_brain, live, home, alpha, beta, conv, ingest)


def simple(world: World, cwd: Path, sid: str, branch: str, text: str = "hello", seconds_before: float = 3600,
           usage: tuple = (10, 5, 0, 0)) -> None:
    """A session of one prompt and one answer, the answer `seconds_before` NOW."""
    world.transcript(cwd, sid, [
        prompt(sid, f"{sid}-u1", at(seconds_before + 10), text, branch, cwd),
        reply(sid, f"{sid}-a1", at(seconds_before), branch, f"{sid}-m1", usage, text="ok"),
    ])


def listed(world: World, query: str = "") -> dict:
    code, got = world.get("/api/sessions" + query)
    assert code == 200, got
    return got


def by_id(got: dict) -> dict:
    return {s["id"]: s for s in got["sessions"]}


# -- the project match

def test_the_project_is_the_launch_folder_and_in_the_brain_its_branch(world):
    brain = world.tmp_brain.root
    simple(world, world.alpha, "s-alpha", "main")                    # launched in alpha's folder
    simple(world, brain, "s-brain-beta", "beta-branch")              # launched in the brain on beta's branch
    simple(world, brain, "s-brain-master", "master")                 # the brain itself
    simple(world, world.alpha, "s-legacy-beta", "beta-branch")       # folder not recorded, beta's branch
    world.forget_folder("s-legacy-beta")
    simple(world, world.beta, "s-legacy-master", "master")           # folder not recorded, a brain branch
    world.forget_folder("s-legacy-master")
    simple(world, world.home / "elsewhere", "s-other", "feature/x")  # an unregistered folder
    got = by_id(listed(world))
    assert {k: v["project"] for k, v in got.items()} == {
        "s-alpha": "alpha", "s-brain-beta": "beta", "s-brain-master": "simplex_mind",
        "s-legacy-beta": "beta", "s-legacy-master": None, "s-other": None}
    counts = listed(world)["projects"]
    assert counts[0] == {"name": "beta", "sessions": 2}
    assert {c["name"]: c["sessions"] for c in counts} == {"beta": 2, None: 2, "alpha": 1, "simplex_mind": 1}


# -- tokens

def test_tokens_are_fresh_tokens_counted_once_per_response_with_the_total_beside_them(world):
    sid = "s-tok"
    cwd = world.alpha
    world.transcript(cwd, sid, [
        prompt(sid, "u1", at(500), "count me", "main", cwd),
        # one API response written as two records: the first with a partial figure, the last with the full one
        reply(sid, "a1", at(490), "main", "m1", (100, 1, 0, 0), text="part"),
        reply(sid, "a2", at(489), "main", "m1", (100, 20, 300, 4000), tools=(("toolu_1", "Bash", {"command": "ls"}),)),
        result(sid, "r1", at(488), "main", "toolu_1", "a.txt"),
        reply(sid, "a3", at(480), "main", "m2", (5, 7, 0, 9000), text="done"),
    ])
    world.subagent(cwd, sid, "ag1", "implementer", [
        reply(sid, "sa1", at(470), "main", "sm1", (1000, 50, 0, 200_000), text="sub"),
    ])
    s = by_id(listed(world))[sid]
    # fresh: input + cache creation + output, no cache reads (the Issues screen's measure, R-D30)
    main, sub = (100 + 20 + 300) + (5 + 7 + 0), 1000 + 50
    assert (s["tokens"], s["subagent_tokens"]) == (main + sub, sub)
    # the total with cache reads (simplex cost's figure), the second number
    main_total, sub_total = main + 4000 + 9000, sub + 200_000
    assert (s["total_tokens"], s["subagent_total_tokens"], s["subagents"]) == (main_total + sub_total, sub_total, 1)
    # the context: the largest main-session response's input + cache (the subagent's 201k is its own context)
    assert (s["context"], s["window"]) == (9005, 200_000)
    assert (s["messages"], s["tool_calls"]) == (5, 1)
    code, d = world.get(f"/api/sessions/{sid}")
    assert code == 200
    assert d["session"]["tokens"] == main + sub
    assert d["details"]["subagents"] == [{"type": "implementer", "agents": 1, "tokens": sub, "total_tokens": sub_total}]
    assert d["details"]["models"] == [{"model": "claude-opus-5-5", "responses": 2}]


def test_a_response_over_200k_means_the_1m_window(world):
    simple(world, world.alpha, "s-big", "main", usage=(1, 1, 0, 250_000))
    s = by_id(listed(world))["s-big"]
    assert (s["context"], s["window"]) == (250_001, 1_000_000)
    d = world.get("/api/sessions/s-big")[1]["details"]
    assert (d["context"], d["window"]) == (250_001, 1_000_000)
    assert "statusline" in d["window_source"] and "not recorded" in d["window_source"]


# -- running or done

def test_running_while_the_last_message_is_under_two_minutes_old(world):
    simple(world, world.alpha, "s-now", "main", seconds_before=60)
    simple(world, world.alpha, "s-edge", "main", seconds_before=120)
    simple(world, world.alpha, "s-old", "main", seconds_before=3600)
    got = by_id(listed(world))
    assert [got[k]["status"] for k in ("s-now", "s-edge", "s-old")] == ["running", "done", "done"]
    assert [s["id"] for s in listed(world, "?status=running")["sessions"]] == ["s-now"]
    assert {s["id"] for s in listed(world, "?status=done")["sessions"]} == {"s-edge", "s-old"}
    assert listed(world, "?status=running,done")["total"] == 3
    assert listed(world, "?status=done")["statuses"] == {"running": 1, "done": 2}   # every session, whatever the filters
    assert world.get("/api/sessions?status=paused")[0] == 400


# -- the list: sort, filters, search, paging

def test_the_list_sorts_filters_searches_and_pages_on_the_server(world):
    simple(world, world.alpha, "s-a", "main", text="Fix ALPH-T9-001 pass panel", seconds_before=3000, usage=(500, 0, 0, 0))
    simple(world, world.alpha, "s-b", "main", text="tidy the readme", seconds_before=2000, usage=(50, 0, 0, 0))
    world.transcript(world.beta, "s-c", [
        prompt("s-c", "c1", at(1010), "campfire smoke", "main", world.beta),
        reply("s-c", "c2", at(1005), "main", "cm1", (5, 0, 0, 0), text="one"),
        reply("s-c", "c3", at(1000), "main", "cm2", (5, 0, 0, 0), text="two"),
    ])
    ids = lambda q: [s["id"] for s in listed(world, q)["sessions"]]   # noqa: E731
    assert ids("") == ["s-c", "s-b", "s-a"]                            # started, newest first
    assert ids("?dir=asc") == ["s-a", "s-b", "s-c"]
    assert ids("?sort=tokens") == ["s-a", "s-b", "s-c"]
    assert ids("?sort=tokens&dir=asc") == ["s-c", "s-b", "s-a"]
    assert ids("?sort=messages") == ["s-c", "s-b", "s-a"]              # 3, then 2 and 2 by start
    assert ids("?project=beta") == ["s-c"]
    assert ids("?project=alpha,beta&dir=asc") == ["s-a", "s-b", "s-c"]
    assert ids("?project=none") == []
    assert ids("?tickets=yes") == ["s-a"]
    assert ids("?tickets=no") == ["s-c", "s-b"]
    assert listed(world, "?tickets=no")["with_tickets"] == 1
    assert ids("?q=README") == ["s-b"]                                  # the title, case-blind
    assert ids("?q=alph-t9-001") == ["s-a"]                             # a keyword
    assert ids("?q=smoke&project=alpha") == []                          # AND across keys
    page = listed(world, "?limit=2&offset=1")
    assert ([s["id"] for s in page["sessions"]], page["total"]) == (["s-b", "s-a"], 3)
    a = by_id(listed(world))["s-a"]
    assert (a["title"], a["tickets"], a["files"]) == ("Fix ALPH-T9-001 pass panel", ["ALPH-T9-001"], [])
    for bad in ("?sort=cost", "?dir=up", "?tickets=maybe", "?limit=x", "?offset=-1"):
        assert world.get("/api/sessions" + bad)[0] == 400, bad


def test_a_long_first_prompt_is_cut_for_the_title_and_given_as_the_header_keeps_it_in_the_details(world):
    text = "word " * 60
    simple(world, world.alpha, "s-long", "main", text=text)
    s = by_id(listed(world))["s-long"]
    assert len(s["title"]) == sessions.TITLE_CHARS and s["title"].endswith("…")
    assert world.get("/api/sessions/s-long")[1]["details"]["prompt"] == " ".join(text.split())[:world.conv.HEADER_PROMPT_CHARS].rstrip()


# -- the events

def events_world(world: World) -> str:
    sid, cwd, br = "s-ev", world.alpha, "main"
    world.transcript(cwd, sid, [
        prompt(sid, "u1", at(100), "run the tests", br, cwd),
        reply(sid, "a1", at(99), br, "m1", (1, 1, 0, 0), text="Running them.",
              tools=(("toolu_ok", "Bash", {"command": "pytest"}), ("toolu_bad", "Edit", {"file_path": "/r/app.py"}))),
        result(sid, "r1", at(98), br, "toolu_ok", "3 passed"),
        result(sid, "r2", at(97), br, "toolu_bad", "old_string not found", error=True),
        prompt(sid, "u2", at(96), "<task-notification>agent done</task-notification>", br, cwd),
        reply(sid, "a2", at(95), br, "m2", (1, 1, 0, 0), tools=(("toolu_w", "Write", {"file_path": "/r/app.py"}),)),
        result(sid, "r3", at(94), br, "toolu_w", "written"),
    ])
    return sid


def test_the_transcript_rows_map_to_log_kinds_with_tool_results_ok_or_error(world):
    sid = events_world(world)
    code, got = world.get(f"/api/sessions/{sid}/events")
    assert code == 200
    rows = [(e["kind"], e["text"], e["call"]) for e in got["events"]]
    assert rows == [
        ("user", "run the tests", None),
        ("agent", "Running them.", None),
        ("tool", "[tool_use: Bash] command: pytest", "toolu_ok"),
        ("tool", "[tool_use: Edit] file_path: /r/app.py", "toolu_bad"),
        ("ok", "[tool_result: Bash] 3 passed", "toolu_ok"),
        ("error", "[tool_result ERROR: Edit] old_string not found", "toolu_bad"),
        ("warn", "<task-notification>agent done</task-notification>", None),
        ("tool", "[tool_use: Write] file_path: /r/app.py", "toolu_w"),
        ("ok", "[tool_result: Write] written", "toolu_w"),
    ]
    assert got["counts"] == {"user": 1, "agent": 1, "tool": 3, "ok": 2, "warn": 1, "error": 1}
    assert got["total"] == 9 and all("raw" not in e for e in got["events"])
    assert [e["n"] for e in got["events"]] == list(range(9))
    assert got["events"][0]["at"] == at(100)


def test_events_filter_by_kind_and_call_and_page(world):
    sid = events_world(world)
    got = world.get(f"/api/sessions/{sid}/events?kind=ok,error")[1]
    assert ([e["kind"] for e in got["events"]], got["total"]) == (["ok", "error", "ok"], 3)
    assert got["counts"]["tool"] == 3                                  # counts stay the whole session's
    call = world.get(f"/api/sessions/{sid}/events?call=toolu_bad")[1]
    assert [e["kind"] for e in call["events"]] == ["tool", "error"]
    raw = call["events"][1]["raw"]
    assert (raw["role"], raw["kind"], raw["content"]) == ("user", "tool_result", "[tool_result ERROR: Edit] old_string not found")
    page = world.get(f"/api/sessions/{sid}/events?offset=2&limit=3")[1]
    assert ([e["n"] for e in page["events"]], page["total"], page["offset"]) == ([2, 3, 4], 9, 2)
    assert world.get(f"/api/sessions/{sid}/events?kind=chat")[0] == 400
    assert world.get("/api/sessions/nope/events")[0] == 404


def test_the_details_name_the_files_changed_and_what_the_history_does_not_hold(world):
    sid = events_world(world)
    d = world.get(f"/api/sessions/{sid}")[1]
    assert d["details"]["files_changed"] == [{"path": "/r/app.py", "edits": 2}]
    assert d["session"]["files"] == ["app.py"]
    assert {n["field"] for n in d["details"]["not_recorded"]} == {"tests", "diff"}
    assert d["details"]["branch"] == "main" and d["details"]["summary"] is None
    assert world.get("/api/sessions/nope")[0] == 404


# -- memory in context

def bookkeeping(mdb) -> list:
    """Every memory file's access log size and access counts."""
    out = []
    for path in mdb.store_files():
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            out.append((con.execute("SELECT COUNT(*) FROM memory_access_log").fetchone()[0],
                        con.execute("SELECT SUM(access_count) FROM memory_entries").fetchone()[0]))
        finally:
            con.close()
    return out


def test_memory_in_context_is_what_recall_injected_with_each_entry_s_first_line(world, memory_layout):
    simple(world, world.alpha, "s-mem", "main")
    mdb = world.tmp_brain.modules["memory.memory_db"]
    hs = world.tmp_brain.modules["memory.hook_state"]

    def add(text, entry_type, scope):
        res = mdb.add_entry(text, entry_type=entry_type, scope=scope)
        assert res["success"], res
        return res["id"] if "id" in res else res["entry"]["id"]

    one = add("Sessions read the history\nsecond line", "fact", "simplex_mind")
    two = add("\n  The brain's branch picks the project", "decision", "you")
    con = sqlite3.connect(mdb.locate_entry(one)["store"])   # test rig only: the id it had before the text ids
    con.execute("UPDATE memory_entries SET old_id = 471 WHERE id = ?", (one,))
    con.commit()
    con.close()
    assert hs.log_recall("s-mem", "a prompt", injected=[one]) is not None
    # a state written before the text ids holds whole numbers: 471 is `one` again, 9999 names no entry
    assert hs.set_state("memory_recall", "s-mem", {"injected": [two, 471, 9999]})
    hs.log_recall("s-other", "a prompt", injected=[two])
    before = bookkeeping(mdb)
    got = world.get("/api/sessions/s-mem")[1]["details"]["memory_in_context"]
    got = [{k: v for k, v in m.items() if k != "importance"} for m in got]
    assert got == [{"id": "9999", "type": None, "first_line": None},
                   {"id": one, "type": "fact", "first_line": "Sessions read the history"},
                   {"id": two, "type": "decision", "first_line": "The brain's branch picks the project"}]
    assert bookkeeping(mdb) == before            # no access bookkeeping (R-D3)


def test_no_hooks_database_is_no_memory_in_context_and_none_is_created(world):
    simple(world, world.alpha, "s-quiet", "main")
    hooks = Path(world.tmp_brain.modules["memory.hook_state"].DB_PATH)
    assert not hooks.exists()
    assert world.get("/api/sessions/s-quiet")[1]["details"]["memory_in_context"] == []
    assert not hooks.exists()


# -- the database: absent, old, never written

def test_no_conversation_database_is_an_empty_list_with_a_notice_and_none_is_created(world):
    path = Path(world.conv.DB_PATH)
    assert not path.exists()
    got = listed(world)
    assert (got["sessions"], got["total"], got["projects"], got["with_tickets"]) == ([], 0, [], 0)
    assert "No conversation history yet" in got["notice"] and str(path) in got["notice"]
    assert world.get("/api/sessions/s-x")[0] == 404
    assert world.get("/api/sessions/s-x/events")[0] == 404
    assert not path.exists()


def test_a_database_from_before_the_token_measure_is_503_with_the_brain_s_text(world):
    simple(world, world.alpha, "s-old-db", "main")
    con = sqlite3.connect(world.conv.DB_PATH)
    con.execute("PRAGMA user_version = 4")
    con.close()
    for path in ("/api/sessions", "/api/sessions/s-old-db", "/api/sessions/s-old-db/events"):
        code, got = world.get(path)
        assert code == 503 and "simplex history ingest" in got["error"], path


def test_reads_write_nothing_to_the_conversation_database(world):
    sid = events_world(world)
    path = Path(world.conv.DB_PATH)
    con = sqlite3.connect(path)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()

    def state():
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return [c.execute(f"SELECT COUNT(*), MAX(rowid) FROM {t}").fetchone()
                    for t in ("sessions", "messages", "message_usage", "ingest_state")] + [
                c.execute("PRAGMA user_version").fetchone()]
        finally:
            c.close()

    wal = Path(str(path) + "-wal")

    def files():
        """The main file's and the -wal's bytes: a write through a connection in WAL mode lands in the -wal
        (and stays there while a connection is open), so the main file alone would not show it."""
        return (hashlib.sha1(path.read_bytes()).hexdigest(),
                hashlib.sha1(wal.read_bytes()).hexdigest() if wal.exists() else None)

    before_files, before = files(), state()
    keep_open = sqlite3.connect(path)   # an open connection, as the hooks hold: a write would stay in the -wal
    keep_open.execute("SELECT COUNT(*) FROM sessions").fetchall()
    try:
        for p in ("/api/sessions", f"/api/sessions/{sid}", f"/api/sessions/{sid}/events",
                  f"/api/sessions/{sid}/events?call=toolu_ok", "/api/sessions?q=x&sort=tokens"):
            assert world.get(p)[0] == 200, p
        during = files()
    finally:
        keep_open.close()
    empty = hashlib.sha1(b"").hexdigest()          # a -wal opened by the reads but holding no frame
    assert during[0] == before_files[0]
    assert during[1] in (None, empty, before_files[1])
    assert state() == before
    assert files()[0] == before_files[0]


# -- caching

def test_the_list_is_read_again_only_when_the_database_changes(world, monkeypatch):
    simple(world, world.alpha, "s-1", "main")
    reads = []
    real = sessions._read_rows
    monkeypatch.setattr(sessions, "_read_rows", lambda projects: reads.append(1) or real(projects))
    assert listed(world)["total"] == 1
    assert listed(world)["total"] == 1
    assert len(reads) == 1
    simple(world, world.alpha, "s-2", "main")
    assert listed(world)["total"] == 2
    assert len(reads) == 2


def test_an_ended_session_s_events_are_answered_from_memory(world, monkeypatch):
    sid = events_world(world)
    reads = []
    real = sessions._read_events
    monkeypatch.setattr(sessions, "_read_events", lambda s: reads.append(s) or real(s))
    for _ in range(3):
        assert world.get(f"/api/sessions/{sid}/events")[0] == 200
    assert reads == [sid]


# -- the rulings of 2026-10-17: last activity, subagents, started bands, automated sessions, recall logging

def test_last_activity_sorts_by_the_last_message(world):
    world.transcript(world.alpha, "s-long", [
        prompt("s-long", "l1", at(5000), "long one", "main", world.alpha),
        reply("s-long", "l2", at(100), "main", "lm", (1, 1, 0, 0), text="still here"),
    ])
    simple(world, world.alpha, "s-new", "main", seconds_before=1000)
    ids = lambda q: [s["id"] for s in listed(world, q)["sessions"]]   # noqa: E731
    assert ids("") == ["s-new", "s-long"]                 # started: s-long began first
    assert ids("?sort=last") == ["s-long", "s-new"]       # but spoke last
    assert ids("?sort=last&dir=asc") == ["s-new", "s-long"]


def test_has_subagents_filters_and_counts(world):
    simple(world, world.alpha, "s-sub", "main")
    world.subagent(world.alpha, "s-sub", "ag", "code-reviewer", [reply("s-sub", "x1", at(3000), "main", "xm", (1, 1, 0, 0), text="r")])
    simple(world, world.alpha, "s-alone", "main")
    assert [s["id"] for s in listed(world, "?subagents=yes")["sessions"]] == ["s-sub"]
    assert [s["id"] for s in listed(world, "?subagents=no")["sessions"]] == ["s-alone"]
    assert listed(world, "?subagents=no")["with_subagents"] == 1
    assert world.get("/api/sessions?subagents=maybe")[0] == 400


def test_started_bands_by_the_browser_s_calendar_days(world):
    # NOW is 2026-10-17 12:00 UTC. In UTC, today began at 00:00, so the start at 23:00 UTC the day
    # before (s-y) is in the last 7 days. In a zone 13 hours behind UTC (tz=780) it is 23:00 on the 16th
    # there, its day began at 13:00 UTC on the 16th, and s-y is today.
    simple(world, world.alpha, "s-today", "main", seconds_before=30 * 60 - 10)          # 11:30 UTC
    simple(world, world.alpha, "s-3d", "main", seconds_before=3 * 86400)
    simple(world, world.alpha, "s-20d", "main", seconds_before=20 * 86400)
    simple(world, world.alpha, "s-90d", "main", seconds_before=90 * 86400)
    simple(world, world.alpha, "s-y", "main", seconds_before=13 * 3600)                 # 23:00 UTC the day before
    ids = lambda q: sorted(s["id"] for s in listed(world, q)["sessions"])   # noqa: E731
    assert ids("?started=today") == ["s-today"]
    assert ids("?started=7d") == ["s-3d", "s-today", "s-y"]
    assert ids("?started=30d") == ["s-20d", "s-3d", "s-today", "s-y"]
    assert ids("?started=older") == ["s-90d"]
    assert ids("?started=today,older") == ["s-90d", "s-today"]
    assert listed(world)["started"] == {"today": 1, "7d": 3, "30d": 4, "older": 1}
    assert ids("?started=today&tz=780") == ["s-today", "s-y"]
    for bad in ("?started=week", "?tz=abc", "?tz=2000"):
        assert world.get("/api/sessions" + bad)[0] == 400, bad


def automated_world(world: World) -> None:
    simple(world, world.alpha, "s-human", "main", text="a real prompt")
    # an automated run: its only user text is one the harness wrote (conversation_db.is_harness_row)
    world.transcript(world.alpha, "s-bot", [
        prompt("s-bot", "b1", at(3000), "Review this change for security vulnerabilities.", "main", world.alpha),
        reply("s-bot", "b2", at(2990), "main", "bm", (3, 3, 0, 0), text="Credit balance is too low"),
    ])
    simple(world, world.beta, "s-human-b", "main", text="another real prompt")


def test_automated_sessions_are_hidden_unless_shown_and_the_hidden_are_counted(world):
    automated_world(world)
    got = listed(world)
    assert sorted(s["id"] for s in got["sessions"]) == ["s-human", "s-human-b"]
    assert (got["total"], got["hidden"], got["automated"]) == (2, 1, 1)
    assert {p["name"]: p["sessions"] for p in got["projects"]} == {"alpha": 1, "beta": 1}   # counts leave them out too
    assert listed(world, "?project=beta")["hidden"] == 0                                    # none of beta's is hidden
    shown = listed(world, "?automated=show")
    assert sorted(s["id"] for s in shown["sessions"]) == ["s-bot", "s-human", "s-human-b"]
    assert (shown["hidden"], {p["name"]: p["sessions"] for p in shown["projects"]}) == (0, {"alpha": 2, "beta": 1})
    bot = by_id(shown)["s-bot"]
    assert (bot["automated"], bot["title"]) == (True, "(no user prompt)")
    assert by_id(shown)["s-human"]["automated"] is False
    assert world.get("/api/sessions/s-bot")[0] == 200                                       # it still opens
    assert world.get("/api/sessions?automated=yes")[0] == 400


def test_a_session_older_than_the_recall_log_is_marked(world):
    simple(world, world.alpha, "s-before", "main", seconds_before=5 * 3600)   # ended 07:00 UTC
    simple(world, world.alpha, "s-after", "main", seconds_before=3600)        # ended 11:00 UTC
    d = lambda sid: world.get(f"/api/sessions/{sid}")[1]["details"]   # noqa: E731
    assert (d("s-after")["predates_recall_log"], d("s-after")["recall_logged_since"]) == (True, None)   # no recall_log at all
    hs = world.tmp_brain.modules["memory.hook_state"]
    row = hs.log_recall("s-other", "a prompt", injected=[1])
    con = sqlite3.connect(hs.DB_PATH)   # test rig: date the oldest row on NOW's day, 09:00 UTC
    con.execute("UPDATE recall_log SET created_at = '2026-10-17 09:00:00' WHERE id = ?", (row,))
    con.commit()
    con.close()
    assert (d("s-after")["predates_recall_log"], d("s-after")["recall_logged_since"]) == (False, "2026-10-17 09:00:00")
    assert d("s-before")["predates_recall_log"] is True


def test_a_session_without_a_stored_header_is_not_automated_and_says_so(world):
    simple(world, world.alpha, "s-legacy", "main", text="an old prompt")
    simple(world, world.alpha, "s-new", "main", text="a new prompt")
    conn = world.conv.get_connection()   # test rig: a session ingested before headers were stored
    conn.execute("UPDATE sessions SET header = NULL, keywords = NULL WHERE session_id = 's-legacy'")
    conn.commit()
    conn.close()
    got = listed(world)
    legacy = by_id(got)["s-legacy"]
    assert (legacy["title"], legacy["header_built"], legacy["automated"]) == ("(no stored header)", False, False)
    assert by_id(got)["s-new"]["header_built"] is True
    assert (got["total"], got["hidden"], got["without_header"], got["automated"]) == (2, 0, 1, 0)
    assert listed(world, "?project=beta")["without_header"] == 0


# -- fix round 1 (review of 2026-10-17)

def test_one_header_parser_serves_spend_and_sessions():
    from server import spend
    header = "Fix ALPH-T9-001 · tickets: kept · not a part · tickets: ALPH-T9-001, BETA-T9-002 · edited: a.py, b.ts"
    assert spend.header_parts(header) == ("Fix ALPH-T9-001 · tickets: kept · not a part", ["ALPH-T9-001", "BETA-T9-002"], ["a.py", "b.ts"])
    assert spend.header_parts("(no user prompt)") == ("(no user prompt)", [], [])
    assert spend.header_parts(None) == ("", [], [])
    assert spend.split_header("p" * 300 + " · edited: x.md") == ("p" * spend.HEADER_PROMPT_CHARS, ["x.md"])


def test_a_session_with_recorded_recall_ids_does_not_predate_the_record(world):
    simple(world, world.alpha, "s-state", "main", seconds_before=5 * 3600)    # ended 07:00 UTC
    simple(world, world.alpha, "s-none", "main", seconds_before=5 * 3600)
    hs = world.tmp_brain.modules["memory.hook_state"]
    assert hs.set_state("memory_recall", "s-state", {"injected": [7]})
    row = hs.log_recall("s-later", "a prompt", injected=[8])
    con = sqlite3.connect(hs.DB_PATH)   # test rig: the state row dates from 06:00, the recall_log row from 09:00
    con.execute("UPDATE hook_session_state SET updated_at = '2026-10-17 06:00:00' WHERE session_id = 's-state'")
    con.execute("UPDATE recall_log SET created_at = '2026-10-17 09:00:00' WHERE id = ?", (row,))
    con.commit()
    con.close()
    d = lambda sid: world.get(f"/api/sessions/{sid}")[1]["details"]   # noqa: E731
    state = d("s-state")
    assert (state["predates_recall_log"], [m["id"] for m in state["memory_in_context"]]) == (False, ["7"])
    assert state["recall_logged_since"] == "2026-10-17 06:00:00"                     # the oldest of both records
    assert d("s-none")["predates_recall_log"] is False                                # ended 07:00, after 06:00
    simple(world, world.alpha, "s-old", "main", seconds_before=8 * 3600)              # ended 04:00
    assert d("s-old")["predates_recall_log"] is True


def test_tool_calls_carry_their_tool_and_result_and_filter_and_sort(world):
    sid = events_world(world)
    got = world.get(f"/api/sessions/{sid}/events?kind=tool")[1]
    assert [(e["tool"], e["result"]) for e in got["events"]] == [("Bash", "ok"), ("Edit", "error"), ("Write", "ok")]
    assert got["tools"] == {"Bash": 1, "Edit": 1, "Write": 1}
    assert got["results"] == {"ok": 2, "error": 1, "none": 0}
    calls = lambda q: [e["call"] for e in world.get(f"/api/sessions/{sid}/events?kind=tool{q}")[1]["events"]]   # noqa: E731
    assert calls("&tool=Edit,Write") == ["toolu_bad", "toolu_w"]
    assert calls("&result=error") == ["toolu_bad"]
    assert calls("&result=ok&tool=Write") == ["toolu_w"]
    assert calls("&sort=tool&dir=desc") == ["toolu_w", "toolu_bad", "toolu_ok"]
    assert calls("&dir=desc") == ["toolu_w", "toolu_bad", "toolu_ok"]                # newest first
    every = world.get(f"/api/sessions/{sid}/events?dir=desc")[1]["events"]
    assert [e["n"] for e in every] == list(range(8, -1, -1))
    assert every[0]["tool"] == "Write" and every[-1]["tool"] is None
    for bad in ("?result=maybe", "?sort=size", "?dir=up"):
        assert world.get(f"/api/sessions/{sid}/events{bad}")[0] == 400, bad


def test_a_call_with_no_stored_result_is_none(world):
    sid, cwd = "s-cut", world.alpha
    world.transcript(cwd, sid, [
        prompt(sid, "u1", at(100), "go", "main", cwd),
        reply(sid, "a1", at(99), "main", "m1", (1, 1, 0, 0), tools=(("toolu_cut", "Bash", {"command": "sleep 9"}),)),
    ])
    got = world.get(f"/api/sessions/{sid}/events?kind=tool&result=none")[1]
    assert [(e["call"], e["result"]) for e in got["events"]] == [("toolu_cut", "none")]


def test_every_row_of_a_session_longer_than_the_answer_cap_is_reached_by_offset(world):
    from server.routes.common import LIMIT_MAX
    sid, cwd, n = "s-huge", world.alpha, LIMIT_MAX + 150
    world.transcript(cwd, sid, [prompt(sid, f"h{k}", at(10_000 - k), f"line {k}", "main", cwd) for k in range(n)])
    first = world.get(f"/api/sessions/{sid}/events?limit=0")[1]
    assert (len(first["events"]), first["total"]) == (LIMIT_MAX, n)                     # one answer stops at the cap
    tail = world.get(f"/api/sessions/{sid}/events?offset={LIMIT_MAX}&limit=200")[1]
    assert [e["text"] for e in tail["events"]][-1] == f"line {n - 1}" and len(tail["events"]) == 150
    newest = world.get(f"/api/sessions/{sid}/events?dir=desc&limit=1")[1]["events"]
    assert newest[0]["text"] == f"line {n - 1}"


def test_search_does_not_match_the_placeholder_titles(world):
    automated_world(world)
    simple(world, world.alpha, "s-legacy", "main", text="an old prompt")
    conn = world.conv.get_connection()
    conn.execute("UPDATE sessions SET header = NULL, keywords = NULL WHERE session_id = 's-legacy'")
    conn.commit()
    conn.close()
    for word in ("stored", "header", "user prompt"):
        assert listed(world, f"?q={word.replace(' ', '+')}&automated=show")["total"] == 0, word
    assert sorted(s["id"] for s in listed(world, "?q=real")["sessions"]) == ["s-human", "s-human-b"]   # real prompts still match


def test_the_hidden_automated_sessions_among_the_rows_shown_are_counted(world):
    # newest first: human-1, bot-1, human-2, bot-2, bot-3
    simple(world, world.alpha, "h1", "main", text="first human", seconds_before=100)
    for sid, when in (("b1", 200), ("b2", 400), ("b3", 500)):
        world.transcript(world.alpha, sid, [
            prompt(sid, sid + "u", at(when + 10), "Review this change for security vulnerabilities.", "main", world.alpha),
            reply(sid, sid + "a", at(when), "main", sid + "m", (1, 1, 0, 0), text="Credit balance is too low"),
        ])
    simple(world, world.alpha, "h2", "main", text="second human", seconds_before=300)
    one = listed(world, "?limit=1")
    assert ([s["id"] for s in one["sessions"]], one["hidden"], one["hidden_here"]) == (["h1"], 3, 0)
    two = listed(world, "?limit=2")
    assert ([s["id"] for s in two["sessions"]], two["hidden_here"]) == (["h1", "h2"], 1)
    assert listed(world, "?limit=8")["hidden_here"] == 3                       # past the last row shown: all of them
    assert listed(world, "?automated=show")["hidden_here"] == 0


def test_memory_in_context_carries_each_entry_s_importance(world, memory_layout):
    simple(world, world.alpha, "s-imp", "main")
    mdb = world.tmp_brain.modules["memory.memory_db"]
    res = mdb.add_entry("Important one", entry_type="decision", scope="alpha", importance=9)
    mid = res["id"] if "id" in res else res["entry"]["id"]
    world.tmp_brain.modules["memory.hook_state"].log_recall("s-imp", "p", injected=[mid, 4242])
    got = world.get("/api/sessions/s-imp")[1]["details"]["memory_in_context"]
    assert got == [{"id": "4242", "type": None, "importance": None, "first_line": None},
                   {"id": mid, "type": "decision", "importance": 9, "first_line": "Important one"}]
