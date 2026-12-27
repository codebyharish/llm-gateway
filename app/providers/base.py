"""The shape every AI must have, so the router can treat them all the same way."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Message:
    role: str  # "system", "user" or "assistant"
    content: str


@dataclass(frozen=True)
class Text:
    text: str


@dataclass(frozen=True)
class Thinking:
    """The AI is working but has not said a word of the answer yet."""


@dataclass(frozen=True)
class End:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cut_short: bool = False  # the answer hit the length limit


Chunk = Text | Thinking | End


@dataclass(frozen=True)
class Model:
    id: str
    context: int | None = None


class Provider(Protocol):
    first_word_seconds: float  # how long to wait before trying the next AI

    def stream(
        self, messages: list[Message], model: str, max_tokens: int | None = None
    ) -> AsyncIterator[Chunk]: ...

    async def models(self) -> list[Model]: ...
