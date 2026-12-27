"""Keys that this app gives to other apps. We keep only a hash, so even our own file can't leak one."""

import hashlib
import secrets
import time
import uuid

from app.db import Database

USUAL_LIMIT = 20_000


def _hash(key: str) -> str:
    # The key is 32 random bytes, so nobody can guess it. A slow password hash would add nothing.
    return hashlib.sha256(key.encode()).hexdigest()


class AppKeys:
    def __init__(self, db: Database):
        self._db = db

    def create(self, name: str, tokens_per_minute: int) -> tuple[dict, str]:
        """Returns the app and its key. This is the only time that anyone sees the whole key."""
        key = "gw-" + secrets.token_urlsafe(32)
        app = {"id": uuid.uuid4().hex, "name": name, "last_four": key[-4:],
               "tokens_per_minute": tokens_per_minute, "created": time.time()}  # fmt: skip
        self._db.run(
            "INSERT INTO apps VALUES (:id, :name, :hash, :last_four, :tokens_per_minute, :created)",
            {**app, "hash": _hash(key)},
        )
        return app, key

    def find(self, key: str) -> dict | None:
        return self._db.one("SELECT * FROM apps WHERE key_hash = ?", (_hash(key),))

    def all(self) -> list[dict]:
        return self._db.all("SELECT id, name, last_four, tokens_per_minute, created FROM apps ORDER BY created")

    def set_limit(self, app_id: str, tokens_per_minute: int) -> None:
        self._db.run("UPDATE apps SET tokens_per_minute = ? WHERE id = ?", (tokens_per_minute, app_id))

    def delete(self, app_id: str) -> None:
        self._db.run("DELETE FROM apps WHERE id = ?", (app_id,))
