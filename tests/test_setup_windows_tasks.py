"""scripts/setup_windows_tasks.ps1: the script registers the ingest and the memory sweep
tasks only, takes no switch, and unregisters a SimplexMind-Autotune task a machine still
has, saying so in one line. Read as text: Task Scheduler is never touched by the suite."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "setup_windows_tasks.ps1").read_text(encoding="utf-8")
CODE = "\n".join(ln for ln in SCRIPT.splitlines() if not ln.lstrip().startswith("#"))


def test_registers_ingest_and_sweep_only():
    registered = re.findall(r"Register-ScheduledTask -TaskName '([^']+)'", CODE)
    assert registered == ["SimplexMind-Ingest", "SimplexMind-MemorySweep"]


def test_an_existing_autotune_task_is_unregistered_with_one_line():
    block = re.search(r"if \(Get-ScheduledTask -TaskName 'SimplexMind-Autotune'[^{]*\{(.*?)\n\}",
                      CODE, re.S)
    assert block, "no check for an existing SimplexMind-Autotune task"
    body = block.group(1)
    assert "Unregister-ScheduledTask -TaskName 'SimplexMind-Autotune' -Confirm:$false" in body
    assert body.count("Write-Output") == 1


def test_the_script_takes_no_switch():
    assert "param(" not in CODE
