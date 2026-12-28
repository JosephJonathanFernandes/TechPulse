"""Official Meta WhatsApp Business Platform Cloud API provider."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

import requests

from app.notifications.base import DeliveryResult, NotificationProvider

logger = logging.getLogger("techpulse.notifications.whatsapp")


def verify_webhook_challenge(
    mode: str | None,
    token: str | None,
    challenge: str | None,
    expected_token: str,
) -> tuple[bool, str]:
    """Validate Meta webhook GET subscription verification handshake."""
    if not expected_token:
        return False, "Webhook verify token not configured"
    if mode == "subscribe" and hmac.compare_digest(token or "", expected_token):
        return True, challenge or ""
    return False, "Verification token mismatch"


def verify_webhook_signature(
    raw_body: bytes, signature_header: str | None, app_secret: str
) -> bool:
    """Validate X-Hub-Signature-256 HMAC-SHA256 header from Meta Cloud API."""
    if not app_secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(
        app_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    provided = signature_header.split("=", 1)[1].strip()
    return hmac.compare_digest(expected, provided)


class WhatsAppCloudProvider(NotificationProvider):
    """Outbound messaging via the official Meta WhatsApp Cloud API with retries & rate limiting."""

    channel_name = "whatsapp"

    def __init__(
        self,
        access_token: str,
        phone_number_id: str,
        api_version: str = "v21.0",
        max_retries: int = 3,
        base_backoff_seconds: float = 0.5,
        min_interval_seconds: float = 0.2,
        timeout: int = 15,
        session: requests.Session | None = None,
    ) -> None:
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.api_version = api_version
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.min_interval_seconds = min_interval_seconds
        self.timeout = timeout
        self.session = session or requests.Session()
        self._last_sent_at = 0.0

    @property
    def messages_url(self) -> str:
        return (
            f"https://graph.facebook.com/{self.api_version}/"
            f"{self.phone_number_id}/messages"
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def _rate_limit(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_sent_at
        if elapsed < self.min_interval_seconds:
            time.sleep(self.min_interval_seconds - elapsed)
        self._last_sent_at = time.monotonic()

    def _post_with_retry(self, payload: dict) -> DeliveryResult:
        if not self.access_token or not self.phone_number_id:
            return DeliveryResult(
                success=False,
                status="failed",
                error="Missing WHATSAPP_ACCESS_TOKEN or WHATSAPP_PHONE_NUMBER_ID",
            )

        last_error = ""
        last_status = None
        for attempt in range(1, self.max_retries + 1):
            self._rate_limit()
            try:
                resp = self.session.post(
                    self.messages_url,
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
                last_status = resp.status_code
                if 200 <= resp.status_code < 300:
                    data = resp.json() if resp.content else {}
                    messages = data.get("messages") or []
                    msg_id = messages[0].get("id") if messages else None
                    return DeliveryResult(
                        success=True,
                        status="sent",
                        provider_message_id=msg_id,
                        http_status=resp.status_code,
                    )

                last_error = f"HTTP {resp.status_code}: {resp.text[:300]}"
                if resp.status_code not in {429, 500, 502, 503, 504}:
                    return DeliveryResult(
                        success=False,
                        status="failed",
                        http_status=resp.status_code,
                        error=last_error,
                    )
            except requests.RequestException as exc:
                last_error = str(exc)

            if attempt < self.max_retries:
                backoff = self.base_backoff_seconds * (2 ** (attempt - 1))
                time.sleep(backoff)

        return DeliveryResult(
            success=False,
            status="failed",
            http_status=last_status,
            error=last_error[:500],
        )

    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient.lstrip("+").strip(),
            "type": "text",
            "text": {"preview_url": True, "body": message[:4096]},
        }
        return self._post_with_retry(payload)

    def send_template(
        self, recipient: str, template: str, variables: list[str]
    ) -> DeliveryResult:
        components = []
        if variables:
            components.append(
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(v)} for v in variables],
                }
            )
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient.lstrip("+").strip(),
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": "en_US"},
                "components": components,
            },
        }
        return self._post_with_retry(payload)
