"""Usage and team keys in PostgreSQL. All copies of the gateway use the same tables."""

import queue
import secrets
import socket
import threading
import time
import uuid

import psycopg
from psycopg.rows import dict_row

from app.app_keys import _hash
from app.usage import COLUMNS, Record, as_row

TABLES = """
CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, key_hash TEXT NOT NULL UNIQUE,
    last_four TEXT NOT NULL, tokens_per_minute INTEGER NOT NULL, created DOUBLE PRECISION NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at DOUBLE PRECISION NOT NULL, app TEXT NOT NULL, outcome TEXT NOT NULL, ai_name TEXT, model TEXT,
    input_tokens INTEGER, output_tokens INTEGER, cost DOUBLE PRECISION, first_word_ms INTEGER, total_ms INTEGER,
    backup INTEGER NOT NULL, saved_answer INTEGER NOT NULL, reason TEXT,
    copy TEXT NOT NULL  -- which copy of the gateway answered
);
CREATE INDEX IF NOT EXISTS usage_at ON usage (at);
"""


class Postgres:
    """One connection that opens again by itself. Where to connect comes from PGHOST, PGUSER and so on."""

    def __init__(self, address: str = ""):
        self._address = address
        self._lock = threading.Lock()
        self._db: psycopg.Connection | None = None

    def run(self, sql: str, values: tuple = ()) -> list[dict]:
        with self._lock:
            try:
                return self._run(sql, values)
            except psycopg.OperationalError:  # the connection broke, for example after a database restart
                self._db = None
                return self._run(sql, values)

    def _run(self, sql: str, values: tuple) -> list[dict]:
        if self._db is None or self._db.closed:
            self._db = psycopg.connect(self._address, autocommit=True, row_factory=dict_row, connect_timeout=3)
        result = self._db.execute(sql, values)
        return result.fetchall() if result.description else []

    def make_tables(self) -> None:
        self.run("SELECT pg_advisory_lock(8317)")  # two copies can start at the same moment
        try:
            for statement in TABLES.split(";\n"):
                if statement.strip():
                    self.run(statement)
        finally:
            self.run("SELECT pg_advisory_unlock(8317)")


class PostgresUsage:
    """Writes in the background, so a slow database never makes an answer slow."""

    def __init__(self, db: Postgres):
        self._db = db
        self._copy = socket.gethostname()
        self._waiting: queue.Queue[tuple | None] = queue.Queue(maxsize=10_000)
        self._thread = threading.Thread(target=self._write, daemon=True)
        self._thread.start()

    def add(self, record: Record) -> None:
        try:
            self._waiting.put_nowait((*as_row(record), self._copy))
        except queue.Full:
            print("Usage row lost: the database has been away for too long.", flush=True)

    def _write(self) -> None:
        names, marks = ", ".join((*COLUMNS, "copy")), ", ".join(["%s"] * (len(COLUMNS) + 1))
        while (row := self._waiting.get()) is not None:
            while True:
                try:
                    self._db.run(f"INSERT INTO usage ({names}) VALUES ({marks})", row)
                    break
                except psycopg.OperationalError:
                    time.sleep(1)  # the database is away. Keep the row and try again
                except psycopg.Error as error:
                    print(f"Usage row lost: {type(error).__name__}", flush=True)
                    break

    def close(self) -> None:
        self._waiting.put(None)
        self._thread.join(timeout=10)


class TeamKeys:
    REMEMBER_SECONDS = 10  # so a removed team can go on for at most this long

    def __init__(self, db: Postgres):
        self._db = db
        self._known: dict[str, tuple[float, dict]] = {}

    def create(self, name: str, tokens_per_minute: int) -> str:
        """Returns the key. This is the only time that anyone sees it."""
        key = "gw-" + secrets.token_urlsafe(32)
        self._db.run(
            "INSERT INTO teams VALUES (%s, %s, %s, %s, %s, %s)",
            (uuid.uuid4().hex, name, _hash(key), key[-4:], tokens_per_minute, time.time()),
        )
        return key

    def find(self, key: str) -> dict | None:
        hashed = _hash(key)
        until, team = self._known.get(hashed, (0, None))
        if time.monotonic() < until:
            return team
        rows = self._db.run("SELECT id, name, tokens_per_minute FROM teams WHERE key_hash = %s", (hashed,))
        self._known.pop(hashed, None)
        if rows:
            self._known[hashed] = (time.monotonic() + self.REMEMBER_SECONDS, rows[0])
        return rows[0] if rows else None

    def all(self) -> list[dict]:
        return self._db.run("SELECT name, last_four, tokens_per_minute FROM teams ORDER BY name")

    def remove(self, name: str) -> bool:
        return bool(self._db.run("DELETE FROM teams WHERE name = %s RETURNING id", (name,)))
