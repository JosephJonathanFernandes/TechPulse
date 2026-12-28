"""V4 Custom Watchlist rule and match models."""

from __future__ import annotations

import json

from app.extensions import db, utcnow


class WatchRule(db.Model):
    __tablename__ = "watch_rules"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    keywords_json = db.Column(db.Text, nullable=False, default="[]")
    match_mode = db.Column(db.String(12), nullable=False, default="any")  # any | all
    domains_json = db.Column(db.Text, nullable=False, default="[]")
    min_score = db.Column(db.Float, nullable=False, default=0.0)
    notify_on_match = db.Column(db.Boolean, nullable=False, default=False)
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    match_count = db.Column(db.Integer, nullable=False, default=0)
    last_matched_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    matches = db.relationship(
        "WatchMatch",
        back_populates="rule",
        cascade="all, delete-orphan",
        order_by="WatchMatch.matched_at.desc()",
    )

    @property
    def keywords(self) -> list[str]:
        try:
            return json.loads(self.keywords_json)
        except Exception:
            return []

    @property
    def domains(self) -> list[str]:
        try:
            return json.loads(self.domains_json)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "keywords": self.keywords,
            "match_mode": self.match_mode,
            "domains": self.domains,
            "min_score": round(float(self.min_score or 0.0), 1),
            "notify_on_match": self.notify_on_match,
            "enabled": self.enabled,
            "match_count": int(self.match_count or 0),
            "last_matched_at": self.last_matched_at.isoformat() if self.last_matched_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class WatchMatch(db.Model):
    __tablename__ = "watch_matches"
    __table_args__ = (
        db.UniqueConstraint("rule_id", "event_id", name="uq_watch_rule_event"),
    )

    id = db.Column(db.Integer, primary_key=True)
    rule_id = db.Column(
        db.Integer, db.ForeignKey("watch_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    matched_keywords_json = db.Column(db.Text, nullable=False, default="[]")
    matched_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    rule = db.relationship("WatchRule", back_populates="matches")
    event = db.relationship("Event")

    @property
    def matched_keywords(self) -> list[str]:
        try:
            return json.loads(self.matched_keywords_json)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "rule_id": self.rule_id,
            "rule_name": self.rule.name if self.rule else None,
            "event_id": self.event_id,
            "event_title": self.event.title if self.event else None,
            "event_category": self.event.primary_category if self.event else None,
            "event_priority": self.event.priority if self.event else None,
            "event_score": round(self.event.latest_score, 1) if self.event else 0.0,
            "matched_keywords": self.matched_keywords,
            "matched_at": self.matched_at.isoformat() if self.matched_at else None,
        }
