from __future__ import annotations

import logging
import time
from typing import Any, Dict, List

from onvif import ONVIFCamera

try:
    from zeep.helpers import serialize_object
except Exception:  # pragma: no cover - defensive import
    serialize_object = None


class OnvifEventClient:
    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        pull_timeout_seconds: int,
        message_limit: int,
        retry_base_seconds: float,
        retry_max_seconds: float,
        logger: logging.Logger,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.pull_timeout_seconds = pull_timeout_seconds
        self.message_limit = message_limit
        self.retry_base_seconds = retry_base_seconds
        self.retry_max_seconds = retry_max_seconds
        self.logger = logger

        self._camera: Any = None
        self._events_service: Any = None
        self._pullpoint_service: Any = None

    def iter_events(self):
        backoff = self.retry_base_seconds

        while True:
            try:
                if self._pullpoint_service is None:
                    self._connect()
                events = self._pull_messages()
                backoff = self.retry_base_seconds
                for event in events:
                    yield event
            except Exception as exc:
                self.logger.exception("ONVIF event loop error: %s", exc)
                self._reset_connection()
                self.logger.info("Reconnecting to ONVIF in %.1f seconds", backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, self.retry_max_seconds)

    def _connect(self) -> None:
        self.logger.info("Connecting to ONVIF endpoint %s:%s", self.host, self.port)
        self._camera = ONVIFCamera(self.host, self.port, self.username, self.password)
        self._events_service = self._camera.create_events_service()

        self._verify_events_capability()
        self._create_pullpoint_service()

    def _verify_events_capability(self) -> None:
        try:
            capabilities = self._camera.devicemgmt.GetCapabilities({"Category": "Events"})
            _ = _serialize(capabilities)
            self.logger.info("ONVIF events capability detected")
        except Exception:
            # Some devices still work for events even when this call is limited.
            self.logger.warning("Could not verify events capability explicitly; continuing")

    def _create_pullpoint_service(self) -> None:
        subscription = self._events_service.CreatePullPointSubscription(
            {"InitialTerminationTime": "PT10M"}
        )
        serialized = _serialize(subscription)

        address = (
            _deep_get(serialized, "SubscriptionReference.Address")
            or _deep_get(serialized, "SubscriptionReference.Address._value_1")
            or _deep_get(serialized, "SubscriptionReference.Address.Value")
        )

        if address:
            self._pullpoint_service = self._camera.create_pullpoint_service(address)
        else:
            # Fallback for cameras that do not expose endpoint as expected.
            self._pullpoint_service = self._events_service

        self.logger.info("ONVIF PullPoint subscription established")

    def _pull_messages(self) -> List[Dict[str, Any]]:
        request = {
            "Timeout": f"PT{self.pull_timeout_seconds}S",
            "MessageLimit": self.message_limit,
        }

        response = self._pullpoint_service.PullMessages(request)
        payload = _serialize(response)
        #self.logger.info("RAW EVENT: %s", response)
        messages = _extract_notification_messages(payload)

        if messages:
            self.logger.debug("Received %s ONVIF event(s)", len(messages))
        return messages

    def _reset_connection(self) -> None:
        self._camera = None
        self._events_service = None
        self._pullpoint_service = None


def _extract_notification_messages(payload: Any) -> List[Dict[str, Any]]:
    if payload is None:
        return []

    messages = _deep_get(payload, "NotificationMessage")
    if messages is None:
        messages = _deep_find_key(payload, "NotificationMessage")

    if messages is None:
        return []

    if isinstance(messages, list):
        return [msg if isinstance(msg, dict) else {"raw": msg} for msg in messages]

    if isinstance(messages, dict):
        return [messages]

    return [{"raw": messages}]


def _serialize(obj: Any) -> Any:
    if serialize_object is not None:
        try:
            return serialize_object(obj)
        except Exception:
            pass

    if isinstance(obj, (dict, list, str, int, float, bool)) or obj is None:
        return obj

    # Best effort fallback for zeep objects.
    if hasattr(obj, "__dict__"):
        return {k: _serialize(v) for k, v in vars(obj).items()}

    return str(obj)


def _deep_find_key(node: Any, key: str):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for value in node.values():
            found = _deep_find_key(value, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _deep_find_key(item, key)
            if found is not None:
                return found
    return None


def _deep_get(data: Any, dotted_path: str):
    current = data
    for part in dotted_path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current
