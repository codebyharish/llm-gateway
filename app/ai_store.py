"""The user's AIs and their order. Keys are not here: see keys.py."""

from app.catalog import KINDS
from app.db import Database
from app.router import AI


class AIStore:
    def __init__(self, db: Database):
        self._db = db

    def all(self) -> list[AI]:
        return [
            AI(
                id=r["id"], kind=r["id"], name=KINDS[r["id"]].name, model=r["model"],
                context=r["context"], paused=bool(r["paused"]),
                key_problem=bool(r["key_problem"]), free_plan=bool(r["free_plan"]),
            )
            for r in self._db.all("SELECT * FROM ais ORDER BY place")
            if r["id"] in KINDS
        ]  # fmt: skip

    def get(self, ai_id: str) -> AI | None:
        return next((a for a in self.all() if a.id == ai_id), None)

    def add(self, kind: str, model: str, context: int | None) -> None:
        """Add an AI at the end, or fix the one that is already there and keep its place."""
        self._db.run(
            """INSERT INTO ais (id, model, context, place, free_plan)
               VALUES (?, ?, ?, (SELECT COALESCE(MAX(place), 0) + 1 FROM ais), ?)
               ON CONFLICT (id) DO UPDATE SET
                 model = excluded.model, context = excluded.context, key_problem = 0""",
            (kind, model, context, int(KINDS[kind].free_plan)),
        )

    def change(self, ai_id: str, **values) -> None:
        allowed = {"model", "context", "paused", "key_problem", "free_plan"}
        for name, value in values.items():
            if name not in allowed:
                raise KeyError(name)
            value = int(value) if isinstance(value, bool) else value
            self._db.run(f"UPDATE ais SET {name} = ? WHERE id = ?", (value, ai_id))

    def reorder(self, ids: list[str]) -> None:
        with self._db.together():
            for place, ai_id in enumerate(ids, start=1):
                self._db.run("UPDATE ais SET place = ? WHERE id = ?", (place, ai_id))

    def remove(self, ai_id: str) -> None:
        self._db.run("DELETE FROM ais WHERE id = ?", (ai_id,))
