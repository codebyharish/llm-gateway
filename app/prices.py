"""What an answer costs. Prices are in prices.json. If we don't know a price we say so, and never write 0."""

import json
import time
from functools import cache
from pathlib import Path

from app.router import AI


@cache
def _book() -> dict:
    return json.loads(Path(__file__).with_name("prices.json").read_text("utf-8"))


def cost(ai: AI, input_tokens: int, output_tokens: int, today: str | None = None) -> float | None:
    if ai.free_plan:
        return 0.0
    today = today or time.strftime("%Y-%m-%d")
    steps = _book().get(ai.kind, {}).get("models", {}).get(ai.model, [])
    price = None
    for step in steps:  # oldest first, so the last one that has started is the price today
        if step.get("from", "") <= today:
            price = step
    if price is None:
        return None
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
