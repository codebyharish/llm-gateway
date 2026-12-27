"""Turns a provider's error reply into one of our reasons.

The number alone is not enough. Gemini reports a wrong key as 400, and OpenAI reports "no credit" as 429,
the same number it uses for "slow down". So we also read the error's type and words.
"""

import json
import re
import time
from collections.abc import Mapping
from email.utils import parsedate_to_datetime

from app.errors import ProviderError, Reason

_CREDIT = ("insufficient_quota", "insufficient credit", "credit balance", "out of credit",
           "billing_hard_limit", "requires more credits", "never purchased credits")  # fmt: skip
_KEY = ("api key", "api_key", "authentication", "unauthenticated")
_TOO_LONG = ("context_length", "context length", "context window", "maximum context", "too long",
             "too large", "exceeds the maximum number of tokens", "input token count")  # fmt: skip
_MODEL = ("model_not_found", "decommissioned", "no longer available", "not a valid model",
          "model not found", "does not exist")  # fmt: skip


def read_error(status: int, headers: Mapping[str, str], body: bytes | str) -> ProviderError:
    raw = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
    words = _words(raw)

    def says(options: tuple[str, ...]) -> bool:
        return any(o in words for o in options)

    if status == 402 or says(_CREDIT):
        return ProviderError(Reason.CREDIT)
    if status == 429:
        return ProviderError(Reason.LIMIT, _retry_after(headers, raw))
    if status in (401, 403) or (status == 400 and says(_KEY)):
        return ProviderError(Reason.KEY)
    if status == 413 or (status in (400, 422) and says(_TOO_LONG)):
        return ProviderError(Reason.TOO_LONG)
    if status == 404 or (status in (400, 410) and says(_MODEL)):
        return ProviderError(Reason.MODEL)
    if status in (408, 504):
        return ProviderError(Reason.TIMEOUT)
    if status >= 500 or status == 498:  # 498 is Groq's "no room right now"
        return ProviderError(Reason.DOWN, _retry_after(headers, raw))
    return ProviderError(Reason.BAD_REQUEST)


def _words(raw: str) -> str:
    """The error's message, type, code and status in small letters."""
    try:
        data = json.loads(raw)
    except ValueError:
        return raw[:2000].lower()
    if isinstance(data, list):  # Gemini wraps its error in a list
        data = data[0] if data else {}
    error = data.get("error", data) if isinstance(data, dict) else data
    if not isinstance(error, dict):
        return str(error).lower()
    return " ".join(str(error.get(k, "")) for k in ("message", "type", "code", "status")).lower()


def _retry_after(headers: Mapping[str, str], raw: str) -> float | None:
    value = headers.get("retry-after")
    if value:
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
            except ValueError:
                pass
    # Gemini puts the time inside the body, for example "retryDelay": "34s"
    found = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', raw)
    return float(found.group(1)) if found else None
