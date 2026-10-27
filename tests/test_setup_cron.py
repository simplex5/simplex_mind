"""scripts/setup_cron.sh (SIMP-L3-005): the macOS/Linux cron installer manages one
delimited block, preserves every foreign line, replaces legacy hand-pasted
simplex_mind lines instead of duplicating them, and no longer installs the
subconscious audit, retired by SIMP-D2-197. Runs against a fake `crontab` on
PATH — never the real one."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BEGIN = "# >>> simplex_mind"
pytestmark = pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"),
                                reason="POSIX cron installer")

FAKE_CRONTAB = """#!/bin/sh
f="$FAKE_CRONTAB_FILE"
case "$1" in
  -l) [ -f "$f" ] || { echo "no crontab for tester" >&2; exit 1; }; cat "$f" ;;
  -r) rm -f "$f" ;;
  -)  cat > "$f" ;;
  *)  exit 9 ;;
esac
"""


@pytest.fixture
def cron(tmp_path):
    repo = tmp_path / "simplex_mind"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "setup_cron.sh", repo / "scripts" / "setup_cron.sh")
    py = repo / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n")
    py.chmod(0o755)
    # PATH holds only symlinked basics: the real crontab must be unreachable, or a
    # test would rewrite the developer's crontab (macOS also blocks it on a prompt).
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("awk", "sed", "grep", "tr", "dirname", "mkdir", "cat", "rm", "sh"):
        real = shutil.which(name, path="/usr/bin:/bin")
        assert real, name
        (tools / name).symlink_to(real)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    shim = bindir / "crontab"
    shim.write_text(FAKE_CRONTAB)
    shim.chmod(0o755)
    table = tmp_path / "crontab.txt"
    sk = f"{repo.resolve()}/src/utils/agent_skills/"

    def run(*args, path_extra=None, with_crontab=True):
        path = [str(bindir)] if with_crontab else []
        if path_extra:
            path.append(str(path_extra))
        path.append(str(tools))
        env = {"PATH": ":".join(path), "FAKE_CRONTAB_FILE": str(table), "HOME": str(tmp_path)}
        return subprocess.run([shutil.which("bash"), str(repo / "scripts" / "setup_cron.sh"), *args],
                              capture_output=True, text=True, env=env)

    run.table = table
    run.sk = sk
    run.tmp = tmp_path
    return run


def test_fresh_install_writes_ingest_and_sweep_only(cron):
    r = cron()
    assert r.returncode == 0, r.stderr
    text = cron.table.read_text()
    assert text.count(BEGIN) == 1
    assert "conversation_ingest.py" in text and "memory_sweep.py" in text
    assert "subconscious_audit.py" not in text
    assert "PATH=" not in text


def test_rerun_is_idempotent(cron):
    cron()
    first = cron.table.read_text()
    cron()
    assert cron.table.read_text() == first


def test_foreign_lines_kept_and_legacy_lines_replaced(cron):
    cron.table.write_text(
        "MAILTO=me@example.com\n"
        "0 1 * * * /usr/bin/backup.sh\n"
        f"*/5 * * * * /x/venv/bin/python {cron.sk}conversation/conversation_ingest.py >> /x/log 2>&1\n"
        f"0 4 * * 0 /x/venv/bin/python {cron.sk}subconscious/subconscious_autotune.py\n"
    )
    r = cron()
    assert r.returncode == 0, r.stderr
    assert "replaced 2 hand-added" in r.stdout
    text = cron.table.read_text()
    assert "MAILTO=me@example.com" in text and "/usr/bin/backup.sh" in text
    assert "subconscious_autotune.py" not in text
    assert text.count("conversation_ingest.py") == 1


def test_remove_leaves_only_foreign_lines(cron):
    cron.table.write_text("0 1 * * * /usr/bin/backup.sh\n")
    cron()
    r = cron("--remove")
    assert r.returncode == 0, r.stderr
    assert cron.table.read_text().strip() == "0 1 * * * /usr/bin/backup.sh"


def test_remove_on_only_our_block_clears_crontab(cron):
    cron()
    cron("--remove")
    assert not cron.table.exists()


def test_with_audit_is_retired_and_rerun_drops_the_old_audit_line(cron):
    """SIMP-D2-197: --with-audit prints that the audit was retired and carries on
    (exit 0, not an unknown flag); the re-run rewrites the managed block, so the
    audit line an older version wrote into it is gone."""
    repo = cron.sk[:-len("/src/utils/agent_skills/")]
    cron.table.write_text(
        f"# >>> simplex_mind {repo} (managed by scripts/setup_cron.sh — edit there, not here) >>>\n"
        f"*/5 * * * * \"{repo}/venv/bin/python\" \"{cron.sk}conversation/conversation_ingest.py\"\n"
        f"0 4 * * 0 env PATH=\"/opt/claude:/usr/bin:/bin\" \"{repo}/venv/bin/python\" "
        f"\"{cron.sk}subconscious/subconscious_audit.py\" >> \"{repo}/logs/subconscious_audit.cron.log\" 2>&1\n"
        f"# <<< simplex_mind {repo} <<<\n")
    r = cron("--with-audit")
    assert r.returncode == 0, r.stderr
    assert "the subconscious audit was retired (SIMP-D2-197)" in r.stdout
    text = cron.table.read_text()
    assert "subconscious" not in text
    assert text.count(BEGIN) == 1
    assert text.count("conversation_ingest.py") == 1 and "memory_sweep.py" in text


def test_missing_crontab_binary_explains(cron):
    r = cron(with_crontab=False)
    assert r.returncode == 3
    assert "cron" in r.stderr


def test_two_checkouts_keep_separate_blocks(cron, tmp_path):
    other = tmp_path / "other-clone"
    block = (f"# >>> simplex_mind {other} (managed by scripts/setup_cron.sh — edit there, not here) >>>\n"
             f"*/5 * * * * {other}/venv/bin/python {other}/src/utils/agent_skills/conversation/conversation_ingest.py\n"
             f"# <<< simplex_mind {other} <<<\n")
    cron.table.write_text(block)
    assert cron().returncode == 0
    text = cron.table.read_text()
    assert block in text
    assert text.count("# >>> simplex_mind") == 2
