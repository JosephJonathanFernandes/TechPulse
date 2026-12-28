"""V2 Knowledge Graph, Cross-Domain Relations, Research Citations, Anomalies, and Feedback models."""

from __future__ import annotations

import json

from app.extensions import db, utcnow


class Entity(db.Model):
    __tablename__ = "entities"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    normalized_name = db.Column(db.String(160), nullable=False, unique=True, index=True)
    entity_type = db.Column(
        db.String(32), nullable=False, default="concept", index=True
    )  # organization, technology, vulnerability, model, standard, hardware, concept
    domain = db.Column(db.String(40), nullable=False, default="INDUSTRY")
    first_seen_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    mention_count = db.Column(db.Integer, nullable=False, default=1)

    event_links = db.relationship(
        "EventEntity", back_populates="entity", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "normalized_name": self.normalized_name,
            "entity_type": self.entity_type,
            "domain": self.domain,
            "mention_count": self.mention_count,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
        }


class EventEntity(db.Model):
    __tablename__ = "event_entities"
    __table_args__ = (
        db.UniqueConstraint("event_id", "entity_id", name="uq_event_entity"),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_id = db.Column(
        db.Integer, db.ForeignKey("entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confidence = db.Column(db.Float, nullable=False, default=0.85)
    role = db.Column(db.String(40), nullable=False, default="mentioned")

    event = db.relationship("Event", backref=db.backref("entity_links", cascade="all, delete-orphan"))
    entity = db.relationship("Entity", back_populates="event_links")


class EventRelation(db.Model):
    __tablename__ = "event_relations"
    __table_args__ = (
        db.UniqueConstraint(
            "source_event_id",
            "target_event_id",
            "relation_type",
            name="uq_event_relation_edge",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    source_event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_type = db.Column(
        db.String(40), nullable=False, index=True
    )  # cross_domain_bridge, shared_entity, semantic_link, same_cve_family
    strength = db.Column(db.Float, nullable=False, default=0.0)
    is_cross_domain = db.Column(db.Boolean, nullable=False, default=False, index=True)
    explanation = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    source_event = db.relationship("Event", foreign_keys=[source_event_id])
    target_event = db.relationship("Event", foreign_keys=[target_event_id])

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source_event_id": self.source_event_id,
            "target_event_id": self.target_event_id,
            "source_title": self.source_event.title if self.source_event else None,
            "target_title": self.target_event.title if self.target_event else None,
            "source_category": self.source_event.primary_category if self.source_event else None,
            "target_category": self.target_event.primary_category if self.target_event else None,
            "relation_type": self.relation_type,
            "strength": round(self.strength, 3),
            "is_cross_domain": self.is_cross_domain,
            "explanation": self.explanation,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ResearchPaper(db.Model):
    __tablename__ = "research_papers"

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_id = db.Column(
        db.Integer, db.ForeignKey("articles.id", ondelete="SET NULL"), nullable=True
    )
    arxiv_id = db.Column(db.String(40), nullable=True, index=True)
    doi = db.Column(db.String(120), nullable=True, index=True)
    title = db.Column(db.String(500), nullable=False)
    authors_json = db.Column(db.Text, nullable=False, default="[]")
    venue = db.Column(db.String(200), nullable=False, default="")
    github_url = db.Column(db.String(500), nullable=True)
    citation_count = db.Column(db.Integer, nullable=False, default=0)
    influential_citation_count = db.Column(db.Integer, nullable=False, default=0)
    citation_velocity = db.Column(db.Float, nullable=False, default=0.0)
    references_json = db.Column(db.Text, nullable=False, default="[]")
    concepts_json = db.Column(db.Text, nullable=False, default="[]")
    impact_score = db.Column(db.Float, nullable=False, default=0.0)
    last_enriched_at = db.Column(db.DateTime(timezone=True), nullable=True)

    event = db.relationship("Event", backref=db.backref("research_papers", cascade="all, delete-orphan"))
    article = db.relationship("Article")

    @property
    def authors(self) -> list[str]:
        try:
            return json.loads(self.authors_json)
        except Exception:
            return []

    @property
    def references(self) -> list[str]:
        try:
            return json.loads(self.references_json)
        except Exception:
            return []

    @property
    def concepts(self) -> list[str]:
        try:
            return json.loads(self.concepts_json)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "event_id": self.event_id,
            "article_id": self.article_id,
            "arxiv_id": self.arxiv_id,
            "doi": self.doi,
            "title": self.title,
            "authors": self.authors,
            "venue": self.venue,
            "github_url": self.github_url,
            "citation_count": self.citation_count,
            "influential_citation_count": self.influential_citation_count,
            "citation_velocity": round(self.citation_velocity, 2),
            "references": self.references,
            "concepts": self.concepts,
            "impact_score": round(self.impact_score, 1),
            "last_enriched_at": self.last_enriched_at.isoformat() if self.last_enriched_at else None,
        }


class AnomalySignal(db.Model):
    __tablename__ = "anomaly_signals"

    id = db.Column(db.Integer, primary_key=True)
    signal_type = db.Column(
        db.String(40), nullable=False, index=True
    )  # topic_burst, weak_signal, cross_domain_convergence, source_spike
    topic_or_entity = db.Column(db.String(160), nullable=False, index=True)
    domain = db.Column(db.String(40), nullable=False, default="MULTI")
    z_score = db.Column(db.Float, nullable=False, default=0.0)
    baseline_rate = db.Column(db.Float, nullable=False, default=0.0)
    current_rate = db.Column(db.Float, nullable=False, default=0.0)
    severity = db.Column(db.String(20), nullable=False, default="watch")  # high, medium, watch
    explanation = db.Column(db.Text, nullable=False, default="")
    linked_event_ids_json = db.Column(db.Text, nullable=False, default="[]")
    status = db.Column(
        db.String(24), nullable=False, default="active", index=True
    )  # active, acknowledged, dismissed
    detected_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    @property
    def linked_event_ids(self) -> list[int]:
        try:
            return json.loads(self.linked_event_ids_json)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "signal_type": self.signal_type,
            "topic_or_entity": self.topic_or_entity,
            "domain": self.domain,
            "z_score": round(self.z_score, 2),
            "baseline_rate": round(self.baseline_rate, 2),
            "current_rate": round(self.current_rate, 2),
            "severity": self.severity,
            "explanation": self.explanation,
            "linked_event_ids": self.linked_event_ids,
            "status": self.status,
            "detected_at": self.detected_at.isoformat() if self.detected_at else None,
        }


class UserFeedback(db.Model):
    __tablename__ = "user_feedback"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action = db.Column(
        db.String(24), nullable=False, index=True
    )  # upvote, downvote, studied, not_relevant
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    user = db.relationship("User")
    event = db.relationship("Event")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "event_id": self.event_id,
            "action": self.action,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
