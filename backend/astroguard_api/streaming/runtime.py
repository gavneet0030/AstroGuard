"""Application lifecycle integration for AstroGuard streaming brokers.

The SQLite transport is intended for one active application process per
database file. It is a local durable adapter, not a distributed broker.
"""
from __future__ import annotations

import inspect
import logging
from pathlib import Path
from typing import Any

from astroguard_api.streaming.broker import InMemoryBroker
from astroguard_api.streaming.config import StreamingConfig
from astroguard_api.streaming.durable_broker import DurableSQLiteBroker

logger = logging.getLogger("astroguard.streaming.runtime")


def build_streaming_broker(config: StreamingConfig) -> Any | None:
    """Construct the configured broker, or return None when streaming is disabled."""
    if not isinstance(config, StreamingConfig):
        raise TypeError("config must be a StreamingConfig instance")

    if not config.enabled:
        return None

    if config.transport == "memory":
        return InMemoryBroker(capacity=config.queue_capacity)

    if config.transport == "sqlite":
        database_path = Path(config.sqlite_database_path).expanduser()
        return DurableSQLiteBroker(
            database_path,
            capacity=config.queue_capacity,
            publish_timeout_seconds=config.publish_timeout_seconds,
        )

    if config.transport == "kafka":
        raise RuntimeError(
            "Kafka transport is configured but no Kafka broker adapter is installed."
        )

    raise RuntimeError(f"Unsupported streaming transport: {config.transport!r}")


async def startup_streaming_runtime(
    application: Any,
    config: StreamingConfig | None = None,
) -> Any | None:
    """Build and attach the broker to application.state."""
    selected = config or StreamingConfig.from_environment()
    broker = build_streaming_broker(selected)

    application.state.streaming_config = selected
    application.state.streaming_broker = broker

    logger.info(
        "AstroGuard streaming runtime initialized: enabled=%s transport=%s",
        selected.enabled,
        selected.transport if selected.enabled else "disabled",
    )
    return broker


async def shutdown_streaming_runtime(application: Any) -> None:
    """Close the configured broker and clear its application-state reference."""
    broker = getattr(application.state, "streaming_broker", None)
    try:
        if broker is not None:
            close = getattr(broker, "close", None)
            if callable(close):
                result = close()
                if inspect.isawaitable(result):
                    await result
    finally:
        application.state.streaming_broker = None
        logger.info("AstroGuard streaming runtime shutdown completed.")