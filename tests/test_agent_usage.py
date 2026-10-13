"""simplex agents: the launch log read back (SIMP-D1-079)."""
import json

import agent_usage
from memory import hook_state


def _seed():
    hook_state.log_launch("sess-aaa", "scribe", "launched", "definition-file",
                          ticket="ALPH-D1-001", model="opus", effort="low", description="records")
    hook_state.log_launch("sess-aaa", "scribe", "launched", "definition-file",
                          ticket="ALPH-D1-002,ALPH-D1-001", model="opus", effort="low")
    hook_state.log_launch("sess-bbb", "general-purpose", "refused", "no-definition-file",
                          ticket="ALPH-D1-001")
    hook_state.log_launch("sess-bbb", "Explore", "launched", "allow-list")


def test_table_lists_every_launch_and_counts_by_type(capsys):
    _seed()
    assert agent_usage.main(["launches"]) == 0
    out = capsys.readouterr().out
    assert "AGENT LAUNCHES: last 7 day(s), 4 row(s)" in out
    assert "opus/low" in out and "-/-" in out
    assert "ALPH-D1-002 +1" in out
    assert "By type: scribe 2 · Explore 1 · general-purpose 0 (+1 refused)" in out


def test_filters(capsys):
    _seed()
    agent_usage.main(["launches", "--ticket", "ALPH-D1-001", "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert [r["agent_type"] for r in rows] == ["scribe", "scribe", "general-purpose"]
    agent_usage.main(["launches", "--ticket", "ALPH-D1-00", "--json"])
    assert json.loads(capsys.readouterr().out) == [], "a partial id must not match"
    agent_usage.main(["launches", "--refused", "--json"])
    assert [r["reason"] for r in json.loads(capsys.readouterr().out)] == ["no-definition-file"]
    agent_usage.main(["launches", "--session", "sess-b", "--json"])
    assert len(json.loads(capsys.readouterr().out)) == 2


def test_no_database_is_an_empty_report(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(hook_state, "DB_PATH", tmp_path / "absent" / "hooks.db")
    assert agent_usage.main(["launches"]) == 0
    assert "0 row(s)" in capsys.readouterr().out
