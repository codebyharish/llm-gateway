"""The whole app through its web endpoints, with pretend AIs behind it."""

import json

import pytest
from fastapi.testclient import TestClient

from app.core import Core
from app.db import Database
from app.errors import ProviderError, Reason
from app.main import create_app
from tests.fakes import FakeAI, MemoryKeys, says

TOKEN, PORT, HOME = "test-token", 8765, "http://127.0.0.1:8765"
KEY = "test-key-abcdefgh-9876"


class World:
    def __init__(self, path):
        self.path = path
        self.keys = MemoryKeys()
        self.brains = {"gemini": says("Hello ", "from Gemini"), "ollama": says("Hello from Ollama")}
        self.core = Core(Database(path), self.keys, lambda kind, key: self.brains[kind])
        self.http = TestClient(create_app(self.core, TOKEN, PORT), base_url=HOME, headers={"x-app-token": TOKEN})

    def add_both(self):
        assert self.http.post("/api/ais", json={"kind": "gemini", "key": KEY}).status_code == 200
        assert self.http.post("/api/ais", json={"kind": "ollama"}).status_code == 200

    def chat(self, *texts, chat_id=None, **more):
        messages = [t if isinstance(t, dict) else {"role": "user", "content": t} for t in texts]
        reply = self.http.post("/api/chat", json={"messages": messages, "chat_id": chat_id, **more})
        return [json.loads(line) for line in reply.text.splitlines()]


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path / "data.db")
    with w.http:
        yield w
    w.core.db.close()


def said(events):
    return "".join(e["text"] for e in events if e["type"] == "said")


def started_event(events):
    return next(e for e in events if e["type"] == "started")


def note(events):
    return next(e["note"] for e in events if e["type"] == "started")


# Safety: who may use the app


def test_a_wrong_host_is_refused(world):
    assert world.http.get("/api/state", headers={"host": "evil.com"}).status_code == 403
    assert world.http.get("/", headers={"host": "evil.com:8765"}).status_code == 403


@pytest.mark.parametrize("origin", ["https://evil.com", "null", "http://127.0.0.1:9999", ""])
def test_websites_are_refused(world, origin):
    for path in ("/api/state", "/health", "/v1/models"):
        assert world.http.get(path, headers={"origin": origin}).status_code == 403


def test_our_own_window_is_allowed(world):
    assert world.http.get("/api/state", headers={"origin": HOME}).status_code == 200


@pytest.mark.parametrize("token", ["", "wrong", "tést"])
def test_the_token_is_needed(world, token):
    headers = {"x-app-token": token.encode()}
    assert world.http.get("/api/state", headers=headers).status_code == 401


def test_the_page_may_only_run_our_own_code(world):
    rules = world.http.get("/health").headers["content-security-policy"]
    assert "script-src 'self';" in rules and "frame-ancestors 'none'" in rules


def test_files_outside_the_screens_folder_are_not_served(world):
    for path in ("/..%2f..%2fCLAUDE.md", "/%2e%2e/%2e%2e/.env", "/..%5c..%5c.env"):
        assert "API_KEY" not in world.http.get(path).text


@pytest.mark.parametrize("url", ["file:///C:/Windows/System32/calc.exe", "calc.exe", "javascript:alert(1)", "ms-settings:"])
def test_only_web_links_are_opened(world, url, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    assert world.http.post("/api/open", json={"url": url}).status_code == 400
    world.http.post("/api/open", json={"url": "https://example.com"})
    assert opened == ["https://example.com"]


# Safety: keys


def test_a_key_is_never_shown_again_or_written_to_the_database(world):
    world.add_both()
    world.chat("hi")
    replies = [world.http.get(p).text for p in ("/api/state", "/api/ais", "/api/chats")]
    assert all(KEY not in r for r in replies)
    assert world.http.get("/api/ais").json()[0]["last_four"] == "9876"
    assert KEY not in json.dumps(world.core.export())
    files = b"".join(f.read_bytes() for f in world.path.parent.iterdir())
    assert KEY.encode() not in files


def test_a_wrong_request_does_not_repeat_the_key(world):
    reply = world.http.post("/api/ais", json={"kind": ["x"], "key": KEY})
    assert reply.status_code == 422 and KEY not in reply.text


def test_a_refused_key_is_not_saved(world):
    world.brains["gemini"] = FakeAI(ProviderError(Reason.KEY))
    reply = world.http.post("/api/ais", json={"kind": "gemini", "key": KEY})
    assert reply.json()["error"]["message"] == "This key was refused. Check that you copied all of it."
    assert world.keys.keys == {} and world.core.ais.all() == []


def test_a_busy_ai_is_saved_with_a_warning(world):
    world.brains["gemini"] = FakeAI(ProviderError(Reason.DOWN))
    reply = world.http.post("/api/ais", json={"kind": "gemini", "key": KEY}).json()
    assert "not working right now" in reply["warning"]
    assert reply["ais"][0]["status"] == "resting"


def test_removing_an_ai_removes_its_key(world):
    world.add_both()
    assert [a["id"] for a in world.http.delete("/api/ais/gemini").json()] == ["ollama"]
    assert world.keys.keys == {}


# My AIs


def test_a_refused_key_shows_a_key_problem_until_a_new_key_is_added(world):
    world.add_both()
    world.brains["gemini"] = FakeAI(ProviderError(Reason.KEY))
    assert note(world.chat("hi")) == "Gemini's key was refused, so this computer answered."
    assert world.http.get("/api/ais").json()[0]["status"] == "key_problem"
    world.brains["gemini"] = says("back")
    world.http.post("/api/ais", json={"kind": "gemini", "key": KEY})
    cards = world.http.get("/api/ais").json()
    assert (cards[0]["id"], cards[0]["status"]) == ("gemini", "ready")  # and it kept its first place


def test_change_the_order(world):
    world.add_both()
    world.http.put("/api/ais/order", json={"ids": ["ollama", "gemini"]})
    assert said(world.chat("hi")) == "Hello from Ollama"


# Chat


def test_pausing_the_first_ai_in_the_middle_of_a_chat(world):
    world.add_both()
    first = world.chat("hi", chat_id="c1")
    assert said(first) == "Hello from Gemini" and note(first) is None
    world.http.patch("/api/ais/gemini", json={"paused": True})
    history = world.http.get("/api/chats/c1").json()
    second = world.chat(*history, "again", chat_id="c1")
    assert said(second) == "Hello from Ollama"
    assert note(second) == "Gemini is paused, so this computer answered."
    assert [m.content for m in world.brains["ollama"].calls[-1]] == ["hi", "Hello from Gemini", "again"]


def test_chats_can_be_found_and_deleted(world):
    world.add_both()
    world.chat("Tell me about 100% juice", chat_id="a")
    world.chat("Something else", chat_id="b")
    find = lambda q: [c["id"] for c in world.http.get("/api/chats", params={"search": q}).json()]  # noqa: E731
    assert find("") == ["b", "a"] and find("juice") == ["a"] and find("100%") == ["a"] and find("0_%") == []
    world.http.delete("/api/chats/a")
    assert find("") == ["b"]
    assert world.http.get("/api/chats/a").status_code == 404


def test_a_retry_replaces_the_old_answer(world):
    world.add_both()
    world.chat("hi", chat_id="a")
    world.chat("hi", chat_id="a")
    assert len(world.http.get("/api/chats/a").json()) == 2


def test_a_broken_answer_is_kept_and_marked(world):
    world.add_both()
    world.brains["gemini"] = FakeAI("Half", ProviderError(Reason.NETWORK))
    events = world.chat("hi", chat_id="a")
    assert events[-1]["type"] == "broke"
    saved = world.http.get("/api/chats/a").json()[-1]
    assert saved["content"] == "Half" and saved["about"]["state"] == "broke"


def test_nothing_is_saved_when_saving_is_off(world):
    world.add_both()
    world.http.patch("/api/settings", json={"save_chats": False})
    world.chat("a private thing")
    assert world.http.get("/api/chats").json() == []
    assert b"a private thing" not in b"".join(f.read_bytes() for f in world.path.parent.iterdir())


# My data


def test_delete_all_my_data(world):
    world.add_both()
    world.chat("my-secret-words", chat_id="a")
    world.http.patch("/api/settings", json={"theme": "dark"})
    assert world.http.delete("/api/data").status_code == 200
    state = world.http.get("/api/state").json()
    assert state["ais"] == [] and state["settings"]["theme"] == "system"
    assert world.keys.keys == {} and world.http.get("/api/chats").json() == []
    assert b"my-secret-words" not in b"".join(f.read_bytes() for f in world.path.parent.iterdir())
