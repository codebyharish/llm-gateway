"""The user's own limit for the whole app, for one day."""

import threading
import time
import uuid
from collections.abc import Callable

from app.limits import Hold, LimitFull


def midnight() -> float:
    now = time.localtime()
    return time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))


class TokensPerDay:
    """Finished requests are already in the usage table, so here we only remember the open ones."""

    def __init__(self, used_since: Callable[[float], int]):
        self._used_since = used_since
        self._lock = threading.Lock()
        self._open: dict[str, int] = {}

    def left(self, limit: int) -> int:
        return max(0, limit - self._used_since(midnight()) - sum(self._open.values()))

    def hold(self, tokens: int, limit: int) -> Hold:
        with self._lock:
            if tokens > self.left(limit):
                raise LimitFull(midnight() + 86400 - time.time())
            hold = Hold(uuid.uuid4().hex, "everyone", tokens)
            self._open[hold.id] = tokens
            return hold

    def release(self, hold: Hold) -> None:
        with self._lock:
            self._open.pop(hold.id, None)
