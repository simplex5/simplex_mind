"""Autotune regression tests (SIMP-D2-033): the empty-prompt-corpus path must
return the same arity as the normal path — it once returned a 3-tuple against
the caller's 2-tuple unpack, so every fresh-corpus run raised ValueError that
was swallowed into last_run_error (self-blinding: protocol_gate's autotune
check reads the same state file and stayed silent too)."""
import json

import pytest

from subconscious import subconscious_autotune as autotune


@pytest.fixture
def empty_world(tmp_path, monkeypatch):
    """Empty prompt corpus + empty piece index + temp state/journal paths."""
    index_path = tmp_path / "subconscious_index.json"
    index_path.write_text(json.dumps({"pieces": []}), encoding="utf-8")
    monkeypatch.setattr(autotune, "INDEX_PATH", index_path)
    monkeypatch.setattr(autotune, "STATE_PATH", tmp_path / "autotune_state.json")
    monkeypatch.setattr(autotune, "JOURNAL_PATH", tmp_path / "logs" / "autotune.log")
    monkeypatch.setattr(autotune, "load_prompts", lambda *a, **kw: [])
    return tmp_path


def test_mine_candidates_empty_corpus_returns_two_tuple(empty_world):
    result = autotune.mine_candidates({"pending": []})
    assert result == ([], 0)
    queued, n_prompts = result  # the caller's exact unpack must not raise
    assert queued == [] and n_prompts == 0


def test_run_completes_on_empty_corpus(empty_world):
    assert autotune.run(dry_run=False) == 0
    state = json.loads(autotune.STATE_PATH.read_text(encoding="utf-8"))
    assert state["last_run"] is not None
    assert state["pending"] == []


# ------------------------------------------ approve + reject in one call (SIMP-D2-067)

def _seed(tmp_path, monkeypatch, phrases):
    monkeypatch.setattr(autotune, "STATE_PATH", tmp_path / "autotune_state.json")
    monkeypatch.setattr(autotune, "JOURNAL_PATH", tmp_path / "logs" / "autotune.log")
    applied = []
    monkeypatch.setattr(autotune, "apply_to_overlay", lambda items: applied.extend(items))
    state = {"last_run": None, "applied": [], "rejected": [],
             "pending": [{"piece": "p", "phrase": ph, "support": 3, "sessions": 2,
                          "precision": 1.0, "fire_rate": 0.01} for ph in phrases]}
    autotune.save_state(state)
    return applied


def test_approve_and_reject_together_apply_both(tmp_path, monkeypatch):
    applied = _seed(tmp_path, monkeypatch, ["keep me", "drop me", "later"])
    assert autotune.resolve_many(['p:"keep me"'], ['p:"drop me"']) == 0
    state = autotune.load_state()
    assert [c["phrase"] for c in state["pending"]] == ["later"]
    assert [c["phrase"] for c in state["applied"]] == ["keep me"]
    assert [c["phrase"] for c in state["rejected"]] == ["drop me"]
    assert [c["phrase"] for c in applied] == ["keep me"]


def test_spec_in_both_lists_refuses_without_mutation(tmp_path, monkeypatch, capsys):
    applied = _seed(tmp_path, monkeypatch, ["keep me", "drop me"])
    assert autotune.resolve_many(['p:"keep me"'], ['p:"keep me"', 'p:"drop me"']) == 1
    assert "both --approve and --reject" in capsys.readouterr().out
    state = autotune.load_state()
    assert len(state["pending"]) == 2 and state["applied"] == [] and state["rejected"] == []
    assert applied == []


def test_unknown_spec_refuses_without_mutation(tmp_path, monkeypatch, capsys):
    applied = _seed(tmp_path, monkeypatch, ["keep me"])
    assert autotune.resolve_many(['p:"keep me"'], ['p:"never queued"']) == 1
    assert "not in pending queue" in capsys.readouterr().out
    state = autotune.load_state()
    assert [c["phrase"] for c in state["pending"]] == ["keep me"]
    assert applied == []
