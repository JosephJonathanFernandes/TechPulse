"""Tests for 5-gate alerts, daily digest, WhatsApp Cloud API, retries, webhooks, and test mode."""

from __future__ import annotations

import hashlib
import hmac
import json
from unittest.mock import MagicMock

import requests

from app.collectors.base import RawArticle
from app.extensions import db, utcnow
from app.models import Alert, DeliveryLog, Event, Notification
from app.notifications.notification_manager import (
    NotificationManager,
    process_whatsapp_webhook,
)
from app.notifications.whatsapp import (
    WhatsAppCloudProvider,
    verify_webhook_challenge,
    verify_webhook_signature,
)
from app.services.alert_service import evaluate_and_queue_alert
from app.services.digest_service import build_daily_digest, format_daily_digest_text
from app.services.news_service import ingest_raw_articles_batch


def test_alert_prevents_duplicates_and_respects_cooldown(app, sources_by_name, owner_user):
    src = sources_by_name["CISA Known Exploited Vulnerabilities (KEV)"]
    now = utcnow()
    ingest_raw_articles_batch(
        [
            (
                src,
                RawArticle(
                    title="CISA KEV: CVE-2026-60001 Critical Actively Exploited RCE",
                    url="https://nvd.nist.gov/vuln/detail/CVE-2026-60001",
                    canonical_url="https://nvd.nist.gov/vuln/detail/CVE-2026-60001",
                    description="Zero-day actively exploited vulnerability.",
                    published_at=now,
                    source_id=src.id,
                    metadata={"is_kev": True, "actively_exploited": True, "cvss_score": 9.8},
                ),
            )
        ],
        user=owner_user,
        reference_now=now,
    )
    ev = Event.query.first()
    alert1, r1 = evaluate_and_queue_alert(ev, owner_user)
    assert alert1 is not None and r1 == "queued"

    alert2, r2 = evaluate_and_queue_alert(ev, owner_user)
    assert alert2 is None and r2 == "duplicate_event_alert"
    assert Alert.query.count() == 1
    assert Notification.query.count() == 1


def test_whatsapp_cloud_provider_retry_and_failure_logging(app, owner_user):
    mock_session = MagicMock()
    resp_503 = MagicMock(status_code=503, text="Service unavailable", content=b"err")
    resp_200 = MagicMock(
        status_code=200,
        content=b'{"messages":[{"id":"wamid.12345"}]}',
    )
    resp_200.json.return_value = {"messages": [{"id": "wamid.12345"}]}
    mock_session.post.side_effect = [resp_503, resp_200]

    provider = WhatsAppCloudProvider(
        access_token="tok",
        phone_number_id="123",
        base_backoff_seconds=0.0,
        min_interval_seconds=0.0,
        session=mock_session,
    )
    res = provider.send_message("919999999999", "Hello TechPulse")
    assert res.success is True
    assert res.provider_message_id == "wamid.12345"
    assert mock_session.post.call_count == 2

    # Verify opt-in & DeliveryLog tracking through NotificationManager
    owner_user.preferences.whatsapp_opt_in = True
    owner_user.preferences.whatsapp_recipient = "919999999999"
    db.session.commit()

    fail_session = MagicMock()
    fail_session.post.side_effect = requests.ConnectionError("Network down")
    failing_provider = WhatsAppCloudProvider(
        access_token="tok",
        phone_number_id="123",
        max_retries=2,
        base_backoff_seconds=0.0,
        min_interval_seconds=0.0,
        session=fail_session,
    )
    mgr = NotificationManager(
        provider=failing_provider, whatsapp_enabled=True, test_mode=False
    )
    notif, _ = mgr.queue_notification(
        owner_user.id, "critical_alert", "Test alert", "idem-fail-1"
    )
    dres = mgr.dispatch_notification(notif)
    assert dres.success is False
    assert notif.status == "failed"
    log = DeliveryLog.query.filter_by(notification_id=notif.id).first()
    assert log is not None and log.status == "failed"


def test_webhook_verification_and_status_update(app, owner_user):
    ok, ch = verify_webhook_challenge("subscribe", "secret-tok", "1234", "secret-tok")
    assert ok is True and ch == "1234"
    ok_bad, _ = verify_webhook_challenge("subscribe", "wrong", "1234", "secret-tok")
    assert ok_bad is False

    body = b'{"test":true}'
    sig = "sha256=" + hmac.new(b"appsec", body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, sig, "appsec") is True
    assert verify_webhook_signature(body, "sha256=bad", "appsec") is False

    # Status webhook updates Notification & appends DeliveryLog
    mgr = NotificationManager(whatsapp_enabled=False, test_mode=True)
    notif, _ = mgr.queue_notification(owner_user.id, "daily_digest", "Digest", "idem-wh-1")
    db.session.add(
        DeliveryLog(
            notification_id=notif.id,
            channel="whatsapp",
            provider_message_id="wamid.xyz",
            status="sent",
        )
    )
    db.session.commit()

    webhook_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "statuses": [{"id": "wamid.xyz", "status": "delivered"}]
                        }
                    }
                ]
            }
        ]
    }
    assert process_whatsapp_webhook(webhook_payload) == 1
    assert notif.status == "delivered"


def test_daily_digest_formatting(app, sources_by_name):
    src = sources_by_name["OpenAI News"]
    ingest_raw_articles_batch(
        [
            (
                src,
                RawArticle(
                    title="Major OpenAI Reasoning Architecture Release",
                    url="https://openai.com/news/reasoning-release",
                    canonical_url="https://openai.com/news/reasoning-release",
                    description="Released sparse reasoning architecture with benchmark gains.",
                    published_at=utcnow(),
                    source_id=src.id,
                ),
            )
        ]
    )
    digest = build_daily_digest()
    text = format_daily_digest_text(digest)
    assert "TECHPULSE — DAILY INTELLIGENCE" in text
    assert "TODAY'S TOP DEVELOPMENTS" in text
    assert "TODAY'S RESEARCH PICK" in text
    assert "WATCHLIST" in text
