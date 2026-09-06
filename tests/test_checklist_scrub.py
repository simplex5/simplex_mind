"""checklist_complete identity scrub (SIMP-D2-090): shell prompts, home paths
and this machine's literal user/host names are replaced with placeholders in
both files of a round before they move to completed/; --no-scrub keeps them;
a scrubbed file scrubs to itself."""
import checklist_complete as cc


def test_scrub_prompts_and_home_paths():
    text = (
        "user@host MINGW64 /h/projects/simplex_mind (develop)\n"
        "$ simplex digest\n"
        "PS C:\\Users\\<user>\\proj> dir\n"
        "see C:/Users/<user>/AppData/x.txt and C:\\Users\\<user>\\Documents\n"
        "also /c/Users/<user>/bin and /home/bob/.claude and /Users/bob/x\n"
        "bob@laptop:~ $ ls\n"
        "unrelated: user@example.com stays\n"
    )
    out, n = cc.scrub_identity(text, username="<user>", hostname="neo")
    assert "<user>" not in out and "neo" not in out and "bob" not in out
    assert out.startswith("user@host MINGW64 /h/projects/simplex_mind (develop)\n")
    assert "PS C:\\Users\\<user>\\proj> dir" in out
    assert "C:/Users/<user>/AppData/x.txt" in out and "C:\\Users\\<user>\\Documents" in out
    assert "/c/Users/<user>/bin" in out and "/home/<user>/.claude" in out and "/Users/<user>/x" in out
    assert "user@host:~ $ ls" in out
    assert "user@example.com stays" in out  # not a prompt shape
    assert n >= 8


def test_scrub_is_idempotent_and_word_bounded():
    once, n1 = cc.scrub_identity("user@host MINGW64 ~\nneo-classic neon <user>x", "<user>", "neo")
    twice, n2 = cc.scrub_identity(once, "<user>", "neo")
    assert once == twice and n2 == 0
    assert "neo-classic" not in once and "neon" in once and "<user>x" in once  # bounded, not substring


def test_complete_scrubs_both_files_unless_told_not_to(fake_projects):
    root = fake_projects["proj_dir"]
    day = root / "testing" / "2026-09-06"
    day.mkdir(parents=True)
    body = "# t\n\nevidence:\nuser@host MINGW64 /h/x (develop)\n$ ls C:\\Users\\<user>\\x\n"
    p = day / "01-2026-09-06_t-manual-tests.md"
    p.write_text(body, encoding="utf-8")
    p.with_name(p.name[:-3] + "_reviewed.md").write_text(body + "- [x] ok\n", encoding="utf-8")
    import checklist_complete
    checklist_complete.getpass.getuser = lambda: "<user>"
    checklist_complete.socket.gethostname = lambda: "neo"
    res = cc.complete(p, "pass", [])
    assert res["success"] and res["scrubbed"] >= 4
    for name in ("01-2026-09-06_t-manual-tests.md", "01-2026-09-06_t-manual-tests_reviewed.md"):
        text = (day / "completed" / name).read_text(encoding="utf-8")
        assert "<user>" not in text and "user@host MINGW64" in text and "C:\\Users\\<user>\\x" in text
    # --no-scrub keeps the evidence verbatim
    q = day / "02-2026-09-06_u-manual-tests.md"
    q.write_text(body, encoding="utf-8")
    q.with_name(q.name[:-3] + "_reviewed.md").write_text(body, encoding="utf-8")
    res = cc.complete(q, "pass", [], scrub=False)
    assert res["success"] and res["scrubbed"] == 0
    assert "<user>@host" in (day / "completed" / q.name).read_text(encoding="utf-8")
