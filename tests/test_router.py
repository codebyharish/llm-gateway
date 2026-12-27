import pytest

from app.cooldown import Cooldowns
from app.db import Database
from app.errors import ProviderError, Reason
from app.providers.base import End, Message, Thinking
from app.router import Broke, Failed, Finished, Gateway, Said, Started, Waiting
from app.usage import SqliteUsage
from tests.fakes import Clock, FakeAI, ai, says

pytestmark = pytest.mark.anyio
HELLO = [Message("user", "hello")]


def build(*pairs, **more):
    """build((ai("Gemini"), says("hi")), ...) gives a gateway that uses those pretend AIs."""
    ais = [a for a, _ in pairs]
    brains = {a.id: b for a, b in pairs}
    clock = Clock()
    usage = SqliteUsage(Database())
    gateway = Gateway(lambda: ais, lambda a: brains[a.id], usage, Cooldowns(clock), **more)
    return gateway, usage, clock


async def ask(gateway, messages=HELLO, **more):
    return [event async for event in gateway.answer(messages, **more)]


def text(events):
    return "".join(e.text for e in events if isinstance(e, Said))


def started(events):
    return next(e for e in events if isinstance(e, Started))


async def test_first_ai_answers_and_nothing_is_said_about_switching():
    gateway, _, _ = build((ai("Gemini"), says("Hel", "lo")), (ai("Groq"), says("no")))
    events = await ask(gateway)
    assert text(events) == "Hello"
    assert started(events).ai.name == "Gemini" and started(events).note is None
    assert isinstance(events[-1], Finished) and events[-1].output_tokens == 5


@pytest.mark.parametrize(
    "reason",
    [Reason.LIMIT, Reason.CREDIT, Reason.DOWN, Reason.NETWORK, Reason.TIMEOUT, Reason.KEY, Reason.MODEL],
)
async def test_moves_to_the_next_ai(reason):
    gateway, _, _ = build((ai("Gemini"), FakeAI(ProviderError(reason))), (ai("Groq"), says("hi")))
    events = await ask(gateway)
    assert text(events) == "hi"
    assert started(events).note.endswith("so Groq answered.")


async def test_the_note_is_plain_english():
    gateway, _, _ = build(
        (ai("Gemini"), FakeAI(ProviderError(Reason.LIMIT))),
        (ai("Groq", paused=True), says("no")),
        (ai("Claude"), says("hi")),
    )
    note = started(await ask(gateway)).note
    assert note == "Gemini's limit is over and Groq is paused, so Claude answered."


@pytest.mark.parametrize("reason", [Reason.BAD_REQUEST, Reason.TOO_LONG])
async def test_a_wrong_request_is_not_sent_to_other_ais(reason):
    second = says("hi")
    gateway, _, _ = build((ai("Gemini"), FakeAI(ProviderError(reason))), (ai("Groq"), second))
    events = await ask(gateway)
    assert isinstance(events[-1], Failed) and events[-1].reason is reason
    assert second.calls == []


async def test_too_long_suggests_an_ai_that_reads_more():
    small, big = says("no"), says("hi")
    gateway, _, _ = build((ai("Small", context=5), small), (ai("Big", context=9000), big))
    events = await ask(gateway, [Message("user", "word " * 100)])
    assert small.calls == big.calls == []
    assert events[-1].message == "This chat is too long for Small. Big accepts longer messages."
    assert events[-1].longer_ai.name == "Big"
    assert text(await ask(gateway, [Message("user", "word " * 100)], only_ai="big")) == "hi"


async def test_a_slow_ai_is_skipped():
    slow = FakeAI(5, "late", first_word_seconds=0.02)
    gateway, _, _ = build((ai("Gemini"), slow), (ai("Groq"), says("hi")))
    events = await ask(gateway)
    assert started(events).note == "Gemini took too long, so Groq answered."
    assert slow.closed == 1


async def test_thinking_does_not_count_as_an_answer():
    thinker = FakeAI(Thinking(), ProviderError(Reason.DOWN))
    gateway, _, _ = build((ai("Gemini"), thinker), (ai("Groq"), says("hi")))
    events = await ask(gateway)
    assert isinstance(events[0], Waiting)
    assert text(events) == "hi"


async def test_an_empty_answer_moves_on():
    gateway, _, _ = build((ai("Gemini"), FakeAI(End(3, 0))), (ai("Groq"), says("hi")))
    assert started(await ask(gateway)).note == "Gemini gave an empty answer, so Groq answered."


async def test_after_the_first_word_it_never_switches():
    second = says("other")
    broken = FakeAI("Half an ", ProviderError(Reason.NETWORK))
    gateway, usage, _ = build((ai("Gemini"), broken), (ai("Groq"), second))
    events = await ask(gateway)
    assert text(events) == "Half an "
    assert isinstance(events[-1], Broke) and "only part" in events[-1].message
    assert second.calls == []
    assert usage.recent()[0]["outcome"] == "broke"


async def test_the_next_ai_gets_the_whole_chat():
    second = says("hi")
    chat = [Message("user", "I am Asha"), Message("assistant", "Hi Asha"), Message("user", "My name?")]
    gateway, _, _ = build((ai("Gemini"), FakeAI(ProviderError(Reason.DOWN))), (ai("Groq"), second))
    await ask(gateway, chat)
    assert second.calls == [chat]


async def test_resting_ai_is_not_asked_until_its_time_is_over():
    first = FakeAI(ProviderError(Reason.LIMIT, retry_after=40))
    gateway, _, clock = build((ai("Gemini"), first), (ai("Groq"), says("hi")))
    await ask(gateway)
    clock.now += 39
    assert started(await ask(gateway)).note == "Gemini's limit is over, so Groq answered."
    assert len(first.calls) == 1
    clock.now += 2
    await ask(gateway)
    assert len(first.calls) == 2


async def test_the_note_is_not_repeated_while_the_same_backup_answers():
    gateway, _, _ = build((ai("Gemini", paused=True), says("no")), (ai("Groq"), says("hi")))
    assert started(await ask(gateway, previous_ai="gemini")).note == "Gemini is paused, so Groq answered."
    assert started(await ask(gateway, previous_ai="groq")).note is None


async def test_all_resting_says_who_is_back_first():
    gateway, _, _ = build(
        (ai("Gemini"), FakeAI(ProviderError(Reason.LIMIT, retry_after=600))),
        (ai("Groq"), FakeAI(ProviderError(Reason.LIMIT, retry_after=120))),
    )
    failed = (await ask(gateway))[-1]
    assert failed.message.endswith("Groq is back first, in 2 minutes.")
    assert failed.retry_after == 120


async def test_an_only_ai_that_was_down_can_be_tried_again_at_once():
    only = FakeAI(ProviderError(Reason.DOWN))
    gateway, _, _ = build((ai("Gemini"), only))
    await ask(gateway)
    await ask(gateway)
    assert len(only.calls) == 2


async def test_no_internet_is_said_plainly():
    gateway, _, _ = build((ai("Gemini"), FakeAI(ProviderError(Reason.NETWORK))))
    assert "no internet" in (await ask(gateway))[-1].message


async def test_no_ai_yet():
    gateway, _, _ = build()
    assert "have not added an AI" in (await ask(gateway))[-1].message


async def test_a_refused_key_is_reported_once():
    refused = []
    gateway, _, _ = build(
        (ai("Gemini"), FakeAI(ProviderError(Reason.KEY))), (ai("Groq"), says("hi")),
        key_refused=refused.append,
    )  # fmt: skip
    await ask(gateway)
    assert refused == ["gemini"]


async def test_stopping_closes_the_ai_and_saves_what_was_used():
    talker = FakeAI("one ", "two ", 5, "three")
    gateway, usage, _ = build((ai("Gemini"), talker))
    answer = gateway.answer(HELLO)
    async for event in answer:
        if isinstance(event, Said) and event.text == "two ":
            break
    await answer.aclose()
    row = usage.recent()[0]
    assert talker.closed == 1
    assert row["outcome"] == "stopped" and row["output_tokens"] == 2


async def test_a_pause_is_not_counted_as_a_rescue():
    gateway, usage, _ = build((ai("Gemini", paused=True), says("no")), (ai("Groq"), says("hi")))
    await ask(gateway)
    assert usage.recent()[0]["backup"] == 0


async def test_a_missing_key_moves_on():
    gateway, _, _ = build((ai("Gemini"), says("no")), (ai("Groq"), says("hi")))
    connect = gateway._connect

    def no_key_for_gemini(a):
        if a.name == "Gemini":
            raise ProviderError(Reason.KEY)
        return connect(a)

    gateway._connect = no_key_for_gemini
    assert text(await ask(gateway)) == "hi"
