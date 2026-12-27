"""The team server. The last part needs real databases:

docker run -d --rm -p 127.0.0.1:6390:6379 redis:8-alpine
docker run -d --rm -p 127.0.0.1:5490:5432 -e POSTGRES_PASSWORD=test postgres:18-alpine
set TEST_REDIS=redis://127.0.0.1:6390    and    set TEST_POSTGRES=postgresql://postgres:test@127.0.0.1:5490/postgres
"""

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from app.errors import ProviderError, Reason
from app.limits import LimitFull
from app.limits.hold_settle import TokensPerMinute
from app.usage import Record
from server.main import ais_from_environment, create_server
from server.postgres import Postgres, PostgresUsage, TeamKeys
from server.redis_limit import LimitStoreDown, RedisTokensPerMinute
from tests.fakes import FakeAI, ai, says

TEAM = {"id": "t1", "name": "design", "tokens_per_minute": 20_000}
ASK = {"messages": [{"role": "user", "content": "private-words"}]}


class Rows(list):
    add = list.append


class Broken:
    def hold(self, *_):
        raise LimitStoreDown

    def settle(self, *_):
        pass


def server(brains=None, limiter=None, find=None, health=None):
    brains = brains or {"one": says("Hello"), "two": says("Backup")}
    rows = Rows()
    app = create_server(
        [ai(name.title()) for name in brains], lambda a: brains[a.id], rows, limiter or TokensPerMinute(),
        find or (lambda key: TEAM if key == "good" else None), health or (lambda: {"redis": True, "postgres": True}),
    )  # fmt: skip
    http = TestClient(app, headers={"authorization": "Bearer good"}, raise_server_exceptions=False)
    return http, rows


def test_an_answer_and_its_usage_row():
    http, rows = server()
    reply = http.post("/v1/chat/completions", json=ASK)
    assert reply.json()["choices"][0]["message"]["content"] == "Hello"
    assert rows[0].app == "design" and rows[0].outcome == "ok" and "private-words" not in repr(rows[0])


@pytest.mark.parametrize("header", ["", "Bearer wrong", "Bearer ", "Basic good"])
def test_no_key_no_answer(header):
    http, rows = server()
    assert http.post("/v1/chat/completions", json=ASK, headers={"authorization": header}).status_code == 401
    assert http.get("/v1/models", headers={"authorization": header}).status_code == 401
    assert rows == []


def test_it_has_no_chat_screens_or_settings():
    http, _ = server()
    for path in ("/", "/api/state", "/api/ais", "/docs", "/openapi.json"):
        assert http.get(path).status_code == 404


def test_a_refused_key_is_not_tried_again():
    brains = {"one": FakeAI(ProviderError(Reason.KEY)), "two": says("Backup")}
    http, _ = server(brains)
    for _ in range(2):
        assert http.post("/v1/chat/completions", json=ASK).headers["x-gateway-ai"] == "two"
    assert len(brains["one"].calls) == 1


def test_without_the_limit_store_nobody_is_answered():
    http, rows = server(limiter=Broken())
    reply = http.post("/v1/chat/completions", json=ASK)
    assert reply.status_code == 503 and reply.headers["retry-after"] == "5" and rows == []


def test_without_the_database_the_reply_is_clear():
    def find(key):
        raise psycopg.OperationalError("secret address")

    reply = server(find=find)[0].post("/v1/chat/completions", json=ASK)
    assert reply.status_code == 503 and "secret address" not in reply.text


def test_health():
    assert server()[0].get("/health").status_code == 200
    sick = server(health=lambda: {"redis": False, "postgres": True})[0].get("/health")
    assert sick.status_code == 503 and sick.json()["redis"] is False


def test_ais_come_from_the_environment():
    env = {"AI_ORDER": "ollama, gemini", "GEMINI_API_KEY": "k", "GEMINI_MODEL": "m", "PAID_KEYS": "gemini"}
    first, second = ais_from_environment(env)
    assert (first.id, second.id, second.model, second.free_plan) == ("ollama", "gemini", "m", False)
    assert [a.id for a in ais_from_environment({})] == ["ollama"]  # no key, so Gemini is left out
    with pytest.raises(SystemExit):
        ais_from_environment({"AI_ORDER": "gemini"})
    with pytest.raises(SystemExit):
        ais_from_environment({"AI_ORDER": "gemnii"})


# With real databases


@pytest.fixture
def limiter():
    if not os.environ.get("TEST_REDIS"):
        pytest.skip("needs TEST_REDIS")
    return RedisTokensPerMinute(redis.Redis.from_url(os.environ["TEST_REDIS"]))


@pytest.fixture
def db():
    if not os.environ.get("TEST_POSTGRES"):
        pytest.skip("needs TEST_POSTGRES")
    db = Postgres(os.environ["TEST_POSTGRES"])
    db.make_tables()
    return db


def test_redis_hold_and_settle(limiter):
    team = uuid.uuid4().hex
    hold = limiter.hold(team, 100, 100)
    with pytest.raises(LimitFull) as full:
        limiter.hold(team, 1, 100)
    assert 55 < full.value.seconds <= 60
    limiter.settle(hold, 30)
    limiter.settle(limiter.hold(team, 70, 100), 0)  # it failed, so everything comes back
    limiter.hold(team, 70, 100)
    with pytest.raises(LimitFull) as never:
        limiter.hold(team, 101, 100)
    assert never.value.seconds is None
    limiter.hold(uuid.uuid4().hex, 100, 100)  # another team has its own limit


def test_redis_gives_room_back_after_a_minute(limiter, monkeypatch):
    monkeypatch.setattr("server.redis_limit.MINUTE_MS", 300)
    team = uuid.uuid4().hex
    old = limiter.hold(team, 100, 100)
    time.sleep(0.35)
    limiter.hold(team, 60, 100)
    limiter.settle(old, 100)  # too late to change anything
    limiter.hold(team, 40, 100)


def test_two_copies_and_100_requests_at_once_stay_inside_one_limit(limiter):
    other_copy = RedisTokensPerMinute(redis.Redis.from_url(os.environ["TEST_REDIS"]))
    team = uuid.uuid4().hex

    def ask(n):
        try:
            return bool((limiter if n % 2 else other_copy).hold(team, 10, 70))
        except LimitFull:
            return False

    with ThreadPoolExecutor(50) as pool:
        assert sum(pool.map(ask, range(100))) == 7


def test_redis_is_away():
    gone = RedisTokensPerMinute(redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2))
    with pytest.raises(LimitStoreDown):
        gone.hold("t", 1, 10)


def test_team_keys(db):
    teams, name = TeamKeys(db), f"team-{uuid.uuid4().hex}"
    key = teams.create(name, 500)
    assert teams.find(key)["name"] == name and teams.find("gw-wrong") is None
    assert key not in str(db.run("SELECT * FROM teams"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        teams.create(name, 500)
    assert teams.remove(name) and not teams.remove(name)
    assert TeamKeys(db).find(key) is None


def test_usage_rows_survive_a_broken_connection(db):
    name = uuid.uuid4().hex
    usage = PostgresUsage(db)
    usage.add(Record(app=name, outcome="ok", input_tokens=1, output_tokens=2, backup=True))
    db._db.close()  # the database restarts
    usage.add(Record(app=name, outcome="failed", reason=Reason.LIMIT))
    usage.close()
    rows = db.run("SELECT * FROM usage WHERE app = %s ORDER BY id", (name,))
    assert [(r["outcome"], r["output_tokens"], r["backup"], r["reason"]) for r in rows] == [
        ("ok", 2, 1, None), ("failed", None, 0, "limit"),
    ]  # fmt: skip
