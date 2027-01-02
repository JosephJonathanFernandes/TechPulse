"""V9 tests for related events API, event triage, domain velocity, and saved export."""

from __future__ import annotations

from app.extensions import db
from app.models import Event, EventTag, SavedEvent, Tag, User


def test_v9_related_triage_velocity_and_saved_export(client):
    with client.application.app_context():
        user = User.query.filter_by(username="owner").first()
        if not user:
            user = User(username="owner")
            db.session.add(user)
            db.session.flush()

        tag = Tag.query.filter_by(name="LLM").first()
        if not tag:
            tag = Tag(name="LLM", tag_type="secondary")
            db.session.add(tag)
            db.session.flush()

        ev1 = Event(
            title="Open-weights reasoning model released",
            description="New 32B reasoning model.",
            primary_category="AI",
            priority="important",
            latest_score=76.0,
        )
        ev2 = Event(
            title="Benchmark suite for reasoning models",
            description="Evaluates 32B reasoning models.",
            primary_category="AI",
            priority="moderate",
            latest_score=58.0,
        )
        db.session.add_all([ev1, ev2])
        db.session.flush()

        db.session.add_all(
            [
                EventTag(event_id=ev1.id, tag_id=tag.id, confidence=0.9),
                EventTag(event_id=ev2.id, tag_id=tag.id, confidence=0.8),
                SavedEvent(user_id=user.id, event_id=ev1.id, notes="Compare with local quant."),
            ]
        )
        db.session.commit()
        ev1_id = ev1.id

    # 1. Related events API
    rel_resp = client.get(f"/api/events/{ev1_id}/related")
    assert rel_resp.status_code == 200
    rel_data = rel_resp.get_json()
    assert rel_data["event_id"] == ev1_id
    assert rel_data["count"] >= 1

    # 2. Triage API (valid + invalid)
    bad_triage = client.post(f"/api/events/{ev1_id}/triage", json={"triage": "invalid"})
    assert bad_triage.status_code == 400
    ok_triage = client.post(f"/api/events/{ev1_id}/triage", json={"triage": "reviewed"})
    assert ok_triage.status_code == 200
    assert ok_triage.get_json()["triage"] == "reviewed"

    # 3. Domain velocity API
    vel_resp = client.get("/api/trends/velocity")
    assert vel_resp.status_code == 200
    vel_data = vel_resp.get_json()
    assert vel_data["window_days"] == 7
    assert any(r["domain"] == "AI" and r["current_7d"] >= 2 for r in vel_data["velocity"])

    # 4. Saved events export (JSON + CSV)
    exp_json = client.get("/api/saved/export")
    assert exp_json.status_code == 200
    assert exp_json.get_json()["count"] >= 1

    exp_csv = client.get("/api/saved/export?format=csv")
    assert exp_csv.status_code == 200
    assert "text/csv" in exp_csv.content_type
    assert "Compare with local quant." in exp_csv.get_data(as_text=True)
