from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from astroguard_api.streaming.broker import InMemoryBroker
from astroguard_api.streaming.config import StreamingConfig
from astroguard_api.streaming.durable_broker import DurableSQLiteBroker
from astroguard_api.streaming.runtime import (
    build_streaming_broker,
    shutdown_streaming_runtime,
    startup_streaming_runtime,
)


def application():
    return SimpleNamespace(state=SimpleNamespace())


def test_disabled_streaming_does_not_construct_broker():
    config = StreamingConfig(enabled=False)
    assert build_streaming_broker(config) is None


def test_memory_transport_remains_default():
    config = StreamingConfig(enabled=True)
    broker = build_streaming_broker(config)
    assert isinstance(broker, InMemoryBroker)


def test_sqlite_transport_builds_durable_broker(tmp_path):
    path = tmp_path / "runtime" / "astroguard.sqlite3"
    config = StreamingConfig(
        enabled=True,
        transport="sqlite",
        sqlite_database_path=str(path),
    )
    broker = build_streaming_broker(config)
    assert isinstance(broker, DurableSQLiteBroker)
    assert path.exists()


def test_startup_attaches_disabled_state():
    app = application()
    config = StreamingConfig(enabled=False)
    broker = asyncio.run(startup_streaming_runtime(app, config))
    assert broker is None
    assert app.state.streaming_config is config
    assert app.state.streaming_broker is None


def test_startup_attaches_memory_broker():
    app = application()
    config = StreamingConfig(enabled=True, transport="memory")
    broker = asyncio.run(startup_streaming_runtime(app, config))
    assert isinstance(broker, InMemoryBroker)
    assert app.state.streaming_broker is broker
    asyncio.run(shutdown_streaming_runtime(app))
    assert app.state.streaming_broker is None


def test_startup_and_shutdown_sqlite_broker(tmp_path):
    app = application()
    config = StreamingConfig(
        enabled=True,
        transport="sqlite",
        sqlite_database_path=str(tmp_path / "events.sqlite3"),
    )
    broker = asyncio.run(startup_streaming_runtime(app, config))
    assert isinstance(broker, DurableSQLiteBroker)
    assert app.state.streaming_broker is broker
    asyncio.run(shutdown_streaming_runtime(app))
    assert app.state.streaming_broker is None


def test_kafka_configuration_fails_explicitly_until_adapter_exists():
    config = StreamingConfig(enabled=True, transport="kafka")
    with pytest.raises(RuntimeError, match="no Kafka broker adapter"):
        build_streaming_broker(config)


def test_invalid_runtime_config_type_is_rejected():
    with pytest.raises(TypeError):
        build_streaming_broker(object())


def test_sqlite_path_must_not_be_blank():
    with pytest.raises(ValueError, match="non-empty path"):
        StreamingConfig(sqlite_database_path="   ")


def test_environment_selects_sqlite_path(monkeypatch, tmp_path):
    path = tmp_path / "configured.sqlite3"
    monkeypatch.setenv("ASTROGUARD_STREAMING_ENABLED", "true")
    monkeypatch.setenv("ASTROGUARD_STREAMING_TRANSPORT", "sqlite")
    monkeypatch.setenv("ASTROGUARD_STREAMING_SQLITE_PATH", str(path))
    config = StreamingConfig.from_environment()
    assert config.enabled is True
    assert config.transport == "sqlite"
    assert config.sqlite_database_path == str(path)