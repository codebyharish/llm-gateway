import sys
import uuid

import pytest

from app.keys import BadKey, EnvKeys, WindowsKeys, last_four, tidy_key


@pytest.mark.skipif(sys.platform != "win32", reason="Credential Manager is only on Windows")
def test_the_real_credential_manager():
    keys = WindowsKeys(service=f"LLMGateway-test-{uuid.uuid4().hex}")  # never touches the user's real keys
    try:
        assert keys.get("gemini") is None
        keys.set("gemini", "not-a-real-key-1234")
        assert keys.get("gemini") == "not-a-real-key-1234"
    finally:
        keys.delete("gemini")
    assert keys.get("gemini") is None
    keys.delete("gemini")  # deleting twice is fine


def test_env_keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "abc")
    assert EnvKeys().get("gemini") == "abc" and EnvKeys().get("groq") is None


def test_tidy_key():
    assert tidy_key('  "abcdefgh-12345678"\n') == "abcdefgh-12345678"


@pytest.mark.parametrize("text", ["", "   ", "short", "two words in here ok", "key-with-ümlaut-1234"])
def test_bad_keys_are_refused_without_repeating_them(text):
    with pytest.raises(BadKey) as caught:
        tidy_key(text)
    assert not text.strip() or text.strip() not in str(caught.value)


def test_last_four():
    assert last_four("abcdefgh1234") == "1234" and last_four(None) is None
