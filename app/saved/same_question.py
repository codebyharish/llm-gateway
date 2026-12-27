"""Would the saved answer of one question be right for another one?

Similar is not the same: "refund for order 12" and "refund for order 13" look almost equal to a computer. So the
similarity from the small AI model only suggests a question. This word check must also agree. It is strict on
purpose: asking an AI again costs a few seconds, but a wrong answer costs trust.
"""

import re

# Words that say "please explain" in many ways, but do not change what is asked.
_FILLER = frozenset(
    """a an the is are was were be do does did i we you me us my to of in on for with and by there it
    what which how can could should would will please tell show give help explain describe define mean meaning
    definition say about tips step way best good make get use using between it's what's""".split()
)
_CHANGES_WITH_TIME = re.compile(
    r"\b(today|tonight|tomorrow|yesterday|now|latest|current|currently|recent|recently|news|weather|"
    r"this (week|month|year)|what time|the time|random)\b",
    re.IGNORECASE,
)
_LONG = 300  # long questions often hold a pasted text, where one small change matters


def can_reuse(question: str) -> bool:
    """False if the right answer can be different tomorrow."""
    return not _CHANGES_WITH_TIME.search(question)


def can_compare(question: str) -> bool:
    """False for long texts and code. Those are reused only if they are exactly the same."""
    return len(question) <= _LONG and not re.search(r"[\n{}\[\]<>=`]", question)


def _root(word: str) -> str:
    """eggs and egg, installing and install. Rough, but both questions are treated in the same way."""
    if not word.isascii() or not word.isalpha():
        return word
    for ending in ("ing", "s", "e"):
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            word = word[: -len(ending)]
    return word


def _words(question: str) -> list[str]:
    words = (w.strip("?.,;:\"'()").lower() for w in question.split())
    return [_root(w) for w in words if w]


_FILLER_ROOTS = frozenset(_root(w) for w in _FILLER)


def same_question(a: str, b: str) -> bool:
    """The same important words in the same order. "Chennai to Delhi" is not "Delhi to Chennai"."""
    main_a = [w for w in _words(a) if w not in _FILLER_ROOTS]
    main_b = [w for w in _words(b) if w not in _FILLER_ROOTS]
    return bool(main_a) and main_a == main_b
