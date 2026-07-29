from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional
from .config import AppConfig
from zoneinfo import ZoneInfo


try:
    from lxml import etree
except Exception:  # pragma: no cover - optional dependency path
    etree = None

config = AppConfig.from_env()
local_tz = ZoneInfo(config.timezone)

def to_local_iso(utc_time_str: str) -> str:
    """Convert an ISO8601 UTC string (with or without Z) to local time ISO string."""
      # convert string -> tzinfo object
    dt = datetime.fromisoformat(utc_time_str.replace("Z", "+00:00"))
    return dt.astimezone(local_tz).isoformat()

def normalize_event(raw_event: Dict[str, Any], nvr_host: str) -> Dict[str, Any]:
    #logger.info("RAW EVENT: %s", raw_event, exc_info=True)
    
    topic = _extract_topic(raw_event)
    operation = (
        _deep_get(raw_event, "Message.PropertyOperation")
        or _deep_find_key(raw_event, "PropertyOperation")
        or "UnknownOperation"
    )
    source = (
        _extract_simple_item(raw_event, "VideoSourceConfigurationToken")
        or _extract_simple_item(raw_event, "Source")
        or _extract_simple_item(raw_event, "Token")
        or "UnknownSource"
    )
    source_data = _extract_all_simple_items(raw_event)
    utc_time = (
        _deep_get(raw_event, "Message.UtcTime")
        or _deep_find_key(raw_event, "UtcTime")
        or datetime.now(timezone.utc).isoformat()
    )
    
    local_time = to_local_iso(utc_time)
    
    return {
        "local_time": local_time,
        "timestamp": str(utc_time),
        "local_time": str(local_time),
        "topic": str(topic),
        "operation": str(operation),
        "source": str(source),
        "source_data": source_data,
        "nvr_host": nvr_host,
        "raw": raw_event,
    }


def _extract_topic(raw_event: Dict[str, Any]) -> str:
    topic_obj = _deep_get(raw_event, "Topic") or _deep_find_key(raw_event, "Topic")
    if topic_obj is None:
        return "UnknownTopic"

    if isinstance(topic_obj, dict):
        value_1 = topic_obj.get("_value_1")
        if value_1:
            return str(value_1)

        value = topic_obj.get("Value")
        if value:
            return str(value)

        text = topic_obj.get("_value")
        if text:
            return str(text)

        dialect = topic_obj.get("Dialect")
        if dialect:
            dialect_text = str(dialect).rstrip("/")
            return dialect_text.rsplit("/", 1)[-1] if "/" in dialect_text else dialect_text

        return "UnknownTopic"

    return str(topic_obj)


def should_forward_topic(event: Dict[str, Any], topic_filter: Optional[str]) -> bool:
    if not topic_filter:
        return True
    topic = str(event.get("topic", ""))
    filters = [x.strip() for x in topic_filter.split(",") if x.strip()]
    if not filters:
        return True
    return any(fragment in topic for fragment in filters)


def format_event_text(event: Dict[str, Any]) -> str:
    #timestamp = event.get("timestamp", "unknown-time")
    timestamp = event["local_time"] if "local_time" in event else event.get("timestamp", "unknown-time")
    source = event.get("source", "unknown-source")
    source_data = event.get("source_data") or {}
    source_text = (
        json.dumps(source_data, separators=(",", ":"), sort_keys=True)
        if source_data
        else str(source)
    )
    return f"[ONVIF] {timestamp} | source={source_text}"


class EventDeduplicator:
    def __init__(self, window_seconds: int) -> None:
        self.window_seconds = window_seconds
        self._seen: Dict[str, float] = {}

    def is_duplicate(self, event: Dict[str, Any]) -> bool:
        now = time.time()
        self._evict_old(now)

        key = self._event_key(event)
        last_seen = self._seen.get(key)
        if last_seen is not None and now - last_seen <= self.window_seconds:
            return True

        self._seen[key] = now
        return False

    def _evict_old(self, now: float) -> None:
        cutoff = now - self.window_seconds
        for key in list(self._seen.keys()):
            if self._seen[key] < cutoff:
                del self._seen[key]

    @staticmethod
    def _event_key(event: Dict[str, Any]) -> str:
        stable = "|".join(
            [
                str(event.get("topic", "")),
                str(event.get("source", "")),
                str(event.get("operation", "")),
                str(event.get("nvr_host", "")),
            ]
        )
        return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def _extract_simple_item(payload: Any, item_name: str) -> Optional[str]:
    values = list(_iter_simple_items(payload))
    for item in values:
        if str(item.get("Name")) == item_name:
            return str(item.get("Value"))
    return None


def _extract_all_simple_items(payload: Any) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for item in _iter_simple_items(payload):
        name = item.get("Name")
        if name is None:
            continue
        result[str(name)] = item.get("Value")
    return result


def _iter_simple_items(node: Any) -> Iterable[Dict[str, Any]]:
    if _is_xml_element(node):
        yield from _iter_simple_items(_xml_element_to_dict(node))
        return

    if isinstance(node, dict):
        maybe_simple = node.get("SimpleItem")
        if isinstance(maybe_simple, list):
            for entry in maybe_simple:
                if isinstance(entry, dict):
                    yield entry
        elif isinstance(maybe_simple, dict):
            yield maybe_simple

        maybe_message = node.get("Message")
        if maybe_message is not None:
            yield from _iter_simple_items(maybe_message)

        maybe_data = node.get("Data")
        if maybe_data is not None:
            yield from _iter_simple_items(maybe_data)

        for value in node.values():
            yield from _iter_simple_items(value)

    elif isinstance(node, list):
        for item in node:
            yield from _iter_simple_items(item)


def _deep_find_key(node: Any, key: str) -> Optional[Any]:
    if _is_xml_element(node):
        node = _xml_element_to_dict(node)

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


def _deep_get(data: Any, dotted_path: str) -> Optional[Any]:
    if _is_xml_element(data):
        data = _xml_element_to_dict(data)

    current = data
    for part in dotted_path.split("."):
        if _is_xml_element(current):
            current = _xml_element_to_dict(current)
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _is_xml_element(node: Any) -> bool:
    if etree is not None and isinstance(node, etree._Element):
        return True
    return hasattr(node, "tag") and hasattr(node, "iterchildren")


def _xml_element_to_dict(node: Any) -> Dict[str, Any]:
    if not _is_xml_element(node):
        return {}

    result: Dict[str, Any] = {}
    for attr_name, attr_value in getattr(node, "attrib", {}).items():
        result[_strip_namespace(attr_name)] = attr_value

    text = _element_text(node)
    if text:
        result["_value_1"] = text

    for child in list(node):
        child_key = _strip_namespace(getattr(child, "tag", ""))
        child_value = _xml_element_to_value(child)
        if child_key in result:
            existing = result[child_key]
            if isinstance(existing, list):
                existing.append(child_value)
            else:
                result[child_key] = [existing, child_value]
        else:
            result[child_key] = child_value

    return result


def _xml_element_to_value(node: Any) -> Any:
    if not _is_xml_element(node):
        return node

    children = list(node)
    result: Dict[str, Any] = {}
    has_attributes = bool(getattr(node, "attrib", {}))

    for attr_name, attr_value in getattr(node, "attrib", {}).items():
        result[_strip_namespace(attr_name)] = attr_value

    text = _element_text(node)
    if text:
        result["_value_1"] = text

    if not children:
        if has_attributes:
            return result
        return text if text is not None else {}

    for child in children:
        child_key = _strip_namespace(getattr(child, "tag", ""))
        child_value = _xml_element_to_value(child)
        if child_key in result:
            existing = result[child_key]
            if isinstance(existing, list):
                existing.append(child_value)
            else:
                result[child_key] = [existing, child_value]
        else:
            result[child_key] = child_value

    return result


def _element_text(node: Any) -> Optional[str]:
    text = getattr(node, "text", None)
    if text is None:
        return None
    stripped = text.strip()
    return stripped or None


def _strip_namespace(tag: Any) -> str:
    tag_text = str(tag)
    if "}" in tag_text:
        return tag_text.rsplit("}", 1)[-1]
    return tag_text
