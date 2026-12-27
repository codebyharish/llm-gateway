"""A quick guess of how many tokens a text uses. Only for estimates: the AI reports the real number."""

from app.providers.base import Message


def count_text(text: str) -> int:
    # About 4 English letters make a token. Tamil, Hindi and emoji use more bytes, and more tokens too.
    return -(-len(text.encode("utf-8")) // 4)


def count_messages(messages: list[Message]) -> int:
    return sum(count_text(m.content) + 4 for m in messages)
