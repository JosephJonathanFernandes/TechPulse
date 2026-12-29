"""Notification queue, delivery log, and audit log models."""

from __future__ import annotations

from app.extensions import db, utcnow


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        db.Index("ix_notifications_user_event_type", "user_id", "event_id", "type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="SET NULL"), nullable=True, index=True
    )
    type = db.Column(
        db.String(32), nullable=False, index=True
    )  # critical_alert / daily_digest / test_message
    idempotency_key = db.Column(db.String(160), nullable=False, unique=True)
    payload = db.Column(db.Text, nullable=False, default="")
    status = db.Column(
        db.String(24), nullable=False, default="queued", index=True
    )  # queued/sent/delivered/read/failed/skipped/test_logged
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    attempts = db.Column(db.Integer, nullable=False, default=0)

    user = db.relationship("User", back_populates="notifications")
    event = db.relationship("Event")
    delivery_logs = db.relationship(
        "DeliveryLog",
        back_populates="notification",
        cascade="all, delete-orphan",
        order_by="DeliveryLog.sent_at.desc()",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "event_id": self.event_id,
            "type": self.type,
            "idempotency_key": self.idempotency_key,
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "attempts": self.attempts,
            "delivery_logs": [d.to_dict() for d in self.delivery_logs],
        }


class DeliveryLog(db.Model):
    __tablename__ = "delivery_logs"

    id = db.Column(db.Integer, primary_key=True)
    notification_id = db.Column(
        db.Integer,
        db.ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel = db.Column(db.String(32), nullable=False, default="whatsapp")
    provider_message_id = db.Column(db.String(160), nullable=True, index=True)
    status = db.Column(db.String(32), nullable=False)  # sent/delivered/read/failed/test_logged
    http_status = db.Column(db.Integer, nullable=True)
    error = db.Column(db.Text, nullable=True)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    notification = db.relationship("Notification", back_populates="delivery_logs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "notification_id": self.notification_id,
            "channel": self.channel,
            "provider_message_id": self.provider_message_id,
            "status": self.status,
            "http_status": self.http_status,
            "error": self.error,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class BriefingSnapshot(db.Model):
    __tablename__ = "briefing_snapshots"

    id = db.Column(db.Integer, primary_key=True)
    briefing_type = db.Column(
        db.String(32), nullable=False, index=True
    )  # daily_digest | weekly_report | strategic_synthesis
    title = db.Column(db.String(250), nullable=False)
    posture = db.Column(db.String(24), nullable=False, default="ACTIVE")
    event_count = db.Column(db.Integer, nullable=False, default=0)
    content_markdown = db.Column(db.Text, nullable=False)
    metadata_json = db.Column(db.Text, nullable=False, default="{}")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "briefing_type": self.briefing_type,
            "title": self.title,
            "posture": self.posture,
            "event_count": int(self.event_count or 0),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
