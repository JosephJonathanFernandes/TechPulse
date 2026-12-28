"""5-gate critical alert evaluation, formatting, and acknowledgment service."""

from __future__ import annotations

from datetime import timedelta

from app.extensions import db, utcnow
from app.models import Alert, Event, Notification, User, UserPreference
from app.notifications.notification_manager import NotificationManager
from app.notifications.templates import CRITICAL_ALERT_TEMPLATE


def format_critical_alert_message(
    event: Event, dashboard_base_url: str = "http://127.0.0.1:5000"
) -> str:
    """Format a critical alert matching Section 6.1."""
    summary = event.latest_summary
    sources = sorted({a.source.name for a in event.articles if a.source})
    source_line = ", ".join(sources[:4]) if sources else "Unknown"

    if summary:
        what_happened = summary.what_happened[:350]
        why_matters = summary.significance[:350]
        what_watch = summary.implications[:250]
    else:
        what_happened = (event.description or event.title)[:350]
        why_matters = (
            f"Scored {event.latest_score:.1f}/100 ({event.priority.upper()})"
            f"{' [Security Override]' if event.priority_override else ''} across {event.source_count} source(s)."
        )
        what_watch = "Open the dashboard for full source coverage and official advisories."

    return CRITICAL_ALERT_TEMPLATE.format(
        title=event.title,
        category=event.primary_category,
        priority=event.priority.upper(),
        verification=event.verification_status.upper(),
        what_happened=what_happened,
        why_it_matters=why_matters,
        what_to_watch=what_watch,
        sources=source_line,
        dashboard_link=f"{dashboard_base_url.rstrip('/')}/events/{event.id}",
    )


def evaluate_alert_eligibility(
    event: Event,
    user: User,
    min_credibility: float = 75.0,
) -> tuple[bool, str]:
    """Check all 5 critical-alert gates from Section F07."""
    prefs: UserPreference | None = user.preferences
    # Gate 5: Delivery eligibility
    if not prefs or not prefs.alerts_enabled:
        return False, "alerts_disabled"

    # Gate 1: Importance threshold (or confirmed security override)
    if not event.priority_override and event.latest_score < prefs.min_alert_score:
        return False, f"below_score_threshold ({event.latest_score:.1f} < {prefs.min_alert_score:.1f})"

    # Gate 2: Credibility & verification threshold
    score_rec = event.latest_score_record
    credibility = score_rec.credibility if score_rec else 0.0
    if event.verification_status == "unverified":
        return False, "event_unverified"
    if credibility < min_credibility:
        return False, f"below_credibility_threshold ({credibility:.1f} < {min_credibility:.1f})"

    # Gate 3: Duplicate-event check
    existing_alert = Alert.query.filter_by(event_id=event.id).first()
    if existing_alert:
        return False, "duplicate_event_alert"

    # Gate 4: Notification cooldown & daily alert cap
    now = utcnow()
    if prefs.cooldown_minutes > 0:
        cooldown_cutoff = now - timedelta(minutes=prefs.cooldown_minutes)
        recent_alert = Notification.query.filter(
            Notification.user_id == user.id,
            Notification.type == "critical_alert",
            Notification.scheduled_at >= cooldown_cutoff,
        ).first()
        if recent_alert:
            return False, "cooldown_active"

    day_cutoff = now - timedelta(hours=24)
    daily_count = Notification.query.filter(
        Notification.user_id == user.id,
        Notification.type == "critical_alert",
        Notification.scheduled_at >= day_cutoff,
    ).count()
    if daily_count >= prefs.max_daily_alerts:
        return False, "daily_alert_cap_reached"

    return True, "eligible"


def evaluate_and_queue_alert(
    event: Event,
    user: User,
    dashboard_base_url: str = "http://127.0.0.1:5000",
    min_credibility: float = 75.0,
    notification_manager: NotificationManager | None = None,
) -> tuple[Alert | None, str]:
    """Create an Alert and queued Notification if event passes all 5 gates."""
    eligible, reason = evaluate_alert_eligibility(
        event, user, min_credibility=min_credibility
    )
    if not eligible:
        return None, reason

    override_note = " (confirmed security override)" if event.priority_override else ""
    alert = Alert(
        event_id=event.id,
        severity="critical",
        status="pending",
        reason=f"Score {event.latest_score:.1f}/100{override_note}; verification={event.verification_status}",
    )
    db.session.add(alert)
    db.session.commit()

    payload = format_critical_alert_message(event, dashboard_base_url=dashboard_base_url)
    idem_key = f"critical_alert:{user.id}:{event.id}"
    mgr = notification_manager or NotificationManager(whatsapp_enabled=False, test_mode=True)
    mgr.queue_notification(
        user_id=user.id,
        notification_type="critical_alert",
        payload=payload,
        idempotency_key=idem_key,
        event_id=event.id,
    )
    return alert, "queued"


def acknowledge_alert(alert_id: int) -> Alert | None:
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return None
    alert.status = "acknowledged"
    alert.acknowledged_at = utcnow()
    db.session.commit()
    return alert


def dismiss_alert(alert_id: int) -> Alert | None:
    alert = db.session.get(Alert, alert_id)
    if not alert:
        return None
    alert.status = "dismissed"
    alert.acknowledged_at = utcnow()
    db.session.commit()
    return alert
