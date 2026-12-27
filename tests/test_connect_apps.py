"""Other apps using the gateway, and the limits around them."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.errors import ProviderError, Reason
from app.limits import LimitFull
from app.providers.base import End, Message
from app.router import Said
from tests.fakes import FakeAI, says
from tests.test_app import KEY, World, world  # noqa: F401


def connect(world, limit=20_000, name="Editor"):
    key = world.http.post("/api/apps", json={"name": name, "tokens_per_minute": limit}).json()["key"]
    return {"authorization": f"Bearer {key}", "x-app-token": ""}


def ask(world, headers, text="hi", **more):
    body = {"model": "auto", "messages": [{"role": "user", "content": text}], **more}
    return world.http.post("/v1/chat/completions", headers=headers, json=body)


# Keys


def test_an_app_needs_a_key(world):
    world.add_both()
    for auth in ({}, {"authorization": "Bearer gw-wrong"}, {"authorization": "Bearer "}, {"authorization": "Basic x"}):
        assert ask(world, auth).status_code == 401
        assert world.http.get("/v1/models", headers=auth).status_code == 401
    # Our own window's token does not open this door either.
    assert ask(world, {"x-app-token": "test-token"}).status_code == 401


def test_the_key_is_shown_once_and_only_its_hash_is_saved(world):
    key = world.http.post("/api/apps", json={"name": "Editor"}).json()["key"]
    listed = world.http.get("/api/apps").text
    assert key not in listed and key[-4:] in listed and "hash" not in listed
    assert key.encode() not in b"".join(f.read_bytes() for f in world.path.parent.iterdir())
    assert key not in json.dumps(world.core.export())


def test_a_deleted_key_stops_working(world):
    world.add_both()
    headers = connect(world)
    assert ask(world, headers).status_code == 200
    world.http.delete(f"/api/apps/{world.http.get('/api/apps').json()['apps'][0]['id']}")
    assert ask(world, headers).status_code == 401


# Answers in the OpenAI format


def test_a_normal_answer(world):
    world.add_both()
    reply = ask(world, connect(world)).json()
    assert reply["choices"][0]["message"] == {"role": "assistant", "content": "Hello from Gemini"}
    assert reply["choices"][0]["finish_reason"] == "stop"
    assert reply["usage"] == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    row = world.core.usage.recent()[0]
    assert (row["app"], row["outcome"]) == ("Editor", "ok")


def test_a_streamed_answer(world):
    world.add_both()
    text = ask(world, connect(world), stream=True, stream_options={"include_usage": True}).text
    lines = [line[6:] for line in text.splitlines() if line]
    pieces = [json.loads(x) for x in lines[:-1]]
    assert lines[-1] == "[DONE]" and pieces[-1]["usage"]["total_tokens"] == 15
    said = "".join(p["choices"][0]["delta"].get("content", "") for p in pieces if p["choices"])
    assert said == "Hello from Gemini"


def test_it_switches_for_other_apps_too(world):
    world.add_both()
    world.brains["gemini"] = FakeAI(ProviderError(Reason.LIMIT))
    reply = ask(world, connect(world))
    assert reply.headers["x-gateway-ai"] == "ollama" and reply.status_code == 200


def test_a_broken_stream_does_not_look_complete(world):
    world.add_both()
    world.brains["gemini"] = FakeAI("Half", ProviderError(Reason.NETWORK))
    text = ask(world, connect(world), stream=True).text
    assert "[DONE]" not in text and '"error"' in text
    assert ask(world, connect(world, name="b")).status_code == 502


def test_clear_errors(world):
    world.add_both()
    headers = connect(world)
    assert ask(world, headers, model="gpt-9").status_code == 404
    picture = [{"type": "image_url", "image_url": {"url": "x"}}]
    assert "only text" in ask(world, headers, text=picture).json()["error"]["message"]
    bad = world.http.post("/v1/chat/completions", headers=headers, content=b'{"messages": "my secret text"}')
    assert bad.status_code == 400 and "secret" not in bad.text
    parts = [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]
    assert ask(world, headers, text=parts).status_code == 200


def test_all_ais_resting_gives_429_and_a_time(world):
    world.add_both()
    for name in ("gemini", "ollama"):
        world.brains[name] = FakeAI(ProviderError(Reason.LIMIT, retry_after=30))
    reply = ask(world, connect(world))
    assert reply.status_code == 429 and 25 <= int(reply.headers["retry-after"]) <= 30


# Limits


def test_the_limit_stops_an_app_and_says_when_to_come_back(world):
    world.add_both()
    world.brains["gemini"] = says("x", tokens=(10, 990))
    headers = connect(world, limit=1100)
    assert ask(world, headers, max_tokens=1000).status_code == 200
    reply = ask(world, headers, max_tokens=1000)
    assert reply.status_code == 429 and 50 <= int(reply.headers["retry-after"]) <= 60
    assert "Editor reached the tokens-per-minute limit" in reply.json()["error"]["message"]
    assert world.core.usage.recent()[0]["reason"] == "own_limit"


def test_it_settles_to_the_real_number(world):
    world.add_both()  # each answer really uses 15 tokens
    headers = connect(world, limit=1100)
    assert [ask(world, headers, max_tokens=1000).status_code for _ in range(3)] == [200] * 3


@pytest.mark.parametrize("script", [(ProviderError(Reason.BAD_REQUEST),), (End(1, 0),)])
def test_a_failure_gives_the_tokens_back(world, script):
    world.add_both()
    headers = connect(world, limit=1100)
    world.brains["gemini"] = world.brains["ollama"] = FakeAI(*script)
    for _ in range(3):
        assert ask(world, headers, max_tokens=1000).status_code != 429


@pytest.mark.anyio
async def test_a_stopped_request_gives_back_what_was_not_used(world):
    world.add_both()
    world.brains["gemini"] = FakeAI("one ", "two ", 5, "three")
    app = {"id": "a", "name": "Editor", "tokens_per_minute": 1000}
    answer = world.core.answer([Message("user", "hi")], app=app, max_tokens=900)
    async for event in answer:
        if isinstance(event, Said):
            break
    with pytest.raises(LimitFull):
        world.core.per_minute.hold("a", 900, 1000)  # still held while the answer is coming
    await answer.aclose()
    assert world.core.per_minute.hold("a", 900, 1000)


def test_the_answer_can_never_be_longer_than_the_room(world):
    world.add_both()
    seen = []
    brain = world.brains["gemini"]
    original = brain.stream
    brain.stream = lambda messages, model, max_tokens=None: seen.append(max_tokens) or original(messages, model)
    ask(world, connect(world, limit=500))
    assert seen[0] < 500


def test_a_message_bigger_than_the_limit_is_explained(world):
    world.add_both()
    reply = ask(world, connect(world, limit=50), text="word " * 200)
    assert reply.status_code == 429 and "bigger than" in reply.json()["error"]["message"]


def test_20_requests_at_once_stay_inside_the_limit(world):
    world.add_both()
    world.brains["gemini"] = FakeAI("x", 0.3, End(20, 180))  # slow enough that all 20 overlap
    headers = connect(world, limit=1000)
    with ThreadPoolExecutor(20) as pool:
        replies = list(pool.map(lambda _: ask(world, headers, max_tokens=180).status_code, range(20)))
    good = replies.count(200)
    assert set(replies) == {200, 429} and 1 <= good and good * 200 <= 1000
    assert world.core.usage.tokens_since(0) == good * 200


def test_the_daily_limit_covers_everything(world):
    world.add_both()
    world.brains["gemini"] = says("x", tokens=(10, 200))
    world.http.patch("/api/settings", json={"daily_limit": 250})
    assert world.chat("hi")[-1]["type"] == "finished"
    failed = world.chat("hi")[-1]
    assert failed["type"] == "failed" and "daily limit" in failed["message"]
    assert ask(world, connect(world)).status_code == 429
    world.http.patch("/api/settings", json={"daily_limit": None})
    assert world.chat("hi")[-1]["type"] == "finished"
