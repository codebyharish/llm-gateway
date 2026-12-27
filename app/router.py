"""The helper at the counter: asks each AI in order until one answers."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from app import explain
from app.cooldown import Cooldowns
from app.errors import ProviderError, Reason
from app.providers.base import End, Message, Provider, Text, Thinking
from app.tokens import count_messages, count_text
from app.usage import Record, UsageStore

SECONDS_BETWEEN_WORDS = 60


@dataclass(frozen=True)
class AI:
    id: str
    kind: str  # which provider, for example "gemini"
    name: str
    model: str
    context: int | None = None  # how many tokens it can read
    paused: bool = False
    key_problem: bool = False
    free_plan: bool = False


# What the router says while it works. The screen and the API both listen to these.


@dataclass(frozen=True)
class Waiting:
    ai: AI
    type: str = "waiting"


@dataclass(frozen=True)
class Started:
    ai: AI
    note: str | None  # "Gemini's limit is over, so Groq answered."
    type: str = "started"


@dataclass(frozen=True)
class Said:
    text: str
    type: str = "said"


@dataclass(frozen=True)
class Finished:
    ai: AI
    input_tokens: int
    output_tokens: int
    cut_short: str | None = None
    type: str = "finished"


@dataclass(frozen=True)
class Broke:
    """The answer stopped in the middle. We keep the part we have and never let another AI finish it."""

    message: str
    type: str = "broke"


@dataclass(frozen=True)
class Failed:
    message: str
    reason: Reason | None = None
    retry_after: float | None = None
    longer_ai: AI | None = None
    type: str = "failed"


Event = Waiting | Started | Said | Finished | Broke | Failed


@dataclass
class _Lineup:
    ready: list[AI] = field(default_factory=list)
    skipped: list[tuple[AI, Reason]] = field(default_factory=list)


class Gateway:
    def __init__(
        self,
        ais: Callable[[], list[AI]],
        connect: Callable[[AI], Provider],
        usage: UsageStore,
        cooldowns: Cooldowns | None = None,
        key_refused: Callable[[str], None] = lambda ai_id: None,
        price: Callable[[AI, int, int], float | None] = lambda ai, i, o: None,
    ):
        self._ais = ais
        self._connect = connect
        self._usage = usage
        self.cooldowns = cooldowns or Cooldowns()
        self._key_refused = key_refused
        self._price = price

    def _lineup(self, only_ai: str | None) -> _Lineup:
        lineup, maybe = _Lineup(), []
        for ai in self._ais():
            if only_ai and ai.id != only_ai:
                continue
            rest = self.cooldowns.resting(ai.id)
            if ai.paused:
                lineup.skipped.append((ai, Reason.PAUSED))
            elif ai.key_problem:
                lineup.skipped.append((ai, Reason.KEY))
            elif rest:
                lineup.skipped.append((ai, rest.reason))
                if rest.can_try_early:
                    maybe.append(ai)
            else:
                lineup.ready.append(ai)
        if not lineup.ready and maybe:
            lineup.ready = maybe
            lineup.skipped = [(a, r) for a, r in lineup.skipped if a not in maybe]
        return lineup

    async def answer(
        self,
        messages: list[Message],
        *,
        app: str = "chat",
        previous_ai: str | None = None,
        only_ai: str | None = None,
        max_tokens: int | None = None,
        record: Record | None = None,
    ) -> AsyncIterator[Event]:
        """Close this generator to stop. Whatever happens, one row is saved in the usage table."""
        began = time.monotonic()
        need = count_messages(messages)
        row = record or Record(app=app, outcome="stopped")
        said: list[str] = []
        lineup = self._lineup(only_ai)
        skipped = lineup.skipped
        try:
            for ai in lineup.ready:
                if ai.context and need > ai.context:
                    row.outcome, row.reason = "failed", Reason.TOO_LONG
                    row.use(ai)
                    yield self._too_long(ai, need)
                    return
                row.use(ai)
                chunks = None
                try:
                    try:
                        provider = self._connect(ai)
                        chunks = provider.stream(messages, ai.model, max_tokens)
                        first = None
                        deadline = time.monotonic() + provider.first_word_seconds
                        while first is None:
                            chunk = await _next(chunks, deadline - time.monotonic())
                            if isinstance(chunk, Thinking):
                                yield Waiting(ai)
                            elif isinstance(chunk, Text) and chunk.text:
                                first = chunk
                            elif chunk is None or isinstance(chunk, End):
                                raise ProviderError(Reason.EMPTY)
                    except ProviderError as error:
                        if not error.try_next_ai:
                            row.outcome, row.reason = "failed", error.reason
                            if error.reason is Reason.TOO_LONG:
                                yield self._too_long(ai, need)
                            else:
                                text = explain.BAD_REQUEST.format(name=ai.name)
                                yield Failed(text, error.reason)
                            return
                        self.cooldowns.failed(ai.id, error)
                        if error.reason is Reason.KEY:
                            self._key_refused(ai.id)
                        skipped.append((ai, error.reason))
                        continue

                    # From here on this AI owns the answer. No more switching.
                    row.first_word_ms = round((time.monotonic() - began) * 1000)
                    # Pausing an AI is the user's choice, so that does not count as "a backup saved me".
                    ahead = self._ahead_of(ai, skipped)
                    row.backup = any(why is not Reason.PAUSED for _, why in ahead)
                    yield Started(ai, self._note(ai, skipped, previous_ai))
                    said.append(first.text)
                    yield Said(first.text)
                    end = End()
                    try:
                        while (chunk := await _next(chunks, SECONDS_BETWEEN_WORDS)) is not None:
                            if isinstance(chunk, Text) and chunk.text:
                                said.append(chunk.text)
                                yield Said(chunk.text)
                            elif isinstance(chunk, End):
                                end = chunk
                    except ProviderError as error:
                        row.outcome, row.reason = "broke", error.reason
                        yield Broke(explain.STOPPED_EARLY.format(name=ai.name))
                        return
                    self.cooldowns.worked(ai.id)
                    row.outcome = "ok"
                    row.input_tokens = need if end.input_tokens is None else end.input_tokens
                    row.output_tokens = end.output_tokens
                    if row.output_tokens is None:
                        row.output_tokens = count_text("".join(said))
                    cut = explain.CUT_SHORT.format(name=ai.name) if end.cut_short else None
                    yield Finished(ai, row.input_tokens, row.output_tokens, cut)
                    return
                finally:
                    if chunks is not None:
                        await chunks.aclose()
            row.outcome = "failed"
            row.reason = skipped[-1][1] if skipped else None
            yield self._nobody(skipped)
        finally:
            if said and row.output_tokens is None:  # stopped or broke: the best guess we have
                row.input_tokens, row.output_tokens = need, count_text("".join(said))
            if row.ai and row.output_tokens is not None:
                row.cost = self._price(row.ai, row.input_tokens or 0, row.output_tokens)
            row.total_ms = round((time.monotonic() - began) * 1000)
            self._usage.add(row)

    def _ahead_of(self, ai: AI, skipped: list[tuple[AI, Reason]]) -> list[tuple[str, Reason]]:
        """The AIs above this one in the user's list that did not answer, and why."""
        reasons = {a.id: r for a, r in skipped}
        ahead = []
        for a in self._ais():
            if a.id == ai.id:
                break
            if a.id in reasons:
                ahead.append((a.name, reasons[a.id]))
        return ahead

    def _note(self, ai: AI, skipped: list[tuple[AI, Reason]], previous: str | None) -> str | None:
        ahead = self._ahead_of(ai, skipped)
        if not ahead or previous == ai.id:  # nothing changed since the last answer
            return None
        return explain.switched(ahead, ai.name)

    def _too_long(self, ai: AI, need: int) -> Failed:
        longer = next(
            (
                a
                for a in self._ais()
                if a.id != ai.id
                and not a.paused
                and not a.key_problem
                and (a.context or 0) > max(need, ai.context or 0)
            ),
            None,
        )
        text = explain.too_long(ai.name, longer.name if longer else None)
        return Failed(text, Reason.TOO_LONG, longer_ai=longer)

    def _nobody(self, skipped: list[tuple[AI, Reason]]) -> Failed:
        waits = [
            (ai.name, self.cooldowns.seconds_left(rest))
            for ai, _ in skipped
            if (rest := self.cooldowns.resting(ai.id)) and not rest.can_try_early
        ]
        first = min(waits, key=lambda w: w[1], default=None)
        text = explain.nobody_answered([(a.name, r) for a, r in skipped], first)
        return Failed(text, skipped[-1][1] if skipped else None, first[1] if first else None)


async def _next(chunks, seconds: float):
    """The next piece of the answer, or None at the end. Gives up after `seconds`."""
    try:
        return await asyncio.wait_for(anext(chunks), max(0.0, seconds))
    except StopAsyncIteration:
        return None
    except TimeoutError:
        raise ProviderError(Reason.TIMEOUT) from None
