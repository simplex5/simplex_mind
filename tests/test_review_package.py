"""simplex review-package: the diff for a review, handed over as a file (SIMP-D1-079)."""
import subprocess

import pytest

import review_package


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A two-commit repo registered under prefix ALPH, ignoring .work/ (SIMP-D1-088)."""
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")
    (r / "a.txt").write_text("one\n", encoding="utf-8")
    (r / ".gitignore").write_text(".work/\n", encoding="utf-8")
    _git(r, "add", "a.txt", ".gitignore")
    _git(r, "commit", "-q", "-m", "first")
    base = _git(r, "rev-parse", "HEAD")
    (r / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    _git(r, "commit", "-q", "-am", "second")
    head = _git(r, "rev-parse", "HEAD")
    work = r / ".work"
    monkeypatch.setattr(review_package, "_repos", lambda: [("ALPH", r)])
    monkeypatch.setattr(review_package, "CONFIG_PATH", tmp_path / "no-config.json")
    return {"path": r, "base": base, "head": head, "work": work}


def _run(capsys, *argv):
    rc = review_package.main(list(argv))
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_commit_range_writes_three_sections(repo, capsys):
    rc, out, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(repo["path"]),
                      "--base", repo["base"], "--head", repo["head"])
    assert rc == 0
    target = repo["work"] / "ALPH-D1-001" / f"review-{repo['base'][:7]}..{repo['head'][:7]}.diff"
    assert f"wrote {target}: 1 commit(s), 1 file(s)," in out
    assert f"head: {repo['head']} (commit)" in out
    text = target.read_text(encoding="utf-8")
    assert text.index("## Commits") < text.index("## Files changed") < text.index("## Diff")
    assert "second" in text and "+two" in text


def test_working_tree_snapshot_includes_untracked_and_leaves_index_alone(repo, capsys):
    r = repo["path"]
    (r / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    (r / "new.txt").write_text("fresh\n", encoding="utf-8")
    before = _git(r, "status", "--porcelain")
    rc, out, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(r), "--base", repo["head"])
    assert rc == 0
    assert "(working tree snapshot)" in out
    assert "0 commit(s), 2 file(s)," in out
    assert _git(r, "status", "--porcelain") == before, "the real index or tree was touched"
    written = out.split("wrote ")[1].split(":")[0]
    text = open(written, encoding="utf-8").read()
    assert "+three" in text and "+fresh" in text
    assert "(none)\n(the working tree holds changes on top of these that are not committed)" in text


def test_a_snapshot_over_commits_lists_the_commits_under_it(repo, capsys):
    """A whole-ticket review: base is the commit before the first piece, head the working tree."""
    r = repo["path"]
    (r / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    _git(r, "commit", "-q", "-am", "piece one")
    (r / "new.txt").write_text("fresh\n", encoding="utf-8")
    rc, out, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(r), "--base", repo["head"])
    assert rc == 0 and "1 commit(s), 2 file(s)," in out
    text = open(out.split("wrote ")[1].split(":")[0], encoding="utf-8").read()
    commits = text.split("## Commits\n")[1].split("\n\n## Files changed")[0].splitlines()
    assert commits[0].endswith(" piece one")
    assert commits[1] == "(the working tree holds changes on top of these that are not committed)"


def test_snapshot_head_is_the_next_rounds_base(repo, capsys):
    r = repo["path"]
    (r / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    _, out, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(r), "--base", repo["head"])
    first_head = [line for line in out.splitlines() if line.startswith("head: ")][0].split()[1]
    (r / "a.txt").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
    rc, out, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(r), "--base", first_head)
    assert rc == 0
    text = open(out.split("wrote ")[1].split(":")[0], encoding="utf-8").read()
    assert "+four" in text and "+three" not in text


def test_init_creates_folder_and_prints_base(repo, capsys):
    rc, out, _ = _run(capsys, "--ticket", "ALPH-D1-002", "--repo", str(repo["path"]), "--init")
    assert rc == 0
    assert (repo["work"] / "ALPH-D1-002").is_dir()
    assert f"scratch: {repo['work'] / 'ALPH-D1-002'}" in out
    assert f"base: {repo['head']} (commit)" in out


def test_head_not_descending_from_base_exits_3(repo, capsys):
    rc, _, err = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(repo["path"]),
                      "--base", repo["head"], "--head", repo["base"])
    assert rc == 3 and "not a descendant" in err


def test_empty_range_exits_3(repo, capsys):
    rc, _, err = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(repo["path"]),
                      "--base", repo["head"])
    assert rc == 3 and "nothing changed" in err


@pytest.mark.parametrize("argv, needle", [
    (["--ticket", "../etc", "--base", "HEAD"], "not a ticket id"),
    (["--ticket", "ALPH-D1-001", "--base", "no-such-ref"], "cannot resolve"),
    (["--ticket", "ALPH-D1-001"], "--base is required"),
])
def test_bad_input_exits_2(repo, capsys, argv, needle):
    rc, _, err = _run(capsys, *argv, "--repo", str(repo["path"]))
    assert rc == 2 and needle in err


def test_refuses_to_write_where_git_would_track_it(repo, capsys):
    inside = repo["path"] / "out" / "review.diff"
    rc, _, err = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(repo["path"]),
                      "--base", repo["base"], "--head", repo["head"], "--out", str(inside))
    assert rc == 2 and "where git would track it" in err
    assert not inside.exists()


def test_the_papers_live_in_the_tickets_own_checkout_and_stay_out_of_git(repo, capsys):
    """SIMP-D1-088: the folder is <checkout>/.work/<ticket>, and git never sees it."""
    rc, _, _ = _run(capsys, "--ticket", "ALPH-D1-001", "--repo", str(repo["path"]),
                    "--base", repo["base"], "--head", repo["head"])
    assert rc == 0
    assert list((repo["path"] / ".work" / "ALPH-D1-001").glob("review-*.diff"))
    assert _git(repo["path"], "status", "--porcelain") == ""


def test_a_checkout_that_does_not_ignore_the_folder_is_refused(repo, capsys):
    (repo["path"] / ".gitignore").write_text("", encoding="utf-8")
    rc, _, err = _run(capsys, "--ticket", "ALPH-D1-002", "--repo", str(repo["path"]), "--init")
    assert rc == 2 and "add `.work/` to" in err and ".gitignore" in err
    assert not (repo["path"] / ".work").exists()


def test_an_unknown_prefix_goes_to_the_brains_folder(repo):
    assert review_package.ticket_dir("ZZZZ-D1-001") == review_package.ROOT / ".work" / "ZZZZ-D1-001"


def test_work_roots_hold_the_brain_and_every_project(repo):
    assert review_package.work_roots() == [review_package.ROOT / ".work", repo["work"]]


def test_work_dir_config_moves_the_root(repo, tmp_path, monkeypatch):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"work_dir": "%s"}' % (tmp_path / "elsewhere").as_posix(), encoding="utf-8")
    monkeypatch.setattr(review_package, "CONFIG_PATH", cfg)
    assert review_package.ticket_dir("ALPH-D1-001") == tmp_path / "elsewhere" / "ALPH-D1-001"
    assert review_package.work_roots() == [tmp_path / "elsewhere"]
