"""simplex CLI dispatcher contract (SIMP-D2-023): every mapped subcommand
reaches its module, --help exits 0, unknown commands exit 2, project use is
a pure git-checkout wrapper."""
import sys
import types

from simplex_cli import cli


def test_no_args_prints_usage(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "simplex ticket create" in out
    assert "simplex project use" in out


def test_every_mapped_subcommand_help_exits_0():
    for words, (module, _injected) in cli.COMMANDS.items():
        if module == "memory.session_digest":
            continue  # digest has no argparse — --help would run a real digest
        rc = cli.main(list(words) + ["--help"])
        assert rc == 0, f"--help failed for: {' '.join(words)}"


def test_unknown_command_exits_2(capsys):
    assert cli.main(["frobnicate"]) == 2
    assert "unknown command" in capsys.readouterr().err


def test_unknown_project_subcommand_exits_2(capsys):
    assert cli.main(["project", "destroy"]) == 2


def test_argv_restored_after_dispatch():
    before = list(sys.argv)
    cli.main(["status", "--help"])
    assert sys.argv == before


def test_injected_args_reach_module(monkeypatch):
    seen = {}
    fake = types.ModuleType("conversation.conversation_read")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "conversation.conversation_read", fake)
    rc = cli.main(["history", "search", "--query", "x"])
    assert rc == 0
    assert seen["argv"] == ["--action", "search", "--query", "x"]


def test_memory_miss_and_explain_eval_reach_their_modules(monkeypatch):
    """SIMP-L3-030: `simplex memory miss` -> recall_miss; `simplex memory explain
    --eval` -> memory_recall with --explain injected before --eval."""
    assert cli.COMMANDS[("memory", "miss")] == ("memory.recall_miss", [])
    seen = {}
    for name in ("memory.recall_miss", "memory.memory_recall"):
        fake = types.ModuleType(name)

        def fake_main(name=name):
            seen[name] = sys.argv[1:]
            return 0
        fake.main = fake_main
        monkeypatch.setitem(sys.modules, name, fake)
    assert cli.main(["memory", "miss", "163", "--prompt-id", "4"]) == 0
    assert cli.main(["memory", "explain", "--eval"]) == 0
    assert seen == {"memory.recall_miss": ["163", "--prompt-id", "4"],
                    "memory.memory_recall": ["--explain", "--eval"]}


def test_memory_tree_reaches_its_module(monkeypatch):
    """SIMP-L3-031: `simplex memory tree <sub>` -> memory_tree_cli, the
    subcommand passed through as the first argument."""
    assert cli.COMMANDS[("memory", "tree")] == ("memory.memory_tree_cli", [])
    seen = {}
    fake = types.ModuleType("memory.memory_tree_cli")

    def fake_main():
        seen["argv"] = sys.argv[1:]
        return 0
    fake.main = fake_main
    monkeypatch.setitem(sys.modules, "memory.memory_tree_cli", fake)
    assert cli.main(["memory", "tree", "show", "global", "--members"]) == 0
    assert seen["argv"] == ["show", "global", "--members"]


def test_project_use_checks_out_mapped_branch(fake_projects, monkeypatch, capsys):
    calls = {}

    def fake_run(cmd, cwd=None, **kw):
        calls["cmd"], calls["cwd"] = cmd, cwd
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    rc = cli.main(["project", "use", "alpha"])
    assert rc == 0
    assert calls["cmd"] == ["git", "checkout", "alpha-branch"]
    assert calls["cwd"] == str(cli.REPO_ROOT)
    assert "OK active project: alpha" in capsys.readouterr().out


def test_project_use_unknown_project_exits_1(fake_projects, capsys):
    assert cli.main(["project", "use", "nope"]) == 1
    assert "not registered" in capsys.readouterr().err


def test_project_list_marks_active(fake_projects, on_branch, capsys):
    on_branch("alpha-branch")
    assert cli.main(["project", "list"]) == 0
    out = capsys.readouterr().out
    assert "* alpha" in out
    assert "simplex_mind" in out


# ── SIMP-D2-104: piped output is UTF-8 regardless of the shell ───────────────

class _Stream:
    def __init__(self, encoding):
        self.encoding = encoding
        self.calls = []

    def reconfigure(self, **kw):
        self.calls.append(kw)
        self.encoding = kw["encoding"]


def test_force_utf8_reconfigures_cp1252_streams_only(monkeypatch):
    out, err = _Stream("cp1252"), _Stream("utf-8")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    cli._force_utf8()
    assert out.calls == [{"encoding": "utf-8", "errors": "replace"}]
    assert err.calls == []  # already UTF-8: untouched


def test_force_utf8_tolerates_streams_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, "stdout", types.SimpleNamespace(encoding="cp1252"))
    cli._force_utf8()  # must not raise, must not touch the stream
    assert sys.stdout.encoding == "cp1252"
