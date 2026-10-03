"""scripts/statusline.sh (SIMP-D2-143): the repo carries the reference copy of the
Claude Code statusline. It is installed by copying, so the checks here are the ones a
copy can break: it parses as bash, starts with a bash shebang, and holds no CR bytes
(Git Bash drops a CRLF script on its first line). Never executed — a run writes
claude_session_state.json into the real temp dir and calls the usage endpoint."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "statusline.sh"


def _bash():
    """Git Bash on Windows (bin/bash.exe beside git — `bash` on PATH can be the WSL
    launcher, which cannot read a Windows checkout); plain `bash` elsewhere."""
    if os.name != "nt":
        return shutil.which("bash")
    given = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if given and Path(given).is_file():
        return given
    git = shutil.which("git")
    if git:
        beside = Path(git).resolve().parent.parent / "bin" / "bash.exe"
        if beside.is_file():
            return str(beside)
    return None


def test_statusline_has_bash_shebang_and_lf_endings():
    data = SCRIPT.read_bytes()
    assert data.startswith(b"#!/usr/bin/env bash\n")
    assert b"\r" not in data


def test_statusline_keeps_the_token_out_of_argv():
    """SIMP-D2-144: the Authorization header reaches curl on stdin (-H @-); as an
    argument it would sit in the process list for the length of the request."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert '-H "Authorization' not in text
    assert "printf 'Authorization: Bearer %s\\n' \"$TOKEN\" | curl" in text
    assert "-H @-" in text


def test_statusline_never_evaluates_cache_text(tmp_path):
    """SIMP-D2-144: (( )) evaluates its operands as expressions, so a cache field like
    T[$(cmd)] ran cmd. num() must hand back a plain integer or the default, and the
    ticket loop must skip any row whose count is not one."""
    text = SCRIPT.read_text(encoding="utf-8")
    assert '[[ "$col3" =~ ^[0-9]+$ ]] || continue' in text
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    start = text.index("num() {")
    func = text[start:text.index("\n}\n", start) + 3]
    probe = tmp_path / "probe.sh"
    probe.write_text(
        "set -euo pipefail\n" + func +
        "T=5\n"
        "for v in 42 007 '' abc 'T[$(touch PWNED)]' -5 3.7; do\n"
        "    printf '%s,' \"$(( T + $(num \"$v\") ))\"\n"
        "done\n"
        "printf '%s' \"$(num abc 9)\"\n",
        encoding="utf-8", newline="\n")
    proc = subprocess.run([bash, "probe.sh"], cwd=tmp_path, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "47,12,5,5,5,5,5,9"
    assert not (tmp_path / "PWNED").exists()


def test_statusline_parses_as_bash():
    bash = _bash()
    if not bash:
        pytest.skip("no bash available")
    proc = subprocess.run([bash, "-n", "scripts/statusline.sh"], cwd=ROOT,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
