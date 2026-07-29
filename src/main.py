from __future__ import annotations

import logging
import os
import signal
import sys
from threading import Event

try:
    from .config import AppConfig, ConfigError
    from .event_normalizer import EventDeduplicator, normalize_event, should_forward_topic
    from .onvif_client import OnvifEventClient
    from .webhook_client import MattermostWebhookClient
except ImportError:
    # Support direct script execution: python3 src/main.py
    from config import AppConfig, ConfigError
    from event_normalizer import EventDeduplicator, normalize_event, should_forward_topic
    from onvif_client import OnvifEventClient
    from webhook_client import MattermostWebhookClient


def main() -> int:
    stop_event = Event()
    _install_signal_handlers(stop_event)

    try:
        config = AppConfig.from_env()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger("onvif-relay")
    logger.info("Starting service with config: %s", config.safe_summary())

    onvif_client = OnvifEventClient(
        host=config.nvr_host,
        port=config.nvr_port,
        username=config.nvr_username,
        password=config.nvr_password,
        pull_timeout_seconds=config.event_pull_timeout,
        message_limit=config.event_message_limit,
        retry_base_seconds=config.event_retry_base_seconds,
        retry_max_seconds=config.event_retry_max_seconds,
        logger=logger,
    )

    webhook_client = MattermostWebhookClient(
        webhook_url=config.mattermost_webhook_url,
        timeout_seconds=config.webhook_timeout_seconds,
        retry_count=config.webhook_retry_count,
        dry_run=config.dry_run,
        logger=logger,
    )

    deduplicator = EventDeduplicator(window_seconds=config.dedupe_window_seconds)

    for raw_event in onvif_client.iter_events():
        if stop_event.is_set():
            logger.info("Stop signal received. Exiting event loop")
            break

        normalized = normalize_event(raw_event, nvr_host=config.nvr_host)

        if not should_forward_topic(normalized, config.topic_filter):
            logger.debug("Skipping event due to TOPIC_FILTER: %s", normalized.get("topic"))
            continue

        if deduplicator.is_duplicate(normalized):
            logger.debug("Skipping duplicate event: %s", normalized.get("topic"))
            continue

        ok = webhook_client.send_event(normalized)
        if not ok:
            logger.error("Failed to deliver event to Mattermost webhook")

    logger.info("Service stopped")
    return 0


def _install_signal_handlers(stop_event: Event) -> None:
    interrupt_seen = {"value": False}

    def _handle_stop_signal(signum, _frame):
        if interrupt_seen["value"]:
            logging.getLogger("onvif-relay").info("Force quitting on signal %s", signum)
            os._exit(130)

        interrupt_seen["value"] = True
        logging.getLogger("onvif-relay").info("Signal %s received", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_stop_signal)
    signal.signal(signal.SIGTERM, _handle_stop_signal)


if __name__ == "__main__":
    raise SystemExit(main())
