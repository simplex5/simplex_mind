"""Per-project checklist switch (SIMP-L3-025): a projects.yaml entry with
`checklists: false` turns off the user-facing checklist rule (SIMP-D2-080) for
that project's tickets only. Closure guard rule 2 is skipped there; rules 1 and
3 still apply; checklist_new refuses; the digest drops the pending-checklist
line. Every other project, and the brain itself, keeps the rule."""
import sys
import textwrap
from pathlib import Path

import pytest

import checklist_new
import project_resolver
from memory import hook_state, session_digest
from tickets import ticket_db

# ticket_db's closure-guard logger imports hook_state as a top-level module; load it now so the
# fixture below can point that copy at tmp too (a lone run of this file would leak database/hooks.db)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "utils" / "agent_skills" / "memory"))
import hook_state as hook_state_top  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_hooks_db(tmp_path, monkeypatch):
    for mod in (hook_state, hook_state_top):   # guard denials log to hooks.db via either import path
        monkeypatch.setattr(mod, "DB_PATH", tmp_path / "hooks.db")


@pytest.fixture
def two_projects(fake_projects, tmp_path, monkeypatch):
    """alpha keeps checklists (no key); beta turns them off."""
    beta = tmp_path / "proj_beta"
    (beta / "database").mkdir(parents=True)
    fake_projects["yaml"].write_text(textwrap.dedent(f"""\
        machine: T9
        projects:
          alpha:
            path: {fake_projects['proj_dir']}
            ref_file: CLAUDE.md.ref
            ticket_prefix: ALPH
            branch: alpha-branch
          beta:
            path: {beta}
            ref_file: CLAUDE.md.ref
            ticket_prefix: BETA
            branch: beta-branch
            checklists: false
          simplex_mind:
            path: {tmp_path}
            ticket_prefix: SIMP
            branch: master
            checklists: false
    """))
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    return fake_projects


def test_switch_reads_per_project_and_defaults_on(two_projects):
    assert project_resolver.checklists_enabled("alpha") is True
    assert project_resolver.checklists_enabled("beta") is False
    assert project_resolver.checklists_enabled_for_ticket("BETA-T9-001") is False
    assert project_resolver.checklists_enabled_for_ticket("ALPH-T9-001") is True
    assert project_resolver.checklists_enabled("nosuch") is True


def test_brain_cannot_turn_checklists_off(two_projects):
    assert project_resolver.checklists_enabled("simplex_mind") is True


def test_fallback_parser_reads_false_string(two_projects, monkeypatch):
    monkeypatch.setattr(project_resolver, "yaml", None)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert project_resolver.checklists_enabled("beta") is False
    assert project_resolver.checklists_enabled("alpha") is True


def test_fallback_parser_ignores_an_inline_comment(two_projects, monkeypatch):
    y = two_projects["yaml"]
    text = y.read_text().replace("checklists: false\n  simplex_mind:",
                                 "checklists: false   # no checklists here\n  simplex_mind:")
    assert "false   # no checklists here" in text          # the comment really is in the file
    y.write_text(text)
    monkeypatch.setattr(project_resolver, "yaml", None)
    monkeypatch.setattr(project_resolver, "_projects_cache", None)
    assert project_resolver.checklists_enabled("beta") is False


def test_off_project_user_facing_ticket_closes_without_checklist(two_projects):
    tid = ticket_db.create_ticket("feature", "Shape change", target="beta", user_facing=True)["id"]
    r = ticket_db.update_ticket(tid, target="beta", status="pending_user_verification")
    assert r["success"] is True, r
    r = ticket_db.update_ticket(tid, target="beta", status="done")
    assert r["success"] is True, r


def test_on_project_still_denies_without_checklist(two_projects):
    tid = ticket_db.create_ticket("feature", "Digest change", target="alpha", user_facing=True)["id"]
    r = ticket_db.update_ticket(tid, target="alpha", status="pending_user_verification")
    assert r["success"] is False and "user-facing" in r["error"]


def test_off_project_still_needs_user_word_for_user_reported_bug(two_projects):
    tid = ticket_db.create_ticket("bug", "He saw it", target="beta", origin="user_report",
                                  user_facing=True)["id"]
    r = ticket_db.update_ticket(tid, target="beta", status="done")
    assert r["success"] is False and "[closure-guard]" in r["error"]          # rule 1 stays
    r = ticket_db.update_ticket(tid, target="beta", status="done", user_confirmed="looks right now")
    assert r["success"] is True, r


def test_off_project_still_blocks_on_open_findings(two_projects):
    tid = ticket_db.create_ticket("feature", "Panels", target="beta")["id"]
    ticket_db.add_finding(tid, "seam not held", target="beta")
    r = ticket_db.update_ticket(tid, target="beta", status="done")
    assert r["success"] is False and "open finding" in r["error"]              # rule 3 stays


def test_checklist_new_refuses_for_off_project(two_projects, capsys):
    tid = ticket_db.create_ticket("feature", "Shape change", target="beta", user_facing=True)["id"]
    rc = checklist_new.main(["--feature", "shape", "--ticket", tid])
    out = capsys.readouterr().out
    assert rc == 1 and "checklists are off for project 'beta'" in out
    assert not (two_projects["root"] / "proj_beta" / "testing").exists()


def test_digest_leaves_out_pending_checklists_for_off_project(two_projects, monkeypatch):
    monkeypatch.setattr(session_digest, "_get_active", lambda: project_resolver.get_project("beta"))
    assert session_digest._get_checklist_line() == ""
