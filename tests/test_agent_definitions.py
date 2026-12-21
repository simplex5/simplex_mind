"""Agent definition files carry their own model and effort (SIMP-D1-079).

Model and effort are set only in `.claude/agents/*.md`: a definition that leaves either out
runs at the session's own, which is what the launch rules exist to prevent.
"""
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
AGENTS = sorted((REPO / ".claude" / "agents").glob("*.md"))
SKILL = REPO / ".claude" / "skills" / "delegated-work"


def _xhigh_allowed_projects() -> set[str]:
    """Optional local opt-in list in gitignored database/config.json (`xhigh_allowed_projects`)."""
    cfg = REPO / "database" / "config.json"
    if not cfg.is_file():
        return set()
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8")).get("xhigh_allowed_projects") or []
    except (OSError, ValueError):
        return set()
    return {p for p in raw if isinstance(p, str) and p}


def _frontmatter(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---", f"{path.name}: no frontmatter"
    out = {}
    for line in lines[1:]:
        if line == "---":
            break
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


def test_agent_definitions_exist():
    assert AGENTS, "no agent definitions found"


@pytest.mark.parametrize("path", AGENTS, ids=lambda p: p.stem)
def test_definition_sets_model_and_effort(path):
    fm = _frontmatter(path)
    assert fm.get("name") == path.stem
    assert fm.get("model"), f"{path.name}: model missing"
    assert fm.get("model") != "inherit", f"{path.name}: model must not inherit the session's"
    assert fm.get("effort"), f"{path.name}: effort missing"
    # The one limit a test keeps (user, 2026-10-10: no extra-high effort, ever, on any model).
    # It sets nothing: which of the other levels a file uses is the file's own business.
    # A local project can opt in via `xhigh_allowed_projects` in gitignored database/config.json.
    prefix = path.stem.partition("--")[0] if "--" in path.stem else ""
    ruled_out = {"max"} if prefix in _xhigh_allowed_projects() else {"xhigh", "max"}
    assert fm.get("effort") not in ruled_out, f"{path.name}: effort {fm.get('effort')!r} is ruled out"


def test_scribe_takes_mechanical_work_and_document_edits():
    """Which model and effort it runs at is the file's own business: no test repeats them."""
    fm = _frontmatter(REPO / ".claude" / "agents" / "scribe.md")
    assert "document edits" in fm["description"]


@pytest.mark.parametrize("name", ["SKILL.md", "implementer-brief.md", "review-brief.md", "re-review-brief.md"])
def test_delegated_work_skill_files(name):
    text = (SKILL / name).read_text(encoding="utf-8")
    assert "Jesse Vincent" in text, f"{name}: the Superpowers credit is missing"


def test_skill_names_no_model_or_effort():
    """The procedure never tells the orchestrator which model or effort to use."""
    for path in SKILL.glob("*.md"):
        text = path.read_text(encoding="utf-8").lower()
        for word in ("opus", "sonnet", "haiku", "xhigh"):
            assert word not in text, f"{path.name} names {word}"


def test_sized_agents_exist():
    """SIMP-D1-200: one definition per size track; the unsized files are gone."""
    folder = REPO / ".claude" / "agents"
    for name in ("implementer-s", "implementer-m", "implementer-l",
                 "project-implementer-s", "project-implementer-m", "project-implementer-l",
                 "code-reviewer-m", "code-reviewer-l", "rechecker"):
        assert (folder / f"{name}.md").is_file(), name
    for name in ("implementer", "project-implementer", "code-reviewer", "code-reviewer-s"):
        assert not (folder / f"{name}.md").exists(), name


@pytest.mark.parametrize("name", ["prototyper", "project-prototyper"])
def test_fast_mode_agents_exist(name):
    """SIMP-D1-208: the two fast-mode builders, unsized, at opus medium, and fast mode only."""
    fm = _frontmatter(REPO / ".claude" / "agents" / f"{name}.md")
    assert (fm.get("model"), fm.get("effort")) == ("opus", "medium")
    assert fm["description"].startswith("Fast mode only (a ticket with a fast mark).")
    tools = {t.strip() for t in fm["tools"].split(",")}
    assert {"Edit", "Write", "Bash"} <= tools and "Agent" not in tools
    base = "implementer-m" if name == "prototyper" else "project-implementer-m"
    assert fm["tools"] == _frontmatter(REPO / ".claude" / "agents" / f"{base}.md")["tools"]
    assert "No tests, no lint, no suite" in _body(REPO / ".claude" / "agents" / f"{name}.md")


def test_skill_routes_every_size_to_an_existing_agent():
    """SIMP-D1-200: the procedure names the sized agents that exist, and its two-round cap."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    folder = REPO / ".claude" / "agents"
    for name in ("implementer-s", "implementer-m", "implementer-l", "code-reviewer-m",
                 "code-reviewer-l", "rechecker"):
        assert f"`{name}`" in text, name
        assert (folder / f"{name}.md").is_file(), name
    assert "at most 2 per review" in text
    assert "`rechecker`" in (SKILL / "re-review-brief.md").read_text(encoding="utf-8")


def _body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text.split("\n---\n", 1)[1]


@pytest.mark.parametrize("family", ["implementer-", "project-implementer-", "code-reviewer-"])
def test_size_variants_differ_only_in_their_settings(family):
    """SIMP-D1-200: the files of one family share their body and their tools, so an edit
    to one size that misses the others fails here."""
    paths = [p for p in AGENTS if p.stem.startswith(family) and "--" not in p.stem]
    assert len(paths) >= 2, family
    assert len({_body(p) for p in paths}) == 1, f"{family}*: bodies differ"
    assert len({_frontmatter(p)["tools"] for p in paths}) == 1, f"{family}*: tools differ"


@pytest.mark.parametrize("name", ["implementer-s", "project-implementer-s"])
def test_implementer_body_names_the_report_lists_the_skill_reads(name):
    """SIMP-D1-221: the S step reads Seen, not touched from the report and step 12 reads Live
    state. The body is the only text every launch gets, so it names both, as the brief does."""
    body = _body(REPO / ".claude" / "agents" / f"{name}.md")
    brief = (SKILL / "implementer-brief.md").read_text(encoding="utf-8")
    for heading in ("**Seen, not touched:**", "**Live state:**"):
        assert heading in body, f"{name}: {heading} is missing from the report format"
        assert heading in brief, f"implementer-brief.md: {heading} is missing"


@pytest.mark.parametrize("path", [p for p in AGENTS if "--" not in p.stem], ids=lambda p: p.stem)
def test_brain_agent_settings_are_allowed(path):
    """SIMP-D1-134: opus at low, medium or high; haiku only at high, except price-checker at low
    (SIMP-D1-239). SIMP-D1-212: Fable 5.2
    (full model id) at low, medium or high. Generated `*--*` files belong to their project's
    manifest and keep only the xhigh/max refusal above."""
    fm = _frontmatter(path)
    allowed = {"opus": {"low", "medium", "high"}, "haiku": {"high"},
               "claude-fable-5-2": {"low", "medium", "high"}}
    if path.stem == "price-checker":     # SIMP-D1-239: the one named Haiku-low exception (user, 2026-11-12)
        allowed = {"haiku": {"low"}}
    assert fm.get("model") in allowed, f"{path.name}: model {fm.get('model')!r}"
    assert fm.get("effort") in allowed[fm["model"]], f"{path.name}: {fm['model']} at {fm.get('effort')!r}"


def test_rechecker_is_report_only():
    """Write without Edit is what makes the agent guard keep its Write calls in .work/."""
    tools = {t.strip() for t in _frontmatter(REPO / ".claude" / "agents" / "rechecker.md")["tools"].split(",")}
    assert "Write" in tools and "Edit" not in tools and "Agent" not in tools
    assert not any(t.startswith("mcp__") or t == "ToolSearch" for t in tools)


def test_checklist_pass_dispatches_the_general_verifier():
    """SIMP-D2-191: the checklist pass splits over `verifier`, an engine-free report-only agent."""
    text = (REPO / ".claude" / "skills" / "checklist-pass" / "SKILL.md").read_text(encoding="utf-8")
    assert "over `verifier` agents" in text
    assert "playtest-verifier" not in text
    tools = {t.strip() for t in _frontmatter(REPO / ".claude" / "agents" / "verifier.md")["tools"].split(",")}
    # Write without Edit is what makes the agent guard keep its Write calls in .work/.
    assert "Write" in tools and "Edit" not in tools and "Agent" not in tools
    assert not any(t.startswith("mcp__") or t == "ToolSearch" for t in tools)


def test_researcher_can_run_pixelbrowse_and_stays_report_only():
    """SIMP-L3-083: the researcher reads pages as screenshots through the pixelbrowse runner, so it
    has Bash; it keeps Write without Edit (the report-only rule) and names the skill file it follows."""
    path = REPO / ".claude" / "agents" / "researcher.md"
    tools = {t.strip() for t in _frontmatter(path)["tools"].split(",")}
    assert {"Bash", "Write", "Read"} <= tools and "Edit" not in tools and "Agent" not in tools
    body = _body(path)
    assert ".claude/skills/pixelbrowse/SKILL.md" in body
    assert (REPO / ".claude" / "skills" / "pixelbrowse" / "SKILL.md").is_file()
