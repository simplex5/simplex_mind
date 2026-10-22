"""scripts/readiness_check.sh (SIMP-L3-050): the readiness check refuses outside a CI clone.

Runs a copy of the script in a temp repo: it must refuse unless projects.yaml says
machine: C1, before it registers anything. The full run (a fixture project switched on and
off) needs a bootstrapped clone and is run by CI's bootstrap job and `simplex ci --bootstrap`."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"),
                                reason="runs the script under POSIX bash")


@pytest.fixture
def clone(tmp_path):
    repo = tmp_path / "simplex_mind"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(ROOT / "scripts" / "readiness_check.sh", repo / "scripts" / "readiness_check.sh")
    shutil.copytree(ROOT / "tests" / "fixtures" / "readiness-project",
                    repo / "tests" / "fixtures" / "readiness-project")
    return repo


def _run(repo: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "SIMPLEX_PROJECT"}
    return subprocess.run(["bash", str(repo / "scripts" / "readiness_check.sh")], cwd=str(repo), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


@pytest.mark.parametrize("yaml_text,shown", [
    ("machine: L3\nprojects:\n  real:\n    path: /x\n", "L3"),
    ("machine: C10\nprojects: {}\n", "C10"),
    (None, "<none>")])
def test_refuses_a_projects_yaml_whose_machine_is_not_c1(clone, yaml_text, shown):
    if yaml_text is not None:
        (clone / "projects.yaml").write_text(yaml_text, encoding="utf-8")
    before = (clone / "projects.yaml").read_bytes() if yaml_text is not None else None
    out = _run(clone)
    assert out.returncode == 1
    assert f"projects.yaml says machine: {shown}, not C1" in out.stdout
    assert out.stdout.strip().splitlines()[-1] == f"READINESS: FAIL - refused: machine {shown}, not C1"
    assert "simplex project add" not in out.stdout
    if before is not None:
        assert (clone / "projects.yaml").read_bytes() == before


def test_passes_the_guard_on_machine_c1(clone):
    """C1 gets past the refusal; with no venv in the folder it stops at the interpreter."""
    (clone / "projects.yaml").write_text("machine: C1\nprojects: {}\n", encoding="utf-8")
    out = _run(clone)
    assert out.returncode == 1
    assert "refused" not in out.stdout
    assert out.stdout.strip().splitlines()[-1].startswith("READINESS: FAIL - no venv interpreter at ")

