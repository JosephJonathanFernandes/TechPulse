# Contributing to TechPulse

Thank you for contributing to TechPulse! Please follow these guidelines to keep the codebase deterministic, CPU-friendly, and well-tested.

## Local Setup (Windows PowerShell)

```powershell
git clone https://github.com/JosephJonathanFernandes/TechPulse.git
cd TechPulse
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\flask.exe --app app db upgrade
.\.venv\Scripts\python.exe scripts\seed_sources.py
```

## Development Standards

1. **CPU-Only by Default**: Do not introduce mandatory GPU dependencies, local LLMs, or heavy embedding models. Keep external LLM and citation providers optional behind configuration flags.
2. **Event-Centric Model**: Never overwrite original `Article` rows; preserve `EventScore` history and versioned `Summary` records.
3. **Mock External Calls in Tests**: Never require live internet access or real API keys in `tests/`.
4. **No Secrets in Code**: Keep `.env` untracked. `tests/test_reliability.py` scans `app/` and `scripts/` for hardcoded secret patterns.

## Verification Checklist

Before opening a pull request, run:

```powershell
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
```

Ensure all tests pass and the 100-article benchmark meets its precision/recall/F1 thresholds.
