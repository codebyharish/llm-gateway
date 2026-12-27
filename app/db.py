"""One SQLite file in the user's data folder. No AI keys are ever stored here."""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY,
    at REAL NOT NULL,
    app TEXT NOT NULL,
    outcome TEXT NOT NULL,
    ai_name TEXT,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost REAL,
    first_word_ms INTEGER,
    total_ms INTEGER,
    backup INTEGER NOT NULL DEFAULT 0,
    saved_answer INTEGER NOT NULL DEFAULT 0,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS usage_at ON usage (at);
"""


class Database:
    def __init__(self, path: Path | str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")  # deleted chats are wiped, not only hidden
        self._db.executescript(SCHEMA)

    def run(self, sql: str, values: tuple = ()) -> int:
        with self._lock:
            return self._db.execute(sql, values).rowcount

    def all(self, sql: str, values: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, values).fetchall()]

    def one(self, sql: str, values: tuple = ()) -> dict | None:
        rows = self.all(sql, values)
        return rows[0] if rows else None

    @contextmanager
    def together(self):
        """Everything inside happens, or nothing does."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def tidy(self) -> None:
        with self._lock:
            self._db.execute("VACUUM")
            self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def close(self) -> None:
        with self._lock:
            self._db.close()
