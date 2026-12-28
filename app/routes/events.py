"""Event detail page route."""

from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from app.extensions import db
from app.intelligence.knowledge_graph import get_event_connections
from app.models import Event, ResearchPaper, UserFeedback
from app.services.event_service import (
    get_default_user,
    get_related_events,
    is_event_saved,
)

events_bp = Blueprint("events", __name__)


@events_bp.route("/events/<int:event_id>")
def event_detail(event_id: int):
    event = db.session.get(Event, event_id)
    if not event:
        abort(404)

    user = get_default_user()
    saved = is_event_saved(user.id if user else None, event.id)
    selected_version = request.args.get("version", type=int)

    summary = event.latest_summary
    if selected_version and event.summaries:
        match = next((s for s in event.summaries if s.version == selected_version), None)
        if match:
            summary = match

    related_events = get_related_events(event, limit=5)
    merge_candidates = (
        Event.query.filter(Event.status == "active", Event.id != event.id)
        .order_by(Event.last_seen_at.desc())
        .limit(40)
        .all()
    )
    kg_data = get_event_connections(event.id)
    paper = ResearchPaper.query.filter_by(event_id=event.id).first()
    recent_feedback = (
        [
            fb.action
            for fb in UserFeedback.query.filter_by(
                user_id=user.id, event_id=event.id
            ).all()
        ]
        if user
        else []
    )

    return render_template(
        "event_detail.html",
        active_page="overview",
        event=event,
        summary=summary,
        score_record=event.latest_score_record,
        score_history=event.scores[:10],
        related_events=related_events,
        merge_candidates=merge_candidates,
        is_saved=saved,
        entities=kg_data["entities"],
        connections=kg_data["connections"],
        paper=paper,
        recent_feedback=recent_feedback,
    )
