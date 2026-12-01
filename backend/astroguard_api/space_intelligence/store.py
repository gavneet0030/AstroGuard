from __future__ import annotations
import json
import os
import sqlite3
from datetime import datetime, timezone
from .config import DATABASE_PATH

def _connect():
    parent = os.path.dirname(os.path.abspath(DATABASE_PATH))
    os.makedirs(parent, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    return connection

def initialize():
    with _connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS phase8_missions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            objective TEXT NOT NULL,
            satellite_norad_id INTEGER,
            start_time TEXT,
            end_time TEXT,
            status TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        db.execute("""
        CREATE INDEX IF NOT EXISTS ix_phase8_missions_status
        ON phase8_missions(status)
        """)

def create_mission(data: dict) -> dict:
    # Ensure the dedicated Phase 8 SQLite schema exists before writing.
    initialize()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as db:
        cursor = db.execute("""
        INSERT INTO phase8_missions
        (name,objective,satellite_norad_id,start_time,end_time,status,metadata_json,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?)
        """, (
            data["name"], data["objective"], data.get("satellite_norad_id"),
            data.get("start_time"), data.get("end_time"), data.get("status","planned"),
            json.dumps(data.get("metadata", {})), now, now
        ))
        mission_id = cursor.lastrowid

    # Important: leave the connection context first so SQLite commits the
    # INSERT. Fetching through a second connection before commit returned None.
    created = get_mission(mission_id)
    if created is None:
        raise RuntimeError(f"Mission insert committed but mission {mission_id} could not be read back")
    return created

def _decode(row):
    if row is None:
        return None
    item = dict(row)
    item["metadata"] = json.loads(item.pop("metadata_json"))
    return item

def get_mission(mission_id: int):
    initialize()
    with _connect() as db:
        return _decode(db.execute(
            "SELECT * FROM phase8_missions WHERE id=?", (mission_id,)
        ).fetchone())

def list_missions():
    initialize()
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM phase8_missions ORDER BY created_at DESC"
        ).fetchall()
        return [_decode(row) for row in rows]

def update_mission(mission_id: int, changes: dict):
    existing = get_mission(mission_id)
    if existing is None:
        return None
    allowed = {"name","objective","status","metadata"}
    updates = {k:v for k,v in changes.items() if k in allowed and v is not None}
    if not updates:
        return existing
    columns, values = [], []
    for key, value in updates.items():
        if key == "metadata":
            columns.append("metadata_json=?")
            values.append(json.dumps(value))
        else:
            columns.append(f"{key}=?")
            values.append(value)
    columns.append("updated_at=?")
    values.append(datetime.now(timezone.utc).isoformat())
    values.append(mission_id)
    with _connect() as db:
        db.execute(
            f"UPDATE phase8_missions SET {','.join(columns)} WHERE id=?",
            values
        )
    return get_mission(mission_id)

def delete_mission(mission_id: int) -> bool:
    with _connect() as db:
        cursor = db.execute(
            "DELETE FROM phase8_missions WHERE id=?", (mission_id,)
        )
        return cursor.rowcount > 0
