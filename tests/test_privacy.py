import time

import pytest

from app.privacy.find import find
from app.privacy.hide import hide
from app.providers.base import Message
from tests.test_app import World, world  # noqa: F401

SECRET = "sk-proj-abcDEF1234567890ghiJKL"


def details(text):
    return [(f.kind, text[f.start : f.end]) for f in find(text)]


def test_finds_each_kind():
    text = f"Mail asha@example.com, call +91 98765 43210, key {SECRET}."
    assert details(text) == [("email", "asha@example.com"), ("phone", "+91 98765 43210"), ("key", SECRET)]


@pytest.mark.parametrize("text", [
    "1 2 3 4 5 6 7 8 9 10", "6 7 8 9 10 11 12", "9.876543210", "4111 1111 1111 1111", "1766842800000",
    "git@github.com", "api_key = 'YOUR_API_KEY'", "550e8400-e29b-41d4-a716-446655440000", "",
])  # fmt: skip
def test_ordinary_text_is_left_alone(text):
    assert details(text) == []


def test_a_key_with_an_email_shape_is_one_key():
    assert [k for k, _ in details("https://ghp_A1b2C3d4E5f6G7h8I9j0K1l2@github.com/me")] == ["key"]


@pytest.mark.parametrize("unit", [
    "a", " ", "9", "9 ", "a@", "a.b-", "key ", "key: ", "x@a.", "a at b dot ", "eyJ", "-----BEGIN PRIVATE KEY-----",
    "9876543210 ", "a@b.com ", "sk-", "0 ", "+91 ", "(",
])  # fmt: skip
def test_strange_long_text_does_not_freeze_the_app(unit):
    for start in ("", "key ", "a@"):
        began = time.perf_counter()
        find(start + (unit * 100_000)[:20_000])
        assert time.perf_counter() - began < 0.5


def test_the_same_detail_keeps_its_label():
    sent, hidden = hide([
        Message("user", "I am a@x.com, my friend is b@x.com"),
        Message("assistant", "Hello a@x.com"),
        Message("user", "Write to b@x.com"),
    ])  # fmt: skip
    assert [m.content for m in sent] == ["I am [email 1], my friend is [email 2]", "Hello [email 1]", "Write to [email 2]"]
    assert [(h.text, h.label) for h in hidden] == [("a@x.com", "[email 1]"), ("b@x.com", "[email 2]")]


def seen_by(world, name):
    return [m.content for m in world.brains[name].calls[-1]]


def started(events):
    return next(e for e in events if e["type"] == "started")


def test_off_until_the_user_wants_it(world):
    world.add_both()
    assert "hidden" not in started(world.chat("I am a@x.com"))
    assert seen_by(world, "gemini") == ["I am a@x.com"]


def test_an_online_ai_never_sees_it_and_the_user_is_told(world):
    world.add_both()
    world.http.patch("/api/settings", json={"hide_private": True})
    first = started(world.chat("I am a@x.com", chat_id="c"))
    assert seen_by(world, "gemini") == ["I am [email 1]"]
    assert first["hidden"] == [{"text": "a@x.com", "label": "[email 1]"}]
    # The next message says only what is new, but the old detail stays hidden.
    answer = {"role": "assistant", "content": "Hi", "about": first}
    second = started(world.chat("I am a@x.com", answer, "Call 9876543210"))
    assert seen_by(world, "gemini") == ["I am [email 1]", "Hi", "Call [phone 1]"]
    assert [h["label"] for h in second["hidden"]] == ["[phone 1]"]


def test_the_ai_on_this_computer_gets_the_real_text(world):
    world.add_both()
    world.http.patch("/api/settings", json={"hide_private": True})
    world.http.patch("/api/ais/gemini", json={"paused": True})
    assert "hidden" not in started(world.chat("I am a@x.com"))
    assert seen_by(world, "ollama") == ["I am a@x.com"]


def test_a_cloud_model_in_ollama_is_an_online_ai(world):
    world.add_both()
    world.http.patch("/api/settings", json={"hide_private": True})
    world.core.ais.change("ollama", model="gpt-oss:120b-cloud")
    world.http.patch("/api/ais/gemini", json={"paused": True})
    world.chat("I am a@x.com")
    assert seen_by(world, "ollama") == ["I am [email 1]"]


def test_connected_apps_are_covered_too(world):
    world.add_both()
    world.http.patch("/api/settings", json={"hide_private": True})
    key = world.http.post("/api/apps", json={"name": "Editor"}).json()["key"]
    body = {"messages": [{"role": "user", "content": "I am a@x.com"}]}
    headers = {"authorization": f"Bearer {key}", "x-app-token": ""}
    assert world.http.post("/v1/chat/completions", json=body, headers=headers).status_code == 200
    assert seen_by(world, "gemini") == ["I am [email 1]"]
