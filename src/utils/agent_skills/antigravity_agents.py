"""
Tool: Antigravity agent generator (SIMP-D2-272, SIMP-D1-337)
Purpose: Generate Antigravity CLI custom subagent definitions in `.agents/agents/*.md`
         from the canonical Claude Code role files in `.claude/agents/*.md` and the
         single editable model/tool config in `.agents/model_map.json` (plus optional
         machine-local `.agents/model_map.local.json` for project-specific overrides).

Antigravity `.agents/agents/*.md` constraints (verified live on D2, 2026-12-16 & 2026-12-26 on agy 1.6.4):
- Frontmatter `model:` accepts only `inherit`, `flash`, `flash_lite`, or `pro`, and
  when present (`inherit`, `flash`, etc.) overrides `invoke_subagent`'s `Model` argument.
  Non-tier display names (`Gemini Helium (High)`) or slugs (`gemini-helium-high`) in
  frontmatter `model:` are silently dropped by `agy`, and `flash` resolves to Hydrogen
  (`gemini-4-hydrogen-tiered-high`), not Helium.
- Omitting `model:` from `.agents/agents/*.md` frontmatter lets `invoke_subagent(..., Model="Gemini Helium (High)")`
  spawn `gemini-helium-high` (and `Model="Gemini Helium (Medium)"` spawn `gemini-helium-medium`).
  Exact-pinned roles therefore omit `model:` from frontmatter, append
  `[Antigravity Model: <name>]` to `description`, and have `antigravity_hooks.py`
  enforce exact `Model` matching on `invoke_subagent`.
- Frontmatter has no `effort:` field.
- `tools:` must contain only native Antigravity subagent tool names (`read_file`,
  `edit_file`, `write_file`, `run_command`, `manage_task`, `search_web`, `send_message`);
  MCP tools (`call_mcp_tool`, `list_resources`, `read_resource`) are not registered in
  Antigravity's subagent tool registry and fail executor construction (`SIMP-D1-340`).
  Unmapped tool names can fail or hang subagent execution, and omitted `tools:` falls back
  to a small read-only set.
- `subagent: true` and `mainAgent: false` keeps roles as delegated subagents.

Usage:
    python src/utils/agent_skills/antigravity_agents.py [--check] [--repo PATH]
    simplex agents sync [--check]
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

try:
    from . import hermes_agents
    from ._common import REPO_ROOT
except ImportError:
    import hermes_agents
    from _common import REPO_ROOT

MODEL_MAP_REL = ".agents/model_map.json"
LOCAL_MODEL_MAP_REL = ".agents/model_map.local.json"
CLAUDE_AGENTS_REL = ".claude/agents"
AGY_AGENTS_REL = ".agents/agents"
AGY_RULES_REL = ".agents/rules"
AGY_OVERFLOW_PREFIX = "agents-overflow"
AGY_RULE_MAX_BYTES = 24_000
AGY_OVERFLOW_MARGIN = 512
AGY_OVERFLOW_BUDGET = 23_000

VALID_TIERS = ("inherit", "flash", "flash_lite", "pro")
SKIP_TIER = "skip"
ALLOWED_TIERS = set(VALID_TIERS) | {SKIP_TIER}

VALID_EXACT_MODELS = frozenset({
    "Gemini Neon (High)", "Gemini Neon (Medium)", "Gemini Neon (Low)",
    "Gemini Helium (High)", "Gemini Helium (Medium)", "Gemini Helium (Low)",
    "Gemini Carbon (High)", "Gemini Carbon (Medium)", "Gemini Carbon (Low)",
    "Gemini Hydrogen (High)", "Gemini Hydrogen (Medium)", "Gemini Hydrogen (Low)",
    "Orchestrator (Neon)", "Orchestrator (Carbon)",
})
XHIGH_EXACT_MODELS = frozenset({"Gemini Neon (XHigh)"})
XHIGH_ALLOWED_BRAIN_ROLES = frozenset({"agent-smith", "neo"})
DESCRIPTION_MODEL_PREFIX = "[Antigravity Model: "

VALID_NATIVE_TOOLS = frozenset({
    "read_file",
    "edit_file",
    "write_file",
    "run_command",
    "manage_task",
    "search_web",
    "send_message",
})

DEFAULT_RULE_KEYS = ("opus_or_fable_high", "opus_or_fable_medium", "haiku_high", "haiku_low")


class ModelMapError(ValueError):
    """Raised when `.agents/model_map.json` or an agent definition is invalid."""


def _parse_kv_frontmatter(head: str, label: str) -> Dict[str, Any]:
    """Fallback parser matching Claude Code's simple `key: value` frontmatter lines
    (needed when an unquoted description contains `: `, which strict YAML rejects)."""
    meta: Dict[str, Any] = {}
    current_list_key: Optional[str] = None
    for raw_line in head.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            meta[current_list_key].append(stripped[2:].strip())
            continue
        current_list_key = None
        if ":" not in raw_line:
            raise ModelMapError(f"{label}: invalid frontmatter line {raw_line!r}")
        key, _, value = raw_line.partition(":")
        key = key.strip()
        value = value.strip()
        if not value:
            meta[key] = []
            current_list_key = key
        else:
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                try:
                    value = yaml.safe_load(value)
                except yaml.YAMLError:
                    value = value[1:-1]
            meta[key] = value
    return meta


def _split_frontmatter(text: str, label: str) -> Tuple[Dict[str, Any], str]:
    """Parse YAML frontmatter and markdown body from a role file."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ModelMapError(f"{label}: missing YAML frontmatter")
    end_idx = None
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ModelMapError(f"{label}: unterminated YAML frontmatter")
    head = "\n".join(lines[1:end_idx])
    try:
        meta = yaml.safe_load(head) if head.strip() else {}
    except yaml.YAMLError:
        meta = _parse_kv_frontmatter(head, label)
    if not isinstance(meta, dict):
        raise ModelMapError(f"{label}: frontmatter must be a mapping")
    body = "\n".join(lines[end_idx + 1:])
    if text.endswith("\n") and not body.endswith("\n"):
        body += "\n"
    return meta, body


def is_exact_model(value: Any) -> bool:
    """Return True when `value` is a pinned Antigravity `invoke_subagent` display model."""
    return isinstance(value, str) and (value in VALID_EXACT_MODELS or value in XHIGH_EXACT_MODELS)


def _validate_model_value(value: Any, context: str, *, role_name: Optional[str] = None) -> str:
    if not isinstance(value, str):
        raise ModelMapError(
            f"{context}: invalid tier or model {value!r} (expected an exact Antigravity model or one of {', '.join(sorted(ALLOWED_TIERS))})"
        )
    if value in ALLOWED_TIERS or value in VALID_EXACT_MODELS:
        return value
    if value in XHIGH_EXACT_MODELS:
        if role_name in XHIGH_ALLOWED_BRAIN_ROLES:
            return value
        raise ModelMapError(
            f"{context}: xhigh model {value!r} is not allowed (only {', '.join(sorted(XHIGH_ALLOWED_BRAIN_ROLES))} may use Gemini Neon (XHigh))"
        )
    lower = value.lower()
    if "(xhigh)" in lower or "(max)" in lower:
        raise ModelMapError(
            f"{context}: xhigh/max model {value!r} is not allowed"
        )
    raise ModelMapError(
        f"{context}: invalid tier or model {value!r} (expected an exact Antigravity model or one of {', '.join(sorted(ALLOWED_TIERS))})"
    )


def _validate_tier(value: Any, context: str, *, role_name: Optional[str] = None) -> str:
    return _validate_model_value(value, context, role_name=role_name)


def _validate_tool_list(values: Any, context: str) -> List[str]:
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise ModelMapError(f"{context}: must be a list of tool name strings")
    unknown = [v for v in values if v not in VALID_NATIVE_TOOLS]
    if unknown:
        raise ModelMapError(
            f"{context}: unknown Antigravity native tool(s): {', '.join(unknown)}"
        )
    return list(values)


def load_model_map(repo: Path = REPO_ROOT, *, include_local: bool = True) -> Dict[str, Any]:
    """Load and validate `.agents/model_map.json`, optionally merging `.agents/model_map.local.json`."""
    path = Path(repo) / MODEL_MAP_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ModelMapError(f"{MODEL_MAP_REL} not found under {repo}") from None
    except (OSError, ValueError) as e:
        raise ModelMapError(f"{MODEL_MAP_REL}: unreadable or invalid JSON ({e})") from None

    if not isinstance(raw, dict):
        raise ModelMapError(f"{MODEL_MAP_REL}: root must be a JSON object")

    brain_roles_raw = raw.get("brain_roles")
    if not isinstance(brain_roles_raw, dict):
        raise ModelMapError(f"{MODEL_MAP_REL}: missing object `brain_roles`")
    brain_roles = {
        str(k): _validate_model_value(v, f"{MODEL_MAP_REL}: brain_roles.{k}", role_name=str(k))
        for k, v in brain_roles_raw.items()
    }

    rules_raw = raw.get("project_default_rules")
    if not isinstance(rules_raw, dict):
        raise ModelMapError(f"{MODEL_MAP_REL}: missing object `project_default_rules`")
    unknown_rules = sorted(set(rules_raw) - set(DEFAULT_RULE_KEYS))
    if unknown_rules:
        raise ModelMapError(
            f"{MODEL_MAP_REL}: project_default_rules has unknown key(s): {', '.join(unknown_rules)}"
        )
    project_default_rules = {}
    for key in DEFAULT_RULE_KEYS:
        if key not in rules_raw:
            raise ModelMapError(f"{MODEL_MAP_REL}: project_default_rules missing `{key}`")
        project_default_rules[key] = _validate_tier(
            rules_raw[key], f"{MODEL_MAP_REL}: project_default_rules.{key}"
        )

    tool_map_raw = raw.get("tool_map")
    if not isinstance(tool_map_raw, dict):
        raise ModelMapError(f"{MODEL_MAP_REL}: missing object `tool_map`")
    tool_map = {
        str(k): _validate_tool_list(v, f"{MODEL_MAP_REL}: tool_map.{k}")
        for k, v in tool_map_raw.items()
    }

    mcp_tools = _validate_tool_list(raw.get("mcp_tools", []), f"{MODEL_MAP_REL}: mcp_tools")
    all_tools = _validate_tool_list(raw.get("all_tools"), f"{MODEL_MAP_REL}: all_tools")

    project_overrides: Dict[str, str] = {}
    if "project_role_overrides" in raw:
        ov_raw = raw["project_role_overrides"]
        if not isinstance(ov_raw, dict):
            raise ModelMapError(f"{MODEL_MAP_REL}: `project_role_overrides` must be an object")
        for k, v in ov_raw.items():
            project_overrides[str(k)] = _validate_tier(
                v, f"{MODEL_MAP_REL}: project_role_overrides.{k}"
            )

    local_path = Path(repo) / LOCAL_MODEL_MAP_REL
    if include_local and local_path.is_file():
        try:
            local_raw = json.loads(local_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ModelMapError(f"{LOCAL_MODEL_MAP_REL}: unreadable or invalid JSON ({e})") from None
        if not isinstance(local_raw, dict):
            raise ModelMapError(f"{LOCAL_MODEL_MAP_REL}: root must be a JSON object")
        for key, target in (
            ("project_default_rules", project_default_rules),
            ("project_role_overrides", project_overrides),
        ):
            if key in local_raw:
                section = local_raw[key]
                if not isinstance(section, dict):
                    raise ModelMapError(f"{LOCAL_MODEL_MAP_REL}: `{key}` must be an object")
                if key == "project_default_rules":
                    bad = sorted(set(section) - set(DEFAULT_RULE_KEYS))
                    if bad:
                        raise ModelMapError(
                            f"{LOCAL_MODEL_MAP_REL}: project_default_rules has unknown key(s): {', '.join(bad)}"
                        )
                for k, v in section.items():
                    target[str(k)] = _validate_tier(v, f"{LOCAL_MODEL_MAP_REL}: {key}.{k}")

    return {
        "brain_roles": brain_roles,
        "project_default_rules": project_default_rules,
        "project_role_overrides": project_overrides,
        "tool_map": tool_map,
        "mcp_tools": mcp_tools,
        "all_tools": all_tools,
    }


def rule_key_for(claude_model: str, claude_effort: str) -> str:
    """Classify a Claude Code `(model, effort)` pair into one of the four default rule keys."""
    m = (claude_model or "").strip().lower()
    e = (claude_effort or "").strip().lower()
    if "haiku" in m:
        return "haiku_low" if e == "low" else "haiku_high"
    return "opus_or_fable_high" if e == "high" else "opus_or_fable_medium"


def resolve_tier(
    name: str,
    claude_model: str,
    claude_effort: str,
    model_map: Dict[str, Any],
    *,
    is_project: bool = False,
) -> str:
    """Resolve the Antigravity model tier (or `skip`) for a brain or project role."""
    if is_project:
        if name in model_map["project_role_overrides"]:
            return model_map["project_role_overrides"][name]
        return model_map["project_default_rules"][rule_key_for(claude_model, claude_effort)]
    if name in model_map["brain_roles"]:
        return model_map["brain_roles"][name]
    return model_map["project_default_rules"][rule_key_for(claude_model, claude_effort)]


def map_tools(claude_tools: Any, model_map: Dict[str, Any]) -> List[str]:
    """Translate Claude Code tool grants into deduplicated native Antigravity tool names."""
    ordered: List[str] = []

    def _add(names: List[str]) -> None:
        for tool in names:
            if tool in VALID_NATIVE_TOOLS and tool not in ordered:
                ordered.append(tool)

    if claude_tools is None or (isinstance(claude_tools, str) and not claude_tools.strip()):
        _add(model_map["all_tools"])
    else:
        if isinstance(claude_tools, str):
            raw_list = [part.strip() for part in claude_tools.split(",") if part.strip()]
        elif isinstance(claude_tools, list):
            raw_list = [str(part).strip() for part in claude_tools if str(part).strip()]
        else:
            raw_list = []

        tool_map = model_map["tool_map"]
        mcp_tools = model_map["mcp_tools"]
        for grant in raw_list:
            if grant in tool_map:
                _add(tool_map[grant])
            elif grant.startswith("mcp__"):
                _add(mcp_tools)
            elif grant in VALID_NATIVE_TOOLS:
                _add([grant])
            # Unknown Claude-only tools are intentionally dropped (unmapped names can hang agy).

    _add(["send_message"])
    return ordered


def _yaml_scalar(value: str) -> str:
    """Plain YAML scalar when safe, else JSON double-quoted string."""
    if value and "\n" not in value and "\r" not in value:
        try:
            if yaml.safe_load(f"k: {value}") == {"k": value}:
                return value
        except yaml.YAMLError:
            pass
    return json.dumps(value, ensure_ascii=False)


def render_from_claude_bytes(
    claude_bytes: bytes,
    model_map: Dict[str, Any],
    *,
    is_project: bool = False,
    label: str = "<agent>",
) -> Optional[bytes]:
    """Render an Antigravity `.agents/agents/<name>.md` file from Claude Code agent bytes.

    Returns `None` when the role resolves to `skip`.
    """
    try:
        text = claude_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ModelMapError(f"{label}: not valid UTF-8 ({e})") from None
    meta, body = _split_frontmatter(text, label)
    name = str(meta.get("name") or "").strip()
    if not name:
        raise ModelMapError(f"{label}: missing `name` in frontmatter")
    description = str(meta.get("description") or "").strip()
    if not description:
        raise ModelMapError(f"{label}: missing `description` in frontmatter")
    claude_model = str(meta.get("model") or "").strip()
    claude_effort = str(meta.get("effort") or "").strip()

    selected = resolve_tier(name, claude_model, claude_effort, model_map, is_project=is_project)
    if selected == SKIP_TIER:
        return None

    exact = is_exact_model(selected)
    if exact:
        tag = f"{DESCRIPTION_MODEL_PREFIX}{selected}]"
        if not description.endswith(tag):
            description = f"{description} {tag}"

    tools = map_tools(meta.get("tools"), model_map)
    lines = [
        "---",
        f"name: {_yaml_scalar(name)}",
        f"description: {_yaml_scalar(description)}",
        "subagent: true",
        "mainAgent: false",
    ]
    if not exact:
        lines.append(f"model: {selected}")
    lines.extend([
        "tools:",
        *[f"  - {tool}" for tool in tools],
        "---",
    ])
    rendered = "\n".join(lines) + "\n" + body
    return rendered.encode("utf-8")


def expected_invoke_model(subagent_type: str, repo: Path = REPO_ROOT) -> Optional[str]:
    """Return the exact Antigravity display model pinned for `subagent_type`, or None.

    Returns None when `subagent_type` is empty, `.agents/model_map.json` is missing or
    invalid (fail-open), the role resolves to a legacy tier/skip, the non-project role
    is absent from `brain_roles` (e.g. built-ins), or a project role without an override
    has no readable `.claude/agents/<subagent_type>.md` file.
    """
    if not isinstance(subagent_type, str):
        return None
    role = subagent_type.strip()
    if not role or "/" in role or "\\" in role:
        return None

    repo = Path(repo)
    if "--" not in role:
        try:
            model_map = load_model_map(repo, include_local=False)
        except ModelMapError:
            return None
        val = model_map["brain_roles"].get(role)
        return val if is_exact_model(val) else None

    try:
        model_map = load_model_map(repo, include_local=True)
    except ModelMapError:
        try:
            model_map = load_model_map(repo, include_local=False)
        except ModelMapError:
            return None

    if role in model_map["project_role_overrides"]:
        val = model_map["project_role_overrides"][role]
        return val if is_exact_model(val) else None

    agent_path = repo / CLAUDE_AGENTS_REL / f"{role}.md"
    if not agent_path.is_file():
        return None
    try:
        meta, _ = _split_frontmatter(agent_path.read_text(encoding="utf-8"), str(agent_path))
    except (OSError, UnicodeDecodeError, ModelMapError):
        return None
    claude_model = str(meta.get("model") or "").strip()
    claude_effort = str(meta.get("effort") or "").strip()
    val = model_map["project_default_rules"][rule_key_for(claude_model, claude_effort)]
    return val if is_exact_model(val) else None


def plan_brain_agents(repo: Path = REPO_ROOT) -> Dict[str, bytes]:
    """Compute the expected `{filename: bytes}` map for all committed brain roles."""
    repo = Path(repo)
    # Brain roles are committed and CI-checked; ignore machine-local overrides.
    model_map = load_model_map(repo, include_local=False)
    claude_dir = repo / CLAUDE_AGENTS_REL
    if not claude_dir.is_dir():
        raise ModelMapError(f"{CLAUDE_AGENTS_REL} directory not found under {repo}")

    expected: Dict[str, bytes] = {}
    for path in sorted(claude_dir.glob("*.md")):
        if "--" in path.stem:
            continue  # generated project roles are owned by project_relay/generator.py
        rendered = render_from_claude_bytes(
            path.read_bytes(),
            model_map,
            is_project=False,
            label=f"{CLAUDE_AGENTS_REL}/{path.name}",
        )
        if rendered is not None:
            expected[path.name] = rendered
    return expected


def sync_brain_agents(repo: Path = REPO_ROOT, *, check: bool = False) -> Dict[str, List[str]]:
    """Sync `.agents/agents/*.md` brain roles from `.claude/agents/*.md` + `.agents/model_map.json`.

    Never touches `<project>--*.md` files (those belong to `simplex project use` / `clean`).
    With `check=True`, writes nothing and reports missing, drifted, and extra files.
    """
    repo = Path(repo)
    expected = plan_brain_agents(repo)
    agy_dir = repo / AGY_AGENTS_REL

    existing: Dict[str, bytes] = {}
    if agy_dir.is_dir():
        for path in sorted(agy_dir.glob("*.md")):
            if "--" in path.stem:
                continue
            existing[path.name] = path.read_bytes()

    missing = sorted(name for name in expected if name not in existing)
    drifted = sorted(name for name in expected if name in existing and existing[name] != expected[name])
    extra = sorted(name for name in existing if name not in expected)
    unchanged = sorted(name for name in expected if name in existing and existing[name] == expected[name])

    if not check:
        agy_dir.mkdir(parents=True, exist_ok=True)
        # Remove extras first so case-only renames on NTFS/APFS don't unlink the newly written file.
        for name in extra:
            (agy_dir / name).unlink()
        for name in missing + drifted:
            (agy_dir / name).write_bytes(expected[name])

    return {
        "written": [] if check else sorted(missing + drifted),
        "removed": [] if check else extra,
        "missing": missing,
        "drifted": drifted,
        "extra": extra,
        "unchanged": unchanged,
    }


def _split_h2_sections(text: str) -> List[Tuple[int, str]]:
    """Split markdown `text` (LF-normalized) into `(crlf_byte_offset, section_text)`
    slices at top-level `## ` headings."""
    lines = text.splitlines(keepends=True)
    sections: List[Tuple[int, str]] = []
    buf: List[str] = []
    start_crlf = 0
    cur_crlf = 0
    for line in lines:
        if line.startswith("## ") and buf:
            sections.append((start_crlf, "".join(buf)))
            buf = [line]
            start_crlf = cur_crlf
        else:
            buf.append(line)
        # Worst-case Windows CRLF byte size (+1 byte per LF) so overlap holds on every OS.
        cur_crlf += len(line.encode("utf-8")) + (1 if line.endswith("\n") else 0)
    if buf:
        sections.append((start_crlf, "".join(buf)))
    return sections


def _render_overflow_chunk(body: str, part_num: int, total_parts: int) -> bytes:
    part_label = f" (part {part_num} of {total_parts})" if total_parts > 1 else ""
    header = (
        "---\n"
        "trigger: always_on\n"
        f"description: Continuation of AGENTS.md past Antigravity CLI's 24,000-byte per-file cap{part_label}.\n"
        "---\n"
        "<!-- Generated from AGENTS.md by simplex agents sync (SIMP-D2-277). Do not edit directly. -->\n\n"
        f"# AGENTS.md (continued for Antigravity CLI{part_label})\n\n"
    )
    rendered = header + body.lstrip("\n")
    if not rendered.endswith("\n"):
        rendered += "\n"
    return rendered.encode("utf-8")


def plan_agents_overflow_rules(repo: Path = REPO_ROOT) -> Dict[str, bytes]:
    """Compute `.agents/rules/agents-overflow*.md` chunks covering the tail of
    `AGENTS.md` past Antigravity CLI's 24,000-byte per-file rule cap (SIMP-D2-277).

    Returns `{}` when `AGENTS.md` is absent or fits inside 24,000 bytes on both LF and CRLF.
    Every returned file is guaranteed `<= AGY_RULE_MAX_BYTES` bytes.
    """
    agents_path = Path(repo) / "AGENTS.md"
    if not agents_path.is_file():
        return {}
    raw_disk = agents_path.read_bytes()
    text = raw_disk.decode("utf-8").lstrip("\ufeff").replace("\r\n", "\n")
    crlf_total = len(text.encode("utf-8")) + text.count("\n")
    if max(len(raw_disk), crlf_total) <= AGY_RULE_MAX_BYTES:
        return {}

    sections = _split_h2_sections(text)
    cutoff = AGY_RULE_MAX_BYTES - AGY_OVERFLOW_MARGIN
    start_idx = 0
    for idx, (offset, sec_text) in enumerate(sections):
        if sec_text.startswith("## ") and offset < cutoff:
            start_idx = idx
    tail_sections = [sec_text for _, sec_text in sections[start_idx:]]

    # Pack tail sections into <= AGY_OVERFLOW_BUDGET byte chunks (leaving room for frontmatter + CRLF).
    header_reserve = 512
    body_budget = AGY_OVERFLOW_BUDGET - header_reserve
    chunks: List[str] = []
    cur = ""
    for sec in tail_sections:
        if cur and len((cur + sec).encode("utf-8")) + (cur + sec).count("\n") > body_budget:
            chunks.append(cur)
            cur = ""
        if len(sec.encode("utf-8")) + sec.count("\n") <= body_budget:
            cur += sec
        else:
            # Split an oversized single section cleanly on line boundaries.
            for line in sec.splitlines(keepends=True):
                if cur and len((cur + line).encode("utf-8")) + (cur + line).count("\n") > body_budget:
                    chunks.append(cur)
                    cur = ""
                cur += line
    if cur:
        chunks.append(cur)

    expected: Dict[str, bytes] = {}
    total = len(chunks)
    for i, body in enumerate(chunks, start=1):
        name = f"{AGY_OVERFLOW_PREFIX}.md" if total == 1 else f"{AGY_OVERFLOW_PREFIX}-{i}.md"
        rendered = _render_overflow_chunk(body, i, total)
        if len(rendered) > AGY_RULE_MAX_BYTES:
            raise ModelMapError(
                f"{AGY_RULES_REL}/{name}: generated chunk is {len(rendered)} bytes (> {AGY_RULE_MAX_BYTES})"
            )
        expected[name] = rendered
    return expected


def sync_agents_overflow_rules(repo: Path = REPO_ROOT, *, check: bool = False) -> Dict[str, List[str]]:
    """Sync `.agents/rules/agents-overflow*.md` from `AGENTS.md` (SIMP-D2-277).

    Never touches other files under `.agents/rules/`. With `check=True`, writes nothing.
    """
    repo = Path(repo)
    expected = plan_agents_overflow_rules(repo)
    rules_dir = repo / AGY_RULES_REL

    existing: Dict[str, bytes] = {}
    if rules_dir.is_dir():
        for path in sorted(rules_dir.glob(f"{AGY_OVERFLOW_PREFIX}*.md")):
            existing[path.name] = path.read_bytes()

    missing = sorted(name for name in expected if name not in existing)
    drifted = sorted(name for name in expected if name in existing and existing[name] != expected[name])
    extra = sorted(name for name in existing if name not in expected)
    unchanged = sorted(name for name in expected if name in existing and existing[name] == expected[name])

    if not check:
        if expected:
            rules_dir.mkdir(parents=True, exist_ok=True)
        for name in extra:
            (rules_dir / name).unlink()
        for name in missing + drifted:
            (rules_dir / name).write_bytes(expected[name])

    return {
        "written": [] if check else sorted(missing + drifted),
        "removed": [] if check else extra,
        "missing": missing,
        "drifted": drifted,
        "extra": extra,
        "unchanged": unchanged,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Sync Antigravity .agents/agents/*.md, .agents/rules/agents-overflow*.md, "
            "and (when .hermes/model_map.json exists) Hermes .hermes/agents/*.md brain roles."
        )
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify Antigravity and Hermes brain agents and AGENTS.md overflow rules are in sync without writing.",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=REPO_ROOT,
        help="Path to the simplex_mind repo root (default: this checkout).",
    )
    args = parser.parse_args(argv)

    has_hermes = (args.repo / hermes_agents.MODEL_MAP_REL).is_file()
    try:
        res = sync_brain_agents(args.repo, check=args.check)
        rule_res = sync_agents_overflow_rules(args.repo, check=args.check)
        hermes_res = hermes_agents.sync_brain_agents(args.repo, check=args.check) if has_hermes else None
    except (ModelMapError, hermes_agents.HermesModelMapError) as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1

    if args.check:
        hermes_problems = (
            (hermes_res["missing"] + hermes_res["drifted"] + hermes_res["extra"])
            if hermes_res is not None
            else []
        )
        problems = (
            res["missing"] + res["drifted"] + res["extra"]
            + rule_res["missing"] + rule_res["drifted"] + rule_res["extra"]
            + hermes_problems
        )
        if problems:
            if res["missing"]:
                print(f"MISSING ({len(res['missing'])}): {', '.join(res['missing'])}", file=sys.stderr)
            if res["drifted"]:
                print(f"DRIFTED ({len(res['drifted'])}): {', '.join(res['drifted'])}", file=sys.stderr)
            if res["extra"]:
                print(f"EXTRA ({len(res['extra'])}): {', '.join(res['extra'])}", file=sys.stderr)
            if rule_res["missing"]:
                print(f"RULES MISSING ({len(rule_res['missing'])}): {', '.join(rule_res['missing'])}", file=sys.stderr)
            if rule_res["drifted"]:
                print(f"RULES DRIFTED ({len(rule_res['drifted'])}): {', '.join(rule_res['drifted'])}", file=sys.stderr)
            if rule_res["extra"]:
                print(f"RULES EXTRA ({len(rule_res['extra'])}): {', '.join(rule_res['extra'])}", file=sys.stderr)
            if hermes_res is not None:
                if hermes_res["missing"]:
                    print(
                        f"HERMES MISSING ({len(hermes_res['missing'])}): {', '.join(hermes_res['missing'])}",
                        file=sys.stderr,
                    )
                if hermes_res["drifted"]:
                    print(
                        f"HERMES DRIFTED ({len(hermes_res['drifted'])}): {', '.join(hermes_res['drifted'])}",
                        file=sys.stderr,
                    )
                if hermes_res["extra"]:
                    print(
                        f"HERMES EXTRA ({len(hermes_res['extra'])}): {', '.join(hermes_res['extra'])}",
                        file=sys.stderr,
                    )
            print("Run: simplex agents sync", file=sys.stderr)
            return 1
        rule_count = len(rule_res["unchanged"])
        rule_note = f"; {rule_count} overflow rule chunk(s) in sync" if rule_count else ""
        hermes_note = (
            f"; {len(hermes_res['unchanged'])} Hermes brain agent(s) in sync"
            if hermes_res is not None
            else ""
        )
        print(
            f"OK {len(res['unchanged'])} Antigravity brain agent(s) in sync with .claude/agents/ "
            f"and {MODEL_MAP_REL}{rule_note}{hermes_note}"
        )
        return 0

    total = len(res["written"]) + len(res["unchanged"])
    rule_total = len(rule_res["written"]) + len(rule_res["unchanged"])
    hermes_note = ""
    if hermes_res is not None:
        hermes_total = len(hermes_res["written"]) + len(hermes_res["unchanged"])
        hermes_note = (
            f"; Hermes in {hermes_agents.HERMES_AGENTS_REL}/: {hermes_total} "
            f"(written: {len(hermes_res['written'])}, unchanged: {len(hermes_res['unchanged'])}, "
            f"removed: {len(hermes_res['removed'])})"
        )
    print(
        f"OK synced {total} Antigravity brain agent(s) to {AGY_AGENTS_REL}/ "
        f"(written: {len(res['written'])}, unchanged: {len(res['unchanged'])}, removed: {len(res['removed'])}); "
        f"overflow rules in {AGY_RULES_REL}/: {rule_total} "
        f"(written: {len(rule_res['written'])}, unchanged: {len(rule_res['unchanged'])}, removed: {len(rule_res['removed'])})"
        f"{hermes_note}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
