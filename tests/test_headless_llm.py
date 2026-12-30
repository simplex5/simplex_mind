"""Tests for shared configurable headless LLM backend (SIMP-D1-331)."""

import json
import sys
import types
from pathlib import Path

import pytest

SKILLS_DIR = Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills"
if str(SKILLS_DIR) not in sys.path:
    sys.path.insert(0, str(SKILLS_DIR))
if str(SKILLS_DIR / "memory") not in sys.path:
    sys.path.insert(0, str(SKILLS_DIR / "memory"))

import agent_bench  # noqa: E402
import distiller  # noqa: E402
import headless_llm  # noqa: E402
import recall_eval  # noqa: E402


def test_configured_backend_precedence(tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"headless_backend": "hermes"}), encoding="utf-8")
    monkeypatch.delenv(headless_llm.ENV_VAR, raising=False)
    assert headless_llm.configured_backend(config_path=cfg) == "hermes"

    monkeypatch.setenv(headless_llm.ENV_VAR, "agy")
    assert headless_llm.configured_backend(config_path=cfg) == "agy"
    assert headless_llm.configured_backend("codex", config_path=cfg) == "codex"

    with pytest.raises(ValueError, match="unsupported headless backend"):
        headless_llm.configured_backend("nope", config_path=cfg)


def test_resolve_backend_auto_falls_back_when_claude_absent(monkeypatch, tmp_path):
    monkeypatch.delenv(headless_llm.ENV_VAR, raising=False)
    cfg = tmp_path / "missing.json"

    def only_hermes(name):
        return "/usr/local/bin/hermes" if name == "hermes" else None

    resolved, exe, requested = headless_llm.resolve_backend(which=only_hermes, config_path=cfg)
    assert (resolved, exe, requested) == ("hermes", "/usr/local/bin/hermes", "auto")

    resolved2, exe2, req2 = headless_llm.resolve_backend(which=lambda _: None, config_path=cfg)
    assert (resolved2, exe2, req2) == (None, None, "auto")
    msg = headless_llm.missing_backend_message(req2)
    assert "headless LLM CLI not found on PATH" in msg and "hermes" in msg and "agy" in msg


def test_build_prompt_cmd_all_backends():
    assert headless_llm.build_prompt_cmd(
        "claude", "/bin/claude", model="m", effort="low", max_budget_usd=0.3, no_tools=True
    ) == ["/bin/claude", "-p", "--no-session-persistence", "--output-format", "json",
          "--model", "m", "--effort", "low", "--max-budget-usd", "0.30", "--tools", ""]
    assert headless_llm.build_prompt_cmd(
        "agy", "/bin/agy", model="gemini-4", effort="low", no_tools=False
    ) == ["/bin/agy", "-p", "--output-format", "json", "--disable-slash-commands",
          "--model", "gemini-4", "--effort", "low"]
    assert headless_llm.build_prompt_cmd(
        "agy", "/bin/agy", model="gemini-4", effort="low", no_tools=True
    ) == ["/bin/agy", "-p", "--output-format", "json", "--disable-slash-commands",
          "--model", "gemini-4", "--effort", "low", "--mode", "plan"]
    assert headless_llm.build_prompt_cmd(
        "hermes", "/bin/hermes", model="m", effort="low", no_tools=True
    ) == ["/bin/hermes", "chat", "--query-file", "-", "--oneshot", "-Q",
          "--model", "m", "--reasoning", "low", "--toolsets", ""]
    assert headless_llm.build_prompt_cmd(
        "codex", "/bin/codex", model="o3"
    ) == ["/bin/codex", "exec", "-", "--model", "o3"]


def test_distiller_call_claude_uses_hermes_when_claude_absent(monkeypatch):
    seen = {}
    monkeypatch.delenv(headless_llm.ENV_VAR, raising=False)
    monkeypatch.setattr(distiller.shutil, "which", lambda n: "/fake/hermes" if n == "hermes" else None)

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return types.SimpleNamespace(
            returncode=0, stderr="", stdout='{"summary": "did work", "candidates": []}'
        )

    monkeypatch.setattr(distiller.subprocess, "run", fake_run)
    out = distiller.call_claude("transcript", model="gemini-4-neon")
    assert out == {"summary": "did work", "candidates": []}
    assert seen["cmd"][:6] == ["/fake/hermes", "chat", "--query-file", "-", "--oneshot", "-Q"]
    assert "--toolsets" in seen["cmd"] and seen["cmd"][seen["cmd"].index("--toolsets") + 1] == ""


def test_recall_eval_call_judge_supports_agy_backend(monkeypatch):
    seen = {}
    monkeypatch.setattr(recall_eval.shutil, "which", lambda n: "/fake/agy" if n == "agy" else None)

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return types.SimpleNamespace(
            returncode=0, stderr="",
            stdout=json.dumps({"result": '{"ratings": [{"m": "M1", "r": 2}]}', "total_cost_usd": 0.01}),
        )

    monkeypatch.setattr(recall_eval.subprocess, "run", fake_run)
    res = recall_eval.call_judge("prompt", "gemini-4-neon", "low", 0.30, backend="agy")
    assert res == {"reply": '{"ratings": [{"m": "M1", "r": 2}]}', "cost_usd": 0.01, "error": None}
    assert seen["cmd"] == ["/fake/agy", "-p", "--output-format", "json", "--disable-slash-commands",
                           "--model", "gemini-4-neon", "--effort", "low", "--mode", "plan"]


def test_recall_eval_call_error_failure_matches_non_claude_backends():
    assert recall_eval.call_error_failure({"status": "failed", "reason": "reply 1: hermes exited 1: oops"})
    assert recall_eval.call_error_failure({"status": "failed", "reason": "reply 1: agy CLI not found on PATH"})
    assert recall_eval.call_error_failure({"status": "failed", "reason": "reply 1: headless LLM CLI not found on PATH"})


def test_agent_bench_run_one_supports_agy_backend(tmp_path, monkeypatch):
    seen = {}
    (tmp_path / ".claude" / "agents").mkdir(parents=True)
    (tmp_path / ".claude" / "agents" / "scribe.md").write_text(
        "---\nname: scribe\nmodel: sonnet\neffort: low\ntools: Bash\n---\nbody\n", encoding="utf-8"
    )
    monkeypatch.setattr(agent_bench.shutil, "which", lambda n: "/fake/agy" if n == "agy" else None)

    def fake_run(cmd, cwd, **kw):
        seen["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout='{"type":"result","result":"done"}\n', stderr="")

    monkeypatch.setattr(agent_bench, "_run", fake_run)
    monkeypatch.setattr(agent_bench, "grade", lambda ctx, task, reply, cmds: [])
    ctx = agent_bench.Ctx(root=tmp_path, brain=tmp_path, proj=tmp_path, today="2026-12-18")
    r = agent_bench.run_one(ctx, "scribe", agent_bench.SUITES["scribe"][0], "gemini-4", "low", 1.0, backend="agy")
    assert seen["cmd"] == ["/fake/agy", "-p", "--agent", "scribe", "--model", "gemini-4", "--effort", "low",
                           "--output-format", "stream-json", "--dangerously-skip-permissions"]
    assert r.error == ""
