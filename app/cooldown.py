"""Remembers which AIs are resting, so we do not keep asking one whose limit is over."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from app.errors import ProviderError, Reason

FIRST_REST = 60
LONGEST_REST = 15 * 60
SHORT_REST = 30


@dataclass(frozen=True)
class Rest:
    until: float
    reason: Reason
    # A limit is a promise from the provider, so we respect it. "Down" is only a guess, so if there is
    # nobody else to ask, we may try that AI again early.
    can_try_early: bool


class Cooldowns:
    def __init__(self, clock: Callable[[], float] = time.time):
        self._clock = clock
        self._rests: dict[str, Rest] = {}
        self._limits_in_a_row: dict[str, int] = {}

    def failed(self, ai_id: str, error: ProviderError) -> None:
        now = self._clock()
        if error.reason is Reason.LIMIT:
            count = self._limits_in_a_row.get(ai_id, 0)
            self._limits_in_a_row[ai_id] = count + 1
            seconds = error.retry_after
            if seconds is None:
                seconds = min(FIRST_REST * 2**count, LONGEST_REST)
            self._rests[ai_id] = Rest(now + seconds, error.reason, can_try_early=False)
        elif error.reason is Reason.CREDIT:
            self._rests[ai_id] = Rest(now + LONGEST_REST, error.reason, can_try_early=True)
        elif error.reason in (Reason.DOWN, Reason.TIMEOUT):
            seconds = error.retry_after or SHORT_REST
            self._rests[ai_id] = Rest(now + seconds, error.reason, can_try_early=True)

    def worked(self, ai_id: str) -> None:
        self._rests.pop(ai_id, None)
        self._limits_in_a_row.pop(ai_id, None)

    def resting(self, ai_id: str) -> Rest | None:
        rest = self._rests.get(ai_id)
        return rest if rest and rest.until > self._clock() else None

    def seconds_left(self, rest: Rest) -> float:
        return max(0.0, rest.until - self._clock())
