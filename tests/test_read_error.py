"""Error replies copied from real calls or from each provider's own documents."""

import json
import time
from email.utils import formatdate

import pytest

from app.errors import Reason
from app.providers.read_error import read_error


def reason(status, body, headers=None):
    return read_error(status, headers or {}, json.dumps(body)).reason


GEMINI_BAD_KEY = [{"error": {"code": 400, "message": "Please pass a valid API key", "status": "INVALID_ARGUMENT"}}]
GEMINI_BUSY = [{"error": {"code": 503, "message": "This model is currently experiencing high demand.",
                          "status": "UNAVAILABLE"}}]  # fmt: skip
GEMINI_OLD_MODEL = [{"error": {"code": 404, "message": "This model is no longer available to new users.",
                               "status": "NOT_FOUND"}}]  # fmt: skip
GEMINI_LIMIT = [{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                           "message": "You exceeded your current quota, please check your plan and billing details.",
                           "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "34s"}]}}]  # fmt: skip


@pytest.mark.parametrize(
    "status, body, expected",
    [
        (400, GEMINI_BAD_KEY, Reason.KEY),  # a wrong key, reported as 400
        (503, GEMINI_BUSY, Reason.DOWN),
        (404, GEMINI_OLD_MODEL, Reason.MODEL),
        (429, GEMINI_LIMIT, Reason.LIMIT),
        (429, {"error": {"type": "insufficient_quota", "message": "You exceeded your current quota"}}, Reason.CREDIT),
        (400, {"error": {"message": "Your credit balance is too low"}}, Reason.CREDIT),  # reported as 400
        # Real replies from Groq and OpenRouter to a wrong key:
        (401, {"error": {"message": "Invalid API Key", "type": "invalid_request_error", "code": "invalid_api_key"}},
         Reason.KEY),
        (401, {"error": {"message": "Missing Authentication header", "code": 401}}, Reason.KEY),
        (402, {}, Reason.CREDIT),
        (401, {"error": {"message": "Invalid"}}, Reason.KEY),
        (400, {"error": {"code": "context_length_exceeded", "message": "..."}}, Reason.TOO_LONG),
        (413, {}, Reason.TOO_LONG),
        (400, {"error": {"code": "model_decommissioned", "message": "gone"}}, Reason.MODEL),
        (400, {"error": {"message": "messages must not be empty"}}, Reason.BAD_REQUEST),
        (404, {"error": "model 'nope' not found"}, Reason.MODEL),  # Ollama sends plain text
        (504, {}, Reason.TIMEOUT),
        (500, {}, Reason.DOWN),
    ],
)
def test_reads_the_words_and_not_only_the_number(status, body, expected):
    assert reason(status, body) is expected


def test_not_json_is_fine():
    assert read_error(502, {}, b"<html>Bad gateway</html>").reason is Reason.DOWN


def test_wait_time_from_header_body_and_date():
    assert read_error(429, {"retry-after": "2"}, "{}").retry_after == 2
    assert read_error(429, {}, json.dumps(GEMINI_LIMIT)).retry_after == 34
    later = formatdate(time.time() + 50, usegmt=True)
    assert 45 <= read_error(429, {"retry-after": later}, "{}").retry_after <= 51
    assert read_error(429, {"retry-after": "soon"}, "{}").retry_after is None


def test_the_error_never_carries_the_providers_words():
    error = read_error(400, {}, '{"error": {"message": "bad key sk-secret-123 in: my private message"}}')
    assert "secret" not in repr(error) + str(error) + repr(vars(error))
