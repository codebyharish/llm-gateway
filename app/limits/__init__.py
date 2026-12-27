"""Token limits, so one runaway tool can't use up everything."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Hold:
    id: str
    app: str
    tokens: int


class LimitFull(Exception):
    """`seconds` is how long until there is room. None means it can never fit."""

    def __init__(self, seconds: float | None):
        super().__init__("limit full")
        self.seconds = seconds


class Limiter(Protocol):
    def hold(self, app: str, tokens: int, limit: int) -> Hold: ...
    def settle(self, hold: Hold, real_tokens: int) -> None: ...
