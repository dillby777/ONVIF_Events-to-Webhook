import os
from dataclasses import dataclass
from typing import Optional


class ConfigError(ValueError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class AppConfig:
    nvr_host: str
    nvr_port: int
    nvr_username: str
    nvr_password: str
    nvr_use_tls: bool
    mattermost_webhook_url: str
    event_pull_timeout: int
    event_message_limit: int
    event_retry_base_seconds: float
    event_retry_max_seconds: float
    webhook_timeout_seconds: float
    webhook_retry_count: int
    dedupe_window_seconds: int
    log_level: str
    timezone: str
    dry_run: bool
    topic_filter: Optional[str]

    @staticmethod
    def from_env() -> "AppConfig":
        required = [
            "NVR_HOST",
            "NVR_USERNAME",
            "NVR_PASSWORD",
            "MATTERMOST_WEBHOOK_URL",
        ]

        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise ConfigError(
                "Missing required environment variables: " + ", ".join(sorted(missing))
            )

        return AppConfig(
            nvr_host=os.environ["NVR_HOST"].strip(),
            nvr_port=_get_int("NVR_PORT", 80),
            nvr_username=os.environ["NVR_USERNAME"].strip(),
            nvr_password=os.environ["NVR_PASSWORD"],
            nvr_use_tls=_get_bool("NVR_USE_TLS", False),
            mattermost_webhook_url=os.environ["MATTERMOST_WEBHOOK_URL"].strip(),
            event_pull_timeout=_get_int("EVENT_POLL_TIMEOUT", 30),
            event_message_limit=_get_int("EVENT_MESSAGE_LIMIT", 10),
            event_retry_base_seconds=_get_float("EVENT_RETRY_BASE_SECONDS", 1.0),
            event_retry_max_seconds=_get_float("EVENT_RETRY_MAX_SECONDS", 30.0),
            webhook_timeout_seconds=_get_float("WEBHOOK_TIMEOUT_SECONDS", 5.0),
            webhook_retry_count=_get_int("WEBHOOK_RETRY_COUNT", 3),
            dedupe_window_seconds=_get_int("DEDUPE_WINDOW_SECONDS", 10),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            timezone=os.getenv("TIMEZONE", "UTC"),
            dry_run=_get_bool("DRY_RUN", False),
            topic_filter=os.getenv("TOPIC_FILTER") or None,
        )

    def safe_summary(self) -> str:
        return (
            "AppConfig("
            f"nvr_host={self.nvr_host}, "
            f"nvr_port={self.nvr_port}, "
            f"nvr_username={self.nvr_username}, "
            f"nvr_use_tls={self.nvr_use_tls}, "
            f"mattermost_webhook_url_set={bool(self.mattermost_webhook_url)}, "
            f"event_pull_timeout={self.event_pull_timeout}, "
            f"event_message_limit={self.event_message_limit}, "
            f"event_retry_base_seconds={self.event_retry_base_seconds}, "
            f"event_retry_max_seconds={self.event_retry_max_seconds}, "
            f"webhook_timeout_seconds={self.webhook_timeout_seconds}, "
            f"webhook_retry_count={self.webhook_retry_count}, "
            f"dedupe_window_seconds={self.dedupe_window_seconds}, "
            f"log_level={self.log_level}, "
            f"timezone={self.timezone}, "
            f"dry_run={self.dry_run}, "
            f"topic_filter={self.topic_filter}"
            ")"
        )


def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise ConfigError(f"Invalid boolean value for {name}: {value}")


def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ConfigError(f"Invalid integer value for {name}: {value}") from exc


def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ConfigError(f"Invalid float value for {name}: {value}") from exc
