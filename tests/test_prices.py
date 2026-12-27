import json
import time
from pathlib import Path

import pytest

from app.db import Database
from app.prices import cost
from app.router import AI
from app.usage import Record, SqliteUsage
from tests.test_app import World, world  # noqa: F401


def gemini(model, free_plan=False):
    return AI(id="gemini", kind="gemini", name="Gemini", model=model, free_plan=free_plan)


def test_a_known_price():
    # 1,000,000 x 0.30 + 100,000 x 2.50, both for a million tokens
    assert cost(gemini("gemini-3.5-flash-lite"), 1_000_000, 100_000) == pytest.approx(0.55)


def test_a_price_that_changes_on_a_date():
    model = gemini("gemini-3.8-flash")
    assert cost(model, 1_000_000, 0, today="2026-12-31") == pytest.approx(0.75)
    assert cost(model, 1_000_000, 0, today="2027-01-01") == pytest.approx(1.50)


def test_free_is_0_and_unknown_is_not():
    assert cost(gemini("gemini-3.5-flash-lite", free_plan=True), 1000, 1000) == 0
    assert cost(gemini("a-model-from-next-year"), 1000, 1000) is None


def test_the_price_file_is_dated():
    book = json.loads(Path("app/prices.json").read_text("utf-8"))
    time.strptime(book["checked_on"], "%Y-%m-%d")


def test_summary():
    usage = SqliteUsage(Database())
    now = time.time()
    good = dict(app="chat", outcome="ok", ai_name="Gemini", input_tokens=10, output_tokens=5)
    usage.add(Record(**good, cost=0.5, first_word_ms=100, at=now))
    usage.add(Record(**good, cost=None, first_word_ms=300, backup=True, at=now))
    usage.add(Record(app="chat", outcome="failed", reason="limit", backup=False, at=now - 86400))
    usage.add(Record(**good, cost=9, first_word_ms=900, at=now - 86400 * 20))  # too old
    s = usage.summary(7)
    assert (s["requests"], s["input_tokens"], s["output_tokens"], s["cost"]) == (3, 20, 10, 0.5)
    assert (s["unknown_costs"], s["rescues"], s["first_word_ms"]) == (1, 1, 200)
    assert len(s["days"]) == 7 and [d["requests"] for d in s["days"][-2:]] == [1, 2]
    assert s["days"][-1]["tokens"] == 30


def test_the_usage_endpoint(world):
    assert world.http.get("/api/usage").json()["requests"] == 0
    world.add_both()
    world.chat("my-private-question")
    reply = world.http.get("/api/usage?days=30")
    assert reply.json()["recent"][0]["ai_name"] == "Gemini" and "private" not in reply.text
