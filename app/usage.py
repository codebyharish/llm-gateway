"""Saves one row per request: numbers and names only, never the message text."""

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from app.db import Database
    from app.router import AI


@dataclass
class Record:
    app: str  # "chat", or the name of a connected app
    outcome: str  # "ok", "stopped", "broke" or "failed"
    ai: "AI | None" = None
    ai_name: str | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost: float | None = None  # in US dollars. None means unknown, which is not the same as 0
    first_word_ms: int | None = None
    total_ms: int | None = None
    backup: bool = False  # an earlier AI could not answer, and this one did
    saved_answer: bool = False
    reason: str | None = None
    at: float = field(default_factory=time.time)

    def use(self, ai: "AI") -> None:
        self.ai, self.ai_name, self.model = ai, ai.name, ai.model


COLUMNS = (
    "at", "app", "outcome", "ai_name", "model", "input_tokens", "output_tokens", "cost",
    "first_word_ms", "total_ms", "backup", "saved_answer", "reason",
)  # fmt: skip


def as_row(record: Record) -> tuple:
    row = [getattr(record, c) for c in COLUMNS]
    return tuple(int(v) if isinstance(v, bool) else str(v) if c == "reason" and v else v
                 for c, v in zip(COLUMNS, row))  # fmt: skip


class UsageStore(Protocol):
    def add(self, record: Record) -> None: ...


class SqliteUsage:
    def __init__(self, db: "Database"):
        self._db = db

    def add(self, record: Record) -> None:
        marks = ",".join("?" * len(COLUMNS))
        self._db.run(f"INSERT INTO usage ({','.join(COLUMNS)}) VALUES ({marks})", as_row(record))

    def tokens_since(self, moment: float) -> int:
        row = self._db.one(
            """SELECT COALESCE(SUM(COALESCE(input_tokens, 0) + COALESCE(output_tokens, 0)), 0) AS n
               FROM usage WHERE at >= ? AND saved_answer = 0""",
            (moment,),
        )
        return row["n"]

    def recent(self, limit: int = 50) -> list[dict]:
        return self._db.all("SELECT * FROM usage ORDER BY at DESC, id DESC LIMIT ?", (limit,))
