"""Tests for Antigravity CLI lifecycle hooks adapter and .agents/hooks.json (SIMP-D2-276)."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills"))

import antigravity_hooks as agy_hooks  # noqa: E402


# ── Tool translation ──────────────────────────────────────────────────────────


def test_translate_tool_call_core_tools():
    assert agy_hooks.translate_tool_call({
        "name": "run_command",
        "args": {"CommandLine": "pytest -q", "toolSummary": "Run tests"},
    }) == ("Bash", {"command": "pytest -q", "description": "Run tests"})

    assert agy_hooks.translate_tool_call({
        "name": "edit_file",
        "args": {"Path": "src/a.py"},
    }) == ("Edit", {"file_path": "src/a.py"})

    assert agy_hooks.translate_tool_call({
        "name": "write_file",
        "args": {"Path": "src/b.py"},
    }) == ("Write", {"file_path": "src/b.py"})

    assert agy_hooks.translate_tool_call({
        "name": "read_file",
        "args": {"Path": "docs/rules/640-file-sweep.md"},
    }) == ("Read", {"file_path": "docs/rules/640-file-sweep.md"})

    # Partial read_file translates StartLine/EndLine/ByteOffset so evidence_capture knows it is not whole (SIMP-D4-015)
    assert agy_hooks.translate_tool_call({
        "name": "read_file",
        "args": {"Path": "docs/rules/640-file-sweep.md", "StartLine": 1, "EndLine": 50},
    }) == ("Read", {"file_path": "docs/rules/640-file-sweep.md", "offset": 1, "limit": 50})

    assert agy_hooks.translate_tool_call({
        "name": "read_file",
        "args": {"Path": "docs/rules/640-file-sweep.md", "StartLine": 25},
    }) == ("Read", {"file_path": "docs/rules/640-file-sweep.md", "offset": 25})

    assert agy_hooks.translate_tool_call({
        "name": "read_file",
        "args": {"Path": "docs/rules/640-file-sweep.md", "ByteOffset": 46080},
    }) == ("Read", {"file_path": "docs/rules/640-file-sweep.md", "offset": 46080})

    # Legacy fallback when "args" is absent and "arguments" is supplied
    assert agy_hooks.translate_tool_call({
        "name": "edit_file",
        "arguments": {"Path": "src/legacy.py"},
    }) == ("Edit", {"file_path": "src/legacy.py"})

    # "args" takes precedence over "arguments" when both are present (even if args={})
    assert agy_hooks.translate_tool_call({
        "name": "edit_file",
        "args": {"Path": "src/real.py"},
        "arguments": {"Path": "src/ignored.py"},
    }) == ("Edit", {"file_path": "src/real.py"})


def test_translate_tool_call_invoke_subagent_model_handling():
    # Omitted Model -> no "model" key
    name, args = agy_hooks.translate_tool_call({
        "name": "invoke_subagent",
        "args": {"TypeName": "implementer-m", "Role": "Build piece", "Prompt": "Do it"},
    })
    assert name == "Agent"
    assert args == {"subagent_type": "implementer-m", "description": "Build piece", "prompt": "Do it"}
    assert "model" not in args

    # Default "inherit" -> NOT an override, no "model" key
    name, args = agy_hooks.translate_tool_call({
        "name": "invoke_subagent",
        "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do", "Model": "inherit"},
    })
    assert "model" not in args

    # Explicit override -> preserved so agent_guard.py catches it
    name, args = agy_hooks.translate_tool_call({
        "name": "invoke_subagent",
        "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do", "Model": "flash"},
    })
    assert args["model"] == "flash"


@pytest.mark.parametrize("builtin_type", ["browser", "image-generator"])
def test_invoke_subagent_antigravity_builtins_reach_agent_guard(builtin_type):
    import agent_guard

    allowed_models = [{}, {"Model": "inherit"}]
    if builtin_type == "browser":
        # Antigravity's built-in browser prompt defaults to Model="flash" (SIMP-D4-015)
        allowed_models.append({"Model": "flash"})
    for model_args in allowed_models:
        tool_name, tool_input = agy_hooks.translate_tool_call({
            "name": "invoke_subagent",
            "args": {"TypeName": builtin_type, "Role": "Check page", "Prompt": "Inspect", **model_args},
        })
        assert tool_name == "Agent"
        decision = agent_guard.decide_launch(tool_input, {}, lambda _: None)
        assert (decision["kind"], decision["reason"], decision["agent_type"]) == (
            "allow", "allow-list", builtin_type
        )

    denied_model = "pro" if builtin_type == "browser" else "flash"
    tool_name, tool_input = agy_hooks.translate_tool_call({
        "name": "invoke_subagent",
        "args": {"TypeName": builtin_type, "Role": "Check page", "Prompt": "Inspect", "Model": denied_model},
    })
    assert tool_name == "Agent"
    decision = agent_guard.decide_launch(tool_input, {}, lambda _: None)
    assert (decision["kind"], decision["reason"]) == ("deny", "own-model")


def test_translate_tool_call_strips_expected_model_only():
    name, args = agy_hooks.translate_tool_call(
        {
            "name": "invoke_subagent",
            "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do", "Model": "Gemini Helium (High)"},
        },
        expected_model="Gemini Helium (High)",
    )
    assert name == "Agent"
    assert "model" not in args

    _, mismatch = agy_hooks.translate_tool_call(
        {
            "name": "invoke_subagent",
            "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do", "Model": "flash"},
        },
        expected_model="Gemini Helium (High)",
    )
    assert mismatch["model"] == "flash"


def _write_pinned_model_map(root: Path) -> None:
    map_path = root / ".agents" / "model_map.json"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(
        json.dumps({
            "version": 1,
            "brain_roles": {
                "implementer-m": "Gemini Helium (High)",
                "neo": "Gemini Neon (XHigh)",
                "legacy-tier": "flash",
            },
            "project_default_rules": {
                "opus_or_fable_high": "Gemini Neon (High)",
                "opus_or_fable_medium": "Gemini Neon (Medium)",
                "haiku_high": "Gemini Helium (High)",
                "haiku_low": "Gemini Helium (High)",
            },
            "project_role_overrides": {
                "demo--override": "Gemini Carbon (High)",
            },
            "tool_map": {"Read": ["read_file"]},
            "mcp_tools": [],
            "all_tools": ["read_file"],
        }),
        encoding="utf-8",
    )


def test_pre_tool_use_pinned_invoke_model_brain_role(tmp_path, monkeypatch):
    import agent_guard

    root = _make_fake_repo(tmp_path, ["agent_guard.py", "rule_guard.py"])
    _write_pinned_model_map(root)
    seen = []

    definitions = {"implementer-m": {"model": "opus", "effort": "medium", "tools": ["Read", "Edit"]}}

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        name = Path(cmd[1]).name
        payload = json.loads(input.decode("utf-8"))
        seen.append((name, payload))
        if name == "agent_guard.py":
            # Verify agent_guard.decide_launch still runs and catches report-name even with pinned model stripped
            d = agent_guard.decide_launch(payload["tool_input"], definitions, lambda _: None)
            if d["kind"] == "deny":
                return SimpleNamespace(
                    returncode=0,
                    stdout=json.dumps({
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "permissionDecision": "deny",
                            "permissionDecisionReason": f"Agent guard: {d['message']}",
                        }
                    }).encode("utf-8"),
                )
        return SimpleNamespace(returncode=0, stdout=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    # 1. Matching Model -> allowed, model stripped before agent_guard.py, and agent_guard + rule_guard still run
    out_ok = agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "TypeName": "implementer-m",
                    "Role": "Build piece",
                    "Prompt": "Write to .work/SIMP-D1-337/build-report.md",
                    "Model": "Gemini Helium (High)",
                },
            },
        },
        repo_root=root,
    )
    assert out_ok == {"decision": "allow"}
    assert [s[0] for s in seen] == ["agent_guard.py", "rule_guard.py"]
    assert "model" not in seen[0][1]["tool_input"]

    # 2. Matching Model with bad report name -> agent_guard still catches and denies report-name
    seen.clear()
    out_bad_report = agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {
                    "TypeName": "implementer-m",
                    "Role": "Build piece",
                    "Prompt": "Write to .work/SIMP-D1-337/report.md",
                    "Model": "Gemini Helium (High)",
                },
            },
        },
        repo_root=root,
    )
    assert out_bad_report["decision"] == "deny"
    assert "report.md" in out_bad_report["reason"]

    # 3. Missing Model, "inherit", or wrong Model -> denied before running child scripts
    for bad_model_args in ({}, {"Model": "inherit"}, {"Model": "Gemini Neon (XHigh)"}, {"Model": "flash"}):
        seen.clear()
        out_bad = agy_hooks.handle_event(
            "PreToolUse",
            {
                "conversationId": "c1",
                "toolCall": {
                    "name": "invoke_subagent",
                    "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do", **bad_model_args},
                },
            },
            repo_root=root,
        )
        assert out_bad["decision"] == "deny"
        assert "'implementer-m' requires Model='Gemini Helium (High)'" in out_bad["reason"]
        assert seen == []


def test_pre_tool_use_pinned_invoke_model_project_and_legacy_and_failopen(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["agent_guard.py", "rule_guard.py"])
    _write_pinned_model_map(root)
    claude_dir = root / ".claude" / "agents"
    claude_dir.mkdir(parents=True, exist_ok=True)
    (claude_dir / "demo--builder.md").write_text(
        "---\nname: demo--builder\ndescription: Builder.\nmodel: opus\neffort: high\n---\nBody.\n",
        encoding="utf-8",
    )

    seen = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        seen.append((Path(cmd[1]).name, json.loads(input.decode("utf-8"))))
        return SimpleNamespace(returncode=0, stdout=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    # Project role via project_default_rules
    assert agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "demo--builder", "Role": "Build", "Prompt": "Do", "Model": "Gemini Neon (High)"},
            },
        },
        repo_root=root,
    ) == {"decision": "allow"}
    assert "model" not in seen[-1][1]["tool_input"]

    bad_proj = agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "demo--builder", "Role": "Build", "Prompt": "Do"},
            },
        },
        repo_root=root,
    )
    assert bad_proj["decision"] == "deny"
    assert "'demo--builder' requires Model='Gemini Neon (High)'" in bad_proj["reason"]

    # Project role via project_role_overrides
    assert agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "demo--override", "Role": "Build", "Prompt": "Do", "Model": "Gemini Carbon (High)"},
            },
        },
        repo_root=root,
    ) == {"decision": "allow"}

    bad_ov = agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "demo--override", "Role": "Build", "Prompt": "Do", "Model": "Gemini Neon (High)"},
            },
        },
        repo_root=root,
    )
    assert bad_ov["decision"] == "deny"
    assert "'demo--override' requires Model='Gemini Carbon (High)'" in bad_ov["reason"]

    # Legacy tier role & built-in: non-default Model still reaches agent_guard as model override
    for role_name, model_arg in (("legacy-tier", "pro"), ("browser", "pro"), ("image-generator", "flash")):
        seen.clear()
        assert agy_hooks.handle_event(
            "PreToolUse",
            {
                "conversationId": "c1",
                "toolCall": {
                    "name": "invoke_subagent",
                    "args": {"TypeName": role_name, "Role": "Check", "Prompt": "Do", "Model": model_arg},
                },
            },
            repo_root=root,
        ) == {"decision": "allow"}
        assert seen[0][0] == "agent_guard.py"
        assert seen[0][1]["tool_input"]["model"] == model_arg

    # Missing .agents/model_map.json -> fails open to legacy behavior
    (root / ".agents" / "model_map.json").unlink()
    seen.clear()
    assert agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do"},
            },
        },
        repo_root=root,
    ) == {"decision": "allow"}
    assert seen[0][0] == "agent_guard.py"


def test_antigravity_hooks_lazy_import_and_fail_open_on_import_error(tmp_path, monkeypatch):
    # 1. Importing antigravity_hooks and handling non-invoke_subagent events never imports yaml/antigravity_agents
    skills_dir = str(REPO / "src" / "utils" / "agent_skills")
    probe_code = (
        "import json, pathlib, sys\n"
        "sys.modules['yaml'] = None\n"
        "sys.modules['antigravity_agents'] = None\n"
        f"sys.path.insert(0, {skills_dir!r})\n"
        "import antigravity_hooks\n"
        f"root = pathlib.Path({str(tmp_path)!r})\n"
        "print(json.dumps(antigravity_hooks.handle_event('SessionStart', {}, repo_root=root)))\n"
        "payload = {'toolCall': {'name': 'edit_file', 'args': {'Path': 'x.py'}}}\n"
        "print(json.dumps(antigravity_hooks.handle_event('PreToolUse', payload, repo_root=root)))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    assert proc.returncode == 0, f"stderr={proc.stderr!r}"
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert lines == [{}, {"decision": "allow"}]

    # 2. invoke_subagent fails open when importing antigravity_agents raises ImportError
    root = _make_fake_repo(tmp_path, ["agent_guard.py", "rule_guard.py"])
    _write_pinned_model_map(root)
    monkeypatch.setitem(sys.modules, "antigravity_agents", None)
    seen = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (seen.append(Path(cmd[1]).name), SimpleNamespace(returncode=0, stdout=b""))[1],
    )
    out = agy_hooks.handle_event(
        "PreToolUse",
        {
            "conversationId": "c1",
            "toolCall": {
                "name": "invoke_subagent",
                "args": {"TypeName": "implementer-m", "Role": "Build", "Prompt": "Do"},
            },
        },
        repo_root=root,
    )
    assert out == {"decision": "allow"}
    assert seen == ["agent_guard.py", "rule_guard.py"]


def test_read_file_partial_ranges_rejected_by_evidence_capture_whole_read():
    import evidence_capture

    _, whole = agy_hooks.translate_tool_call({"name": "read_file", "args": {"Path": "docs/rules/310-memory-tools.md"}})
    assert evidence_capture._whole_read(whole) is True

    for partial_args in (
        {"Path": "docs/rules/310-memory-tools.md", "StartLine": 1, "EndLine": 40},
        {"Path": "docs/rules/310-memory-tools.md", "StartLine": 10},
        {"Path": "docs/rules/310-memory-tools.md", "ByteOffset": 46080},
    ):
        _, partial = agy_hooks.translate_tool_call({"name": "read_file", "args": partial_args})
        assert evidence_capture._whole_read(partial) is False, partial_args


def test_translate_tool_call_mcp_and_unknown_passthrough():
    assert agy_hooks.translate_tool_call({
        "name": "call_mcp_tool",
        "args": {"ServerName": "unity", "ToolName": "run_tests", "Arguments": {"filter": "EditMode"}},
    }) == ("mcp__unity__run_tests", {"filter": "EditMode"})

    assert agy_hooks.translate_tool_call({
        "name": "call_mcp_tool",
        "args": {"ServerName": "", "ToolName": "x"},
    }) == ("call_mcp_tool", {})

    assert agy_hooks.translate_tool_call({
        "name": "custom_tool",
        "args": {"alpha": 1},
    }) == ("custom_tool", {"alpha": 1})


# ── Helpers for fake script runner ────────────────────────────────────────────


def _make_fake_repo(tmp_path: Path, scripts: list) -> Path:
    base = tmp_path / "src" / "utils" / "agent_skills"
    for rel in scripts:
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# stub\n", encoding="utf-8")
    return tmp_path


# ── SessionStart ──────────────────────────────────────────────────────────────


def test_session_start_inject_steps_and_empty(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/session_digest.py"])
    seen = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        seen.append((cmd, json.loads(input.decode("utf-8")), env))
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "systemMessage": "Latest greeting",
                "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "DIGEST BODY"},
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "SessionStart",
        {"conversationId": "conv-1", "cwd": "/work", "transcriptPath": "/tmp/t.jsonl"},
        repo_root=root,
    )
    assert out == {"injectSteps": [{"systemMessage": {"systemMessage": "DIGEST BODY"}}]}
    assert list(out.keys()) == ["injectSteps"]
    cmd, payload, env = seen[0]
    assert "--hook" in cmd
    assert payload == {
        "hook_event_name": "SessionStart",
        "source": "startup",
        "session_id": "conv-1",
        "cwd": "/work",
        "transcript_path": "/tmp/t.jsonl",
    }
    assert env["CLAUDE_PROJECT_DIR"] == str(root)
    assert env["PYTHONUTF8"] == "1"

    # Empty output -> {}
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b""),
    )
    assert agy_hooks.handle_event("SessionStart", {"conversationId": "conv-1"}, repo_root=root) == {}


# ── PreInvocation ─────────────────────────────────────────────────────────────


def test_pre_invocation_combines_and_debounces(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/protocol_gate.py", "memory/memory_recall.py"])
    calls = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        script_name = Path(cmd[1]).name
        calls.append((script_name, json.loads(input.decode("utf-8"))))
        if script_name == "protocol_gate.py":
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({
                    "systemMessage": "[mode: quick]",
                    "hookSpecificOutput": {"additionalContext": "<reading-step/>"},
                }).encode("utf-8"),
            )
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "hookSpecificOutput": {"additionalContext": "<memory-recall>m1</memory-recall>"},
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c1", "invocationNum": 0, "lastUserInput": "fix the bug"},
        repo_root=root,
    )
    assert out == {
        "injectSteps": [{"systemMessage": {"systemMessage": "<reading-step/>\n\n<memory-recall>m1</memory-recall>"}}]
    }
    assert [c[0] for c in calls] == ["protocol_gate.py", "memory_recall.py"]
    assert calls[0][1]["hook_event_name"] == "UserPromptSubmit"
    assert calls[0][1]["prompt"] == "fix the bug"

    # invocationNum > 0 short-circuits without invoking any child hook
    calls.clear()
    out_followup = agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c1", "invocationNum": 1, "lastUserInput": "fix the bug"},
        repo_root=root,
    )
    assert out_followup == {}
    assert calls == []


def test_pre_invocation_passes_memory_audit_blocks_through(tmp_path, monkeypatch):
    """SIMP-D2-285: PreInvocation joins protocol_gate audit toggle/status with
    memory_recall's <memory-audit> block into injectSteps, and stays quiet on
    0-recall turns."""
    root = _make_fake_repo(tmp_path, ["memory/protocol_gate.py", "memory/memory_recall.py"])

    gate_ctx = (
        "<memory-audit-toggle> Memory Audit is now ON </memory-audit-toggle>\n"
        "<memory-audit-status> memory audit: ON (1/2 alpha, 1/2 total unreviewed) </memory-audit-status>\n"
        "<reading-step/>"
    )
    recall_ctx = "<memory-recall>m1\n</memory-recall>\n\n<memory-audit>recall_log_id: #7</memory-audit>"

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        script_name = Path(cmd[1]).name
        if script_name == "protocol_gate.py":
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({
                    "systemMessage": "[memory-audit: ON]",
                    "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": gate_ctx},
                }).encode("utf-8"),
            )
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "systemMessage": "[memory-recall: ALPH-M-T9-001 unfiled]",
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": recall_ctx},
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c-audit", "invocationNum": 0, "lastUserInput": "memory audit on: check navmesh snap"},
        repo_root=root,
    )
    assert out == {
        "injectSteps": [{"systemMessage": {"systemMessage": f"{gate_ctx}\n\n{recall_ctx}"}}]
    }
    injected = out["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "<memory-audit-toggle>" in injected
    assert "<memory-audit-status>" in injected
    assert "<memory-audit>" in injected

    # Zero-recall turn while audit is ON: memory_recall emits empty stdout, status still passes through
    def fake_run_zero(cmd, input, capture_output, timeout, env, cwd):
        script_name = Path(cmd[1]).name
        if script_name == "protocol_gate.py":
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({
                    "hookSpecificOutput": {
                        "hookEventName": "UserPromptSubmit",
                        "additionalContext": "<memory-audit-status> ON </memory-audit-status>",
                    },
                }).encode("utf-8"),
            )
        return SimpleNamespace(returncode=0, stdout=b"")

    monkeypatch.setattr(subprocess, "run", fake_run_zero)
    out_zero = agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c-audit", "invocationNum": 0, "lastUserInput": "unrelated prompt"},
        repo_root=root,
    )
    assert out_zero == {
        "injectSteps": [{"systemMessage": {"systemMessage": "<memory-audit-status> ON </memory-audit-status>"}}]
    }


# ── PreToolUse ────────────────────────────────────────────────────────────────


def test_pre_tool_use_precedence_advisory_and_env(tmp_path, monkeypatch):
    all_guards = [
        "private_data_guard.py",
        "tickets/pretooluse_gate.py",
        "quick_loop_guard.py",
        "push_guard.py",
        "pip_guard.py",
        "rm_guard.py",
        "agent_guard.py",
        "rule_guard.py",
    ]
    root = _make_fake_repo(tmp_path, all_guards)
    seen = []

    def make_runner(responses):
        def fake_run(cmd, input, capture_output, timeout, env, cwd):
            name = Path(cmd[1]).name
            seen.append((name, json.loads(input.decode("utf-8")), env))
            resp = responses.get(name, {})
            return SimpleNamespace(returncode=0, stdout=json.dumps(resp).encode("utf-8") if resp else b"")
        return fake_run

    # Advisory-only pretooluse_gate -> {"decision": "allow"} with no leaked keys,
    # and queued for delivery on the next PreInvocation (SIMP-D4-015)
    seen.clear()
    monkeypatch.setattr(subprocess, "run", make_runner({
        "pretooluse_gate.py": {
            "systemMessage": "[ticket-gate: no ticket]",
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "<ticket-gate/>"},
        }
    }))
    out = agy_hooks.handle_event(
        "PreToolUse",
        {"conversationId": "c1", "toolCall": {"id": "tc1", "name": "edit_file", "args": {"Path": "a.py"}}},
        repo_root=root,
    )
    assert out == {"decision": "allow"}
    assert [s[0] for s in seen] == [
        "private_data_guard.py", "pretooluse_gate.py", "quick_loop_guard.py", "rule_guard.py"
    ]
    assert seen[0][2]["CLAUDE_PROJECT_DIR"] == str(root)
    assert seen[0][1]["tool_use_id"] == "tc1"

    # Next PreInvocation (even invocationNum > 0) drains the queued advisory once
    seen.clear()
    out_adv = agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c1", "invocationNum": 1, "lastUserInput": "edit"},
        repo_root=root,
    )
    assert out_adv == {"injectSteps": [{"systemMessage": {"systemMessage": "<ticket-gate/>"}}]}
    assert seen == []  # did not invoke protocol_gate or memory_recall on invocationNum > 0
    assert agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "c1", "invocationNum": 2, "lastUserInput": "edit"},
        repo_root=root,
    ) == {}

    # ask maps to {"decision": "ask", "reason": ...}
    seen.clear()
    monkeypatch.setattr(subprocess, "run", make_runner({
        "push_guard.py": {
            "hookSpecificOutput": {"permissionDecision": "ask", "permissionDecisionReason": "confirm push"}
        }
    }))
    out_ask = agy_hooks.handle_event(
        "PreToolUse",
        {"conversationId": "c1", "toolCall": {"name": "run_command", "args": {"CommandLine": "git push"}}},
        repo_root=root,
    )
    assert out_ask == {"decision": "ask", "reason": "confirm push"}

    # deny overrides ask and short-circuits remaining guards
    seen.clear()
    monkeypatch.setattr(subprocess, "run", make_runner({
        "push_guard.py": {
            "hookSpecificOutput": {"permissionDecision": "ask", "permissionDecisionReason": "confirm"}
        },
        "rm_guard.py": {
            "systemMessage": "[rm-guard: denied]",
            "hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": "bad rm"},
        },
        "rule_guard.py": {
            "hookSpecificOutput": {"permissionDecision": "deny", "permissionDecisionReason": "unread rule"}
        },
    }))
    out_deny = agy_hooks.handle_event(
        "PreToolUse",
        {"conversationId": "c1", "toolCall": {"name": "run_command", "args": {"CommandLine": "rm -rf /"}}},
        repo_root=root,
    )
    assert out_deny == {"decision": "deny", "reason": "bad rm"}
    assert "rule_guard.py" not in [s[0] for s in seen]


# ── PostToolUse ───────────────────────────────────────────────────────────────


def test_post_tool_use_passes_exit_status_and_returns_empty(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    payloads = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        payloads.append(json.loads(input.decode("utf-8")))
        return SimpleNamespace(returncode=0, stdout=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    out_ok = agy_hooks.handle_event(
        "PostToolUse",
        {"conversationId": "c1", "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}}},
        repo_root=root,
    )
    assert out_ok == {}
    assert payloads[-1]["tool_response"] == {}

    out_err = agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
            "error": "exit status 1",
        },
        repo_root=root,
    )
    assert out_err == {}
    assert payloads[-1]["tool_response"] == {"exit_code": 1, "is_error": True, "stderr": "exit status 1"}

    # MCP calls reach evidence_capture; invoke_subagent does not
    count_before = len(payloads)
    agy_hooks.handle_event(
        "PostToolUse",
        {"toolCall": {"name": "call_mcp_tool", "args": {"ServerName": "s", "ToolName": "t"}}},
        repo_root=root,
    )
    assert len(payloads) == count_before + 1

    agy_hooks.handle_event(
        "PostToolUse",
        {"toolCall": {"name": "invoke_subagent", "args": {"TypeName": "scribe"}}},
        repo_root=root,
    )
    assert len(payloads) == count_before + 1


def test_post_tool_use_reads_exit_code_and_stdout_from_transcript(tmp_path, monkeypatch):
    """SIMP-D4-015: run_command steps in Antigravity transcript.jsonl carry the real
    exit_code and stdout even when PostToolUse `error` is absent, enabling accurate
    commit capture and failed-test capture."""
    import evidence_capture

    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        "\n".join([
            json.dumps({
                "step_index": 12,
                "status": "DONE",
                "exit_code": 1,
                "content": "Command exited with code 1.\n\nCommand output:\n1 failed, 2 passed\n",
            }),
            json.dumps({
                "step_index": 14,
                "status": "DONE",
                "exit_code": 0,
                "content": "Command exited with code 0.\n\nCommand output:\n[git_commit] Committed: [develop abc1234] fix: x\n",
            }),
        ]) + "\n",
        encoding="utf-8",
    )

    payloads = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (payloads.append(json.loads(input.decode("utf-8"))), SimpleNamespace(returncode=0, stdout=b""))[1],
    )

    # Non-zero exit_code in transcript with no top-level `error` -> passed=0
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "stepIdx": 12,
            "transcriptPath": str(transcript),
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest tests/test_a.py"}},
        },
        repo_root=root,
    )
    resp_fail = payloads[-1]["tool_response"]
    assert resp_fail["exit_code"] == 1
    assert "1 failed" in resp_fail["stdout"]
    assert evidence_capture.passed_from_response("test", resp_fail) == 0

    # Commit command -> transcript stdout lets evidence_capture recognize passed=1
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "stepIdx": 14,
            "transcriptPath": str(transcript),
            "toolCall": {"name": "run_command", "args": {"CommandLine": 'git_commit.py commit -m "fix: x"'}},
        },
        repo_root=root,
    )
    resp_commit = payloads[-1]["tool_response"]
    assert resp_commit["exit_code"] == 0
    assert "[develop abc1234]" in resp_commit["stdout"]
    assert evidence_capture.passed_from_response("commit", resp_commit) == 1


def test_post_tool_use_parses_live_result_string_before_transcript(tmp_path, monkeypatch):
    """SIMP-D4-015: live Antigravity PostToolUse delivers command exit code and stdout
    in payload['result'] before the step lands in transcript_full.jsonl, with error=''."""
    import evidence_capture

    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    payloads = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (payloads.append(json.loads(input.decode("utf-8"))), SimpleNamespace(returncode=0, stdout=b""))[1],
    )

    # 1. Exit 0 commit output -> exit_code=0, stdout, passed=1 for commit
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": "Command exited with code 0.\n\nCommand output:\n[git_commit] Committed: [develop abc1234] fix: x\n",
            "toolCall": {"name": "run_command", "args": {"CommandLine": 'git_commit.py commit -m "fix: x"'}},
        },
        repo_root=root,
    )
    resp_ok = payloads[-1]["tool_response"]
    assert resp_ok["exit_code"] == 0
    assert "[develop abc1234]" in resp_ok["stdout"]
    assert evidence_capture.passed_from_response("commit", resp_ok) == 1

    # 2. Exit 2 with empty error and missing transcript step -> exit_code=2, passed=0
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "stepIdx": 92,
            "transcriptPath": str(tmp_path / "missing_transcript.jsonl"),
            "result": "Command exited with code 2.\n\nCommand output:\nres-fail\n",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest tests/test_a.py"}},
        },
        repo_root=root,
    )
    resp_fail = payloads[-1]["tool_response"]
    assert resp_fail["exit_code"] == 2
    assert "res-fail" in resp_fail["stdout"]
    assert evidence_capture.passed_from_response("test", resp_fail) == 0


def test_post_tool_use_result_truncated_header_sandbox_notice_and_anti_spoof(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    payloads = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (payloads.append(json.loads(input.decode("utf-8"))), SimpleNamespace(returncode=0, stdout=b""))[1],
    )

    # Truncated preview header + sandbox notice between exit line and Command output:
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": (
                "The tool's output was truncated...\n\n"
                "Here is a preview with the middle of the output truncated:\n"
                "Command exited with code 1.\n"
                "Sandbox notice: ran outside sandbox\n\n"
                "Command output:\nfailing test output\n"
            ),
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"]["exit_code"] == 1

    # Anti-spoof: exit 0 line inside Command output cannot override preamble exit 2
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": "Command exited with code 2.\n\nCommand output:\nCommand exited with code 0.\n",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"]["exit_code"] == 2

    # Anti-spoof: no preamble exit line, stdout contains "\nCommand exited with code 0." -> no exit_code extracted
    for no_preamble in (
        "Background notice\n\nCommand output:\nCommand exited with code 0.\n",
        "Command output:\nCommand exited with code 0.\n",
    ):
        agy_hooks.handle_event(
            "PostToolUse",
            {
                "conversationId": "c1",
                "error": "",
                "result": no_preamble,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
            },
            repo_root=root,
        )
        assert "exit_code" not in payloads[-1]["tool_response"]
        assert "stdout" in payloads[-1]["tool_response"]


def test_post_tool_use_backgrounded_crlf_oversized_dict_error_and_precedence(tmp_path, monkeypatch):
    import evidence_capture

    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    payloads = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (payloads.append(json.loads(input.decode("utf-8"))), SimpleNamespace(returncode=0, stdout=b""))[1],
    )

    # 1. Backgrounded run_command -> stdout forwarded, NO exit_code, passed_from_response is None
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": "Command is still running in the background with id task-1...",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    resp_bg = payloads[-1]["tool_response"]
    assert "exit_code" not in resp_bg
    assert "running in the background" in resp_bg["stdout"]
    assert evidence_capture.passed_from_response("test", resp_bg) is None

    # 2. CRLF line endings + oversized result -> keeps header + tail + parsed exit_code
    big_body = ("A" * 6000) + ("Z" * 12000) + "TAIL_MARKER"
    big_result = f"Command exited with code 2.\r\n\r\nCommand output:\r\n{big_body}\r\n"
    assert len(big_result) > agy_hooks.TRANSCRIPT_MAX_OUTPUT_CHARS
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": big_result,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    resp_big = payloads[-1]["tool_response"]
    assert resp_big["exit_code"] == 2
    assert len(resp_big["stdout"]) == agy_hooks.TRANSCRIPT_MAX_OUTPUT_CHARS
    assert resp_big["stdout"].startswith("Command exited with code 2.\r\n")
    assert "\n...\n" in resp_big["stdout"]
    assert "TAIL_MARKER" in resp_big["stdout"]

    # 3. Dict result -> exit_code, stdout, stderr
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "",
            "result": {"exitCode": 1, "output": "fail", "stderr": "err"},
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"] == {"exit_code": 1, "stdout": "fail", "stderr": "err"}

    # 4. error present together with result -> keeps is_error, stderr, stdout, non-zero exit_code
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "error": "command failed",
            "result": "Command exited with code 2.\n\nCommand output:\n1 failed\n",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"] == {
        "exit_code": 2,
        "is_error": True,
        "stderr": "command failed",
        "stdout": "Command exited with code 2.\n\nCommand output:\n1 failed\n",
    }

    # 5. result takes precedence over transcriptPath when both are present
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        json.dumps({"step_index": 5, "exit_code": 0, "content": "from-transcript"}) + "\n",
        encoding="utf-8",
    )
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "stepIdx": 5,
            "transcriptPath": str(transcript),
            "result": "Command exited with code 3.\n\nCommand output:\nfrom-result\n",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"]["exit_code"] == 3
    assert "from-result" in payloads[-1]["tool_response"]["stdout"]

    # 6. Empty result falls back to transcriptPath
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c1",
            "stepIdx": 5,
            "transcriptPath": str(transcript),
            "result": "",
            "toolCall": {"name": "run_command", "args": {"CommandLine": "pytest"}},
        },
        repo_root=root,
    )
    assert payloads[-1]["tool_response"] == {"exit_code": 0, "stdout": "from-transcript"}


# ── Stop ──────────────────────────────────────────────────────────────────────


def test_stop_runs_ingest_checks_continuation_and_actionable_only(tmp_path, monkeypatch):
    root = _make_fake_repo(
        tmp_path,
        ["conversation/conversation_ingest.py", "verification_stop.py", "doctor_stop.py"],
    )
    calls = []

    def make_runner(verify_msg=None, doctor_msg=None):
        def fake_run(cmd, input, capture_output, timeout, env, cwd):
            name = Path(cmd[1]).name
            calls.append((cmd, input))
            if name == "verification_stop.py" and verify_msg:
                return SimpleNamespace(returncode=0, stdout=json.dumps({"systemMessage": verify_msg}).encode("utf-8"))
            if name == "doctor_stop.py" and doctor_msg:
                return SimpleNamespace(returncode=0, stdout=json.dumps({"systemMessage": doctor_msg}).encode("utf-8"))
            return SimpleNamespace(returncode=0, stdout=b"")
        return fake_run

    # Routine healthy doctor -> allow (no extra turn)
    monkeypatch.setattr(subprocess, "run", make_runner(doctor_msg="[doctor: healthy, 2 warnings]"))
    out = agy_hooks.handle_event("Stop", {"conversationId": "c1", "continuationActive": False}, repo_root=root)
    assert out == {"decision": "allow"}
    assert "--quiet" in calls[0][0] and "--log" in calls[0][0]

    # Actionable verify-gate or DEGRADED doctor -> continue
    monkeypatch.setattr(
        subprocess,
        "run",
        make_runner(
            verify_msg="[verify-gate: 2 code edit(s) since last pass]",
            doctor_msg="[doctor: DEGRADED - hooks; run simplex doctor]",
        ),
    )
    out_cont = agy_hooks.handle_event("Stop", {"conversationId": "c1", "continuationActive": False}, repo_root=root)
    assert out_cont == {
        "decision": "continue",
        "reason": "[verify-gate: 2 code edit(s) since last pass]\n[doctor: DEGRADED - hooks; run simplex doctor]",
    }

    # continuationActive: true -> ALWAYS allow, never loop
    out_active = agy_hooks.handle_event("Stop", {"conversationId": "c1", "continuationActive": True}, repo_root=root)
    assert out_active == {"decision": "allow"}


# ── Fail-open ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("event,expected", [
    ("SessionStart", {}),
    ("PreInvocation", {}),
    ("PostToolUse", {}),
    ("PreToolUse", {"decision": "allow"}),
    ("Stop", {"decision": "allow"}),
    ("UnknownEvent", {}),
])
def test_fail_open_on_malformed_stdin(event, expected, capsys):
    rc = agy_hooks.main([event], stdin_bytes=b"{not valid json")
    assert rc == 0
    assert json.loads(capsys.readouterr().out) == expected


def test_fail_open_on_child_errors_and_timeouts(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/session_digest.py", "push_guard.py"])

    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1, stdout=b"traceback"))
    assert agy_hooks.handle_event("SessionStart", {}, repo_root=root) == {}

    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b"not json"))
    assert agy_hooks.handle_event(
        "PreToolUse",
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push"}}},
        repo_root=root,
    ) == {"decision": "allow"}

    def raise_timeout(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="x", timeout=15)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    assert agy_hooks.handle_event(
        "PreToolUse",
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "git push"}}},
        repo_root=root,
    ) == {"decision": "allow"}


def test_cli_subprocess_malformed_stdin_exits_zero():
    proc = subprocess.run(
        [sys.executable, str(REPO / "src" / "utils" / "agent_skills" / "antigravity_hooks.py"), "PreToolUse"],
        input=b"bad json",
        capture_output=True,
        timeout=15,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout.decode("utf-8")) == {"decision": "allow"}


# ── Repo .agents/hooks.json validation ────────────────────────────────────────


def test_repo_agents_hooks_json_schema_and_targets():
    hooks_path = REPO / ".agents" / "hooks.json"
    assert hooks_path.is_file(), ".agents/hooks.json missing"
    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and "simplex-mind" in data
    hooks = data["simplex-mind"]

    for ev in ("SessionStart", "PreInvocation", "Stop"):
        entries = hooks[ev]
        assert isinstance(entries, list) and entries
        for entry in entries:
            assert entry["type"] == "command"
            assert "antigravity_hooks.py" in entry["command"]
            assert ev in entry["command"]
            arms = [a.split(None, 1)[0] for a in entry["command"].split("||") if a.strip()]
            assert r"..\venv\Scripts\python.exe" in arms and "../venv/bin/python" in arms
            for fb in ("py", "python3", "python"):
                assert fb in arms
                assert arms.index(r"..\venv\Scripts\python.exe") < arms.index(fb)
                assert arms.index("../venv/bin/python") < arms.index(fb)

    for ev in ("PreToolUse", "PostToolUse"):
        groups = hooks[ev]
        assert isinstance(groups, list) and groups
        for group in groups:
            assert isinstance(group["matcher"], str) and group["matcher"]
            assert isinstance(group["hooks"], list) and group["hooks"]
            for entry in group["hooks"]:
                assert entry["type"] == "command"
                assert "antigravity_hooks.py" in entry["command"]
                assert ev in entry["command"]
                arms = [a.split(None, 1)[0] for a in entry["command"].split("||") if a.strip()]
                assert r"..\venv\Scripts\python.exe" in arms and "../venv/bin/python" in arms
                for fb in ("py", "python3", "python"):
                    assert fb in arms
                    assert arms.index(r"..\venv\Scripts\python.exe") < arms.index(fb)
                    assert arms.index("../venv/bin/python") < arms.index(fb)


def test_repo_agents_hooks_json_bare_clone_live_shell(tmp_path):
    hooks_data = json.loads((REPO / ".agents" / "hooks.json").read_text(encoding="utf-8"))
    cmd = hooks_data["simplex-mind"]["SessionStart"][0]["command"]
    (tmp_path / ".agents").mkdir()
    script = tmp_path / "src" / "utils" / "agent_skills" / "antigravity_hooks.py"
    script.parent.mkdir(parents=True)
    script.write_text(
        'import json, sys\nprint(json.dumps({"ok": True, "event": sys.argv[1]}))\n',
        encoding="utf-8",
    )
    argv = ["cmd", "/c", cmd] if sys.platform == "win32" else ["sh", "-c", cmd]
    proc = subprocess.run(
        argv,
        cwd=str(tmp_path / ".agents"),
        input=json.dumps({"conversationId": "bare-test"}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r} stderr={proc.stderr!r}"
    assert json.loads(proc.stdout.strip()) == {"ok": True, "event": "SessionStart"}


# ── SIMP-D1-341 piece 2: conversation env propagation & subagent follow rows ──


def test_child_env_sets_antigravity_conversation_and_root_ids(tmp_path):
    env = agy_hooks._child_env(
        tmp_path,
        {"conversationId": "conv-sub", "rootConversationId": "conv-root"},
    )
    assert env["CLAUDE_PROJECT_DIR"] == str(tmp_path)
    assert env["PYTHONUTF8"] == "1"
    assert env["ANTIGRAVITY_CONVERSATION_ID"] == "conv-sub"
    assert env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] == "conv-root"

    # snake_case fallback keys also work
    env_snake = agy_hooks._child_env(
        tmp_path,
        {"session_id": "conv-2", "root_conversation_id": "conv-root-2"},
    )
    assert env_snake["ANTIGRAVITY_CONVERSATION_ID"] == "conv-2"
    assert env_snake["ANTIGRAVITY_ROOT_CONVERSATION_ID"] == "conv-root-2"

    # Without payload (backward-compatible signature) neither var is invented
    env_plain = agy_hooks._child_env(tmp_path)
    assert "ANTIGRAVITY_CONVERSATION_ID" not in env_plain
    assert "ANTIGRAVITY_ROOT_CONVERSATION_ID" not in env_plain


@pytest.mark.parametrize("event,payload,scripts", [
    (
        "SessionStart",
        {"conversationId": "c-start", "rootConversationId": "c-root"},
        ["memory/session_digest.py"],
    ),
    (
        "PreInvocation",
        {"conversationId": "c-inv", "rootConversationId": "c-root", "invocationNum": 0, "lastUserInput": "hi"},
        ["memory/protocol_gate.py", "memory/memory_recall.py"],
    ),
    (
        "PreToolUse",
        {"conversationId": "c-pre", "rootConversationId": "c-root",
         "toolCall": {"name": "run_command", "args": {"CommandLine": "echo hi"}}},
        ["private_data_guard.py", "quick_loop_guard.py", "push_guard.py", "pip_guard.py", "rm_guard.py",
         "rule_guard.py"],
    ),
    (
        "PostToolUse",
        {"conversationId": "c-post", "rootConversationId": "c-root",
         "toolCall": {"name": "run_command", "args": {"CommandLine": "echo hi"}}},
        ["evidence_capture.py"],
    ),
    (
        "Stop",
        {"conversationId": "c-stop", "rootConversationId": "c-root"},
        ["conversation/conversation_ingest.py", "verification_stop.py", "doctor_stop.py"],
    ),
])
def test_handle_event_propagates_conversation_env_to_child_scripts(tmp_path, monkeypatch, event, payload, scripts):
    root = _make_fake_repo(tmp_path, scripts)
    envs = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        envs.append(env)
        return SimpleNamespace(returncode=0, stdout=b"{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    agy_hooks.handle_event(event, payload, repo_root=root)
    assert len(envs) == len(scripts)
    for env in envs:
        assert env["ANTIGRAVITY_CONVERSATION_ID"] == payload["conversationId"]
        assert env["ANTIGRAVITY_ROOT_CONVERSATION_ID"] == payload["rootConversationId"]


def test_ensure_subagent_follow_writes_row_only_for_distinct_root(tmp_path, monkeypatch):
    from memory import hook_state

    root = _make_fake_repo(tmp_path, ["memory/session_digest.py"])
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b"{}"))

    # Root turn (no rootConversationId, or equal to conversationId) writes no follow row
    agy_hooks.handle_event("SessionStart", {"conversationId": "tab-root"}, repo_root=root)
    assert not hook_state.agy_row_exists("tab-root")
    agy_hooks.handle_event(
        "SessionStart",
        {"conversationId": "tab-root", "rootConversationId": "tab-root"},
        repo_root=root,
    )
    assert not hook_state.agy_row_exists("tab-root")

    # Delegated subagent with distinct rootConversationId writes a follow row
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "sub-1", "rootConversationId": "tab-root", "invocationNum": 0, "lastUserInput": "go"},
        repo_root=root,
    )
    status, rec = hook_state.read_agy_record("sub-1")
    assert status == "ok" and rec["follow"] == "tab-root" and rec["by"] == "child"

    # Existing row is never overwritten
    assert hook_state.set_agy_project("sub-existing", "alpha", "use")
    agy_hooks._ensure_subagent_follow({"conversationId": "sub-existing", "rootConversationId": "tab-root"}, root)
    status, rec = hook_state.read_agy_record("sub-existing")
    assert status == "ok" and rec["project"] == "alpha" and "follow" not in rec

    # Env fallback for ANTIGRAVITY_ROOT_CONVERSATION_ID also works
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "tab-root")
    agy_hooks._ensure_subagent_follow({"conversationId": "sub-env"}, root)
    status, rec = hook_state.read_agy_record("sub-env")
    assert status == "ok" and rec["follow"] == "tab-root" and rec["by"] == "child"

    # Fail-open when hook_state raises
    monkeypatch.setattr(hook_state, "agy_row_exists", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    agy_hooks._ensure_subagent_follow({"conversationId": "sub-fail", "rootConversationId": "tab-root"}, root)


# ── SIMP-D1-343: read_file cap forwarding, preamble parsing & end-to-end ─────


def test_post_tool_use_read_file_enriches_cap_args_path_and_showing(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    rel = Path("docs/sample.md")
    full = tmp_path / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text("hello\n", encoding="utf-8")

    payloads = []
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, input, **kw: (payloads.append(json.loads(input.decode("utf-8"))), SimpleNamespace(returncode=0, stdout=b""))[1],
    )

    # Relative path resolved against cwd, metadata lines skipped, valid ints forwarded, bool ignored
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c-read",
            "cwd": str(tmp_path),
            "result": "Created At: 2026-12-29\nCompleted At: 2026-12-29\nShowing lines 1-46 of 120\nbody text\n",
            "toolCall": {
                "name": "read_file",
                "args": {"Path": str(rel), "StartLine": 1, "EndLine": True, "ByteOffset": 0},
            },
        },
        repo_root=root,
    )
    ti = payloads[-1]["tool_input"]
    assert ti["file_path"] == str(full)
    assert ti["read_cap"] == {"max_lines": agy_hooks.AGY_READ_MAX_LINES, "max_bytes": agy_hooks.AGY_READ_MAX_BYTES}
    assert ti["start_line"] == 1
    assert "end_line" not in ti  # bool rejected
    assert ti["byte_offset"] == 0
    assert ti["showing"] == [1, 46, 120]

    # Anti-spoof: Showing lines header appearing after body text must NOT parse
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c-read",
            "cwd": str(tmp_path),
            "result": "Normal file content line 1\nShowing lines 1-999 of 999\nmore content\n",
            "toolCall": {"name": "read_file", "args": {"Path": str(full)}},
        },
        repo_root=root,
    )
    assert "showing" not in payloads[-1]["tool_input"]
    assert "showing_bytes" not in payloads[-1]["tool_input"]

    # Live Antigravity truncated read_file header: Partial read (...) + Showing bytes (...)
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c-read",
            "cwd": str(tmp_path),
            "result": (
                "Partial read (lines 1-800 of 1166). Showing bytes 0-46070 of 116545 in this line range, "
                "truncated at the 46080-byte limit. To read the rest of this line range, call this tool "
                "again with the same StartLine and EndLine and ByteOffset=46070.\nbody\n"
            ),
            "toolCall": {"name": "read_file", "args": {"Path": str(full), "StartLine": 1, "EndLine": 800}},
        },
        repo_root=root,
    )
    ti_partial = payloads[-1]["tool_input"]
    assert ti_partial["showing"] == [1, 800, 1166]
    assert ti_partial["showing_bytes"] == [0, 46070]

    # Anti-spoof: Partial read header inside file body must NOT parse
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "c-read",
            "cwd": str(tmp_path),
            "result": (
                "Normal file content line 1\n"
                "Partial read (lines 1-800 of 800). Showing bytes 0-46080 of 46080 in this line range.\n"
            ),
            "toolCall": {"name": "read_file", "args": {"Path": str(full)}},
        },
        repo_root=root,
    )
    assert "showing" not in payloads[-1]["tool_input"]
    assert "showing_bytes" not in payloads[-1]["tool_input"]


def test_post_tool_use_read_file_end_to_end_with_evidence_capture(tmp_path, monkeypatch):
    import contextlib
    import io
    import evidence_capture
    from memory import hook_state

    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "hooks.db")
    root = _make_fake_repo(tmp_path, ["evidence_capture.py"])
    ref = tmp_path / "AGENTS.md.ref"
    content = "a" * 50_000
    ref.write_text(content, encoding="utf-8")
    hook_state.set_state(
        hook_state.REF_FILE_HOOK,
        "agy-e2e",
        {"mode": "read", "path": ref.as_posix(), "lines": 1, "read_at": None},
    )

    def run_real_evidence_capture(cmd, input, **kw):
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(input)))
        with contextlib.redirect_stdout(io.StringIO()):
            rc = evidence_capture.main()
        return SimpleNamespace(returncode=rc, stdout=b"")

    monkeypatch.setattr(subprocess, "run", run_real_evidence_capture)

    def _coverage_rows():
        con = hook_state.get_connection()
        try:
            return con.execute(
                "SELECT hook, state FROM hook_session_state WHERE session_id = ? AND hook LIKE ?",
                ("agy-e2e", f"{evidence_capture.READ_COVERAGE_HOOK}:%"),
            ).fetchall()
        finally:
            con.close()

    # (c) Errored read_file leaves REF_FILE_HOOK unread and records no coverage
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "agy-e2e",
            "cwd": str(tmp_path),
            "error": "permission denied",
            "toolCall": {"name": "read_file", "args": {"Path": str(ref)}},
        },
        repo_root=root,
    )
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-e2e")["read_at"] is None
    assert _coverage_rows() == []

    # (a) Parameterless read of >46,080 B ref file leaves REF_FILE_HOOK unread and writes a per-file row
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "agy-e2e",
            "cwd": str(tmp_path),
            "result": "Showing lines 1-1 of 1\n" + "a" * 46_080,
            "toolCall": {"name": "read_file", "args": {"Path": str(ref)}},
        },
        repo_root=root,
    )
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-e2e")["read_at"] is None
    assert len(_coverage_rows()) == 1

    # (b) Subsequent ByteOffset chunk clears REF_FILE_HOOK and deletes the per-file row
    agy_hooks.handle_event(
        "PostToolUse",
        {
            "conversationId": "agy-e2e",
            "cwd": str(tmp_path),
            "result": "Showing lines 1-1 of 1\n" + "a" * 3_920,
            "toolCall": {"name": "read_file", "args": {"Path": str(ref), "ByteOffset": 46_080}},
        },
        repo_root=root,
    )
    assert hook_state.get_state(hook_state.REF_FILE_HOOK, "agy-e2e")["read_at"] is not None
    assert _coverage_rows() == []


# ── SIMP-D1-348: root detection, mismatch guard & PreInvocation agy_tab sync ─


def test_is_root_session_uses_payload_not_stale_env(monkeypatch):
    monkeypatch.setenv("ANTIGRAVITY_ROOT_CONVERSATION_ID", "stale-env-root")
    assert agy_hooks._is_root_session({"conversationId": "c1"}) is True
    assert agy_hooks._is_root_session({"conversationId": "c1", "rootConversationId": "c1"}) is True
    assert agy_hooks._is_root_session({"conversationId": "c2", "rootConversationId": "c1"}) is False
    assert agy_hooks._is_root_session({"session_id": "c2", "root_conversation_id": "c1"}) is False
    assert agy_hooks._is_root_session({}) is False
    assert agy_hooks._is_root_session({"conversationId": "   "}) is False


def test_mismatch_guard_sets_simplex_agy_no_tab_before_child_env_overwrite(tmp_path, monkeypatch):
    # Mismatched env vs payload -> SIMPLEX_AGY_NO_TAB=1 set before ANTIGRAVITY_CONVERSATION_ID overwrite
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "live-tab-conv")
    payload = {"conversationId": "hand-run-conv"}
    assert agy_hooks._is_mismatched_invocation(payload) is True
    env = agy_hooks._child_env(tmp_path, payload)
    assert env["SIMPLEX_AGY_NO_TAB"] == "1"
    assert env["ANTIGRAVITY_CONVERSATION_ID"] == "hand-run-conv"

    # Matching env vs payload -> no suppression
    matching = {"conversationId": "live-tab-conv"}
    assert agy_hooks._is_mismatched_invocation(matching) is False
    env_match = agy_hooks._child_env(tmp_path, matching)
    assert "SIMPLEX_AGY_NO_TAB" not in env_match

    # Unset env -> no suppression
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID")
    assert agy_hooks._is_mismatched_invocation(payload) is False
    env_unset = agy_hooks._child_env(tmp_path, payload)
    assert "SIMPLEX_AGY_NO_TAB" not in env_unset


def test_pre_invocation_syncs_agy_tab_on_resume_and_skips_when_current_or_guarded(tmp_path, monkeypatch):
    from memory import hook_state

    root = _make_fake_repo(tmp_path, ["memory/protocol_gate.py", "memory/memory_recall.py"])
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=b"{}"))
    monkeypatch.setattr(hook_state, "_find_agy_ancestor", lambda: (321, "654"))

    # Seed tab pointing at conv-A
    assert hook_state.set_agy_tab("agy-321-654", "conv-A")

    # 1. /resume of conv-B fires PreInvocation(invocationNum=0) -> updates agy_tab to conv-B
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "conv-B", "invocationNum": 0, "lastUserInput": "continue"},
        repo_root=root,
    )
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-B")

    # 2. Steady-state turn on conv-B: fast path skips set_agy_tab (zero writes!)
    writes = []
    real_set = hook_state.set_agy_tab
    monkeypatch.setattr(hook_state, "set_agy_tab", lambda k, s: writes.append((k, s)) or real_set(k, s))
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "conv-B", "invocationNum": 0, "lastUserInput": "next"},
        repo_root=root,
    )
    assert writes == []

    # 3. invocationNum > 0 skips sync
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "conv-C", "invocationNum": 1, "lastUserInput": "tool step"},
        repo_root=root,
    )
    assert writes == []
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-B")

    # 4. Delegated subagent skips sync
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "sub-1", "rootConversationId": "conv-B", "invocationNum": 0, "lastUserInput": "go"},
        repo_root=root,
    )
    assert writes == []
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-B")

    # 5. Mismatched env skips sync
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "conv-B")
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "fake-conv", "invocationNum": 0, "lastUserInput": "hand run"},
        repo_root=root,
    )
    assert writes == []
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-B")
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID")

    # 6. SIMPLEX_AGY_NO_TAB=1 skips sync
    monkeypatch.setenv("SIMPLEX_AGY_NO_TAB", "1")
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "conv-D", "invocationNum": 0, "lastUserInput": "suppressed"},
        repo_root=root,
    )
    assert writes == []
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-B")
    monkeypatch.delenv("SIMPLEX_AGY_NO_TAB")

    # 7. Omitted invocationNum (None) on root conv-E still syncs
    agy_hooks.handle_event(
        "PreInvocation",
        {"conversationId": "conv-E", "lastUserInput": "resumed"},
        repo_root=root,
    )
    assert writes == [("agy-321-654", "conv-E")]
    assert hook_state.read_agy_tab("agy-321-654") == ("ok", "conv-E")


# ── SIMP-D1-348 Piece 2: root-only --agy-inline-ref & 2-step injectSteps ─────


def test_session_start_root_emits_two_inject_steps_ref_first(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/session_digest.py"])
    seen_cmds = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        seen_cmds.append(cmd)
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "systemMessage": "Latest greeting",
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "refContext": "## Project Ref File\nSTATIC REF\n",
                    "additionalContext": "# Session Digest\nDYNAMIC DIGEST\n",
                },
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "SessionStart",
        {"conversationId": "root-conv-1"},
        repo_root=root,
    )
    assert "--hook" in seen_cmds[0]
    assert "--agy-inline-ref" in seen_cmds[0]
    assert out == {
        "injectSteps": [
            {"systemMessage": {"systemMessage": "## Project Ref File\nSTATIC REF\n"}},
            {"systemMessage": {"systemMessage": "# Session Digest\nDYNAMIC DIGEST\n"}},
        ]
    }


def test_session_start_root_without_ref_context_emits_single_step(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/session_digest.py"])
    seen_cmds = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        seen_cmds.append(cmd)
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "systemMessage": "Latest greeting",
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": "DIGEST ONLY",
                },
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "SessionStart",
        {"conversationId": "root-conv-2"},
        repo_root=root,
    )
    assert "--agy-inline-ref" in seen_cmds[0]
    assert out == {"injectSteps": [{"systemMessage": {"systemMessage": "DIGEST ONLY"}}]}


def test_session_start_delegated_subagent_omits_agy_inline_ref(tmp_path, monkeypatch):
    root = _make_fake_repo(tmp_path, ["memory/session_digest.py"])
    seen_cmds = []

    def fake_run(cmd, input, capture_output, timeout, env, cwd):
        seen_cmds.append(cmd)
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": "SUBAGENT DIGEST",
                },
            }).encode("utf-8"),
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = agy_hooks.handle_event(
        "SessionStart",
        {"conversationId": "sub-conv-1", "rootConversationId": "root-conv-1"},
        repo_root=root,
    )
    assert "--hook" in seen_cmds[0]
    assert "--agy-inline-ref" not in seen_cmds[0]
    assert out == {"injectSteps": [{"systemMessage": {"systemMessage": "SUBAGENT DIGEST"}}]}
