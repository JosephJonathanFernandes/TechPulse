"""Scheduled background job functions for TechPulse."""

from __future__ import annotations

import logging

from app.extensions import utcnow
from app.intelligence.trend_detector import build_weekly_report
from app.models import Source
from app.notifications.notification_manager import NotificationManager
from app.services.digest_service import build_daily_digest, format_daily_digest_text
from app.services.event_service import get_default_user
from app.services.news_service import run_ingestion_pipeline

logger = logging.getLogger("techpulse.scheduler.jobs")


def job_collect_ai_tech(app) -> None:
    with app.app_context():
        for cat in ("AI", "EMERGING_TECH", "INDUSTRY", "QUANTUM", "COMPUTER_SCIENCE"):
            # Skip slow arXiv sources here; handled by research job
            sources = Source.query.filter(
                Source.enabled.is_(True),
                Source.category == cat,
                ~Source.domain.ilike("%arxiv%"),
            ).all()
            if sources:
                stats = run_ingestion_pipeline(source_ids=[s.id for s in sources])
                logger.info("Scheduled collection [%s]: %s", cat, stats)


def job_collect_security(app) -> None:
    with app.app_context():
        stats = run_ingestion_pipeline(category="CYBERSECURITY")
        logger.info("Scheduled collection [CYBERSECURITY]: %s", stats)


def job_collect_research(app) -> None:
    with app.app_context():
        sources = Source.query.filter(
            Source.enabled.is_(True),
            Source.domain.ilike("%arxiv%"),
        ).all()
        if sources:
            stats = run_ingestion_pipeline(source_ids=[s.id for s in sources])
            logger.info("Scheduled collection [RESEARCH]: %s", stats)


def job_dispatch_notifications(app) -> None:
    with app.app_context():
        mgr = NotificationManager.from_app_config(app.config)
        stats = mgr.dispatch_pending(limit=20)
        if stats["processed"]:
            logger.info("Dispatched notifications: %s", stats)


def job_daily_digest(app) -> None:
    with app.app_context():
        user = get_default_user()
        if not user or not user.preferences or not user.preferences.digest_enabled:
            logger.info("Daily digest skipped: disabled or no user")
            return
        digest = build_daily_digest(
            tz_name=user.preferences.timezone or app.config.get("TIMEZONE", "Asia/Kolkata"),
            dashboard_base_url=app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
        )
        body = format_daily_digest_text(digest)
        mgr = NotificationManager.from_app_config(app.config)
        idem_key = f"daily_digest:{user.id}:{digest['date']}"
        notif, created = mgr.queue_notification(
            user_id=user.id,
            notification_type="daily_digest",
            payload=body,
            idempotency_key=idem_key,
        )
        if created:
            mgr.dispatch_notification(notif)
            logger.info("Daily digest queued & processed for %s", digest["date"])


def job_trend_analysis(app) -> None:
    with app.app_context():
        report = build_weekly_report()
        logger.info(
            "Trend analysis snapshot: %d events, %d articles, top topic=%s",
            report["total_events"],
            report["total_articles"],
            report["trending_topics"][0]["topic"] if report["trending_topics"] else "none",
        )


def job_source_health_check(app) -> None:
    with app.app_context():
        sources = Source.query.filter_by(enabled=True).all()
        failing = [s.name for s in sources if s.last_error]
        logger.info(
            "Source health check [%s]: %d/%d enabled healthy; failing=%s",
            utcnow().isoformat(),
            len(sources) - len(failing),
            len(sources),
            failing,
        )


def job_v2_intelligence_refresh(app) -> None:
    """Refresh V2 knowledge graph, cross-domain bridges, research papers, and anomaly signals."""
    with app.app_context():
        from app.intelligence.anomaly_detector import detect_all_anomalies
        from app.intelligence.citation_analyzer import analyze_all_research_events
        from app.intelligence.knowledge_graph import rebuild_knowledge_graph

        use_lsa = app.config.get("SEMANTIC_BACKEND", "tfidf") == "lsa"
        kg = rebuild_knowledge_graph(use_lsa=use_lsa)
        papers = analyze_all_research_events()
        anomalies = detect_all_anomalies()
        logger.info(
            "V2 intelligence refresh: kg=%s papers=%s anomalies=%s",
            kg,
            papers,
            anomalies,
        )


def job_weekly_snapshot(app) -> None:
    """Persist immutable weekly_report and strategic_synthesis snapshots."""
    with app.app_context():
        from app.services.export_service import save_briefing_snapshot

        tz_name = app.config.get("TIMEZONE", "Asia/Kolkata")
        base_url = app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000")
        s1 = save_briefing_snapshot("weekly_report", tz_name=tz_name, dashboard_base_url=base_url)
        s2 = save_briefing_snapshot("strategic_synthesis", tz_name=tz_name, dashboard_base_url=base_url)
        logger.info("Saved weekly snapshots: #%s, #%s", s1.id, s2.id)


def job_weekly_prune(app) -> None:
    """Prune operational logs and unlinked filtered articles older than 90 days."""
    with app.app_context():
        from scripts.prune_old_data import prune_database

        stats = prune_database(days=90, dry_run=False, vacuum=False)
        logger.info("Weekly DB retention prune: %s", stats)
