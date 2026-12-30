"""Tests for the Antigravity-only `trinity` (Claude Opus 5.5 High) runner (SIMP-D1-338)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src" / "utils" / "agent_skills"))

import agy_trinity as tr  # noqa: E402


def test_trinity_is_strictly_antigravity_only_in_repo():
    assert (REPO / ".agents" / "custom" / "trinity.md").is_file()
    assert not (REPO / ".claude" / "agents" / "trinity.md").exists()
    assert not (REPO / ".hermes" / "agents" / "trinity.md").exists()
    assert not (REPO / ".agents" / "agents" / "trinity.md").exists()
    text = tr.load_trinity_instructions(REPO)
    assert "Trinity" in text
    assert "claude-opus-5-5-high" in text
    assert "Discussion only" in text


def test_build_agy_command_enforces_opus_5_5_high_and_plan_mode():
    cmd1 = tr.build_agy_command("Hello", agy_bin="/usr/bin/agy")
    assert cmd1[0] == "/usr/bin/agy"
    assert "--model" in cmd1 and cmd1[cmd1.index("--model") + 1] == "claude-opus-5-5-high"
    assert "--mode" in cmd1 and cmd1[cmd1.index("--mode") + 1] == "plan"
    assert "--output-format" in cmd1 and cmd1[cmd1.index("--output-format") + 1] == "json"
    assert "--dangerously-skip-permissions" in cmd1
    assert "--disable-slash-commands" in cmd1
    assert "--resume" not in cmd1
    assert cmd1[-1] == "-p=Hello"

    cmd2 = tr.build_agy_command("Round 2", resume_id="conv-123", agy_bin="agy")
    assert "--resume" in cmd2 and cmd2[cmd2.index("--resume") + 1] == "conv-123"
    assert cmd2[-1] == "-p=Round 2"


def test_build_agy_command_validates_resume_id():
    for valid in ("conv-123", "550e8400-e29b-41d4-a716-446655440000", "sess_01.a:b-c"):
        cmd = tr.build_agy_command("Hi", resume_id=valid, agy_bin="agy")
        assert cmd[cmd.index("--resume") + 1] == valid

    for bad in ("--foo", "-p", "abc def", "abc\ndef", "a/b", "x" * 129):
        with pytest.raises(tr.TrinityError, match="invalid resume_id"):
            tr.build_agy_command("Hi", resume_id=bad, agy_bin="agy")


def test_parse_agy_json_handles_clean_and_prefixed_stdout():
    raw = json.dumps({"conversation_id": "abc", "status": "SUCCESS", "response": "Agreed."})
    assert tr.parse_agy_json(raw)["conversation_id"] == "abc"
    noisy = "spinner line\nwarning: something\n" + raw + "\n"
    assert tr.parse_agy_json(noisy)["response"] == "Agreed."
    with pytest.raises(tr.TrinityError, match="empty stdout"):
        tr.parse_agy_json("   ")
    with pytest.raises(tr.TrinityError, match="could not parse JSON"):
        tr.parse_agy_json("not json at all")


def test_multi_turn_session_resume_transcript_and_conclude(tmp_path):
    calls = []

    def fake_runner(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            payload = {
                "conversation_id": "conv-trinity-1",
                "status": "SUCCESS",
                "response": "Position: use SQLite.\nToward Agreement: check locking.",
                "duration_seconds": 6.4,
                "usage": {"total_tokens": 1200},
            }
        else:
            payload = {
                "conversation_id": "conv-trinity-1",
                "status": "SUCCESS",
                "response": "Position: WAL mode settles locking.\nToward Agreement: READY TO AGREE.",
                "duration_seconds": 4.2,
                "usage": {"total_tokens": 900},
            }
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")

    sess = tmp_path / "sess.json"
    transcript = tmp_path / "discussions" / "cache.json"

    r1 = tr.ask_trinity(
        "Should we use SQLite or flat JSON?",
        speaker="neo",
        session_file=sess,
        transcript=transcript,
        topic="Storage choice",
        repo=REPO,
        agy_bin="agy",
        runner=fake_runner,
    )
    assert r1["ok"] is True
    assert r1["resumed"] is False
    assert r1["conversation_id"] == "conv-trinity-1"
    assert "--resume" not in calls[0]
    assert "Trinity" in calls[0][-1]  # turn 1 includes instructions

    r2 = tr.ask_trinity(
        "What if we enable WAL mode?",
        speaker="neo",
        session_file=sess,
        transcript=transcript,
        repo=REPO,
        agy_bin="agy",
        runner=fake_runner,
    )
    assert r2["resumed"] is True
    assert "--resume" in calls[1]
    assert calls[1][calls[1].index("--resume") + 1] == "conv-trinity-1"
    assert "Trinity" not in calls[1][-1]  # resumed turn sends concise partner message

    doc = json.loads(transcript.read_text(encoding="utf-8"))
    assert doc["topic"] == "Storage choice"
    assert doc["trinity_model"] == "Claude Opus 5.5 (High)"
    assert doc["trinity_conversation_id"] == "conv-trinity-1"
    assert len(doc["turns"]) == 4
    assert [t["speaker"] for t in doc["turns"]] == ["neo", "trinity", "neo", "trinity"]
    assert doc["turns"][0]["model"] == "Gemini Neon (XHigh)"
    assert doc["turns"][1]["model"] == "Claude Opus 5.5 (High)"
    assert transcript.with_suffix(".md").is_file()

    final_doc = tr.record_outcome(
        transcript,
        agreed="Use SQLite in WAL mode.",
        disagreed="None.",
        open_items="Benchmark 10k rows later.",
    )
    assert final_doc["outcome"]["agreed"] == "Use SQLite in WAL mode."
    md_text = transcript.with_suffix(".md").read_text(encoding="utf-8")
    assert "## Outcome" in md_text
    assert "Use SQLite in WAL mode." in md_text
    assert "Turn 4 — trinity (Claude Opus 5.5 (High))" in md_text


def test_ask_trinity_raises_on_nonzero_or_bad_status(tmp_path):
    def fail_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="boom")

    with pytest.raises(tr.TrinityError, match="agy exited 1"):
        tr.ask_trinity("Hi", repo=REPO, agy_bin="agy", runner=fail_runner)

    def bad_status_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps({"status": "ERROR", "error": "quota"}), stderr=""
        )

    with pytest.raises(tr.TrinityError, match="status=ERROR"):
        tr.ask_trinity("Hi", repo=REPO, agy_bin="agy", runner=bad_status_runner)


def test_ask_trinity_strips_antigravity_session_and_ls_env_vars(monkeypatch):
    stripped = (
        "ANTIGRAVITY_CONVERSATION_ID",
        "ANTIGRAVITY_ROOT_CONVERSATION_ID",
        "ANTIGRAVITY_LS_ADDRESS",
        "ANTIGRAVITY_CSRF_TOKEN",
        "ANTIGRAVITY_TRAJECTORY_ID",
        "ANTIGRAVITY_SOURCE_METADATA",
    )
    for key in stripped:
        monkeypatch.setenv(key, f"leak-{key}")
    monkeypatch.setenv("TRINITY_TEST_KEEP", "keep-me")

    seen_envs = []

    def capture_runner(cmd, **kwargs):
        seen_envs.append(kwargs.get("env"))
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=json.dumps({"conversation_id": "t-1", "status": "SUCCESS", "response": "ok"}),
            stderr="",
        )

    tr.ask_trinity("Hi", repo=REPO, agy_bin="agy", runner=capture_runner)
    assert len(seen_envs) == 1 and isinstance(seen_envs[0], dict)
    for key in stripped:
        assert key not in seen_envs[0]
    assert seen_envs[0].get("SIMPLEX_AGY_NO_TAB") == "1"
    assert seen_envs[0].get("TRINITY_TEST_KEEP") == "keep-me"
