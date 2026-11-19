"""checklist_audit (SIMP-D2-032): pending checklists (top level of the testing
tree, not completed/, not 00- summaries) are checked for closed-ticket
citations (WARN + citing line, never a verdict) and for commits under their
Covers paths since the Verified-against sha; layout comes from projects.yaml."""
import sqlite3
import subprocess

import pytest

import checklist_audit
import project_resolver


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def project(fake_projects, on_branch):
    """alpha project = a temp git repo with two commits, a tickets.db holding
    one done and one open ticket, and a testing/ tree."""
    root = fake_projects["proj_dir"]
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    (root / "src").mkdir()
    (root / "src" / "a.cs").write_text("a\n", encoding="utf-8")
    (root / "src" / "b.cs").write_text("b\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "first")
    sha1 = _git(root, "rev-parse", "HEAD")
    (root / "src" / "b.cs").write_text("b2\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "touch b")

    con = sqlite3.connect(root / "database" / "tickets.db")
    con.execute("CREATE TABLE tickets (id TEXT PRIMARY KEY, status TEXT)")
    con.executemany("INSERT INTO tickets VALUES (?, ?)",
                    [("ALPH-T9-001", "done"), ("ALPH-T9-002", "open")])
    con.commit()
    con.close()

    day = root / "testing" / "2026-09-05"
    (day / "completed").mkdir(parents=True)
    (day / "01-2026-09-05_a-manual-tests.md").write_text(
        f"# A tests (ALPH-T9-002)\n\n**Verified against:** {sha1}\n\n**Covers:** src/a.cs\n\n"
        f"- [ ] step one\n", encoding="utf-8")
    (day / "02-2026-09-05_b-manual-tests.md").write_text(
        f"# B tests\n\n**Verified against:** {sha1}\n\n**Covers:** src/b.cs, src/a.cs\n\n"
        f"- [ ] regression for ALPH-T9-001 still holds\n", encoding="utf-8")
    (day / "03-2026-09-05_c-manual-tests.md").write_text(
        f"# C tests\n\n**Verified against:** {sha1}\n\n- [ ] no covers header here\n", encoding="utf-8")
    (day / "00-REVIEW_SUMMARY.md").write_text("summary ALPH-T9-001\n", encoding="utf-8")
    (day / "completed" / "04-old-manual-tests.md").write_text("done ALPH-T9-001\n", encoding="utf-8")
    on_branch("alpha-branch")
    return project_resolver.get_active_project()


def test_pending_excludes_completed_and_summaries(project):
    names = [p.name for p in checklist_audit.pending_checklists(project)]
    assert names == ["01-2026-09-05_a-manual-tests.md", "02-2026-09-05_b-manual-tests.md",
                     "03-2026-09-05_c-manual-tests.md"]


def test_audit_flags_closed_citations_and_commits_under_covers(project):
    result = checklist_audit.audit(project)
    by_name = {e["path"].rsplit("/", 1)[-1][:2]: e for e in result["checklists"]}
    a, b, c = by_name["01"], by_name["02"], by_name["03"]
    # A covers a.cs only: nothing touched it after sha1; cites an OPEN ticket
    assert a["commits_since"] == [] and not a["closed_refs"]
    assert a["tickets"][0]["id"] == "ALPH-T9-002" and a["tickets"][0]["status"] == "open"
    # B covers b.cs: one commit since; cites a DONE ticket -> WARN with the line
    assert len(b["commits_since"]) == 1 and "touch b" in b["commits_since"][0]
    assert b["closed_refs"][0]["id"] == "ALPH-T9-001"
    assert "regression for ALPH-T9-001" in b["closed_refs"][0]["line"]
    # C has no Covers: whole-repo count, labelled unscoped
    assert c["unscoped"] and len(c["commits_since"]) == 1
    assert result["summary"] == {"pending": 3, "citing_closed": 1, "stale": 2, "errors": 0,
                                 "agent_evidence": 0, "other_machines": 0}


def test_render_marks_warn_and_unscoped(project):
    out = checklist_audit.render(checklist_audit.audit(project))
    assert "ALPH-T9-001    WARN closed" in out
    assert "(unscoped — no Covers list)" in out
    assert "no commits since" in out


def test_bad_sha_is_unavailable_not_zero(project):
    p = next(iter(checklist_audit.pending_checklists(project)))
    p.write_text("# X\n\n**Verified against:** deadbeefdeadbeef\n\n**Covers:** src/a.cs\n", encoding="utf-8")
    entry = checklist_audit.audit_checklist(project, p)
    assert entry["error"] and entry["commits_since"] == []
    assert "unreadable header" in checklist_audit.digest_line(project)


def test_digest_line_shape(project, fake_projects):
    line = checklist_audit.digest_line(project)
    assert line.startswith("Pending checklists: 3 — 1 cite closed tickets, 2 have commits since verification")
    # no testing dir -> empty (section omitted), not a healthy-looking zero
    other = dict(project, path=str(fake_projects["root"] / "nowhere"))
    assert checklist_audit.digest_line(other) == ""


def test_layout_keys_come_from_projects_yaml(fake_projects, on_branch):
    fake_projects["yaml"].write_text(fake_projects["yaml"].read_text(encoding="utf-8")
                                     + "    testing_dir: qa\n    completed_subdir: archived\n",
                                     encoding="utf-8")
    project_resolver.load_projects(refresh=True)
    on_branch("alpha-branch")
    proj = project_resolver.get_active_project()
    assert proj["testing_dir"] == "qa" and proj["completed_subdir"] == "archived"
    root = fake_projects["proj_dir"]
    (root / "qa" / "archived").mkdir(parents=True)
    (root / "qa" / "01-x-manual-tests.md").write_text("# x\n", encoding="utf-8")
    (root / "qa" / "archived" / "02-y-manual-tests.md").write_text("# y\n", encoding="utf-8")
    assert [p.name for p in checklist_audit.pending_checklists(proj)] == ["01-x-manual-tests.md"]


def test_session_digest_includes_checklist_line(project, monkeypatch):
    from memory import session_digest
    monkeypatch.setattr(session_digest, "_get_active", project_resolver.get_active_project)
    monkeypatch.setattr(session_digest, "_ticket_list", lambda **kw: {"success": True, "tickets": [], "total": 0})
    monkeypatch.setattr(session_digest, "list_entries", lambda **kw: {"success": True, "entries": []})
    monkeypatch.setattr(session_digest, "get_recent", lambda **kw: {"success": True, "entries": []})
    out = session_digest.generate_digest()
    assert "Pending checklists: 3 — 1 cite closed tickets" in out


# ── agent evidence in the file (SIMP-D1-110) ─────────────────────────────────

DIGEST_BEFORE = ("Pending checklists: 3 — 1 cite closed tickets, 2 have commits since verification "
                 "(checklist_audit.py)")


def _add_agent_lines(project, name, lines):
    path = next(p for p in checklist_audit.pending_checklists(project) if p.name.startswith(name))
    with open(path, "a", encoding="utf-8") as f:
        f.write("".join(f"{ln}\n" for ln in lines))
    return path


def test_agent_lines_are_found_with_their_numbers(project):
    # file b is 7 lines long; the appended lines are 8, 9, 10
    path = _add_agent_lines(project, "02", ["      [agent] PASS: printed OK", "a note on [agent] use",
                                            "[agent] FAIL: exit 1"])
    entry = checklist_audit.audit_checklist(project, path)
    assert entry["agent_lines"] == [8, 10]
    clean = next(p for p in checklist_audit.pending_checklists(project) if p.name.startswith("01"))
    assert checklist_audit.audit_checklist(project, clean)["agent_lines"] == []


def test_render_warns_and_counts_agent_evidence(project):
    _add_agent_lines(project, "02", ["[agent] PASS: one"])
    result = checklist_audit.audit(project)
    assert result["summary"]["agent_evidence"] == 1
    out = checklist_audit.render(result)
    assert "   agent evidence: 1" in out
    assert ("    WARN agent evidence in the file: L8 - move it to the runner "
            "(simplex checklist marks) and remove it") in out
    assert out.count("WARN agent evidence") == 1


def test_render_caps_agent_line_numbers_at_ten(project):
    _add_agent_lines(project, "03", [f"[agent] PASS: {i}" for i in range(12)])
    out = checklist_audit.render(checklist_audit.audit(project))
    # file c is 5 lines long; the appended lines are 6..17
    shown = ", ".join(f"L{n}" for n in range(6, 16))
    assert f"    WARN agent evidence in the file: {shown}, … 2 more - move it" in out


def test_render_without_agent_evidence_has_no_warn(project):
    out = checklist_audit.render(checklist_audit.audit(project))
    assert "   agent evidence: 0" in out and "WARN agent evidence" not in out


def test_digest_line_with_and_without_agent_evidence(project):
    assert checklist_audit.digest_line(project) == DIGEST_BEFORE
    _add_agent_lines(project, "01", ["[agent] PASS: one"])
    _add_agent_lines(project, "03", ["  [agent] PASS: two"])
    assert checklist_audit.digest_line(project) == (
        "Pending checklists: 3 — 1 cite closed tickets, 2 have commits since verification, "
        "2 hold agent evidence in the file (checklist_audit.py)")


# ── this machine's checklists only (SIMP-D2-218) ─────────────────────────────

def _other_machine_checklists(project):
    """Two checklists of other machines' tickets beside the fixture's three (machine T9):
    one names its ticket in the title, one only in the 'closes only on your marks' sentence."""
    day = checklist_audit.Path(project["path"]) / "testing" / "2026-09-06"
    day.mkdir(parents=True)
    (day / "01-2026-09-06_d-manual-tests.md").write_text(
        "# D tests (ALPH-D1-007)\n\n**Verified against:** deadbeef\n\n- [ ] step\n", encoding="utf-8")
    (day / "02-2026-09-06_e-manual-tests.md").write_text(
        "# E tests\n\nMark each box. Send it back. Ticket ALPH-L3-004 closes only on your marks.\n\n"
        "**Verified against:** deadbeef\n\n- [ ] step citing ALPH-T9-002\n", encoding="utf-8")


def test_own_ticket_ids_read_the_title_and_the_closing_sentence_only():
    text = ("# Thing (SIMP-D2-001, SIMP-D1-002)\n\nIntro naming SIMP-L3-009 in passing. "
            "Ticket SIMP-D2-003 closes only on your marks.\n\n**Branch under test:** fix/SIMP-L1-004-x\n\n"
            "```\n# SIMP-L1-005 a comment in a fence\n```\n- [ ] step about SIMP-L1-006\n")
    assert checklist_audit.own_ticket_ids(text) == ["SIMP-D2-001", "SIMP-D1-002", "SIMP-D2-003"]
    assert checklist_audit.owner_machines(text) == ["D1", "D2"]
    assert checklist_audit.machine_of("SIMP-D2-214") == "D2" and checklist_audit.machine_of("bad") is None


def test_is_this_machines_counts_unnamed_and_unknown_everywhere():
    assert checklist_audit.is_this_machines([], "D2")
    assert checklist_audit.is_this_machines(["D1"], None)
    assert checklist_audit.is_this_machines(["D1", "D2"], "D2")
    assert not checklist_audit.is_this_machines(["D1", "L3"], "D2")


def test_audit_lists_only_this_machines_checklists_and_sums_the_rest(project):
    _other_machine_checklists(project)
    result = checklist_audit.audit(project)
    names = [e["path"].rsplit("/", 1)[-1] for e in result["checklists"]]
    assert names == ["01-2026-09-05_a-manual-tests.md", "02-2026-09-05_b-manual-tests.md",
                     "03-2026-09-05_c-manual-tests.md"]
    assert result["machine"] == "T9" and result["other_machines"] == {"D1": 1, "L3": 1}
    assert result["summary"]["pending"] == 3 and result["summary"]["other_machines"] == 2
    out = checklist_audit.render(result)
    assert "not listed: 2 of other machines' tickets (D1 1 · L3 1)" in out and "--all-machines" in out
    line = checklist_audit.digest_line(project)
    assert line.startswith("Pending checklists: 3 — ")
    assert line.endswith("; not counted: 2 of other machines' tickets (D1 1 · L3 1)")


def test_all_machines_lists_every_checklist_with_its_machine(project):
    _other_machine_checklists(project)
    result = checklist_audit.audit(project, all_machines=True)
    assert result["summary"]["pending"] == 5 and result["summary"]["other_machines"] == 0
    out = checklist_audit.render(result)
    assert "every machine's checklists are listed (this machine: T9)" in out
    assert "    machine: D1" in out and "    machine: L3" in out


def test_main_all_machines_flag(project, capsys):
    _other_machine_checklists(project)
    assert checklist_audit.main([]) == 0
    assert "pending: 3 " in capsys.readouterr().out
    assert checklist_audit.main(["--all-machines"]) == 0
    assert "pending: 5 " in capsys.readouterr().out


def test_no_machine_set_counts_every_checklist(project, monkeypatch):
    _other_machine_checklists(project)
    monkeypatch.setattr(project_resolver, "_machine_cache", None)
    assert checklist_audit.audit(project)["summary"]["pending"] == 5
