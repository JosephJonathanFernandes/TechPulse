"""Event query, bookmarking, related-event discovery, and manual merge/split services."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_

from app.extensions import db, utcnow
from app.intelligence.event_clusterer import TfidfSimilarityBackend
from app.models import (
    Alert,
    Article,
    AuditLog,
    Event,
    EventArticle,
    EventScore,
    EventTag,
    SavedEvent,
    Tag,
    User,
)


def get_default_user() -> User | None:
    return User.query.filter_by(username="owner").first() or User.query.first()


def query_events(
    category: str | None = None,
    priority: str | None = None,
    tag: str | None = None,
    search: str | None = None,
    hours: int | None = None,
    research_only: bool = False,
    saved_user_id: int | None = None,
    limit: int = 50,
):
    """Query active events with composable filters."""
    q = Event.query.filter(Event.status == "active")

    if category and category.upper() != "ALL":
        cat_upper = category.upper()
        q = q.outerjoin(EventTag, EventTag.event_id == Event.id).outerjoin(
            Tag, Tag.id == EventTag.tag_id
        ).filter(
            or_(
                Event.primary_category == cat_upper,
                Tag.name == cat_upper,
            )
        ).distinct()

    if priority and priority.lower() != "all":
        q = q.filter(Event.priority == priority.lower())

    if tag:
        tag_upper = tag.upper()
        q = q.join(EventTag, EventTag.event_id == Event.id).join(
            Tag, Tag.id == EventTag.tag_id
        ).filter(Tag.name == tag_upper).distinct()

    if research_only:
        q = q.join(EventTag, EventTag.event_id == Event.id).join(
            Tag, Tag.id == EventTag.tag_id
        ).filter(Tag.name.in_(["RESEARCH_PAPER", "OPEN_SOURCE"])).distinct()

    if saved_user_id is not None:
        q = q.join(SavedEvent, SavedEvent.event_id == Event.id).filter(
            SavedEvent.user_id == saved_user_id
        )

    if hours is not None and hours > 0:
        cutoff = utcnow() - timedelta(hours=hours)
        q = q.filter(Event.last_seen_at >= cutoff)

    if search and search.strip():
        like_term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Event.title.ilike(like_term),
                Event.description.ilike(like_term),
            )
        )

    return (
        q.order_by(Event.latest_score.desc(), Event.last_seen_at.desc())
        .limit(limit)
        .all()
    )


def toggle_save_event(user_id: int, event_id: int, notes: str = "") -> bool:
    """Bookmark or unbookmark an event. Returns True if now saved, False if removed."""
    existing = SavedEvent.query.filter_by(user_id=user_id, event_id=event_id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return False
    db.session.add(SavedEvent(user_id=user_id, event_id=event_id, notes=notes or ""))
    db.session.commit()
    return True


def is_event_saved(user_id: int | None, event_id: int) -> bool:
    if not user_id:
        return False
    return (
        SavedEvent.query.filter_by(user_id=user_id, event_id=event_id).first()
        is not None
    )


def get_saved_event_ids(user_id: int | None) -> set[int]:
    if not user_id:
        return set()
    rows = db.session.query(SavedEvent.event_id).filter_by(user_id=user_id).all()
    return {r[0] for r in rows}


def merge_events(source_event_id: int, target_event_id: int) -> Event:
    """Manually merge source_event into target_event, preserving all original articles."""
    if source_event_id == target_event_id:
        raise ValueError("Cannot merge an event into itself")
    source_ev = db.session.get(Event, source_event_id)
    target_ev = db.session.get(Event, target_event_id)
    if not source_ev or not target_ev:
        raise ValueError("One or both events not found")

    existing_art_ids = {link.article_id for link in target_ev.article_links}
    for link in list(source_ev.article_links):
        if link.article_id not in existing_art_ids:
            db.session.add(
                EventArticle(
                    event_id=target_ev.id,
                    article_id=link.article_id,
                    similarity_score=link.similarity_score,
                )
            )
            existing_art_ids.add(link.article_id)

    # Copy any missing tags
    existing_tag_ids = {tl.tag_id for tl in target_ev.tag_links}
    for tl in source_ev.tag_links:
        if tl.tag_id not in existing_tag_ids:
            db.session.add(
                EventTag(
                    event_id=target_ev.id,
                    tag_id=tl.tag_id,
                    confidence=tl.confidence,
                )
            )
            existing_tag_ids.add(tl.tag_id)

    if source_ev.first_seen_at and (
        not target_ev.first_seen_at or source_ev.first_seen_at < target_ev.first_seen_at
    ):
        target_ev.first_seen_at = source_ev.first_seen_at
    if source_ev.last_seen_at and (
        not target_ev.last_seen_at or source_ev.last_seen_at > target_ev.last_seen_at
    ):
        target_ev.last_seen_at = source_ev.last_seen_at

    source_ev.status = "merged"
    source_ev.merged_into_event_id = target_ev.id

    db.session.add(
        AuditLog(
            action="event_merged",
            entity_type="event",
            entity_id=target_ev.id,
            details=f"Merged event #{source_event_id} into #{target_event_id}",
        )
    )
    db.session.commit()
    return target_ev


def split_article_to_new_event(event_id: int, article_id: int) -> Event:
    """Manually split a mis-clustered article out of an event into its own standalone event."""
    link = EventArticle.query.filter_by(
        event_id=event_id, article_id=article_id
    ).first()
    if not link:
        raise ValueError("Article is not linked to the specified event")

    parent_ev = db.session.get(Event, event_id)
    if parent_ev and len(parent_ev.article_links) <= 1:
        raise ValueError("Cannot split the only article out of an event")

    article = db.session.get(Article, article_id)
    new_ev = Event(
        title=article.title,
        description=(article.description or "")[:1000],
        primary_category=parent_ev.primary_category if parent_ev else "INDUSTRY",
        status="active",
        verification_status="reported",
        priority="moderate",
        latest_score=50.0,
        first_seen_at=article.published_at or utcnow(),
        last_seen_at=article.published_at or utcnow(),
    )
    db.session.add(new_ev)
    db.session.flush()

    db.session.delete(link)
    db.session.add(
        EventArticle(event_id=new_ev.id, article_id=article.id, similarity_score=1.0)
    )
    db.session.add(
        AuditLog(
            action="article_split",
            entity_type="event",
            entity_id=new_ev.id,
            details=f"Split article #{article_id} from event #{event_id} into #{new_ev.id}",
        )
    )
    db.session.commit()
    return new_ev


def get_related_events(event: Event, limit: int = 5) -> list[Event]:
    """Discover related active events via shared tags and TF-IDF similarity."""
    candidates = (
        Event.query.filter(Event.status == "active", Event.id != event.id)
        .order_by(Event.last_seen_at.desc())
        .limit(60)
        .all()
    )
    if not candidates:
        return []

    ev_tags = set(event.secondary_tags) | {event.primary_category}
    backend = TfidfSimilarityBackend()
    query_text = f"{event.title} {event.description or ''}"
    cand_texts = [f"{c.title} {c.description or ''}" for c in candidates]
    sims = backend.score_one_to_many(query_text, cand_texts)

    ranked = []
    for cand, sim in zip(candidates, sims):
        cand_tags = set(cand.secondary_tags) | {cand.primary_category}
        shared = len(ev_tags & cand_tags)
        score = sim * 2.0 + shared * 0.25
        if score > 0.15:
            ranked.append((score, cand))

    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in ranked[:limit]]
