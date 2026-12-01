from datetime import datetime, timezone
import asyncio
import sqlite3

import pytest

from astroguard_api.streaming.broker import BrokerClosedError
from astroguard_api.streaming.contracts import EventEnvelope
from astroguard_api.streaming.durable_broker import (
    BrokerCapacityError, DurableBrokerError, DurableSQLiteBroker,
)
from astroguard_api.streaming.topics import Topic


def event(value=22.5):
    return EventEnvelope(
        event_type="telemetry.observed", schema_version=1,
        occurred_at=datetime.now(timezone.utc), source="phase5_11_test",
        channel="a-1", partition_key="sensor-a1",
        payload={"temperature": value},
    )


def test_publish_commits_before_return(tmp_path):
    async def run():
        path = tmp_path / "journal.db"
        broker = DurableSQLiteBroker(path)
        item = event()
        await broker.publish(Topic.TELEMETRY_RAW.value, item)
        with sqlite3.connect(path) as db:
            row = db.execute(
                "SELECT event_id,status FROM astroguard_stream_messages"
            ).fetchone()
        assert row == (str(item.event_id), "pending")
        await broker.close()
    asyncio.run(run())


def test_consume_ack_and_join(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "ack.db")
        item = event()
        await broker.publish(Topic.TELEMETRY_RAW.value, item)
        received = await asyncio.wait_for(
            broker.consume(Topic.TELEMETRY_RAW.value), 2
        )
        assert received.event_id == item.event_id
        assert broker.queue_size(Topic.TELEMETRY_RAW.value) == 0
        assert broker.inflight_size(Topic.TELEMETRY_RAW.value) == 1
        assert await broker.acknowledge(Topic.TELEMETRY_RAW.value)
        await broker.join(Topic.TELEMETRY_RAW.value)
        await broker.close()
    asyncio.run(run())


def test_unacked_event_recovers_after_reopen(tmp_path):
    async def run():
        path = tmp_path / "recover.db"
        first = DurableSQLiteBroker(path)
        item = event()
        await first.publish(Topic.TELEMETRY_RAW.value, item)
        assert (await first.consume(Topic.TELEMETRY_RAW.value)).event_id == item.event_id
        await first.close()

        second = DurableSQLiteBroker(path)
        assert second.queue_size(Topic.TELEMETRY_RAW.value) == 1
        replay = await asyncio.wait_for(
            second.consume(Topic.TELEMETRY_RAW.value), 2
        )
        assert replay.event_id == item.event_id
        await second.acknowledge(Topic.TELEMETRY_RAW.value)
        await second.join(Topic.TELEMETRY_RAW.value)
        await second.close()
    asyncio.run(run())


def test_fifo_order(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "fifo.db")
        items = [event(float(i)) for i in range(4)]
        for item in items:
            await broker.publish(Topic.TELEMETRY_RAW.value, item)
        received = []
        for _ in items:
            got = await asyncio.wait_for(
                broker.consume(Topic.TELEMETRY_RAW.value), 2
            )
            received.append(got.event_id)
            await broker.acknowledge(Topic.TELEMETRY_RAW.value)
        assert received == [item.event_id for item in items]
        await broker.close()
    asyncio.run(run())


def test_duplicate_event_publish_is_idempotent(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "dedupe.db")
        item = event()
        await broker.publish(Topic.TELEMETRY_RAW.value, item)
        await broker.publish(Topic.TELEMETRY_RAW.value, item)
        assert broker.queue_size(Topic.TELEMETRY_RAW.value) == 1
        await broker.close()
    asyncio.run(run())


def test_capacity_limit_raises(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(
            tmp_path / "capacity.db", capacity=1,
            poll_interval_seconds=0.01, publish_timeout_seconds=0.05,
        )
        await broker.publish(Topic.TELEMETRY_RAW.value, event())
        with pytest.raises(BrokerCapacityError):
            await broker.publish(Topic.TELEMETRY_RAW.value, event())
        await broker.close()
    asyncio.run(run())


def test_ack_without_inflight_is_rejected(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "ack-empty.db")
        with pytest.raises(DurableBrokerError):
            await broker.acknowledge(Topic.TELEMETRY_RAW.value)
        await broker.close()
    asyncio.run(run())


def test_topic_contract_is_enforced(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "topic.db")
        wrong = event().model_copy(update={"event_type": "anomaly.detected"})
        with pytest.raises(ValueError):
            await broker.publish(Topic.TELEMETRY_RAW.value, wrong)
        await broker.close()
    asyncio.run(run())


def test_unknown_topic_is_rejected(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "unknown.db")
        with pytest.raises(ValueError):
            await broker.publish("unknown.topic", event())
        await broker.close()
    asyncio.run(run())


def test_closed_broker_rejects_calls(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "closed.db")
        await broker.close()
        with pytest.raises(BrokerClosedError):
            await broker.publish(Topic.TELEMETRY_RAW.value, event())
        with pytest.raises(BrokerClosedError):
            await broker.consume(Topic.TELEMETRY_RAW.value)
    asyncio.run(run())


def test_invalid_capacity_rejected(tmp_path):
    with pytest.raises(ValueError):
        DurableSQLiteBroker(tmp_path / "invalid.db", capacity=0)


def test_capacity_and_depth_api(tmp_path):
    async def run():
        broker = DurableSQLiteBroker(tmp_path / "depth.db", capacity=3)
        await broker.publish(Topic.TELEMETRY_RAW.value, event())
        assert broker.queue_capacity(Topic.TELEMETRY_RAW.value) == 3
        assert broker.queue_size(Topic.TELEMETRY_RAW.value) == 1
        await broker.close()
    asyncio.run(run())