"""TechPulse Flask application factory."""

from __future__ import annotations

from pathlib import Path

from flask import Flask

from app.extensions import (
    configure_logging,
    db,
    ensure_utc,
    migrate,
    register_sqlite_pragmas,
    to_local_tz,
    utcnow,
)
from config import get_config


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the TechPulse Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        instance_relative_config=False,
    )
    cfg = get_config(config_name)
    app.config.from_object(cfg)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    configure_logging(app)
    register_sqlite_pragmas()

    db.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)

    # Import models so SQLAlchemy / Alembic metadata is populated
    from app import models  # noqa: F401

    # Register blueprints
    from app.routes.api import api_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.events import events_bp
    from app.routes.news import news_bp
    from app.routes.settings import settings_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(news_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    # Template helpers & filters
    @app.template_filter("local_dt")
    def local_dt_filter(value, fmt: str = "%d %b %Y, %H:%M"):
        if value is None:
            return "—"
        tz_name = app.config.get("TIMEZONE", "Asia/Kolkata")
        dt = to_local_tz(value, tz_name)
        return dt.strftime(fmt) if dt else "—"

    @app.template_filter("timeago")
    def timeago_filter(value):
        if value is None:
            return "—"
        dt = ensure_utc(value)
        delta = utcnow() - dt
        secs = int(delta.total_seconds())
        if secs < 0:
            return "just now"
        if secs < 60:
            return f"{secs}s ago"
        if secs < 3600:
            return f"{secs // 60}m ago"
        if secs < 86400:
            return f"{secs // 3600}h ago"
        return f"{secs // 86400}d ago"

    @app.template_filter("cat_label")
    def cat_label_filter(value: str | None) -> str:
        mapping = {
            "AI": "AI",
            "CYBERSECURITY": "Cybersecurity",
            "QUANTUM": "Quantum",
            "COMPUTER_SCIENCE": "Computer Science",
            "EMERGING_TECH": "Emerging Tech",
            "INDUSTRY": "Industry",
        }
        return mapping.get((value or "").upper(), (value or "Other").replace("_", " ").title())

    @app.context_processor
    def inject_nav_counts():
        try:
            from app.models import Alert, AnomalySignal, Event, Source

            pending_alerts = Alert.query.filter_by(status="pending").count()
            active_signals = AnomalySignal.query.filter_by(status="active").count()
            total_events = Event.query.filter_by(status="active").count()
            total_sources = Source.query.filter_by(enabled=True).count()
        except Exception:
            pending_alerts = 0
            active_signals = 0
            total_events = 0
            total_sources = 0
        return {
            "nav_pending_alerts": pending_alerts,
            "nav_active_signals": active_signals,
            "nav_total_events": total_events,
            "nav_total_sources": total_sources,
            "app_timezone": app.config.get("TIMEZONE", "Asia/Kolkata"),
            "ai_enabled": app.config.get("AI_ENABLED", False),
            "whatsapp_enabled": app.config.get("WHATSAPP_ENABLED", False),
            "whatsapp_test_mode": app.config.get("WHATSAPP_TEST_MODE", True),
        }

    return app
