---
name: add-dashboard-route-and-api
description: >-
  Standard workflow for adding a new TechPulse dark-theme dashboard view or JSON
  REST endpoint across Flask blueprints, Jinja2 templates, vanilla JS, and route
  tests. Use when creating or modifying pages under app/routes/, app/templates/,
  or app/static/.
---

# Add Dashboard Route and API Endpoint

## Steps

1. **Choose the blueprint**:
   - Overview/domain/analysis HTML pages: `app/routes/dashboard.py`
   - Article feed: `app/routes/news.py`
   - Event detail: `app/routes/events.py`
   - Sources & settings: `app/routes/settings.py`
   - JSON REST API (mounted at `/api`): `app/routes/api.py`

2. **Create or update the Jinja2 template** in `app/templates/`:
   - Extend `base.html` and pass `active_page` matching the sidebar nav check.
   - Reuse existing dark-theme classes from `app/static/css/techpulse.css` (`tp-card`, `tp-kpi`, `tp-badge-*`, `tp-tag-chip`, `table-dark-tp`, `form-control-tp`).
   - Add client-side interactions as functions in `app/static/js/techpulse.js` and escape dynamic HTML with `escapeHtml()`.

3. **Register sidebar navigation** (if adding a top-level page) in `app/templates/base.html`, and add any dynamic badge counter to `inject_nav_counts()` in `app/__init__.py`.

4. **Add tests and smoke-check**:
   - Add assertions for the new HTML page and JSON endpoint in `tests/test_routes.py` (or `tests/test_v2_intelligence.py` for V2 routes).
   - Run:
     ```powershell
     .\.venv\Scripts\pytest.exe -v tests/test_routes.py tests/test_v2_intelligence.py
     ```
