"""The brain's roles under Hermes (SIMP-D1-249, SIMP-D1-309, SIMP-D1-319):
the role files in .hermes/agents/, .hermes/model_map.json + .hermes/model_map.local.json,
hermes_agents.py, scripts/hermes_roles.py, hermes_bridge/roles.py, and the `simplex`
delegation provider in hermes_bridge/delegation/.
"""
import importlib.util
import json
import re
import shutil
import sys
import types
from pathlib import Path

import pytest

import agent_guard

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "src" / "utils" / "agent_skills"
if str(SKILLS) not in sys.path:
    sys.path.insert(0, str(SKILLS))

import hermes_agents  # noqa: E402

BRIDGE = SKILLS / "hermes_bridge"
ROLES = {
    "implementer-s", "implementer-m", "implementer-l",
    "project-implementer-s", "project-implementer-m", "project-implementer-l",
    "code-reviewer-m", "code-reviewer-l", "rechecker", "verifier",
    "researcher", "scribe", "prototyper", "project-prototyper",
}
FRONT_KEYS = {"name", "description", "model", "provider", "reasoning_effort"}
EFFORTS = {"minimal", "low", "medium", "high"}  # Hermes's list less xhigh, max and ultra
CLAUDE_TOOL_RE = re.compile(
    r"\b(?:Read|Grep|Glob|Edit|Write|Bash|PowerShell|Agent|WebSearch|WebFetch|ToolSearch|"
    r"NotebookEdit|Skill)\b(?!-)"
)
MARK = "(Claude Code only)"
# Hermes's agent/delegation_provider.py ROUTE_KEYS (v0.22.7)
ROUTE_KEYS = frozenset({
    "model", "provider", "base_url", "api_key", "api_mode", "request_overrides",
    "reasoning_effort", "service_tier", "fallback_providers", "profile", "label",
})


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


roles = _load("hermes_roles_under_test", BRIDGE / "roles.py")
script = _load("hermes_roles_script_under_test", REPO / "scripts" / "hermes_roles.py")


class _RouteError(ValueError):
    pass


@pytest.fixture
def plugin(monkeypatch):
    """The plugin module, imported against a stub of Hermes's provider API."""
    api = types.ModuleType("agent.delegation_provider")
    api.ROUTE_KEYS = ROUTE_KEYS
    api.DelegationProvider = type("DelegationProvider", (), {})
    api.DelegationRouteError = _RouteError
    package = types.ModuleType("agent")
    package.delegation_provider = api
    monkeypatch.setitem(sys.modules, "agent", package)
    monkeypatch.setitem(sys.modules, "agent.delegation_provider", api)
    return _load("hermes_simplex_delegation_under_test", BRIDGE / "delegation" / "__init__.py")


@pytest.fixture
def repo_copy(tmp_path):
    shutil.copytree(REPO / ".hermes" / "agents", tmp_path / ".hermes" / "agents")
    return tmp_path


def _frontmatter(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---"
    return lines[1:lines.index("---", 1)]


def _write_hermes_map(root: Path, overrides=None, local=None):
    data = {
        "version": 1,
        "brain_roles": {
            "scribe": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"},
            "implementer-m": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
        },
        "project_default_rules": {
            "opus_or_fable_high": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "high"},
            "opus_or_fable_medium": {"provider": "google-ai-ultra", "model": "gemini-4-hydrogen", "reasoning_effort": "medium"},
            "sonnet_high": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "high"},
            "sonnet_medium": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
            "haiku_high": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "high"},
            "haiku_low": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"},
            "default": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"},
        },
    }
    if overrides:
        data.update(overrides)
    path = root / hermes_agents.MODEL_MAP_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if local is not None:
        (root / hermes_agents.LOCAL_MAP_REL).write_text(json.dumps(local, indent=2) + "\n", encoding="utf-8")
    return path


def _write_claude_agent(root: Path, name: str, fm: str, body: str = "\nBody text.\n") -> Path:
    path = root / hermes_agents.CLAUDE_AGENTS_REL / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{fm.strip()}\n---\n{body}", encoding="utf-8")
    return path


# ---------------------------------------------------------------- role files & model_map.json

def test_every_role_file_parses_and_has_a_body():
    assert set(roles.role_names(REPO)) == ROLES
    for name in ROLES:
        role = roles.load_role(REPO, name)
        assert role is not None, name
        assert role["name"] == name
        assert role["description"]
        assert len(role["body"]) > 200, name
        assert set(role) == FRONT_KEYS | {"body", "path"}, name


def test_no_role_names_a_claude_tool_in_its_frontmatter():
    for name in ROLES:
        lines = _frontmatter(REPO / ".hermes" / "agents" / f"{name}.md")
        keys = {line.partition(":")[0].strip() for line in lines}
        assert keys == FRONT_KEYS, name  # no `tools`, no `effort`
        assert not [line for line in lines if CLAUDE_TOOL_RE.search(line)], name


def test_the_claude_tool_search_finds_a_tool_list():
    """The search above is shown to find what it guards against."""
    assert CLAUDE_TOOL_RE.search("tools: Read, Grep, Edit")
    assert CLAUDE_TOOL_RE.search("description: uses the Agent tool")
    assert not CLAUDE_TOOL_RE.search("description: Read-only; Writes the change")


def test_bodies_name_hermes_tools_not_claude_ones():
    for name in ROLES:
        body = roles.load_role(REPO, name)["body"]
        for claude in (
            "`Agent`", "`Edit`", "`Write`", "`Bash`", "`PowerShell`",
            "Write tool", "Write-tool", "ToolSearch", "with Read;",
        ):
            assert claude not in body, (name, claude)
        assert set(re.findall(re.escape(MARK) + r"(.)", body)) <= {".", ")"}, name
    verifier = roles.load_role(REPO, "verifier")["body"]
    assert "Do not use `patch` or `delegate_task`. `NotebookEdit` is withheld too (Claude Code only)." in verifier
    assert "`delegate_task` is withheld so you cannot delegate" in verifier
    assert "write no other file with it, and write none through the shell" in verifier
    for name in ("code-reviewer-m", "code-reviewer-l", "rechecker"):
        body = roles.load_role(REPO, name)["body"]
        assert "with the write_file tool" in body
        assert "write no other file, with it, with `patch` or through the shell;" in body
    researcher = roles.load_role(REPO, "researcher")["body"]
    assert "Use `terminal` for the pixelbrowse runner alone" in researcher and "Your shell is for" not in researcher
    assert "`.hermes/skills/pixelbrowse/SKILL.md`" in researcher and "WebFetch" not in researcher
    assert "write no other file;" in researcher
    for name in ("project-implementer-s", "project-implementer-m", "project-implementer-l", "project-prototyper"):
        body = roles.load_role(REPO, name)["body"]
        assert "a section fenced `Claude Code only` is not either." in body
        assert "do not use them, even when Hermes offers them** (no `delegate_task`" in body


def test_brief_paths_point_at_the_hermes_skills():
    for name in ("implementer-s", "implementer-m", "implementer-l", "rechecker"):
        body = roles.load_role(REPO, name)["body"]
        assert ".claude/skills/" not in body
        assert "(written from `.hermes/skills/delegated-work/" in body
    for brief in ("implementer-brief.md", "re-review-brief.md"):
        assert (REPO / ".hermes" / "skills" / "delegated-work" / brief).is_file()


def test_repo_model_map_and_roles_match_gemini_4_tiers():
    model_map = hermes_agents.load_model_map(REPO, include_local=False)
    assert set(model_map["brain_roles"]) == ROLES
    assert set(script.ROLES) == ROLES
    for name in ROLES:
        role = roles.load_role(REPO, name)
        expected = model_map["brain_roles"][name]
        assert role["reasoning_effort"] in EFFORTS, name
        assert role["reasoning_effort"] == expected["reasoning_effort"], name
        assert role["model"] == expected["model"], name
        assert role["provider"] == expected["provider"], name
    assert model_map["brain_roles"]["code-reviewer-l"]["reasoning_effort"] == "medium"
    assert model_map["brain_roles"]["scribe"]["reasoning_effort"] == "low"
    assert model_map["brain_roles"]["implementer-l"]["model"] == "gemini-4-hydrogen"


def test_committed_role_files_match_disk_generator(capsys):
    res = hermes_agents.sync_brain_agents(REPO, check=True)
    assert res["missing"] == [], f"missing .hermes/agents files: {res['missing']}"
    assert res["drifted"] == [], f"drifted .hermes/agents files: {res['drifted']}"
    assert res["extra"] == [], f"extra .hermes/agents files: {res['extra']}"
    assert set(res["unchanged"]) == {f"{r}.md" for r in ROLES}
    assert script.main(["--check", "--repo", str(REPO)]) == 0, capsys.readouterr().err


def test_size_variants_share_one_body():
    """As tests/test_agent_definitions.py requires of .claude/agents/."""
    families = {}
    for name in ROLES:
        base, _, size = name.rpartition("-")
        if size in ("s", "m", "l"):
            families.setdefault(base, set()).add(roles.load_role(REPO, name)["body"])
    assert set(families) == {"implementer", "project-implementer", "code-reviewer"}
    assert all(len(bodies) == 1 for bodies in families.values()), families.keys()


def test_agent_guard_reads_the_role_files():
    model_map = hermes_agents.load_model_map(REPO, include_local=False)
    for name in ROLES:
        definition = agent_guard.parse_definition(REPO / ".hermes" / "agents" / f"{name}.md")
        assert definition["name"] == name
        assert definition["model"] == (model_map["brain_roles"][name]["model"] or None)
        assert definition["tools"] == []
        sized = agent_guard.size_variant(name, {**definition, "source": "project"})
        assert (sized is not None) == (name[-2:] in ("-s", "-m", "-l") or name == "rechecker"), name


# ---------------------------------------------------------------- model_map & hermes_agents.py

def test_load_model_map_merges_local_project_overrides_only(tmp_path):
    _write_hermes_map(
        tmp_path,
        local={
            "project_role_overrides": {
                "demo--builder-s": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"}
            },
            "project_default_rules": {
                "haiku_high": {"provider": "google-ai-ultra", "model": "gemini-4-neon", "reasoning_effort": "medium"}
            },
            "brain_roles": {
                "implementer-m": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"}
            },
        },
    )
    loaded = hermes_agents.load_model_map(tmp_path)
    assert loaded["project_role_overrides"]["demo--builder-s"]["model"] == "gemini-4-carbon"
    assert loaded["project_default_rules"]["haiku_high"]["model"] == "gemini-4-neon"
    # brain_roles in local override are ignored; brain roles stay committed
    assert loaded["brain_roles"]["implementer-m"]["model"] == "gemini-4-neon"


@pytest.mark.parametrize("bad_effort", ["xhigh", "max", "ultra", "bogus", None])
def test_load_model_map_rejects_forbidden_or_invalid_reasoning_effort(tmp_path, bad_effort):
    _write_hermes_map(
        tmp_path,
        overrides={
            "brain_roles": {
                "scribe": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": bad_effort}
            }
        },
    )
    with pytest.raises(hermes_agents.HermesModelMapError, match="reasoning_effort"):
        hermes_agents.load_model_map(tmp_path)


def test_load_model_map_rejects_malformed_json_and_missing_sections(tmp_path):
    path = tmp_path / hermes_agents.MODEL_MAP_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(hermes_agents.HermesModelMapError, match="invalid JSON"):
        hermes_agents.load_model_map(tmp_path)

    _write_hermes_map(tmp_path, overrides={"brain_roles": None})
    with pytest.raises(hermes_agents.HermesModelMapError, match="brain_roles"):
        hermes_agents.load_model_map(tmp_path)


def test_render_brain_role_rejects_missing_mapping(tmp_path):
    _write_hermes_map(tmp_path)
    _write_claude_agent(tmp_path, "verifier", "name: verifier\ndescription: Verify.\n")
    model_map = hermes_agents.load_model_map(tmp_path)
    with pytest.raises(hermes_agents.HermesModelMapError, match="missing brain role mapping"):
        hermes_agents.render_brain_role(tmp_path, "verifier", model_map)


def test_render_from_claude_bytes_project_role_rewrites_tools_and_preserves_colon_desc(tmp_path):
    _write_hermes_map(tmp_path)
    model_map = hermes_agents.load_model_map(tmp_path)
    raw = (
        "---\n"
        "name: demo--worker-l\n"
        "description: Skips tests on purpose: handled later.\n"
        "tools: Read, Edit, Bash, WebFetch\n"
        "model: opus\n"
        "effort: high\n"
        "---\n\n"
        "Use `Read`, `Edit`, `Bash`, `WebFetch` and `.claude/skills/foo/SKILL.md`.\n"
    ).encode("utf-8")
    out = hermes_agents.render_from_claude_bytes(raw, model_map, is_project=True, label="demo--worker-l.md")
    assert out is not None
    text = out.decode("utf-8")
    assert 'description: "Skips tests on purpose: handled later."' in text
    assert "model: gemini-4-hydrogen" in text
    assert "provider: google-ai-ultra" in text
    assert "reasoning_effort: high" in text
    assert "tools:" not in text.split("\n---\n", 1)[0]
    assert "Use `read_file`, `patch`, `terminal`, `web_extract` and `.hermes/skills/foo/SKILL.md`." in text


def test_sync_and_check_disk_based_and_ignore_project_roles(tmp_path, capsys):
    _write_hermes_map(tmp_path)
    _write_claude_agent(
        tmp_path,
        "scribe",
        "name: scribe\ndescription: Mechanical work: records\ntools: Read, Write, Bash\nmodel: haiku\neffort: high",
        "\nRead the file (open it with Read; you have no Skill tool) with the Write tool.\n",
    )
    _write_claude_agent(
        tmp_path,
        "implementer-m",
        "name: implementer-m\ndescription: Builder.\ntools: Read, Edit\nmodel: sonnet\neffort: medium",
        "\nBuild it.\n",
    )
    _write_claude_agent(
        tmp_path,
        "demo--worker",
        "name: demo--worker\ndescription: Project worker.\n",
    )
    hermes_dir = tmp_path / hermes_agents.HERMES_AGENTS_REL
    hermes_dir.mkdir(parents=True)
    (hermes_dir / "stale-brain.md").write_text("stale\n", encoding="utf-8")
    (hermes_dir / "demo--worker.md").write_text("project-owned\n", encoding="utf-8")

    # --check fails before sync and writes nothing
    assert script.main(["--check", "--repo", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "HERMES MISSING (2): implementer-m.md, scribe.md" in err
    assert "HERMES EXTRA (1): stale-brain.md" in err
    assert (hermes_dir / "stale-brain.md").is_file()

    # --write writes scribe + implementer-m, removes stale-brain, leaves demo--worker alone
    assert script.main(["--write", "--repo", str(tmp_path)]) == 0
    assert (hermes_dir / "scribe.md").is_file()
    assert (hermes_dir / "implementer-m.md").is_file()
    assert not (hermes_dir / "stale-brain.md").exists()
    assert (hermes_dir / "demo--worker.md").read_text(encoding="utf-8") == "project-owned\n"

    scribe_text = (hermes_dir / "scribe.md").read_text(encoding="utf-8")
    assert scribe_text == (
        '---\nname: scribe\ndescription: "Mechanical work: records"\n'
        "model: gemini-4-carbon\nprovider: google-ai-ultra\nreasoning_effort: low\n---\n\n"
        "Read the file (open it with read_file; you have no Skill tool (Claude Code only)) "
        "with the write_file tool.\n"
    )

    assert script.main(["--check", "--repo", str(tmp_path)]) == 0
    (hermes_dir / "scribe.md").write_text(scribe_text + "hand edit\n", encoding="utf-8")
    capsys.readouterr()
    assert script.main(["--check", "--repo", str(tmp_path)]) == 1
    assert "HERMES DRIFTED (1): scribe.md" in capsys.readouterr().err


@pytest.mark.parametrize("body, error", [
    ("A body that lost the sentence.\n", "no longer has, exactly once: (open it with Read; you have no Skill tool)"),
    ("(open it with Read; you have no Skill tool) and `Bash`.\n", "Claude Code tool names left in the body: `Bash`"),
])
def test_generator_stops_on_changed_claude_text(tmp_path, capsys, body, error):
    _write_hermes_map(
        tmp_path,
        overrides={"brain_roles": {"scribe": {"provider": "google-ai-ultra", "model": "gemini-4-carbon", "reasoning_effort": "low"}}},
    )
    _write_claude_agent(tmp_path, "scribe", "name: scribe\ndescription: Scribe.", "\n" + body)
    with pytest.raises(hermes_agents.HermesModelMapError, match=re.escape(error)):
        hermes_agents.sync_brain_agents(tmp_path, roles=("scribe",))
    assert script.main(["--check", "--repo", str(tmp_path)]) == 1
    assert error in capsys.readouterr().err


def test_scripts_hermes_roles_has_no_git_show_or_branch_sync_refs():
    text = (REPO / "scripts" / "hermes_roles.py").read_text(encoding="utf-8")
    assert "git show" not in text
    assert "develop-hermesTUI" not in text


# ---------------------------------------------------------------- loader

@pytest.mark.parametrize("name", ["../agents/scribe", "Scribe", "scribe.md", "", None, "no-such-role"])
def test_load_role_refuses_what_is_not_a_role(name):
    assert roles.load_role(REPO, name) is None


def test_role_names_missing_folder(tmp_path):
    assert roles.role_names(tmp_path) == []


def test_project_generated_role_names(repo_copy):
    """A project's generated role is named `<project>--<name>` (project_relay/generator.py)."""
    agents = repo_copy / ".hermes" / "agents"
    for stem in ("cad--implementer-m", "my_project--tester"):
        (agents / f"{stem}.md").write_text(
            f"---\nname: {stem}\nreasoning_effort: low\n---\nbody\n",
            encoding="utf-8",
        )
    (agents / ".hidden.md").write_text("---\nname: x\n---\nbody\n", encoding="utf-8")
    names = roles.role_names(repo_copy)
    assert {"cad--implementer-m", "my_project--tester"} <= set(names) and ".hidden" not in names
    role = roles.load_role(repo_copy, "cad--implementer-m")
    assert role["reasoning_effort"] == "low" and role["body"] == "body"


@pytest.mark.parametrize("content", [
    b"\xff\xfe not utf-8",
    b"no frontmatter at all\n",
    b"---\nname: scribe\ndescription: a: b: c\n---\nbody\n",
    b"---\nname: verifier\n---\nbody\n",
    b"---\nname: scribe\nmodel: [a, b]\n---\nbody\n",
])
def test_load_role_unreadable(repo_copy, content):
    (repo_copy / ".hermes" / "agents" / "scribe.md").write_bytes(content)
    assert roles.load_role(repo_copy, "scribe") is None
    assert roles.load_role(repo_copy, "verifier") is not None


# ---------------------------------------------------------------- plugin

def test_plugin_finds_this_checkout(plugin):
    assert plugin.REPO_ROOT == REPO
    seen = []
    plugin.register(types.SimpleNamespace(register_delegation_provider=seen.append))
    assert [p.name for p in seen] == ["simplex"]


def test_task_parameters_enum_is_the_role_files(plugin):
    params = plugin.SimplexDelegationProvider().task_parameters({})
    assert list(params) == ["agent"]
    found = sorted(p.stem for p in (REPO / ".hermes" / "agents").glob("*.md"))
    assert params["agent"]["enum"] == found == sorted(ROLES)
    assert params["agent"]["type"] == "string"
    assert params["agent"]["description"] == "the brain role that runs this task (.hermes/agents/<role>.md)"


def test_task_parameters_without_roles(plugin, tmp_path):
    provider = plugin.SimplexDelegationProvider()
    provider.repo = tmp_path
    assert provider.task_parameters({}) == {}


CONFIG = {
    "model": "main-model", "provider": "main-provider", "reasoning_effort": "medium",
    "service_tier": "fast", "max_concurrent_children": 3,
}
DEFAULT_ROUTE = {k: v for k, v in CONFIG.items() if k != "service_tier"}


def test_route_no_agent_is_the_default_route(plugin):
    route = plugin.SimplexDelegationProvider().route_task({"goal": "g", "context": None, "index": 0}, CONFIG)
    assert route == DEFAULT_ROUTE


def test_route_known_role_uses_its_configured_route(plugin):
    model_map = hermes_agents.load_model_map(REPO, include_local=False)
    expected = model_map["brain_roles"]["code-reviewer-l"]
    route = plugin.SimplexDelegationProvider().route_task({"goal": "g", "agent": "code-reviewer-l"}, CONFIG)
    assert route == {
        **DEFAULT_ROUTE,
        "model": expected["model"],
        "provider": expected["provider"],
        "reasoning_effort": expected["reasoning_effort"],
    }


def test_route_known_role_with_empty_model_keeps_default(plugin, repo_copy):
    path = repo_copy / ".hermes" / "agents" / "code-reviewer-l.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(re.sub(r"\nmodel:.*\nprovider:.*\n", "\nmodel:\nprovider:\n", text, count=1), encoding="utf-8")
    provider = plugin.SimplexDelegationProvider()
    provider.repo = repo_copy
    route = provider.route_task({"goal": "g", "agent": "code-reviewer-l"}, CONFIG)
    assert route == {**DEFAULT_ROUTE, "reasoning_effort": "medium"}


def _role_with_model(repo_copy, plugin):
    path = repo_copy / ".hermes" / "agents" / "implementer-m.md"
    text = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r"\nmodel:.*\nprovider:.*\n", "\nmodel: role-model\nprovider: role-provider\n", text, count=1
    )
    assert count == 1
    path.write_text(updated, encoding="utf-8")
    provider = plugin.SimplexDelegationProvider()
    provider.repo = repo_copy
    return provider


def test_route_role_with_a_model(plugin, repo_copy):
    route = _role_with_model(repo_copy, plugin).route_task({"goal": "g", "agent": "implementer-m"}, CONFIG)
    assert route == {**DEFAULT_ROUTE, "model": "role-model", "provider": "role-provider", "reasoning_effort": "medium"}


def test_route_overlays_only_route_keys(plugin, repo_copy, monkeypatch):
    """A role key Hermes's ROUTE_KEYS does not list is never laid over the route."""
    monkeypatch.setattr(plugin, "ROUTE_KEYS", frozenset({"model", "reasoning_effort"}))
    route = _role_with_model(repo_copy, plugin).route_task({"goal": "g", "agent": "implementer-m"}, CONFIG)
    assert route == {**DEFAULT_ROUTE, "model": "role-model", "reasoning_effort": "medium"}


def test_route_role_provider_keeps_the_delegation_base_url(plugin, repo_copy):
    config = {**CONFIG, "base_url": "http://127.0.0.1:9/v1", "api_key": "k", "api_mode": "chat"}
    route = _role_with_model(repo_copy, plugin).route_task({"goal": "g", "agent": "implementer-m"}, config)
    assert route["provider"] == "role-provider" and route["model"] == "role-model"
    assert (route["base_url"], route["api_key"], route["api_mode"]) == ("http://127.0.0.1:9/v1", "k", "chat")


def test_route_unknown_role_is_refused(plugin):
    with pytest.raises(_RouteError) as exc:
        plugin.SimplexDelegationProvider().route_task({"goal": "g", "agent": "implementer-xl"}, CONFIG)
    message = str(exc.value)
    assert "'implementer-xl'" in message
    assert all(name in message for name in ROLES)


def test_route_unreadable_role_is_refused(plugin, repo_copy):
    (repo_copy / ".hermes" / "agents" / "scribe.md").write_bytes(b"\xff\xfe not utf-8")
    provider = plugin.SimplexDelegationProvider()
    provider.repo = repo_copy
    with pytest.raises(_RouteError) as exc:
        provider.route_task({"goal": "g", "agent": "scribe"}, CONFIG)
    valid = exc.value.args[0].split("one of: ", 1)[1].rstrip(".")
    assert "scribe" not in valid.split(", ")
    assert "verifier" in valid.split(", ")
