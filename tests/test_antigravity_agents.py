"""Antigravity custom subagent generator and sync tests (SIMP-D2-272).

Covers `.agents/model_map.json`, `antigravity_agents.py`, `simplex agents sync`,
and guards that the committed `.agents/agents/*.md` brain definitions never drift
from `.claude/agents/*.md` + `.agents/model_map.json` and carry only valid
Antigravity tiers and native tool names.
"""

import json
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills"))

import antigravity_agents as agy  # noqa: E402


def _write_map(root: Path, overrides=None, local=None):
    data = {
        "version": 1,
        "brain_roles": {
            "implementer-l": "inherit",
            "implementer-m": "flash",
            "implementer-s": "flash_lite",
            "neo": "inherit",
            "skipped-role": "skip",
        },
        "project_default_rules": {
            "opus_or_fable_high": "inherit",
            "opus_or_fable_medium": "inherit",
            "haiku_high": "flash_lite",
            "haiku_low": "flash_lite",
        },
        "tool_map": {
            "Read": ["read_file"],
            "Glob": ["read_file"],
            "Grep": ["read_file"],
            "Edit": ["edit_file"],
            "Write": ["write_file"],
            "Bash": ["run_command", "manage_task"],
            "PowerShell": ["run_command", "manage_task"],
            "WebSearch": ["search_web"],
            "ToolSearch": [],
        },
        "mcp_tools": ["call_mcp_tool", "list_resources", "read_resource"],
        "all_tools": [
            "read_file",
            "edit_file",
            "write_file",
            "run_command",
            "manage_task",
            "search_web",
            "call_mcp_tool",
            "list_resources",
            "read_resource",
        ],
    }
    if overrides:
        data.update(overrides)
    path = root / agy.MODEL_MAP_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if local is not None:
        (root / agy.LOCAL_MODEL_MAP_REL).write_text(json.dumps(local, indent=2) + "\n", encoding="utf-8")
    return path


def _write_claude_agent(root: Path, name: str, fm: str, body: str = "\nBody text.\n") -> Path:
    path = root / agy.CLAUDE_AGENTS_REL / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{fm.strip()}\n---\n{body}", encoding="utf-8")
    return path


def test_load_model_map_merges_local_project_overrides_only(tmp_path):
    _write_map(
        tmp_path,
        local={
            "project_role_overrides": {"demo--builder-s": "flash"},
            "project_default_rules": {"haiku_high": "flash"},
            "brain_roles": {"implementer-l": "flash_lite"},  # ignored: brain roles stay committed
        },
    )
    loaded = agy.load_model_map(tmp_path)
    assert loaded["project_role_overrides"]["demo--builder-s"] == "flash"
    assert loaded["project_default_rules"]["haiku_high"] == "flash"
    assert loaded["brain_roles"]["implementer-l"] == "inherit"


def test_load_model_map_rejects_invalid_tier(tmp_path):
    _write_map(tmp_path, overrides={"brain_roles": {"implementer-l": "gemini-4-neon-high"}})
    with pytest.raises(agy.ModelMapError, match="invalid tier"):
        agy.load_model_map(tmp_path)


def test_load_model_map_rejects_unknown_native_tool(tmp_path):
    _write_map(tmp_path, overrides={"tool_map": {"Read": ["bogus_tool"]}})
    with pytest.raises(agy.ModelMapError, match="unknown Antigravity native tool"):
        agy.load_model_map(tmp_path)


def test_load_model_map_rejects_unknown_project_default_rule_key(tmp_path):
    _write_map(
        tmp_path,
        overrides={
            "project_default_rules": {
                "opus_or_fable_high": "inherit",
                "opus_or_fable_medium": "inherit",
                "haiku_high": "flash_lite",
                "haiku_low": "flash_lite",
                "bogus_key": "flash",
            }
        },
    )
    with pytest.raises(agy.ModelMapError, match="unknown key"):
        agy.load_model_map(tmp_path)


def test_plan_brain_agents_ignores_broken_local_override_file(tmp_path):
    _write_map(tmp_path)
    (tmp_path / agy.LOCAL_MODEL_MAP_REL).write_text("{broken json", encoding="utf-8")
    _write_claude_agent(
        tmp_path,
        "implementer-m",
        "name: implementer-m\ndescription: M builder.\ntools: Read\nmodel: opus\neffort: medium",
    )
    planned = agy.plan_brain_agents(tmp_path)
    assert list(planned) == ["implementer-m.md"]


def test_explicit_empty_tools_and_invalid_utf8(tmp_path):
    _write_map(tmp_path)
    model_map = agy.load_model_map(tmp_path)
    assert agy.map_tools([], model_map) == ["send_message"]
    with pytest.raises(agy.ModelMapError, match="not valid UTF-8"):
        agy.render_from_claude_bytes(b"\xff\xfe", model_map, label="bad.md")


def test_render_maps_tools_mcp_omitted_and_unquoted_colon_description(tmp_path):
    _write_map(tmp_path)
    model_map = agy.load_model_map(tmp_path)

    # Description with `: ` (invalid strict YAML, valid Claude frontmatter) + MCP + ToolSearch
    raw = (
        "---\n"
        "name: demo--worker-l\n"
        "description: Skips tests on purpose: handled later.\n"
        "tools: Read, Grep, Edit, Bash, PowerShell, ToolSearch, mcp__Engine__run\n"
        "model: opus\n"
        "effort: high\n"
        "---\n\n"
        "Exact body.\n"
    ).encode("utf-8")
    out = agy.render_from_claude_bytes(raw, model_map, is_project=True, label="demo--worker-l.md")
    assert out is not None
    text = out.decode("utf-8")
    head, body = text.split("\n---\n", 1)
    meta = yaml.safe_load(head.removeprefix("---\n"))
    assert meta["name"] == "demo--worker-l"
    assert meta["description"] == "Skips tests on purpose: handled later."
    assert meta["subagent"] is True
    assert meta["mainAgent"] is False
    assert meta["model"] == "inherit"
    assert "effort" not in meta
    assert meta["tools"] == [
        "read_file",
        "edit_file",
        "run_command",
        "manage_task",
        "call_mcp_tool",
        "list_resources",
        "read_resource",
        "send_message",
    ]
    assert body == "\nExact body.\n"

    # Omitted tools (like neo.md) -> full native all_tools + send_message
    neo_raw = (
        "---\nname: neo\ndescription: Full specialist.\nmodel: claude-fable-5-2\neffort: high\n---\n\nNeo body.\n"
    ).encode("utf-8")
    neo_out = agy.render_from_claude_bytes(neo_raw, model_map, is_project=False, label="neo.md")
    neo_meta = yaml.safe_load(neo_out.decode("utf-8").split("\n---\n", 1)[0].removeprefix("---\n"))
    assert set(model_map["all_tools"]) <= set(neo_meta["tools"])
    assert "send_message" in neo_meta["tools"]


def test_render_returns_none_for_skip_tier(tmp_path):
    _write_map(tmp_path)
    model_map = agy.load_model_map(tmp_path)
    raw = b"---\nname: skipped-role\ndescription: Skip me.\nmodel: haiku\neffort: low\n---\n\nBody.\n"
    assert agy.render_from_claude_bytes(raw, model_map, is_project=False) is None


def test_sync_and_check_ignore_project_files_and_remove_stale_brain_files(tmp_path):
    _write_map(tmp_path)
    _write_claude_agent(
        tmp_path,
        "implementer-m",
        "name: implementer-m\ndescription: M builder.\ntools: Read, Edit\nmodel: opus\neffort: medium",
    )
    _write_claude_agent(
        tmp_path,
        "skipped-role",
        "name: skipped-role\ndescription: Skipped.\ntools: Read\nmodel: haiku\neffort: low",
    )
    _write_claude_agent(
        tmp_path,
        "demo--worker",
        "name: demo--worker\ndescription: Project worker.\ntools: Read\nmodel: opus\neffort: high",
    )
    agy_dir = tmp_path / agy.AGY_AGENTS_REL
    agy_dir.mkdir(parents=True)
    (agy_dir / "stale-brain.md").write_text("stale", encoding="utf-8")
    (agy_dir / "demo--worker.md").write_text("project-owned", encoding="utf-8")

    # --check fails before sync
    assert agy.main(["--check", "--repo", str(tmp_path)]) == 1
    # sync writes implementer-m, removes stale-brain, skips skipped-role, leaves demo--worker alone
    assert agy.main(["--repo", str(tmp_path)]) == 0
    assert (agy_dir / "implementer-m.md").is_file()
    assert not (agy_dir / "stale-brain.md").exists()
    assert not (agy_dir / "skipped-role.md").exists()
    assert (agy_dir / "demo--worker.md").read_text(encoding="utf-8") == "project-owned"
    # --check passes after sync
    assert agy.main(["--check", "--repo", str(tmp_path)]) == 0


def test_repo_antigravity_brain_agents_are_in_sync_and_valid():
    """CI guard: committed .agents/agents/*.md match .claude/agents/*.md + .agents/model_map.json,
    parse as strict YAML, pin every committed brain role and project default rule to an exact
    non-Hydrogen Antigravity model (omitting frontmatter `model:` and tagging `description`),
    use only native tool names, and never use `pro`, `(Max)`, legacy tiers, or unauthorized `(XHigh)`."""
    res = agy.sync_brain_agents(REPO, check=True)
    assert res["missing"] == [], f"missing .agents/agents files: {res['missing']} (run: simplex agents sync)"
    assert res["drifted"] == [], f"drifted .agents/agents files: {res['drifted']} (run: simplex agents sync)"
    assert res["extra"] == [], f"extra .agents/agents files: {res['extra']} (run: simplex agents sync)"
    assert len(res["unchanged"]) >= 1

    model_map = agy.load_model_map(REPO, include_local=False)
    for section_name in ("brain_roles", "project_default_rules"):
        for key, value in model_map[section_name].items():
            assert agy.is_exact_model(value), f"{section_name}.{key}: must be an exact model, got {value!r}"
            assert value not in agy.ALLOWED_TIERS, f"{section_name}.{key}: legacy tier {value!r} forbidden"
            assert "Hydrogen" not in value, f"{section_name}.{key}: Hydrogen model {value!r} forbidden"
            assert "(Max)" not in value, f"{section_name}.{key}: (Max) forbidden"
            if value in agy.XHIGH_EXACT_MODELS:
                assert section_name == "brain_roles" and key in agy.XHIGH_ALLOWED_BRAIN_ROLES, (
                    f"{section_name}.{key}: unauthorized XHigh"
                )

    agy_dir = REPO / agy.AGY_AGENTS_REL
    for name in res["unchanged"]:
        text = (agy_dir / name).read_text(encoding="utf-8")
        assert not text.startswith("\ufeff"), f"{name}: UTF-8 BOM breaks frontmatter"
        head = text.split("\n---\n", 1)[0].removeprefix("---\n")
        meta = yaml.safe_load(head)
        role = Path(name).stem
        assert meta["name"] == role
        assert meta["subagent"] is True
        assert meta["mainAgent"] is False
        assert role in model_map["brain_roles"], f"{name}: missing brain_roles entry"
        pinned = model_map["brain_roles"][role]
        assert agy.is_exact_model(pinned)
        assert "model" not in meta, f"{name}: exact-pinned role must omit frontmatter model:"
        assert meta["description"].endswith(f"[Antigravity Model: {pinned}]")
        assert "effort" not in meta
        assert isinstance(meta["tools"], list) and meta["tools"]
        assert set(meta["tools"]) <= agy.VALID_NATIVE_TOOLS


def test_render_exact_display_model_omits_frontmatter_and_tags_description(tmp_path):
    _write_map(
        tmp_path,
        overrides={
            "brain_roles": {
                "implementer-m": "Gemini Helium (High)",
                "neo": "Gemini Neon (XHigh)",
            }
        },
    )
    model_map = agy.load_model_map(tmp_path)
    raw = (
        "---\n"
        "name: implementer-m\n"
        "description: M builder: handles pieces.\n"
        "tools: Read, Edit\n"
        "model: opus\n"
        "effort: medium\n"
        "---\n\nBody.\n"
    ).encode("utf-8")
    out = agy.render_from_claude_bytes(raw, model_map, is_project=False, label="implementer-m.md")
    assert out is not None
    head = out.decode("utf-8").split("\n---\n", 1)[0].removeprefix("---\n")
    assert "\nmodel:" not in f"\n{head}"
    meta = yaml.safe_load(head)
    assert meta["description"] == "M builder: handles pieces. [Antigravity Model: Gemini Helium (High)]"
    assert "model" not in meta

    # Already tagged description is not double-appended
    already_tagged = (
        "---\n"
        "name: implementer-m\n"
        "description: M builder. [Antigravity Model: Gemini Helium (High)]\n"
        "tools: Read\n"
        "model: opus\n"
        "effort: medium\n"
        "---\n\nBody.\n"
    ).encode("utf-8")
    out2 = agy.render_from_claude_bytes(already_tagged, model_map, is_project=False, label="implementer-m.md")
    assert out2 is not None
    meta2 = yaml.safe_load(out2.decode("utf-8").split("\n---\n", 1)[0].removeprefix("---\n"))
    assert meta2["description"].count("[Antigravity Model:") == 1


def test_load_model_map_exact_models_and_xhigh_restrictions(tmp_path):
    _write_map(
        tmp_path,
        overrides={
            "brain_roles": {
                "implementer-l": "Gemini Neon (High)",
                "implementer-m": "Gemini Helium (High)",
                "code-reviewer-l": "Gemini Neon (Medium)",
                "neo": "Gemini Neon (XHigh)",
                "agent-smith": "Gemini Neon (XHigh)",
                "neo-low": "Gemini Neon (Low)",
                "scribe": "Gemini Carbon (Medium)",
            },
            "project_default_rules": {
                "opus_or_fable_high": "Gemini Neon (High)",
                "opus_or_fable_medium": "Gemini Neon (Medium)",
                "haiku_high": "Gemini Helium (High)",
                "haiku_low": "Gemini Helium (High)",
            },
        },
    )
    loaded = agy.load_model_map(tmp_path)
    assert loaded["brain_roles"]["neo"] == "Gemini Neon (XHigh)"
    assert loaded["brain_roles"]["agent-smith"] == "Gemini Neon (XHigh)"
    assert loaded["brain_roles"]["implementer-m"] == "Gemini Helium (High)"

    # XHigh rejected on any other brain role
    _write_map(tmp_path, overrides={"brain_roles": {"implementer-l": "Gemini Neon (XHigh)"}})
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    # Non-Neon XHigh rejected even on neo
    _write_map(tmp_path, overrides={"brain_roles": {"neo": "Gemini Helium (XHigh)"}})
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    # Max rejected everywhere
    _write_map(tmp_path, overrides={"brain_roles": {"neo": "Gemini Neon (Max)"}})
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    # XHigh rejected in project_default_rules
    _write_map(
        tmp_path,
        overrides={
            "project_default_rules": {
                "opus_or_fable_high": "Gemini Neon (XHigh)",
                "opus_or_fable_medium": "Gemini Neon (Medium)",
                "haiku_high": "Gemini Helium (High)",
                "haiku_low": "Gemini Helium (High)",
            }
        },
    )
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    # XHigh rejected in project_role_overrides (both committed and local)
    _write_map(tmp_path, overrides={"project_role_overrides": {"demo--builder": "Gemini Neon (XHigh)"}})
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    _write_map(tmp_path, local={"project_role_overrides": {"demo--builder": "Gemini Neon (XHigh)"}})
    with pytest.raises(agy.ModelMapError, match="not allowed"):
        agy.load_model_map(tmp_path)

    # Invalid raw model slug rejected
    _write_map(tmp_path, overrides={"brain_roles": {"implementer-l": "gemini-4-neon-high"}})
    with pytest.raises(agy.ModelMapError, match="invalid tier"):
        agy.load_model_map(tmp_path)


def test_expected_invoke_model_brain_project_and_fallbacks(tmp_path):
    assert agy.expected_invoke_model("implementer-m", tmp_path) is None  # missing model_map.json -> None

    _write_map(
        tmp_path,
        overrides={
            "brain_roles": {
                "implementer-m": "Gemini Helium (High)",
                "legacy-role": "flash",
                "skipped-role": "skip",
            },
            "project_default_rules": {
                "opus_or_fable_high": "Gemini Neon (High)",
                "opus_or_fable_medium": "Gemini Neon (Medium)",
                "haiku_high": "Gemini Helium (High)",
                "haiku_low": "Gemini Helium (High)",
            },
            "project_role_overrides": {
                "demo--pinned": "Gemini Carbon (High)",
            },
        },
        local={
            "project_role_overrides": {
                "demo--local": "Gemini Helium (Medium)",
            },
        },
    )
    _write_claude_agent(
        tmp_path,
        "demo--builder",
        "name: demo--builder\ndescription: Project builder.\nmodel: opus\neffort: high",
    )

    assert agy.expected_invoke_model("", tmp_path) is None
    assert agy.expected_invoke_model("implementer-m", tmp_path) == "Gemini Helium (High)"
    assert agy.expected_invoke_model("legacy-role", tmp_path) is None
    assert agy.expected_invoke_model("skipped-role", tmp_path) is None
    assert agy.expected_invoke_model("browser", tmp_path) is None
    assert agy.expected_invoke_model("demo--builder", tmp_path) == "Gemini Neon (High)"
    assert agy.expected_invoke_model("demo--pinned", tmp_path) == "Gemini Carbon (High)"
    assert agy.expected_invoke_model("demo--local", tmp_path) == "Gemini Helium (Medium)"
    assert agy.expected_invoke_model("demo--missing", tmp_path) is None

    # Broken local model_map.local.json: brain role still resolves; project role falls back safely
    (tmp_path / agy.LOCAL_MODEL_MAP_REL).write_text("{broken json", encoding="utf-8")
    assert agy.expected_invoke_model("implementer-m", tmp_path) == "Gemini Helium (High)"
    assert agy.expected_invoke_model("demo--builder", tmp_path) == "Gemini Neon (High)"
    assert agy.expected_invoke_model("demo--pinned", tmp_path) == "Gemini Carbon (High)"
    assert agy.expected_invoke_model("demo--local", tmp_path) is None


def test_overflow_rules_skipped_when_agents_md_fits_under_cap(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# Small\n\n## Section 1\nshort\n", encoding="utf-8")
    assert agy.plan_agents_overflow_rules(tmp_path) == {}
    # Sync removes stale overflow files but keeps custom rules untouched
    rules_dir = tmp_path / agy.AGY_RULES_REL
    rules_dir.mkdir(parents=True)
    (rules_dir / "agents-overflow.md").write_text("stale", encoding="utf-8")
    (rules_dir / "custom.md").write_text("user rule", encoding="utf-8")
    res = agy.sync_agents_overflow_rules(tmp_path)
    assert res["removed"] == ["agents-overflow.md"]
    assert not (rules_dir / "agents-overflow.md").exists()
    assert (rules_dir / "custom.md").read_text(encoding="utf-8") == "user rule"


def test_overflow_rules_chunk_multi_part_and_stay_under_24kb(tmp_path):
    # Construct a ~50 KB AGENTS.md across 4 H2 sections so the overflow tail (~35 KB) splits into 2 chunks
    sec1 = "## First\n" + ("alpha line of text\n" * 650)
    sec2 = "## Second\n" + ("beta line of text\n" * 650)
    sec3 = "## Third\n" + ("gamma line of text\n" * 650)
    sec4 = "## Tail\n" + ("delta line of text\n" * 650) + "FINAL_SENTINEL_LINE\n"
    (tmp_path / "AGENTS.md").write_text("# Header\n\n" + sec1 + sec2 + sec3 + sec4, encoding="utf-8")
    planned = agy.plan_agents_overflow_rules(tmp_path)
    assert len(planned) >= 2
    for name, raw in planned.items():
        assert name.startswith("agents-overflow-") and name.endswith(".md")
        assert len(raw) <= agy.AGY_RULE_MAX_BYTES
        # Worst-case CRLF byte count must also stay under 24,000 B
        text = raw.decode("utf-8")
        assert len(raw) + text.count("\n") <= agy.AGY_RULE_MAX_BYTES
        assert "trigger: always_on" in text
    assert any("FINAL_SENTINEL_LINE" in raw.decode("utf-8") for raw in planned.values())


def test_repo_agents_overflow_rules_in_sync_and_cover_tail():
    """CI guard (SIMP-D2-277): committed .agents/rules/agents-overflow*.md stay in sync
    with AGENTS.md, stay under Antigravity's 24,000-byte cap (even with CRLF), and carry
    the final sections that AGENTS.md truncation drops."""
    res = agy.sync_agents_overflow_rules(REPO, check=True)
    assert res["missing"] == [], f"missing overflow rules: {res['missing']} (run: simplex agents sync)"
    assert res["drifted"] == [], f"drifted overflow rules: {res['drifted']} (run: simplex agents sync)"
    assert res["extra"] == [], f"extra overflow rules: {res['extra']} (run: simplex agents sync)"
    rules_dir = REPO / agy.AGY_RULES_REL
    combined = ""
    for name in res["unchanged"]:
        raw = (rules_dir / name).read_bytes()
        text = raw.decode("utf-8")
        assert len(raw) <= agy.AGY_RULE_MAX_BYTES, f"{name}: exceeds {agy.AGY_RULE_MAX_BYTES} B"
        assert len(raw) + text.count("\n") <= agy.AGY_RULE_MAX_BYTES, f"{name}: exceeds cap with CRLF"
        assert text.startswith("---\ntrigger: always_on\n")
        combined += text
    for required in ("## Conversation History", "## Response Summary", "## Git Maintenance", "## Guardrails"):
        assert required in combined, f"overflow rules missing {required!r}"


def test_repo_antigravity_skills_config_points_to_claude_skills():
    """CI guard (SIMP-D2-278): .agents/skills.json exposes .claude/skills to Antigravity CLI."""
    cfg_path = REPO / ".agents" / "skills.json"
    assert cfg_path.is_file(), ".agents/skills.json missing"
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    entries = data.get("entries")
    assert isinstance(entries, list) and any(
        isinstance(e, dict) and e.get("path") == ".claude/skills" for e in entries
    ), ".agents/skills.json must declare entry path '.claude/skills'"
    assert (REPO / ".claude" / "skills").is_dir()


def test_sync_and_check_include_hermes_when_model_map_exists(tmp_path, capsys):
    """SIMP-D1-319: when .hermes/model_map.json exists, main() syncs and checks both Antigravity and Hermes."""
    _write_map(tmp_path)
    hermes_map = {
        "version": 1,
        "brain_roles": {
            "implementer-m": {
                "provider": "google-ai-ultra",
                "model": "gemini-4-neon",
                "reasoning_effort": "medium",
            }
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
    hermes_map_path = tmp_path / ".hermes" / "model_map.json"
    hermes_map_path.parent.mkdir(parents=True, exist_ok=True)
    hermes_map_path.write_text(json.dumps(hermes_map, indent=2) + "\n", encoding="utf-8")
    _write_claude_agent(
        tmp_path,
        "implementer-m",
        "name: implementer-m\ndescription: M builder.\ntools: Read, Edit\nmodel: opus\neffort: medium",
    )

    # Before sync: --check reports HERMES MISSING and exits 1
    assert agy.main(["--check", "--repo", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "HERMES MISSING (1): implementer-m.md" in err

    # Sync writes both Antigravity and Hermes files
    assert agy.main(["--repo", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 Antigravity brain agent(s)" in out
    assert "Hermes in .hermes/agents/: 1 (written: 1, unchanged: 0, removed: 0)" in out
    assert (tmp_path / ".hermes" / "agents" / "implementer-m.md").is_file()

    # --check passes and reports both counts
    assert agy.main(["--check", "--repo", str(tmp_path)]) == 0
    ok_out = capsys.readouterr().out
    assert "1 Hermes brain agent(s) in sync" in ok_out

    # Drift in .hermes/agents/ fails --check
    (tmp_path / ".hermes" / "agents" / "implementer-m.md").write_text("drifted\n", encoding="utf-8")
    assert agy.main(["--check", "--repo", str(tmp_path)]) == 1
    assert "HERMES DRIFTED (1): implementer-m.md" in capsys.readouterr().err
