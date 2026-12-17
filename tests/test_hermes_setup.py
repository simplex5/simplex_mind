"""scripts/hermes_setup.py (SIMP-D1-250, SIMP-D1-319): the one command that writes
wiring.py into Hermes's config.yaml, links the delegation plugin, and links the TUI
statusline widget. Hermetic: a temp git repository with a linked worktree (no venv of
its own, falling back to the main checkout's), a temp Hermes home whose config.yaml
was built here (user hooks, secret-looking keys, Hermes's own sections, comments),
and the PyYAML writer unless a test fakes the hermes command."""
import importlib.util
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path, PureWindowsPath

import pytest
import yaml

import doctor
from hermes_bridge import bridge, doctor_checks, wiring

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("hermes_setup_under_test", REPO / "scripts" / "hermes_setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)

SECRETS = ("sk-test-secret-123", "sk-or-test-secret-456", "hunter2-token")
CONFIG = f"""\
# Hermes's own config (a comment)
_config_version: 52
model:
  default: some-model   # an inline comment
  provider: openrouter
OPENROUTER_API_KEY: {SECRETS[0]}
providers:
  openrouter:
    api_key: {SECRETS[1]}
hooks:
  pre_llm_call:
    - command: /usr/bin/true --token {SECRETS[2]}
      timeout: 5
  pre_tool_call:
    - command: /usr/bin/env my-own-guard
      matcher: terminal
    - command: /old/venv/bin/python /old/src/utils/agent_skills/hermes_bridge/retired_recall_adapter.py
plugins:
  enabled: [foo]
  disabled: [simplex, bar]
"""
LEFT_ON_REMOVE = ("hooks_auto_accept", "skills", "context_file_max_chars", "hooks.output_spill")


def _symlinks_work(tmp_path) -> bool:
    try:
        os.symlink(tmp_path / "absent", tmp_path / "probe-link")
        os.unlink(tmp_path / "probe-link")
        return True
    except OSError:
        return False


@pytest.fixture
def links_ok(tmp_path):
    if not _symlinks_work(tmp_path):
        pytest.skip("this machine makes no symlinks (Windows without Developer Mode)")


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """{main, wt, home, cfg}: a main checkout with a venv Python, a linked worktree
    of it (no venv of its own), and a Hermes home with CONFIG. The hermes command is
    not used."""
    main, wt, home = tmp_path / "main", tmp_path / "wt", tmp_path / "hermes-home"
    adapters = main / wiring.ADAPTER_DIR
    adapters.mkdir(parents=True)
    for hook in wiring.HOOKS:
        (adapters / hook.adapter).write_text("# placeholder\n", encoding="utf-8")
    (main / wiring.PLUGIN_DIR).mkdir()
    (main / wiring.PLUGIN_DIR / "plugin.yaml").write_text("name: simplex\n", encoding="utf-8")
    (main / wiring.WIDGET_DIR).mkdir()
    for name in wiring.WIDGETS:
        (main / wiring.WIDGET_DIR / name).write_text("// the widget\n", encoding="utf-8")
    (main / ".gitignore").write_text("database/\nprojects.yaml\nvenv/\n", encoding="utf-8")
    git(main, "init", "-q")
    git(main, "add", "-A")
    git(main, "commit", "-qm", "base")
    git(main, "worktree", "add", "-q", "-b", "hermes", str(wt))
    python = bridge._venv_py_path(main)
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    home.mkdir()
    cfg = home / "config.yaml"
    cfg.write_text(CONFIG, encoding="utf-8")
    if os.name != "nt":
        os.chmod(cfg, 0o600)
    monkeypatch.setattr(setup, "hermes_cli", lambda: None)
    return {"main": main.resolve(), "wt": wt.resolve(), "home": home, "cfg": cfg}


def run(b, *flags, repo=None):
    argv = ["--repo", str(repo or b["wt"]), "--hermes-home", str(b["home"]), *flags]
    return setup.main(argv)


def config(b) -> dict:
    return yaml.safe_load(b["cfg"].read_text(encoding="utf-8"))


def backups(b) -> list:
    """The brain's backups: in a folder of its own, where Hermes's sweep of config.yaml.bak.* never looks."""
    folder = b["home"] / "simplex-backups"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def without(conf: dict, *keys) -> dict:
    """`conf` without the dotted keys (a copy)."""
    conf = json.loads(json.dumps(conf))
    for key in keys:
        *parents, last = key.split(".")
        node = conf
        for part in parents:
            node = node.get(part, {})
        node.pop(last, None)
    return conf


OWNED = ("hooks", "hooks_auto_accept", "skills", "context_file_max_chars", "plugins", "delegation")


# ── the dry run ──────────────────────────────────────────────────────────────

def test_the_dry_run_changes_nothing_and_prints_no_secret(brain, capsys, links_ok):
    before = brain["cfg"].read_bytes()
    assert run(brain) == 0
    out = capsys.readouterr().out
    assert brain["cfg"].read_bytes() == before and backups(brain) == []
    assert not (brain["home"] / "plugins").exists()
    for secret in SECRETS + ("some-model", "openrouter", "my-own-guard"):
        assert secret not in out
    assert "WOULD config.yaml: hooks:" in out
    for hook in wiring.HOOKS:                       # the brain's block, shown in full
        assert str(wiring.adapter_path(brain["wt"], hook.adapter)) in out
    assert "(1 entry of your own first)" in out and "OK dry run: nothing is changed" in out
    assert "comments in config.yaml are not kept (the backup keeps them)" in out


def test_a_config_that_does_not_parse_is_named_by_place_without_its_text(brain, capsys):
    brain["cfg"].write_text(f"a: 1\nOPENROUTER_API_KEY: {SECRETS[0]} : broken\n", encoding="utf-8")
    assert run(brain, "--apply") == 1
    out = capsys.readouterr().out
    assert "is not valid YAML at line 2" in out and "nothing was changed" in out
    assert SECRETS[0] not in out and backups(brain) == []


# ── apply ────────────────────────────────────────────────────────────────────

def test_apply_writes_the_canonical_block_and_keeps_everything_else(brain, capsys, links_ok):
    original = config(brain)
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    for secret in SECRETS:
        assert secret not in out
    now = config(brain)
    assert without(now, *OWNED) == without(original, *OWNED)       # every key it does not own, equal
    assert now["model"] == original["model"] and now["providers"] == original["providers"]
    found = [(event, adapter) for event, adapter, _ in doctor_checks.brain_entries(now["hooks"])]
    assert found == [(h.event, h.adapter) for h in wiring.HOOKS]   # the stale adapter is gone
    assert now["hooks"]["pre_llm_call"][0] == original["hooks"]["pre_llm_call"][0]     # the user's first
    assert now["hooks"]["pre_tool_call"][0] == original["hooks"]["pre_tool_call"][0]
    for event, adapter, entry in doctor_checks.brain_entries(now["hooks"]):
        hook = next(h for h in wiring.HOOKS if (h.event, h.adapter) == (event, adapter))
        assert entry == wiring.hook_entry(hook, setup.hook_command(bridge._venv_py_path(brain["main"]),
                                                                   wiring.adapter_path(brain["wt"], adapter)))
    assert now["plugins"] == {"enabled": ["foo", "simplex"], "disabled": ["bar"]}
    assert now["delegation"] == {"backend": "simplex"} and now["hooks_auto_accept"] is True
    assert now["skills"] == {"trusted_project_dirs": [str(brain["wt"])], "project_discovery": True}
    assert now["context_file_max_chars"] == 100000 and now["hooks"]["output_spill"] == {"max_chars": 20000}
    (saved,) = backups(brain)
    saved = brain["home"] / "simplex-backups" / saved
    assert saved.read_text(encoding="utf-8") == CONFIG              # the comments are kept there
    assert len(saved.name) == len("config.yaml.20261115T031907Z") and f"OK backup {saved}" in out
    assert not list(brain["home"].glob("config.yaml.bak*"))         # nothing Hermes would move away
    if os.name != "nt":
        assert saved.stat().st_mode & 0o777 == 0o600
        assert brain["cfg"].stat().st_mode & 0o777 == 0o600


def test_disabled_simplex_is_taken_out_with_a_warning(brain, capsys, links_ok):
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    assert "WARN 'simplex' was in plugins.disabled" in out
    assert config(brain)["plugins"]["disabled"] == ["bar"]


def test_a_second_apply_changes_nothing_and_writes_no_backup(brain, capsys, links_ok):
    assert run(brain, "--apply") == 0
    written = brain["cfg"].read_bytes()
    capsys.readouterr()
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    assert out.strip().endswith("OK nothing to change")
    assert brain["cfg"].read_bytes() == written and len(backups(brain)) == 1


def test_lists_gain_the_item_and_larger_numbers_stay(brain, capsys, links_ok):
    conf = yaml.safe_load(CONFIG)
    conf["skills"] = {"trusted_project_dirs": "/somewhere/else"}
    conf["context_file_max_chars"] = 250000
    conf["plugins"]["enabled"] = ["foo", "simplex"]
    brain["cfg"].write_text(yaml.safe_dump(conf), encoding="utf-8")
    assert run(brain, "--apply") == 0
    now = config(brain)
    assert now["skills"]["trusted_project_dirs"] == ["/somewhere/else", str(brain["wt"])]
    assert now["context_file_max_chars"] == 250000 and now["plugins"]["enabled"] == ["foo", "simplex"]


def test_a_plugins_enabled_that_is_not_a_list_stops_the_run(brain, capsys):
    brain["cfg"].write_text(CONFIG.replace("enabled: [foo]", "enabled: foo"), encoding="utf-8")
    assert run(brain, "--apply") == 1
    assert "plugins.enabled is not a list" in capsys.readouterr().out
    assert brain["cfg"].read_text(encoding="utf-8") == CONFIG.replace("enabled: [foo]", "enabled: foo")


def test_no_config_or_no_venv_stops_before_any_change(brain, capsys):
    bridge._venv_py_path(brain["main"]).unlink()
    assert run(brain, "--apply") == 1
    assert "no venv Python in" in capsys.readouterr().out
    assert brain["cfg"].read_text(encoding="utf-8") == CONFIG and not (brain["home"] / "plugins").exists()
    brain["cfg"].unlink()
    assert run(brain, "--apply") == 1
    assert "start hermes once" in capsys.readouterr().out


# ── the plugin link ──────────────────────────────────────────────────────────

def test_the_plugin_link_points_at_this_checkouts_delegation_folder(brain, links_ok):
    assert run(brain, "--apply") == 0
    link = brain["home"] / "plugins" / "simplex"
    assert doctor_checks.is_link(link)
    assert os.path.samefile(link, brain["wt"] / wiring.PLUGIN_DIR)
    assert (link / "plugin.yaml").is_file()


def test_a_plugin_link_elsewhere_is_left_unless_force(brain, capsys, links_ok, tmp_path):
    other = tmp_path / "other-plugin"
    other.mkdir()
    link = brain["home"] / "plugins" / "simplex"
    link.parent.mkdir()
    os.symlink(other, link, target_is_directory=True)
    assert run(brain, "--apply") == 0
    assert "links to" in capsys.readouterr().out and os.path.samefile(link, other)
    assert run(brain, "--apply", "--force") == 0
    assert os.path.samefile(link, brain["wt"] / wiring.PLUGIN_DIR) and other.is_dir()


def test_a_real_plugin_folder_is_moved_aside_with_force_never_into_plugins(brain, capsys, links_ok):
    folder = brain["home"] / "plugins" / "simplex"
    folder.mkdir(parents=True)
    (folder / "mine.txt").write_text("user data", encoding="utf-8")
    assert run(brain, "--apply") == 0
    assert "is a folder, not a link" in capsys.readouterr().out and not doctor_checks.is_link(folder)
    assert run(brain, "--apply", "--force") == 0
    (aside,) = [p for p in brain["home"].iterdir() if p.name.startswith("simplex-plugin.bak.")]
    assert (aside / "mine.txt").read_text(encoding="utf-8") == "user data"
    assert sorted(p.name for p in (brain["home"] / "plugins").iterdir()) == ["simplex"]
    assert doctor_checks.is_link(folder)


def test_a_plugin_folder_is_copied_where_no_link_can_be_made(brain, capsys, links_ok, monkeypatch):
    real = os.symlink

    def no_folder_links(src, dst, target_is_directory=False):
        if target_is_directory:
            raise OSError("no folder links here")
        return real(src, dst)

    monkeypatch.setattr(setup.os, "symlink", no_folder_links)
    if os.name == "nt":                     # Windows falls back to a junction first, which needs no privilege
        import _winapi

        def no_junctions(src, dst):
            raise OSError("no junctions here")
        monkeypatch.setattr(_winapi, "CreateJunction", no_junctions)
    assert run(brain, "--apply", repo=brain["main"]) == 0
    out = capsys.readouterr().out
    copied = brain["home"] / "plugins" / "simplex"
    assert "NOTE" in out and "is a copy of" in out and (copied / "plugin.yaml").is_file()
    capsys.readouterr()
    assert run(brain, "--apply", repo=brain["main"]) == 0   # the copy counts as done
    assert capsys.readouterr().out.strip().endswith("OK nothing to change")


# ── the TUI widget (SIMP-D1-305) ─────────────────────────────────────────────

def widget(b) -> Path:
    return b["home"] / wiring.WIDGET_HOME / wiring.WIDGETS[0]


def widget_source(b, repo="wt") -> Path:
    return b[repo] / wiring.WIDGET_DIR / wiring.WIDGETS[0]


def test_the_widget_links_to_this_checkouts_file_and_remove_takes_it_out(brain, capsys, links_ok):
    assert run(brain) == 0
    assert "WOULD widget: link" in capsys.readouterr().out and not (brain["home"] / wiring.WIDGET_HOME).exists()
    assert run(brain, "--apply") == 0
    assert doctor_checks.is_link(widget(brain)) and os.path.samefile(widget(brain), widget_source(brain))
    assert sorted(p.name for p in widget(brain).parent.iterdir()) == list(wiring.WIDGETS)   # no half-made file left
    capsys.readouterr()
    assert run(brain, "--apply") == 0
    assert capsys.readouterr().out.strip().endswith("OK nothing to change")
    assert run(brain, "--remove") == 0
    assert not widget(brain).exists() and not doctor_checks.is_link(widget(brain))
    assert widget_source(brain).is_file()                            # the checkout's file is untouched


def test_a_widget_file_with_the_same_text_becomes_the_link(brain, capsys, links_ok):
    widget(brain).parent.mkdir()
    shutil.copyfile(widget_source(brain), widget(brain))            # as installed by hand before SIMP-D1-305
    assert run(brain, "--apply") == 0
    assert "(the same text) with a link" in capsys.readouterr().out
    assert doctor_checks.is_link(widget(brain)) and os.path.samefile(widget(brain), widget_source(brain))
    assert not any(wiring.WIDGETS[0] in n for n in backups(brain))   # nothing to keep: the text is the same


def test_a_widget_file_with_other_text_is_left_unless_force_moves_it_aside(brain, capsys, links_ok):
    widget(brain).parent.mkdir()
    widget(brain).write_text("// my own edit\n", encoding="utf-8")
    assert run(brain, "--apply") == 0
    assert "holds other text than" in capsys.readouterr().out
    assert not doctor_checks.is_link(widget(brain))
    assert widget(brain).read_text(encoding="utf-8") == "// my own edit\n"
    assert run(brain, "--apply", "--force") == 0
    (aside,) = [p for p in (brain["home"] / "simplex-backups").iterdir() if p.name.startswith(wiring.WIDGETS[0])]
    assert aside.read_text(encoding="utf-8") == "// my own edit\n"
    assert doctor_checks.is_link(widget(brain)) and os.path.samefile(widget(brain), widget_source(brain))


def test_a_widget_link_elsewhere_is_left_unless_force_and_remove_leaves_it(brain, capsys, links_ok, tmp_path):
    other = tmp_path / "other.mjs"
    other.write_text("// another widget\n", encoding="utf-8")
    widget(brain).parent.mkdir()
    os.symlink(other, widget(brain))
    assert run(brain, "--apply") == 0
    assert "links to" in capsys.readouterr().out and os.path.samefile(widget(brain), other)
    assert run(brain, "--remove") == 0
    assert "left as it is" in capsys.readouterr().out and os.path.samefile(widget(brain), other)
    assert run(brain, "--apply", "--force") == 0
    assert os.path.samefile(widget(brain), widget_source(brain)) and other.is_file()


def test_a_widget_is_copied_where_no_file_link_can_be_made(brain, capsys, links_ok, monkeypatch):
    real = os.symlink

    def no_file_links(src, dst, target_is_directory=False):
        if not target_is_directory:
            raise OSError("no file links here")
        return real(src, dst, target_is_directory=True)

    monkeypatch.setattr(setup.os, "symlink", no_file_links)
    assert run(brain, "--apply", repo=brain["main"]) == 0
    out = capsys.readouterr().out
    assert "NOTE" in out and "is a copy of" in out and not doctor_checks.is_link(widget(brain))
    assert widget(brain).read_bytes() == widget_source(brain, "main").read_bytes()
    assert run(brain, "--apply", repo=brain["main"]) == 0   # the copy counts as done
    assert capsys.readouterr().out.strip().endswith("OK nothing to change")


def test_the_shipped_widget_is_the_file_wiring_names():
    for name in wiring.WIDGETS:
        text = (REPO / wiring.WIDGET_DIR / name).read_text(encoding="utf-8")
        assert "export default function register(sdk)" in text and "defineWidgetApp" in text


# ── remove ───────────────────────────────────────────────────────────────────

def test_remove_takes_the_brains_part_out_and_keeps_the_users(brain, capsys, links_ok):
    original = config(brain)
    assert run(brain, "--apply") == 0
    assert run(brain, "--remove") == 0
    out = capsys.readouterr().out
    now = config(brain)
    assert doctor_checks.brain_entries(now["hooks"]) == []
    assert now["hooks"]["pre_llm_call"] == original["hooks"]["pre_llm_call"]
    assert now["hooks"]["pre_tool_call"] == original["hooks"]["pre_tool_call"][:1]
    assert now["plugins"] == {"enabled": ["foo"], "disabled": ["bar"]}
    assert "delegation" not in now and "trusted_project_dirs" not in now.get("skills", {})
    expected = json.loads(json.dumps(original))                    # the original, less the brain's parts
    expected["hooks"]["pre_tool_call"] = original["hooks"]["pre_tool_call"][:1]
    expected["plugins"]["disabled"] = ["bar"]
    assert without(now, *LEFT_ON_REMOVE) == without(expected, *LEFT_ON_REMOVE)
    assert "are left as they are" in out and len(backups(brain)) == 2
    assert not (brain["home"] / "plugins" / "simplex").exists()
    assert not (brain["home"] / wiring.WIDGET_HOME / wiring.WIDGETS[0]).exists()


@pytest.mark.parametrize("line", ["    api_key: !FakePass-123\n", "    api_key: *fakekey-456\n"])
def test_a_parse_error_names_only_the_path_and_the_line(brain, capsys, line):
    """I2: PyYAML's problem text quotes the file (a tag or an alias name)."""
    brain["cfg"].write_text("model: x\nproviders:\n  openrouter:\n" + line, encoding="utf-8")
    assert run(brain, "--apply") == 1
    out = capsys.readouterr().out
    assert "FakePass" not in out and "fakekey" not in out
    assert f"{brain['cfg']} is not valid YAML at line 4" in out


def test_the_bridges_context_cut_is_wirings_spill_limit():
    """M1: one number for the hook context Hermes shows inline and for the bridge's own cut."""
    (spill,) = [s.value for s in wiring.SETTINGS if s.key == "hooks.output_spill.max_chars"]
    assert bridge.SPILL_MAX_CHARS == spill == wiring.SPILL_MAX_CHARS
    assert f"{spill:,}" in bridge.DIGEST_CUT_NOTE


def test_the_main_checkout_is_found_from_the_worktree(brain):
    assert doctor_checks.main_checkout(brain["wt"]).resolve() == brain["main"]
    assert doctor_checks.main_checkout(brain["main"]).resolve() == brain["main"]
    assert doctor_checks.main_checkout(brain["wt"] / "database-not-a-root") is None


def test_the_links_are_made_before_the_config_is_written(brain, capsys, links_ok, monkeypatch):
    """I3: a plugin/widget link that cannot be made leaves config.yaml as it was."""
    def no_plugin_link(*args, **kwargs):
        raise OSError("refused")

    monkeypatch.setattr(setup, "make_dir_link", no_plugin_link)
    assert run(brain, "--apply") == 1
    assert "refused" in capsys.readouterr().out
    assert brain["cfg"].read_text(encoding="utf-8") == CONFIG and backups(brain) == []


# ── doctor ───────────────────────────────────────────────────────────────────

def doctor_lines(b, monkeypatch) -> dict:
    monkeypatch.setenv("HERMES_HOME", str(b["home"]))
    folder = b["wt"] / wiring.ADAPTER_DIR
    return {r["name"]: r for r in doctor_checks.check_hermes(doctor, b["wt"], folder)}


def test_doctor_warns_before_and_is_ok_after_apply(brain, monkeypatch, links_ok):
    before = doctor_lines(brain, monkeypatch)
    assert before["hermes hooks"]["level"] == doctor.FAIL
    assert before["hermes settings"]["level"] != doctor.OK
    assert before["hermes plugin"]["level"] == doctor.WARN
    assert before["hermes widget"]["level"] == doctor.WARN
    assert run(brain, "--apply") == 0
    after = doctor_lines(brain, monkeypatch)
    assert {name: r["level"] for name, r in after.items()} == {
        "hermes hooks": doctor.OK, "hermes settings": doctor.OK, "hermes relay": doctor.OK,
        "hermes plugin": doctor.OK, "hermes widget": doctor.OK}, after


# ── commands as Hermes splits them ───────────────────────────────────────────

def _windows_split(line: str) -> list:
    """Hermes's split_command_line on Windows (hermes_cli/_subprocess_compat.py)."""
    out = []
    for tok in shlex.split(line, posix=False):
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
            tok = tok[1:-1]
        out.append(tok)
    return out


@pytest.mark.parametrize("root", [r"C:\Users\me\simplex_mind", r"C:\Users\Jane Doe\my projects\simplex_mind"])
def test_windows_commands_split_back_into_the_interpreter_and_the_script(root):
    python = setup.venv_python(root, windows=True)
    script = PureWindowsPath(root) / "src" / "utils" / "agent_skills" / "hermes_bridge" / "ingest_adapter.py"
    assert python == PureWindowsPath(root) / "venv" / "Scripts" / "python.exe"
    line = setup.hook_command(python, script, windows=True)
    assert _windows_split(line) == [str(python), str(script)]


def test_posix_commands_with_spaces_split_back_too(tmp_path):
    python, script = "/home/a b/venv/bin/python", "/home/a b/src/utils/agent_skills/hermes_bridge/x_adapter.py"
    assert shlex.split(setup.hook_command(python, script, windows=False)) == [python, script]


def test_the_interpreter_on_this_os_is_the_bridges(tmp_path):
    assert setup.venv_python(tmp_path) == bridge._venv_py_path(tmp_path)


# ── the hermes command writer ────────────────────────────────────────────────

def _fake_hermes(calls, fail_on=None):
    """subprocess.run standing in for `hermes config set|unset`, editing the file with PyYAML."""
    real_run = subprocess.run

    def fake(argv, **kw):
        if not argv or argv[0] != "hermes-fake":
            return real_run(argv, **kw)
        calls.append((argv, kw))
        cfg = Path(kw["env"]["HERMES_HOME"]) / "config.yaml"
        conf = yaml.safe_load(cfg.read_text(encoding="utf-8"))
        _, _, verb, key, *value = argv
        if key == fail_on:                       # an error line that quotes the value it was given
            return subprocess.CompletedProcess(argv, 1, f"{value}\n", f"✗ refused {value}\n")
        *parents, last = key.split(".")
        node = conf
        for part in parents:
            node = node.setdefault(part, {})
        if verb == "unset":
            node.pop(last, None)
        else:
            raw = value[0]
            node[last] = raw if raw == "simplex" else yaml.safe_load(raw)
        cfg.write_text(yaml.safe_dump(conf, sort_keys=False), encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "✓ Set\n", "")
    return fake


def test_with_hermes_on_path_each_changed_key_goes_through_hermes_config(brain, capsys, monkeypatch, links_ok):
    calls = []
    monkeypatch.setattr(setup, "hermes_cli", lambda: "hermes-fake")
    monkeypatch.setattr(setup.subprocess, "run", _fake_hermes(calls))
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    assert "written with hermes config set (comments kept)" in out
    keys = [argv[3] for argv, _ in calls]
    assert keys[:2] == ["hooks.pre_llm_call", "hooks.pre_tool_call"] and "delegation" in keys
    for argv, kw in calls:
        assert argv[:3] == ["hermes-fake", "config", "set"] and kw["stdin"] is subprocess.DEVNULL
        assert kw["env"]["HERMES_HOME"] == str(brain["home"])
    assert len(doctor_checks.brain_entries(config(brain)["hooks"])) == len(wiring.HOOKS)
    assert run(brain, "--remove") == 0
    assert any(argv[2] == "unset" and argv[3] == "delegation" for argv, _ in calls)


def test_a_hermes_config_refusal_puts_the_backup_back(brain, capsys, monkeypatch, links_ok):
    calls = []
    monkeypatch.setattr(setup, "hermes_cli", lambda: "hermes-fake")
    monkeypatch.setattr(setup.subprocess, "run", _fake_hermes(calls, fail_on="hooks.pre_llm_call"))
    assert run(brain, "--apply") == 1
    out = capsys.readouterr().out
    assert "hermes config set hooks.pre_llm_call exited 1" in out and "put back from" in out
    assert str(brain["home"] / "simplex-backups") in out
    assert SECRETS[2] not in out                 # the user's own hook, in the value hermes was given
    assert brain["cfg"].read_text(encoding="utf-8") == CONFIG


def test_the_script_runs_as_a_command(brain, links_ok):
    """By path, as the docs give it, with the venv's interpreter: a dry run, exit 0."""
    done = subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_setup.py"), "--repo", str(brain["main"]),
                           "--hermes-home", str(brain["home"])],
                          capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, PATH=""))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "OK dry run" in done.stdout and brain["cfg"].read_text(encoding="utf-8") == CONFIG


# ── the real hermes command (skipped where it is not installed) ──────────────

USER_HOOK = """/usr/bin/env "my tool" --name 'a b' --say="it's \\"quoted\\"" --é"""


@pytest.mark.skipif(shutil.which("hermes") is None or os.name == "nt", reason="the hermes command is not installed")
def test_the_real_hermes_writer_keeps_the_backup_restores_it_and_the_users_hooks(brain, capsys, monkeypatch,
                                                                                 links_ok, tmp_path):
    """I1, on the real command (a fake hid it once): Hermes moves every config.yaml.bak.* beside
    config.yaml into backups/config/ on its first config set. The brain's backup is elsewhere, so a
    refusal half-way puts the whole file back. M3: a user's hook command with spaces and quotes,
    passed through `hermes config set`, comes back byte-equal. One Hermes home for both runs: the
    first call prepares Hermes's runtime there (about 15 s)."""
    hermes = shutil.which("hermes")
    config = CONFIG.replace("/usr/bin/true --token " + SECRETS[2], USER_HOOK.replace("\\", "\\\\")
                            .replace('"', '\\"').join('""'))
    assert yaml.safe_load(config)["hooks"]["pre_llm_call"][0]["command"] == USER_HOOK
    brain["cfg"].write_text(config, encoding="utf-8")
    monkeypatch.setattr(setup, "hermes_cli", lambda: hermes)
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    assert "written with hermes config set (comments kept)" in out
    now = brain["cfg"].read_text(encoding="utf-8")
    assert "# Hermes's own config (a comment)" in now and "# an inline comment" in now
    assert yaml.safe_load(now)["hooks"]["pre_llm_call"][0]["command"] == USER_HOOK
    assert config.splitlines()[11] in now.splitlines()               # the user's own line, as it was
    (saved,) = backups(brain)
    assert (brain["home"] / "simplex-backups" / saved).read_text(encoding="utf-8") == config

    # a refusal on the 4th call: the whole file is put back from the brain's backup
    brain["cfg"].write_text(config, encoding="utf-8")
    counter, wrapper = tmp_path / "calls", tmp_path / "hermes-refuses-the-4th"
    wrapper.write_text(f"""#!/bin/sh
n=$(cat "{counter}" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "{counter}"
[ "$n" -eq 4 ] && exit 1
exec "{hermes}" "$@"
""", encoding="utf-8")
    wrapper.chmod(0o755)
    monkeypatch.setattr(setup, "hermes_cli", lambda: str(wrapper))
    assert run(brain, "--apply") == 1
    out = capsys.readouterr().out
    assert "exited 1" in out and "put back from" in out and "No such file" not in out
    assert brain["cfg"].read_text(encoding="utf-8") == config


def test_a_failed_config_write_under_remove_leaves_the_links_in_place(brain, capsys, monkeypatch, links_ok):
    """--remove writes the config first and unlinks after: when hermes config unset fails, the
    restored config's hooks still find their links (and the plugin)."""
    assert run(brain, "--apply") == 0
    applied = brain["cfg"].read_text(encoding="utf-8")
    capsys.readouterr()
    calls = []
    monkeypatch.setattr(setup, "hermes_cli", lambda: "hermes-fake")
    monkeypatch.setattr(setup.subprocess, "run", _fake_hermes(calls, fail_on="hooks.pre_llm_call"))
    assert run(brain, "--remove") == 1
    out = capsys.readouterr().out
    assert "exited 1" in out and "put back from" in out
    assert brain["cfg"].read_text(encoding="utf-8") == applied
    assert doctor_checks.is_link(brain["home"] / "plugins" / "simplex")
    assert doctor_checks.is_link(widget(brain))


def test_the_relay_cut_note_names_the_cut_it_makes():
    from hermes_bridge import project_relay_adapter
    assert f"{wiring.SPILL_MAX_CHARS:,}-character" in project_relay_adapter.CUT_NOTE


def test_write_config_allows_hermes_migrated_plugins_enabled_and_warns(brain, capsys, monkeypatch, links_ok):
    """SIMP-D1-319: hermes config set migrating _config_version (e.g. 52 -> 59) may
    append bundled plugins like 'google' to plugins.enabled; write_config warns
    instead of rolling back when simplex membership and planned entries stay."""
    real_fake = _fake_hermes([])
    calls = []

    def migrating_hermes(argv, **kw):
        res = real_fake(argv, **kw)
        calls.append(argv)
        if argv[:3] == ["hermes-fake", "config", "set"] and argv[3] == "hooks_auto_accept":
            conf = yaml.safe_load(brain["cfg"].read_text(encoding="utf-8"))
            enabled = conf.setdefault("plugins", {}).setdefault("enabled", [])
            if "google" not in enabled:
                enabled.append("google")
            brain["cfg"].write_text(yaml.safe_dump(conf, sort_keys=False), encoding="utf-8")
        return res

    monkeypatch.setattr(setup, "hermes_cli", lambda: "hermes-fake")
    monkeypatch.setattr(setup.subprocess, "run", migrating_hermes)
    assert run(brain, "--apply") == 0
    out = capsys.readouterr().out
    assert "WARN hermes changed other keys itself while writing: plugins.enabled" in out
    assert config(brain)["plugins"]["enabled"] == ["foo", "simplex", "google"]


def test_write_config_rolls_back_when_plugins_enabled_drops_planned_or_simplex(brain, capsys, monkeypatch, links_ok):
    """SIMP-D1-319: losing a planned entry or changing simplex membership still rolls back."""
    for mutated in (["google", "simplex"], ["foo", "google"]):
        brain["cfg"].write_text(CONFIG, encoding="utf-8")
        real_fake = _fake_hermes([])

        def dropping_hermes(argv, _mutated=mutated, _real=real_fake, **kw):
            res = _real(argv, **kw)
            if argv[:3] == ["hermes-fake", "config", "set"] and argv[3] == "hooks_auto_accept":
                conf = yaml.safe_load(brain["cfg"].read_text(encoding="utf-8"))
                conf.setdefault("plugins", {})["enabled"] = list(_mutated)
                brain["cfg"].write_text(yaml.safe_dump(conf, sort_keys=False), encoding="utf-8")
            return res

        monkeypatch.setattr(setup, "hermes_cli", lambda: "hermes-fake")
        monkeypatch.setattr(setup.subprocess, "run", dropping_hermes)
        assert run(brain, "--apply") == 1
        out = capsys.readouterr().out
        assert "config.yaml did not read back as planned" in out and "put back from" in out
        assert brain["cfg"].read_text(encoding="utf-8") == CONFIG


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize("quoted", [False, True], ids=["unquoted", "quoted"])
def test_statusline_widget_finds_brain_from_config_yaml_outside_repo(tmp_path, monkeypatch, quoted):
    """SIMP-D2-268: simplex.mjs findBrainDir() accepts Windows and Unix hook paths (and spaces
    when quoted) in $HERMES_HOME/config.yaml when launched outside the brain checkout."""
    outside = tmp_path / "outside"
    outside.mkdir()
    brain = tmp_path / ("my brain" if quoted else "brain")
    (brain / "database").mkdir(parents=True)
    (brain / "projects.yaml").write_text("projects:\n  demo:\n    path: ~/demo\n", encoding="utf-8")
    conn = sqlite3.connect(str(brain / "database" / "tickets.db"))
    conn.execute(
        "CREATE TABLE tickets (id TEXT, status TEXT, priority TEXT, ticket_type TEXT)"
    )
    conn.execute("INSERT INTO tickets VALUES ('SIMP-T-1', 'open', 'high', 'bug')")
    conn.commit()
    conn.close()

    hermes_home = tmp_path / "hermes" / "profiles" / "simplex"
    hermes_home.mkdir(parents=True)
    hook_cmd = str(brain / "src" / "utils" / "agent_skills" / "hermes_bridge" / "session_digest_adapter.py")
    py_exe = str(tmp_path / "venv" / "python")
    cmd_line = f'"{py_exe}" "{hook_cmd}"' if quoted else f"{py_exe} {hook_cmd}"
    (hermes_home / "config.yaml").write_text(
        f"hooks:\n  pre_llm_call:\n    - command: {cmd_line}\n", encoding="utf-8"
    )

    widget_uri = (REPO / "src" / "utils" / "agent_skills" / "hermes_bridge" / "tui_widgets" / "simplex.mjs").as_uri()
    env = os.environ.copy()
    env["HERMES_HOME"] = str(hermes_home)
    env.pop("HERMES_TUI_ACTIVE_SESSION_FILE", None)
    probe = f"import({json.dumps(widget_uri)}).then(m => console.log(JSON.stringify(m.collectBrain())))"
    done = subprocess.run(
        ["node", "-e", probe],
        cwd=str(outside),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert done.returncode == 0, done.stderr
    data = json.loads(done.stdout.strip().splitlines()[-1])
    assert data["known"] is True, data
    assert data["tickets"]["active"]["high"] == 1, data

