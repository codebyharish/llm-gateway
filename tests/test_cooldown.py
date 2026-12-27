from app.cooldown import Cooldowns
from app.errors import ProviderError, Reason
from tests.fakes import Clock


def wait(cooldowns, ai="a"):
    rest = cooldowns.resting(ai)
    return round(cooldowns.seconds_left(rest)) if rest else 0


def test_uses_the_time_the_ai_gives():
    c = Cooldowns(Clock())
    c.failed("a", ProviderError(Reason.LIMIT, retry_after=7))
    assert wait(c) == 7


def test_without_a_time_it_doubles_up_to_15_minutes():
    c, waits = Cooldowns(Clock()), []
    for _ in range(6):
        c.failed("a", ProviderError(Reason.LIMIT))
        waits.append(wait(c))
    assert waits == [60, 120, 240, 480, 900, 900]


def test_an_answer_starts_the_count_again():
    c = Cooldowns(Clock())
    c.failed("a", ProviderError(Reason.LIMIT))
    c.failed("a", ProviderError(Reason.LIMIT))
    c.worked("a")
    assert c.resting("a") is None
    c.failed("a", ProviderError(Reason.LIMIT))
    assert wait(c) == 60


def test_each_ai_rests_alone():
    c = Cooldowns(Clock())
    c.failed("a", ProviderError(Reason.LIMIT))
    assert c.resting("b") is None


def test_a_network_problem_does_not_make_it_rest():
    c = Cooldowns(Clock())
    c.failed("a", ProviderError(Reason.NETWORK))
    assert c.resting("a") is None
