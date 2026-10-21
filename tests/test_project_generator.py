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
    active = record["active"]
    assert active["project"] == "alpha"
    assert active["manifest"] == str(gen["dirs"]["alpha"] / "simplex.yaml")
    assert sorted(active["files"]) == [".claude/agents/alpha--builder.md", ".claude/agents/alpha--checker.md"]
    assert list(active["dirs"]) == [".claude/skills/alpha--deploy"]
    assert active["mcp_json"]["created"] is True and sorted(active["mcp_json"]["servers"]) == ["LocalTool", "WebTool"]
    assert active["settings_local"] == {"created": True, "enabledMcpjsonServers": ["WebTool", "LocalTool"],
                                        "enabledPlugins": ["helper@market"]}
    assert "WARN required skill vendor-skill not found" in warnings
    assert "WARN required program simplex-no-such-program-xyz not found" in warnings
    assert gen["calls"] == ["set"]
    assert not (brain / "database" / "generated-backup").exists()
    assert generator.check("alpha") == []


def test_set_setting_runs_after_the_record_is_written(gen):
    seen = []
    generator.use(gen["project"]("alpha"),
                  lambda: seen.append(generator.read_record()["active"]["project"]), gen["projects"]())
    assert seen == ["alpha"]


def test_project_without_a_manifest_removes_the_previous_outputs(gen):
    _use(gen, "alpha")
    assert _use(gen, "gamma") == []
    brain = gen["brain"]
    assert [p for p in brain.rglob("*") if p.is_file()] == []     # created files with nothing left go too
    record = generator.read_record()
    assert record["projects"]["gamma"] == {"edit_tools": []}
    assert record["active"]["project"] == "gamma" and record["active"]["manifest"] is None
    assert record["active"]["files"] == {} and record["active"]["dirs"] == {}
    assert generator.check("gamma") == []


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
    assert generator.read_record()["active"]["settings_local"]["created"] is False
    _use(gen, "beta")
    assert _json(brain / ".claude/settings.local.json")["enabledMcpjsonServers"] == ["Mine", "BetaSrv"]
    assert generator.clear(gen["clear_setting"]) == []
    assert _json(brain / ".claude/settings.local.json") == settings
    assert _json(brain / ".mcp.json") == mcp
    assert generator.read_record()["active"] is None
    assert gen["calls"] == ["set", "set", "clear"]


def test_a_users_own_entry_of_a_generated_name_is_left_and_not_recorded(gen):
    brain = gen["brain"]
    (brain / ".claude").mkdir()
    (brain / ".claude/settings.local.json").write_text(json.dumps(
        {"enabledMcpjsonServers": ["WebTool"], "enabledPlugins": {"helper@market": False}}), encoding="utf-8")
    warnings = _use(gen, "alpha")
    assert "WARN plugin helper@market is disabled in .claude/settings.local.json; left as it is" in warnings
    local = generator.read_record()["active"]["settings_local"]
    assert local["enabledMcpjsonServers"] == ["LocalTool"] and local["enabledPlugins"] == []
    generator.clear(gen["clear_setting"])
    assert _json(brain / ".claude/settings.local.json") == {
        "enabledMcpjsonServers": ["WebTool"], "enabledPlugins": {"helper@market": False}}


def test_switch_removes_exactly_the_previous_projects_outputs(gen):
    brain = gen["brain"]
    (brain / ".claude/agents").mkdir(parents=True)
    (brain / ".claude/agents/implementer.md").write_text("---\nname: implementer\n---\n", encoding="utf-8")
    _use(gen, "alpha")
    _use(gen, "beta")
    files = sorted(p.relative_to(brain).as_posix() for p in brain.rglob("*") if p.is_file())
    assert files == [".claude/agents/beta--helper.md", ".claude/agents/implementer.md",
                     ".claude/settings.local.json", ".mcp.json"]
    assert _json(brain / ".mcp.json") == {"mcpServers": {"BetaSrv": {"type": "http",
                                                                       "url": "https://example.invalid/mcp"}}}
    assert generated.edit_tools("alpha") == {"mcp__WebTool__create_script", "mcp__WebTool__write_file"}
    assert generated.edit_tools("beta") == {"mcp__BetaSrv__do_thing"}
    record = generator.read_record()
    assert record["active"]["project"] == "beta"
    assert record["active"]["mcp_json"]["created"] is True      # still the generator's file
    generator.clear(gen["clear_setting"])
    assert sorted(p.relative_to(brain).as_posix() for p in brain.rglob("*") if p.is_file()) == \
        [".claude/agents/implementer.md"]
    assert generated.edit_tools("alpha") and generated.edit_tools("beta")      # kept across --clear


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
        Path(generated.GENERATED_JSON).write_text('{"version": 2, "projects": {}}', encoding="utf-8")
        return "database/generated.json is damaged (version 2)"
    if case == "record-outside-patterns":
        record = json.loads(Path(generated.GENERATED_JSON).read_text(encoding="utf-8"))
        record["active"]["files"][".claude/settings.json"] = "0" * 64
        Path(generated.GENERATED_JSON).write_text(json.dumps(record), encoding="utf-8")
        return "active.files names '.claude/settings.json', not a generated path"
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
def test_clear_refuses_a_damaged_record(gen, case):
    _use(gen, "beta")
    message = _break(case, gen)
    before = gen["snapshot"]()
    with pytest.raises(GeneratorError) as e:
        generator.clear(gen["clear_setting"])
    assert message in str(e.value)
    assert gen["snapshot"]() == before and gen["calls"] == ["set"]


def test_clear_with_no_record_only_clears_the_setting(gen):
    assert generator.clear(gen["clear_setting"]) == []
    assert gen["calls"] == ["clear"] and not Path(generated.GENERATED_JSON).exists()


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
    with pytest.raises(RuntimeError, match="locked"):
        generator.clear(boom)
    assert gen["snapshot"]() == before


@pytest.mark.parametrize("failure", ["write", "setting"])
def test_a_rollback_moves_the_previous_skill_folder_back(gen, monkeypatch, failure):
    """Rolled back from alpha, which has a procedure: its skill folder goes into
    the backup and must come back out of it."""
    _user_files(gen)
    _use(gen, "alpha")
    before = gen["snapshot"]()
    setting = gen["setting"]
    with monkeypatch.context() as m:
        if failure == "write":
            real, calls = generator._atomic_write, []

            def failing(path, data):
                calls.append(path)
                if len(calls) == 1:                  # beta's first output; the undo's writes go through
                    raise OSError("disk full")
                real(path, data)
            m.setattr(generator, "_atomic_write", failing)
        else:
            def setting():
                raise RuntimeError("config.json is locked")
        with pytest.raises((OSError, RuntimeError)):
            generator.use(gen["project"]("beta"), setting, gen["projects"]())
    assert gen["snapshot"]() == before
    assert (gen["brain"] / ".claude/skills/alpha--deploy/scripts/run.py").is_file()
    assert not list(gen["brain"].rglob("beta--*"))
    assert not (gen["brain"] / "database" / "generated-backup").exists()
    assert generator.check("alpha") == []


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
        generator.use(gen["project"]("beta"), boom, gen["projects"]())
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
    assert not list(gen["brain"].rglob("beta--*"))          # the steps that could run did
    assert generator.read_record()["active"]["project"] == "alpha"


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
    """F15: --clear, and a switch to a project with nothing for those files, do
    not read a user's .mcp.json or settings.local.json the record holds nothing in."""
    gen["write"]("gamma", "simplex.yaml", "version: 1\n")
    generator.use(gen["project"]("gamma"), gen["setting"], gen["projects"]())     # a record, no JSON entries
    (gen["brain"] / ".claude").mkdir(exist_ok=True)
    (gen["brain"] / ".mcp.json").write_text("{broken", encoding="utf-8")
    (gen["brain"] / ".claude/settings.local.json").write_text("[1]", encoding="utf-8")
    assert generator.use(gen["project"]("gamma"), gen["setting"], gen["projects"]()) == []
    assert generator.clear(gen["clear_setting"]) == []
    assert gen["calls"] == ["set", "set", "clear"]
    assert (gen["brain"] / ".mcp.json").read_text(encoding="utf-8") == "{broken"
    assert (gen["brain"] / ".claude/settings.local.json").read_text(encoding="utf-8") == "[1]"
    assert generator.read_record()["active"] is None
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
