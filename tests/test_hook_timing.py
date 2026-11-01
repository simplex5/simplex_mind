"""`simplex hooks timing` (SIMP-D1-188): per hook the count, median, p90 and
max of the invocation rows' duration_ms in hooks.db, over an inclusive UTC
date range, read-only. Every test builds its own hooks.db in a temp folder."""
import sqlite3

from memory import hook_state, hook_timing
from simplex_cli import cli


def _hooks_db(tmp_path, rows):
    """A hooks.db with hook_state's schema and `rows` [(hook, check, duration_ms, created_at)]."""
    path = tmp_path / "hooks.db"
    con = sqlite3.connect(path)
    con.executescript(hook_state._SCHEMA)
    con.executemany("INSERT INTO hook_events (session_id, hook, check_name, outcome, duration_ms, created_at) "
                    "VALUES ('s1', ?, ?, 'fired', ?, ?)", rows)
    con.commit()
    con.close()
    return path


ROWS = ([("memory_recall", "invocation", ms, "2026-10-20 10:00:00") for ms in (100, 200, 300, 400, 1000)]
        + [("memory_recall", "invocation", 50, "2026-10-22 23:59:59"),
           ("memory_recall", "invocation", None, "2026-10-21 10:00:00"),     # no duration: left out
           ("memory_recall", "cadence", 9999, "2026-10-21 10:00:00"),         # a check row, not a run
           ("protocol_gate", "invocation", 30, "2026-10-21 00:00:00"),
           ("protocol_gate", "invocation", 70, "2026-10-23 00:00:00")])


def test_hooks_timing_counts_median_p90_and_max_per_hook(tmp_path, capsys):
    db = _hooks_db(tmp_path, ROWS)
    before = db.read_bytes()
    rows = hook_timing.timings(db)
    assert rows == [{"hook": "memory_recall", "count": 6, "median_ms": 250.0, "p90_ms": 700.0, "max_ms": 1000},
                    {"hook": "protocol_gate", "count": 2, "median_ms": 50.0, "p90_ms": 66.0, "max_ms": 70}]
    assert hook_timing.main(["--db", str(db)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"Hook run times in {db}, the first row to the last row (UTC, inclusive):"
    assert out[1].split() == ["hook", "count", "median", "ms", "p90", "ms", "max", "ms"]
    assert out[2].split() == ["memory_recall", "6", "250.0", "700.0", "1000.0"]
    assert out[3].split() == ["protocol_gate", "2", "50.0", "66.0", "70.0"]
    assert db.read_bytes() == before                                   # read-only


def test_hooks_timing_takes_an_inclusive_utc_date_range_and_one_hook(tmp_path, capsys):
    db = _hooks_db(tmp_path, ROWS)
    # 2026-10-21 to 2026-10-22: the 23:59:59 row of the 22nd counts, the 20th and the 23rd do not.
    assert hook_timing.timings(db, since="2026-10-21", until="2026-10-22") == [
        {"hook": "memory_recall", "count": 1, "median_ms": 50, "p90_ms": 50, "max_ms": 50},
        {"hook": "protocol_gate", "count": 1, "median_ms": 30, "p90_ms": 30, "max_ms": 30}]
    assert [r["hook"] for r in hook_timing.timings(db, hook="protocol_gate")] == ["protocol_gate"]
    assert hook_timing.timings(db, hook="protocol_gate", since="2026-10-23")[0]["count"] == 1
    assert hook_timing.main(["--db", str(db), "--since", "2026-10-22", "--until", "2026-10-21"]) == 2
    assert "is after --until" in capsys.readouterr().err


def test_hooks_timing_says_so_for_an_empty_range_and_a_missing_db(tmp_path, capsys, monkeypatch):
    db = _hooks_db(tmp_path, ROWS)
    assert hook_timing.main(["--db", str(db), "--since", "2026-11-01", "--hook", "memory_recall"]) == 0
    assert capsys.readouterr().out.strip() == (f"No invocation rows with a duration for hook memory_recall in {db}, "
                                               f"2026-11-01 to the last row (UTC, inclusive).")
    # --db defaults to hook_state.DB_PATH (conftest's temp file, not there yet).
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "none" / "hooks.db")
    assert hook_timing.main([]) == 1
    assert capsys.readouterr().out.strip() == f"ERROR no hooks.db at {tmp_path / 'none' / 'hooks.db'}"
    assert not (tmp_path / "none").exists()


def test_the_cli_routes_hooks_timing(tmp_path, capsys):
    assert cli.COMMANDS[("hooks", "timing")] == ("memory.hook_timing", [])
    db = _hooks_db(tmp_path, ROWS)
    assert cli.main(["hooks", "timing", "--db", str(db), "--hook", "protocol_gate"]) == 0
    assert capsys.readouterr().out.splitlines()[2].split() == ["protocol_gate", "2", "50.0", "66.0", "70.0"]
