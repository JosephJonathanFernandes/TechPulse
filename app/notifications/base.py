"""Provider-independent notification interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class DeliveryResult:
    success: bool
    status: str  # sent / failed / test_logged / skipped
    provider_message_id: str | None = None
    http_status: int | None = None
    error: str | None = None


class NotificationProvider(ABC):
    """Abstract delivery provider implemented by WhatsAppCloudProvider and test doubles."""

    channel_name: str = "generic"

    @abstractmethod
    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        raise NotImplementedError

    @abstractmethod
    def send_template(
        self, recipient: str, template: str, variables: list[str]
    ) -> DeliveryResult:
        raise NotImplementedError
