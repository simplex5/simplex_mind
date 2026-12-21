# setup_windows_tasks.ps1 - Windows Task Scheduler equivalents of the Linux cron jobs
#
# Registers per-user tasks (no admin needed, idempotent - re-run to update):
#   SimplexMind-Ingest       every 5 min   conversation_ingest.py --quiet --log
#                            (crash-recovery safety net; the Stop hook is the primary path)
#   SimplexMind-MemorySweep  Sun 04:30     memory_sweep.py
#                            (weekly retire proposal for memory.db; journals to logs/memory_sweep.log)
#
# It also unregisters the task of a retired job when it finds it: SimplexMind-Autotune
# (SIMP-D2-130), so re-running the script cleans up a machine.
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_windows_tasks.ps1
# scripts/bootstrap.sh runs this script on Windows.
#
# All run the repo venv's pythonw.exe (no console window). The scripts do their own
# file logging, so no shell redirection is involved. The venv must exist first
# (scripts/bootstrap.sh builds it).
#
# Remove the tasks with:
#   Unregister-ScheduledTask -TaskName SimplexMind-Ingest,SimplexMind-MemorySweep -Confirm:$false

$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Pythonw  = Join-Path $RepoRoot 'venv\Scripts\pythonw.exe'
$Ingest   = Join-Path $RepoRoot 'src\utils\agent_skills\conversation\conversation_ingest.py'
$Sweep    = Join-Path $RepoRoot 'src\utils\agent_skills\memory\memory_sweep.py'

if (-not (Test-Path $Pythonw)) {
    Write-Error "venv interpreter not found at $Pythonw - create the venv first (run scripts/bootstrap.sh in Git Bash)"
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

# Retired job: keyword autotune (SIMP-D2-130). A machine that still has its task loses it here.
if (Get-ScheduledTask -TaskName 'SimplexMind-Autotune' -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName 'SimplexMind-Autotune' -Confirm:$false
    Write-Output "removed retired SimplexMind-Autotune"
}

$sweepTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 04:30
$sweepAction = New-ScheduledTaskAction -Execute $Pythonw `
    -Argument "`"$Sweep`"" -WorkingDirectory $RepoRoot
Register-ScheduledTask -TaskName 'SimplexMind-MemorySweep' -Action $sweepAction `
    -Trigger $sweepTrigger -Settings $settings -Force | Out-Null
Write-Output "registered SimplexMind-MemorySweep (Sun 04:30)"
