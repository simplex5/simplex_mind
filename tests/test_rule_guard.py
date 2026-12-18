"""Rule guard PreToolUse hook (SIMP-D2-223, RULING 2026-11-29): a main-session call that a
rule file under docs/rules/ governs is refused, every time, until a whole Read of that file
is recorded since the session's latest SessionStart (a resume does not count as one). A
subagent's call is never refused, a rule file missing on disk is skipped, a trigger inside
quoted text or a heredoc body does not fire, and any crash fails open."""
import contextlib
import io
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import evidence_capture
import rule_guard
from memory import hook_state

AGENT_SKILLS = Path(rule_guard.__file__).resolve().parent
RULE_FILES = [r["file"] for r in rule_guard.RULES]


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A temp brain holding every guarded rule file; rule_guard reads it as the repo root."""
    root = tmp_path / "brain"
    for rel in RULE_FILES:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("rules\n", encoding="utf-8")
    other = tmp_path / "project"
    other.mkdir()
    monkeypatch.setattr(rule_guard, "_REPO_ROOT", root)

    def run(tool_input, tool_name="Bash", session_id="s1", cwd=None, **extra):
        payload = json.dumps({"session_id": session_id, "tool_name": tool_name, "tool_input": tool_input,
                              "cwd": str(cwd or root), **extra}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rule_guard.main()
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else None)

    def sh(command, **kw):
        return run({"command": command}, **kw)

    def read(rel, session_id="s1", agent_type=None, **tool_input):
        """A Read, through evidence_capture as the PostToolUse hook runs it (the main
        session's unless agent_type is given)."""
        extra = {"agent_type": agent_type} if agent_type else {}
        payload = json.dumps({"session_id": session_id, "tool_name": "Read",
                              "tool_input": {"file_path": str(root / rel), **tool_input},
                              "tool_response": None, "cwd": str(root), **extra}).encode()
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(payload)))
        with contextlib.redirect_stdout(io.StringIO()):
            assert evidence_capture.main() == 0

    return SimpleNamespace(root=root, other=other, run=run, sh=sh, read=read)


def _events():
    con = sqlite3.connect(hook_state.DB_PATH)
    try:
        return con.execute("SELECT outcome, reason FROM hook_events WHERE hook = 'rule_guard' "
                           "ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def _denied(out, *files):
    assert out is not None
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PreToolUse" and hso["permissionDecision"] == "deny"
    assert out["systemMessage"] == f"[rule-guard: read {', '.join(files)} first]"
    return hso["permissionDecisionReason"]


# One call per rule file and trigger kind: (tool, tool_input, rule file)
TRIGGERS = [
    ("Bash", {"command": "venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py X --into Y"},
     "docs/rules/220-ticket-closing.md"),
    ("Bash", {"command": "simplex ticket merge X --into Y --dry-run"}, "docs/rules/220-ticket-closing.md"),
    ("PowerShell", {"command": "venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_update.py "
                               "--id X --resolve-finding 1 --as fixed"}, "docs/rules/220-ticket-closing.md"),
    ("Bash", {"command": "venv/bin/simplex ticket update --id X --promote-finding 2"},
     "docs/rules/220-ticket-closing.md"),
    ("Bash", {"command": "venv/Scripts/simplex.exe memory retire 12 --reason x"}, "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "simplex memory restore 12 --reason x"}, "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "python3 memory/memory_retire.py --id 3"}, "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "memory_write.py --content x --type fact --supersedes 4"}, "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "simplex memory tree show cad"}, "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "python src/utils/agent_skills/memory/memory_tree_backfill.py"},
     "docs/rules/310-memory-tools.md"),
    ("Bash", {"command": "simplex memory sweep --review --json"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex distill --dry-run"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex bench --list-tasks"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex memory eval sample"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex project db status"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex files summarize --dry-run"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "python src/utils/agent_skills/file_index.py summarize --limit 5"},
     "docs/rules/320-memory-upkeep.md"),
    ("Monitor", {"command": "python memory/memory_sweep.py"}, "docs/rules/320-memory-upkeep.md"),
    ("Bash", {"command": "simplex project use demo"}, "docs/rules/120-projects.md"),
    ("Bash", {"command": "simplex project add demo --path /x --prefix DEM"}, "docs/rules/120-projects.md"),
    ("Bash", {"command": "simplex project clean --all"}, "docs/rules/120-projects.md"),
    ("Bash", {"command": "simplex checklist new --feature f --ticket X"}, "docs/rules/410-checklists.md"),
    ("Bash", {"command": "simplex checklist marks r.json"}, "docs/rules/410-checklists.md"),
    ("Write", {"file_path": "testing/2026-11-29/01-2026-11-29_x-manual-tests.md", "content": "x"},
     "docs/rules/410-checklists.md"),
    ("Edit", {"file_path": "testing/a/x-manual-tests.md"}, "docs/rules/410-checklists.md"),
    ("Agent", {"subagent_type": "implementer-m", "prompt": "SIMP-X"}, "docs/rules/420-delegated-work.md"),
    ("Bash", {"command": "python conversation/conversation_purge.py --older-than 90 --dry-run"},
     "docs/rules/510-conversation-history.md"),
    ("Bash", {"command": "simplex history purge --older-than 90 --dry-run"},
     "docs/rules/510-conversation-history.md"),
    ("Bash", {"command": "python src/utils/agent_skills/git_commit.py merge-master"}, "docs/rules/630-git.md"),
    ("Bash", {"command": "git push origin develop"}, "docs/rules/630-git.md"),
    ("Bash", {"command": "simplex files resolve F1 --reject"}, "docs/rules/640-file-sweep.md"),
    ("PowerShell", {"command": "venv/Scripts/simplex.exe files archive old.md --reason \"x\""},
     "docs/rules/640-file-sweep.md"),
    ("Bash", {"command": "venv/bin/python src/utils/agent_skills/file_sweep.py resolve all --archive"},
     "docs/rules/640-file-sweep.md"),
    ("Bash", {"command": "python file_sweep.py archive scratch.txt --reason x"}, "docs/rules/640-file-sweep.md"),
]


@pytest.mark.parametrize("tool, tool_input, rule", TRIGGERS)
def test_refused_every_time_until_read_then_passes(env, tool, tool_input, rule):
    for _ in range(2):                                     # no second-try pass
        rc, out = env.run(tool_input, tool_name=tool)
        assert rc == 0
        reason = _denied(out, rule)
        assert reason == (f"Rule guard (SIMP-D2-223): this call is covered by {rule}, which has not been "
                          f"read this session. Read that file whole (the Read tool, no offset or limit), "
                          f"then run the call again.")
    env.read(rule)
    assert env.run(tool_input, tool_name=tool) == (0, None)
    rule_id = next(r["id"] for r in rule_guard.RULES if r["file"] == rule)
    assert _events() == [("denied", rule_id), ("denied", rule_id), ("allowed", "read")]


def test_a_partial_read_does_not_count(env):
    env.read("docs/rules/630-git.md", limit=10)
    env.read("docs/rules/630-git.md", offset=5)
    _denied(env.sh("git push")[1], "docs/rules/630-git.md")


def test_a_read_in_another_session_does_not_count(env):
    env.read("docs/rules/630-git.md", session_id="s2")
    _denied(env.sh("git push")[1], "docs/rules/630-git.md")


def test_a_call_matching_several_unread_files_names_them_all_every_time(env):
    command = "simplex project use demo && simplex memory sweep --review"
    files = ["docs/rules/320-memory-upkeep.md", "docs/rules/120-projects.md"]   # RULES order
    for _ in range(2):
        reason = _denied(env.sh(command)[1], *files)
        assert f"covered by {', '.join(files)}, which have not been read" in reason
        assert "Read those files whole" in reason
    env.read("docs/rules/120-projects.md")
    _denied(env.sh(command)[1], "docs/rules/320-memory-upkeep.md")
    env.read("docs/rules/320-memory-upkeep.md")
    assert env.sh(command) == (0, None)
    assert [e[1] for e in _events()] == ["320,120", "320,120", "320", "read"]


# ---------------------------------------------------------- the session's latest SessionStart

def _session_start_row(session_id="s1", source="compact"):
    hook_state.log_event("session_digest", session_id, "session_start", "recorded",
                         reason=f"source={source} pid=1 project=none why=kept")


def _set_read(rel, at, session_id="s1"):
    rule = next(r for r in rule_guard.RULES if r["file"] == rel)
    hook_state.set_state(rule_guard.read_hook(hook_state, rule), session_id, at)


def _old_read(rel, session_id="s1"):
    _set_read(rel, "2000-01-01 00:00:00", session_id)


def test_a_read_older_than_the_latest_session_start_does_not_count(env):
    rule = "docs/rules/630-git.md"
    _old_read(rule)
    _session_start_row(source="compact")
    _denied(env.sh("git push")[1], rule)
    env.read(rule)                                         # read again after the compaction
    assert env.sh("git push") == (0, None)


def test_a_resume_is_not_a_new_session_start(env):
    rule = "docs/rules/630-git.md"
    _old_read(rule)
    _session_start_row(source="resume")                    # the transcript, file text included, is back
    assert env.sh("git push") == (0, None)


def test_without_a_session_start_row_the_stamp_decides(env):
    rule = "docs/rules/630-git.md"
    _set_read(rule, "2026-01-01 00:00:00")
    hook_state.stamp_session_start("s1", when="2030-01-01 00:00:00")
    _denied(env.sh("git push")[1], rule)
    _set_read(rule, "2030-01-01 00:00:00")
    assert env.sh("git push") == (0, None)                 # the same second counts


def test_with_no_stamp_any_recorded_read_counts(env):
    _old_read("docs/rules/630-git.md")
    assert env.sh("git push") == (0, None)


# ---------------------------------------------------------- what never fires

@pytest.mark.parametrize("command", [
    'git commit -m "docs: simplex memory retire and ticket_merge.py now need their rule files"',
    "git commit -m 'run simplex project use demo then merge-master'",
    'ticket_update.py --id X --note "ran simplex memory sweep --review; see memory_tree.py"',
    'memory_write.py --content "use simplex distill --dry-run first" --type fact',
    "cat > notes.txt <<'EOF'\nsimplex memory retire 3\npython ticket_merge.py A --into B\ngit push\nEOF\nwc -l notes.txt",
    "git commit -F - <<EOF\nsimplex project clean --all\nEOF",
    "git commit -m @'\nsimplex checklist new --feature x\ngit push\n'@",
    "echo git push",
    "grep -rn supersedes src/",
    "ls -la && git status",
])
def test_quoted_text_heredocs_and_plain_commands_do_not_fire(env, command):
    assert env.sh(command) == (0, None)
    assert _events() == []


def test_a_quoted_script_path_still_fires(env):
    command = '"C:/my brain/venv/Scripts/python.exe" "C:/my brain/src/utils/agent_skills/tickets/ticket_merge.py" X --into Y'
    _denied(env.sh(command)[1], "docs/rules/220-ticket-closing.md")


@pytest.mark.parametrize("command", [
    "memory_read.py --id 4 --supersedes",                  # not memory_write
    "ticket_list.py --resolve-finding",                     # not ticket_update
    "simplex memory search --query x",
    "simplex project list",
    "simplex checklist audit",
])
def test_flags_without_their_tool_and_other_subcommands_do_not_fire(env, command):
    assert env.sh(command) == (0, None)


def test_a_push_to_another_repo_does_not_fire(env):
    assert env.sh(f'git -C "{env.other}" push origin main') == (0, None)
    assert env.sh(f'cd "{env.other}" && git push') == (0, None)
    assert env.sh("git push", cwd=env.other) == (0, None)
    _denied(env.sh(f'git -C "{env.root}" push origin develop', cwd=env.other)[1], "docs/rules/630-git.md")


def test_a_write_of_another_file_does_not_fire(env):
    for tool in ("Write", "Edit", "MultiEdit"):
        assert env.run({"file_path": "testing/2026-11-29/notes.md"}, tool_name=tool) == (0, None)
    assert env.run({"file_path": "x-manual-tests.md.bak"}, tool_name="Write") == (0, None)


@pytest.mark.parametrize("agent", ["implementer-s", "implementer-l", "project-implementer-m", "code-reviewer-m",
                                   "code-reviewer-l", "rechecker", "prototyper", "project-prototyper",
                                   "demo--gameplay-implementer-m", "demo--prototyper", "demo--level-builder-s"])
def test_each_delegated_work_agent_fires(env, agent):
    _denied(env.run({"subagent_type": agent}, tool_name="Agent")[1], "docs/rules/420-delegated-work.md")


@pytest.mark.parametrize("agent", ["scribe", "Explore", "researcher", "verifier", "Plan", "", None])
def test_other_agents_do_not_fire(env, agent):
    assert env.run({"subagent_type": agent}, tool_name="Agent") == (0, None)


def test_ungated_tools_do_not_fire(env):
    assert env.run({"command": "simplex memory retire 3"}, tool_name="Read") == (0, None)
    assert env.run({"file_path": "x-manual-tests.md"}, tool_name="NotebookEdit") == (0, None)
    assert _events() == []


# ---------------------------------------------------------- skips and failing open

def test_a_subagents_call_is_never_refused_and_never_counts_as_a_read(env):
    rule = "docs/rules/220-ticket-closing.md"
    assert env.sh("simplex ticket merge A --into B", agent_type="scribe") == (0, None)
    assert _events() == [("skipped", "subagent")]
    env.read(rule, agent_type="scribe")
    _denied(env.sh("simplex ticket merge A --into B")[1], rule)


def test_a_missing_rule_file_is_skipped(env):
    (env.root / "docs/rules/630-git.md").unlink()
    assert env.sh("git push") == (0, None)
    assert _events() == [("skipped", "rule-file-missing")]


def test_a_crash_prints_the_degraded_marker_and_allows(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced")
    monkeypatch.setattr(rule_guard, "matched_rules", boom)
    assert env.sh("git push") == (0, {"systemMessage": "[rule-guard degraded: RuntimeError]"})
    assert _events() == [("degraded", "RuntimeError")]


def test_unparseable_payload_fails_open(env, monkeypatch):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(b"not json")))
    assert rule_guard.main() == 0


def test_a_non_matching_command_opens_no_database():
    """Every shell call reaches the hook; a miss must not import hook_state or push_guard."""
    probe = ("import sys; sys.path.insert(0, sys.argv[1]); import rule_guard; rc = rule_guard.main(); "
             "print(rc, any(m.endswith('hook_state') or m.endswith('push_guard') for m in sys.modules))")
    payload = json.dumps({"session_id": "s1", "tool_name": "Bash",
                          "tool_input": {"command": "ls -la && git status"}, "cwd": "."})
    out = subprocess.run([sys.executable, "-c", probe, str(AGENT_SKILLS)], input=payload,
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.stdout.strip() == "0 False", out.stderr


def test_the_script_has_no_shebang():
    first = (AGENT_SKILLS / "rule_guard.py").read_text(encoding="utf-8").splitlines()[0]
    assert not first.startswith("#!")


# ---------------------------------------------------------- fix round 1

def test_two_reads_recorded_from_separate_starting_states_both_count(env, monkeypatch):
    """Finding 1: two Reads whose PostToolUse hooks run at once. Each write is made
    while get_state still answers 'nothing recorded' (the state each hook started
    from), so a write that read first and replaced one blob would lose the other read."""
    with monkeypatch.context() as m:
        m.setattr(hook_state, "get_state", lambda hook, sid, default=None: default)
        env.read("docs/rules/220-ticket-closing.md")
        env.read("docs/rules/630-git.md")
    assert env.sh("git push && simplex ticket merge A --into B") == (0, None)


@pytest.mark.parametrize("command", [
    "git add src/utils/agent_skills/memory/memory_sweep.py",
    "grep -n def src/utils/agent_skills/memory/memory_tree.py",
    "venv/Scripts/ruff.exe check src/utils/agent_skills/memory/distiller.py",
    "git diff src/utils/agent_skills/tickets/ticket_merge.py",
    "venv/Scripts/python.exe -m pytest tests/test_memory_sweep.py",
    "pytest tests/test_memory_sweep.py",
    "venv/bin/python -m memory.memory_sweep",
    "python -c 'import memory_sweep'",
    "python scripts/run_memory_sweep.py",
])
def test_a_mention_of_a_guarded_script_is_no_run(env, command):
    assert env.sh(command) == (0, None)


@pytest.mark.parametrize("command", [
    "simplex files scan",
    "simplex files scan --json",
    "venv/Scripts/simplex.exe files review --json",
    "simplex files sweep",
    "venv/bin/python src/utils/agent_skills/file_sweep.py sweep",
    "python src/utils/agent_skills/file_sweep.py review",
    "venv/Scripts/python.exe -m pytest tests/test_file_sweep.py -k resolve",
    "git add src/utils/agent_skills/file_sweep.py",
    'git commit -m "simplex files resolve F1 --archive"',
])
def test_the_file_sweep_reads_and_its_queue_run_free(env, command):
    """SIMP-D2-233: only resolve and archive need rule 640; scan, review and
    sweep change nothing a user decides."""
    assert env.sh(command) == (0, None)


@pytest.mark.parametrize("command, rule", [
    ("venv/Scripts/python.exe src/utils/agent_skills/tickets/ticket_merge.py X --into Y",
     "docs/rules/220-ticket-closing.md"),
    ("python3 src/utils/agent_skills/memory/memory_sweep.py --review", "docs/rules/320-memory-upkeep.md"),
    ("py -3 -X utf8 src/utils/agent_skills/memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("./src/utils/agent_skills/memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("cd src && FOO=1 python memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("& venv/Scripts/python.exe src/utils/agent_skills/memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("if ($?) { venv/Scripts/python.exe memory/distiller.py }", "docs/rules/320-memory-upkeep.md"),
])
def test_a_run_of_a_guarded_script_fires(env, command, rule):
    _denied(env.sh(command)[1], rule)


# ---------------------------------------------------------- fix round 2: wrappers and the shared decision

@pytest.mark.parametrize("command, rule", [
    ("timeout 300 python src/utils/agent_skills/memory/memory_sweep.py --review", "docs/rules/320-memory-upkeep.md"),
    ("timeout -s KILL --preserve-status 5m venv/bin/python memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("uv run python src/utils/agent_skills/tickets/ticket_merge.py A --into B", "docs/rules/220-ticket-closing.md"),
    ("uv run --no-project --with pyyaml python tickets/ticket_merge.py A --into B",
     "docs/rules/220-ticket-closing.md"),
    ("env FOO=1 BAR=2 python3 memory/memory_retire.py --id 3", "docs/rules/310-memory-tools.md"),
    ("env -u HOME python memory/memory_retire.py --id 3", "docs/rules/310-memory-tools.md"),
    ("PYTHONIOENCODING=utf-8 python memory/distiller.py", "docs/rules/320-memory-upkeep.md"),
    ("nice -n 10 python memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("time python conversation/conversation_purge.py --older-than 90", "docs/rules/510-conversation-history.md"),
    ("winpty python memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ('"$P" "${CLAUDE_PROJECT_DIR}/src/utils/agent_skills/tickets/ticket_merge.py" A --into B',
     "docs/rules/220-ticket-closing.md"),
    ("$P src/utils/agent_skills/tickets/ticket_merge.py A --into B", "docs/rules/220-ticket-closing.md"),
    ("${PY} memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("timeout 60 $P memory/memory_sweep.py", "docs/rules/320-memory-upkeep.md"),
    ("venv/Scripts/python.exe -m simplex_cli memory retire 3 --reason x", "docs/rules/310-memory-tools.md"),
    ("python -m simplex_cli.cli project use demo", "docs/rules/120-projects.md"),
    ("python3 -u -m simplex_cli ticket merge A --into B", "docs/rules/220-ticket-closing.md"),
])
def test_a_run_behind_a_wrapper_or_a_variable_fires(env, command, rule):
    _denied(env.sh(command)[1], rule)


@pytest.mark.parametrize("command", [
    "timeout 5 git add src/utils/agent_skills/tickets/ticket_merge.py",
    'echo "$P" ticket_merge.py',
    "echo $P memory_sweep.py",
    "uv run pytest tests/test_memory_sweep.py",
    "env FOO=1 grep -n x memory/memory_tree.py",
    "nice git diff tickets/ticket_merge.py",
    "python -m simplex_cli memory search --query x",
    'git commit -m "python -m simplex_cli memory retire 3"',
    "cat <<'EOF' > x.txt\ntimeout 5 python memory_sweep.py\n$P ticket_merge.py\nEOF",
    "$P memory/test_memory_sweep.py",
])
def test_a_wrapper_or_a_variable_before_a_mere_mention_does_not_fire(env, command):
    assert env.sh(command) == (0, None)


def test_unread_rule_files_is_the_hooks_own_decision(env):
    """agent_guard asks unread_rule_files; main denies from decide: one decision."""
    launch = {"subagent_type": "implementer-m", "prompt": "x"}
    assert rule_guard.unread_rule_files("s1", "Agent", launch) == ["docs/rules/420-delegated-work.md"]
    assert rule_guard.unread_rule_files("s1", "Agent", launch, agent_type="scribe") == []
    assert rule_guard.unread_rule_files("s1", "Agent", {"subagent_type": "scribe"}) == []
    assert rule_guard.rule_ids(["docs/rules/420-delegated-work.md"]) == ["420"]
    env.read("docs/rules/420-delegated-work.md")
    assert rule_guard.unread_rule_files("s1", "Agent", launch) == []
    assert env.run(launch, tool_name="Agent") == (0, None)


@pytest.mark.parametrize("command", [
    "simplex files sync",
    "simplex files sync --force --json",
    "simplex files query --tag claude-ref",
    "simplex files tag a.py --add x",
    "python src/utils/agent_skills/file_index.py sync",
    "venv/bin/python src/utils/agent_skills/file_index.py query --tag claude-ref",
    "venv/Scripts/python.exe src/utils/agent_skills/file_index.py tag a.py --add x",
    "git add src/utils/agent_skills/file_index.py",
    'git commit -m "simplex files summarize --dry-run"',
])
def test_file_index_local_commands_run_free(env, command):
    """SIMP-D1-326: sync, query, and tag are local/free and never trigger rule 320 or 640."""
    assert env.sh(command) == (0, None)
