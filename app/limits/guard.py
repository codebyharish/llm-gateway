"""Puts the limits around an answer: hold before it, settle after it, whatever happens."""

from collections.abc import AsyncIterator
from contextlib import aclosing

from app import explain
from app.errors import Reason
from app.limits import Limiter, LimitFull
from app.limits.daily import TokensPerDay
from app.providers.base import Message
from app.router import Event, Failed, Gateway
from app.tokens import most_tokens
from app.usage import Record, UsageStore

# When an app does not say how long the answer may be, this is the most it gets. We need some number to hold.
USUAL_ANSWER = 4096


async def answer_within_limits(
    gateway: Gateway,
    usage: UsageStore,
    messages: list[Message],
    *,
    app: str,
    app_id: str | None = None,
    per_minute: tuple[Limiter, int] | None = None,
    per_day: tuple[TokensPerDay, int] | None = None,
    max_tokens: int | None = None,
    **more,
) -> AsyncIterator[Event]:
    question = most_tokens(messages)
    minute_hold = day_hold = None
    record = Record(app=app, outcome="failed", reason=Reason.OWN_LIMIT)
    try:
        if per_minute or per_day:
            # The answer may only be as long as the room that is left, so the real number can't pass the limit.
            room = [max_tokens or USUAL_ANSWER]
            if per_minute:
                room.append(per_minute[1] - question)
            if per_day:
                room.append(per_day[0].left(per_day[1]) - question)
            max_tokens = min(room)
            if per_day and room[-1] < 1:
                raise LimitFull(None)
            if max_tokens < 1:
                usage.add(record)
                yield Failed(explain.OWN_LIMIT_TOO_SMALL, Reason.OWN_LIMIT)
                return
            if per_day:
                day_hold = per_day[0].hold(question + max_tokens, per_day[1])
            if per_minute:
                minute_hold = per_minute[0].hold(app_id or app, question + max_tokens, per_minute[1])
    except LimitFull as full:
        if day_hold:
            per_day[0].release(day_hold)
        usage.add(record)
        if per_day and not day_hold:
            yield Failed(explain.DAILY_LIMIT, Reason.OWN_LIMIT)
        else:
            text = explain.own_limit(app, full.seconds or 60)
            yield Failed(text, Reason.OWN_LIMIT, retry_after=full.seconds or 60)
        return

    record = Record(app=app, outcome="stopped")
    try:
        events = gateway.answer(messages, app=app, max_tokens=max_tokens, record=record, **more)
        async with aclosing(events) as feed:
            async for event in feed:
                yield event
    finally:
        real = (record.input_tokens or 0) + (record.output_tokens or 0)
        if minute_hold:
            per_minute[0].settle(minute_hold, real)
        if day_hold:
            per_day[0].release(day_hold)  # the usage table has the real number now
