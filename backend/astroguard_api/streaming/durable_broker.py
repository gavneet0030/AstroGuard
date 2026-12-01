"""Single-process SQLite durable broker for AstroGuard local development.

Commits publishes before returning; consume marks an event inflight; ACK deletes
it. On construction, inflight rows are restored to pending for crash recovery.
Use one active application process per database file. This is not a distributed
broker, does not replicate data, and does not provide cross-process coordination.
"""
from __future__ import annotations

import asyncio
import sqlite3
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque
from uuid import uuid4

from astroguard_api.streaming.broker import BrokerClosedError
from astroguard_api.streaming.contracts import EventEnvelope
from astroguard_api.streaming.producer import serialize_event
from astroguard_api.streaming.topics import resolve_topic


class DurableBrokerError(RuntimeError):
    pass


class BrokerCapacityError(DurableBrokerError):
    pass


class DurableSQLiteBroker:
    def __init__(
        self,
        database_path: str | Path,
        *,
        capacity: int = 10000,
        poll_interval_seconds: float = 0.05,
        publish_timeout_seconds: float = 3.0,
    ) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or not 1 <= capacity <= 1000000:
            raise ValueError("capacity must be an integer between 1 and 1000000")
        if isinstance(poll_interval_seconds, bool) or not isinstance(poll_interval_seconds, (int, float)) or poll_interval_seconds <= 0:
            raise ValueError("poll_interval_seconds must be positive")
        if isinstance(publish_timeout_seconds, bool) or not isinstance(publish_timeout_seconds, (int, float)) or publish_timeout_seconds <= 0:
            raise ValueError("publish_timeout_seconds must be positive")

        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.capacity = capacity
        self.poll_interval_seconds = float(poll_interval_seconds)
        self.publish_timeout_seconds = float(publish_timeout_seconds)
        self._closed = False
        self._consumer_id = uuid4().hex
        self._inflight: dict[str, Deque[str]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.database_path), timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS astroguard_stream_messages (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('pending','inflight')),
                    consumer_id TEXT,
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(topic,event_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS ix_astroguard_stream_pending
                ON astroguard_stream_messages(topic,status,sequence)
            """)
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                UPDATE astroguard_stream_messages
                SET status='pending', consumer_id=NULL WHERE status='inflight'
            """)
            db.commit()

    def _ensure_open(self) -> None:
        if self._closed:
            raise BrokerClosedError("Durable broker is closed")

    @staticmethod
    def _topic(topic: str) -> str:
        return resolve_topic(topic).name

    async def publish(self, topic: str, event: EventEnvelope) -> EventEnvelope:
        self._ensure_open()
        if not isinstance(event, EventEnvelope):
            raise TypeError("event must be an EventEnvelope")
        topic = self._topic(topic)
        spec = resolve_topic(topic)
        if spec.expected_event_type is not None and event.event_type != spec.expected_event_type:
            raise ValueError(f"Topic {topic} expects {spec.expected_event_type}, received {event.event_type}")
        payload = serialize_event(event).decode("utf-8")
        deadline = time.monotonic() + self.publish_timeout_seconds
        while True:
            self._ensure_open()
            inserted = await asyncio.to_thread(self._insert, topic, str(event.event_id), payload)
            if inserted:
                return event
            if time.monotonic() >= deadline:
                raise BrokerCapacityError(f"Topic {topic} remained at capacity {self.capacity}")
            await asyncio.sleep(self.poll_interval_seconds)

    def _insert(self, topic: str, event_id: str, payload: str) -> bool:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM astroguard_stream_messages WHERE topic=? AND event_id=?",
                (topic, event_id),
            ).fetchone():
                db.commit()
                return True
            count = db.execute(
                "SELECT COUNT(*) FROM astroguard_stream_messages WHERE topic=?",
                (topic,),
            ).fetchone()[0]
            if count >= self.capacity:
                db.rollback()
                return False
            db.execute("""
                INSERT INTO astroguard_stream_messages(topic,event_id,payload_json,status)
                VALUES(?,?,?,'pending')
            """, (topic, event_id, payload))
            db.commit()
            return True

    async def consume(self, topic: str) -> EventEnvelope:
        self._ensure_open()
        topic = self._topic(topic)
        while True:
            self._ensure_open()
            async with self._lock:
                row = await asyncio.to_thread(self._claim, topic)
                if row is not None:
                    self._inflight[topic].append(row["event_id"])
                    return EventEnvelope.model_validate_json(row["payload_json"])
            await asyncio.sleep(self.poll_interval_seconds)

    def _claim(self, topic: str):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT sequence,event_id,payload_json FROM astroguard_stream_messages
                WHERE topic=? AND status='pending' ORDER BY sequence LIMIT 1
            """, (topic,)).fetchone()
            if row is None:
                db.commit()
                return None
            result = db.execute("""
                UPDATE astroguard_stream_messages
                SET status='inflight',consumer_id=?
                WHERE sequence=? AND status='pending'
            """, (self._consumer_id, row["sequence"]))
            if result.rowcount != 1:
                db.rollback()
                return None
            db.commit()
            return row

    async def acknowledge(self, topic: str) -> bool:
        self._ensure_open()
        topic = self._topic(topic)
        async with self._lock:
            if not self._inflight[topic]:
                raise DurableBrokerError(f"No inflight message to ACK for {topic}")
            event_id = self._inflight[topic][0]
            deleted = await asyncio.to_thread(self._delete, topic, event_id)
            if not deleted:
                raise DurableBrokerError("Inflight message could not be acknowledged")
            self._inflight[topic].popleft()
            return True

    def _delete(self, topic: str, event_id: str) -> bool:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""
                DELETE FROM astroguard_stream_messages
                WHERE topic=? AND event_id=? AND status='inflight' AND consumer_id=?
            """, (topic, event_id, self._consumer_id))
            db.commit()
            return result.rowcount == 1

    def queue_size(self, topic: str) -> int:
        self._ensure_open()
        topic = self._topic(topic)
        with self._connect() as db:
            return int(db.execute("""
                SELECT COUNT(*) FROM astroguard_stream_messages
                WHERE topic=? AND status='pending'
            """, (topic,)).fetchone()[0])

    def inflight_size(self, topic: str) -> int:
        self._ensure_open()
        topic = self._topic(topic)
        with self._connect() as db:
            return int(db.execute("""
                SELECT COUNT(*) FROM astroguard_stream_messages
                WHERE topic=? AND status='inflight'
            """, (topic,)).fetchone()[0])

    def queue_capacity(self, topic: str) -> int:
        self._ensure_open()
        self._topic(topic)
        return self.capacity

    async def join(self, topic: str) -> None:
        self._ensure_open()
        topic = self._topic(topic)
        while True:
            self._ensure_open()
            with self._connect() as db:
                count = db.execute(
                    "SELECT COUNT(*) FROM astroguard_stream_messages WHERE topic=?",
                    (topic,),
                ).fetchone()[0]
            if count == 0:
                return
            await asyncio.sleep(self.poll_interval_seconds)

    async def close(self) -> None:
        self._closed = True


__all__ = ["DurableBrokerError", "BrokerCapacityError", "DurableSQLiteBroker"]