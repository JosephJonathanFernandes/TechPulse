---
description: Run the TechPulse pytest suite using the project venv and summarize results.
---

Run the TechPulse test suite from the repository root using PowerShell:

```powershell
.\.venv\Scripts\pytest.exe -v $ARGUMENTS
```

Report:
- Total passed / failed / skipped count and runtime.
- For any failure, quote the failing assertion and pinpoint the root cause in `app/` or `tests/`.
- Do not modify code unless explicitly asked.
