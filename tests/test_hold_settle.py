from concurrent.futures import ThreadPoolExecutor

import pytest

from app.limits import LimitFull
from app.limits.hold_settle import TokensPerMinute
from tests.fakes import Clock


def fits(limiter, tokens, limit=100, app="a"):
    try:
        return limiter.hold(app, tokens, limit)
    except LimitFull:
        return None


def test_holds_until_the_limit_is_full():
    limiter = TokensPerMinute(Clock())
    assert fits(limiter, 60) and fits(limiter, 40)
    assert not fits(limiter, 1)


def test_settle_gives_back_what_was_not_used():
    limiter = TokensPerMinute(Clock())
    hold = limiter.hold("a", 100, 100)
    limiter.settle(hold, 30)
    assert fits(limiter, 70) and not fits(limiter, 1)


def test_settle_can_also_cost_more_than_the_guess():
    limiter = TokensPerMinute(Clock())
    limiter.settle(limiter.hold("a", 10, 100), 95)
    assert not fits(limiter, 6) and fits(limiter, 5)


def test_a_failed_request_gives_everything_back():
    limiter = TokensPerMinute(Clock())
    limiter.settle(limiter.hold("a", 100, 100), 0)
    assert fits(limiter, 100)


def test_room_comes_back_after_a_minute():
    clock = Clock()
    limiter = TokensPerMinute(clock)
    fits(limiter, 70)
    clock.now += 30
    fits(limiter, 30)
    with pytest.raises(LimitFull) as full:
        limiter.hold("a", 50, 100)
    assert full.value.seconds == 30  # the first 70 leave the minute then
    clock.now += 30
    assert fits(limiter, 50)


def test_settling_after_a_minute_changes_nothing():
    clock = Clock()
    limiter = TokensPerMinute(clock)
    hold = limiter.hold("a", 100, 100)
    clock.now += 61
    assert fits(limiter, 100)
    limiter.settle(hold, 100)
    assert not fits(limiter, 1)


def test_something_bigger_than_the_limit_can_never_fit():
    with pytest.raises(LimitFull) as full:
        TokensPerMinute(Clock()).hold("a", 101, 100)
    assert full.value.seconds is None


def test_each_app_has_its_own_limit():
    limiter = TokensPerMinute(Clock())
    assert fits(limiter, 100, app="a") and fits(limiter, 100, app="b")


def test_20_at_the_same_moment_do_not_pass_the_limit():
    limiter = TokensPerMinute()
    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(lambda _: fits(limiter, 10, limit=70), range(20)))
    assert sum(r is not None for r in results) == 7
