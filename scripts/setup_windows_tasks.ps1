# setup_windows_tasks.ps1 - Windows Task Scheduler equivalents of the Linux cron jobs
#
# Registers three per-user tasks (no admin needed, idempotent - re-run to update):
#   SimplexMind-Ingest       every 5 min   conversation_ingest.py --quiet --log
#                            (crash-recovery safety net; the Stop hook is the primary path)
#   SimplexMind-SubconsciousAudit  Sun 04:00  subconscious_audit.py
#                            (weekly subconscious miss audit, at most 5 headless claude -p calls;
#                             journals to logs/subconscious_audit.log; replaced SimplexMind-Autotune,
#                             which this script unregisters - SIMP-D2-130)
#   SimplexMind-MemorySweep  Sun 04:30     memory_sweep.py
#                            (weekly retire proposal for memory.db; journals to logs/memory_sweep.log)
#
# All run the repo venv's pythonw.exe (no console window). The scripts do their own
# file logging, so no shell redirection is involved. Create the venv first:
#   py -m venv venv; venv\Scripts\pip install -r requirements.txt
#
# Remove the tasks with:
#   Unregister-ScheduledTask -TaskName SimplexMind-Ingest,SimplexMind-SubconsciousAudit,SimplexMind-MemorySweep -Confirm:$false

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Pythonw  = Join-Path $RepoRoot 'venv\Scripts\pythonw.exe'
$Ingest   = Join-Path $RepoRoot 'src\utils\agent_skills\conversation\conversation_ingest.py'
$Audit    = Join-Path $RepoRoot 'src\utils\agent_skills\subconscious\subconscious_audit.py'
$Sweep    = Join-Path $RepoRoot 'src\utils\agent_skills\memory\memory_sweep.py'

if (-not (Test-Path $Pythonw)) {
    Write-Error "venv interpreter not found at $Pythonw - create the venv first (py -m venv venv; venv\Scripts\pip install -r requirements.txt)"
}

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

# Every 5 minutes, indefinitely (PS 5.1 needs an explicit long repetition duration)
$ingestTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 5) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$ingestAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "`"$Ingest`" --quiet --log" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName 'SimplexMind-Ingest' -Action $ingestAction `
    -Trigger $ingestTrigger -Settings $settings -Force | Out-Null
Write-Output "registered SimplexMind-Ingest (every 5 min)"

# SIMP-D2-130: the subconscious miss audit replaced keyword autotune in the same slot.
if (Get-ScheduledTask -TaskName 'SimplexMind-Autotune' -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName 'SimplexMind-Autotune' -Confirm:$false
    Write-Output "removed retired SimplexMind-Autotune"
}
$auditTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 04:00
$auditAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "`"$Audit`"" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName 'SimplexMind-SubconsciousAudit' -Action $auditAction `
    -Trigger $auditTrigger -Settings $settings -Force | Out-Null
Write-Output "registered SimplexMind-SubconsciousAudit (Sun 04:00)"

$sweepTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 04:30
$sweepAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "`"$Sweep`"" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName 'SimplexMind-MemorySweep' -Action $sweepAction `
    -Trigger $sweepTrigger -Settings $settings -Force | Out-Null
Write-Output "registered SimplexMind-MemorySweep (Sun 04:30)"
