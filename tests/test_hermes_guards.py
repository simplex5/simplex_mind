"""The Hermes rule guard and private data guard adapters, and the file sweep's Hermes roots
(develop-hermesTUI only, SIMP-D1-271). The adapters run in this process with the real brain
scripts behind run_script, against a temp hooks.db; no real projects.yaml is read."""
import contextlib
import importlib
import io
import json
import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills" / "hermes_bridge"))

import bridge  # noqa: E402
import evidence_capture_adapter  # noqa: E402
import file_sweep  # noqa: E402
import guard_calls  # noqa: E402
import private_data_guard  # noqa: E402
import private_data_guard_adapter  # noqa: E402
import project_resolver  # noqa: E402
import rule_guard  # noqa: E402
import rule_guard_adapter  # noqa: E402
import wiring  # noqa: E402
from memory import hook_state  # noqa: E402

SCRIPTS = {"rule_guard.py": rule_guard, "private_data_guard.py": private_data_guard}
RULE_630 = "docs/rules/630-git.md"
MERGE = {"command": "venv/bin/python src/utils/agent_skills/git_commit.py merge-master"}


@pytest.fixture
def hermes(tmp_path, monkeypatch):
    for mod in (hook_state, bridge.hook_state):
        monkeypatch.setattr(mod, "DB_PATH", tmp_path / "hooks.db")
    monkeypatch.delenv("TERMINAL_CWD", raising=False)
    (tmp_path / "proc").mkdir()
    monkeypatch.chdir(tmp_path / "proc")
    calls, results = [], {}

    def stdin(obj):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(json.dumps(obj).encode("utf-8"))))

    def run_script(script, payload, timeout=25, args=()):
        calls.append((script, payload))
        if script in results:
            return results[script]
        mod = SCRIPTS.get(script) or importlib.import_module(script[:-3])
        stdin(payload)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            mod.main()
        out = buf.getvalue().strip()
        return json.loads(out.splitlines()[-1]) if out else {}

    for mod in (rule_guard_adapter, private_data_guard_adapter, evidence_capture_adapter):
        monkeypatch.setattr(mod, "run_script", run_script)

    def run(adapter, tool, args, session="hs1", cwd="", event="pre_tool_call", **extra):
        stdin({"hook_event_name": event, "tool_name": tool, "tool_input": args, "session_id": session,
               "cwd": str(cwd), "extra": extra})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assert adapter.main() == 0
        out = buf.getvalue().strip()
        return json.loads(out) if out else None

    def rule(tool, args, **kw):
        return run(rule_guard_adapter, tool, args, **kw)

    def private(tool, args, **kw):
        return run(private_data_guard_adapter, tool, args, **kw)

    def read(path, result=None, **kw):
        result = result or {"content": "1|x", "total_lines": 1, "truncated": False}
        args = {"path": str(path), **kw.pop("args", {})}
        run(evidence_capture_adapter, "read_file", args, event="post_tool_call", result=json.dumps(result), **kw)

    return SimpleNamespace(rule=rule, private=private, read=read, calls=calls, results=results, tmp=tmp_path)


def _state_db(rows):
    home = Path(os.environ["HERMES_HOME"])
    home.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home / "state.db")
    con.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, source TEXT, parent_session_id TEXT, cwd TEXT)")
    con.executemany("INSERT INTO sessions (id, source, parent_session_id) VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()


def _outcomes(hook="rule_guard"):
    con = sqlite3.connect(hook_state.DB_PATH)
    try:
        return con.execute("SELECT outcome, reason FROM hook_events WHERE hook = ? ORDER BY id", (hook,)).fetchall()
    finally:
        con.close()


# ---------------------------------------------------------------- rule guard: block, then pass

def test_a_covered_command_is_blocked_until_the_rule_is_read(hermes):
    out = hermes.rule("terminal", MERGE)
    path = str(REPO / RULE_630)
    assert out["action"] == "block" and out["message"].startswith(f"[rule-guard: read {path} first] Rule guard")
    assert "read_file" in out["message"] and "Read tool" not in out["message"]
    assert hermes.rule("terminal", MERGE)["action"] == "block"          # every time, until it is read
    hermes.read(path)
    assert hermes.rule("terminal", MERGE) is None
    assert hermes.rule("terminal", MERGE, session="other")["action"] == "block"
    assert _outcomes() == [("denied", "630"), ("denied", "630"), ("allowed", "read"), ("denied", "630")]


def test_a_tilde_path_ends_the_block(hermes, monkeypatch):
    monkeypatch.setenv("HOME", str(REPO.parent))
    monkeypatch.setenv("USERPROFILE", str(REPO.parent))
    hermes.read(f"~/{REPO.name}/{RULE_630}")
    assert hermes.rule("terminal", MERGE) is None


def test_a_relative_path_ends_the_block_in_this_checkout_only(hermes):
    other = hermes.tmp / "other"
    (other / "docs" / "rules").mkdir(parents=True)
    (other / RULE_630).write_text("mine", encoding="utf-8")
    hermes.read(RULE_630, cwd=other)
    assert hermes.rule("terminal", MERGE)["action"] == "block"          # another checkout's file
    hermes.read(RULE_630, cwd=REPO)
    assert hermes.rule("terminal", MERGE) is None


def test_a_failed_relative_read_does_not_end_the_block(hermes):
    hermes.read(RULE_630, result={"error": "File not found"}, cwd=REPO)
    assert hermes.rule("terminal", MERGE)["action"] == "block"


def test_a_relative_read_is_resolved_in_the_folder_the_session_moved_to(hermes):
    bridge.hook_state.set_state(bridge.CWD_HOOK, "hs1", {"cwd": str(REPO)})
    hermes.read(RULE_630, cwd=hermes.tmp)
    assert hermes.rule("terminal", MERGE) is None


@pytest.mark.parametrize("path", [str(REPO / RULE_630), RULE_630])
def test_a_read_in_parts_ends_the_block_once_it_is_whole(hermes, path):
    hermes.read(path, {"content": "1|a\n2|b", "total_lines": 4, "truncated": True, "next_offset": 3}, cwd=REPO)
    assert hermes.rule("terminal", MERGE)["action"] == "block"
    hermes.read(path, {"content": "3|c\n4|d", "total_lines": 4, "truncated": False}, cwd=REPO, args={"offset": 3})
    assert hermes.rule("terminal", MERGE) is None


def test_a_covered_write_and_every_path_of_a_patch_are_judged(hermes):
    sheet = "docs/x-manual-tests.md"
    assert "410-checklists.md" in hermes.rule("write_file", {"path": sheet, "content": ""})["message"]
    assert hermes.rule("patch", {"path": sheet, "old_string": "a", "new_string": "b"})["action"] == "block"
    for header in (f"*** Update File: {sheet}", f"*** Add File: {sheet}\r", f"*** Delete File: {sheet}",
                   f"*** Move File: a.md -> {sheet}", f"*** Move File: {sheet} -> a.md"):
        text = f"*** Begin Patch\n*** Update File: a.py\n@@ x @@\n-a\n+b\n{header}\n*** End Patch"
        assert hermes.rule("patch", {"mode": "patch", "patch": text})["action"] == "block", header
    hermes.read(REPO / "docs/rules/410-checklists.md")
    assert hermes.rule("patch", {"mode": "patch", "patch": text}) is None
    assert hermes.rule("write_file", {"path": sheet, "content": ""}) is None


def test_patch_paths_ignore_a_patch_text_hermes_does_not_apply():
    text = "*** Update File: b.md"
    assert guard_calls.patch_paths({"mode": "replace", "path": "a.md", "patch": text}) == ["a.md"]
    assert guard_calls.patch_paths({"mode": "REPLACE", "path": "a.md", "patch": text}) == ["a.md"]
    assert guard_calls.patch_paths({"path": "a.md", "patch": text}) == ["a.md", "b.md"]
    assert guard_calls.patch_paths({"mode": "", "patch": text}) == ["b.md"]
    assert guard_calls.patch_paths({"mode": "patch", "patch": text}) == ["b.md"]
    assert guard_calls.patch_paths({"mode": "PATCH", "patch": text}) == ["b.md"]
    assert guard_calls.patch_paths({"mode": " patch ", "patch": text}) == ["b.md"]


def test_an_uncovered_call_runs_no_script(hermes):
    for tool, args in (("terminal", {"command": "git status"}), ("write_file", {"path": "a.py", "content": ""}),
                       ("read_file", {"path": RULE_630}), ("delegate_task", {"goal": "x", "agent": "implementer-m"})):
        assert hermes.rule(tool, args) is None
    assert hermes.calls == []


def test_a_push_is_judged_in_every_folder_and_other_commands_once(hermes):
    out = hermes.rule("terminal", {"command": "git push origin develop-hermesTUI"}, cwd=REPO)
    assert out["action"] == "block" and RULE_630.split("/")[-1] in out["message"]
    assert [c[1]["cwd"] for c in hermes.calls] == [str(REPO)]           # the folders before it are no brain push
    elsewhere = hermes.tmp / "elsewhere"
    elsewhere.mkdir()
    hermes.calls.clear()
    assert hermes.rule("terminal", {"command": "git push"}, cwd=elsewhere) is None
    assert hermes.calls == []
    hermes.read(REPO / RULE_630)
    hermes.calls.clear()
    assert hermes.rule("terminal", {"command": "x merge-master && git push"}, cwd=elsewhere) is None
    assert len(hermes.calls) == 1                                       # one set of rules: one run


def test_a_call_with_no_folder_known_is_still_judged(hermes, monkeypatch):
    monkeypatch.setattr(rule_guard_adapter, "_process_cwd", lambda: None)
    monkeypatch.setattr(rule_guard_adapter, "command_cwds", lambda *a, **k: [])
    assert hermes.rule("terminal", MERGE)["action"] == "block"
    assert hermes.rule("terminal", {"command": f'git -C "{REPO.as_posix()}" push'})["action"] == "block"


def test_a_delegated_child_is_never_refused(hermes):
    _state_db([("kid", "subagent", "hs1"), ("hs1", "local", None)])
    assert hermes.rule("terminal", MERGE, session="kid") is None
    assert hermes.calls[-1][1]["agent_type"] == "subagent" and _outcomes() == [("skipped", "subagent")]
    assert hermes.rule("terminal", MERGE, platform="subagent") is None
    assert hermes.rule("terminal", MERGE)["action"] == "block"          # its parent is


def test_a_call_with_no_session_id_is_let_through(hermes):
    """A tool an execute_code script calls: no session, so no read could end its block."""
    assert hermes.rule("terminal", MERGE, session="") is None
    assert hermes.calls == []


# ---------------------------------------------------------------- rule guard: fails open

def test_a_crash_of_the_script_is_queued_and_lets_the_call_through(hermes, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(rule_guard, "decide", boom)
    assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == ["[rule-guard degraded: RuntimeError]"]


@pytest.mark.parametrize("name", ["matched_rules", "child_type", "brain_module"])
def test_a_crash_of_the_adapter_is_queued_once(hermes, monkeypatch, name):
    def boom(*a, **k):
        raise sqlite3.OperationalError("x")
    monkeypatch.setattr(rule_guard if name == "matched_rules" else rule_guard_adapter, name, boom)
    for _ in range(2):
        assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == ["[rule-guard degraded: OperationalError - run doctor.py]"]


def test_a_guard_that_cannot_be_imported_lets_the_call_through(hermes, monkeypatch):
    monkeypatch.setattr(rule_guard_adapter, "brain_module", lambda name: None)
    assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == ["[rule-guard degraded: ImportError - run doctor.py]"]


def test_a_timeout_or_a_spent_budget_lets_the_call_through(hermes, monkeypatch):
    hermes.results["rule_guard.py"] = {bridge.TIMED_OUT: True}
    assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == [rule_guard_adapter.OUT_OF_TIME]
    hermes.calls.clear()
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 0)
    assert hermes.rule("terminal", MERGE, session="hs2") is None
    assert hermes.calls == [] and bridge.drain_markers("hs2") == [rule_guard_adapter.OUT_OF_TIME]


def test_a_script_with_no_answer_is_no_pass(hermes):
    """run_script answers {} for a killed script: the covered call goes through with the marker."""
    hermes.results["rule_guard.py"] = {}
    assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == ["[rule-guard degraded: no answer from rule_guard.py - run doctor.py]"]


def test_a_silent_pass_of_a_read_rule_stays_silent(hermes):
    hermes.read(REPO / RULE_630)
    hermes.results["rule_guard.py"] = {}
    assert hermes.rule("terminal", MERGE) is None
    assert bridge.drain_markers("hs1") == []


def test_no_answer_and_a_question_that_cannot_be_asked_is_the_marker(hermes, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    hermes.results["rule_guard.py"] = {}
    for sid in ("hs1", "hs2"):
        hermes.read(REPO / RULE_630, session=sid)
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 14)                   # under ASK_MIN_S: not asked
    assert hermes.rule("terminal", MERGE) is None
    assert len(bridge.drain_markers("hs1")) == 1
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 20)
    monkeypatch.setattr(rule_guard, "decide", boom)
    assert hermes.rule("terminal", MERGE, session="hs2") is None
    assert len(bridge.drain_markers("hs2")) == 1


def test_a_folder_without_an_answer_does_not_settle_the_next_one(hermes, monkeypatch):
    """The first folder's script dies, the second folder's answers: its block stands."""
    monkeypatch.setattr(rule_guard_adapter, "command_cwds", lambda *a, **k: [str(REPO), str(REPO / "docs")])
    real, runs = rule_guard_adapter.run_script, []

    def first_dies(script, payload, **kw):
        runs.append(payload["cwd"])
        return {} if len(runs) == 1 else real(script, payload, **kw)
    monkeypatch.setattr(rule_guard_adapter, "run_script", first_dies)
    assert hermes.rule("terminal", {"command": "git push"})["action"] == "block"
    assert runs == [str(REPO), str(REPO / "docs")]


def test_an_unreadable_hooks_db_blocks_nothing(hermes, monkeypatch):
    """rule_guard reads it as "unread" and no read can be recorded: the block would never end.
    The marker queue is in the same file, so the real marker is lost with it."""
    (hermes.tmp / "hooks.db").write_bytes(b"not a database" * 200)
    queued = []
    monkeypatch.setattr(rule_guard_adapter, "queue_marker_once", lambda sid, text: queued.append(text))
    assert hermes.rule("terminal", MERGE) is None
    assert hermes.calls[-1][0] == "rule_guard.py"                       # the script was asked, and denied
    assert queued == ["[rule-guard degraded: hooks.db cannot be read - run doctor.py]"]


# ---------------------------------------------------------------- private data guard

@pytest.fixture
def data(hermes, monkeypatch):
    """Project alpha with `cards` private, its projects.yaml in a temp folder."""
    root = hermes.tmp / "alpha"
    (root / "cards").mkdir(parents=True)
    yaml = hermes.tmp / "projects.yaml"
    yaml.write_text(json.dumps({"projects": {"alpha": {
        "path": str(root), "ticket_prefix": "ALPH", "private_paths": ["cards"]}}}), encoding="utf-8")
    monkeypatch.setattr(private_data_guard, "_PROJECTS_YAML", yaml)
    monkeypatch.setattr(project_resolver, "_PROJECTS_YAML", yaml)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    return SimpleNamespace(root=root, yaml=yaml, file=str(root / "cards" / "x.csv"), folder=str(root / "cards"),
                           ok=str(root / "src" / "a.py"))


def _v4a(path):
    return {"mode": "patch", "patch": f"*** Begin Patch\n*** Update File: a.py\n@@ x @@\n-a\n+b\n"
                                      f"*** Delete File: {path}\n*** End Patch"}


CALLS = {
    "terminal": ("Bash", lambda p: {"command": f'cat "{p}"'}),
    "process_manage": ("Bash", lambda p: {"action": "submit", "session_id": "p1", "data": f"cat '{p}'"}),
    "execute_code": ("Bash", lambda p: {"code": f'print(open("{p}").read())'}),
    "browser_exec": ("Bash", lambda p: {"code": f'goto("file://{p}")'}),
    "browser_cdp": ("Read", lambda p: {"method": "Page.navigate", "params": {"url": Path(p).as_uri()}}),
    "read_file": ("Read", lambda p: {"path": p}),
    "write_file": ("Write", lambda p: {"path": p, "content": "x"}),
    "patch": ("Edit", lambda p: {"path": p, "old_string": "a", "new_string": "b"}),
    "search_files": ("Grep", lambda p: {"pattern": "x", "path": p}),
    "vision_analyze": ("Read", lambda p: {"image_url": p, "question": "?"}),
    "video_analyze": ("Read", lambda p: {"video_url": Path(p).as_uri(), "question": "?"}),
    "image_generate": ("Read", lambda p: {"prompt": "x", "reference_image_urls": ["https://a/b.png", p]}),
    "video_generate": ("Read", lambda p: {"prompt": "x", "image_url": p}),
    "delegate_task": ("Read", lambda p: {"tasks": [{"goal": "look", "images": [p]}]}),
    "text_to_speech": ("Write", lambda p: {"text": "x", "output_path": p}),
    "cronjob_manage": ("Read", lambda p: {"action": "create", "workdir": p}),
    "desktop_project": ("Read", lambda p: {"action": "create", "path": p}),
    "desktop_preview": ("Read", lambda p: {"action": "open", "url": p}),
}
# a Windows path in a command or code literal is written with forward slashes
TEXT_TOOLS = {"terminal", "process_manage", "execute_code", "browser_exec"}


def test_the_matcher_names_every_mapped_tool():
    assert set(wiring.PRIVATE_TOOLS.split("|")) == set(private_data_guard_adapter.CLAUDE_CALLS) == set(CALLS)


@pytest.mark.parametrize("tool", sorted(CALLS))
def test_each_tool_naming_the_private_folder_is_blocked(hermes, data, tool):
    claude, make = CALLS[tool]
    spell = (lambda p: Path(p).as_posix()) if tool in TEXT_TOOLS else str
    out = hermes.private(tool, make(spell(data.file)))
    assert out["action"] == "block"
    assert out["message"].startswith(f"[private-data-guard: refused {tool} - it names ")
    assert [c[1]["tool_name"] for c in hermes.calls] == [claude]
    hermes.calls.clear()
    assert hermes.private(tool, make(spell(data.ok))) is None
    assert hermes.calls == []
    assert bridge.drain_markers("hs1") == []


def test_other_forms_that_name_the_folder_are_blocked(hermes, data):
    for tool, args in (
            ("patch", _v4a(data.file)),
            ("search_files", {"pattern": "*.csv", "target": "files", "path": data.folder}),
            ("search_files", {"pattern": "cards/*", "target": "files", "path": str(data.root)}),
            ("search_files", {"pattern": "x", "path": str(data.root), "file_glob": "cards/*.csv"}),
            ("terminal", {"command": "ls", "workdir": data.folder}),
            ("terminal", {"command": "cat cards/x.csv", "workdir": str(data.root)}),
            ("delegate_task", {"goal": "look", "images": [data.file]}),
            ("delegate_task", {"tasks": json.dumps([{"goal": "look", "images": [data.file]}])})):
        assert (hermes.private(tool, args) or {}).get("action") == "block", (tool, args)


def test_a_windows_file_url_is_a_drive_path():
    assert private_data_guard_adapter._local("file:///C:/alpha/a%20b.csv") == "C:/alpha/a b.csv"
    assert private_data_guard_adapter._local("file:///home/x") == "/home/x"
    assert private_data_guard_adapter._local("https://a/b") is None


@pytest.mark.parametrize("target", [{}, {"target": "content"}, {"target": "files"}])
@pytest.mark.parametrize("form", ["src cards", "{r}/src {r}/cards", "{r}/src,{r}/cards", "src , cards", "src,cards,",
                                  "src\tcards", "cards other"])
def test_every_part_of_a_multi_path_search_is_judged(hermes, data, form, target):
    args = {"pattern": "*", "path": form.format(r=data.root.as_posix()), **target}
    assert (hermes.private("search_files", args, cwd=data.root) or {}).get("action") == "block"
    args["path"] = args["path"].replace("cards", "docs")
    assert hermes.private("search_files", args, cwd=data.root) is None


def test_a_search_path_hermes_does_not_split_is_one_path(hermes, data):
    for path in ("cards,", "my cards,src"):   # one part is no list; commas keep inner spaces
        assert hermes.private("search_files", {"pattern": "x", "path": path}, cwd=data.root) is None


APOSTROPHE = "# don't\n"


@pytest.mark.parametrize("tool", ["execute_code", "browser_exec"])
@pytest.mark.parametrize("line", [
    "open('cards/x.csv').read()", 'open(b"cards/x.csv")', "open(r'cards/x.csv')", "open(f'cards/{n}.csv')",
    "os.listdir('cards')", "run(['ls', 'cards'])", "for d in ['cards']: pass", "open('./cards/x.csv')",
    'open("""cards/x.csv""")', "open('cards/x.csv')\nx = 'unfinished", "!ls 'cards/x.csv'\nx = $?",
    "  open('cards/x.csv')\n bad", "if x:\n    a\n  b\nopen('cards/x.csv')",      # not tokenized to the end
    "if x:\n    a\n  b  # it's\nopen(\"\"\"cards/x.csv\"\"\")"])
def test_an_apostrophe_in_a_comment_hides_no_literal(hermes, data, tool, line):
    out = hermes.private(tool, {"code": APOSTROPHE + line}, cwd=data.root)
    assert (out or {}).get("action") == "block" and f"refused {tool} " in out["message"]


@pytest.mark.parametrize("line", [
    "print('the cards are fine')", "d['cards']", "x = {'cards': 1}", "open('src/a.py')", "re.compile(r'.*?[a-z]/x')",
    "print('discard/cardsharp')", '"""The cards\nof alpha."""', "x = 'https://example.com/cards'", "x = ''",
    "x = 'unfinished"])
def test_an_ordinary_string_is_no_private_folder(hermes, data, line):
    """In prose after an odd apostrophe the guard's own shell reading refuses the bare word (it
    errs safe): those two go without it, and the literals are checked with it."""
    prose = "cards are" in line or "The cards" in line
    assert hermes.private("execute_code", {"code": line if prose else APOSTROPHE + line}, cwd=data.root) is None
    assert hermes.calls == []
    private = private_data_guard.private_folders(private_data_guard._registered_projects())
    for claude, args in private_data_guard_adapter.code_reads(private_data_guard, APOSTROPHE + line, private):
        assert private_data_guard.evaluate(claude, args, str(data.root), private) is None


def test_a_content_searchs_regex_is_no_path(hermes, data):
    assert hermes.private("search_files", {"pattern": "cards/x", "path": str(data.root)}) is None


def test_a_relative_path_is_judged_in_every_folder(hermes, data):
    assert hermes.private("read_file", {"path": "cards/x.csv"}, cwd=hermes.tmp) is None
    out = hermes.private("read_file", {"path": "cards/x.csv"}, cwd=data.root)
    assert out["action"] == "block" and out["message"].endswith(f"(judged in {data.root})")
    assert hermes.private("patch", _v4a("cards/x.csv"), cwd=data.root)["action"] == "block"
    assert hermes.private("terminal", {"command": "cat cards/x.csv"}, cwd=data.root)["action"] == "block"


def test_a_command_with_an_absolute_workdir_is_judged_there_only(hermes, data):
    args = {"command": "cat cards/x.csv", "workdir": str(hermes.tmp)}
    assert hermes.private("terminal", args, cwd=data.root) is None
    args = {"command": "cat ../cards/x.csv", "workdir": "src"}          # a relative one: under each folder
    assert hermes.private("terminal", args, cwd=data.root)["action"] == "block"


def test_no_folder_known_still_judges_an_absolute_path(hermes, data, monkeypatch):
    monkeypatch.setattr(private_data_guard_adapter, "command_cwds", lambda *a, **k: [])
    assert hermes.private("read_file", {"path": data.file})["action"] == "block"
    assert hermes.private("read_file", {"path": "cards/x.csv"}) is None


def test_a_call_with_no_session_id_is_judged(hermes, data):
    """A tool an execute_code script calls fires the hook with no session id."""
    assert hermes.private("read_file", {"path": data.file}, session="")["action"] == "block"


@pytest.mark.parametrize("text", [None, "projects:\n  alpha:\n    path: /x\n"])
def test_no_private_paths_starts_nothing(hermes, data, monkeypatch, text):
    if text is None:
        data.yaml.unlink()
    else:
        data.yaml.write_text(text, encoding="utf-8")
    for name in ("run_script", "command_cwds"):
        monkeypatch.setattr(private_data_guard_adapter, name, lambda *a, **k: pytest.fail("started"))
    monkeypatch.setattr(private_data_guard, "_registered_projects", lambda: pytest.fail("read"))
    for tool, (_, make) in CALLS.items():
        assert hermes.private(tool, make(data.file)) is None


def test_a_private_crash_lets_the_call_through_and_is_queued(hermes, data, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(private_data_guard, "evaluate", boom)
    for _ in range(2):
        assert hermes.private("read_file", {"path": data.file}) is None
    assert bridge.drain_markers("hs1") == ["[private-data-guard degraded: RuntimeError - run doctor.py]"]


def test_a_script_that_dies_or_times_out_lets_the_call_through_and_is_queued(hermes, data, monkeypatch):
    hermes.results["private_data_guard.py"] = {}
    assert hermes.private("read_file", {"path": data.file}) is None
    assert bridge.drain_markers("hs1") == [
        "[private-data-guard degraded: no answer from private_data_guard.py - run doctor.py]"]
    hermes.results["private_data_guard.py"] = {bridge.TIMED_OUT: True}
    assert hermes.private("read_file", {"path": data.file}) is None
    assert bridge.drain_markers("hs1") == [private_data_guard_adapter.OUT_OF_TIME]
    hermes.calls.clear()
    monkeypatch.setattr(bridge, "GUARD_BUDGET_S", 0)
    assert hermes.private("read_file", {"path": data.file}, session="hs2") is None
    assert hermes.calls == [] and bridge.drain_markers("hs2") == [private_data_guard_adapter.OUT_OF_TIME]


# ---------------------------------------------------------------- the file sweep's Hermes roots


def test_the_sweep_reaches_every_hermes_file():
    blocking = [c.path for c in file_sweep.scan(REPO) if c.rule in file_sweep.BLOCKING_RULES]
    assert blocking == []


def test_the_seam_adds_hermes_roots_to_develops_graph():
    hermes_files = [
        *(f"src/utils/agent_skills/hermes_bridge/{h.adapter}" for h in wiring.HOOKS),
        "scripts/hermes_setup.py",
        "scripts/hermes_roles.py",
        "src/utils/agent_skills/hermes_agents.py",
        "src/utils/agent_skills/hermes_bridge/delegation/__init__.py",
        "src/utils/agent_skills/hermes_bridge/delegation/plugin.yaml",
        "src/utils/agent_skills/hermes_bridge/tui_widgets/simplex.mjs",
        ".hermes/model_map.json",
        ".hermes/agents/scribe.md",
        ".hermes/skills/checklist-pass/make_brain_sandbox.sh",
    ]
    graph = file_sweep.Graph(REPO, extra=hermes_files)
    code, docs = set(graph.code_roots()), set(graph.doc_roots())
    assert {f"src/utils/agent_skills/hermes_bridge/{h.adapter}" for h in wiring.HOOKS} <= code
    assert {"scripts/hermes_setup.py",
            "scripts/hermes_roles.py",
            "src/utils/agent_skills/hermes_bridge/delegation/__init__.py",
            "src/utils/agent_skills/hermes_bridge/delegation/plugin.yaml",
            "src/utils/agent_skills/hermes_bridge/tui_widgets/simplex.mjs",
            "pyproject.toml"} <= code
    assert {".hermes/agents/scribe.md", ".hermes/skills/checklist-pass/make_brain_sandbox.sh", "AGENTS.md"} <= docs
    assert not any("plans/" in p for p in code | docs)
    reached, _, _ = graph.reach(list(code | docs))
    assert "src/utils/agent_skills/hermes_agents.py" in reached
    assert "scripts/hermes_roles.py" in reached
    assert ".hermes/model_map.json" in reached
    assert ".hermes/agents/scribe.md" in reached


def test_a_new_hermes_file_nothing_uses_is_still_reported(tmp_path):
    """The roots are listed, never the whole folder."""
    import subprocess
    root = tmp_path / "repo"
    stray = "src/utils/agent_skills/hermes_bridge/stray_adapter.py"
    for rel in (stray, "src/utils/agent_skills/hermes_bridge/rule_guard_adapter.py", "database/file_keep.json"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("{}" if rel.endswith("json") else "", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    got = {c.path for c in file_sweep.scan(root) if c.rule in file_sweep.BLOCKING_RULES}
    assert stray in got and "src/utils/agent_skills/hermes_bridge/rule_guard_adapter.py" not in got
