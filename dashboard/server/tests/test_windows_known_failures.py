"""The Windows known-failures list (SIMP-D2-242, SIMP-D2-241) names only tests that exist, each once."""

import subprocess
import sys
from pathlib import Path

import pytest

from server.tests.conftest import KNOWN_FAILURES, _short_id, known_failures

TESTS = Path(__file__).resolve().parent


def test_the_list_parses_and_every_entry_is_under_server_tests():
    known = known_failures()
    assert known and all(test_id.startswith("server/tests/test_") for test_id in known)
    assert any(known.values()) and not all(known.values())


def test_no_entry_is_listed_twice():
    lines = [ln.strip() for ln in KNOWN_FAILURES.read_text(encoding="utf-8").splitlines()
             if ln.strip().startswith("server/tests/")]
    assert len(lines) == len(set(lines))


def test_an_entry_before_any_heading_is_refused(tmp_path):
    bad = tmp_path / "list.txt"
    bad.write_text("# note\nserver/tests/test_x.py::test_y\n", encoding="utf-8")
    with pytest.raises(ValueError, match="before any"):
        known_failures(bad)


def test_ids_match_from_server_tests_on_whichever_config_ran_pytest():
    assert _short_id("dashboard/server/tests/test_a.py::t[x]") == "server/tests/test_a.py::t[x]"
    assert _short_id("server/tests/test_a.py::t") == "server/tests/test_a.py::t"
    assert _short_id(r"dashboard\server\tests\test_a.py::t") == "server/tests/test_a.py::t"


def test_every_listed_test_is_collected():
    """A renamed or removed test must leave the list too, or its stale entry would quietly cover nothing."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                          "-o", "addopts=", str(TESTS)], capture_output=True, text=True, encoding="utf-8",
                         cwd=TESTS.parents[1])
    collected = {_short_id(line.strip()) for line in out.stdout.splitlines() if "::" in line}
    missing = sorted(set(known_failures()) - collected)
    assert missing == [], missing
