---
name: smoke-test-routes
description: >-
  Starts the local TechPulse Flask server, polls /api/health until cold-start
  imports finish, probes all 19 V1+V2 HTML and JSON routes, and shuts down the
  process cleanly. Use when verifying route changes, template edits, or
  end-to-end health on Windows PowerShell.
---

# Smoke Test Live Flask Routes

`app.py` takes ~6–8 seconds to cold-start on Python 3.14 because `scikit-learn` and `scipy` load at import time. Always poll `/api/health` instead of using a fixed short sleep.

## Steps

1. **Start, poll, probe all 19 routes, and stop cleanly** in one PowerShell 5.1 command:
   ```powershell
   Set-Location c:\Users\Joseph\Desktop\projects\techpulse
   $p = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "app.py" -PassThru -WindowStyle Hidden
   try {
     $ready = $false
     for ($i = 0; $i -lt 25; $i++) {
       try {
         $h = Invoke-WebRequest -Uri "http://127.0.0.1:5000/api/health" -UseBasicParsing -TimeoutSec 2
         if ($h.StatusCode -eq 200) { $ready = $true; break }
       } catch { Start-Sleep -Seconds 1 }
     }
     if (-not $ready) { throw "Flask server did not become ready within 25s" }
     $urls = @(
       "/", "/news", "/briefings", "/search?q=CVE-2026-41102", "/watchlists", "/synthesis",
       "/events/1", "/ai", "/cybersecurity", "/cves", "/quantum",
       "/research", "/trends", "/saved", "/sources", "/settings", "/ops",
       "/graph", "/signals", "/study",
       "/api/health", "/api/diagnostics", "/api/events", "/api/cves", "/api/graph", "/api/signals", "/api/study-queue",
       "/api/export/events.csv", "/api/export/digest.md", "/api/export/synthesis.md"
     )
     foreach ($u in $urls) {
       $r = Invoke-WebRequest -Uri "http://127.0.0.1:5000$u" -UseBasicParsing -TimeoutSec 10
       Write-Host "$($r.StatusCode) $u ($($r.Content.Length) bytes)"
     }
   } finally {
     if ($p -and !$p.HasExited) { Stop-Process -Id $p.Id -Force }
   }
   ```

2. **Verify** every route returns `200` with non-zero byte counts and no leftover `python.exe` background process remains on port `5000`.
