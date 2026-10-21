"""Agent definition files carry their own model and effort (SIMP-D1-079).

Model and effort are set only in `.claude/agents/*.md`: a definition that leaves either out
runs at the session's own, which is what the launch rules exist to prevent.
"""
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
AGENTS = sorted((REPO / ".claude" / "agents").glob("*.md"))
SKILL = REPO / ".claude" / "skills" / "delegated-work"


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
    assert fm.get("effort") not in {"xhigh", "max"}, f"{path.name}: effort {fm.get('effort')!r} is ruled out"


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


def test_skill_sends_brain_code_to_the_implementer():
    """SIMP-D1-085: the procedure names who builds the brain's own code, and that agent exists."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert "goes to `implementer`" in text
    assert (REPO / ".claude" / "agents" / "implementer.md").is_file()


def test_checklist_pass_dispatches_the_general_verifier():
    """SIMP-D2-191: the checklist pass splits over `verifier`, an engine-free report-only agent."""
    text = (REPO / ".claude" / "skills" / "checklist-pass" / "SKILL.md").read_text(encoding="utf-8")
    assert "over `verifier` agents" in text
    assert "playtest-verifier" not in text
    tools = {t.strip() for t in _frontmatter(REPO / ".claude" / "agents" / "verifier.md")["tools"].split(",")}
    # Write without Edit is what makes the agent guard keep its Write calls in .work/.
    assert "Write" in tools and "Edit" not in tools and "Agent" not in tools
    assert not any(t.startswith("mcp__") or t == "ToolSearch" for t in tools)
