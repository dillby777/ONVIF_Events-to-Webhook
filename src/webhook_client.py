from __future__ import annotations

import logging
import time
from typing import Any, Dict

import requests

try:
    from .event_normalizer import format_event_text
except ImportError:
    from event_normalizer import format_event_text


class MattermostWebhookClient:
    def __init__(
        self,
        webhook_url: str,
        timeout_seconds: float,
        retry_count: int,
        dry_run: bool,
        logger: logging.Logger,
    ) -> None:
        self.webhook_url = webhook_url
        self.timeout_seconds = timeout_seconds
        self.retry_count = retry_count
        self.dry_run = dry_run
        self.logger = logger

    def send_event(self, event: Dict[str, Any]) -> bool:
        payload = {"text": format_event_text(event)}

        if self.dry_run:
            self.logger.info("DRY_RUN enabled. Webhook payload: %s", payload)
            return True

        for attempt in range(1, self.retry_count + 1):
            try:
                response = requests.post(
                    self.webhook_url,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
                if 200 <= response.status_code < 300:
                    return True

                self.logger.error(
                    "Webhook attempt %s/%s failed: status=%s body=%s",
                    attempt,
                    self.retry_count,
                    response.status_code,
                    response.text.strip(),
                )
            except requests.RequestException as exc:
                self.logger.error(
                    "Webhook attempt %s/%s exception: %s",
                    attempt,
                    self.retry_count,
                    exc,
                )

            if attempt < self.retry_count:
                # Small linear backoff to avoid hammering webhook endpoint.
                time.sleep(float(attempt))

        return False
