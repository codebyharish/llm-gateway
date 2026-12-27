import pytest

from app.errors import ProviderError, Reason
from app.saved.same_question import can_compare, can_reuse, same_question
from tests.test_app import World, said, started_event, world  # noqa: F401


@pytest.mark.parametrize("a, b", [
    ("What is recursion?", "explain recursion"),
    ("How do I boil an egg?", "What is the best way to boil eggs"),
    ("Installing Python on Windows", "How do I install Python on Windows?"),
])  # fmt: skip
def test_the_same_question_in_other_words(a, b):
    assert same_question(a, b)


@pytest.mark.parametrize("a, b", [
    ("refund for order 12", "refund for order 13"),
    ("Flights from Chennai to Delhi", "Flights from Delhi to Chennai"),
    ("Did India beat Pakistan?", "Did Pakistan beat India?"),
    ("Is it safe to eat this?", "Is it not safe to eat this?"),
    ("What is C?", "What is C++?"),
    ("What is 5?", "What is 5!"),
    ("Explain recursion", "Explain recursion to a child"),
    ("When did the war end?", "Why did the war end?"),
    ("தமிழ் கவிதை", "தமிழ் கதை"),
    ("What is it?", "What is this about?"),
])  # fmt: skip
def test_close_but_different(a, b):
    assert not same_question(a, b)


def test_questions_that_go_out_of_date():
    assert not can_reuse("What is the weather in Chennai?") and not can_reuse("Who is the current PM?")
    assert can_reuse("What is snow?")  # "now" inside a word is fine


def test_code_and_long_texts_are_never_compared():
    assert not can_compare("Fix this:\nprint(1)") and not can_compare("x" * 400)


# Through the whole app. The pretend embedding says every question is similar, the hardest case.


@pytest.fixture
def reuse(world):
    world.add_both()
    world.core.saved._embed = every_question_is_similar
    world.http.patch("/api/settings", json={"reuse_answers": True})
    world.brains["gemini"].calls.clear()
    return world


async def every_question_is_similar(text):
    return [1.0, 0.0]


async def no_ollama(text):
    raise ProviderError(Reason.NETWORK)


def times_asked(world):
    return len(world.brains["gemini"].calls)


def test_off_by_default(world):
    world.add_both()
    before = times_asked(world)
    world.chat("What is recursion?", chat_id="a")
    world.chat("What is recursion?", chat_id="b")
    assert times_asked(world) == before + 2


def test_a_repeated_question_uses_the_saved_answer(reuse):
    first = reuse.chat("What is recursion?", chat_id="a")
    second = reuse.chat("Explain recursion", chat_id="b")
    assert times_asked(reuse) == 1 and said(second) == said(first)
    about = started_event(second)
    assert about["saved"] is True and about["ai_name"] == "Gemini" and about["at"]
    row = reuse.http.get("/api/usage").json()["recent"][0]
    assert row["saved_answer"] == 1 and row["cost"] == 0 and row["output_tokens"] is None
    assert reuse.http.get("/api/chats/b").json()[1]["about"]["saved"] is True


def test_a_close_but_different_question_is_asked(reuse):
    reuse.chat("refund for order 12", chat_id="a")
    reuse.chat("refund for order 13", chat_id="b")
    assert times_asked(reuse) == 2


def test_ask_again_goes_to_the_ai(reuse):
    reuse.chat("What is recursion?", chat_id="a")
    assert "saved" not in started_event(reuse.chat("What is recursion?", chat_id="b", fresh=True))
    assert times_asked(reuse) == 2


def test_only_the_first_question_of_a_chat(reuse):
    reuse.chat("Why?", chat_id="a")
    reuse.chat("Hello", {"role": "assistant", "content": "Hi"}, "Why?", chat_id="b")
    assert times_asked(reuse) == 2


def test_without_ollama_only_exact_matches(reuse):
    reuse.core.saved._embed = no_ollama
    reuse.chat("What is recursion?", chat_id="a")
    reuse.chat("Explain recursion", chat_id="b")
    assert times_asked(reuse) == 2
    reuse.chat(" What is recursion? ", chat_id="c")
    assert times_asked(reuse) == 2


def test_an_unfinished_answer_is_not_reused(reuse):
    from tests.fakes import FakeAI

    reuse.brains["gemini"] = FakeAI("Half an ans", ProviderError(Reason.DOWN))
    reuse.chat("What is recursion?", chat_id="a")
    reuse.chat("What is recursion?", chat_id="b")
    assert times_asked(reuse) == 2


def test_a_deleted_chat_is_not_reused_and_leaves_nothing_behind(reuse):
    reuse.chat("What is recursion?", chat_id="a")
    reuse.http.delete("/api/chats/a")
    assert reuse.core.db.all("SELECT * FROM question_vectors") == []
    reuse.chat("What is recursion?", chat_id="b")
    assert times_asked(reuse) == 2
    reuse.http.delete("/api/data")
    assert reuse.core.db.all("SELECT * FROM question_vectors") == []


def test_nothing_new_is_kept_when_saving_is_off(reuse):
    reuse.http.patch("/api/settings", json={"save_chats": False})
    reuse.chat("What is recursion?", chat_id="a")
    reuse.chat("What is recursion?", chat_id="b")
    assert times_asked(reuse) == 2 and reuse.core.db.all("SELECT * FROM question_vectors") == []
