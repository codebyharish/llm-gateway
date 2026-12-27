"""Swaps private details for labels such as [email 1] before a message leaves this computer."""

from dataclasses import dataclass, replace

from app.privacy.find import find
from app.providers.base import Message, Provider


@dataclass(frozen=True)
class Hidden:
    text: str  # what the user wrote
    label: str  # what the AI saw


def hide(messages: list[Message]) -> tuple[list[Message], list[Hidden]]:
    """The same detail gets the same label in the whole chat, so the AI can still follow who is who."""
    labels: dict[str, str] = {}
    count: dict[str, int] = {}
    safe = []
    for message in messages:
        parts, last = [], 0
        for f in find(message.content):
            text = message.content[f.start : f.end]
            if text not in labels:
                count[f.kind] = count.get(f.kind, 0) + 1
                labels[text] = f"[{f.kind} {count[f.kind]}]"
            parts += [message.content[last : f.start], labels[text]]
            last = f.end
        safe.append(replace(message, content="".join(parts) + message.content[last:]))
    return safe, [Hidden(text, label) for text, label in labels.items()]


class HidingProvider:
    """Wraps an online AI. Everything that goes to it passes through `hide` first."""

    def __init__(self, inner: Provider):
        self._inner = inner
        self.first_word_seconds = inner.first_word_seconds

    def stream(self, messages: list[Message], model: str, max_tokens: int | None = None):
        return self._inner.stream(hide(messages)[0], model, max_tokens)

    async def models(self):
        return await self._inner.models()
