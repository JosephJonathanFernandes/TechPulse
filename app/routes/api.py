"""JSON REST API and official WhatsApp Cloud API webhook endpoints."""

from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify, request

from app.extensions import db, utcnow
from app.intelligence.summarizer import build_llm_provider, generate_and_store_summary
from app.intelligence.trend_detector import (
    build_weekly_report,
    detect_trending_topics,
    get_daily_volume_series,
    get_domain_distribution,
)
from app.models import Alert, Article, Event, Source
from app.notifications.notification_manager import (
    NotificationManager,
    process_whatsapp_webhook,
)
from app.notifications.whatsapp import verify_webhook_challenge, verify_webhook_signature
from app.services.alert_service import (
    acknowledge_alert,
    dismiss_alert,
    format_critical_alert_message,
)
from app.services.digest_service import build_daily_digest, format_daily_digest_text
from app.services.event_service import (
    get_default_user,
    is_event_saved,
    merge_events,
    query_events,
    split_article_to_new_event,
    toggle_save_event,
)
from app.services.news_service import run_ingestion_pipeline, score_and_persist_event

api_bp = Blueprint("api", __name__)


@api_bp.route("/health")
def health():
    try:
        sources_count = Source.query.count()
        events_count = Event.query.count()
        articles_count = Article.query.count()
        db_ok = True
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500
    return jsonify(
        {
            "status": "ok",
            "database": db_ok,
            "sources": sources_count,
            "articles": articles_count,
            "events": events_count,
            "ai_enabled": current_app.config.get("AI_ENABLED", False),
            "whatsapp_enabled": current_app.config.get("WHATSAPP_ENABLED", False),
            "whatsapp_test_mode": current_app.config.get("WHATSAPP_TEST_MODE", True),
            "timestamp": utcnow().isoformat(),
        }
    )


@api_bp.route("/events")
def list_events():
    category = request.args.get("category")
    priority = request.args.get("priority")
    tag = request.args.get("tag")
    search = request.args.get("q")
    hours = request.args.get("hours", type=int)
    limit = min(request.args.get("limit", type=int) or 50, 200)
    events = query_events(
        category=category,
        priority=priority,
        tag=tag,
        search=search,
        hours=hours,
        limit=limit,
    )
    return jsonify({"count": len(events), "events": [e.to_dict() for e in events]})


@api_bp.route("/events/<int:event_id>")
def get_event(event_id: int):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    user = get_default_user()
    data = event.to_dict(include_details=True)
    data["is_saved"] = is_event_saved(user.id if user else None, event.id)
    return jsonify(data)


@api_bp.route("/events/<int:event_id>/save", methods=["POST"])
def save_event(event_id: int):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    user = get_default_user()
    if not user:
        return jsonify({"error": "No user configured"}), 400
    body = request.get_json(silent=True) or {}
    saved = toggle_save_event(user.id, event.id, notes=body.get("notes", ""))
    return jsonify({"event_id": event.id, "saved": saved})


@api_bp.route("/events/<int:event_id>/notes", methods=["POST"])
def update_event_notes_api(event_id: int):
    from app.models import SavedEvent

    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    user = get_default_user()
    if not user:
        return jsonify({"error": "No user configured"}), 400
    body = request.get_json(silent=True) or {}
    notes = str(body.get("notes") or "")[:4000]
    row = SavedEvent.query.filter_by(user_id=user.id, event_id=event.id).first()
    if not row:
        row = SavedEvent(user_id=user.id, event_id=event.id, notes=notes)
        db.session.add(row)
    else:
        row.notes = notes
    db.session.commit()
    return jsonify({"event_id": event.id, "notes": row.notes, "saved": True})


@api_bp.route("/events/<int:event_id>/merge", methods=["POST"])
def merge_event_route(event_id: int):
    body = request.get_json(silent=True) or {}
    target_id = body.get("target_event_id")
    if not target_id:
        return jsonify({"error": "target_event_id is required"}), 400
    try:
        merged = merge_events(event_id, int(target_id))
        score_and_persist_event(merged)
        return jsonify({"status": "merged", "target_event": merged.to_dict()})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/events/<int:event_id>/split", methods=["POST"])
def split_event_route(event_id: int):
    body = request.get_json(silent=True) or {}
    article_id = body.get("article_id")
    if not article_id:
        return jsonify({"error": "article_id is required"}), 400
    try:
        new_ev = split_article_to_new_event(event_id, int(article_id))
        score_and_persist_event(new_ev)
        parent = db.session.get(Event, event_id)
        if parent:
            score_and_persist_event(parent)
        return jsonify({"status": "split", "new_event": new_ev.to_dict()})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/events/<int:event_id>/summarize", methods=["POST"])
def summarize_event_route(event_id: int):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    provider = build_llm_provider(current_app.config)
    if not provider:
        return (
            jsonify(
                {
                    "error": "AI summarization is disabled or missing API key. Configure AI_ENABLED=true and AI_API_KEY in .env."
                }
            ),
            400,
        )
    summary = generate_and_store_summary(event, provider)
    if not summary:
        return jsonify({"error": "Summary generation failed after retry; event left unchanged."}), 502
    return jsonify({"summary": summary.to_dict()})


@api_bp.route("/articles")
def list_articles():
    limit = min(request.args.get("limit", type=int) or 50, 200)
    search = (request.args.get("q") or "").strip()
    q = Article.query
    if search:
        q = q.filter(Article.title.ilike(f"%{search}%"))
    articles = q.order_by(Article.published_at.desc()).limit(limit).all()
    return jsonify({"count": len(articles), "articles": [a.to_dict() for a in articles]})


@api_bp.route("/alerts")
def list_alerts():
    status = request.args.get("status")
    q = Alert.query
    if status:
        q = q.filter_by(status=status)
    alerts = q.order_by(Alert.created_at.desc()).limit(50).all()
    return jsonify({"count": len(alerts), "alerts": [a.to_dict() for a in alerts]})


@api_bp.route("/alerts/<int:alert_id>/acknowledge", methods=["POST"])
def ack_alert(alert_id: int):
    alert = acknowledge_alert(alert_id)
    if not alert:
        return jsonify({"error": "Alert not found"}), 404
    return jsonify({"alert": alert.to_dict()})


@api_bp.route("/alerts/<int:alert_id>/dismiss", methods=["POST"])
def dismiss_alert_route(alert_id: int):
    alert = dismiss_alert(alert_id)
    if not alert:
        return jsonify({"error": "Alert not found"}), 404
    return jsonify({"alert": alert.to_dict()})


@api_bp.route("/trends")
def trends_api():
    return jsonify(
        {
            "trending_topics": detect_trending_topics(recent_hours=72, baseline_days=14, limit=12),
            "volume_series": get_daily_volume_series(days=7),
            "domain_distribution": get_domain_distribution(),
            "weekly_report": build_weekly_report(),
        }
    )


@api_bp.route("/sources", methods=["GET", "POST"])
def sources_api():
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        name = (body.get("name") or "").strip()
        feed_url = (body.get("feed_url") or "").strip()
        if not name or not feed_url:
            return jsonify({"error": "name and feed_url are required"}), 400
        if Source.query.filter_by(name=name).first():
            return jsonify({"error": "Source with this name already exists"}), 409
        src = Source(
            name=name,
            url=(body.get("url") or feed_url).strip(),
            feed_url=feed_url,
            adapter_type=(body.get("adapter_type") or "rss").lower(),
            api_format=body.get("api_format"),
            domain=(body.get("domain") or "").strip(),
            category=(body.get("category") or "INDUSTRY").upper(),
            collection_frequency_minutes=int(body.get("collection_frequency_minutes") or 30),
            reliability_score=float(body.get("reliability_score") or 80.0),
            enabled=bool(body.get("enabled", True)),
        )
        db.session.add(src)
        db.session.commit()
        return jsonify({"source": src.to_dict()}), 201

    sources = Source.query.order_by(Source.category.asc(), Source.name.asc()).all()
    return jsonify({"count": len(sources), "sources": [s.to_dict() for s in sources]})


@api_bp.route("/sources/<int:source_id>/toggle", methods=["POST"])
def toggle_source(source_id: int):
    src = db.session.get(Source, source_id)
    if not src:
        return jsonify({"error": "Source not found"}), 404
    src.enabled = not src.enabled
    db.session.commit()
    return jsonify({"source": src.to_dict()})


@api_bp.route("/collect", methods=["POST"])
def trigger_collect():
    body = request.get_json(silent=True) or {}
    source_id = body.get("source_id")
    category = body.get("category")
    stats = run_ingestion_pipeline(
        source_ids=[int(source_id)] if source_id else None,
        category=category,
        generate_summaries=False,
    )
    return jsonify(stats)


@api_bp.route("/digest/preview")
def digest_preview():
    digest = build_daily_digest(
        tz_name=current_app.config.get("TIMEZONE", "Asia/Kolkata"),
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    return jsonify(
        {
            "date": digest["date"],
            "category_counts": digest["category_counts"],
            "text": format_daily_digest_text(digest),
            "item_count": len(digest["top_developments"]),
        }
    )


@api_bp.route("/notifications/test", methods=["POST"])
def send_test_notification():
    user = get_default_user()
    if not user:
        return jsonify({"error": "No user configured"}), 400
    body = request.get_json(silent=True) or {}
    kind = body.get("kind", "digest")

    if kind == "alert":
        top_ev = (
            Event.query.filter_by(status="active")
            .order_by(Event.latest_score.desc())
            .first()
        )
        if top_ev:
            msg = format_critical_alert_message(
                top_ev,
                dashboard_base_url=current_app.config.get(
                    "DASHBOARD_BASE_URL", "http://127.0.0.1:5000"
                ),
            )
        else:
            msg = "TECHPULSE | TEST ALERT\nEverything is wired correctly."
    else:
        digest = build_daily_digest(
            tz_name=current_app.config.get("TIMEZONE", "Asia/Kolkata"),
            dashboard_base_url=current_app.config.get(
                "DASHBOARD_BASE_URL", "http://127.0.0.1:5000"
            ),
        )
        msg = format_daily_digest_text(digest)

    mgr = NotificationManager.from_app_config(current_app.config)
    idem = f"test:{kind}:{user.id}:{utcnow().strftime('%Y%m%d%H%M%S%f')}"
    notif, _ = mgr.queue_notification(
        user_id=user.id,
        notification_type="test_message",
        payload=msg,
        idempotency_key=idem,
    )
    result = mgr.dispatch_notification(notif)
    return jsonify(
        {
            "notification_id": notif.id,
            "status": result.status,
            "success": result.success,
            "error": result.error,
            "preview": msg[:800],
        }
    )


@api_bp.route("/webhooks/whatsapp", methods=["GET", "POST"])
def whatsapp_webhook():
    if request.method == "GET":
        ok, resp = verify_webhook_challenge(
            mode=request.args.get("hub.mode"),
            token=request.args.get("hub.verify_token"),
            challenge=request.args.get("hub.challenge"),
            expected_token=current_app.config.get("WHATSAPP_WEBHOOK_VERIFY_TOKEN", ""),
        )
        if ok:
            return Response(resp, status=200, mimetype="text/plain")
        return jsonify({"error": resp}), 403

    app_secret = current_app.config.get("META_APP_SECRET", "")
    raw_body = request.get_data()
    if app_secret:
        sig = request.headers.get("X-Hub-Signature-256")
        if not verify_webhook_signature(raw_body, sig, app_secret):
            return jsonify({"error": "Invalid webhook signature"}), 403

    payload = request.get_json(silent=True) or {}
    updated = process_whatsapp_webhook(payload)
    return jsonify({"status": "ok", "updated": updated})


# --- V2 Connected Intelligence API Endpoints ---


@api_bp.route("/graph")
def graph_api():
    from app.intelligence.knowledge_graph import export_graph_payload

    domain = request.args.get("domain")
    cross_only = request.args.get("cross_only") in {"1", "true", "yes"}
    limit = min(request.args.get("limit", type=int) or 60, 120)
    return jsonify(
        export_graph_payload(
            domain=None if (not domain or domain.upper() == "ALL") else domain,
            cross_domain_only=cross_only,
            limit=limit,
        )
    )


@api_bp.route("/signals")
def signals_api():
    from app.models import AnomalySignal

    signal_type = request.args.get("type")
    status = request.args.get("status", "active")
    q = AnomalySignal.query
    if status and status != "all":
        q = q.filter_by(status=status)
    if signal_type:
        q = q.filter_by(signal_type=signal_type)
    items = q.order_by(AnomalySignal.z_score.desc(), AnomalySignal.detected_at.desc()).limit(80).all()
    return jsonify({"count": len(items), "signals": [s.to_dict() for s in items]})


@api_bp.route("/signals/detect", methods=["POST"])
def signals_detect_api():
    from app.intelligence.anomaly_detector import detect_all_anomalies
    from app.intelligence.knowledge_graph import rebuild_knowledge_graph

    kg = rebuild_knowledge_graph(
        use_lsa=(current_app.config.get("SEMANTIC_BACKEND", "tfidf") == "lsa")
    )
    anomalies = detect_all_anomalies()
    return jsonify({"knowledge_graph": kg, "anomaly_signals": anomalies})


@api_bp.route("/signals/<int:signal_id>/acknowledge", methods=["POST"])
def signal_ack_api(signal_id: int):
    from app.intelligence.anomaly_detector import acknowledge_signal

    sig = acknowledge_signal(signal_id)
    if not sig:
        return jsonify({"error": "Signal not found"}), 404
    return jsonify({"signal": sig.to_dict()})


@api_bp.route("/signals/<int:signal_id>/dismiss", methods=["POST"])
def signal_dismiss_api(signal_id: int):
    from app.intelligence.anomaly_detector import dismiss_signal

    sig = dismiss_signal(signal_id)
    if not sig:
        return jsonify({"error": "Signal not found"}), 404
    return jsonify({"signal": sig.to_dict()})


@api_bp.route("/papers")
def papers_api():
    from app.models import ResearchPaper

    papers = (
        ResearchPaper.query.order_by(
            ResearchPaper.impact_score.desc(), ResearchPaper.citation_count.desc()
        )
        .limit(60)
        .all()
    )
    return jsonify({"count": len(papers), "papers": [p.to_dict() for p in papers]})


@api_bp.route("/papers/<int:paper_id>/enrich", methods=["POST"])
def paper_enrich_api(paper_id: int):
    from app.intelligence.citation_analyzer import (
        build_citation_provider,
        enrich_paper_citations,
    )
    from app.models import ResearchPaper

    paper = db.session.get(ResearchPaper, paper_id)
    if not paper:
        return jsonify({"error": "ResearchPaper not found"}), 404

    provider = build_citation_provider(current_app.config)
    if not provider:
        return (
            jsonify(
                {
                    "error": "Citation enrichment is disabled. Set CITATION_ENRICHMENT_ENABLED=true in .env."
                }
            ),
            400,
        )
    ok, msg = enrich_paper_citations(paper, provider)
    return jsonify({"success": ok, "message": msg, "paper": paper.to_dict()}), (200 if ok else 502)


@api_bp.route("/study-queue")
def study_queue_api():
    from app.intelligence.personalization import build_study_queue

    user = get_default_user()
    limit = min(request.args.get("limit", type=int) or 15, 50)
    queue = build_study_queue(user.id if user else None, limit=limit)
    return jsonify(
        {
            "count": len(queue),
            "items": [
                {
                    "event_id": item["event"].id,
                    "title": item["event"].title,
                    "category": item["event"].primary_category,
                    "priority": item["event"].priority,
                    "study_score": item["study_score"],
                    "is_paper": item["is_paper"],
                    "concepts": item["concepts"],
                    "paper": item["paper"].to_dict() if item["paper"] else None,
                }
                for item in queue
            ],
        }
    )


@api_bp.route("/events/<int:event_id>/feedback", methods=["POST"])
def event_feedback_api(event_id: int):
    from app.intelligence.personalization import record_user_feedback

    user = get_default_user()
    if not user:
        return jsonify({"error": "No user configured"}), 400
    body = request.get_json(silent=True) or {}
    action = body.get("action", "")
    try:
        result = record_user_feedback(user.id, event_id, action)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.route("/events/<int:event_id>/connections")
def event_connections_api(event_id: int):
    from app.intelligence.knowledge_graph import get_event_connections

    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    kg = get_event_connections(event_id)
    return jsonify(
        {
            "event_id": event_id,
            "entities": [e.to_dict() for e in kg["entities"]],
            "connections": [
                {
                    "relation_id": c["relation_id"],
                    "relation_type": c["relation_type"],
                    "strength": c["strength"],
                    "is_cross_domain": c["is_cross_domain"],
                    "explanation": c["explanation"],
                    "event": c["other_event_dict"],
                }
                for c in kg["connections"]
            ],
        }
    )


# --- V3 Export & Live Source Connection Tester ---


@api_bp.route("/export/events.csv")
def export_events_csv_api():
    from app.services.export_service import export_events_csv

    category = request.args.get("category")
    priority = request.args.get("priority")
    events = query_events(category=category, priority=priority, limit=500)
    csv_body = export_events_csv(events)
    return Response(
        csv_body,
        status=200,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="techpulse_events.csv"'},
    )


@api_bp.route("/export/events.json")
def export_events_json_api():
    import json

    from app.services.export_service import export_events_json

    category = request.args.get("category")
    priority = request.args.get("priority")
    events = query_events(category=category, priority=priority, limit=500)
    payload = export_events_json(events)
    return Response(
        json.dumps(payload, indent=2),
        status=200,
        mimetype="application/json",
        headers={"Content-Disposition": 'attachment; filename="techpulse_events.json"'},
    )


@api_bp.route("/export/digest.md")
def export_digest_md_api():
    from app.services.export_service import export_daily_digest_markdown

    md_body = export_daily_digest_markdown(
        tz_name=current_app.config.get("TIMEZONE", "Asia/Kolkata"),
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    return Response(
        md_body,
        status=200,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="techpulse_daily_digest.md"'},
    )


@api_bp.route("/export/weekly.md")
def export_weekly_md_api():
    from app.services.export_service import export_weekly_report_markdown

    md_body = export_weekly_report_markdown()
    return Response(
        md_body,
        status=200,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="techpulse_weekly_report.md"'},
    )


@api_bp.route("/sources/<int:source_id>/test", methods=["POST"])
def test_source_connection_api(source_id: int):
    """Dry-run fetch a source adapter without writing articles or CollectionRuns to SQLite."""
    import time

    from app.collectors.base import PoliteHttpClient
    from app.collectors.collector_manager import CollectorManager

    src = db.session.get(Source, source_id)
    if not src:
        return jsonify({"error": "Source not found"}), 404

    http_client = PoliteHttpClient(
        user_agent=current_app.config.get("USER_AGENT", "TechPulse/1.0"),
        timeout=min(current_app.config.get("REQUEST_TIMEOUT_SECONDS", 15), 10),
        respect_robots=current_app.config.get("RESPECT_ROBOTS_TXT", True),
    )
    mgr = CollectorManager(http_client=http_client)
    t0 = time.monotonic()
    try:
        adapter = mgr.get_adapter(src.adapter_type)
        items = adapter.fetch(src)
        latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
        # Ensure we do not persist ETag/Last-Modified side effects from dry-run
        db.session.rollback()
        return jsonify(
            {
                "ok": True,
                "source_id": src.id,
                "source_name": src.name,
                "latency_ms": latency_ms,
                "articles_found": len(items),
                "sample_titles": [it.title for it in items[:3]],
                "error": None,
            }
        )
    except Exception as exc:
        latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
        db.session.rollback()
        return jsonify(
            {
                "ok": False,
                "source_id": src.id,
                "source_name": src.name,
                "latency_ms": latency_ms,
                "articles_found": 0,
                "sample_titles": [],
                "error": str(exc)[:300],
            }
        ), 200


# --- V4 FTS5 Search, Watchlists & Strategic Synthesis API ---


@api_bp.route("/search")
def search_api():
    from app.intelligence.search_engine import search_events_fts

    q = (request.args.get("q") or "").strip()
    category = request.args.get("category")
    priority = request.args.get("priority")
    limit = min(request.args.get("limit", type=int) or 30, 100)
    data = search_events_fts(q, category=category, priority=priority, limit=limit)
    return jsonify(
        {
            "query": data["query"],
            "engine": data["engine"],
            "count": data["count"],
            "results": [
                {
                    "event": r["event_dict"],
                    "bm25_score": r["bm25_score"],
                    "snippet": r["snippet"],
                }
                for r in data["results"]
            ],
        }
    )


@api_bp.route("/search/reindex", methods=["POST"])
def search_reindex_api():
    from app.intelligence.search_engine import rebuild_fts_index

    return jsonify(rebuild_fts_index())


@api_bp.route("/watchlists", methods=["GET", "POST"])
def watchlists_api():
    import json

    from app.intelligence.watchlist_engine import evaluate_all_watchlists
    from app.models import WatchMatch, WatchRule

    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        name = (body.get("name") or "").strip()
        raw_kw = body.get("keywords") or []
        if isinstance(raw_kw, str):
            keywords = [k.strip() for k in raw_kw.split(",") if k.strip()]
        else:
            keywords = [str(k).strip() for k in raw_kw if str(k).strip()]
        if not name or not keywords:
            return jsonify({"error": "name and non-empty keywords are required"}), 400
        if WatchRule.query.filter_by(name=name).first():
            return jsonify({"error": "Watch rule with this name already exists"}), 409

        raw_doms = body.get("domains") or []
        if isinstance(raw_doms, str):
            domains = [d.strip().upper() for d in raw_doms.split(",") if d.strip()]
        else:
            domains = [str(d).strip().upper() for d in raw_doms if str(d).strip()]

        mode = (body.get("match_mode") or "any").strip().lower()
        if mode not in {"any", "all"}:
            mode = "any"

        rule = WatchRule(
            name=name,
            keywords_json=json.dumps(keywords),
            match_mode=mode,
            domains_json=json.dumps(domains),
            min_score=float(body.get("min_score") or 0.0),
            notify_on_match=bool(body.get("notify_on_match", False)),
            enabled=True,
        )
        db.session.add(rule)
        db.session.commit()
        evaluate_all_watchlists()
        return jsonify({"rule": rule.to_dict()}), 201

    rules = WatchRule.query.order_by(WatchRule.created_at.desc()).all()
    matches = WatchMatch.query.order_by(WatchMatch.matched_at.desc()).limit(30).all()
    return jsonify(
        {
            "rules": [r.to_dict() for r in rules],
            "recent_matches": [m.to_dict() for m in matches],
        }
    )


@api_bp.route("/watchlists/<int:rule_id>/toggle", methods=["POST"])
def toggle_watchlist_api(rule_id: int):
    from app.models import WatchRule

    rule = db.session.get(WatchRule, rule_id)
    if not rule:
        return jsonify({"error": "Watch rule not found"}), 404
    rule.enabled = not rule.enabled
    db.session.commit()
    return jsonify({"rule": rule.to_dict()})


@api_bp.route("/watchlists/<int:rule_id>", methods=["DELETE"])
def delete_watchlist_api(rule_id: int):
    from app.models import WatchRule

    rule = db.session.get(WatchRule, rule_id)
    if not rule:
        return jsonify({"error": "Watch rule not found"}), 404
    db.session.delete(rule)
    db.session.commit()
    return jsonify({"deleted": rule_id})


@api_bp.route("/watchlists/evaluate", methods=["POST"])
def evaluate_watchlists_api():
    from app.intelligence.watchlist_engine import evaluate_all_watchlists

    return jsonify(evaluate_all_watchlists())


@api_bp.route("/synthesis")
def synthesis_api():
    from app.intelligence.synthesizer import build_strategic_synthesis

    hours = request.args.get("hours", type=int) or 168
    synth = build_strategic_synthesis(
        window_hours=hours,
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    return jsonify({k: v for k, v in synth.items() if k != "immediate_action_events"})


@api_bp.route("/export/synthesis.md")
def export_synthesis_md_api():
    from app.intelligence.synthesizer import (
        build_strategic_synthesis,
        format_synthesis_markdown,
    )

    hours = request.args.get("hours", type=int) or 168
    synth = build_strategic_synthesis(
        window_hours=hours,
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    md_body = format_synthesis_markdown(synth)
    return Response(
        md_body,
        status=200,
        mimetype="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="techpulse_synthesis.md"'},
    )


# --- V5 Feed Discovery, Briefing Snapshots & System Diagnostics ---


@api_bp.route("/sources/discover", methods=["POST"])
def discover_source_feed_api():
    from app.collectors.base import PoliteHttpClient, discover_feed_url

    body = request.get_json(silent=True) or {}
    homepage = (body.get("url") or "").strip()
    if not homepage.startswith(("http://", "https://")):
        return jsonify({"error": "Valid http(s) homepage URL is required"}), 400

    client = PoliteHttpClient(
        user_agent=current_app.config.get("USER_AGENT", "TechPulse/1.0"),
        timeout=10,
        respect_robots=current_app.config.get("RESPECT_ROBOTS_TXT", True),
    )
    try:
        candidates = discover_feed_url(homepage, http_client=client)
        return jsonify({"ok": True, "url": homepage, "candidates": candidates})
    except Exception as exc:
        return jsonify({"ok": False, "url": homepage, "candidates": [], "error": str(exc)[:300]}), 200


@api_bp.route("/briefings/snapshot", methods=["POST"])
def create_briefing_snapshot_api():
    from app.services.export_service import save_briefing_snapshot

    body = request.get_json(silent=True) or {}
    btype = (body.get("briefing_type") or "daily_digest").strip()
    snap = save_briefing_snapshot(
        briefing_type=btype,
        tz_name=current_app.config.get("TIMEZONE", "Asia/Kolkata"),
        dashboard_base_url=current_app.config.get("DASHBOARD_BASE_URL", "http://127.0.0.1:5000"),
    )
    return jsonify({"snapshot": snap.to_dict()}), 201


@api_bp.route("/briefings/snapshots/<int:snapshot_id>.md")
def download_briefing_snapshot_api(snapshot_id: int):
    from app.models import BriefingSnapshot

    snap = db.session.get(BriefingSnapshot, snapshot_id)
    if not snap:
        return jsonify({"error": "Snapshot not found"}), 404
    return Response(
        snap.content_markdown,
        status=200,
        mimetype="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="techpulse_{snap.briefing_type}_{snap.id}.md"'
        },
    )


@api_bp.route("/diagnostics")
def diagnostics_api():
    from pathlib import Path

    from sqlalchemy import text

    from app.models import (
        Alert,
        AnomalySignal,
        BriefingSnapshot,
        CollectionRun,
        DeliveryLog,
        Entity,
        ResearchPaper,
        WatchRule,
    )

    instance_dir = Path(current_app.instance_path)
    db_file = instance_dir / "techpulse.db"
    wal_file = instance_dir / "techpulse.db-wal"
    backup_dir = instance_dir / "backups"
    backups = sorted(backup_dir.glob("*.db")) if backup_dir.exists() else []

    try:
        fts_rows = db.session.execute(text("SELECT COUNT(*) FROM events_fts")).scalar() or 0
    except Exception:
        fts_rows = 0

    quarantined = [
        s.name
        for s in Source.query.filter(
            Source.enabled.is_(False), Source.consecutive_failures > 0
        ).all()
    ]

    return jsonify(
        {
            "db_size_bytes": db_file.stat().st_size if db_file.exists() else 0,
            "wal_size_bytes": wal_file.stat().st_size if wal_file.exists() else 0,
            "fts5_indexed_events": int(fts_rows),
            "counts": {
                "sources": Source.query.count(),
                "sources_enabled": Source.query.filter_by(enabled=True).count(),
                "articles": Article.query.count(),
                "events_active": Event.query.filter_by(status="active").count(),
                "alerts_pending": Alert.query.filter_by(status="pending").count(),
                "entities": Entity.query.count(),
                "research_papers": ResearchPaper.query.count(),
                "signals_active": AnomalySignal.query.filter_by(status="active").count(),
                "watch_rules": WatchRule.query.count(),
                "briefing_snapshots": BriefingSnapshot.query.count(),
                "collection_runs": CollectionRun.query.count(),
                "delivery_logs": DeliveryLog.query.count(),
            },
            "quarantined_sources": quarantined,
            "backup_count": len(backups),
            "latest_backup": backups[-1].name if backups else None,
        }
    )


# --- V6 CVE Radar & Live Operations Controls ---


@api_bp.route("/cves")
def cves_api():
    from app.intelligence.cve_tracker import build_cve_radar

    limit = min(request.args.get("limit", type=int) or 100, 250)
    items = build_cve_radar(limit=limit)
    return jsonify({"count": len(items), "cves": items})


@api_bp.route("/sources/<int:source_id>/reset", methods=["POST"])
def reset_source_quarantine_api(source_id: int):
    src = db.session.get(Source, source_id)
    if not src:
        return jsonify({"error": "Source not found"}), 404
    src.enabled = True
    src.consecutive_failures = 0
    src.last_error = None
    db.session.commit()
    return jsonify({"source": src.to_dict()})


@api_bp.route("/ops/backup", methods=["POST"])
def ops_backup_api():
    from pathlib import Path

    from scripts.backup_db import backup_database

    instance_dir = Path(current_app.instance_path)
    db_file = instance_dir / "techpulse.db"
    if not db_file.exists():
        return jsonify({"error": "File-backed SQLite DB not found (testing/memory mode?)"}), 400
    dest = backup_database(db_file, instance_dir / "backups")
    return jsonify({"ok": True, "backup_file": dest.name, "size_bytes": dest.stat().st_size}), 201


@api_bp.route("/ops/prune", methods=["POST"])
def ops_prune_api():
    from scripts.prune_old_data import prune_database

    body = request.get_json(silent=True) or {}
    days = max(1, int(body.get("days") or 90))
    dry_run = bool(body.get("dry_run", False))
    res = prune_database(days=days, dry_run=dry_run, vacuum=False)
    return jsonify(res)


# --- V7 OPML Import/Export & Notification Logs ---


@api_bp.route("/sources/export.opml")
def export_sources_opml_api():
    from app.services.opml_service import export_sources_opml

    xml_body = export_sources_opml()
    return Response(
        xml_body,
        status=200,
        mimetype="text/x-opml; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="techpulse_sources.opml"'},
    )


@api_bp.route("/sources/import.opml", methods=["POST"])
def import_sources_opml_api():
    from app.services.opml_service import import_sources_opml

    xml_text = ""
    if "file" in request.files:
        xml_text = request.files["file"].read().decode("utf-8", errors="replace")
    else:
        body = request.get_json(silent=True) or {}
        xml_text = body.get("opml") or request.get_data(as_text=True) or ""

    if not xml_text.strip():
        return jsonify({"error": "OPML XML content is required"}), 400
    try:
        stats = import_sources_opml(xml_text)
        return jsonify(stats), 200
    except Exception as exc:
        return jsonify({"error": f"Invalid OPML: {exc}"}), 400


@api_bp.route("/notifications/logs")
def notification_logs_api():
    from app.models import DeliveryLog, Notification

    notifs = Notification.query.order_by(Notification.scheduled_at.desc()).limit(30).all()
    logs = DeliveryLog.query.order_by(DeliveryLog.sent_at.desc()).limit(50).all()
    return jsonify(
        {
            "notifications": [n.to_dict() for n in notifs],
            "delivery_logs": [l.to_dict() for l in logs],
        }
    )


@api_bp.route("/events/<int:event_id>/related")
def related_events_api(event_id: int):
    from app.services.event_service import get_related_events

    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    limit = min(request.args.get("limit", type=int) or 5, 20)
    related = get_related_events(event, limit=limit)
    return jsonify(
        {
            "event_id": event.id,
            "count": len(related),
            "related": [e.to_dict() for e in related],
        }
    )


@api_bp.route("/events/<int:event_id>/triage", methods=["POST"])
def triage_event_api(event_id: int):
    import json
    from app.models import AuditLog

    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"error": "Event not found"}), 404
    payload = request.get_json(silent=True) or {}
    triage = (payload.get("triage") or "").strip().lower()
    if triage not in {"unread", "reading", "reviewed"}:
        return jsonify({"error": "triage must be one of: unread, reading, reviewed"}), 400
    db.session.add(
        AuditLog(
            action="event_triage",
            entity_type="event",
            entity_id=event.id,
            details=json.dumps({"triage": triage}),
        )
    )
    db.session.commit()
    return jsonify({"event_id": event.id, "triage": triage})


@api_bp.route("/trends/velocity")
def trends_velocity_api():
    from datetime import timedelta

    now = utcnow()
    cur_start = now - timedelta(days=7)
    prev_start = now - timedelta(days=14)
    domains = ["AI", "CYBERSECURITY", "QUANTUM", "COMPUTER_SCIENCE", "EMERGING_TECH", "INDUSTRY"]

    rows = []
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
        rows.append(
            {
                "domain": domain,
                "current_7d": cur_count,
                "previous_7d": prev_count,
                "delta": delta,
                "pct_change": pct,
            }
        )
    return jsonify({"window_days": 7, "velocity": rows})


@api_bp.route("/saved/export")
def export_saved_events_api():
    import csv
    import io
    from app.models import SavedEvent

    user = get_default_user()
    if not user:
        return jsonify({"saved": []})
    saved_rows = (
        SavedEvent.query.filter_by(user_id=user.id)
        .order_by(SavedEvent.saved_at.desc())
        .all()
    )
    items = []
    for s in saved_rows:
        ev = s.event
        if not ev:
            continue
        items.append(
            {
                "event_id": ev.id,
                "title": ev.title,
                "category": ev.primary_category,
                "priority": ev.priority,
                "score": round(ev.latest_score or 0.0, 1),
                "notes": getattr(s, "notes", "") or "",
                "saved_at": s.saved_at.isoformat() if s.saved_at else "",
            }
        )

    fmt = (request.args.get("format") or "json").strip().lower()
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=["event_id", "title", "category", "priority", "score", "notes", "saved_at"],
        )
        writer.writeheader()
        writer.writerows(items)
        return Response(
            buf.getvalue(),
            status=200,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="techpulse_saved_events.csv"'},
        )
    return jsonify({"count": len(items), "saved": items})


@api_bp.route("/articles/ingest", methods=["POST"])
def ingest_article_api():
    import hashlib
    from app.collectors.base import canonicalize_url
    from app.intelligence.classifier import classify_text
    from app.intelligence.deduplicator import compute_content_hash
    from app.models import EventArticle

    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    url = (payload.get("url") or "").strip()
    description = (payload.get("description") or "").strip()
    source_name = (payload.get("source_name") or "Manual Capture").strip()

    if not title or not url:
        return jsonify({"error": "Both 'title' and 'url' are required"}), 400

    canonical = canonicalize_url(url)
    existing = Article.query.filter_by(canonical_url=canonical).first()
    if existing:
        return jsonify({"status": "duplicate", "article_id": existing.id}), 200

    source = Source.query.filter_by(name=source_name).first()
    if not source:
        source = Source(
            name=source_name,
            url=url,
            feed_url=url,
            domain=canonical.split("/")[2] if "://" in canonical else "manual",
            category="INDUSTRY",
            adapter_type="manual",
            reliability_score=0.8,
            enabled=False,
        )
        db.session.add(source)
        db.session.flush()

    article = Article(
        source_id=source.id,
        title=title,
        url=url,
        canonical_url=canonical,
        normalized_title_hash=hashlib.sha256(title.lower().encode("utf-8")).hexdigest(),
        description=description,
        published_at=utcnow(),
        content_hash=compute_content_hash(f"{title} {description}"),
    )
    db.session.add(article)
    db.session.flush()

    cls_res = classify_text(f"{title} {description}")
    event = Event(
        title=title,
        description=description,
        primary_category=cls_res.primary_category,
    )
    db.session.add(event)
    db.session.flush()
    db.session.add(EventArticle(event_id=event.id, article_id=article.id, similarity_score=1.0))
    score_and_persist_event(event)
    db.session.commit()
    return jsonify(
        {
            "status": "ingested",
            "article_id": article.id,
            "event_id": event.id,
            "primary_category": event.primary_category,
            "score": round(event.latest_score or 0.0, 1),
        }
    ), 201
