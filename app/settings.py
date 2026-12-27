"""The user's choices."""

import json

from app.db import Database

DEFAULTS = {
    "theme": "system",       # "system", "light" or "dark"
    "save_chats": True,
    "hide_private": False,   # replace emails, phone numbers and keys before a message leaves
    "reuse_answers": False,  # answer a repeated question from the saved answers
    "daily_limit": None,     # tokens per day for the whole app. None means no limit
}  # fmt: skip


class Settings:
    def __init__(self, db: Database):
        self._db = db

    def all(self) -> dict:
        saved = {r["name"]: json.loads(r["value"]) for r in self._db.all("SELECT * FROM settings")}
        return {name: saved.get(name, default) for name, default in DEFAULTS.items()}

    def get(self, name: str):
        return self.all()[name]

    def set(self, name: str, value) -> None:
        if name not in DEFAULTS:
            raise KeyError(name)
        self._db.run(
            "INSERT INTO settings VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET value = excluded.value",
            (name, json.dumps(value)),
        )
