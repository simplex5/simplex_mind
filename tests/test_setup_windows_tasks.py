"""scripts/setup_windows_tasks.ps1 (SIMP-D2-197): the subconscious audit is retired, so
the script registers no audit task, still accepts -WithAudit but only prints the retired
line and carries on, and unregisters a SimplexMind-SubconsciousAudit task a machine still
has, saying so in one line. Read as text: Task Scheduler is never touched by the suite."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "setup_windows_tasks.ps1").read_text(encoding="utf-8")
CODE = "\n".join(ln for ln in SCRIPT.splitlines() if not ln.lstrip().startswith("#"))


RETIRED = "setup_windows_tasks: -WithAudit does nothing: the subconscious audit was retired (SIMP-D2-197)"


def test_no_audit_registration():
    assert "subconscious_audit.py" not in SCRIPT
    registered = re.findall(r"Register-ScheduledTask -TaskName '([^']+)'", CODE)
    assert registered == ["SimplexMind-Ingest", "SimplexMind-MemorySweep"]


def test_an_existing_audit_task_is_unregistered_with_one_line():
    block = re.search(r"if \(Get-ScheduledTask -TaskName 'SimplexMind-SubconsciousAudit'[^{]*\{(.*?)\n\}",
                      CODE, re.S)
    assert block, "no check for an existing SimplexMind-SubconsciousAudit task"
    body = block.group(1)
    assert "Unregister-ScheduledTask -TaskName 'SimplexMind-SubconsciousAudit' -Confirm:$false" in body
    assert body.count("Write-Output") == 1 and "SIMP-D2-197" in body


def test_with_audit_is_still_accepted_and_only_prints_the_retired_line():
    assert re.search(r"^param\(\[switch\]\$WithAudit\)$", CODE, re.M), "-WithAudit no longer accepted"
    block = re.search(r"^if \(\$WithAudit\) \{\n(.*?)\n\}", CODE, re.S | re.M)
    assert block, "no -WithAudit branch"
    assert block.group(1).strip() == f'Write-Output "{RETIRED}"'
    assert CODE.count("$WithAudit") == 2                     # declared, then only this branch reads it
