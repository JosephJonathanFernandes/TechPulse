"""Basic trend velocity detection and weekly statistics analytics."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from app.extensions import ensure_utc, utcnow
from app.models import Article, Event


def detect_trending_topics(
    recent_hours: int = 48,
    baseline_days: int = 7,
    limit: int = 12,
) -> list[dict]:
    """Compare recent tag/category mention velocity against a trailing baseline window."""
    now = utcnow()
    recent_cutoff = now - timedelta(hours=recent_hours)
    baseline_cutoff = now - timedelta(days=baseline_days)

    events = Event.query.filter(
        Event.status == "active",
        Event.last_seen_at >= baseline_cutoff,
    ).all()

    recent_counts: Counter[str] = Counter()
    baseline_counts: Counter[str] = Counter()
    tag_events: dict[str, list[Event]] = defaultdict(list)

    for ev in events:
        ev_time = ensure_utc(ev.last_seen_at) or now
        all_labels = set(ev.secondary_tags) | {ev.primary_category}
        is_recent = ev_time >= recent_cutoff
        for label in all_labels:
            if not label:
                continue
            if is_recent:
                recent_counts[label] += 1
                tag_events[label].append(ev)
            else:
                baseline_counts[label] += 1

    # Normalize baseline counts into equivalent recent_hours window
    baseline_duration_hours = max(1.0, (baseline_days * 24) - recent_hours)
    scale = recent_hours / baseline_duration_hours

    topics: list[dict] = []
    for label, rec_count in recent_counts.items():
        base_raw = baseline_counts.get(label, 0)
        expected = base_raw * scale
        if expected > 0:
            pct_change = round(((rec_count - expected) / expected) * 100.0, 1)
            velocity_ratio = round(rec_count / expected, 2)
        else:
            pct_change = 100.0 if rec_count >= 2 else 50.0
            velocity_ratio = round(float(rec_count), 2)

        top_ev = sorted(
            tag_events[label], key=lambda e: e.latest_score, reverse=True
        )[:3]
        trend_score = round(rec_count * 12.0 + max(0.0, min(pct_change, 200.0)) * 0.35, 1)
        topics.append(
            {
                "topic": label,
                "recent_count": rec_count,
                "baseline_count": base_raw,
                "pct_change": pct_change,
                "velocity_ratio": velocity_ratio,
                "trend_score": trend_score,
                "top_events": [
                    {"id": e.id, "title": e.title, "priority": e.priority, "score": round(e.latest_score, 1)}
                    for e in top_ev
                ],
            }
        )

    topics.sort(key=lambda t: (t["trend_score"], t["recent_count"]), reverse=True)
    return topics[:limit]


def get_daily_volume_series(days: int = 7) -> dict:
    """Return Chart.js-ready daily article and event counts for the past N days."""
    now = utcnow()
    date_keys = [
        (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        for offset in range(days - 1, -1, -1)
    ]
    article_counts = Counter({k: 0 for k in date_keys})
    event_counts = Counter({k: 0 for k in date_keys})

    cutoff = now - timedelta(days=days)
    for art in Article.query.filter(Article.published_at >= cutoff).all():
        dt = ensure_utc(art.published_at)
        if dt:
            key = dt.strftime("%Y-%m-%d")
            if key in article_counts:
                article_counts[key] += 1

    for ev in Event.query.filter(Event.status == "active", Event.last_seen_at >= cutoff).all():
        dt = ensure_utc(ev.last_seen_at)
        if dt:
            key = dt.strftime("%Y-%m-%d")
            if key in event_counts:
                event_counts[key] += 1

    return {
        "labels": date_keys,
        "articles": [article_counts[k] for k in date_keys],
        "events": [event_counts[k] for k in date_keys],
    }


def get_domain_distribution() -> dict:
    """Return Chart.js-ready distribution of active events by primary category."""
    counts = Counter()
    for ev in Event.query.filter_by(status="active").all():
        counts[ev.primary_category] += 1
    ordered_cats = [
        "AI",
        "CYBERSECURITY",
        "QUANTUM",
        "COMPUTER_SCIENCE",
        "EMERGING_TECH",
        "INDUSTRY",
    ]
    return {
        "labels": ordered_cats,
        "values": [counts.get(cat, 0) for cat in ordered_cats],
    }


def build_weekly_report() -> dict:
    """Build a structured 7-day technology intelligence summary report."""
    now = utcnow()
    cutoff = now - timedelta(days=7)
    events = (
        Event.query.filter(Event.status == "active", Event.last_seen_at >= cutoff)
        .order_by(Event.latest_score.desc())
        .all()
    )
    articles_count = Article.query.filter(Article.published_at >= cutoff).count()
    by_category = Counter(e.primary_category for e in events)
    by_priority = Counter(e.priority for e in events)

    return {
        "window_start": cutoff.strftime("%Y-%m-%d"),
        "window_end": now.strftime("%Y-%m-%d"),
        "total_events": len(events),
        "total_articles": articles_count,
        "by_category": dict(by_category),
        "by_priority": dict(by_priority),
        "top_events": [e.to_dict() for e in events[:8]],
        "trending_topics": detect_trending_topics(recent_hours=72, baseline_days=14, limit=8),
    }
