"""recall_timing.py (SIMP-D1-188): the memory-recall hook's decision chain
timed per sample message with one checkout's code on a memory.db copy. Every
test builds its own memory.db and copy in a temp folder; the prompt
embedding is stubbed, so no model is loaded."""
import functools
import json
import re
import subprocess
from pathlib import Path

import pytest

from memory import memory_db, memory_recall, recall_battery, recall_timing

REPO_ROOT = Path(__file__).resolve().parents[1]
NAV = "why do agents re-snap after enable when the navmesh bake changes the walkable layer"


@pytest.fixture
def tm(tmp_path, monkeypatch, mem_db, fake_projects, on_branch):
    """A few alpha memories, a copy of them (the battery's snapshot), a sample
    of three messages (one the hook skips) and a counter of decide() calls."""
    on_branch("alpha-branch")
    monkeypatch.setattr(memory_recall, "_prompt_embedding", lambda prompt: [1.0, 0.0, 0.0])
    for text in ("The navmesh bake uses the walkable layer only; agents re-snap after enable.",
                 "Wire harness routing follows the connector pinouts.", "Invoices are sent at the end of the month."):
        assert mem_db.add_entry(text, entry_type="fact", importance=7, scope="alpha")["success"]
    copy = tmp_path / "copies" / "memory.db"
    assert recall_battery.main(["snapshot", "--out", str(copy)]) == 0
    sample = tmp_path / "sample.json"
    messages = [{"id": "E001", "prompt": NAV, "turns": ["ALPH-T9-001 is about the navmesh"], "tickets": ["ALPH-T9-001"],
                 "scope": "alpha"},
                {"id": "E002", "prompt": "ok do that", "turns": [], "tickets": [], "scope": "alpha"},
                {"id": "E003", "prompt": "when are the invoices for the month sent out", "turns": [], "tickets": [],
                 "scope": "simplex_mind"}]
    sample.write_text(json.dumps({"version": 1, "kind": "recall-eval-sample", "messages": messages}), encoding="utf-8")
    calls = []
    real = memory_recall.decide

    @functools.wraps(real)            # the chain reads decide()'s signature
    def counted(*args, **kwargs):
        calls.append((args[0], kwargs.get("named")))
        return real(*args, **kwargs)
    monkeypatch.setattr(memory_recall, "decide", counted)
    return type("TM", (), {"copy": copy, "sample": sample, "calls": calls, "tmp": tmp_path, "proj": fake_projects})


def _time(tm, *extra, db=None, root=REPO_ROOT):
    return recall_timing.main(["--code-root", str(root), "--sample", str(tm.sample), "--db", str(db or tm.copy),
                               *extra])


def test_timing_writes_the_shape_times_every_message_and_flags_a_skip(tm, capsys):
    out = tm.tmp / "timing.json"
    before = tm.copy.read_bytes()
    assert _time(tm, "--repeats", "2", "--out", str(out)) == 0
    printed = capsys.readouterr().out.splitlines()
    assert re.fullmatch(r"warm-up \d+\.\d\d s \(the embedding model load, not in the timings\)", printed[0])
    assert re.fullmatch(rf"OK {re.escape(REPO_ROOT.resolve().as_posix())} n=2 median \d+\.\d ms p90 \d+\.\d ms "
                        r"max \d+\.\d ms", printed[1])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["kind"] == "recall-timing" and data["repeats"] == 2
    assert data["code_root"] == REPO_ROOT.resolve().as_posix()
    assert data["head"] is None or re.fullmatch(r"[0-9a-f]{40}", data["head"])
    assert data["db"] == {"path": tm.copy.resolve().as_posix(), "sha256": recall_battery._sha256(tm.copy)}
    assert data["sample"]["sha256"] == recall_battery._sha256(tm.sample)
    assert isinstance(data["warmup_seconds"], float)
    assert [(m["id"], m["skipped"]) for m in data["messages"]] == [("E001", False), ("E002", True), ("E003", False)]
    assert all(isinstance(m["ms"], float) and m["ms"] >= 0 for m in data["messages"]), data["messages"]
    s = data["summary"]
    assert s["n"] == 2 and s["max_ms"] == max(m["ms"] for m in data["messages"] if not m["skipped"])
    assert s["median_ms"] <= s["p90_ms"] <= s["max_ms"]
    # The chain ran decide() for every message (the skipped one too) in every repeat, with the named scopes
    # this checkout's decide() takes; nothing was written to the copy.
    assert [p for p, _ in tm.calls] == [NAV, "ok do that", "when are the invoices for the month sent out"] * 2
    assert all(named is not None for _, named in tm.calls)
    assert tm.copy.read_bytes() == before
    # A second run never overwrites the file.
    assert _time(tm, "--out", str(out)) == 1
    assert capsys.readouterr().out.strip() == f"ERROR {out} already exists; the timing never overwrites"


def test_timing_refuses_a_live_store_before_timing_anything(tm, capsys):
    # The code root's own live store by the layout rule, whether it exists or not, and its folders.
    for db in (REPO_ROOT / "database" / "memory" / "memory.db", REPO_ROOT / "database"):
        assert _time(tm, db=db) == 1
        assert capsys.readouterr().out.startswith(f"ERROR --db {db} is ")
    # A live store the checkout's own memory_db names: a registered project's store.
    project_store = tm.proj["proj_dir"] / "database" / "memory.db"
    project_store.write_bytes(tm.copy.read_bytes())
    assert _time(tm, db=project_store) == 1
    assert capsys.readouterr().out.strip() == (f"ERROR --db {project_store} is a live memory store "
                                               f"({project_store.resolve()}); time recall on a copy")
    assert memory_db.DB_PATH != project_store and tm.calls == []


def test_the_main_checkout_of_a_worktree_is_refused_too(tmp_path, tm, capsys):
    """A linked worktree's main checkout holds the live database: its stores
    are refused for the worktree's code, by path, before anything is imported."""
    main = tmp_path / "main"
    main.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", str(tmp_path / "wt"), "-b", "wt"]):
        subprocess.run(git + ["-C", str(main)] + args, check=True, capture_output=True)
    assert recall_timing.main_checkout(tmp_path / "wt") == main.resolve()
    assert recall_timing.main_checkout(main) == main.resolve()
    live = main / "database" / "memory" / "memory.db"
    assert _time(tm, db=live, root=tmp_path / "wt") == 1
    assert capsys.readouterr().out.strip() == (f"ERROR --db {live} is a live memory store ({live.resolve()}); time "
                                               f"recall on a copy")
    # A copy beside them passes the path checks and then needs the code there.
    assert _time(tm, root=tmp_path / "wt") == 1
    assert "holds no memory recall code" in capsys.readouterr().out


def test_the_main_checkout_is_found_without_git_and_an_unknown_one_is_refused(tmp_path, tm, monkeypatch, capsys):
    """Review fix round 1: with git giving no answer the main checkout is read from
    the .git entry (a worktree's .git file and commondir); a code root in no
    repository is refused, since the live database it holds cannot be told."""
    main = tmp_path / "main"
    main.mkdir()
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"],
                 ["worktree", "add", "-q", str(tmp_path / "wt"), "-b", "wt"]):
        subprocess.run(git + ["-C", str(main)] + args, check=True, capture_output=True)
    monkeypatch.setattr(recall_timing, "_git", lambda root, *args: None)      # git unavailable
    assert recall_timing.main_checkout(tmp_path / "wt") == main.resolve()
    assert recall_timing.main_checkout(main / "sub") == main.resolve()
    live = main / "database" / "memory.db"
    assert _time(tm, db=live, root=tmp_path / "wt") == 1
    assert capsys.readouterr().out.strip() == (f"ERROR --db {live} is a live memory store ({live.resolve()}); time "
                                               f"recall on a copy")
    loose = tmp_path / "loose"
    loose.mkdir()
    if recall_timing.main_checkout(loose) is None:     # tmp is in no repository (true on CI and here)
        assert _time(tm, root=loose) == 1
        assert capsys.readouterr().out.strip() == (
            f"ERROR cannot tell which checkout holds the live memory of {loose.resolve()} (git gives no answer and "
            f"no .git is above it); nothing is timed")
    assert tm.calls == []
