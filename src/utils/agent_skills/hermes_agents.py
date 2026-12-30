"""
Tool: Hermes agent role generator and sync (SIMP-D1-249, SIMP-D1-309, SIMP-D1-319)
Purpose: Generate Hermes subagent definitions in `.hermes/agents/*.md` directly from
         the canonical Claude Code role files in `.claude/agents/*.md` on disk and
         `.hermes/model_map.json` (plus optional machine-local `.hermes/model_map.local.json`
         for project-specific overrides).

Hermes `.hermes/agents/*.md` conventions:
- Frontmatter carries `name`, `description`, `model`, `provider`, `reasoning_effort`
  (no `tools`, no `effort`).
- `reasoning_effort` is capped to `minimal`, `low`, `medium`, or `high` (never
  `xhigh`, `max`, or `ultra`).
- Brain role bodies rewrite Claude Code tool names and tool-restriction sentences
  to Hermes instructions while catching any changed source phrasing.

Usage:
    python src/utils/agent_skills/hermes_agents.py [--check] [--repo PATH]
    python scripts/hermes_roles.py [--write | --check] [--repo PATH]
    simplex agents sync [--check]
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

import yaml

try:
    from ._common import REPO_ROOT
except ImportError:
    from _common import REPO_ROOT

MODEL_MAP_REL = ".hermes/model_map.json"
LOCAL_MAP_REL = ".hermes/model_map.local.json"
LOCAL_MODEL_MAP_REL = LOCAL_MAP_REL
CLAUDE_AGENTS_REL = ".claude/agents"
HERMES_AGENTS_REL = ".hermes/agents"

VALID_EFFORTS = frozenset({"minimal", "low", "medium", "high"})
FORBIDDEN_EFFORTS = frozenset({"xhigh", "max", "ultra"})
SKIP_TIER = "skip"
ROUTE_FIELDS = frozenset({"provider", "model", "reasoning_effort"})

BRAIN_ROLES = (
    "implementer-s",
    "implementer-m",
    "implementer-l",
    "project-implementer-s",
    "project-implementer-m",
    "project-implementer-l",
    "code-reviewer-m",
    "code-reviewer-l",
    "rechecker",
    "verifier",
    "researcher",
    "scribe",
    "prototyper",
    "project-prototyper",
)

DEFAULT_RULE_KEYS = (
    "opus_or_fable_high",
    "opus_or_fable_medium",
    "sonnet_high",
    "sonnet_medium",
    "haiku_high",
    "haiku_low",
    "default",
)

MARK = " (Claude Code only)"

# Applied to every brain body, after SENTENCES.
GENERIC = (
    ("with the Write tool", "with the write_file tool"),
    (".claude/skills/", ".hermes/skills/"),
)

_FENCE = (
    "A section fenced for another agent is not for you; a section fenced `Claude Code only` is.",
    "A section fenced for another agent is not for you, and a section fenced `Claude Code only` is not either.",
)
_GRANT = (
    "**Your tool grant leaves some tools out on purpose** (no `Agent`, no engine or MCP tools).",
    "**Some tools are left out of your work on purpose: do not use them, even when Hermes offers them** "
    "(no `delegate_task`, no engine or MCP tools).",
)
_REVIEW_REPORT = (
    "Your Write tool exists for that file alone: a hook refuses any Write-tool call of yours outside the scratch "
    "folders (`<repo>/.work/`, which git ignores; it does not see a file written through the shell, so write none "
    "that way), so saving the report is expected of you and changes nothing git tracks.",
    "Your write_file tool exists for that file alone: write no other file, with it, with `patch` or through the "
    "shell; saving the report is expected of you and, in the scratch folders (`<repo>/.work/`, which git ignores), "
    "changes nothing git tracks. A hook refuses any `write_file` or `patch` call of yours outside the scratch folders "
    "and does not see a file written through the shell.",
)

# Brain role family -> (Claude Code phrase, Hermes text); each phrase must occur exactly once.
SENTENCES = {
    "implementer": (),
    "project-implementer": (_FENCE, _GRANT),
    "code-reviewer": (_REVIEW_REPORT,),
    "rechecker": (_REVIEW_REPORT,),
    "researcher": (
        (
            "Your shell is for the pixelbrowse runner alone (below): when a brief asks for something only another "
            "command can give (ticket texts, `git log`, `git status`), reply NEEDS_CONTEXT naming it.",
            "Use `terminal` for the pixelbrowse runner alone (below): when a brief asks for something only another "
            "command can give (ticket texts, `git log`, `git status`), reply NEEDS_CONTEXT naming it.",
        ),
        ("(load via ToolSearch, e.g. `unity_docs`)", "(load via tool_search, e.g. `unity_docs`)"),
        (
            "or WebFetch fails on a page, read it as screenshots. First Read `.claude/skills/pixelbrowse/SKILL.md` in "
            "the brain folder whole and follow it: run its runner with Bash, then Read every strip it lists.",
            "or `web_extract` fails on a page, read it as screenshots. First read `.hermes/skills/pixelbrowse/SKILL.md` "
            "in the brain folder whole with `read_file` and follow it: run its runner with `terminal`, then inspect "
            "every strip it lists with `vision_analyze`.",
        ),
        (
            "Your Write tool exists for that file alone: a hook refuses any Write-tool call of yours outside the "
            "scratch folders (`<repo>/.work/`, which git ignores), so saving the report is expected of you and changes "
            "nothing git tracks.",
            "Your write_file tool exists for that file alone: write no other file; saving the report is expected of "
            "you and, in the scratch folders (`<repo>/.work/`, which git ignores), changes nothing git tracks. A hook "
            "refuses any `write_file` or `patch` call of yours outside the scratch folders.",
        ),
    ),
    "verifier": (
        (
            "`Edit`, `NotebookEdit` and `Agent` are withheld.",
            "Do not use `patch` or `delegate_task`. `NotebookEdit` is withheld too" + MARK + ".",
        ),
        ("`Agent` is withheld so you cannot delegate", "`delegate_task` is withheld so you cannot delegate"),
        (
            "`Write` is granted for the report file alone. A hook refuses any Write-tool call of yours outside a "
            "scratch folder (`<repo>/.work/`, which git ignores). **This is a guardrail, not a sandbox.** `Bash` and "
            "`PowerShell` can write anywhere on disk,",
            "Use `write_file` for the report file alone. A hook refuses any `write_file` or `patch` call of yours "
            "outside a scratch folder (`<repo>/.work/`, which git ignores). **This is a guardrail, not a sandbox.** "
            "`terminal` can write anywhere on disk,",
        ),
        (
            "Your Write tool exists for that file (and any results file your brief names under `.work/`): a hook "
            "refuses any Write-tool call of yours outside the scratch folders (`<repo>/.work/`, which git ignores; it "
            "does not see a file written through the shell, so write none that way).",
            "Your write_file tool exists for that file (and any results file your brief names under `.work/`): write no "
            "other file with it, and write none through the shell to get round that. A hook refuses any `write_file` "
            "or `patch` call of yours outside the scratch folders (`<repo>/.work/`, which git ignores) and does not "
            "see a file written through the shell.",
        ),
    ),
    "scribe": (
        ("(open it with Read; you have no Skill tool)", "(open it with read_file; you have no Skill tool" + MARK + ")"),
    ),
    "prototyper": (),
    "project-prototyper": (_FENCE, _GRANT),
}

# Claude Code tool names that must not survive in a Hermes brain role body.
LEFTOVERS = (
    "`Read`",
    "`Grep`",
    "`Glob`",
    "`Edit`",
    "`Write`",
    "`Bash`",
    "`PowerShell`",
    "`Agent`",
    "`WebSearch`",
    "`WebFetch`",
    "ToolSearch",
    "Write tool",
    "Write-tool",
    "with Read",
    ".claude/skills/",
)

# Best-effort body tool rewrites for generated project roles (whose body prose varies per project).
PROJECT_BODY_REWRITES = (
    (".claude/skills/", ".hermes/skills/"),
    ("with the Write tool", "with the write_file tool"),
    ("with the Read tool", "with the read_file tool"),
    ("with the Edit tool", "with the patch tool"),
    ("`Read`", "`read_file`"),
    ("`Grep`", "`search_files`"),
    ("`Glob`", "`search_files`"),
    ("`Edit`", "`patch`"),
    ("`MultiEdit`", "`patch`"),
    ("`Write`", "`write_file`"),
    ("`Bash`", "`terminal`"),
    ("`PowerShell`", "`terminal`"),
    ("`Agent`", "`delegate_task`"),
    ("`WebSearch`", "`web_search`"),
    ("`WebFetch`", "`web_extract`"),
    ("`ToolSearch`", "`tool_search`"),
    ("ToolSearch", "tool_search"),
)


class HermesModelMapError(ValueError):
    """Raised when `.hermes/model_map.json` or an agent definition is invalid."""


def role_family(role: str) -> str:
    """Return the brain role family key used for `SENTENCES` lookup."""
    base, sep, size = role.rpartition("-")
    return base if sep and size in ("s", "m", "l") and base in SENTENCES else role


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
            raise HermesModelMapError(f"{label}: invalid frontmatter line {raw_line!r}")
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
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise HermesModelMapError(f"{label}: missing YAML frontmatter")
    end_idx = None
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise HermesModelMapError(f"{label}: unterminated YAML frontmatter")
    head = "\n".join(lines[1:end_idx])
    try:
        meta = yaml.safe_load(head) if head.strip() else {}
    except yaml.YAMLError:
        meta = _parse_kv_frontmatter(head, label)
    if not isinstance(meta, dict):
        raise HermesModelMapError(f"{label}: frontmatter must be a mapping")
    body = "\n".join(lines[end_idx + 1:])
    return meta, body


def _validate_effort(value: Any, context: str) -> str:
    if isinstance(value, str) and value in FORBIDDEN_EFFORTS:
        raise HermesModelMapError(
            f"{context}: forbidden reasoning_effort {value!r} "
            f"(never xhigh, max, or ultra; expected one of {', '.join(sorted(VALID_EFFORTS))})"
        )
    if not isinstance(value, str) or value not in VALID_EFFORTS:
        raise HermesModelMapError(
            f"{context}: invalid reasoning_effort {value!r} "
            f"(expected one of {', '.join(sorted(VALID_EFFORTS))})"
        )
    return value


def _validate_route(value: Any, context: str, *, allow_skip: bool = True) -> Union[str, Dict[str, str]]:
    if allow_skip and value == SKIP_TIER:
        return SKIP_TIER
    if not isinstance(value, dict):
        expected = "an object or 'skip'" if allow_skip else "an object"
        raise HermesModelMapError(f"{context}: must be {expected}")
    unknown = sorted(set(value) - ROUTE_FIELDS)
    if unknown:
        raise HermesModelMapError(f"{context}: unknown key(s): {', '.join(unknown)}")
    provider = value.get("provider", "")
    if not isinstance(provider, str):
        raise HermesModelMapError(f"{context}.provider: must be a string")
    model = value.get("model", "")
    if not isinstance(model, str):
        raise HermesModelMapError(f"{context}.model: must be a string")
    if "reasoning_effort" not in value:
        raise HermesModelMapError(f"{context}: missing `reasoning_effort`")
    effort = _validate_effort(value.get("reasoning_effort"), f"{context}.reasoning_effort")
    return {
        "provider": provider.strip(),
        "model": model.strip(),
        "reasoning_effort": effort,
    }


def load_model_map(repo: Path = REPO_ROOT, *, include_local: bool = True) -> Dict[str, Any]:
    """Load and validate `.hermes/model_map.json`, optionally merging `.hermes/model_map.local.json`."""
    path = Path(repo) / MODEL_MAP_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HermesModelMapError(f"{MODEL_MAP_REL} not found under {repo}") from None
    except (OSError, ValueError) as e:
        raise HermesModelMapError(f"{MODEL_MAP_REL}: unreadable or invalid JSON ({e})") from None

    if not isinstance(raw, dict):
        raise HermesModelMapError(f"{MODEL_MAP_REL}: root must be a JSON object")

    brain_roles_raw = raw.get("brain_roles")
    if not isinstance(brain_roles_raw, dict):
        raise HermesModelMapError(f"{MODEL_MAP_REL}: missing object `brain_roles`")
    brain_roles = {
        str(k): _validate_route(v, f"{MODEL_MAP_REL}: brain_roles.{k}")
        for k, v in brain_roles_raw.items()
    }

    rules_raw = raw.get("project_default_rules")
    if not isinstance(rules_raw, dict):
        raise HermesModelMapError(f"{MODEL_MAP_REL}: missing object `project_default_rules`")
    unknown_rules = sorted(set(rules_raw) - set(DEFAULT_RULE_KEYS))
    if unknown_rules:
        raise HermesModelMapError(
            f"{MODEL_MAP_REL}: project_default_rules has unknown key(s): {', '.join(unknown_rules)}"
        )
    project_default_rules: Dict[str, Union[str, Dict[str, str]]] = {}
    for key in DEFAULT_RULE_KEYS:
        if key not in rules_raw:
            raise HermesModelMapError(f"{MODEL_MAP_REL}: project_default_rules missing `{key}`")
        project_default_rules[key] = _validate_route(
            rules_raw[key], f"{MODEL_MAP_REL}: project_default_rules.{key}"
        )

    project_overrides: Dict[str, Union[str, Dict[str, str]]] = {}
    if "project_role_overrides" in raw:
        ov_raw = raw["project_role_overrides"]
        if not isinstance(ov_raw, dict):
            raise HermesModelMapError(f"{MODEL_MAP_REL}: `project_role_overrides` must be an object")
        for k, v in ov_raw.items():
            project_overrides[str(k)] = _validate_route(
                v, f"{MODEL_MAP_REL}: project_role_overrides.{k}"
            )

    local_path = Path(repo) / LOCAL_MAP_REL
    if include_local and local_path.is_file():
        try:
            local_raw = json.loads(local_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise HermesModelMapError(f"{LOCAL_MAP_REL}: unreadable or invalid JSON ({e})") from None
        if not isinstance(local_raw, dict):
            raise HermesModelMapError(f"{LOCAL_MAP_REL}: root must be a JSON object")
        for key, target in (
            ("project_default_rules", project_default_rules),
            ("project_role_overrides", project_overrides),
        ):
            if key in local_raw:
                section = local_raw[key]
                if not isinstance(section, dict):
                    raise HermesModelMapError(f"{LOCAL_MAP_REL}: `{key}` must be an object")
                if key == "project_default_rules":
                    bad = sorted(set(section) - set(DEFAULT_RULE_KEYS))
                    if bad:
                        raise HermesModelMapError(
                            f"{LOCAL_MAP_REL}: project_default_rules has unknown key(s): {', '.join(bad)}"
                        )
                for k, v in section.items():
                    target[str(k)] = _validate_route(v, f"{LOCAL_MAP_REL}: {key}.{k}")

    return {
        "brain_roles": brain_roles,
        "project_default_rules": project_default_rules,
        "project_role_overrides": project_overrides,
    }


def rule_key_for(claude_model: str, claude_effort: str) -> str:
    """Classify a Claude Code `(model, effort)` pair into one of `DEFAULT_RULE_KEYS`."""
    m = (claude_model or "").strip().lower()
    e = (claude_effort or "").strip().lower()
    if "haiku" in m:
        return "haiku_low" if e == "low" else "haiku_high"
    if "sonnet" in m:
        return "sonnet_high" if e == "high" else "sonnet_medium"
    if "opus" in m or "fable" in m:
        return "opus_or_fable_high" if e == "high" else "opus_or_fable_medium"
    return "default"


def resolve_route(
    name: str,
    claude_model: str,
    claude_effort: str,
    model_map: Dict[str, Any],
    *,
    is_project: bool = False,
    label: str = "",
) -> Union[str, Dict[str, str]]:
    """Resolve the Hermes route dict (or `skip`) for a brain or project role."""
    if is_project:
        overrides = model_map.get("project_role_overrides") or {}
        if name in overrides:
            return overrides[name]
        return model_map["project_default_rules"][rule_key_for(claude_model, claude_effort)]
    brain_roles = model_map.get("brain_roles") or {}
    if name not in brain_roles:
        raise HermesModelMapError(
            f"{label or name}: missing brain role mapping for {name!r} in {MODEL_MAP_REL}"
        )
    return brain_roles[name]


def _yaml_scalar(value: str) -> str:
    """Plain YAML scalar when safe, else JSON double-quoted string."""
    if value and "\n" not in value and "\r" not in value:
        try:
            if yaml.safe_load(f"k: {value}") == {"k": value}:
                return value
        except yaml.YAMLError:
            pass
    return json.dumps(value, ensure_ascii=False)


def rewrite_body(role: str, body: str, *, is_project: bool = False) -> str:
    """Rewrite a role body from Claude Code tool names to Hermes instructions."""
    if is_project:
        for old, new in PROJECT_BODY_REWRITES:
            body = body.replace(old, new)
        return body

    fam = role_family(role)
    if fam not in SENTENCES:
        raise HermesModelMapError(f"{role}: unknown brain role family {fam!r}")
    for old, new in SENTENCES[fam]:
        if body.count(old) != 1:
            raise HermesModelMapError(f"{role}: Claude definition no longer has, exactly once: {old}")
        body = body.replace(old, new)
    for old, new in GENERIC:
        body = body.replace(old, new)
    left = [t for t in LEFTOVERS if t in body]
    if left:
        raise HermesModelMapError(f"{role}: Claude Code tool names left in the body: {', '.join(left)}")
    return body


def render_from_claude_bytes(
    claude_bytes: bytes,
    model_map: Dict[str, Any],
    *,
    is_project: bool = True,
    label: str = "<agent>",
) -> Optional[bytes]:
    """Render a Hermes `.hermes/agents/<name>.md` file from Claude Code agent bytes.

    Returns `None` when the role resolves to `skip`.
    """
    try:
        text = claude_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        raise HermesModelMapError(f"{label}: not valid UTF-8 ({e})") from None
    meta, body = _split_frontmatter(text, label)
    name = str(meta.get("name") or "").strip()
    if not name:
        raise HermesModelMapError(f"{label}: missing `name` in frontmatter")
    description = str(meta.get("description") or "").strip()
    if not description:
        raise HermesModelMapError(f"{label}: missing `description` in frontmatter")
    claude_model = str(meta.get("model") or "").strip()
    claude_effort = str(meta.get("effort") or "").strip()

    route = resolve_route(
        name,
        claude_model,
        claude_effort,
        model_map,
        is_project=is_project,
        label=label,
    )
    if route == SKIP_TIER:
        return None
    if not isinstance(route, dict):
        raise HermesModelMapError(f"{label}: invalid resolved route {route!r}")
    effort = _validate_effort(route.get("reasoning_effort"), f"{label}: reasoning_effort")
    model = str(route.get("model") or "").strip()
    provider = str(route.get("provider") or "").strip()

    rewritten_body = rewrite_body(name, body, is_project=is_project)
    model_line = f"model: {_yaml_scalar(model)}" if model else "model:"
    provider_line = f"provider: {_yaml_scalar(provider)}" if provider else "provider:"
    lines = [
        "---",
        f"name: {_yaml_scalar(name)}",
        f"description: {_yaml_scalar(description)}",
        model_line,
        provider_line,
        f"reasoning_effort: {effort}",
        "---",
    ]
    rendered = "\n".join(lines) + "\n" + rewritten_body
    return rendered.encode("utf-8")


def render_brain_role(repo: Path, name: str, model_map: Dict[str, Any]) -> Optional[bytes]:
    """Render one brain Hermes role from `<repo>/.claude/agents/<name>.md`."""
    repo = Path(repo)
    if name not in (model_map.get("brain_roles") or {}):
        raise HermesModelMapError(f"{name}: missing brain role mapping in {MODEL_MAP_REL}")
    claude_path = repo / CLAUDE_AGENTS_REL / f"{name}.md"
    if not claude_path.is_file():
        raise HermesModelMapError(f"{CLAUDE_AGENTS_REL}/{name}.md not found under {repo}")
    label = f"{CLAUDE_AGENTS_REL}/{name}.md"
    claude_bytes = claude_path.read_bytes()
    try:
        text = claude_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        raise HermesModelMapError(f"{label}: not valid UTF-8 ({e})") from None
    meta, _ = _split_frontmatter(text, label)
    if str(meta.get("name") or "").strip() != name:
        raise HermesModelMapError(f"{label}: frontmatter has name {meta.get('name')!r}, expected {name!r}")
    return render_from_claude_bytes(claude_bytes, model_map, is_project=False, label=label)


def plan_brain_agents(
    repo: Path = REPO_ROOT,
    *,
    roles: Optional[Iterable[str]] = None,
) -> Dict[str, bytes]:
    """Compute the expected `{filename: bytes}` map for committed Hermes brain roles."""
    repo = Path(repo)
    # Brain roles are committed and CI-checked; ignore machine-local overrides.
    model_map = load_model_map(repo, include_local=False)
    claude_dir = repo / CLAUDE_AGENTS_REL
    if not claude_dir.is_dir():
        raise HermesModelMapError(f"{CLAUDE_AGENTS_REL} directory not found under {repo}")

    target_roles = list(roles) if roles is not None else sorted(model_map["brain_roles"])
    expected: Dict[str, bytes] = {}
    for name in target_roles:
        if "--" in name:
            continue
        rendered = render_brain_role(repo, name, model_map)
        if rendered is not None:
            expected[f"{name}.md"] = rendered
    return expected


def sync_brain_agents(
    repo: Path = REPO_ROOT,
    *,
    check: bool = False,
    roles: Optional[Iterable[str]] = None,
) -> Dict[str, List[str]]:
    """Sync `.hermes/agents/*.md` brain roles from `.claude/agents/*.md` + `.hermes/model_map.json`.

    Never touches `<project>--*.md` files (those belong to `simplex project use` / `clean`).
    With `check=True`, writes nothing and reports missing, drifted, and extra files.
    """
    repo = Path(repo)
    role_filter = {f"{r}.md" for r in roles} if roles is not None else None
    expected = plan_brain_agents(repo, roles=roles)
    hermes_dir = repo / HERMES_AGENTS_REL

    existing: Dict[str, bytes] = {}
    if hermes_dir.is_dir():
        for path in sorted(hermes_dir.glob("*.md")):
            if "--" in path.stem:
                continue
            if role_filter is not None and path.name not in role_filter:
                continue
            existing[path.name] = path.read_bytes()

    missing = sorted(name for name in expected if name not in existing)
    drifted = sorted(name for name in expected if name in existing and existing[name] != expected[name])
    extra = sorted(name for name in existing if name not in expected)
    unchanged = sorted(name for name in expected if name in existing and existing[name] == expected[name])

    if not check:
        hermes_dir.mkdir(parents=True, exist_ok=True)
        for name in extra:
            (hermes_dir / name).unlink()
        for name in missing + drifted:
            (hermes_dir / name).write_bytes(expected[name])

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
        description="Sync Hermes .hermes/agents/*.md brain roles from .claude/agents/*.md and .hermes/model_map.json."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify Hermes brain agents are in sync without writing.",
    )
    mode.add_argument(
        "--write",
        action="store_true",
        help="Write synced Hermes brain agents to .hermes/agents/ (default).",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=REPO_ROOT,
        help="Path to the simplex_mind repo root (default: this checkout).",
    )
    args = parser.parse_args(argv)

    try:
        res = sync_brain_agents(args.repo, check=args.check)
    except HermesModelMapError as e:
        print(f"ERROR {e}", file=sys.stderr)
        return 1

    if args.check:
        problems = res["missing"] + res["drifted"] + res["extra"]
        if problems:
            if res["missing"]:
                print(f"HERMES MISSING ({len(res['missing'])}): {', '.join(res['missing'])}", file=sys.stderr)
            if res["drifted"]:
                print(f"HERMES DRIFTED ({len(res['drifted'])}): {', '.join(res['drifted'])}", file=sys.stderr)
            if res["extra"]:
                print(f"HERMES EXTRA ({len(res['extra'])}): {', '.join(res['extra'])}", file=sys.stderr)
            print("Run: simplex agents sync", file=sys.stderr)
            return 1
        print(
            f"OK {len(res['unchanged'])} Hermes brain agent(s) in sync with .claude/agents/ "
            f"and {MODEL_MAP_REL}"
        )
        return 0

    total = len(res["written"]) + len(res["unchanged"])
    print(
        f"OK synced {total} Hermes brain agent(s) to {HERMES_AGENTS_REL}/ "
        f"(written: {len(res['written'])}, unchanged: {len(res['unchanged'])}, removed: {len(res['removed'])})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
