"""Pretend AIs. They live only in tests, so tests are free and give the same result each time."""

import asyncio

from app.errors import ProviderError
from app.providers.base import End, Model, Text
from app.router import AI


def ai(name: str, **more) -> AI:
    return AI(id=name.lower(), kind="fake", name=name, model=f"{name.lower()}-1", **more)


class FakeAI:
    """Give it a script: words to say, errors to raise, or seconds to wait."""

    def __init__(self, *script, first_word_seconds: float = 1):
        self.script = script
        self.first_word_seconds = first_word_seconds
        self.calls: list[list] = []
        self.closed = 0

    async def stream(self, messages, model, max_tokens=None):
        self.calls.append(messages)
        try:
            for step in self.script:
                if isinstance(step, ProviderError):
                    raise step
                if isinstance(step, (int, float)):
                    await asyncio.sleep(step)
                elif isinstance(step, str):
                    yield Text(step)
                else:
                    yield step
        finally:
            self.closed += 1

    async def models(self):
        return [Model("fake-1", 1000)]


def says(*words, tokens=(10, 5)):
    return FakeAI(*words, End(*tokens))


class Clock:
    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


class MemoryKeys:
    def __init__(self, **keys):
        self.keys = keys

    def get(self, ai_id):
        return self.keys.get(ai_id)

    def set(self, ai_id, key):
        self.keys[ai_id] = key

    def delete(self, ai_id):
        self.keys.pop(ai_id, None)
