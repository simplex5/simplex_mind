"""eval_run.py (SIMP-D1-188): this checkout's memory code on copies of another
checkout's data. The fixture builds a "main checkout" in a temp folder (a
projects.yaml, hooks.db, conversation_history.db, tickets.db and a memory.db
from before v7 with a tree), makes its files read-only and records every
open, sqlite3 connect and process start while the tool runs (an audit hook):
prepare opens the main checkout's files for reading only, exec and split-copy
open nothing there at all."""
import json
import os
import sqlite3
import stat
import sys
import textwrap
from pathlib import Path

import pytest

from _common import run_migrations
from memory import eval_run, hook_state, memory_db, memory_recall, memory_tree, recall_eval

PROMPT = "why does the navmesh bake change the walkable layer for every agent"
_LOG = {"events": None}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def _audit(event, args):
    log = _LOG["events"]
    if log is None:
        return
    if event == "open":
        log.append(("open", args[0], args[1], args[2]))
    elif event == "sqlite3.connect":
        log.append(("connect", args[0], None, None))
    elif event == "subprocess.Popen":
        log.append(("popen", args[1], None, None))


sys.addaudithook(_audit)        # once per process; records only while a test sets _LOG["events"]


class _Recording:
    def __enter__(self):
        _LOG["events"] = []
        return _LOG["events"]

    def __exit__(self, *exc):
        _LOG["events"] = None


def _under(value, folder: Path) -> bool:
    if isinstance(value, int):
        return False
    text = os.fsdecode(value) if isinstance(value, (bytes, os.PathLike)) else str(value)
    if text.startswith("file:"):
        text = text[len("file:"):].split("?", 1)[0]
    try:
        path = Path(text).resolve()
    except (OSError, ValueError):
        return False
    folder = folder.resolve()
    return path == folder or folder in path.parents


def _writes(event) -> bool:
    kind, _, mode, flags = event
    if kind != "open":
        return False
    if isinstance(mode, str):
        return any(c in mode for c in "wax+")
    return bool((flags or 0) & WRITE_FLAGS)


def _files(folder: Path) -> dict:
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture
def main_checkout(tmp_path):
    """A main checkout with read-only data files; yields its path and restores
    the permissions so the temp folder can be removed."""
    main = tmp_path / "main"
    proj = tmp_path / "proj_alpha"
    (proj / "database").mkdir(parents=True)
    (main / "database" / "memory").mkdir(parents=True)
    (main / "projects.yaml").write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {proj.as_posix()}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
    """), encoding="utf-8")
    (main / "database" / "config.json").write_text("{}\n", encoding="utf-8")
    con = sqlite3.connect(main / "database" / "hooks.db")
    con.executescript(hook_state._SCHEMA)
    con.close()
    # conversation_history.db with one user message, through conversation_db's own schema.
    _, cdb = memory_tree._conversation_modules()
    with pytest.MonkeyPatch.context() as mp:      # its own: the suite's isolation patches stay in place
        mp.setattr(cdb, "DB_PATH", main / "database" / "conversation_history.db")
        con = cdb.get_connection()
        cdb.upsert_session(con, "s1", source_file="s1.jsonl", git_branch="develop")
        cdb.insert_message(con, "u1", "s1", "user", PROMPT, "2026-10-05T10:00:00.000Z", sequence_num=1, kind="text")
        con.commit()
        con.execute("PRAGMA journal_mode=DELETE")
        con.close()
    con = sqlite3.connect(main / "database" / "tickets.db")
    con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, title TEXT, subject TEXT)")
    con.commit()
    con.close()
    # memory.db at v6: integer ids, a 'global' and an alpha memory, a tree with a node and a link.
    con = sqlite3.connect(main / "database" / "memory" / "memory.db")
    assert run_migrations(con, memory_db.MIGRATIONS[:6]) == 6
    for n, (scope, text) in enumerate((("alpha", "The navmesh bake uses the walkable layer only."),
                                       ("global", "The release checklist runs on Fridays.")), 1):
        con.execute("INSERT INTO memory_entries (id, type, content, importance, scope, created_at, updated_at) "
                    "VALUES (?, 'fact', ?, 7, ?, '2026-09-01 00:00:00', '2026-09-0%d 00:00:00')" % n, (n, text, scope))
    con.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES ('alpha', 'alpha', NULL, 'alpha')")
    con.execute("INSERT INTO memory_nodes (path, scope, parent_path, name) VALUES "
                "('alpha/navigation', 'alpha', 'alpha', 'navigation')")
    con.execute("INSERT INTO node_keywords (node_id, term, source) VALUES (2, 'navmesh', 'name')")
    con.execute("INSERT INTO memory_node_links (entry_id, node_id, source) VALUES (1, 2, 'backfill')")
    con.commit()
    con.close()
    paths = [p for p in main.rglob("*")]
    for p in paths:
        if p.is_file():
            os.chmod(p, stat.S_IREAD)
    if os.name != "nt":
        for p in [main] + [p for p in paths if p.is_dir()]:
            os.chmod(p, stat.S_IREAD | stat.S_IEXEC)
    yield main
    for p in [main] + paths:
        os.chmod(p, stat.S_IRWXU)


def _count(path, sql):
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        return con.execute(sql).fetchone()
    finally:
        con.close()


@pytest.fixture
def prepared(tmp_path, main_checkout, capsys):
    run = tmp_path / "run"
    before = _files(main_checkout)
    with _Recording() as events:
        assert eval_run.main(["prepare", "--main", str(main_checkout), "--run", str(run)]) == 0
    printed = capsys.readouterr().out
    assert _files(main_checkout) == before
    return type("P", (), {"main": main_checkout, "run": run, "events": list(events), "printed": printed,
                          "before": before})


def test_prepare_copies_the_main_checkout_reading_it_only_and_makes_the_memory_copies(prepared):
    main, run = prepared.main, prepared.run
    # Nothing under main opened for writing, every sqlite3 connect there read-only.
    there = [e for e in prepared.events if _under(e[1], main)]
    assert there and not [e for e in there if _writes(e)]
    assert all("mode=ro" in str(e[1]) for e in there if e[0] == "connect")
    base = run / "main-copy"
    for rel in ("projects.yaml", "database/config.json", "database/hooks.db", "database/conversation_history.db",
                "database/tickets.db", "database/memory/memory.db"):
        assert (base / rel).is_file(), rel
    assert (base / "projects.yaml").read_bytes() == (main / "projects.yaml").read_bytes()
    record = json.loads((run / "prepare.json").read_text(encoding="utf-8"))
    assert record["main"] == main.resolve().as_posix() and record["branch"] is None     # not a git checkout
    mem = run / "memory"
    old, old_notree, new, new_notree = (mem / n for n in ("old.db", "old-notree.db", "new.db", "new-notree.db"))
    assert _count(old, "PRAGMA user_version") == (6,)
    assert _count(old, "SELECT group_concat(id) FROM memory_entries") == ("1,2",)
    assert _count(old, "SELECT COUNT(*) FROM memory_node_links") == (1,)
    for copy in (old_notree, new_notree):
        assert _count(copy, "SELECT (SELECT COUNT(*) FROM memory_nodes) + (SELECT COUNT(*) FROM memory_node_links)"
                            " + (SELECT COUNT(*) FROM node_keywords)") == (0,)
    current = memory_db.MIGRATIONS[-1][0]
    for copy in (new, new_notree):
        assert _count(copy, "PRAGMA user_version") == (current,)
        assert _count(copy, "SELECT group_concat(old_id || '=' || id, ' ') FROM memory_entries ORDER BY rowid") == (
            "1=ALPH-M-T9-001 2=SIMP-M-T9-001",)
    assert _count(new, "SELECT COUNT(*) FROM memory_node_links") != (0,)
    for path in (old, old_notree, new, new_notree):
        assert f"{path} (sha256 " in prepared.printed
    assert "before 2 rows, newest updated_at 2026-09-02 00:00:00" in prepared.printed
    assert "after  2 rows, newest updated_at 2026-09-02 00:00:00 (unchanged)" in prepared.printed
    assert prepared.printed.strip().endswith(f"OK run folder ready: {run.resolve()}")
    # The module constants are back where they were.
    assert Path(hook_state.DB_PATH).name == "isolated-hooks.db"


def test_prepare_refuses_a_run_folder_that_holds_files_or_the_main_checkout(tmp_path, main_checkout, capsys):
    run = tmp_path / "busy"
    run.mkdir()
    (run / "x").write_text("x", encoding="utf-8")
    assert eval_run.main(["prepare", "--main", str(main_checkout), "--run", str(run)]) == 1
    assert "already holds files" in capsys.readouterr().out
    assert eval_run.main(["prepare", "--main", str(main_checkout), "--run", str(main_checkout / "database" / "r")]) == 1
    assert "inside its database/ folder" in capsys.readouterr().out


def test_exec_runs_recall_eval_on_the_copies_and_opens_nothing_in_the_main_checkout(prepared, monkeypatch, capsys):
    ingest, cdb = memory_tree._conversation_modules()
    monkeypatch.setattr(ingest, "_transcript_dirs_for", lambda path: [])     # nothing under the home folder
    isolated = (hook_state.DB_PATH, cdb.DB_PATH, memory_db.DB_PATH)
    out = prepared.run / "sample.json"
    with _Recording() as events:
        assert eval_run.main(["exec", "--run", str(prepared.run), "--", "recall_eval", "sample", "--n", "5",
                              "--since", "2026-10-01", "--out", str(out)]) == 0
    assert not [e for e in events if _under(e[1], prepared.main)]
    # The message is in the copy of the main checkout's history, not in the test's own (isolated) one.
    sample = json.loads(out.read_text(encoding="utf-8"))
    assert [m["prompt"] for m in sample["messages"]] == [PROMPT]
    assert _files(prepared.main) == prepared.before
    assert (hook_state.DB_PATH, cdb.DB_PATH, memory_db.DB_PATH) == isolated
    # recall_timing too, on the migrated copy: the copy is left as it was.
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [1.0, 0.0, 0.0])
    new = prepared.run / "memory" / "new.db"
    before = new.read_bytes()
    with _Recording() as events:
        assert eval_run.main(["exec", "--run", str(prepared.run), "--", "recall_timing", "--code-root",
                              str(eval_run.CODE_ROOT), "--sample", str(out), "--db", str(new), "--repeats", "1",
                              "--out", str(prepared.run / "timing.json")]) == 0
    assert not [e for e in events if _under(e[1], prepared.main)]
    assert capsys.readouterr().out.splitlines()[-1].startswith(f"OK {eval_run.CODE_ROOT.resolve().as_posix()} n=1 ")
    assert new.read_bytes() == before


def test_exec_refuses_a_store_outside_the_run_folder_and_another_code_root(prepared, tmp_path, capsys):
    run = str(prepared.run)
    outside = tmp_path / "elsewhere.db"
    inside = prepared.run / "memory" / "old.db"
    for args in (["pool", "--sample", "s.json", "--db", str(outside), "--tree-db", str(inside)],
                 ["pool", "--sample", "s.json", "--db", str(inside), "--tree-db", f"addr={outside}"],
                 ["pool", "--sample", "s.json", "--db", str(inside), f"--tree-db={outside}"],
                 ["merge", "--pool", "a=x", "--pool", "b=y", f"--id-map={outside}"]):
        assert eval_run.main(["exec", "--run", run, "--", "recall_eval", *args]) == 1
        assert capsys.readouterr().out.strip() == (f"ERROR memory store {outside} is not inside the run folder "
                                                   f"{prepared.run.resolve()}; exec reads copies there only")
    assert eval_run.main(["exec", "--run", run, "--", "recall_timing", "--code-root", str(tmp_path / "other"),
                          "--sample", "s.json", "--db", str(inside)]) == 1
    assert "exec times this checkout's code only" in capsys.readouterr().out
    assert eval_run.main(["exec", "--run", run, "--", "pool", "--db", str(inside)]) == 2
    assert eval_run.main(["exec", "--run", str(tmp_path), "--", "recall_eval", "sample"]) == 1
    assert "is not a run folder" in capsys.readouterr().out


def test_exec_stops_when_loaded_code_still_points_into_the_main_checkout(prepared, monkeypatch, capsys):
    monkeypatch.setattr(recall_eval, "STRAY_PATH", prepared.main / "database" / "hooks.db", raising=False)
    assert eval_run.main(["exec", "--run", str(prepared.run), "--", "recall_eval", "sample", "--out",
                          str(prepared.run / "s.json")]) == 1
    out = capsys.readouterr().out
    assert "path(s) of the loaded code still point inside" in out and "STRAY_PATH" in out
    assert not (prepared.run / "s.json").exists()


def test_split_copy_splits_a_copy_in_the_run_folder_and_writes_only_under_to(prepared, tmp_path, capsys):
    run = prepared.run
    to = run / "new-split"
    before = {p: v for p, v in _files(run).items()}
    with _Recording() as events:
        assert eval_run.main(["split-copy", "--from", str(run / "memory" / "new.db"), "--to", str(to)]) == 0
    printed = capsys.readouterr().out
    assert not [e for e in events if _under(e[1], prepared.main)]
    assert not [e for e in events if _writes(e) and not _under(e[1], to)]
    assert {p: v for p, v in _files(run).items() if not _under(p, to)} == before
    stores = sorted(p.name for p in (to / "stores").glob("*.db"))
    assert stores == ["alpha.db", "simplex_mind.db", "you.db"]
    assert printed.strip().endswith(f"OK split into {to / 'stores'} (use it as a folder of stores)")
    assert recall_eval._stored_ids(to / "stores", [1, 2]) == {1: "ALPH-M-T9-001", 2: "SIMP-M-T9-001"}
    # Refused: a --to outside any run folder, a --from outside the run folder, a --to that exists.
    assert eval_run.main(["split-copy", "--from", str(run / "memory" / "new.db"), "--to", str(tmp_path / "x")]) == 1
    assert "is not inside a run folder" in capsys.readouterr().out
    assert eval_run.main(["split-copy", "--from", str(prepared.main / "database" / "memory" / "memory.db"),
                          "--to", str(run / "other")]) == 1
    assert "is not inside the run folder" in capsys.readouterr().out
    assert eval_run.main(["split-copy", "--from", str(run / "memory" / "new.db"), "--to", str(to)]) == 1
    assert "already exists; the split goes to a new folder" in capsys.readouterr().out


def test_exec_refuses_an_abbreviated_flag_or_any_path_into_the_main_checkout_opening_nothing(prepared, tmp_path,
                                                                                             monkeypatch, capsys):
    """Review fix round 1: argparse took --d for --db, which the store check did not
    see. The tools take no abbreviation now, and exec refuses every path argument
    inside the main checkout outside the run folder: a store, an --out, an
    --out-dir, a relative path from a working folder in it."""
    run, main = str(prepared.run), prepared.main
    live = main / "database" / "memory" / "memory.db"
    inside = prepared.run / "memory" / "old.db"
    before = _files(main)
    cases = [["recall_eval", "pool", "--sample", "s.json", "--d", str(live), "--tree-db", str(inside)],
             ["recall_eval", "pool", "--sample", "s.json", "--db", str(inside), "--tree-d", f"addr={live}"],
             ["recall_eval", "merge", "--pool", f"a={main / 'p.json'}", "--pool", "b=x", "--id", str(live)],
             ["recall_eval", "sample", "--out", str(main / "database" / "sample.json")],
             ["recall_eval", "report", "--pool", "p.json", "--judged", "j.json", "--out-dir", str(main / "r")],
             ["recall_timing", "--code-root", str(eval_run.CODE_ROOT), "--sample", "s.json", "--d", str(live)]]
    with _Recording() as events:
        for argv in cases:
            assert eval_run.main(["exec", "--run", run, "--", *argv]) == 1, argv
            assert capsys.readouterr().out.strip().endswith(
                f"is inside {main} and outside the run folder {prepared.run.resolve()}; exec never opens the "
                f"checkout prepare copied"), argv
        # A relative path, from a working folder inside the main checkout, is inside it too.
        monkeypatch.chdir(main)
        assert eval_run.main(["exec", "--run", run, "--", "recall_eval", "sample", "--out", "sample.json"]) == 1
        assert "exec never opens the checkout prepare copied" in capsys.readouterr().out
        monkeypatch.chdir(tmp_path)
    assert not [e for e in events if _under(e[1], main)]
    assert _files(main) == before
    # The parsers take no abbreviation at all, so no other spelling can slip past the check.
    for argv in (["pool", "--sample", "s.json", "--d", str(inside), "--tree-db", str(inside)],
                 ["merge", "--pool", "a=x", "--pool", "b=y", "--id", str(inside)]):
        with pytest.raises(SystemExit) as stop:
            recall_eval.main(argv)
        assert stop.value.code == 2
    assert "the following arguments are required: --db" in capsys.readouterr().err
