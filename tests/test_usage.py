import pytest

from app.db import Database
from app.errors import ProviderError, Reason
from app.providers.base import Message
from app.usage import SqliteUsage
from tests.fakes import FakeAI, ai, says
from tests.test_router import ask, build

pytestmark = pytest.mark.anyio


async def test_every_request_is_one_row():
    gateway, usage, _ = build(
        (ai("Gemini"), FakeAI(ProviderError(Reason.LIMIT))), (ai("Groq"), says("hi", tokens=(12, 3)))
    )
    await ask(gateway, app="my-editor")
    (row,) = usage.recent()
    assert (row["app"], row["ai_name"], row["model"]) == ("my-editor", "Groq", "groq-1")
    assert (row["input_tokens"], row["output_tokens"], row["outcome"]) == (12, 3, "ok")
    assert row["backup"] == 1 and row["first_word_ms"] is not None


async def test_an_unknown_price_is_empty_and_not_zero():
    gateway, usage, _ = build((ai("Gemini"), says("hi")))
    await ask(gateway)
    assert usage.recent()[0]["cost"] is None


async def test_a_known_price_is_saved():
    gateway, usage, _ = build((ai("Gemini"), says("hi", tokens=(1000, 10))), price=lambda a, i, o: i * 0.01 + o)
    await ask(gateway)
    assert usage.recent()[0]["cost"] == 20


async def test_a_failure_says_why():
    gateway, usage, _ = build((ai("Gemini"), FakeAI(ProviderError(Reason.KEY))))
    await ask(gateway)
    row = usage.recent()[0]
    assert (row["outcome"], row["reason"]) == ("failed", "key")


async def test_message_text_is_never_in_the_file(tmp_path):
    path = tmp_path / "data.db"
    db = Database(path)
    gateway, _, _ = build((ai("Gemini"), says("the-secret-answer")))
    gateway._usage = SqliteUsage(db)
    await ask(gateway, [Message("user", "the-secret-question")])
    db.tidy()
    db.close()
    assert b"secret" not in path.read_bytes()
