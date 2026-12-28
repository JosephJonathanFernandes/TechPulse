"""End-to-end news ingestion and intelligence pipeline orchestration."""

from __future__ import annotations

import logging
from datetime import timedelta

from flask import current_app

from app.collectors.base import PoliteHttpClient, RawArticle
from app.collectors.collector_manager import CollectorManager
from app.extensions import db, ensure_utc, utcnow
from app.intelligence.classifier import classify_text
from app.intelligence.event_clusterer import EventClusterer
from app.intelligence.importance import score_event_data
from app.intelligence.summarizer import build_llm_provider, generate_and_store_summary
from app.models import Article, Event, EventArticle, EventScore, EventTag, Source, Tag
from app.notifications.notification_manager import NotificationManager
from app.services.alert_service import evaluate_and_queue_alert
from app.services.event_service import get_default_user

logger = logging.getLogger("techpulse.services.news")


def _get_or_create_tag(name: str, tag_type: str = "secondary") -> Tag:
    tag = Tag.query.filter_by(name=name).first()
    if not tag:
        tag = Tag(name=name, tag_type=tag_type)
        db.session.add(tag)
        db.session.flush()
    return tag


def _get_user_interest_weights(user) -> dict[str, float]:
    if not user:
        return {}
    return {
        ui.tag.name: float(ui.weight)
        for ui in user.interests
        if ui.tag is not None
    }


def score_and_persist_event(event: Event, user=None, reference_now=None) -> EventScore:
    """Recompute deterministic score for an event, appending a new EventScore history row."""
    if user is None:
        user = get_default_user()
    interest_weights = _get_user_interest_weights(user)

    articles = event.articles
    source_reliabilities = [
        a.source.reliability_score for a in articles if a.source is not None
    ]
    # Use unique source reliabilities so one source repeating doesn't inflate corroboration
    seen_sources = set()
    unique_reliabilities: list[float] = []
    for a in articles:
        if a.source and a.source.id not in seen_sources:
            seen_sources.add(a.source.id)
            unique_reliabilities.append(a.source.reliability_score)

    metadata_list = [a.metadata_dict for a in articles]
    combined_desc = " ".join((a.description or "")[:600] for a in articles[:5])
    all_tags = list(event.secondary_tags)

    breakdown = score_event_data(
        title=event.title,
        description=combined_desc or event.description,
        primary_category=event.primary_category,
        all_tags=all_tags,
        source_reliabilities=unique_reliabilities or source_reliabilities,
        metadata_list=metadata_list,
        published_at=event.last_seen_at or event.first_seen_at,
        interest_weights=interest_weights,
        reference_now=reference_now,
    )

    score_row = EventScore(
        event_id=event.id,
        novelty=breakdown.novelty,
        technical_significance=breakdown.technical_significance,
        impact=breakdown.impact,
        credibility=breakdown.credibility,
        relevance=breakdown.relevance,
        total_score=breakdown.total_score,
        priority_override=breakdown.priority_override,
        explanation=breakdown.explanation_json(),
        scored_at=utcnow(),
    )
    db.session.add(score_row)
    event.latest_score = breakdown.total_score
    event.priority = breakdown.priority
    event.verification_status = breakdown.verification_status
    db.session.commit()
    return score_row


def process_article_into_event(
    article: Article,
    clusterer: EventClusterer | None = None,
    user=None,
    reference_now=None,
) -> tuple[Event, bool]:
    """Classify an article, cluster into an existing or new Event, and score it.

    Returns (event, is_new_event).
    """
    if article.is_filtered:
        # Filtered/promotional items are stored in articles table for auditability, not surfaced as events
        return None, False  # type: ignore[return-value]

    source_cat = article.source.category if article.source else None
    cls_res = classify_text(
        title=article.title,
        description=article.description,
        source_category=source_cat,
        metadata=article.metadata_dict,
    )

    if clusterer is None:
        clusterer = EventClusterer(
            similarity_threshold=current_app.config.get("EVENT_CLUSTER_THRESHOLD", 0.38),
            time_window_hours=current_app.config.get("EVENT_CLUSTER_WINDOW_HOURS", 72),
        )

    pub_dt = ensure_utc(article.published_at) or utcnow()
    window_start = pub_dt - timedelta(hours=clusterer.time_window_hours + 24)
    candidate_events = (
        Event.query.filter(
            Event.status == "active",
            Event.last_seen_at >= window_start,
        )
        .order_by(Event.last_seen_at.desc())
        .all()
    )

    matched_event, sim_score = clusterer.find_matching_event(
        article_title=article.title,
        article_description=article.description,
        article_published_at=pub_dt,
        article_categories=list(cls_res.categories.keys()),
        candidate_events=candidate_events,
    )

    is_new = False
    if matched_event is None:
        is_new = True
        matched_event = Event(
            title=article.title,
            description=(article.description or "")[:1000],
            primary_category=cls_res.primary_category,
            status="active",
            verification_status="reported",
            priority="low",
            latest_score=0.0,
            first_seen_at=pub_dt,
            last_seen_at=pub_dt,
        )
        db.session.add(matched_event)
        db.session.flush()
        sim_score = 1.0
    else:
        ev_first = ensure_utc(matched_event.first_seen_at) or pub_dt
        ev_last = ensure_utc(matched_event.last_seen_at) or pub_dt
        if pub_dt < ev_first:
            matched_event.first_seen_at = pub_dt
        if pub_dt > ev_last:
            matched_event.last_seen_at = pub_dt

    # Link article if not already linked
    existing_link = EventArticle.query.filter_by(
        event_id=matched_event.id, article_id=article.id
    ).first()
    if not existing_link:
        db.session.add(
            EventArticle(
                event_id=matched_event.id,
                article_id=article.id,
                similarity_score=sim_score,
            )
        )

    # Attach multi-label category and secondary tags
    for cat_name, conf in cls_res.categories.items():
        tag = _get_or_create_tag(cat_name, tag_type="category")
        existing_et = EventTag.query.filter_by(
            event_id=matched_event.id, tag_id=tag.id
        ).first()
        if not existing_et:
            db.session.add(
                EventTag(event_id=matched_event.id, tag_id=tag.id, confidence=conf)
            )
        elif conf > existing_et.confidence:
            existing_et.confidence = conf

    for tag_name, conf in cls_res.secondary_tags.items():
        tag = _get_or_create_tag(tag_name, tag_type="secondary")
        existing_et = EventTag.query.filter_by(
            event_id=matched_event.id, tag_id=tag.id
        ).first()
        if not existing_et:
            db.session.add(
                EventTag(event_id=matched_event.id, tag_id=tag.id, confidence=conf)
            )
        elif conf > existing_et.confidence:
            existing_et.confidence = conf

    db.session.commit()
    score_and_persist_event(matched_event, user=user, reference_now=reference_now)

    # Lightweight V2 knowledge extraction (entities & research paper index)
    try:
        from app.intelligence.citation_analyzer import analyze_event_paper
        from app.intelligence.knowledge_graph import (
            discover_event_relations,
            extract_and_link_entities,
        )

        extract_and_link_entities(matched_event)
        analyze_event_paper(matched_event)
        if current_app.config.get("V2_AUTO_RELATE_ON_INGEST", False):
            discover_event_relations(
                matched_event,
                use_lsa=(current_app.config.get("SEMANTIC_BACKEND", "tfidf") == "lsa"),
            )
    except Exception as exc:
        logger.warning("V2 enrichment skipped for event #%s: %s", matched_event.id, exc)

    # Lightweight V4 search index & watchlist rule matching
    try:
        from app.intelligence.search_engine import index_event
        from app.intelligence.watchlist_engine import evaluate_event_against_rules

        index_event(matched_event)
        evaluate_event_against_rules(matched_event)
    except Exception as exc:
        logger.warning("V4 indexing/watchlist skipped for event #%s: %s", matched_event.id, exc)

    return matched_event, is_new


def run_ingestion_pipeline(
    source_ids: list[int] | None = None,
    category: str | None = None,
    manager: CollectorManager | None = None,
    generate_summaries: bool = True,
    evaluate_alerts: bool = True,
) -> dict:
    """Run full collect -> filter -> dedup -> classify -> cluster -> score -> alert -> summarize pipeline."""
    if manager is None:
        http_client = PoliteHttpClient(
            user_agent=current_app.config.get("USER_AGENT", "TechPulse/1.0"),
            timeout=current_app.config.get("REQUEST_TIMEOUT_SECONDS", 15),
            respect_robots=current_app.config.get("RESPECT_ROBOTS_TXT", True),
        )
        manager = CollectorManager(
            http_client=http_client,
            max_article_age_days=current_app.config.get("MAX_ARTICLE_AGE_DAYS", 14),
        )

    collect_stats = manager.collect_all(source_ids=source_ids, category=category)
    new_articles: list[Article] = collect_stats["new_articles"]

    user = get_default_user()
    clusterer = EventClusterer(
        similarity_threshold=current_app.config.get("EVENT_CLUSTER_THRESHOLD", 0.38),
        time_window_hours=current_app.config.get("EVENT_CLUSTER_WINDOW_HOURS", 72),
    )

    touched_events: dict[int, Event] = {}
    new_events_count = 0
    for article in new_articles:
        if article.is_filtered:
            continue
        ev, is_new = process_article_into_event(article, clusterer=clusterer, user=user)
        if ev is not None:
            touched_events[ev.id] = ev
            if is_new:
                new_events_count += 1

    alerts_queued = 0
    summaries_generated = 0
    provider = build_llm_provider(current_app.config) if generate_summaries else None
    notif_mgr = NotificationManager.from_app_config(current_app.config)

    for ev in touched_events.values():
        if provider and ev.priority in {"critical", "important"} and not ev.latest_summary:
            summary = generate_and_store_summary(ev, provider)
            if summary:
                summaries_generated += 1

        if evaluate_alerts and user:
            alert, _ = evaluate_and_queue_alert(
                ev,
                user,
                dashboard_base_url=current_app.config.get(
                    "DASHBOARD_BASE_URL", "http://127.0.0.1:5000"
                ),
                min_credibility=current_app.config.get("MIN_ALERT_CREDIBILITY", 75.0),
                notification_manager=notif_mgr,
            )
            if alert:
                alerts_queued += 1

    return {
        "sources_attempted": collect_stats["sources_attempted"],
        "sources_succeeded": collect_stats["sources_succeeded"],
        "sources_failed": collect_stats["sources_failed"],
        "new_articles": len(new_articles),
        "new_events": new_events_count,
        "events_updated": len(touched_events),
        "alerts_queued": alerts_queued,
        "summaries_generated": summaries_generated,
    }


def ingest_raw_articles_batch(
    items: list[tuple[Source, RawArticle]],
    user=None,
    reference_now=None,
    max_age_days: int = 30,
    evaluate_alerts: bool = False,
) -> dict:
    """Ingest a batch of (Source, RawArticle) pairs through the real pipeline (used by demos & eval)."""
    manager = CollectorManager(max_article_age_days=max_age_days)
    clusterer = EventClusterer(
        similarity_threshold=current_app.config.get("EVENT_CLUSTER_THRESHOLD", 0.38),
        time_window_hours=current_app.config.get("EVENT_CLUSTER_WINDOW_HOURS", 72),
    )
    if user is None:
        user = get_default_user()

    ingested_articles: list[Article] = []
    touched_events: dict[int, Event] = {}
    new_events = 0
    duplicates_skipped = 0
    filtered_count = 0

    for source, raw in items:
        art = manager.ingest_raw_article(raw, source)
        if art is None:
            duplicates_skipped += 1
            continue
        db.session.commit()
        ingested_articles.append(art)
        if art.is_filtered:
            filtered_count += 1
            continue
        ev, is_new = process_article_into_event(
            art, clusterer=clusterer, user=user, reference_now=reference_now
        )
        if ev is not None:
            touched_events[ev.id] = ev
            if is_new:
                new_events += 1

    alerts_queued = 0
    if evaluate_alerts and user:
        notif_mgr = NotificationManager.from_app_config(current_app.config)
        for ev in touched_events.values():
            alert, _ = evaluate_and_queue_alert(
                ev,
                user,
                dashboard_base_url=current_app.config.get(
                    "DASHBOARD_BASE_URL", "http://127.0.0.1:5000"
                ),
                min_credibility=current_app.config.get("MIN_ALERT_CREDIBILITY", 75.0),
                notification_manager=notif_mgr,
            )
            if alert:
                alerts_queued += 1

    return {
        "articles_ingested": len(ingested_articles),
        "duplicates_skipped": duplicates_skipped,
        "filtered_count": filtered_count,
        "new_events": new_events,
        "touched_events": list(touched_events.values()),
        "alerts_queued": alerts_queued,
    }
