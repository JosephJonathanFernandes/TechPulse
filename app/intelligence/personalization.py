"""V2 Adaptive Personalization, Feedback Learning, and Study Queue ranking."""

from __future__ import annotations

from collections import Counter

from app.extensions import db
from app.models import (
    Event,
    EventEntity,
    ResearchPaper,
    SavedEvent,
    Tag,
    User,
    UserFeedback,
    UserInterest,
)
from app.services.news_service import score_and_persist_event

FEEDBACK_DELTAS = {
    "upvote": 4.0,
    "studied": 2.0,
    "downvote": -5.0,
    "not_relevant": -6.0,
}


def record_user_feedback(
    user_id: int, event_id: int, action: str
) -> dict:
    """Persist user feedback and adaptively tune UserInterest tag weights."""
    action = (action or "").strip().lower()
    if action not in FEEDBACK_DELTAS:
        raise ValueError(f"Unsupported feedback action: {action}")

    event = db.session.get(Event, event_id)
    user = db.session.get(User, user_id)
    if not event or not user:
        raise ValueError("User or event not found")

    fb = UserFeedback(user_id=user.id, event_id=event.id, action=action)
    db.session.add(fb)

    delta = FEEDBACK_DELTAS[action]
    updated_tags: list[dict] = []
    target_names = set(event.categories) | set(event.secondary_tags)

    for tag_name in target_names:
        tag = Tag.query.filter_by(name=tag_name).first()
        if not tag:
            continue
        ui = UserInterest.query.filter_by(user_id=user.id, tag_id=tag.id).first()
        if not ui:
            new_w = max(5.0, min(100.0, 50.0 + delta))
            ui = UserInterest(user_id=user.id, tag_id=tag.id, weight=new_w)
            db.session.add(ui)
        else:
            ui.weight = max(5.0, min(100.0, ui.weight + delta))
        updated_tags.append({"tag": tag_name, "new_weight": round(ui.weight, 1)})

    db.session.commit()
    score_and_persist_event(event, user=user)

    return {
        "feedback_id": fb.id,
        "action": action,
        "updated_tags": updated_tags,
        "new_event_score": round(event.latest_score, 1),
    }


def compute_entity_affinities(user_id: int) -> dict[int, float]:
    """Derive entity affinity scores from bookmarked + upvoted/studied events."""
    affinities: Counter[int] = Counter()

    saved_ids = [r[0] for r in db.session.query(SavedEvent.event_id).filter_by(user_id=user_id).all()]
    for eid in saved_ids:
        for el in EventEntity.query.filter_by(event_id=eid).all():
            affinities[el.entity_id] += 2.5

    for fb in UserFeedback.query.filter_by(user_id=user_id).all():
        weight = {"upvote": 2.0, "studied": 1.5, "downvote": -2.0, "not_relevant": -2.5}.get(
            fb.action, 0.0
        )
        for el in EventEntity.query.filter_by(event_id=fb.event_id).all():
            affinities[el.entity_id] += weight

    return dict(affinities)


def rank_events_personalized(events: list[Event], user_id: int | None) -> list[dict]:
    """Attach non-destructive personalized_score + entity affinity explanation."""
    affinities = compute_entity_affinities(user_id) if user_id else {}
    ranked = []
    for ev in events:
        bonus = 0.0
        matched_entities = []
        if affinities:
            for el in EventEntity.query.filter_by(event_id=ev.id).all():
                val = affinities.get(el.entity_id, 0.0)
                if val != 0.0:
                    bonus += val
                    if el.entity and val > 0:
                        matched_entities.append(el.entity.name)
        bonus = max(-10.0, min(12.0, bonus))
        ranked.append(
            {
                "event": ev,
                "base_score": round(ev.latest_score, 1),
                "affinity_bonus": round(bonus, 1),
                "personalized_score": round(max(0.0, min(100.0, ev.latest_score + bonus)), 1),
                "matched_entities": matched_entities[:4],
            }
        )
    ranked.sort(key=lambda r: r["personalized_score"], reverse=True)
    return ranked


def build_study_queue(user_id: int | None, limit: int = 15) -> list[dict]:
    """Rank papers and high-technical-depth events worth studying next."""
    studied_ids: set[int] = set()
    if user_id:
        studied_ids = {
            fb.event_id
            for fb in UserFeedback.query.filter_by(user_id=user_id, action="studied").all()
        }

    affinities = compute_entity_affinities(user_id) if user_id else {}
    events = (
        Event.query.filter_by(status="active")
        .order_by(Event.latest_score.desc())
        .limit(80)
        .all()
    )

    queue = []
    for ev in events:
        if ev.id in studied_ids:
            continue
        score_rec = ev.latest_score_record
        if not score_rec:
            continue
        paper = ResearchPaper.query.filter_by(event_id=ev.id).first()
        # Focus on technically deep or research events
        if not paper and score_rec.technical_significance < 62.0:
            continue

        paper_bonus = (paper.impact_score * 0.25) if paper else 0.0
        aff_bonus = 0.0
        for el in EventEntity.query.filter_by(event_id=ev.id).all():
            aff_bonus += affinities.get(el.entity_id, 0.0)
        aff_bonus = max(-5.0, min(10.0, aff_bonus))

        study_score = round(
            min(
                100.0,
                0.45 * score_rec.technical_significance
                + 0.25 * score_rec.relevance
                + 0.15 * score_rec.novelty
                + paper_bonus
                + aff_bonus,
            ),
            1,
        )
        concepts = paper.concepts if paper else []
        if not concepts:
            concepts = [
                el.entity.name
                for el in EventEntity.query.filter_by(event_id=ev.id).all()
                if el.entity and el.entity.entity_type in {"concept", "technology", "standard"}
            ][:4]

        queue.append(
            {
                "event": ev,
                "paper": paper,
                "study_score": study_score,
                "concepts": concepts,
                "is_paper": paper is not None,
            }
        )

    queue.sort(key=lambda item: item["study_score"], reverse=True)
    return queue[:limit]
