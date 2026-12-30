# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in TechPulse, please **do not** open a public issue. Report it privately by contacting the repository maintainer via GitHub.

## Security Design Principles

- **Secrets Management**: All API keys, WhatsApp Cloud API tokens, and `SECRET_KEY` values are loaded from environment variables (`.env` is excluded via `.gitignore`).
- **Webhook Verification**: Meta WhatsApp Cloud API webhooks enforce `hub.verify_token` challenge verification (`GET`) and `X-Hub-Signature-256` HMAC-SHA256 verification (`POST` when `META_APP_SECRET` is configured).
- **Safe Ingestion**: TechPulse respects `robots.txt`, enforces per-host rate limits, and uses official RSS/Atom feeds and structured JSON APIs rather than indiscriminate scraping.
- **Database Safety**: All SQL queries use SQLAlchemy parameterized bindings or bound SQLite FTS5 parameters.
