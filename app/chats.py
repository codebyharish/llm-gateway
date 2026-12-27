"""Saved chats. They stay in the user's data folder, and only if saving is on."""

import json
import time

from app.db import Database


def title_from(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 60 else line[:57].rstrip() + "..."


class Chats:
    def __init__(self, db: Database):
        self._db = db

    def save(self, chat_id: str, messages: list[dict]) -> None:
        """Write the whole chat. A retry replaces the old answer, so nothing is ever joined by accident."""
        first = next((m["content"] for m in messages if m["role"] == "user"), "New chat")
        with self._db.together():
            self._db.run(
                "INSERT INTO chats VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET changed = excluded.changed",
                (chat_id, title_from(first), time.time()),
            )
            self._db.run("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
            for place, m in enumerate(messages):
                self._add(chat_id, place, m)

    def add_answer(self, chat_id: str, place: int, message: dict) -> None:
        """Does nothing if the user deleted the chat while the answer was coming."""
        with self._db.together():
            if self._db.one("SELECT 1 FROM chats WHERE id = ?", (chat_id,)):
                self._db.run("DELETE FROM messages WHERE chat_id = ? AND place >= ?", (chat_id, place))
                self._add(chat_id, place, message)

    def _add(self, chat_id: str, place: int, m: dict) -> None:
        self._db.run(
            "INSERT INTO messages VALUES (?, ?, ?, ?, ?)",
            (chat_id, place, m["role"], m["content"], json.dumps(m.get("about") or {})),
        )

    def find(self, search: str = "") -> list[dict]:
        if not search.strip():
            return self._db.all("SELECT * FROM chats ORDER BY changed DESC")
        like = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return self._db.all(
            r"""SELECT * FROM chats WHERE title LIKE ? ESCAPE '\' OR id IN
                (SELECT chat_id FROM messages WHERE content LIKE ? ESCAPE '\')
                ORDER BY changed DESC""",
            (like, like),
        )

    def messages(self, chat_id: str) -> list[dict] | None:
        if not self._db.one("SELECT 1 FROM chats WHERE id = ?", (chat_id,)):
            return None
        rows = self._db.all("SELECT * FROM messages WHERE chat_id = ? ORDER BY place", (chat_id,))
        return [
            {"role": r["role"], "content": r["content"], "about": json.loads(r["about"])} for r in rows
        ]

    def delete(self, chat_id: str) -> None:
        self._db.run("DELETE FROM chats WHERE id = ?", (chat_id,))
