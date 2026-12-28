"""Notification manager handling idempotency, opt-in, test mode, and delivery logs."""

from __future__ import annotations

import logging

from app.extensions import db, utcnow
from app.models import DeliveryLog, Notification, User, UserPreference
from app.notifications.base import DeliveryResult, NotificationProvider
from app.notifications.whatsapp import WhatsAppCloudProvider

logger = logging.getLogger("techpulse.notifications.manager")


class NotificationManager:
    """Safely dispatches notifications without coupling failures to the intelligence engine."""

    def __init__(
        self,
        provider: NotificationProvider | None = None,
        whatsapp_enabled: bool = False,
        test_mode: bool = True,
    ) -> None:
        self.provider = provider
        self.whatsapp_enabled = whatsapp_enabled
        self.test_mode = test_mode

    @classmethod
    def from_app_config(cls, config) -> NotificationManager:
        enabled = bool(config.get("WHATSAPP_ENABLED"))
        test_mode = bool(config.get("WHATSAPP_TEST_MODE", True))
        provider = None
        if enabled and not test_mode:
            provider = WhatsAppCloudProvider(
                access_token=config.get("WHATSAPP_ACCESS_TOKEN", ""),
                phone_number_id=config.get("WHATSAPP_PHONE_NUMBER_ID", ""),
                api_version=config.get("WHATSAPP_API_VERSION", "v21.0"),
            )
        return cls(
            provider=provider,
            whatsapp_enabled=enabled,
            test_mode=test_mode,
        )

    def queue_notification(
        self,
        user_id: int,
        notification_type: str,
        payload: str,
        idempotency_key: str,
        event_id: int | None = None,
    ) -> tuple[Notification, bool]:
        """Insert a notification idempotently. Returns (notification, created_bool)."""
        existing = Notification.query.filter_by(idempotency_key=idempotency_key).first()
        if existing:
            return existing, False

        notif = Notification(
            user_id=user_id,
            event_id=event_id,
            type=notification_type,
            idempotency_key=idempotency_key,
            payload=payload,
            status="queued",
            scheduled_at=utcnow(),
            attempts=0,
        )
        db.session.add(notif)
        db.session.commit()
        return notif, True

    def dispatch_notification(
        self,
        notification: Notification,
        recipient_override: str | None = None,
    ) -> DeliveryResult:
        """Send a queued notification respecting master switch, test mode, and opt-in."""
        user = db.session.get(User, notification.user_id)
        prefs: UserPreference | None = user.preferences if user else None
        recipient = (
            recipient_override
            or (prefs.whatsapp_recipient if prefs else "")
            or ""
        ).strip()

        notification.attempts = (notification.attempts or 0) + 1

        # Safe local test mode prints/logs instead of sending over the network
        if self.test_mode or not self.whatsapp_enabled:
            logger.info(
                "[TEST MODE] Notification id=%s type=%s:\n%s",
                notification.id,
                notification.type,
                notification.payload[:600],
            )
            result = DeliveryResult(
                success=True,
                status="test_logged",
                provider_message_id=f"test-{notification.id}-{notification.attempts}",
            )
            notification.status = "test_logged"
            self._record_log(notification, result, channel="whatsapp_test")
            db.session.commit()
            return result

        # Explicit opt-in & recipient verification
        if not prefs or not prefs.whatsapp_opt_in:
            result = DeliveryResult(
                success=False,
                status="skipped",
                error="User has not opted in to WhatsApp notifications",
            )
            notification.status = "skipped"
            self._record_log(notification, result, channel="whatsapp")
            db.session.commit()
            return result

        if not recipient:
            result = DeliveryResult(
                success=False,
                status="failed",
                error="No WhatsApp recipient number configured",
            )
            notification.status = "failed"
            self._record_log(notification, result, channel="whatsapp")
            db.session.commit()
            return result

        if self.provider is None:
            result = DeliveryResult(
                success=False,
                status="failed",
                error="WhatsApp provider not initialized",
            )
            notification.status = "failed"
            self._record_log(notification, result, channel="whatsapp")
            db.session.commit()
            return result

        try:
            result = self.provider.send_message(recipient, notification.payload)
        except Exception as exc:
            logger.exception("Unexpected error dispatching notification id=%s", notification.id)
            result = DeliveryResult(success=False, status="failed", error=str(exc)[:500])

        notification.status = "sent" if result.success else "failed"
        self._record_log(notification, result, channel=self.provider.channel_name)
        db.session.commit()
        return result

    def dispatch_pending(self, limit: int = 20) -> dict[str, int]:
        pending = (
            Notification.query.filter_by(status="queued")
            .order_by(Notification.scheduled_at.asc())
            .limit(limit)
            .all()
        )
        sent = 0
        failed = 0
        for notif in pending:
            res = self.dispatch_notification(notif)
            if res.success:
                sent += 1
            else:
                failed += 1
        return {"processed": len(pending), "succeeded": sent, "failed": failed}

    def _record_log(
        self, notification: Notification, result: DeliveryResult, channel: str
    ) -> None:
        db.session.add(
            DeliveryLog(
                notification_id=notification.id,
                channel=channel,
                provider_message_id=result.provider_message_id,
                status=result.status,
                http_status=result.http_status,
                error=result.error,
                sent_at=utcnow(),
            )
        )


def process_whatsapp_webhook(payload: dict) -> int:
    """Persist asynchronous Meta WhatsApp delivery status updates from webhook JSON."""
    updated = 0
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for st in value.get("statuses") or []:
                msg_id = st.get("id")
                status_val = (st.get("status") or "").lower()
                if not msg_id or not status_val:
                    continue
                log_entry = (
                    DeliveryLog.query.filter_by(provider_message_id=msg_id)
                    .order_by(DeliveryLog.sent_at.desc())
                    .first()
                )
                if not log_entry:
                    continue
                errors = st.get("errors") or []
                err_text = (
                    errors[0].get("title", str(errors[0])) if errors else None
                )
                db.session.add(
                    DeliveryLog(
                        notification_id=log_entry.notification_id,
                        channel=log_entry.channel,
                        provider_message_id=msg_id,
                        status=status_val,
                        error=err_text,
                        sent_at=utcnow(),
                    )
                )
                if log_entry.notification and status_val in {"sent", "delivered", "read", "failed"}:
                    log_entry.notification.status = status_val
                updated += 1
    if updated:
        db.session.commit()
    return updated
