---
trigger: glob
globs:
  - "tests/**/*.py"
  - "scripts/**/*.py"
description: Testing, mocking, and Windows PowerShell rules for TechPulse tests and CLI scripts.
---

# Testing and Scripts Rules

- Run tests with `.\.venv\Scripts\pytest.exe -v` and scripts with `.\.venv\Scripts\python.exe scripts\<name>.py`.
- Mock all external network, RSS/API, LLM, OpenAlex/Semantic Scholar, and WhatsApp Cloud API calls in `tests/`. Never require internet access or real credentials for pytest to pass.
- Use the `app`, `client`, `owner_user`, and `sources_by_name` fixtures from `tests/conftest.py` (in-memory SQLite, freshly seeded per test).
- In `scripts/`, prepend `ROOT_DIR` (`Path(__file__).resolve().parent.parent`) to `sys.path` before importing `app`.
- Keep all scripts idempotent where possible (e.g., `seed_sources.py`, `run_v2_analysis.py`).
- Never leave test artifacts or live secrets committed; `tests/test_reliability.py` enforces no hardcoded secret patterns across `app/` and `scripts/`.
