<#
.SYNOPSIS
  Registers a daily Windows Scheduled Task to hot-backup instance/techpulse.db.
.PARAMETER RunTime
  Local wall-clock time (HH:mm) to run the backup daily. Default: 23:45.
.PARAMETER DryRun
  Print the scheduled task configuration without registering it.
#>
param(
    [string]$RunTime = "23:45",
    [string]$TaskName = "TechPulse-DailyBackup",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Script = Join-Path $Root "scripts\backup_db.py"

$ActionArgs = "`"$Script`""
if ($DryRun) {
    Write-Host "[DRY RUN] Would register Windows Scheduled Task '$TaskName'" -ForegroundColor Cyan
    Write-Host "  Executable : $Py"
    Write-Host "  Arguments  : $ActionArgs"
    Write-Host "  WorkingDir : $Root"
    Write-Host "  Schedule   : Daily at $RunTime"
    exit 0
}

$Action = New-ScheduledTaskAction -Execute $Py -Argument $ActionArgs -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -Daily -At $RunTime
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Registered scheduled task '$TaskName' (daily at $RunTime)." -ForegroundColor Green
