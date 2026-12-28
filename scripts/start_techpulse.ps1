<#
.SYNOPSIS
  Starts the TechPulse Flask dashboard and standalone scheduler together on Windows 11.
.DESCRIPTION
  Launches app.py and python -m app.scheduler.scheduler as separate processes,
  polls /api/health until scikit-learn cold-start finishes, and stops both cleanly on exit.
#>
param(
    [switch]$NoScheduler,
    [int]$TimeoutSeconds = 30
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    throw "Virtual environment Python not found at $Py. Run: python -m venv .venv"
}

Set-Location $Root
Write-Host "Starting TechPulse dashboard..." -ForegroundColor Cyan
$WebProc = Start-Process -FilePath $Py -ArgumentList "app.py" -PassThru -NoNewWindow

$SchedProc = $null
if (-not $NoScheduler) {
    Write-Host "Starting TechPulse standalone scheduler..." -ForegroundColor Cyan
    $SchedProc = Start-Process -FilePath $Py -ArgumentList "-m", "app.scheduler.scheduler" -PassThru -NoNewWindow
}

try {
    $Ready = $false
    for ($i = 0; $i -lt $TimeoutSeconds; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:5000/api/health" -UseBasicParsing -TimeoutSec 2
            if ($resp.StatusCode -eq 200) {
                $Ready = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $Ready) {
        throw "TechPulse dashboard did not become healthy within ${TimeoutSeconds}s."
    }

    Write-Host "TechPulse is live at http://127.0.0.1:5000" -ForegroundColor Green
    Write-Host "Press Ctrl+C to stop both web and scheduler processes." -ForegroundColor DarkGray
    Wait-Process -Id $WebProc.Id
} finally {
    if ($SchedProc -and -not $SchedProc.HasExited) {
        Write-Host "Stopping scheduler (PID $($SchedProc.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $SchedProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($WebProc -and -not $WebProc.HasExited) {
        Write-Host "Stopping web dashboard (PID $($WebProc.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $WebProc.Id -Force -ErrorAction SilentlyContinue
    }
}
