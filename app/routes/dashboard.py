"""Overview, category domain pages, research, trends, and saved dashboard routes."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, current_app, render_template, request

from app.extensions import utcnow
from app.intelligence.trend_detector import (
    build_weekly_report,
    detect_trending_topics,
    get_daily_volume_series,
    get_domain_distribution,
)
from app.models import Alert, Article, Event, Source, Tag
from app.services.digest_service import build_daily_digest, format_daily_digest_text
from app.services.event_service import (
    get_default_user,
    get_saved_event_ids,
    query_events,
)

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def overview():
    user = get_default_user()
    saved_ids = get_saved_event_ids(user.id if user else None)

    search = request.args.get("q", "").strip()
    priority_filter = request.args.get("priority", "").strip()
    range_hours = request.args.get("hours", type=int)

    now = utcnow()
    cutoff_24h = now - timedelta(hours=24)

    kpi = {
        "total_articles": Article.query.count(),
        "total_events": Event.query.filter_by(status="active").count(),
        "critical_events": Event.query.filter_by(status="active", priority="critical").count(),
        "new_24h": Article.query.filter(Article.published_at >= cutoff_24h).count(),
        "active_sources": Source.query.filter_by(enabled=True).count(),
        "healthy_sources": Source.query.filter(
            Source.enabled.is_(True), Source.last_error.is_(None)
        ).count(),
    }

    pending_alerts = (
        Alert.query.filter_by(status="pending")
        .order_by(Alert.created_at.desc())
        .limit(5)
        .all()
    )

    top_events = query_events(
        priority=priority_filter or None,
        search=search or None,
        hours=range_hours,
        limit=12,
    )
    top_five = top_events[:5]

    by_category = {}
    for cat in ("AI", "CYBERSECURITY", "QUANTUM", "COMPUTER_SCIENCE"):
        by_category[cat] = query_events(category=cat, limit=3)

    research_events = query_events(research_only=True, limit=4)
    trending_topics = detect_trending_topics(recent_hours=72, baseline_days=14, limit=8)
    sources_health = Source.query.filter_by(enabled=True).order_by(Source.category.asc()).all()

    digest = build_daily_digest(
        tz_name=current_app.config.get("TIMEZONE", "Asia/Kolkata"),
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    digest_text = format_daily_digest_text(digest)

    volume_series = get_daily_volume_series(days=7)
    domain_dist = get_domain_distribution()

    return render_template(
        "overview.html",
        active_page="overview",
        kpi=kpi,
        pending_alerts=pending_alerts,
        top_five=top_five,
        all_events=top_events,
        by_category=by_category,
        research_events=research_events,
        trending_topics=trending_topics,
        sources_health=sources_health,
        digest=digest,
        digest_text=digest_text,
        volume_series=volume_series,
        domain_dist=domain_dist,
        saved_ids=saved_ids,
        search=search,
        priority_filter=priority_filter,
        range_hours=range_hours,
    )


def _render_category_page(category: str, page_key: str, subtitle: str):
    user = get_default_user()
    saved_ids = get_saved_event_ids(user.id if user else None)
    priority = request.args.get("priority", "").strip()
    tag = request.args.get("tag", "").strip()
    search = request.args.get("q", "").strip()

    events = query_events(
        category=category,
        priority=priority or None,
        tag=tag or None,
        search=search or None,
        limit=60,
    )
    available_tags = (
        Tag.query.filter_by(tag_type="secondary").order_by(Tag.name.asc()).all()
    )
    stats = {
        "total": len(events),
        "critical": sum(1 for e in events if e.priority == "critical"),
        "important": sum(1 for e in events if e.priority == "important"),
        "confirmed": sum(1 for e in events if e.verification_status == "confirmed"),
    }
    return render_template(
        "category.html",
        active_page=page_key,
        category_code=category,
        subtitle=subtitle,
        events=events,
        stats=stats,
        available_tags=available_tags,
        saved_ids=saved_ids,
        priority=priority,
        selected_tag=tag,
        search=search,
    )


@dashboard_bp.route("/ai")
def ai_page():
    return _render_category_page(
        "AI", "ai", "Frontier models, agents, training systems, and AI research."
    )


@dashboard_bp.route("/cybersecurity")
def cybersecurity_page():
    return _render_category_page(
        "CYBERSECURITY",
        "cybersecurity",
        "Advisories, KEV entries, zero-days, CVEs, and cryptography developments.",
    )


@dashboard_bp.route("/quantum")
def quantum_page():
    return _render_category_page(
        "QUANTUM",
        "quantum",
        "Error correction, logical qubits, hardware milestones, and post-quantum crypto.",
    )


@dashboard_bp.route("/research")
def research_page():
    user = get_default_user()
    saved_ids = get_saved_event_ids(user.id if user else None)
    search = request.args.get("q", "").strip()
    events = query_events(research_only=True, search=search or None, limit=60)
    return render_template(
        "research.html",
        active_page="research",
        events=events,
        saved_ids=saved_ids,
        search=search,
    )


@dashboard_bp.route("/trends")
def trends_page():
    from datetime import timedelta
    from app.extensions import utcnow

    topics = detect_trending_topics(recent_hours=72, baseline_days=14, limit=15)
    weekly = build_weekly_report()
    volume_series = get_daily_volume_series(days=7)
    domain_dist = get_domain_distribution()

    now = utcnow()
    cur_start = now - timedelta(days=7)
    prev_start = now - timedelta(days=14)
    domains = ["AI", "CYBERSECURITY", "QUANTUM", "COMPUTER_SCIENCE", "EMERGING_TECH", "INDUSTRY"]
    velocity = []
    for domain in domains:
        cur_count = Event.query.filter(
            Event.status == "active",
            Event.primary_category == domain,
            Event.last_seen_at >= cur_start,
        ).count()
        prev_count = Event.query.filter(
            Event.status == "active",
            Event.primary_category == domain,
            Event.last_seen_at >= prev_start,
            Event.last_seen_at < cur_start,
        ).count()
        delta = cur_count - prev_count
        pct = round((delta / prev_count) * 100.0, 1) if prev_count > 0 else (100.0 if cur_count > 0 else 0.0)
        velocity.append({"domain": domain, "current_7d": cur_count, "previous_7d": prev_count, "delta": delta, "pct_change": pct})

    return render_template(
        "trends.html",
        active_page="trends",
        topics=topics,
        weekly=weekly,
        volume_series=volume_series,
        domain_dist=domain_dist,
        velocity=velocity,
    )


@dashboard_bp.route("/saved")
def saved_page():
    from app.models import SavedEvent

    user = get_default_user()
    events = query_events(saved_user_id=user.id, limit=100) if user else []
    saved_ids = {e.id for e in events}
    notes_map = (
        {
            r.event_id: r.notes
            for r in SavedEvent.query.filter_by(user_id=user.id).all()
        }
        if user
        else {}
    )
    return render_template(
        "saved.html",
        active_page="saved",
        events=events,
        saved_ids=saved_ids,
        notes_map=notes_map,
    )


@dashboard_bp.route("/graph")
def graph_page():
    from app.intelligence.knowledge_graph import export_graph_payload

    domain = (request.args.get("domain") or "ALL").upper()
    cross_only = request.args.get("cross_only") == "1"
    payload = export_graph_payload(
        domain=None if domain == "ALL" else domain,
        cross_domain_only=cross_only,
        limit=60,
    )
    return render_template(
        "graph.html",
        active_page="graph",
        graph_payload=payload,
        selected_domain=domain,
        cross_only=cross_only,
    )


@dashboard_bp.route("/signals")
def signals_page():
    from app.models import AnomalySignal, Event

    signal_type = (request.args.get("type") or "").strip()
    status_filter = (request.args.get("status") or "active").strip()

    q = AnomalySignal.query
    if status_filter and status_filter != "all":
        q = q.filter_by(status=status_filter)
    if signal_type:
        q = q.filter_by(signal_type=signal_type)

    signals = q.order_by(AnomalySignal.z_score.desc(), AnomalySignal.detected_at.desc()).limit(80).all()
    all_ids = {eid for s in signals for eid in s.linked_event_ids}
    event_map = {e.id: e for e in Event.query.filter(Event.id.in_(all_ids)).all()} if all_ids else {}

    counts = {
        "active": AnomalySignal.query.filter_by(status="active").count(),
        "weak_signal": AnomalySignal.query.filter_by(status="active", signal_type="weak_signal").count(),
        "topic_burst": AnomalySignal.query.filter_by(status="active", signal_type="topic_burst").count(),
        "cross_domain_convergence": AnomalySignal.query.filter_by(
            status="active", signal_type="cross_domain_convergence"
        ).count(),
        "source_spike": AnomalySignal.query.filter_by(status="active", signal_type="source_spike").count(),
    }

    return render_template(
        "signals.html",
        active_page="signals",
        signals=signals,
        event_map=event_map,
        counts=counts,
        selected_type=signal_type,
        status_filter=status_filter,
    )


@dashboard_bp.route("/study")
def study_page():
    from app.intelligence.personalization import build_study_queue
    from app.models import ResearchPaper

    user = get_default_user()
    queue = build_study_queue(user.id if user else None, limit=20)
    papers = (
        ResearchPaper.query.order_by(
            ResearchPaper.impact_score.desc(), ResearchPaper.citation_count.desc()
        )
        .limit(40)
        .all()
    )
    return render_template(
        "study.html",
        active_page="study",
        study_queue=queue,
        papers=papers,
        citation_enabled=current_app.config.get("CITATION_ENRICHMENT_ENABLED", False),
    )


@dashboard_bp.route("/briefings")
def briefings_page():
    from app.models import BriefingSnapshot, DeliveryLog
    from app.services.export_service import export_daily_digest_markdown

    tz_name = current_app.config.get("TIMEZONE", "Asia/Kolkata")
    base_url = current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000")
    digest = build_daily_digest(tz_name=tz_name, dashboard_base_url=base_url)
    digest_md = export_daily_digest_markdown(tz_name=tz_name, dashboard_base_url=base_url)
    weekly = build_weekly_report()
    delivery_logs = (
        DeliveryLog.query.order_by(DeliveryLog.sent_at.desc()).limit(25).all()
    )
    snapshots = (
        BriefingSnapshot.query.order_by(BriefingSnapshot.created_at.desc()).limit(20).all()
    )
    return render_template(
        "briefings.html",
        active_page="briefings",
        digest=digest,
        digest_md=digest_md,
        weekly=weekly,
        delivery_logs=delivery_logs,
        snapshots=snapshots,
    )


@dashboard_bp.route("/search")
def search_page():
    from app.intelligence.search_engine import search_events_fts

    query = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "ALL").strip().upper()
    priority = (request.args.get("priority") or "all").strip().lower()
    results_payload = (
        search_events_fts(
            query=query,
            category=None if category == "ALL" else category,
            priority=None if priority == "all" else priority,
            limit=40,
        )
        if query
        else {"query": "", "engine": "fts5", "count": 0, "results": []}
    )
    return render_template(
        "search.html",
        active_page="search",
        query=query,
        category=category,
        priority=priority,
        search_data=results_payload,
    )


@dashboard_bp.route("/watchlists")
def watchlists_page():
    from app.models import WatchMatch, WatchRule

    rules = WatchRule.query.order_by(WatchRule.created_at.desc()).all()
    recent_matches = (
        WatchMatch.query.order_by(WatchMatch.matched_at.desc()).limit(40).all()
    )
    return render_template(
        "watchlists.html",
        active_page="watchlists",
        rules=rules,
        recent_matches=recent_matches,
    )


@dashboard_bp.route("/synthesis")
def synthesis_page():
    from app.intelligence.synthesizer import build_strategic_synthesis

    window_hours = request.args.get("hours", type=int) or 168
    synth = build_strategic_synthesis(
        window_hours=window_hours,
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    return render_template(
        "synthesis.html",
        active_page="synthesis",
        synth=synth,
        window_hours=window_hours,
    )


@dashboard_bp.route("/cves")
def cves_page():
    from app.intelligence.cve_tracker import build_cve_radar

    cves = build_cve_radar(limit=120)
    return render_template(
        "cves.html",
        active_page="cves",
        cves=cves,
    )


@dashboard_bp.route("/ops")
def ops_page():
    from app.models import Source
    from app.routes.api import diagnostics_api

    diag = diagnostics_api().get_json()
    quarantined = Source.query.filter(
        (Source.enabled.is_(False)) | (Source.consecutive_failures > 0)
    ).order_by(Source.consecutive_failures.desc()).all()
    return render_template(
        "ops.html",
        active_page="ops",
        diag=diag,
        quarantined_sources=quarantined,
    )


@dashboard_bp.route("/api-docs")
def api_docs_page():
    api_groups = [
        (
            "Core & Events",
            [
                ("GET", "/api/health", "Liveness & DB counts"),
                ("GET", "/api/events", "List active events (filterable)"),
                ("GET", "/api/events/<id>", "Full event details, scores, summary"),
                ("POST", "/api/events/<id>/save", "Toggle bookmark"),
                ("POST", "/api/events/<id>/notes", "Save personal study notes"),
                ("POST", "/api/events/<id>/feedback", "Submit adaptive feedback"),
                ("POST", "/api/events/<id>/summarize", "Trigger LLM explanation"),
                ("GET", "/api/articles", "List collected articles"),
            ],
        ),
        (
            "V2 Graph, Citations & Signals",
            [
                ("GET", "/api/graph", "Knowledge graph nodes, edges & bridges"),
                ("GET", "/api/events/<id>/connections", "Entities & bridges for an event"),
                ("GET", "/api/signals", "List active anomaly & weak signals"),
                ("POST", "/api/signals/detect", "Rebuild graph & run 4 anomaly detectors"),
                ("GET", "/api/papers", "List indexed research papers"),
                ("POST", "/api/papers/<id>/enrich", "Enrich citations via OpenAlex/S2"),
                ("GET", "/api/study-queue", "Personalized Worth Studying Next queue"),
            ],
        ),
        (
            "V3–V4 Search, Watchlists & Exports",
            [
                ("GET", "/api/search", "SQLite FTS5 BM25 search"),
                ("POST", "/api/search/reindex", "Rebuild events_fts virtual table"),
                ("GET", "/api/watchlists", "List custom watch rules & matches"),
                ("POST", "/api/watchlists", "Create custom watch rule"),
                ("POST", "/api/watchlists/evaluate", "Evaluate all rules against events"),
                ("GET", "/api/synthesis", "Strategic multi-event synthesis JSON"),
                ("GET", "/api/export/events.csv", "Download events CSV"),
                ("GET", "/api/export/events.json", "Download events JSON archive"),
                ("GET", "/api/export/digest.md", "Download daily briefing Markdown"),
                ("GET", "/api/export/weekly.md", "Download weekly report Markdown"),
                ("GET", "/api/export/synthesis.md", "Download strategic synthesis Markdown"),
            ],
        ),
        (
            "V5–V7 Sources, CVE Radar, Ops & Notifications",
            [
                ("GET", "/api/cves", "Aggregated CVE & CISA KEV radar"),
                ("GET", "/api/sources", "List configured RSS/API sources"),
                ("POST", "/api/sources/discover", "Auto-discover RSS/Atom from homepage"),
                ("POST", "/api/sources/<id>/test", "Dry-run source connectivity test"),
                ("POST", "/api/sources/<id>/reset", "Reset quarantined source"),
                ("GET", "/api/sources/export.opml", "Export sources as OPML 2.0"),
                ("POST", "/api/sources/import.opml", "Import OPML 2.0 feed list"),
                ("POST", "/api/briefings/snapshot", "Save immutable briefing snapshot"),
                ("GET", "/api/diagnostics", "SQLite, WAL, FTS5 & backup telemetry"),
                ("POST", "/api/ops/backup", "Trigger online SQLite hot backup"),
                ("POST", "/api/ops/prune", "Prune expired logs & filtered articles"),
                ("GET", "/api/notifications/logs", "Inspect notifications & delivery logs"),
            ],
        ),
    ]
    return render_template(
        "api_docs.html",
        active_page="api_docs",
        api_groups=api_groups,
    )
