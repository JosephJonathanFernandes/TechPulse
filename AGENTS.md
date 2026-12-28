# TechPulse — Agent Instructions (`AGENTS.md`)

Personal technology intelligence system: **Python 3.14 / Flask / SQLite** modular monolith for **Windows 11, 8 GB RAM, CPU-only**.

## Commands (Windows PowerShell 5.1)

Run from `c:\Users\Joseph\Desktop\projects\techpulse` via `.venv\Scripts\`. Tooling config lives in `pyproject.toml` (`pytest` + optional `ruff` rules); CI runs via `.github/workflows/ci.yml`.

```powershell
# Setup
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Migrations
.\.venv\Scripts\flask.exe --app app db migrate -m "<message>"
.\.venv\Scripts\flask.exe --app app db upgrade

# Seed & Run (dashboard + scheduler in separate terminals)
.\.venv\Scripts\python.exe scripts\seed_sources.py
.\.venv\Scripts\python.exe scripts\seed_demo_data.py
.\.venv\Scripts\python.exe app.py
.\.venv\Scripts\python.exe -m app.scheduler.scheduler

# Operations & Verification
.\.venv\Scripts\python.exe scripts\run_collection.py
.\.venv\Scripts\python.exe scripts\run_v2_analysis.py
.\.venv\Scripts\python.exe scripts\run_v4_reindex.py
.\.venv\Scripts\python.exe scripts\generate_digest.py --dry-run
.\.venv\Scripts\python.exe scripts\backup_db.py
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts\evaluate_pipeline.py
```

## Architecture Map

`app/`: `__init__.py` (`create_app`), `extensions.py` (`db`, `migrate`, `utcnow`, SQLite pragmas), `models/` (`source`, `article`, `event`, `summary`, `user`, `notification`, `knowledge`), `collectors/` (RSS, CISA KEV, NVD v2), `intelligence/` (`filters`, `deduplicator`, `classifier`, `event_clusterer`, `importance`, `summarizer`, `trend_detector`, `knowledge_graph`, `citation_analyzer`, `anomaly_detector`, `personalization`), `services/`, `notifications/` (official WhatsApp Cloud API), `scheduler/` (`SingleInstanceLock`), `routes/`, `templates/`, `static/`.
Also: `migrations/versions/` (latest: `fab4646c4589`), `scripts/`, `tests/` (`labeled_articles_100.json`).

## Critical Invariants

- **Events vs. Articles**: Never overwrite original `Article` rows; append `EventScore` history and version `Summary` rows.
- **CPU-Only & Deterministic**: No mandatory GPU, local LLM, or heavy embeddings. Importance scoring is deterministic and LLM-independent; `verification_status` is separate from `credibility`.
- **No Fabricated Summaries**: Never invent prose or citation URLs when `AI_ENABLED=false` or validation fails.
- **Decoupled Messaging & Secrets**: Official WhatsApp Cloud API only; messaging errors must never break ingestion/UI. Keep `.env` out of Git; never hardcode secrets (`tests/test_reliability.py` enforces this).
- **Scheduler Isolation**: Never run APScheduler inside Flask's server process.

## Environment Gotchas

- PowerShell 5.1 uses `;` (not `&&`); `tzdata` is required for `Asia/Kolkata`; use `app.extensions.utcnow()`.
- `app.py` cold-starts in ~6–8s on Python 3.14 due to `scikit-learn`/`scipy` imports — poll `/api/health` before probing routes.
- Domain-specific rules live in `.agents/rules/` (`intelligence-engine`, `database-sqlite`, `notifications-security`, `testing-windows`); workflows live in `.agents/skills/`.
- Docs: `SPEC.md`, `ARCHITECTURE.md`, `SOURCE_POLICY.md`, `SCORING.md`, `TESTING.md`, `ROADMAP.md`, `TASKS.md`.
