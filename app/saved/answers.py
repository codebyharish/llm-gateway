"""Finds a saved answer for a question that was asked before. The answers are the user's own saved chats."""

import json
import struct
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from operator import mul

from app.db import Database
from app.errors import ProviderError
from app.saved.same_question import can_compare, can_reuse, same_question

MODEL = "nomic-embed-text"  # turns a question into 768 numbers. Similar questions get similar numbers
TASK = "search_query: "  # this model wants to be told what the text is for
# 1.0 is the same text. tools/check_saved_answers.py shows what other numbers would do.
SIMILAR = 0.84

Embed = Callable[[str], Awaitable[list[float]]]


@dataclass(frozen=True)
class Saved:
    text: str
    about: dict  # who answered, and when


class SavedAnswers:
    def __init__(self, db: Database, embed: Embed):
        self._db = db
        self._embed = embed

    async def find(self, question: str, chat_id: str) -> Saved | None:
        """Looks for an answer in other chats. `chat_id` is the chat that is asking now."""
        question = question.strip()
        if not can_reuse(question):
            return None
        for row in self._db.all(
            f"{_ANSWERS} AND TRIM(q.content, ?) = ? AND q.chat_id != ? ORDER BY c.changed DESC",
            (" \n\r\t", question, chat_id),
        ):
            if saved := _good(row):
                return saved
        if not can_compare(question):
            return None
        try:
            vector = await self._embed(TASK + question)
        except ProviderError:  # no Ollama, or its small model is not downloaded: exact matches only
            return None
        # Remember the numbers, so that later questions can be compared with this one.
        self._db.run(
            "INSERT OR REPLACE INTO question_vectors SELECT id, ? FROM chats WHERE id = ?",
            (struct.pack(f"{len(vector)}f", *vector), chat_id),
        )
        near = []
        for row in self._db.all(f"{_VECTORS} WHERE chat_id != ?", (chat_id,)):
            other = struct.unpack(f"{len(row['vector']) // 4}f", row["vector"])
            if (score := sum(map(mul, vector, other))) >= SIMILAR:
                near.append((score, row["chat_id"]))
        for _, near_id in sorted(near, reverse=True):
            row = self._db.one(f"{_ANSWERS} AND q.chat_id = ?", (near_id,))
            if row and same_question(question, row["question"]) and (saved := _good(row)):
                return saved
        return None


# Only the first question of a chat: later ones depend on what was said before.
_ANSWERS = """SELECT q.content AS question, a.content AS answer, a.about AS about
    FROM messages q JOIN messages a ON a.chat_id = q.chat_id AND a.place = 1 JOIN chats c ON c.id = q.chat_id
    WHERE q.place = 0"""
_VECTORS = "SELECT chat_id, vector FROM question_vectors"


def _good(row: dict) -> Saved | None:
    """Only complete answers that came from an AI. A copy of a copy would lose its date."""
    about = json.loads(row["about"])
    if about.get("state") != "done" or about.get("message") or about.get("saved"):
        return None
    return Saved(row["answer"], about)
