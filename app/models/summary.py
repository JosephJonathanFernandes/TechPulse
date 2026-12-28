"""Versioned technical explanation summary model."""

from __future__ import annotations

import json

from app.extensions import db, utcnow


class Summary(db.Model):
    __tablename__ = "summaries"
    __table_args__ = (
        db.UniqueConstraint("event_id", "version", name="uq_summary_event_version"),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version = db.Column(db.Integer, nullable=False, default=1)
    what_happened = db.Column(db.Text, nullable=False)
    what_is_new = db.Column(db.Text, nullable=False, default="")
    how_it_works = db.Column(db.Text, nullable=False, default="")
    technical_details = db.Column(db.Text, nullable=False, default="")
    significance = db.Column(db.Text, nullable=False, default="")
    limitations = db.Column(db.Text, nullable=False, default="")
    what_to_learn = db.Column(db.Text, nullable=False, default="")
    implications = db.Column(db.Text, nullable=False, default="")
    facts_json = db.Column(db.Text, nullable=False, default="[]")
    interpretation_json = db.Column(db.Text, nullable=False, default="[]")
    citations_json = db.Column(db.Text, nullable=False, default="[]")
    missing_info = db.Column(db.Text, nullable=False, default="")
    model_name = db.Column(db.String(100), nullable=False, default="unknown")
    generated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    event = db.relationship("Event", back_populates="summaries")

    @property
    def facts(self) -> list[str]:
        try:
            return json.loads(self.facts_json)
        except Exception:
            return []

    @property
    def interpretation(self) -> list[str]:
        try:
            return json.loads(self.interpretation_json)
        except Exception:
            return []

    @property
    def citations(self) -> list[str]:
        try:
            return json.loads(self.citations_json)
        except Exception:
            return []

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "event_id": self.event_id,
            "version": self.version,
            "what_happened": self.what_happened,
            "what_is_new": self.what_is_new,
            "how_it_works": self.how_it_works,
            "technical_details": self.technical_details,
            "significance": self.significance,
            "limitations": self.limitations,
            "what_to_learn": self.what_to_learn,
            "implications": self.implications,
            "facts_from_sources": self.facts,
            "interpretation_notes": self.interpretation,
            "citations": self.citations,
            "missing_information": self.missing_info,
            "model_name": self.model_name,
            "generated_at": self.generated_at.isoformat() if self.generated_at else None,
        }
