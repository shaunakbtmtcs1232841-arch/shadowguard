"""Shared SQLite event storage for Shadowguard modules."""

import sqlite3
from datetime import datetime, timezone

from config import DB_PATH


def initialize_db():
    """Create the database and events table the first time they are needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                client_ip TEXT NOT NULL,
                domain TEXT NOT NULL,
                source TEXT NOT NULL,
                module TEXT NOT NULL
            )"""
        )


def log_event(client_ip, domain, source, module, timestamp=None):
    """Save one detection event; timestamp defaults to the current UTC time."""
    initialize_db()
    event_time = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """INSERT INTO events (timestamp, client_ip, domain, source, module)
               VALUES (?, ?, ?, ?, ?)""",
            (event_time, client_ip, domain, source, module),
        )
