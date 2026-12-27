"""Finds emails, Indian phone numbers and API keys in a text.

It uses patterns, so it is fast and runs on this computer, but it is not perfect. Run
`python -m tools.check_privacy` to see how often it is right, and what it misses.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Found:
    kind: str  # "key", "email" or "phone"
    start: int
    end: int


# Keys that can be recognised by how they start.
_KNOWN_KEY = re.compile(
    r"""(?<![A-Za-z0-9])(?:
        sk-[\w-]{16,}                     # OpenAI, Anthropic, OpenRouter
      | gsk_[A-Za-z0-9]{16,}              # Groq
      | AIza[\w-]{30,} | AQ\.[\w-]{20,}   # Google
      | gw-[\w-]{20,}                     # our own gateway keys
      | gh[pousr]_[A-Za-z0-9]{20,} | github_pat_\w{20,} | glpat-[\w-]{16,}
      | hf_[A-Za-z0-9]{20,} | xai-[\w-]{20,} | nvapi-[\w-]{20,}
      | (?:AKIA|ASIA)[A-Z0-9]{16}         # Amazon
      | xox[abeoprs]-[\w-]{10,}           # Slack
      | [srp]k_(?:live|test)_\w{10,}      # Stripe and Razorpay style
      | eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}   # a login token (JWT)
    )""",
    re.VERBOSE | re.ASCII,
)
_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL)
# Any long value that somebody calls a key, a token or a secret: api_key = "8f14e45f..."
_NAMED_KEY = re.compile(
    r"""(?:key|token|secret|password|bearer)["']?\s{0,5}(?:[:=]\s{0,5}|\s)["']?(?P<value>[\w+/=.-]{16,})""",
    re.IGNORECASE | re.ASCII,
)

_EMAIL = re.compile(r"(?<![\w.+%-])[\w.+%-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}", re.ASCII)
# The lengths are capped. Without that, a long pasted text could freeze the app.
_EMAIL_IN_WORDS = re.compile(
    r"(?<![\w.+-])[\w.+-]{1,64}\s{0,3}(?:\[at\]|\(at\)|\bat\b)\s{0,3}[\w-]{1,63}"
    r"(?:\s{0,3}(?:\[dot\]|\(dot\)|\bdot\b)\s{0,3}[a-z]{2,20}){1,4}",
    re.IGNORECASE | re.ASCII,
)

_COUNTRY = r"(?:(?:\+|00)?91[ .-]?|0)?"
_MOBILE = re.compile(rf"(?<![A-Za-z0-9_+.]){_COUNTRY}[6-9]\d{{9}}(?!\d)", re.ASCII)
_SPACED_MOBILE = re.compile(
    rf"(?<![A-Za-z0-9_+.])(?<!\d[ .-]){_COUNTRY}(?P<number>\(?[6-9](?:[ .()-]{{0,2}}\d){{9}})(?!\d)", re.ASCII
)
_LANDLINE = re.compile(
    r"(?<![A-Za-z0-9_+.])(?<!\d[ .-])(?:\+91[ -]?\(?0?|\(?0)\d{2,4}\)?[ -]\d{3,4}[ -]?\d{3,4}(?!\d)", re.ASCII
)
_TOLL_FREE = re.compile(r"(?<![A-Za-z0-9_+.])1800[ -]?\d{3}[ -]?\d{3,4}(?!\d)", re.ASCII)


def find(text: str) -> list[Found]:
    """Everything private in this text, in order, with no overlaps."""
    found: list[Found] = []
    taken = bytearray(len(text))  # 1 where a letter already belongs to something we found

    def add(kind: str, start: int, end: int) -> None:
        if not any(taken[start:end]):
            taken[start:end] = b"\1" * (end - start)
            found.append(Found(kind, start, end))

    # Keys first: a key can contain something that looks like a phone number or an email.
    for pattern in (_KEY_BLOCK, _KNOWN_KEY):
        for m in pattern.finditer(text):
            add("key", *m.span())
    for m in _NAMED_KEY.finditer(text):
        value = m["value"].rstrip(".")
        if re.search(r"\d", value) and re.search(r"[A-Za-z]", value):
            add("key", m.start("value"), m.start("value") + len(value))
    for pattern in (_EMAIL, _EMAIL_IN_WORDS):
        for m in pattern.finditer(text):
            if not m[0].startswith("git@"):  # an address for code, the same for everybody
                add("email", *m.span())
    for m in _MOBILE.finditer(text):
        add("phone", *m.span())
    for m in _SPACED_MOBILE.finditer(text):
        if _looks_dialled(m["number"]):
            add("phone", *m.span())
    for m in _LANDLINE.finditer(text):
        digits = re.sub(r"\D", "", m[0]).removeprefix("91").removeprefix("0")
        if len(digits) == 10:
            add("phone", *m.span())
    for m in _TOLL_FREE.finditer(text):
        add("phone", *m.span())
    return sorted(found, key=lambda f: f.start)


def _looks_dialled(number: str) -> bool:
    """98765 43210 is a phone number, but 6 7 8 9 10 11 12 and 9.876543210 are only numbers."""
    groups = [len(g) for g in re.findall(r"\d+", number)]
    if "." in number and groups[0] < 3:
        return False
    return min(groups) >= 2 or max(groups) == 1
