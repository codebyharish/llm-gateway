"""Hold coins before the meal, settle to the real price after it.

PRACTICE: delete the bodies of `hold` and `settle` and write them again.
Check yourself with:  .venv\\Scripts\\python -m pytest tests/test_hold_settle.py
"""

import threading
import time
import uuid
from collections.abc import Callable

from app.limits import Hold, LimitFull

MINUTE = 60


class TokensPerMinute:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        # For each app: {hold id: [when it was held, how many tokens]}. Oldest first.
        self._last_minute: dict[str, dict[str, list]] = {}

    def hold(self, app: str, tokens: int, limit: int) -> Hold:
        """Keep `tokens` aside, or raise LimitFull if they do not fit in this app's last 60 seconds."""
        if tokens > limit:
            raise LimitFull(None)
        # The lock makes "is there room?" and "take it" one single action. Without it, 20 requests could all
        # see the same free room and all take it.
        with self._lock:
            now = self._clock()
            entries = self._last_minute.setdefault(app, {})
            for old in [i for i, (at, _) in entries.items() if at <= now - MINUTE]:
                del entries[old]

            used = sum(n for _, n in entries.values())
            if used + tokens > limit:
                raise LimitFull(self._seconds_until_room(entries, used + tokens - limit, now))

            hold = Hold(uuid.uuid4().hex, app, tokens)
            entries[hold.id] = [now, tokens]
            return hold

    def settle(self, hold: Hold, real_tokens: int) -> None:
        """Change the guess to the real number. Use 0 to give everything back."""
        with self._lock:
            entry = self._last_minute.get(hold.app, {}).get(hold.id)
            if entry:  # already gone if the answer took longer than a minute
                entry[1] = real_tokens

    @staticmethod
    def _seconds_until_room(entries: dict[str, list], needed: int, now: float) -> float:
        freed = 0
        for at, tokens in entries.values():
            freed += tokens
            if freed >= needed:
                return at + MINUTE - now
        return MINUTE
