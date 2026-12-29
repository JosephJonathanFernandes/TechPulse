"""Source registry and collection run audit models."""

from __future__ import annotations

from app.extensions import db, utcnow


class Source(db.Model):
    __tablename__ = "sources"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    url = db.Column(db.String(500), nullable=False)
    feed_url = db.Column(db.String(500), nullable=False)
    adapter_type = db.Column(db.String(32), nullable=False, default="rss")
    api_format = db.Column(db.String(32), nullable=True)  # cisa_kev, nvd_v2, generic_json
    domain = db.Column(db.String(160), nullable=False, default="")
    category = db.Column(db.String(40), nullable=False, index=True)
    collection_frequency_minutes = db.Column(db.Integer, nullable=False, default=30)
    reliability_score = db.Column(db.Float, nullable=False, default=80.0)
    enabled = db.Column(db.Boolean, nullable=False, default=True, index=True)
    consecutive_failures = db.Column(
        db.Integer, nullable=False, default=0, server_default="0"
    )
    last_fetched_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_error = db.Column(db.Text, nullable=True)
    etag = db.Column(db.String(255), nullable=True)
    last_modified = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    articles = db.relationship("Article", back_populates="source", lazy="dynamic")
    collection_runs = db.relationship(
        "CollectionRun",
        back_populates="source",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "url": self.url,
            "feed_url": self.feed_url,
            "adapter_type": self.adapter_type,
            "api_format": self.api_format,
            "domain": self.domain,
            "category": self.category,
            "collection_frequency_minutes": self.collection_frequency_minutes,
            "reliability_score": self.reliability_score,
            "enabled": self.enabled,
            "consecutive_failures": int(self.consecutive_failures or 0),
            "last_fetched_at": self.last_fetched_at.isoformat()
            if self.last_fetched_at
            else None,
            "last_error": self.last_error,
        }


class CollectionRun(db.Model):
    __tablename__ = "collection_runs"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(
        db.Integer, db.ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(32), nullable=False, default="running")  # success/failed/partial
    articles_found = db.Column(db.Integer, nullable=False, default=0)
    articles_new = db.Column(db.Integer, nullable=False, default=0)
    error = db.Column(db.Text, nullable=True)

    source = db.relationship("Source", back_populates="collection_runs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source_id": self.source_id,
            "source_name": self.source.name if self.source else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "status": self.status,
            "articles_found": self.articles_found,
            "articles_new": self.articles_new,
            "error": self.error,
        }
