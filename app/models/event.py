"""Event, scoring history, taxonomy tags, and alert models."""

from __future__ import annotations

import json

from app.extensions import db, utcnow


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(500), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    primary_category = db.Column(db.String(40), nullable=False, default="INDUSTRY", index=True)
    status = db.Column(db.String(24), nullable=False, default="active", index=True)
    verification_status = db.Column(db.String(24), nullable=False, default="reported")
    priority = db.Column(db.String(20), nullable=False, default="low", index=True)
    latest_score = db.Column(db.Float, nullable=False, default=0.0, index=True)
    first_seen_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    merged_into_event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )

    article_links = db.relationship(
        "EventArticle",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="EventArticle.added_at.asc()",
    )
    scores = db.relationship(
        "EventScore",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="EventScore.scored_at.desc()",
    )
    summaries = db.relationship(
        "Summary",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="Summary.version.desc()",
    )
    tag_links = db.relationship(
        "EventTag",
        back_populates="event",
        cascade="all, delete-orphan",
    )
    alerts = db.relationship(
        "Alert",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="Alert.created_at.desc()",
    )
    saved_by = db.relationship(
        "SavedEvent",
        back_populates="event",
        cascade="all, delete-orphan",
    )

    @property
    def articles(self) -> list:
        return [link.article for link in self.article_links if link.article is not None]

    @property
    def latest_score_record(self) -> EventScore | None:
        return self.scores[0] if self.scores else None

    @property
    def latest_summary(self):
        return self.summaries[0] if self.summaries else None

    @property
    def categories(self) -> list[str]:
        cats = [
            link.tag.name
            for link in self.tag_links
            if link.tag and link.tag.tag_type == "category"
        ]
        if self.primary_category and self.primary_category not in cats:
            cats.insert(0, self.primary_category)
        return cats

    @property
    def secondary_tags(self) -> list[str]:
        return [
            link.tag.name
            for link in self.tag_links
            if link.tag and link.tag.tag_type == "secondary"
        ]

    @property
    def source_count(self) -> int:
        return len({a.source_id for a in self.articles if a.source_id})

    @property
    def article_count(self) -> int:
        return len(self.article_links)

    @property
    def priority_override(self) -> bool:
        rec = self.latest_score_record
        return bool(rec and rec.priority_override)

    def to_dict(self, include_details: bool = False) -> dict:
        score_rec = self.latest_score_record
        summary = self.latest_summary
        data = {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "primary_category": self.primary_category,
            "categories": self.categories,
            "tags": self.secondary_tags,
            "status": self.status,
            "verification_status": self.verification_status,
            "priority": self.priority,
            "priority_override": self.priority_override,
            "latest_score": round(self.latest_score, 1),
            "article_count": self.article_count,
            "source_count": self.source_count,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "score_breakdown": score_rec.to_dict() if score_rec else None,
            "has_summary": summary is not None,
        }
        if include_details:
            data["articles"] = [
                {
                    **link.article.to_dict(),
                    "similarity_score": round(link.similarity_score, 3),
                }
                for link in self.article_links
                if link.article
            ]
            data["summary"] = summary.to_dict() if summary else None
            data["score_history"] = [s.to_dict() for s in self.scores[:10]]
            data["alerts"] = [a.to_dict() for a in self.alerts[:5]]
        return data


class EventArticle(db.Model):
    __tablename__ = "event_articles"
    __table_args__ = (
        db.UniqueConstraint("event_id", "article_id", name="uq_event_article"),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id = db.Column(
        db.Integer, db.ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    similarity_score = db.Column(db.Float, nullable=False, default=1.0)
    added_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    event = db.relationship("Event", back_populates="article_links")
    article = db.relationship("Article", back_populates="event_links")


class EventScore(db.Model):
    __tablename__ = "event_scores"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    novelty = db.Column(db.Float, nullable=False)
    technical_significance = db.Column(db.Float, nullable=False)
    impact = db.Column(db.Float, nullable=False)
    credibility = db.Column(db.Float, nullable=False)
    relevance = db.Column(db.Float, nullable=False)
    total_score = db.Column(db.Float, nullable=False)
    priority_override = db.Column(db.Boolean, nullable=False, default=False)
    explanation = db.Column(db.Text, nullable=False, default="{}")
    scored_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    event = db.relationship("Event", back_populates="scores")

    @property
    def explanation_dict(self) -> dict:
        try:
            return json.loads(self.explanation)
        except Exception:
            return {}

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "novelty": round(self.novelty, 1),
            "technical_significance": round(self.technical_significance, 1),
            "impact": round(self.impact, 1),
            "credibility": round(self.credibility, 1),
            "relevance": round(self.relevance, 1),
            "total_score": round(self.total_score, 1),
            "priority_override": self.priority_override,
            "explanation": self.explanation_dict,
            "scored_at": self.scored_at.isoformat() if self.scored_at else None,
        }


class Tag(db.Model):
    __tablename__ = "tags"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False, unique=True, index=True)
    tag_type = db.Column(db.String(20), nullable=False, default="secondary")  # category/secondary
    parent_id = db.Column(db.Integer, db.ForeignKey("tags.id", ondelete="SET NULL"), nullable=True)

    parent = db.relationship("Tag", remote_side=[id], backref="children")
    event_links = db.relationship("EventTag", back_populates="tag", cascade="all, delete-orphan")


class EventTag(db.Model):
    __tablename__ = "event_tags"
    __table_args__ = (db.UniqueConstraint("event_id", "tag_id", name="uq_event_tag"),)

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id = db.Column(
        db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confidence = db.Column(db.Float, nullable=False, default=1.0)

    event = db.relationship("Event", back_populates="tag_links")
    tag = db.relationship("Tag", back_populates="event_links")


class Alert(db.Model):
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    severity = db.Column(db.String(24), nullable=False, default="critical")
    status = db.Column(
        db.String(24), nullable=False, default="pending", index=True
    )  # pending/acknowledged/dismissed/dispatched
    reason = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    acknowledged_at = db.Column(db.DateTime(timezone=True), nullable=True)

    event = db.relationship("Event", back_populates="alerts")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "event_id": self.event_id,
            "event_title": self.event.title if self.event else None,
            "event_category": self.event.primary_category if self.event else None,
            "severity": self.severity,
            "status": self.status,
            "reason": self.reason,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "acknowledged_at": self.acknowledged_at.isoformat()
            if self.acknowledged_at
            else None,
        }
