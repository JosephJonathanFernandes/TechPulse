"""V4 Custom Watchlist Rule Engine (deterministic keyword, domain & score matching)."""

from __future__ import annotations

import json

from app.extensions import db, utcnow
from app.models import Alert, Entity, Event, EventEntity, WatchMatch, WatchRule


def _event_searchable_text(event: Event) -> str:
    ent_rows = (
        db.session.query(Entity.name)
        .join(EventEntity, EventEntity.entity_id == Entity.id)
        .filter(EventEntity.event_id == event.id)
        .all()
    )
    parts = [
        event.title or "",
        event.description or "",
        " ".join(event.categories),
        " ".join(event.secondary_tags),
        " ".join(r[0] for r in ent_rows),
    ]
    if event.latest_summary:
        parts.append(event.latest_summary.what_happened or "")
        parts.append(event.latest_summary.what_is_new or "")
    return " ".join(parts).lower()


def evaluate_event_against_rules(
    event: Event, rules: list[WatchRule] | None = None
) -> list[WatchMatch]:
    """Match a single Event against enabled WatchRules, persisting deduplicated WatchMatches."""
    if event.status != "active":
        return []
    if rules is None:
        rules = WatchRule.query.filter_by(enabled=True).all()
    if not rules:
        return []

    haystack = _event_searchable_text(event)
    ev_cats = {c.upper() for c in event.categories}
    new_matches: list[WatchMatch] = []

    for rule in rules:
        if not rule.enabled:
            continue
        if event.latest_score < float(rule.min_score or 0.0):
            continue
        if rule.domains:
            allowed_domains = {d.upper() for d in rule.domains}
            if not (ev_cats & allowed_domains):
                continue

        keywords = [k.strip() for k in rule.keywords if k and k.strip()]
        if not keywords:
            continue

        matched = [kw for kw in keywords if kw.lower() in haystack]
        if rule.match_mode == "all":
            is_hit = len(matched) == len(keywords)
        else:
            is_hit = len(matched) > 0

        if not is_hit:
            continue

        existing = WatchMatch.query.filter_by(rule_id=rule.id, event_id=event.id).first()
        if existing:
            continue

        wm = WatchMatch(
            rule_id=rule.id,
            event_id=event.id,
            matched_keywords_json=json.dumps(matched),
            matched_at=utcnow(),
        )
        db.session.add(wm)
        rule.match_count = int(rule.match_count or 0) + 1
        rule.last_matched_at = wm.matched_at
        new_matches.append(wm)

        # Optional alert escalation (idempotent: only if no Alert already exists for event)
        if rule.notify_on_match and not Alert.query.filter_by(event_id=event.id).first():
            db.session.add(
                Alert(
                    event_id=event.id,
                    severity="critical" if event.priority == "critical" else "important",
                    status="pending",
                    reason=f"Watchlist '{rule.name}' matched: {', '.join(matched[:4])}",
                )
            )

    if new_matches:
        db.session.commit()
    return new_matches


def evaluate_all_watchlists() -> dict[str, int]:
    """Evaluate all enabled WatchRules across all active events."""
    rules = WatchRule.query.filter_by(enabled=True).all()
    events = Event.query.filter_by(status="active").order_by(Event.latest_score.desc()).all()

    total_new = 0
    for ev in events:
        total_new += len(evaluate_event_against_rules(ev, rules=rules))

    # Refresh exact match counts
    for rule in WatchRule.query.all():
        rule.match_count = WatchMatch.query.filter_by(rule_id=rule.id).count()
    db.session.commit()

    return {
        "rules_evaluated": len(rules),
        "events_scanned": len(events),
        "new_matches": total_new,
        "total_matches": WatchMatch.query.count(),
    }
