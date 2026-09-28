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
    assert result["summary"] == {"pending": 3, "citing_closed": 1, "stale": 2, "errors": 0}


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
