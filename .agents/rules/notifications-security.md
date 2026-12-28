---
trigger: glob
globs:
  - "app/notifications/**/*.py"
  - "app/services/alert_service.py"
  - "app/routes/api.py"
description: Security, webhook verification, and delivery safeguard rules for alerts, WhatsApp, and API endpoints.
---

# Notifications and Security Rules

- Use only the official Meta WhatsApp Business Cloud API (`WhatsAppCloudProvider`). Never add browser automation or unofficial WhatsApp Web scripting.
- Keep `WHATSAPP_ENABLED=false` and `WHATSAPP_TEST_MODE=true` as safe defaults. Messaging failures must be caught and logged to `DeliveryLog` without crashing ingestion or the dashboard.
- Enforce all 5 critical-alert gates in `app/services/alert_service.py` (importance/override, credibility & non-unverified status, duplicate-event check, cooldown + daily cap, delivery opt-in/enabled). Allow `cooldown_minutes == 0` only when explicitly configured.
- Verify Meta webhooks via `verify_webhook_challenge` (GET) and `verify_webhook_signature` HMAC-SHA256 (POST when `META_APP_SECRET` is configured).
- Never hardcode tokens, API keys, or secrets in source files; load from environment variables via `config.py`.
- Return JSON error payloads with proper HTTP status codes (`400`, `403`, `404`, `409`, `502`) from `/api/*` routes.
