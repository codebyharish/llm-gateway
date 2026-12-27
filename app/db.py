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
CREATE TABLE IF NOT EXISTS ais (
    id TEXT PRIMARY KEY,          -- same as the kind, so there is only ever one per provider
    model TEXT NOT NULL,
    context INTEGER,
    place INTEGER NOT NULL,
    paused INTEGER NOT NULL DEFAULT 0,
    key_problem INTEGER NOT NULL DEFAULT 0,
    free_plan INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS apps (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    last_four TEXT NOT NULL,
    tokens_per_minute INTEGER NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    changed REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    chat_id TEXT NOT NULL REFERENCES chats (id) ON DELETE CASCADE,
    place INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    about TEXT NOT NULL DEFAULT '{}',  -- which AI answered, the switch note, and so on
    PRIMARY KEY (chat_id, place)
);
CREATE TABLE IF NOT EXISTS question_vectors (  -- the first question of a chat, as numbers
    chat_id TEXT PRIMARY KEY REFERENCES chats (id) ON DELETE CASCADE,
    vector BLOB NOT NULL
);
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

    def run(self, sql: str, values: tuple | dict = ()) -> int:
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
