"""Shared SQLite event storage for Shadowguard modules."""

import sqlite3
from datetime import datetime, timezone

from config import DB_PATH


def initialize_db():
    """Create the database and events table the first time they are needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(events)")]
        expected_columns = [
            "id", "timestamp", "client_ip", "domain", "module", "action", "details"
        ]

        # Upgrade the earlier detector schema while keeping its saved events.
        if columns and columns != expected_columns:
            connection.execute("ALTER TABLE events RENAME TO events_old")
            _create_events_table(connection)
            old_columns = [row[1] for row in connection.execute("PRAGMA table_info(events_old)")]
            source_value = "'source=' || source" if "source" in old_columns else "''"
            module_value = "module" if "module" in old_columns else "'detection'"
            action_value = "action" if "action" in old_columns else "'detected'"
            details_value = "details" if "details" in old_columns else source_value
            connection.execute(
                f"""INSERT INTO events (timestamp, client_ip, domain, module, action, details)
                    SELECT timestamp, client_ip, domain, {module_value}, {action_value},
                           {details_value}
                    FROM events_old"""
            )
            connection.execute("DROP TABLE events_old")
        else:
            _create_events_table(connection)


def _create_events_table(connection):
    """Create the shared event table with the columns documented in AGENTS.md."""
    connection.execute(
        """CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            client_ip TEXT NOT NULL,
            domain TEXT NOT NULL,
            module TEXT NOT NULL,
            action TEXT NOT NULL,
            details TEXT NOT NULL
        )"""
    )


def log_event(client_ip, domain, module, action, details, timestamp=None):
    """Save one event; timestamp defaults to the current UTC time."""
    initialize_db()
    event_time = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """INSERT INTO events
               (timestamp, client_ip, domain, module, action, details)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (event_time, client_ip, domain, module, action, details),
        )
