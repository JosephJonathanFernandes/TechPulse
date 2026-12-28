"""User, interest weights, notification preferences, and saved event models."""

from __future__ import annotations

from app.extensions import db, utcnow


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False, default="")
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    preferences = db.relationship(
        "UserPreference",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    interests = db.relationship(
        "UserInterest", back_populates="user", cascade="all, delete-orphan"
    )
    saved_events = db.relationship(
        "SavedEvent", back_populates="user", cascade="all, delete-orphan"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan"
    )


class UserInterest(db.Model):
    __tablename__ = "user_interests"
    __table_args__ = (
        db.UniqueConstraint("user_id", "tag_id", name="uq_user_interest_tag"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id = db.Column(
        db.Integer, db.ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True
    )
    weight = db.Column(db.Float, nullable=False, default=50.0)  # 0-100 scale

    user = db.relationship("User", back_populates="interests")
    tag = db.relationship("Tag")


class UserPreference(db.Model):
    __tablename__ = "user_preferences"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    timezone = db.Column(db.String(64), nullable=False, default="Asia/Kolkata")
    digest_time = db.Column(db.String(8), nullable=False, default="20:00")
    digest_enabled = db.Column(db.Boolean, nullable=False, default=True)
    alerts_enabled = db.Column(db.Boolean, nullable=False, default=True)
    whatsapp_opt_in = db.Column(db.Boolean, nullable=False, default=False)
    whatsapp_recipient = db.Column(db.String(32), nullable=False, default="")
    min_alert_score = db.Column(db.Float, nullable=False, default=85.0)
    cooldown_minutes = db.Column(db.Integer, nullable=False, default=30)
    max_daily_alerts = db.Column(db.Integer, nullable=False, default=5)

    user = db.relationship("User", back_populates="preferences")


class SavedEvent(db.Model):
    __tablename__ = "saved_events"
    __table_args__ = (
        db.UniqueConstraint("user_id", "event_id", name="uq_user_saved_event"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_id = db.Column(
        db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    notes = db.Column(db.Text, nullable=False, default="")
    saved_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="saved_events")
    event = db.relationship("Event", back_populates="saved_by")
