"""Article model representing an individual publisher's report."""

from __future__ import annotations

import json

from app.extensions import db, utcnow


class Article(db.Model):
    __tablename__ = "articles"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(
        db.Integer, db.ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(500), nullable=False)
    url = db.Column(db.String(1000), nullable=False)
    canonical_url = db.Column(db.String(1000), nullable=False, unique=True, index=True)
    normalized_title_hash = db.Column(db.String(64), nullable=False, index=True)
    description = db.Column(db.Text, nullable=False, default="")
    content = db.Column(db.Text, nullable=False, default="")
    published_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    fetched_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    content_hash = db.Column(db.String(64), nullable=True, index=True)
    metadata_json = db.Column(db.Text, nullable=True)
    is_filtered = db.Column(db.Boolean, nullable=False, default=False)
    filter_reason = db.Column(db.String(200), nullable=True)

    source = db.relationship("Source", back_populates="articles")
    event_links = db.relationship(
        "EventArticle",
        back_populates="article",
        cascade="all, delete-orphan",
    )

    @property
    def metadata_dict(self) -> dict:
        if not self.metadata_json:
            return {}
        try:
            return json.loads(self.metadata_json)
        except Exception:
            return {}

    @property
    def primary_event(self):
        if not self.event_links:
            return None
        return self.event_links[0].event

    def to_dict(self) -> dict:
        event = self.primary_event
        return {
            "id": self.id,
            "source_id": self.source_id,
            "source_name": self.source.name if self.source else None,
            "source_category": self.source.category if self.source else None,
            "source_reliability": self.source.reliability_score if self.source else None,
            "title": self.title,
            "url": self.url,
            "canonical_url": self.canonical_url,
            "description": self.description,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
            "is_filtered": self.is_filtered,
            "filter_reason": self.filter_reason,
            "event_id": event.id if event else None,
            "event_priority": event.priority if event else None,
            "metadata": self.metadata_dict,
        }
