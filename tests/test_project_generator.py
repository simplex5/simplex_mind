"""The project generator and the generation record (SIMP-D2-179, project layer spec
3 and 7, plan step C8 first half): full manifest validation, the Claude Code
outputs (agents, skills, .mcp.json, settings.local.json), the record, the
switch that removes only what the generator added, the refusals that write
nothing, the undo on a failure, check() and the WARN lines. Hermetic: a temp
brain folder, a temp home, temp projects and a temp record."""
import json
import os
import textwrap
from pathlib import Path

import pytest
import yaml

import project_resolver as pr
from project_relay import generated, generator, manifest
from project_relay.core import ManifestError
from project_relay.generator import GeneratorError

BUILDER = textwrap.dedent("""\
    ---
    name: builder
    description: "Builds things: carefully"
    claude_code:
      model: opus
      effort: high
      tools: [Read, Edit, mcp__WebTool__create_script]
    codex:
      model: gpt-something
    ---

    You build what the brief says.
    """)
CHECKER = "---\r\nname: checker\r\ndescription: Checks the work.\r\n---\r\nCheck it.\r\n"
SKILL = textwrap.dedent("""\
    ---
    name: deploy
    description: Deploys the thing.
    allowed-tools: Bash
    ---
    Run scripts/run.py.
    """)
ALPHA = {
    "version": 1,
    "roles": ["roles/builder.md", "roles/checker.md"],
    "procedures": ["procs/deploy"],
    "mcp_servers": {
        "WebTool": {"url": "http://127.0.0.1:8080/mcp", "edits": ["write_file", "create_script"]},
        "LocalTool": {"command": ["node.exe", "server.js", "--flag"], "env": {"TOKEN": "abc"}},
    },
    "requires": {"skills": ["vendor-skill"], "programs": ["simplex-no-such-program-xyz"]},
    "claude_code": {"enabled_plugins": ["helper@market"]},
}
BETA = {
    "version": 1,
    "roles": ["roles/helper.md"],
    "mcp_servers": {"BetaSrv": {"url": "https://example.invalid/mcp", "edits": ["do_thing"]}},
}
HELPER = "---\nname: helper\ndescription: Helps.\n---\nHelp.\n"


@pytest.fixture
def gen(tmp_path, monkeypatch):
    """Three registered projects (alpha with the full manifest, beta with a small
    one, shared as a uses: owner), a temp brain folder and a temp home."""
    brain = tmp_path / "brain"
    home = tmp_path / "home"
    brain.mkdir()
    home.mkdir()
    monkeypatch.setattr(generator, "BRAIN_ROOT", brain)
    monkeypatch.setattr(generator, "HOME", home)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("HERMES_HOME", raising=False)
    monkeypatch.delenv("HERMES_DATA_DIR_SUFFIX", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    dirs = {name: tmp_path / f"proj_{name}" for name in ("alpha", "beta", "shared", "gamma")}
    for d in dirs.values():
        d.mkdir()
    yaml_path = tmp_path / "projects.yaml"
    yaml_path.write_text("machine: T9\nprojects:\n" + "".join(
        f"  {n}:\n    path: {d.as_posix()}\n    ticket_prefix: {n.upper()[:4]}\n" for n, d in dirs.items()),
        encoding="utf-8")
    monkeypatch.setattr(pr, "_PROJECTS_YAML", yaml_path)
    monkeypatch.setattr(pr, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(pr, "_projects_cache", None)
    monkeypatch.setattr(pr, "_machine_cache", ...)

    def write(name, rel, text):
        path = dirs[name] / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        return path

    def man(name, doc):
        write(name, "simplex.yaml", yaml.safe_dump(doc, sort_keys=False))

    write("alpha", "roles/builder.md", BUILDER)
    write("alpha", "roles/checker.md", CHECKER)
    write("alpha", "procs/deploy/SKILL.md", SKILL)
    write("alpha", "procs/deploy/scripts/run.py", b"print('run')\r\n")
    man("alpha", ALPHA)
    write("beta", "roles/helper.md", HELPER)
    man("beta", BETA)

    def project(name):
        return pr.load_projects()[name]

    def snapshot():
        """Every file under the brain folder and the record, by relative name."""
        files = {p.relative_to(brain).as_posix(): p.read_bytes() for p in brain.rglob("*") if p.is_file()}
        record = Path(generated.GENERATED_JSON)
        files["<record>"] = record.read_bytes() if record.exists() else None
        return files

    calls = []
    return {"brain": brain, "home": home, "dirs": dirs, "write": write, "man": man, "project": project,
            "projects": lambda: pr.get_all_projects(), "snapshot": snapshot, "calls": calls,
            "setting": lambda: calls.append("set"), "clear_setting": lambda: calls.append("clear")}


def _use(g, name):
    return generator.use(g["project"](name), g["setting"], g["projects"]())


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _front(path):
    text = path.read_text(encoding="utf-8")
    match = manifest.FRONT_RE.match(text)
    return yaml.safe_load(match.group(1)), text[match.end():]


# ── generation ────────────────────────────────────────────────────────────────

def test_full_manifest_generates_exactly_the_expected_outputs(gen):
    warnings = _use(gen, "alpha")
    brain = gen["brain"]
    files = sorted(p.relative_to(brain).as_posix() for p in brain.rglob("*") if p.is_file())
    assert files == [".claude/agents/alpha--builder.md", ".claude/agents/alpha--checker.md",
                     ".claude/settings.local.json", ".claude/skills/alpha--deploy/SKILL.md",
                     ".claude/skills/alpha--deploy/scripts/run.py", ".mcp.json"]
    meta, body = _front(brain / ".claude/agents/alpha--builder.md")
    assert meta == {"name": "alpha--builder", "description": "Builds things: carefully", "model": "opus",
                    "effort": "high", "tools": "Read, Edit, mcp__WebTool__create_script"}
    assert body == "\nYou build what the brief says.\n"
    checker = (brain / ".claude/agents/alpha--checker.md").read_bytes()
    assert checker.endswith(b"---\nCheck it.\r\n")            # the body unchanged, CRLF and all
    assert _front(brain / ".claude/agents/alpha--checker.md")[0] == {
        "name": "alpha--checker", "description": "Checks the work."}
    skill = (brain / ".claude/skills/alpha--deploy/SKILL.md").read_text(encoding="utf-8")
    assert skill == SKILL.replace("name: deploy", "name: alpha--deploy")
    assert (brain / ".claude/skills/alpha--deploy/scripts/run.py").read_bytes() == b"print('run')\r\n"
    assert _json(brain / ".mcp.json") == {"mcpServers": {
        "WebTool": {"type": "http", "url": "http://127.0.0.1:8080/mcp"},
        "LocalTool": {"command": "node.exe", "args": ["server.js", "--flag"], "env": {"TOKEN": "abc"}}}}
    assert _json(brain / ".claude/settings.local.json") == {
        "enabledMcpjsonServers": ["WebTool", "LocalTool"], "enabledPlugins": {"helper@market": True}}
    assert generated.edit_tools("alpha") == {"mcp__WebTool__create_script", "mcp__WebTool__write_file"}
    record = generator.read_record()
    assert _json(Path(generated.GENERATED_JSON))["version"] == 2 and generator.generated_projects() == ["alpha"]
    active = record["generated"]["alpha"]
    assert active["project"] == "alpha"
    assert active["manifest"] == str(gen["dirs"]["alpha"] / "simplex.yaml")
    assert sorted(active["files"]) == [".claude/agents/alpha--builder.md", ".claude/agents/alpha--checker.md"]
    assert list(active["dirs"]) == [".claude/skills/alpha--deploy"]
    assert sorted(active["mcp_json"]["servers"]) == ["LocalTool", "WebTool"]
    assert active["settings_local"] == {"enabledMcpjsonServers": ["WebTool", "LocalTool"],
                                        "enabledPlugins": ["helper@market"]}
    assert record["shared"] == {"mcp_json": {"created": True}, "settings_local": {"created": True}}
    assert "WARN required skill vendor-skill not found" in warnings
    assert "WARN required program simplex-no-such-program-xyz not found" in warnings
    assert gen["calls"] == ["set"]
    assert not (brain / "database" / "generated-backup").exists()
    assert generator.check("alpha") == []


def test_set_setting_runs_after_the_record_is_written(gen):
    seen = []
    generator.use(gen["project"]("alpha"),
                  lambda: seen.append(generator.generated_projects()), gen["projects"]())
    assert seen == [["alpha"]]


def test_a_project_whose_manifest_is_gone_loses_its_outputs_on_its_next_use(gen):
    _use(gen, "alpha")
    before = _files(gen["brain"])
    assert _use(gen, "gamma") == []                 # no manifest: nothing generated, alpha's files stay
    assert _files(gen["brain"]) == before
    assert generator.generated_projects() == ["alpha"]
    (gen["dirs"]["alpha"] / "simplex.yaml").unlink()
    assert _use(gen, "alpha") == []
    brain = gen["brain"]
    assert [p for p in brain.rglob("*") if p.is_file()] == []     # created files with nothing left go too
    record = generator.read_record()
    none = {"edit_tools": [], "read_only_actions": {}}
    assert record["projects"]["gamma"] == none and record["projects"]["alpha"] == none
    assert record["generated"] == {}
    assert generator.check(None) == []


def test_user_keys_survive_use_switch_and_clear(gen):
    brain = gen["brain"]
    settings = {"permissions": {"allow": ["Bash(ls:*)"]}, "enabledMcpjsonServers": ["Mine"],
                "enabledPlugins": {"mine@theirs": True}, "theme": "dark"}
    mcp = {"mcpServers": {"Mine": {"type": "http", "url": "http://localhost:1/mcp"}}}
    (brain / ".claude").mkdir()
    (brain / ".claude/settings.local.json").write_text(json.dumps(settings), encoding="utf-8")
    (brain / ".mcp.json").write_text(json.dumps(mcp), encoding="utf-8")
    _use(gen, "alpha")
    after = _json(brain / ".claude/settings.local.json")
    assert after["enabledMcpjsonServers"] == ["Mine", "WebTool", "LocalTool"]
    assert after["enabledPlugins"] == {"mine@theirs": True, "helper@market": True}
    assert after["permissions"] == settings["permissions"]
    assert _json(brain / ".mcp.json")["mcpServers"]["Mine"] == mcp["mcpServers"]["Mine"]
    assert generator.read_record()["shared"]["settings_local"]["created"] is False
    _use(gen, "beta")
    assert _json(brain / ".claude/settings.local.json")["enabledMcpjsonServers"] == [
        "Mine", "WebTool", "LocalTool", "BetaSrv"]
    assert generator.clean(all=True) == (["alpha", "beta"], [])
    assert _json(brain / ".claude/settings.local.json") == settings
    assert _json(brain / ".mcp.json") == mcp
    assert generator.read_record()["generated"] == {}
    assert gen["calls"] == ["set", "set"]


def test_a_users_own_entry_of_a_generated_name_is_left_and_not_recorded(gen):
    brain = gen["brain"]
    (brain / ".claude").mkdir()
    (brain / ".claude/settings.local.json").write_text(json.dumps(
        {"enabledMcpjsonServers": ["WebTool"], "enabledPlugins": {"helper@market": False}}), encoding="utf-8")
    warnings = _use(gen, "alpha")
    assert "WARN plugin helper@market is disabled in .claude/settings.local.json; left as it is" in warnings
    local = generator.read_record()["generated"]["alpha"]["settings_local"]
    assert local["enabledMcpjsonServers"] == ["LocalTool"] and local["enabledPlugins"] == []
    generator.clean("alpha")
    assert _json(brain / ".claude/settings.local.json") == {
        "enabledMcpjsonServers": ["WebTool"], "enabledPlugins": {"helper@market": False}}


def _files(brain):
    return sorted(p.relative_to(brain).as_posix() for p in brain.rglob("*") if p.is_file())


ALPHA_FILES = [".claude/agents/alpha--builder.md", ".claude/agents/alpha--checker.md",
               ".claude/skills/alpha--deploy/SKILL.md", ".claude/skills/alpha--deploy/scripts/run.py"]


def test_two_projects_sit_side_by_side_and_clean_removes_exactly_one(gen):
    """C12a item 1: using beta leaves alpha's outputs; both are in the record."""
    brain = gen["brain"]
    (brain / ".claude/agents").mkdir(parents=True)
    (brain / ".claude/agents/implementer.md").write_text("---\nname: implementer\n---\n", encoding="utf-8")
    _use(gen, "alpha")
    _use(gen, "beta")
    assert _files(brain) == sorted(ALPHA_FILES + [".claude/agents/beta--helper.md", ".claude/agents/implementer.md",
                                                  ".claude/settings.local.json", ".mcp.json"])
    assert sorted(_json(brain / ".mcp.json")["mcpServers"]) == ["BetaSrv", "LocalTool", "WebTool"]
    assert _json(brain / ".claude/settings.local.json")["enabledMcpjsonServers"] == [
        "WebTool", "LocalTool", "BetaSrv"]
    assert generator.generated_projects() == ["alpha", "beta"]
    assert generator.check("alpha") == [] and generator.check("beta") == []
    alpha_tools = {"mcp__WebTool__create_script", "mcp__WebTool__write_file"}
    assert generated.watched_edit_tools() == alpha_tools | {"mcp__BetaSrv__do_thing"}
    assert generator.clean("alpha") == (["alpha"], [])
    assert generated.watched_edit_tools() == {"mcp__BetaSrv__do_thing"}            # alpha no longer generated
    assert generated.watched_edit_tools("alpha") == alpha_tools | {"mcp__BetaSrv__do_thing"}   # its own list
    assert _files(brain) == [".claude/agents/beta--helper.md", ".claude/agents/implementer.md",
                             ".claude/settings.local.json", ".mcp.json"]
    assert _json(brain / ".mcp.json") == {"mcpServers": {"BetaSrv": {"type": "http",
                                                                       "url": "https://example.invalid/mcp"}}}
    assert generated.edit_tools("alpha") == {"mcp__WebTool__create_script", "mcp__WebTool__write_file"}
    assert generated.edit_tools("beta") == {"mcp__BetaSrv__do_thing"}
    record = generator.read_record()
    assert list(record["generated"]) == ["beta"]
    assert record["shared"]["mcp_json"]["created"] is True      # still the generator's file
    assert generator.clean("beta") == (["beta"], [])
    assert _files(brain) == [".claude/agents/implementer.md"]
    assert generated.edit_tools("alpha") and generated.edit_tools("beta")      # kept across clean
    assert generated.watched_edit_tools() == frozenset()


def test_read_only_actions_reach_the_record_and_the_watched_union(gen):
    """Plan step C13b: a server's read_only: is checked, stored on the server and
    written beside edit_tools as read_only_actions (full tool names, sorted,
    duplicates once); doctor's check still finds every file and key matching."""
    gen["man"]("beta", {**BETA, "mcp_servers": {"BetaSrv": {
        "url": "https://example.invalid/mcp", "edits": ["do_thing", "other"],
        "read_only": {"do_thing": ["list", "get", "list"]}}}})
    spec = manifest.load(gen["project"]("beta"), gen["projects"]())
    assert spec.mcp_servers[0].read_only == {"do_thing": ["list", "get", "list"]}
    _use(gen, "beta")
    entry = _json(Path(generated.GENERATED_JSON))["projects"]["beta"]
    assert entry == {"edit_tools": ["mcp__BetaSrv__do_thing", "mcp__BetaSrv__other"],
                     "read_only_actions": {"mcp__BetaSrv__do_thing": ["get", "list"]}}
    assert generated.read_only_actions("beta") == {"mcp__BetaSrv__do_thing": {"get", "list"}}
    assert generated.watched_read_only_actions() == {"mcp__BetaSrv__do_thing": {"get", "list"}}
    _use(gen, "alpha")                                     # no read_only: an empty map
    assert _json(Path(generated.GENERATED_JSON))["projects"]["alpha"]["read_only_actions"] == {}
    assert generated.watched_read_only_actions() == {"mcp__BetaSrv__do_thing": {"get", "list"}}
    assert generator.check("alpha") == [] and generator.check("beta") == []
    assert generator.clean("beta") == (["beta"], [])
    assert generated.watched_read_only_actions() == {}                     # beta no longer generated
    assert generated.watched_read_only_actions("beta") == {"mcp__BetaSrv__do_thing": {"get", "list"}}


def test_use_again_after_a_manifest_edit_regenerates(gen):
    _use(gen, "alpha")
    gen["write"]("alpha", "roles/builder.md", BUILDER.replace("Builds things: carefully", "Builds faster"))
    assert generator.check("alpha") == [
        "manifest or its files changed since simplex project use alpha; run it again"]
    _use(gen, "alpha")
    meta, _ = _front(gen["brain"] / ".claude/agents/alpha--builder.md")
    assert meta["description"] == "Builds faster"
    assert generator.check("alpha") == []


def test_uses_takes_every_kind_of_that_name_under_the_users_prefix(gen):
    gen["write"]("shared", "roles/x.md", "---\nname: x\ndescription: Shared role.\n---\nShared.\n")
    gen["write"]("shared", "procs/x/SKILL.md", "---\nname: x\ndescription: Shared skill.\n---\n")
    gen["man"]("shared", {"version": 1, "roles": ["roles/x.md"], "procedures": ["procs/x"],
                          "uses": ["gamma/y"]})          # an owner's own uses: is not followed
    gen["man"]("gamma", {"version": 1, "uses": ["shared/x"]})
    spec = manifest.load(gen["project"]("gamma"), gen["projects"]())
    assert [(r.name, r.owner) for r in spec.roles] == [("x", "shared")]
    assert [(p.name, p.owner) for p in spec.procedures] == [("x", "shared")]
    assert "shared:simplex.yaml" in spec.sources and "shared:roles/x.md" in spec.sources
    _use(gen, "gamma")
    assert _front(gen["brain"] / ".claude/agents/gamma--x.md")[0]["name"] == "gamma--x"
    assert (gen["brain"] / ".claude/skills/gamma--x/SKILL.md").read_text(encoding="utf-8").startswith(
        "---\nname: gamma--x\n")


# ── refusals: nothing written ─────────────────────────────────────────────────

def _symlink_or_skip(target, link):
    """A directory symlink; on Windows without the symlink privilege a junction,
    which os.path.islink does not see before Python 3.12."""
    try:
        os.symlink(target, link, target_is_directory=Path(target).is_dir())
        return
    except (OSError, NotImplementedError):
        pass
    try:
        import _winapi
        _winapi.CreateJunction(target, link)
    except (ImportError, AttributeError, OSError):
        pytest.skip("this system can make neither a symlink nor a junction here")


def _break(case, g):
    alpha = dict(ALPHA)
    if case == "unknown-key":
        alpha["colour"] = "blue"
        g["man"]("alpha", alpha)
        return "unknown key colour"
    if case == "role-scalar":
        g["write"]("alpha", "roles/checker.md", "---\nname: checker\ndescription: C.\nmodel: opus\n---\n")
        return "roles[1]: model belongs under claude_code:"
    if case == "symlink":
        _symlink_or_skip(str(g["dirs"]["alpha"] / "roles"), str(g["dirs"]["alpha"] / "procs/deploy/link"))
        return "procedures[0]: procs/deploy holds a symlink: link"
    if case == "outside":
        alpha["roles"] = ["roles/builder.md", "../proj_beta/roles/helper.md"]
        g["man"]("alpha", alpha)
        return "roles[1]: ../proj_beta/roles/helper.md is outside the project folder"
    if case == "owner-unregistered":
        alpha["uses"] = ["nobody/x"]
        g["man"]("alpha", alpha)
        return "uses[0]: owner nobody is not a registered project"
    if case == "item-missing":
        alpha["uses"] = ["beta/nothing"]
        g["man"]("alpha", alpha)
        return "uses[0]: beta/nothing not found in beta's manifest"
    if case == "uses-collision":
        alpha["uses"] = ["beta/BetaSrv"]
        alpha["mcp_servers"] = {**ALPHA["mcp_servers"], "BetaSrv": {"url": "http://x.invalid/"}}
        g["man"]("alpha", alpha)
        return "uses[0]: beta/BetaSrv: the project already has a mcp server BetaSrv"
    if case == "skill-quoted-name":         # YAML reads the key as name; the name: rewrite would miss it
        g["write"]("alpha", "procs/deploy/SKILL.md", SKILL.replace("name: deploy", '"name": deploy'))
        return "its front matter needs exactly one line starting name: (found 0)"
    if case == "unrecorded-agent":
        (g["brain"] / ".claude/agents/alpha--builder.md").write_text("mine", encoding="utf-8")
        return ".claude/agents/alpha--builder.md already exists and simplex did not write it"
    if case == "unrecorded-skill":
        (g["brain"] / ".claude/skills/alpha--deploy").mkdir(parents=True)
        return ".claude/skills/alpha--deploy already exists and simplex did not write it"
    if case == "unrecorded-server":
        data = _json(g["brain"] / ".mcp.json")
        data["mcpServers"]["WebTool"] = {"type": "http", "url": "http://mine/"}
        (g["brain"] / ".mcp.json").write_text(json.dumps(data), encoding="utf-8")
        return ".mcp.json already has a server WebTool that simplex did not write"
    if case == "damaged-json":
        Path(generated.GENERATED_JSON).write_text("{not json", encoding="utf-8")
        return "database/generated.json is damaged (not valid JSON)"
    if case == "damaged-version":
        Path(generated.GENERATED_JSON).write_text('{"version": 3, "projects": {}}', encoding="utf-8")
        return "database/generated.json is damaged (version 3)"
    if case == "record-outside-patterns":
        record = json.loads(Path(generated.GENERATED_JSON).read_text(encoding="utf-8"))
        record["generated"]["beta"]["files"][".claude/settings.json"] = "0" * 64
        Path(generated.GENERATED_JSON).write_text(json.dumps(record), encoding="utf-8")
        return "generated.beta.files names '.claude/settings.json', not a generated path"
    raise AssertionError(case)


@pytest.mark.parametrize("case", ["unknown-key", "role-scalar", "symlink", "outside", "owner-unregistered",
                                  "item-missing", "uses-collision", "skill-quoted-name",
                                  "unrecorded-agent", "unrecorded-skill",
                                  "unrecorded-server", "damaged-json", "damaged-version",
                                  "record-outside-patterns"])
def test_a_refusal_leaves_every_file_byte_identical(gen, case):
    _use(gen, "beta")                       # a previous project is active
    message = _break(case, gen)
    before = gen["snapshot"]()
    with pytest.raises((GeneratorError, ManifestError)) as e:
        _use(gen, "alpha")
    assert message in str(e.value)
    assert gen["snapshot"]() == before
    assert gen["calls"] == ["set"]          # the setting was not touched again


@pytest.mark.parametrize("case", ["damaged-json", "record-outside-patterns"])
@pytest.mark.parametrize("everything", [False, True])
def test_clean_refuses_a_damaged_record(gen, case, everything):
    _use(gen, "beta")
    message = _break(case, gen)
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        generator.clean(None if everything else "beta", all=everything)
    assert message in str(e.value)
    assert gen["snapshot"]() == before and gen["calls"] == ["set"]


def test_clean_with_nothing_generated_writes_nothing(gen):
    assert generator.clean(all=True) == ([], [])
    assert generator.clean("alpha") == ([], [])
    assert not Path(generated.GENERATED_JSON).exists() and not generator.lock_path().exists()
    _use(gen, "beta")
    before = gen["snapshot"]()
    assert generator.clean("alpha") == ([], []) and generator.clean("nope") == ([], [])
    assert gen["snapshot"]() == before


def test_a_file_that_is_not_a_json_object_refuses(gen):
    (gen["brain"] / ".claude").mkdir()
    (gen["brain"] / ".claude/settings.local.json").write_text("[1, 2]", encoding="utf-8")
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError, match="settings.local.json is not a JSON object"):
        _use(gen, "alpha")
    assert gen["snapshot"]() == before


# ── manifest validation details ───────────────────────────────────────────────

@pytest.mark.parametrize("change, message", [
    ({"mcp_servers": {"S": {"url": "ftp://x"}}}, "mcp_servers.S: url must be an http:// or https:// address"),
    ({"mcp_servers": {"S": {"url": "http://x", "command": ["a"]}}}, "mcp_servers.S: give exactly one of"),
    ({"mcp_servers": {"S": {"url": "http://x", "env": {"A": "b"}}}}, "mcp_servers.S: env: is for command:"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["mcp__S__x"]}}}, "mcp_servers.S: edits must list"),
    ({"mcp_servers": {"S": {"url": "http://x", "colour": 1}}}, "mcp_servers.S: unknown key colour"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": {"b": ["read"]}}}},
     "mcp_servers.S: read_only.b is not in edits:"),
    ({"mcp_servers": {"S": {"url": "http://x", "read_only": {"a": ["read"]}}}},
     "mcp_servers.S: read_only.a is not in edits:"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": {"a": "read"}}}},
     "mcp_servers.S: read_only.a must be a non-empty list of action names"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": {"a": []}}}},
     "mcp_servers.S: read_only.a must be a non-empty list of action names"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": {"a": ["read", ""]}}}},
     "mcp_servers.S: read_only.a must be a non-empty list of action names"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": ["a"]}}},
     "mcp_servers.S: read_only must map tool names to lists of actions"),
    ({"mcp_servers": {"S": {"url": "http://x", "edits": ["a"], "read_only": {"mcp__S__a": ["read"]}}}},
     "mcp_servers.S: read_only must name tools (no mcp__ prefix)"),
    ({"mcp_servers": {"S": {"command": []}}}, "mcp_servers.S: command must be a non-empty list"),
    ({"claude_code": {"enabled_plugins": ["a@b@c"]}}, "claude_code.enabled_plugins[0]: must be plugin@marketplace"),
    ({"claude_code": {"other": 1}}, "claude_code: unknown key other"),
    ({"requires": {"tools": ["x"]}}, "requires: unknown key tools"),
    ({"systems": "../elsewhere.md"}, "systems: ../elsewhere.md is outside the project folder"),
    ({"version": 2}, "unknown version 2"),
])
def test_manifest_refusals_name_the_key(gen, change, message):
    gen["man"]("beta", {**BETA, **change})
    with pytest.raises(ManifestError) as e:
        manifest.load(gen["project"]("beta"), gen["projects"]())
    assert message in str(e.value)


def test_role_front_matter_rules(gen):
    gen["write"]("beta", "roles/helper.md", "---\nname: helper\ndescription: H.\ncodex: {model: x}\n"
                                            "claude_code: {model: opus}\n---\nBody\n")
    spec = manifest.load(gen["project"]("beta"), gen["projects"]())
    assert spec.roles[0].claude_code == {"model": "opus"} and spec.roles[0].body == "Body\n"
    for text, message in (("---\nname: Bad Name\ndescription: H.\n---\n", "roles[0]: name must be a slug"),
                          ("---\nname: helper\n---\n", "roles[0]: description is required"),
                          ("no front matter\n", "roles[0]: no front matter"),
                          ("---\nname: helper\ndescription: H.\ntools: [Read]\n---\n",
                           "roles[0]: tools belongs under claude_code:")):
        gen["write"]("beta", "roles/helper.md", text)
        with pytest.raises(ManifestError, match=message.replace("[", r"\[").replace("]", r"\]")):
            manifest.load(gen["project"]("beta"), gen["projects"]())
    gen["write"]("beta", "roles/helper.md", HELPER)
    gen["man"]("beta", {**BETA, "roles": ["roles/helper.md", "roles/helper.md"]})
    with pytest.raises(ManifestError, match="duplicate role name helper"):
        manifest.load(gen["project"]("beta"), gen["projects"]())


def test_only_symlink_and_junction_reparse_points_count_as_links(tmp_path, monkeypatch):
    """Other Windows reparse points (an app execution alias, a OneDrive placeholder)
    carry the same reparse attribute but are ordinary files."""
    import stat
    from types import SimpleNamespace
    path = tmp_path / "f"
    path.write_text("x", encoding="utf-8")
    for tag, expected in ((0x8000001B, False),                      # app execution alias
                          (0x9000001A, False),                      # OneDrive (cloud) placeholder
                          (getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003), True),
                          (getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C), True)):
        fake = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400, st_reparse_tag=tag)
        with monkeypatch.context() as m:
            m.setattr(manifest.os, "lstat", lambda p, fake=fake: fake)
            assert manifest._is_link(str(path)) is expected, hex(tag)


def test_systems_path(gen):
    gamma = gen["dirs"]["gamma"]
    assert manifest.systems_path(gen["project"]("gamma")) == gamma / "simplex-systems.md"
    gen["write"]("gamma", "meta/simplex.yaml", "version: 1\nsystems: ../docs/systems.md\n")
    project = {**gen["project"]("gamma"), "manifest": "meta/simplex.yaml"}
    assert manifest.systems_path(project) == gamma / "docs" / "systems.md"
    spec = manifest.load(project, gen["projects"]())
    assert spec.systems == gamma / "docs" / "systems.md"
    gen["write"]("gamma", "meta/simplex.yaml", "version: 1\n")
    assert manifest.systems_path(project) == gamma / "meta" / "simplex-systems.md"
    gen["write"]("gamma", "meta/simplex.yaml", "version: 1\nsystems: ../../outside.md\n")
    with pytest.raises(ManifestError, match="systems: ../../outside.md is outside the project folder"):
        manifest.systems_path(project)


# ── undo ──────────────────────────────────────────────────────────────────────

def _user_files(g):
    brain = g["brain"]
    (brain / ".claude").mkdir(exist_ok=True)
    (brain / ".claude/settings.local.json").write_text(json.dumps(
        {"permissions": {"allow": ["Bash(ls:*)"]}, "enabledMcpjsonServers": ["Mine"]}), encoding="utf-8")


def test_a_failure_during_apply_puts_the_previous_project_back(gen, monkeypatch):
    _user_files(gen)
    _use(gen, "beta")
    before = gen["snapshot"]()
    real = generator._atomic_write
    count = []

    def failing(path, data):
        count.append(path)
        if len(count) == 2:                 # after the first agent file was written
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(generator, "_atomic_write", failing)
    with pytest.raises(OSError, match="disk full"):
        _use(gen, "alpha")
    monkeypatch.setattr(generator, "_atomic_write", real)
    assert gen["snapshot"]() == before
    assert not list(gen["brain"].rglob("alpha--*"))
    assert not (gen["brain"] / "database" / "generated-backup").exists()
    assert gen["calls"] == ["set"]
    assert generator.check("beta") == []


def test_a_failing_set_setting_puts_the_previous_project_back(gen):
    _user_files(gen)
    _use(gen, "beta")
    before = gen["snapshot"]()

    def boom():
        raise RuntimeError("config.json is locked")

    with pytest.raises(RuntimeError, match="locked"):
        generator.use(gen["project"]("alpha"), boom, gen["projects"]())
    assert gen["snapshot"]() == before
    assert not list(gen["brain"].rglob("alpha--*"))


def test_a_failure_during_clean_puts_everything_back(gen, monkeypatch):
    _user_files(gen)
    _use(gen, "alpha")
    _use(gen, "beta")
    before = gen["snapshot"]()
    real = generator._atomic_write

    def failing(path, data):
        if Path(path) == Path(generated.GENERATED_JSON):
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(generator, "_atomic_write", failing)
    with pytest.raises(OSError, match="disk full"):
        generator.clean("alpha")
    monkeypatch.setattr(generator, "_atomic_write", real)
    assert gen["snapshot"]() == before
    assert generator.check(None) == [] and not generator.lock_path().exists()


@pytest.mark.parametrize("failure", ["write", "setting"])
def test_a_rollback_moves_the_previous_skill_folder_back(gen, monkeypatch, failure):
    """A refresh of alpha rolled back: its previous skill folder goes into the
    backup and must come back out of it; beta's outputs are never moved."""
    _user_files(gen)
    _use(gen, "beta")
    _use(gen, "alpha")
    before = gen["snapshot"]()
    setting = gen["setting"]
    with monkeypatch.context() as m:
        if failure == "write":
            real, calls = generator._atomic_write, []

            def failing(path, data):
                calls.append(path)
                if len(calls) == 1:                  # alpha's first new output; the undo's writes go through
                    raise OSError("disk full")
                real(path, data)
            m.setattr(generator, "_atomic_write", failing)
        else:
            def setting():
                raise RuntimeError("config.json is locked")
        with pytest.raises((OSError, RuntimeError)):
            generator.use(gen["project"]("alpha"), setting, gen["projects"]())
    assert gen["snapshot"]() == before
    assert (gen["brain"] / ".claude/skills/alpha--deploy/scripts/run.py").is_file()
    assert not (gen["brain"] / "database" / "generated-backup").exists()
    assert generator.check(None) == []


def test_a_failed_undo_keeps_the_backup_and_says_where(gen, monkeypatch):
    _user_files(gen)
    _use(gen, "alpha")
    old_settings = (gen["brain"] / ".claude/settings.local.json").read_bytes()
    backup_root = gen["brain"] / "database" / "generated-backup"
    real_replace, real_restore = generator._replace, generator._restore_bytes

    def replace(src, dst):
        if Path(src).is_relative_to(backup_root):           # moving a previous output back
            raise PermissionError("held by another process")
        real_replace(src, dst)

    def restore(path, data):
        if path.name == "settings.local.json":
            raise PermissionError("held by Claude Code")
        real_restore(path, data)

    def boom():
        raise RuntimeError("config.json is locked")

    monkeypatch.setattr(generator, "_replace", replace)
    monkeypatch.setattr(generator, "_restore_bytes", restore)
    with pytest.raises(GeneratorError) as e:
        generator.use(gen["project"]("alpha"), boom, gen["projects"]())      # a refresh moves alpha's aside
    message = str(e.value)
    assert isinstance(e.value.__cause__, RuntimeError)
    assert message.startswith("RuntimeError: config.json is locked; putting the previous state back also failed")
    assert "could not move back .claude/agents/alpha--builder.md" in message
    assert "could not move back .claude/skills/alpha--deploy" in message
    assert "could not restore .claude/settings.local.json" in message
    backups = list(backup_root.iterdir())
    assert len(backups) == 1 and f"kept in {backups[0]}" in message
    assert (backups[0] / ".claude/skills/alpha--deploy/SKILL.md").is_file()          # nothing was deleted
    assert (backups[0] / ".claude/agents/alpha--builder.md").is_file()
    assert (backups[0] / ".claude/settings.local.json").read_bytes() == old_settings
    assert f"its old content is {backups[0] / '.claude/settings.local.json'}" in message
    assert not (gen["brain"] / ".claude/agents/alpha--builder.md").exists()   # the steps that could run did
    assert generator.generated_projects() == ["alpha"]


def test_a_failed_undo_on_first_use_names_no_backup_and_says_what_was_lost(gen, monkeypatch):
    """F6: on a first use nothing is moved aside, so no backup folder exists to be
    named; a JSON file's old bytes that cannot be saved there are said to be lost."""
    _user_files(gen)
    (gen["brain"] / "database").mkdir()
    (gen["brain"] / "database" / "generated-backup").write_text("in the way", encoding="utf-8")   # cannot be a folder
    real_restore = generator._restore_bytes

    def restore(path, data):
        if path.name == "settings.local.json":
            raise PermissionError("held by Claude Code")
        real_restore(path, data)

    def boom():
        raise RuntimeError("config.json is locked")

    monkeypatch.setattr(generator, "_restore_bytes", restore)
    with pytest.raises(GeneratorError) as e:
        generator.use(gen["project"]("alpha"), boom, gen["projects"]())
    message = str(e.value)
    assert ("could not restore .claude/settings.local.json (PermissionError: held by Claude Code), "
            "its old content could not be saved. Put them right by hand, then run simplex doctor") in message
    assert "kept in" not in message and "generated-backup" not in message


def test_temp_files_carry_the_generated_names(gen, monkeypatch):
    """F14: a write killed between mkstemp and the rename leaves a temp file; its
    name must still match .gitignore's generated patterns and git_commit's filter."""
    import subprocess
    import git_commit
    made = []
    real_mkstemp, real_mkdtemp = generator.tempfile.mkstemp, generator.tempfile.mkdtemp

    def mkstemp(*a, **kw):
        fd, name = real_mkstemp(*a, **kw)
        made.append(Path(name))
        return fd, name

    def mkdtemp(*a, **kw):
        name = real_mkdtemp(*a, **kw)
        made.append(Path(name))
        return name

    monkeypatch.setattr(generator.tempfile, "mkstemp", mkstemp)
    monkeypatch.setattr(generator.tempfile, "mkdtemp", mkdtemp)
    _use(gen, "alpha")
    temps = [p.relative_to(gen["brain"]).as_posix() for p in made
             if p.parent.name in ("agents", "skills")]
    assert any(t.startswith(".claude/agents/.alpha--builder.") and t.endswith(".tmp.md") for t in temps)
    assert any(t.startswith(".claude/skills/.alpha--deploy.") for t in temps)
    repo = Path(__file__).resolve().parents[1]
    for rel in temps:
        assert git_commit._is_generated(rel), rel
        ignored = subprocess.run(["git", "-C", str(repo), "check-ignore", "--no-index", "-q",
                                  rel + ("/x" if "/skills/" in rel else "")], capture_output=True)
        assert ignored.returncode == 0, rel


def test_a_broken_json_file_the_record_has_nothing_in_never_blocks(gen):
    """F15: clean, and a use of a project with nothing for those files, do not
    read a user's .mcp.json or settings.local.json the record holds nothing in."""
    gen["write"]("gamma", "simplex.yaml", "version: 1\n")
    generator.use(gen["project"]("gamma"), gen["setting"], gen["projects"]())     # a record, no JSON entries
    (gen["brain"] / ".claude").mkdir(exist_ok=True)
    (gen["brain"] / ".mcp.json").write_text("{broken", encoding="utf-8")
    (gen["brain"] / ".claude/settings.local.json").write_text("[1]", encoding="utf-8")
    assert generator.use(gen["project"]("gamma"), gen["setting"], gen["projects"]()) == []
    assert generator.clean("gamma") == (["gamma"], [])
    assert gen["calls"] == ["set", "set"]
    assert (gen["brain"] / ".mcp.json").read_text(encoding="utf-8") == "{broken"
    assert (gen["brain"] / ".claude/settings.local.json").read_text(encoding="utf-8") == "[1]"
    assert generator.read_record()["generated"] == {}
    with pytest.raises(GeneratorError, match=r"\.mcp\.json is not a JSON object"):
        _use(gen, "alpha")                  # a project with servers still reads (and refuses) it


# ── check() and the WARN lines ────────────────────────────────────────────────

def test_check_reports_each_difference(gen):
    _use(gen, "alpha")
    brain = gen["brain"]
    assert generator.check("alpha") == []
    (brain / ".claude/agents/alpha--checker.md").unlink()
    (brain / ".claude/agents/alpha--builder.md").write_text("edited", encoding="utf-8")
    (brain / ".claude/skills/alpha--deploy/scripts/run.py").write_text("edited", encoding="utf-8")
    settings = _json(brain / ".claude/settings.local.json")
    settings["enabledMcpjsonServers"] = ["WebTool"]
    del settings["enabledPlugins"]
    (brain / ".claude/settings.local.json").write_text(json.dumps(settings), encoding="utf-8")
    gen["write"]("alpha", "procs/deploy/scripts/run.py", b"changed")
    lines = generator.check("alpha")
    rerun = "run simplex project use alpha again"
    assert lines == [
        "manifest or its files changed since simplex project use alpha; run it again",
        f".claude/agents/alpha--builder.md was changed since it was generated; {rerun}",
        f".claude/agents/alpha--checker.md is missing; {rerun}",
        f".claude/skills/alpha--deploy was changed since it was generated; {rerun}",
        ".claude/settings.local.json has no enabledMcpjsonServers entry LocalTool; "
        f"Claude Code may have rewritten the file; {rerun}",
        ".claude/settings.local.json has no enabledPlugins entry helper@market; "
        f"Claude Code may have rewritten the file; {rerun}",
    ]
    assert generator.check("beta")[0] == "the generation record names alpha, not beta; run simplex project use beta"


def test_check_never_raises(gen):
    assert generator.check("alpha") == ["the generation record names no project, not alpha; "
                                        "run simplex project use alpha"]
    Path(generated.GENERATED_JSON).write_text("[]", encoding="utf-8")
    assert generator.check("alpha")[0].startswith("database/generated.json is damaged (not a JSON object)")


def test_warn_lines_for_a_local_scope_server_and_a_missing_skill(gen):
    (gen["home"] / ".claude/skills/vendor-skill").mkdir(parents=True)
    (gen["home"] / ".claude/skills/vendor-skill/SKILL.md").write_text("x\n", encoding="utf-8")
    brain_key = str(gen["brain"]).replace("\\", "/")
    if os.name == "nt":
        brain_key = brain_key.upper()           # Windows compares case-insensitively
    (gen["home"] / ".claude.json").write_text(json.dumps(
        {"projects": {brain_key: {"mcpServers": {"WebTool": {"type": "http", "url": "http://x/"}}}}}),
        encoding="utf-8")
    before = (gen["home"] / ".claude.json").read_bytes()
    warnings = _use(gen, "alpha")
    assert warnings == [
        "WARN MCP server WebTool is also registered in Claude Code's local scope for this folder; "
        "remove it there: claude mcp remove --scope local WebTool",
        "WARN required program simplex-no-such-program-xyz not found",
    ]
    assert (gen["home"] / ".claude.json").read_bytes() == before        # never edited


def test_a_required_skill_folder_without_skill_md_is_missing(gen):
    """SIMP-D2-184: a skill is a folder holding SKILL.md; an empty folder is not one."""
    (gen["home"] / ".claude/skills/vendor-skill").mkdir(parents=True)
    assert "WARN required skill vendor-skill not found" in _use(gen, "alpha")


@pytest.mark.parametrize("location", ["hermes-top", "hermes-category", "antigravity"])
def test_required_skill_installed_in_hermes_or_antigravity_clears_warning(gen, location):
    """SIMP-D1-330: simplex project use accepts required skills installed only under
    Hermes (top-level or one category folder deep) or Antigravity CLI."""
    import sys
    if location == "hermes-top":
        target = generator.hermes_skills_dir() / "vendor-skill"
        if sys.platform != "win32":
            assert generator.hermes_skills_dir() == gen["home"] / ".hermes" / "skills"
    elif location == "hermes-category":
        target = generator.hermes_skills_dir() / "productivity" / "vendor-skill"
    else:
        target = gen["home"] / ".gemini" / "antigravity-cli" / "skills" / "vendor-skill"
    target.mkdir(parents=True)
    # Empty folder without SKILL.md still warns
    assert "WARN required skill vendor-skill not found" in _use(gen, "alpha")
    (target / "SKILL.md").write_text("x\n", encoding="utf-8")
    assert "WARN required skill vendor-skill not found" not in _use(gen, "alpha")


def test_required_skill_respects_custom_hermes_home_and_monkeypatched_home(gen, tmp_path, monkeypatch):
    """SIMP-D1-330: respects HERMES_HOME override and generator.HOME monkeypatching."""
    custom = tmp_path / "custom-hermes"
    (custom / "skills" / "productivity" / "vendor-skill").mkdir(parents=True)
    (custom / "skills" / "productivity" / "vendor-skill" / "SKILL.md").write_text("x\n", encoding="utf-8")
    monkeypatch.setenv("HERMES_HOME", str(custom))
    assert "WARN required skill vendor-skill not found" not in _use(gen, "alpha")

    monkeypatch.delenv("HERMES_HOME", raising=False)
    other_home = tmp_path / "other-home"
    monkeypatch.setattr(generator, "HOME", other_home)
    other_hermes = generator.hermes_skills_dir()
    assert other_home in other_hermes.parents
    assert "WARN required skill vendor-skill not found" in _use(gen, "alpha")
    (other_hermes / "vendor-skill").mkdir(parents=True)
    (other_hermes / "vendor-skill" / "SKILL.md").write_text("x\n", encoding="utf-8")
    assert "WARN required skill vendor-skill not found" not in _use(gen, "alpha")


# ── C12a (SIMP-D1-131): side by side, shared entries, v1 records, the lock, the exclude block ──

def _beta_shares(g, url="http://127.0.0.1:8080/mcp"):
    """beta also declares alpha's WebTool (at `url`) and alpha's plugin."""
    g["man"]("beta", {**BETA, "mcp_servers": {**BETA["mcp_servers"], "WebTool": {"url": url}},
                      "claude_code": {"enabled_plugins": ["helper@market"]}})


def test_refreshing_one_project_leaves_the_other(gen):
    _use(gen, "alpha")
    _use(gen, "beta")
    beta = {k: v for k, v in gen["snapshot"]().items() if "beta--" in k}
    beta_entry = generator.read_record()["generated"]["beta"]
    gen["write"]("alpha", "roles/builder.md", BUILDER.replace("Builds things: carefully", "Builds faster"))
    _use(gen, "alpha")
    assert _front(gen["brain"] / ".claude/agents/alpha--builder.md")[0]["description"] == "Builds faster"
    assert {k: v for k, v in gen["snapshot"]().items() if "beta--" in k} == beta
    assert generator.read_record()["generated"]["beta"] == beta_entry
    assert generator.check("beta") == [] and generator.check("alpha") == []


def test_a_shared_server_and_plugin_stay_until_the_last_project_goes(gen):
    _beta_shares(gen)
    brain = gen["brain"]
    _use(gen, "alpha")
    _use(gen, "beta")
    servers = _json(brain / ".mcp.json")["mcpServers"]
    assert sorted(servers) == ["BetaSrv", "LocalTool", "WebTool"]
    settings = _json(brain / ".claude/settings.local.json")
    assert settings == {"enabledMcpjsonServers": ["WebTool", "LocalTool", "BetaSrv"],
                        "enabledPlugins": {"helper@market": True}}
    entries = generator.read_record()["generated"]
    assert entries["alpha"]["mcp_json"]["servers"]["WebTool"] == entries["beta"]["mcp_json"]["servers"]["WebTool"]
    assert entries["beta"]["settings_local"] == {"enabledMcpjsonServers": ["BetaSrv", "WebTool"],
                                                 "enabledPlugins": ["helper@market"]}
    assert generator.clean("alpha") == (["alpha"], [])
    assert _json(brain / ".mcp.json")["mcpServers"] == {"BetaSrv": servers["BetaSrv"], "WebTool": servers["WebTool"]}
    assert _json(brain / ".claude/settings.local.json") == {"enabledMcpjsonServers": ["WebTool", "BetaSrv"],
                                                            "enabledPlugins": {"helper@market": True}}
    assert generator.check("beta") == []
    assert generator.clean("beta") == (["beta"], [])
    assert _files(brain) == []                      # the generator's own files go with the last entry


def test_a_shared_entry_survives_the_other_project_being_refreshed_without_it(gen):
    _beta_shares(gen)
    _use(gen, "alpha")
    _use(gen, "beta")
    gen["man"]("beta", BETA)                        # beta drops WebTool and the plugin
    _use(gen, "beta")
    brain = gen["brain"]
    assert "WebTool" in _json(brain / ".mcp.json")["mcpServers"]
    assert _json(brain / ".claude/settings.local.json")["enabledPlugins"] == {"helper@market": True}
    assert generator.check(None) == []


def test_the_same_server_with_a_different_definition_refuses_with_nothing_written(gen):
    _beta_shares(gen, url="http://127.0.0.1:9999/mcp")
    _use(gen, "alpha")
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        _use(gen, "beta")
    assert str(e.value) == ("beta declares the MCP server WebTool differently from alpha's manifest; give alpha "
                            "the same definition in its manifest first, then run simplex project use beta again")
    assert gen["snapshot"]() == before and gen["calls"] == ["set"]
    assert not generator.lock_path().exists()


def _alpha_web(g, url):
    g["man"]("alpha", {**ALPHA, "mcp_servers": {**ALPHA["mcp_servers"], "WebTool": {
        "url": url, "edits": ["write_file", "create_script"]}}})


def test_a_shared_server_changed_in_both_manifests_is_accepted(gen):
    """C12a review I2: the other holder's manifest is read as it is now."""
    _beta_shares(gen)
    _use(gen, "alpha")
    _use(gen, "beta")
    new = "http://127.0.0.1:9000/mcp"
    _alpha_web(gen, new)
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:            # beta's manifest still says the old url
        _use(gen, "alpha")
    assert str(e.value) == ("alpha declares the MCP server WebTool differently from beta's manifest; give beta "
                            "the same definition in its manifest first, then run simplex project use alpha again")
    assert gen["snapshot"]() == before
    _beta_shares(gen, url=new)                          # both manifests agree now
    _use(gen, "alpha")
    brain = gen["brain"]
    assert _json(brain / ".mcp.json")["mcpServers"]["WebTool"] == {"type": "http", "url": new}
    entries = generator.read_record()["generated"]
    digest = entries["alpha"]["mcp_json"]["servers"]["WebTool"]
    assert entries["beta"]["mcp_json"]["servers"]["WebTool"] == digest      # every holder's hash updated
    assert generator.check("beta") == ["manifest or its files changed since simplex project use beta; run it again"]
    _use(gen, "beta")
    assert generator.check(None) == []


@pytest.mark.parametrize("how", ["manifest-gone", "no-longer-declared"])
def test_a_holder_that_no_longer_declares_the_server_stops_holding_it(gen, how):
    _beta_shares(gen)
    _use(gen, "alpha")
    _use(gen, "beta")
    if how == "manifest-gone":
        (gen["dirs"]["beta"] / "simplex.yaml").unlink()
    else:
        gen["man"]("beta", BETA)
    _alpha_web(gen, "http://127.0.0.1:9000/mcp")
    _use(gen, "alpha")
    brain = gen["brain"]
    assert _json(brain / ".mcp.json")["mcpServers"]["WebTool"] == {"type": "http", "url": "http://127.0.0.1:9000/mcp"}
    beta = generator.read_record()["generated"]["beta"]
    assert "WebTool" not in beta["mcp_json"]["servers"]
    assert "WebTool" not in beta["settings_local"]["enabledMcpjsonServers"]
    assert "WebTool" in generator.read_record()["generated"]["alpha"]["settings_local"]["enabledMcpjsonServers"]
    generator.clean("alpha")                            # alpha was the last holder: the entry goes
    assert "WebTool" not in _json(brain / ".mcp.json")["mcpServers"]
    assert "WebTool" not in _json(brain / ".claude/settings.local.json")["enabledMcpjsonServers"]


def test_a_holders_manifest_that_does_not_load_refuses_naming_it(gen):
    _beta_shares(gen)
    _use(gen, "alpha")
    _use(gen, "beta")
    gen["man"]("beta", {**BETA, "colour": "blue"})
    _alpha_web(gen, "http://127.0.0.1:9000/mcp")
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        _use(gen, "alpha")
    assert str(e.value) == ("the manifest of beta, which also declares the MCP server WebTool, does not load "
                            "(unknown key colour); fix it first")
    assert gen["snapshot"]() == before


def test_a_users_own_entries_are_never_removed_while_two_projects_share_the_name(gen):
    _beta_shares(gen)
    brain = gen["brain"]
    (brain / ".claude").mkdir()
    mine = {"enabledMcpjsonServers": ["WebTool"], "enabledPlugins": {"helper@market": True}}
    (brain / ".claude/settings.local.json").write_text(json.dumps(mine), encoding="utf-8")
    _use(gen, "alpha")
    _use(gen, "beta")
    entries = generator.read_record()["generated"]
    for name in ("alpha", "beta"):              # neither records the user's entries
        local = entries[name]["settings_local"]
        assert "WebTool" not in local["enabledMcpjsonServers"] and local["enabledPlugins"] == []
    assert generator.clean(all=True) == (["alpha", "beta"], [])
    assert _json(brain / ".claude/settings.local.json") == mine


def test_a_version_1_record_is_read_converted_and_written_as_version_2(gen):
    _use(gen, "alpha")
    record = _json(Path(generated.GENERATED_JSON))
    entry = record["generated"]["alpha"]
    v1 = {"version": 1, "projects": record["projects"],
          "active": {**entry, "mcp_json": {"created": True, **entry["mcp_json"]},
                     "settings_local": {"created": True, **entry["settings_local"]}}}
    Path(generated.GENERATED_JSON).write_text(json.dumps(v1), encoding="utf-8")
    read = generator.read_record()
    assert read == {"version": 2, "projects": record["projects"], "generated": {"alpha": entry},
                    "shared": {"mcp_json": {"created": True}, "settings_local": {"created": True}}}
    assert generator.check("alpha") == []
    assert generated.edit_tools("alpha") == {"mcp__WebTool__create_script", "mcp__WebTool__write_file"}
    _use(gen, "beta")
    assert _json(Path(generated.GENERATED_JSON))["version"] == 2
    assert generator.generated_projects() == ["alpha", "beta"]
    generator.clean(all=True)
    assert _files(gen["brain"]) == []               # the created flags came across


def test_a_version_1_record_with_nothing_active_is_empty(gen):
    Path(generated.GENERATED_JSON).write_text(json.dumps(
        {"version": 1, "projects": {"alpha": {"edit_tools": ["mcp__X__y"]}}, "active": None}), encoding="utf-8")
    assert generator.read_record()["generated"] == {} and generator.generated_projects() == []
    assert generated.edit_tools("alpha") == {"mcp__X__y"}


def test_a_version_1_record_of_a_project_without_a_manifest_has_no_entry(gen):
    """C12a review M3: spec 7, a project with no manifest has no generated entry."""
    Path(generated.GENERATED_JSON).write_text(json.dumps(
        {"version": 1, "projects": {"gamma": {"edit_tools": []}},
         "active": {"project": "gamma", "manifest": None, "generated_at": "2026-10-20T10:00:00+00:00",
                    "sources_sha256": "0" * 64, "files": {}, "dirs": {},
                    "mcp_json": {"created": False, "servers": {}},
                    "settings_local": {"created": False, "enabledMcpjsonServers": [], "enabledPlugins": []}}}),
        encoding="utf-8")
    assert generator.generated_projects() == []
    assert generator.read_record()["projects"] == {"gamma": {"edit_tools": []}}


# the lock

def _hold_lock(pid, started):
    path = generator.lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": pid, "started": started}), encoding="utf-8")
    return path


def _ago(minutes):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat(timespec="seconds")


def _gone_pid():
    import subprocess
    import sys
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


@pytest.mark.parametrize("run", ["use", "clean"])
def test_a_held_lock_refuses_a_second_run(gen, run):
    _use(gen, "beta")
    started = _ago(1)
    lock = _hold_lock(os.getpid(), started)
    held = lock.read_bytes()
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        _use(gen, "alpha") if run == "use" else generator.clean(all=True)
    assert str(e.value) == (f"another simplex project use or clean is running: {lock} is held by process "
                            f"{os.getpid()}, started {started}; wait for it to finish, or remove the file if "
                            "that process is gone")
    assert gen["snapshot"]() == before and lock.read_bytes() == held


def test_the_lock_is_held_for_the_whole_run(gen):
    seen = []

    def nested():
        seen.append(generator.lock_path().exists())
        with pytest.raises(GeneratorError, match="another simplex project use or clean is running"):
            generator.clean(all=True)
    generator.use(gen["project"]("alpha"), nested, gen["projects"]())
    assert seen == [True] and not generator.lock_path().exists()


def test_a_stale_lock_is_taken_over_with_a_warn(gen):
    pid = _gone_pid()
    started = _ago(11)
    lock = _hold_lock(pid, started)
    warnings = _use(gen, "beta")
    assert warnings == [f"WARN took over the stale lock {lock} of process {pid}, started {started}: "
                        "that process is gone"]
    assert not lock.exists() and generator.generated_projects() == ["beta"]


def test_a_stale_lock_another_run_moved_first_is_no_takeover_warn(gen, monkeypatch):
    """C12a review M4: the WARN is printed only for a takeover this run made."""
    _hold_lock(_gone_pid(), _ago(11))
    real = generator._take_over

    def moved_by_another_run(path, raw):
        path.unlink()                   # the other run's takeover, just before this one's
        return real(path, raw)
    monkeypatch.setattr(generator, "_take_over", moved_by_another_run)
    assert _use(gen, "beta") == []
    assert not generator.lock_path().exists() and generator.generated_projects() == ["beta"]


def _lock_reads(monkeypatch, gone, release):
    """_read_bytes of the lock file reads it as gone (None) for the first `gone`
    calls, as when its holder released it between the failed create and the
    read; `release` really removes it at the first such read, so the retry's
    create succeeds. Every read of the lock is counted; other files read as before."""
    real = generator._read_bytes
    reads = []

    def read(path):
        if path != generator.lock_path():
            return real(path)
        reads.append(path)
        if len(reads) > gone:
            return real(path)
        if release:
            path.unlink()
        return None
    monkeypatch.setattr(generator, "_read_bytes", read)
    return reads


def test_a_lock_released_between_the_create_and_the_read_is_retried(gen, monkeypatch):
    """C12a F5: the `raw is None` retry in _lock."""
    _hold_lock(os.getpid(), _ago(1))
    reads = _lock_reads(monkeypatch, gone=1, release=True)
    assert _use(gen, "beta") == []
    assert len(reads) == 1 and generator.generated_projects() == ["beta"]
    assert not generator.lock_path().exists()


def test_a_lock_that_keeps_reading_as_released_refuses_after_three_attempts(gen, monkeypatch):
    """C12a F5: the retry gives up; the third attempt refuses as a held lock does."""
    _use(gen, "beta")
    lock = _hold_lock(os.getpid(), _ago(1))
    held = lock.read_bytes()
    reads = _lock_reads(monkeypatch, gone=3, release=False)
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        _use(gen, "alpha")
    assert str(e.value) == (f"another simplex project use or clean is running: {lock} is held by an unknown "
                            "process, started unknown; wait for it to finish, or remove the file if that process "
                            "is gone")
    assert len(reads) == 3 and gen["snapshot"]() == before and lock.read_bytes() == held


def test_a_young_lock_of_a_gone_process_still_refuses(gen):
    _hold_lock(_gone_pid(), _ago(2))
    with pytest.raises(GeneratorError, match="another simplex project use or clean is running"):
        _use(gen, "beta")


def test_the_lock_is_released_after_a_failure(gen):
    gen["man"]("alpha", {**ALPHA, "colour": "blue"})
    with pytest.raises(ManifestError):
        _use(gen, "alpha")
    assert not generator.lock_path().exists()
    with pytest.raises(RuntimeError):
        generator.use(gen["project"]("beta"), lambda: (_ for _ in ()).throw(RuntimeError("x")), gen["projects"]())
    assert not generator.lock_path().exists()
    assert _use(gen, "beta") == []                  # a later run takes it


# the per-clone exclude block

def _block():
    return "\n".join([generator.EXCLUDE_BEGIN, *generator.EXCLUDE_PATTERNS, generator.EXCLUDE_END]) + "\n"


def test_the_exclude_block_is_written_once_and_rewritten_in_place(gen):
    info = gen["brain"] / ".git" / "info"
    info.mkdir(parents=True)
    exclude = info / "exclude"
    exclude.write_text("# git ls-files --others --exclude-from=.git/info/exclude\n*.swp", encoding="utf-8")
    _use(gen, "beta")
    text = exclude.read_text(encoding="utf-8")
    assert text == "# git ls-files --others --exclude-from=.git/info/exclude\n*.swp\n" + _block()
    stamp = exclude.stat().st_mtime_ns
    _use(gen, "alpha")
    assert exclude.read_text(encoding="utf-8") == text and exclude.stat().st_mtime_ns == stamp    # not rewritten
    broken = text.replace(".mcp.json\n", "").replace(generator.EXCLUDE_END, "my-own-line\n" + generator.EXCLUDE_END)
    exclude.write_text("first\n" + broken + "after\n", encoding="utf-8")
    _use(gen, "alpha")
    assert exclude.read_text(encoding="utf-8") == ("first\n# git ls-files --others --exclude-from=.git/info/exclude"
                                                   "\n*.swp\n" + _block() + "after\n")


def test_the_exclude_block_is_created_with_its_folder(gen):
    (gen["brain"] / ".git").mkdir()
    _use(gen, "beta")
    assert (gen["brain"] / ".git/info/exclude").read_text(encoding="utf-8") == _block()


def test_no_exclude_block_outside_a_git_clone(gen):
    _use(gen, "alpha")
    assert not (gen["brain"] / ".git").exists()


def test_the_exclude_block_goes_to_the_common_git_dir_of_a_worktree(gen, tmp_path, monkeypatch):
    import subprocess
    main = tmp_path / "main-clone"
    main.mkdir()

    def git(*args, cwd=main):
        subprocess.run(["git", "-C", str(cwd), "-c", "core.fsmonitor=false", *args], check=True,
                       capture_output=True)
    git("init", "-q", "-b", "develop")
    git("config", "user.email", "t@example.com")
    git("config", "user.name", "t")
    (main / "README").write_text("x\n", encoding="utf-8")
    git("add", "README")
    git("commit", "-q", "-m", "base")
    tree = tmp_path / "worktree"
    git("worktree", "add", "-q", "-b", "side", str(tree))
    monkeypatch.setattr(generator, "BRAIN_ROOT", tree)
    assert _use(gen, "beta") == []
    assert (main / ".git/info/exclude").read_text(encoding="utf-8").endswith(_block())
    (tree / ".claude/agents/x--y.md").write_text("x", encoding="utf-8")
    ignored = subprocess.run(["git", "-C", str(tree), "-c", "core.fsmonitor=false", "check-ignore", "-q",
                              ".claude/agents/x--y.md"], capture_output=True)
    assert ignored.returncode == 0


def test_a_git_file_git_cannot_read_skips_the_block_with_a_warn(gen):
    (gen["brain"] / ".git").write_text("gitdir: " + str(gen["brain"] / "no-such-dir") + "\n", encoding="utf-8")
    warnings = _use(gen, "beta")
    assert len(warnings) == 1
    assert warnings[0].startswith("WARN .git is a file and git rev-parse --git-common-dir failed (")
    assert warnings[0].endswith("); the per-clone exclude block (.git/info/exclude) was not written")
    assert generator.generated_projects() == ["beta"]


# clean's 24-hour refusal and, confirmed, its warning (hooks.db read-only; SIMP-D1-259)

def _stamp(session, project, started, updated):
    import sqlite3
    from memory import hook_state
    hook_state.stamp_session_start(session, started, project=project)
    conn = sqlite3.connect(str(hook_state.DB_PATH))
    conn.execute("UPDATE hook_session_state SET updated_at = ? WHERE session_id = ?", (updated, session))
    conn.commit()
    conn.close()


def _event(session, when):
    import sqlite3
    from memory import hook_state
    conn = sqlite3.connect(str(hook_state.DB_PATH))
    conn.execute("INSERT INTO hook_events (session_id, hook, outcome, created_at) VALUES (?, 'x', 'ok', ?)",
                 (session, when))
    conn.commit()
    conn.close()


def _utc_ago(hours):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")


def test_clean_refuses_while_a_session_of_the_project_was_seen_in_the_last_24_hours(gen):
    """SIMP-D1-259: the session check refuses before any write unless the user's words are given."""
    from project_relay import fastcheck
    _use(gen, "alpha")
    _use(gen, "beta")
    old, older, recent = _utc_ago(48), _utc_ago(72), _utc_ago(0.5)
    _stamp("s-alpha", "alpha", old, old)            # started two days ago, an event half an hour ago
    _event("s-alpha", recent)
    _stamp("s-beta", "beta", older, older)          # three days quiet
    _stamp("s-gamma", "gamma", recent, recent)      # a project not being removed
    _stamp("s-branch", None, recent, recent)        # branch mode
    db = Path(fastcheck.HOOKS_DB)
    before, outputs = db.read_bytes(), gen["snapshot"]()
    assert ".claude/agents/alpha--builder.md" in outputs and outputs["<record>"]
    for confirmed in (None, "", "   "):
        with pytest.raises(generator.InUseError) as e:
            generator.clean(all=True, confirmed=confirmed)
        assert e.value.lines == [f"REFUSED nothing was removed: a session of alpha was active in the last 24 hours "
                                 f"(last seen {recent} UTC); it would lose alpha's agents and skills"]
        assert gen["snapshot"]() == outputs and not generator.lock_path().exists()
    assert generator.generated_projects() == ["alpha", "beta"]
    assert generator.clean("beta") == (["beta"], [])            # three days quiet: no refusal, no flag
    removed, warnings = generator.clean(all=True, confirmed="yes clean it")
    assert removed == ["alpha"]
    assert warnings == [f"WARN a session of alpha was active in the last 24 hours (last seen {recent} UTC); "
                        "it loses alpha's agents and skills until simplex project use alpha runs again"]
    assert db.read_bytes() == before                # read-only
    assert generator.generated_projects() == []


def test_clean_refuses_from_the_stamp_alone(gen):
    _use(gen, "beta")
    started = _utc_ago(2)
    _stamp("s-beta", "beta", started, started)
    with pytest.raises(generator.InUseError):
        generator.clean("beta")
    assert generator.clean("beta", confirmed="go")[1] == [
        f"WARN a session of beta was active in the last 24 hours (last seen {started} UTC); "
        "it loses beta's agents and skills until simplex project use beta runs again"]


def test_clean_is_not_refused_by_another_projects_session_or_an_old_one(gen):
    _use(gen, "alpha")
    _use(gen, "beta")
    recent, old = _utc_ago(0.5), _utc_ago(25)
    _stamp("s-gamma", "gamma", recent, recent)      # generated nowhere, not being removed
    _stamp("s-alpha", "alpha", recent, recent)      # alpha stays
    _stamp("s-beta", "beta", old, old)              # just over 24 hours
    _event("s-beta", old)
    assert generator.clean("beta") == (["beta"], [])
    assert generator.generated_projects() == ["alpha"]


def test_clean_refuses_when_hooks_db_cannot_be_read(gen, monkeypatch, tmp_path):
    """Fail closed: whether a session is running is not known."""
    from project_relay import fastcheck
    bad = tmp_path / "hooks.db"
    bad.write_bytes(b"this is not a database at all" * 100)
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(bad))
    _use(gen, "alpha")
    _use(gen, "beta")
    outputs = gen["snapshot"]()
    with pytest.raises(generator.InUseError) as e:
        generator.clean(all=True)
    (line,) = e.value.lines
    assert line.startswith("REFUSED nothing was removed: hooks.db cannot be read (DatabaseError: ")
    assert line.endswith("); whether a session of alpha, beta is running is not known")
    assert gen["snapshot"]() == outputs
    removed, warnings = generator.clean("alpha", confirmed="the user said so")
    assert removed == ["alpha"] and len(warnings) == 1
    assert warnings[0].startswith("WARN hooks.db cannot be read (DatabaseError: ")
    assert warnings[0].endswith("); whether a session of alpha is running is not known")


def _hooks_sql(sql, *args):
    import sqlite3
    from memory import hook_state
    conn = sqlite3.connect(str(hook_state.DB_PATH))
    conn.execute(sql, args)
    conn.commit()
    conn.close()


@pytest.mark.parametrize("damage,error", [
    ("DROP TABLE hook_events", "OperationalError: no such table: hook_events"),
    ("UPDATE hook_session_state SET state = '{not json' WHERE session_id = 's-other'",
     "ValueError: the stamp of session s-other is not a JSON object"),
    ("UPDATE hook_session_state SET state = '[1, 2]' WHERE session_id = 's-other'",
     "ValueError: the stamp of session s-other is not a JSON object"),
])
def test_clean_fails_closed_on_a_failed_event_query_or_an_unparseable_stamp(gen, damage, error):
    """Fix round 1 of SIMP-D1-259: no read failure falls back to "not in use"."""
    _use(gen, "alpha")
    old = _utc_ago(30)
    _stamp("s-alpha", "alpha", old, old)            # an old stamp: only an event would show it in use
    _event("s-alpha", _utc_ago(0.5))
    _stamp("s-other", "gamma", old, old)
    _hooks_sql(damage)
    outputs = gen["snapshot"]()
    with pytest.raises(generator.InUseError) as e:
        generator.clean("alpha")
    assert e.value.lines == [f"REFUSED nothing was removed: hooks.db cannot be read ({error}); whether a session "
                             "of alpha is running is not known"]
    assert gen["snapshot"]() == outputs and generator.generated_projects() == ["alpha"]
    assert generator.clean("alpha", confirmed="the user's words") == (
        ["alpha"], [f"WARN hooks.db cannot be read ({error}); whether a session of alpha is running is not known"])
    assert generator.generated_projects() == []


def test_clean_of_a_project_with_nothing_generated_is_not_refused_by_its_session(gen):
    _use(gen, "alpha")
    recent = _utc_ago(0.5)
    _stamp("s-gamma", "gamma", recent, recent)      # gamma is in use but generated nothing
    outputs = gen["snapshot"]()
    assert generator.clean("gamma") == ([], [])
    assert gen["snapshot"]() == outputs


def test_clean_with_a_hooks_db_and_no_stamps_is_not_refused(gen):
    """A fresh clone's hooks.db (scripts/readiness_check.sh): the schema, no session of the project."""
    from memory import hook_state
    from project_relay import fastcheck
    hook_state.set_state("x", "s-other", {"a": 1})              # creates the schema
    assert Path(fastcheck.HOOKS_DB).is_file()
    _use(gen, "beta")
    assert generator.clean(all=True) == (["beta"], [])


def test_clean_with_no_hooks_db_warns_nothing(gen, monkeypatch, tmp_path):
    from project_relay import fastcheck
    monkeypatch.setattr(fastcheck, "HOOKS_DB", str(tmp_path / "no-hooks.db"))
    _use(gen, "beta")
    assert generator.clean("beta") == (["beta"], [])
    assert not (tmp_path / "no-hooks.db").exists()



# clean's in-use check reads a Hermes session's own record (SIMP-D1-260)

def _hermes(session, state, when):
    """A hermes_project row for `session` holding `state`, its `at` and updated_at both `when`."""
    from memory import hook_state
    assert hook_state.set_state(hook_state.HERMES_PROJECT_HOOK, session, {**state, "at": when})
    _hooks_sql("UPDATE hook_session_state SET updated_at = ? WHERE session_id = ? AND hook = ?",
               when, session, hook_state.HERMES_PROJECT_HOOK)


def _refused_for(project, when):
    return [f"REFUSED nothing was removed: a session of {project} was active in the last 24 hours "
            f"(last seen {when} UTC); it would lose {project}'s agents and skills"]


def test_clean_counts_a_hermes_session_for_its_records_project_not_its_stamp(gen):
    """A Hermes session stamped with alpha that switched to no project no longer holds alpha;
    one stamped with none that switched to beta holds beta."""
    _use(gen, "alpha")
    _use(gen, "beta")
    recent, old = _utc_ago(0.5), _utc_ago(48)
    _stamp("h-left", "alpha", recent, recent)
    _hermes("h-left", {"project": "", "by": "clear"}, recent)
    _stamp("h-joined", None, old, old)
    _hermes("h-joined", {"project": "beta", "by": "use"}, recent)
    with pytest.raises(generator.InUseError) as e:
        generator.clean(all=True)
    assert e.value.lines == _refused_for("beta", recent)
    assert generator.clean("alpha") == (["alpha"], [])
    assert generator.generated_projects() == ["beta"]


def test_clean_counts_a_hermes_record_with_no_stamp_and_its_latest_time(gen):
    _use(gen, "alpha")
    old, at, updated = _utc_ago(30), _utc_ago(3), _utc_ago(1)
    from memory import hook_state
    assert hook_state.set_state(hook_state.HERMES_PROJECT_HOOK, "h-nostamp",
                                {"project": "alpha", "by": "use", "at": at})
    _hooks_sql("UPDATE hook_session_state SET updated_at = ? WHERE session_id = 'h-nostamp'", updated)
    with pytest.raises(generator.InUseError) as e:
        generator.clean("alpha")
    assert e.value.lines == _refused_for("alpha", updated)
    _hermes("h-nostamp", {"project": "alpha", "by": "use"}, old)       # every time over 24 hours
    _event("h-nostamp", _utc_ago(0.2))                                  # but a hook event is recent
    with pytest.raises(generator.InUseError):
        generator.clean("alpha")


def test_clean_is_not_refused_by_an_old_hermes_record(gen):
    _use(gen, "alpha")
    old = _utc_ago(30)
    _hermes("h-old", {"project": "alpha", "by": "use"}, old)
    _stamp("h-old", "alpha", old, old)
    assert generator.clean("alpha") == (["alpha"], [])


def test_clean_counts_a_hermes_child_for_its_parents_project(gen):
    _use(gen, "alpha")
    _use(gen, "beta")
    old, recent = _utc_ago(40), _utc_ago(0.5)
    _hermes("h-parent", {"project": "alpha", "by": "use"}, old)         # the parent is quiet
    _hermes("h-child", {"follow": "h-parent", "by": "child"}, recent)  # its child is not
    _stamp("h-orphan-parent", "beta", old, old)                         # a parent with only a stamp
    _hermes("h-orphan", {"follow": "h-orphan-parent", "by": "child"}, recent)
    with pytest.raises(generator.InUseError) as e:
        generator.clean(all=True)
    assert e.value.lines == _refused_for("alpha", recent) + _refused_for("beta", recent)


@pytest.mark.parametrize("rows,error", [
    ({"h-bad": {"neither": 1}}, "the project record of Hermes session h-bad cannot be read"),
    ({"h-a": {"follow": "h-b"}, "h-b": {"follow": "h-a"}}, "the project record of Hermes session h-a cannot be read"),
])
def test_clean_fails_closed_on_an_unreadable_hermes_record(gen, rows, error):
    from memory import hook_state
    _use(gen, "alpha")
    for session, state in rows.items():
        assert hook_state.set_state(hook_state.HERMES_PROJECT_HOOK, session, state)
    outputs = gen["snapshot"]()
    with pytest.raises(generator.InUseError) as e:
        generator.clean("alpha")
    assert e.value.lines == [f"REFUSED nothing was removed: hooks.db cannot be read (ValueError: {error}); "
                             "whether a session of alpha is running is not known"]
    assert gen["snapshot"]() == outputs


def _agy(session, state, when):
    """An agy_project row for `session` holding `state`, its `at` and updated_at both `when`."""
    from memory import hook_state
    assert hook_state.set_state(hook_state.AGY_PROJECT_HOOK, session, {**state, "at": when})
    _hooks_sql("UPDATE hook_session_state SET updated_at = ? WHERE session_id = ? AND hook = ?",
               when, session, hook_state.AGY_PROJECT_HOOK)


def test_clean_counts_an_agy_session_for_its_records_project_not_its_stamp(gen):
    """An Antigravity session stamped with alpha that switched to no project no longer holds alpha;
    one stamped with none that switched to beta holds beta."""
    _use(gen, "alpha")
    _use(gen, "beta")
    recent, old = _utc_ago(0.5), _utc_ago(48)
    _stamp("a-left", "alpha", recent, recent)
    _agy("a-left", {"project": "", "by": "clear"}, recent)
    _stamp("a-joined", None, old, old)
    _agy("a-joined", {"project": "beta", "by": "use"}, recent)
    with pytest.raises(generator.InUseError) as e:
        generator.clean(all=True)
    assert e.value.lines == _refused_for("beta", recent)
    assert generator.clean("alpha") == (["alpha"], [])
    assert generator.generated_projects() == ["beta"]


def test_clean_counts_an_agy_record_with_no_stamp_and_its_latest_time(gen):
    _use(gen, "alpha")
    old, at, updated = _utc_ago(30), _utc_ago(3), _utc_ago(1)
    from memory import hook_state
    assert hook_state.set_state(hook_state.AGY_PROJECT_HOOK, "a-nostamp",
                                {"project": "alpha", "by": "use", "at": at})
    _hooks_sql("UPDATE hook_session_state SET updated_at = ? WHERE session_id = 'a-nostamp'", updated)
    with pytest.raises(generator.InUseError) as e:
        generator.clean("alpha")
    assert e.value.lines == _refused_for("alpha", updated)
    _agy("a-nostamp", {"project": "alpha", "by": "use"}, old)          # every time over 24 hours
    _event("a-nostamp", _utc_ago(0.2))                                 # but a hook event is recent
    with pytest.raises(generator.InUseError):
        generator.clean("alpha")


def test_clean_is_not_refused_by_an_old_agy_record(gen):
    _use(gen, "alpha")
    old = _utc_ago(30)
    _agy("a-old", {"project": "alpha", "by": "use"}, old)
    _stamp("a-old", "alpha", old, old)
    assert generator.clean("alpha") == (["alpha"], [])


def test_clean_counts_an_agy_child_for_its_parents_project(gen):
    _use(gen, "alpha")
    _use(gen, "beta")
    old, recent = _utc_ago(40), _utc_ago(0.5)
    _agy("a-parent", {"project": "alpha", "by": "use"}, old)           # the parent is quiet
    _agy("a-child", {"follow": "a-parent", "by": "child"}, recent)     # its child is not
    _stamp("a-orphan-parent", "beta", old, old)                        # a parent with only a stamp
    _agy("a-orphan", {"follow": "a-orphan-parent", "by": "child"}, recent)
    with pytest.raises(generator.InUseError) as e:
        generator.clean(all=True)
    assert e.value.lines == _refused_for("alpha", recent) + _refused_for("beta", recent)


@pytest.mark.parametrize("rows,error", [
    ({"a-bad": {"neither": 1}}, "the project record of Antigravity session a-bad cannot be read"),
    ({"a-a": {"follow": "a-b"}, "a-b": {"follow": "a-a"}}, "the project record of Antigravity session a-a cannot be read"),
])
def test_clean_fails_closed_on_an_unreadable_agy_record(gen, rows, error):
    from memory import hook_state
    _use(gen, "alpha")
    for session, state in rows.items():
        assert hook_state.set_state(hook_state.AGY_PROJECT_HOOK, session, state)
    outputs = gen["snapshot"]()
    with pytest.raises(generator.InUseError) as e:
        generator.clean("alpha")
    assert e.value.lines == [f"REFUSED nothing was removed: hooks.db cannot be read (ValueError: {error}); "
                             "whether a session of alpha is running is not known"]
    assert gen["snapshot"]() == outputs

# ── C12a design item 4: the edit tools every session watches ─────────────────

@pytest.mark.parametrize("record,project,expected", [
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"]}, "b": {"edit_tools": ["mcp__B__w", ""]},
                                 "c": {"edit_tools": ["mcp__C__w"]}},
      "generated": {"a": {}, "b": {}}, "shared": {}}, None, {"mcp__A__w", "mcp__B__w"}),
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"]}, "c": {"edit_tools": ["mcp__C__w"]}},
      "generated": {"a": {}}, "shared": {}}, "c", {"mcp__A__w", "mcp__C__w"}),     # own list, not generated
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"]}}, "generated": {"z": {}}, "shared": {}},
     None, set()),                                                                  # generated, no list
    ({"version": 2, "projects": {"a": {"edit_tools": "mcp__A__w"}, "b": {"edit_tools": ["mcp__B__w"]}},
      "generated": {"a": {}, "b": {}}}, None, {"mcp__B__w"}),                       # a damaged list reads empty
    ({"version": 2, "projects": {"c": {"edit_tools": ["mcp__C__w"]}}, "generated": ["c"]}, "c", {"mcp__C__w"}),
    ({"version": 1, "projects": {"a": {"edit_tools": ["mcp__A__w"]}, "c": {"edit_tools": ["mcp__C__w"]}},
      "active": {"project": "a"}}, None, {"mcp__A__w"}),                            # v1: the active entry's
    ({"version": 1, "projects": {"a": {"edit_tools": ["mcp__A__w"]}}, "active": None}, None, set()),
    ({"version": 3, "projects": {"a": {"edit_tools": ["mcp__A__w"]}}, "generated": {"a": {}}}, "a", set()),
    ([], "a", set()),
])
def test_watched_edit_tools_is_every_generated_projects_list_plus_the_own(tmp_path, monkeypatch, record,
                                                                          project, expected):
    path = tmp_path / "generated.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(generated, "GENERATED_JSON", path)
    assert generated.watched_edit_tools(project) == expected


@pytest.mark.parametrize("content", [None, "{not json", b"\xff\xfe"])
def test_watched_edit_tools_never_raises(tmp_path, monkeypatch, content):
    path = tmp_path / "generated.json"
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    elif content is not None:
        path.write_bytes(content)
    monkeypatch.setattr(generated, "GENERATED_JSON", path)
    assert generated.watched_edit_tools("a") == frozenset() and generated.watched_edit_tools() == frozenset()
    assert generated.watched_read_only_actions("a") == {} and generated.watched_read_only_actions() == {}
    assert generated.read_only_actions("a") == {}


@pytest.mark.parametrize("record,project,expected", [
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__T__x"], "read_only_actions": {"mcp__T__x": ["get"]}},
                                 "b": {"edit_tools": ["mcp__T__x"],
                                       "read_only_actions": {"mcp__T__x": ["list", "get"]}},
                                 "c": {"edit_tools": ["mcp__C__w"], "read_only_actions": {"mcp__C__w": ["read"]}}},
      "generated": {"a": {}, "b": {}}, "shared": {}}, None, {"mcp__T__x": {"get", "list"}}),   # union per tool
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"], "read_only_actions": {"mcp__A__w": ["get"]}},
                                 "c": {"edit_tools": ["mcp__C__w"], "read_only_actions": {"mcp__C__w": ["read"]}}},
      "generated": {"a": {}}, "shared": {}}, "c", {"mcp__A__w": {"get"}, "mcp__C__w": {"read"}}),  # own list
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"]}}, "generated": {"a": {}}}, "a", {}),  # old record
    ({"version": 2, "projects": {"a": {"edit_tools": ["mcp__A__w"], "read_only_actions": ["mcp__A__w"]},
                                 "b": {"edit_tools": ["mcp__B__w"],
                                       "read_only_actions": {"mcp__B__w": ["get", 3, ""], "mcp__B__v": "get"}}},
      "generated": {"a": {}, "b": {}}}, None, {"mcp__B__w": {"get"}}),             # a damaged part reads empty
    ({"version": 1, "projects": {"a": {"edit_tools": ["mcp__A__w"], "read_only_actions": {"mcp__A__w": ["get"]}}},
      "active": {"project": "a"}}, None, {"mcp__A__w": {"get"}}),                    # v1: the active entry's
    ({"version": 3, "projects": {"a": {"read_only_actions": {"mcp__A__w": ["get"]}}}, "generated": {"a": {}}},
     "a", {}),
    ([], "a", {}),
])
def test_watched_read_only_actions_follow_the_watched_edit_tools_union(tmp_path, monkeypatch, record,
                                                                      project, expected):
    path = tmp_path / "generated.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(generated, "GENERATED_JSON", path)
    assert generated.watched_read_only_actions(project) == expected


# ── size variants (spec 3.4, SIMP-D1-200) ─────────────────────────────────────

SIZED = textwrap.dedent("""\
    ---
    name: engineer
    description: Engineers the change.
    claude_code:
      tools: [Read, Edit, Bash]
      sizes:
        s: {model: haiku, effort: high}
        m: {model: opus, effort: medium}
        l: {model: opus, effort: high}
      color: blue
    ---

    You engineer what the brief says.
    """)


def _sized_beta(g, role_text):
    g["write"]("beta", "roles/engineer.md", role_text)
    g["man"]("beta", {**BETA, "roles": ["roles/helper.md", "roles/engineer.md"]})


def test_a_role_with_sizes_writes_one_agent_per_size(gen):
    _sized_beta(gen, SIZED)
    _use(gen, "beta")
    brain = gen["brain"]
    agents = sorted(p.name for p in (brain / ".claude/agents").iterdir())
    assert agents == ["beta--engineer-l.md", "beta--engineer-m.md", "beta--engineer-s.md", "beta--helper.md"]
    bodies = set()
    tracks = {"s": "S track (small, fully specified work, no design choice).",
              "m": "M track (one coherent change built in one go).",
              "l": "L track (large or risky work - migrations, several parts, more than one repo)."}
    for size, model, effort in (("s", "haiku", "high"), ("m", "opus", "medium"), ("l", "opus", "high")):
        path = brain / f".claude/agents/beta--engineer-{size}.md"
        meta, body = _front(path)
        # the brain's own variants lead with the same track sentence (.claude/agents/implementer-*.md)
        brain_variant = (Path(__file__).resolve().parents[1] / f".claude/agents/implementer-{size}.md")
        assert _front(brain_variant)[0]["description"].startswith(tracks[size])
        assert meta == {"name": f"beta--engineer-{size}",
                        "description": f"{tracks[size]} Engineers the change.",
                        "tools": "Read, Edit, Bash", "model": model, "effort": effort, "color": "blue"}
        # the other keys in their order, the size's model and effort where sizes: sits
        assert list(meta) == ["name", "description", "tools", "model", "effort", "color"]
        assert "sizes" not in path.read_text(encoding="utf-8")
        bodies.add(body)
    assert bodies == {"\nYou engineer what the brief says.\n"}
    # the record names each variant, and nothing differs from it
    files = generator.read_record()["generated"]["beta"]["files"]
    assert sorted(files) == [f".claude/agents/beta--engineer-{s}.md" for s in "lms"] + [
        ".claude/agents/beta--helper.md"]
    assert generator.check("beta") == []
    # clean removes every variant
    assert generator.clean("beta") == (["beta"], [])
    assert not (brain / ".claude/agents").exists() or not any((brain / ".claude/agents").iterdir())


def test_a_role_with_only_some_sizes_writes_only_those(gen):
    _sized_beta(gen, SIZED.replace("    s: {model: haiku, effort: high}\n", ""))
    _use(gen, "beta")
    agents = sorted(p.name for p in (gen["brain"] / ".claude/agents").iterdir())
    assert agents == ["beta--engineer-l.md", "beta--engineer-m.md", "beta--helper.md"]


def test_a_sizes_model_and_effort_replace_the_role_level_ones_in_place(gen):
    role = SIZED.replace("  tools: [Read, Edit, Bash]\n",
                         "  model: sonnet\n  tools: [Read, Edit, Bash]\n  effort: low\n")
    _sized_beta(gen, role.replace("    s: {model: haiku, effort: high}\n", "")
                         .replace("    l: {model: opus, effort: high}\n", ""))
    _use(gen, "beta")
    text = (gen["brain"] / ".claude/agents/beta--engineer-m.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: beta--engineer-m\ndescription: M track (one coherent change built in one "
                           "go). Engineers the change.\nmodel: opus\n"
                           "tools: Read, Edit, Bash\neffort: medium\ncolor: blue\n---\n")


def test_a_role_without_sizes_renders_exactly_as_before(gen):
    """The output of a role with no sizes: is pinned byte for byte."""
    _use(gen, "alpha")
    assert (gen["brain"] / ".claude/agents/alpha--builder.md").read_bytes() == (
        b"---\nname: alpha--builder\ndescription: \"Builds things: carefully\"\nmodel: opus\neffort: high\n"
        b"tools: Read, Edit, mcp__WebTool__create_script\n---\n\nYou build what the brief says.\n")
    role = manifest.load(gen["project"]("alpha"), gen["projects"]()).roles[0]
    assert generator.render_agent("alpha", role) == generator.render_agent("alpha", role, None)


@pytest.mark.parametrize("sizes, message", [
    ("sizes: {xl: {model: opus, effort: high}}", "claude_code.sizes.xl is not a size (use s, m, l)"),
    ("sizes: {m: {model: opus}}", "claude_code.sizes.m.effort is required and must be a string"),
    ("sizes: {m: {model: opus, effort: 3}}", "claude_code.sizes.m.effort is required and must be a string"),
    ("sizes: {m: {model: opus, effort: high, tools: [Read]}}",
     "claude_code.sizes.m: unknown key tools (only model and effort)"),
    ("sizes: {m: opus}", "claude_code.sizes.m must be a mapping of model and effort"),
    ("sizes: [s, m]", "claude_code.sizes must be a mapping of s, m, l"),
    ("sizes: {}", "claude_code.sizes must be a mapping of s, m, l"),
    ("other: {a: 1}", "claude_code.other must be a value or a list of values"),    # still the only mapping
])
def test_malformed_sizes_are_refused_naming_the_role_file(gen, sizes, message):
    _sized_beta(gen, f"---\nname: engineer\ndescription: E.\nclaude_code:\n  {sizes}\n---\nBody\n")
    with pytest.raises(ManifestError) as e:
        manifest.load(gen["project"]("beta"), gen["projects"]())
    assert message in str(e.value)
    if "sizes" in sizes:
        assert str(e.value).startswith("roles[1]: roles/engineer.md: ")


def test_a_role_named_like_another_roles_size_variant_is_refused(gen):
    _sized_beta(gen, SIZED)
    gen["write"]("beta", "roles/clash.md", "---\nname: engineer-m\ndescription: C.\n---\nC.\n")
    gen["man"]("beta", {**BETA, "roles": ["roles/engineer.md", "roles/clash.md"]})
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError, match="two roles generate .claude/agents/beta--engineer-m.md"):
        _use(gen, "beta")
    assert gen["snapshot"]() == before


def test_use_and_clean_emit_antigravity_agents_when_model_map_exists(gen):
    """SIMP-D2-272: when .agents/model_map.json exists in the brain, `use` emits
    both .claude/agents/<p>--*.md and .agents/agents/<p>--*.md and `clean` removes both."""
    brain = gen["brain"]
    (brain / ".agents").mkdir(parents=True, exist_ok=True)
    (brain / ".agents" / "model_map.json").write_text(
        json.dumps({
            "version": 1,
            "brain_roles": {},
            "project_default_rules": {
                "opus_or_fable_high": "inherit",
                "opus_or_fable_medium": "inherit",
                "haiku_high": "flash_lite",
                "haiku_low": "flash_lite",
            },
            "tool_map": {"Read": ["read_file"], "Edit": ["edit_file"], "Bash": ["run_command", "manage_task"]},
            "mcp_tools": [],
            "all_tools": ["read_file", "edit_file", "run_command", "manage_task"],
        }),
        encoding="utf-8",
    )
    (brain / ".agents" / "model_map.local.json").write_text(
        json.dumps({"project_role_overrides": {"alpha--checker": "flash"}}),
        encoding="utf-8",
    )
    _use(gen, "alpha")
    assert (brain / ".agents/agents/alpha--builder.md").is_file()
    assert (brain / ".agents/agents/alpha--checker.md").is_file()
    b_meta, b_body = _front(brain / ".agents/agents/alpha--builder.md")
    c_meta, _ = _front(brain / ".agents/agents/alpha--checker.md")
    assert b_meta["name"] == "alpha--builder"
    assert b_meta["subagent"] is True and b_meta["mainAgent"] is False
    assert b_meta["model"] == "inherit"
    assert "effort" not in b_meta
    assert "read_file" in b_meta["tools"] and "send_message" in b_meta["tools"]
    assert b_body.strip() == "You build what the brief says."
    assert c_meta["model"] == "flash"  # local override wins over default rule

    generator.clean(name="alpha", confirmed="clean alpha")
    assert not (brain / ".agents/agents/alpha--builder.md").exists()
    assert not (brain / ".agents/agents/alpha--checker.md").exists()


def test_use_and_clean_emit_hermes_agents_and_skills_when_model_map_exists(gen):
    """SIMP-D1-319: when .hermes/model_map.json exists in the brain, `use` emits
    .hermes/agents/<p>--*.md (loadable by hermes_bridge/roles.py + agent_guard) and
    .hermes/skills/<p>--*/, and `clean` removes them cleanly."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "utils" / "agent_skills"))
    import agent_guard
    from hermes_bridge import roles as hermes_roles

    brain = gen["brain"]
    (brain / ".hermes").mkdir(parents=True, exist_ok=True)
    (brain / ".hermes" / "model_map.json").write_text(
        json.dumps({
            "version": 1,
            "brain_roles": {},
            "project_default_rules": {
                "opus_or_fable_high": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "high"},
                "opus_or_fable_medium": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "medium"},
                "sonnet_high": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "high"},
                "sonnet_medium": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
                "haiku_high": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "high"},
                "haiku_low": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"},
                "default": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
            },
        }),
        encoding="utf-8",
    )
    (brain / ".hermes" / "model_map.local.json").write_text(
        json.dumps({
            "project_role_overrides": {
                "alpha--checker": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"}
            }
        }),
        encoding="utf-8",
    )
    _use(gen, "alpha")

    builder_path = brain / ".hermes/agents/alpha--builder.md"
    checker_path = brain / ".hermes/agents/alpha--checker.md"
    skill_path = brain / ".hermes/skills/alpha--deploy/SKILL.md"
    script_path = brain / ".hermes/skills/alpha--deploy/scripts/run.py"
    assert builder_path.is_file()
    assert checker_path.is_file()
    assert skill_path.is_file()
    assert script_path.read_bytes() == b"print('run')\r\n"

    # hermes_bridge/roles.py + agent_guard parse the generated role files cleanly
    assert set(hermes_roles.role_names(brain)) == {"alpha--builder", "alpha--checker"}
    loaded_builder = hermes_roles.load_role(brain, "alpha--builder")
    loaded_checker = hermes_roles.load_role(brain, "alpha--checker")
    assert loaded_builder["model"] == "gemini-4-hydrogen"
    assert loaded_builder["provider"] == "google-ai-ultra"
    assert loaded_builder["reasoning_effort"] == "high"
    assert loaded_builder["body"].strip() == "You build what the brief says."
    assert loaded_checker["model"] == "gemini-4-carbon"
    assert loaded_checker["reasoning_effort"] == "low"

    guard_def = agent_guard.parse_definition(builder_path)
    assert guard_def["name"] == "alpha--builder"
    assert guard_def["model"] == "gemini-4-hydrogen"
    assert guard_def["tools"] == []

    # SKILL.md frontmatter name rewritten to <project>--<procedure>
    assert "name: alpha--deploy" in skill_path.read_text(encoding="utf-8")
    assert generator.check("alpha") == []

    generator.clean(name="alpha", confirmed="clean alpha")
    assert not builder_path.exists()
    assert not checker_path.exists()
    assert not (brain / ".hermes/skills/alpha--deploy").exists()


def test_exclude_patterns_include_hermes_and_align_with_git_commit():
    """EXCLUDE_PATTERNS covers .hermes/ generated outputs and aligns with git_commit.GENERATED_PATTERNS."""
    import git_commit
    for pattern in (".hermes/agents/*--*.md", ".hermes/skills/*--*/", ".hermes/model_map.local.json"):
        assert pattern in generator.EXCLUDE_PATTERNS
        assert pattern in git_commit.GENERATED_PATTERNS
    assert set(git_commit.GENERATED_PATTERNS) <= set(generator.EXCLUDE_PATTERNS)
