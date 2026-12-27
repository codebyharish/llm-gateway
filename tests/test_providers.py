import json

import httpx
import pytest

from app.errors import ProviderError, Reason
from app.providers import gemini
from app.providers.base import End, Message, Text, Thinking
from app.providers.ollama import Ollama
from app.providers.openai_format import OpenAIFormat

pytestmark = pytest.mark.anyio
HELLO = [Message("user", "hello")]


def client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def sse(*pieces):
    return "".join(f"data: {p if isinstance(p, str) else json.dumps(p)}\n\n" for p in pieces)


def piece(text=None, finish=None, usage=None, **delta):
    if text is not None:
        delta["content"] = text
    return {"choices": [{"delta": delta, "finish_reason": finish}], "usage": usage}


async def collect(provider, **more):
    return [c async for c in provider.stream(HELLO, "m", **more)]


# Gemini, and every other AI that uses the OpenAI format


async def test_reads_a_streamed_answer():
    seen = {}

    def reply(request):
        seen["url"], seen["key"] = str(request.url), request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        used = {"prompt_tokens": 7, "completion_tokens": 7, "total_tokens": 14}
        return httpx.Response(200, text=sse(piece("Hel"), piece("lo"), piece(finish="stop", usage=used), "[DONE]"))

    chunks = await collect(OpenAIFormat(client(reply), gemini.BASE_URL, "the-key"))
    assert chunks == [Text("Hel"), Text("lo"), End(7, 7)]
    assert "the-key" not in seen["url"] and seen["key"] == "Bearer the-key"
    assert seen["body"]["stream_options"] == {"include_usage": True}


async def test_hidden_thinking_is_counted_and_not_shown():
    used = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 115}
    text = sse(piece(reasoning="hmm"), piece("Hi"), piece(finish="stop", usage=used), "[DONE]")
    chunks = await collect(OpenAIFormat(client(lambda r: httpx.Response(200, text=text)), "http://x", "k"))
    assert chunks == [Thinking(), Text("Hi"), End(10, 105)]


async def test_length_limit_is_noticed():
    text = sse(piece("Hi"), piece(finish="length"), "[DONE]")
    chunks = await collect(OpenAIFormat(client(lambda r: httpx.Response(200, text=text)), "http://x", "k"))
    assert chunks[-1].cut_short


@pytest.mark.parametrize(
    "text, reason",
    [
        (sse(piece("Half")), Reason.DOWN),  # the line went quiet
        (sse(piece("Half"), {"error": {"code": 429, "message": "slow down"}}), Reason.LIMIT),
        ("data: {broken\n\n", Reason.DOWN),
    ],
)
async def test_a_broken_stream_is_an_error(text, reason):
    with pytest.raises(ProviderError) as caught:
        await collect(OpenAIFormat(client(lambda r: httpx.Response(200, text=text)), "http://x", "k"))
    assert caught.value.reason is reason


@pytest.mark.parametrize(
    "error, reason", [(httpx.ConnectError("x"), Reason.NETWORK), (httpx.ReadTimeout("x"), Reason.TIMEOUT)]
)
async def test_network_problems(error, reason):
    def reply(_):
        raise error

    with pytest.raises(ProviderError) as caught:
        await collect(OpenAIFormat(client(reply), "http://x", "k"))
    assert caught.value.reason is reason


async def test_gemini_lists_only_chat_models_and_keeps_the_key_out_of_the_address():
    def reply(request):
        assert "the-key" not in str(request.url) and request.headers["x-goog-api-key"] == "the-key"
        names = ["gemini-3.5-flash-lite", "gemini-3.8-flash-tts", "gemini-nano-banana-3", "lyria-4", "gemma-4-31b-it"]
        methods = ["generateContent"]
        return httpx.Response(200, json={"models": [
            {"name": f"models/{n}", "inputTokenLimit": 1048576, "supportedGenerationMethods": methods} for n in names
        ]})  # fmt: skip

    models = await OpenAIFormat(client(reply), gemini.BASE_URL, "the-key", gemini.list_models).models()
    assert [m.id for m in models] == ["gemini-3.5-flash-lite", "gemma-4-31b-it"]
    assert models[0].context == 1048576


# Ollama


def ollama(answer_lines, capabilities=("completion",), seen=None):
    def reply(request):
        if request.url.path == "/api/tags":
            details = {"context_length": 131072}
            model = {"name": "m:latest", "capabilities": list(capabilities), "details": details}
            return httpx.Response(200, json={"models": [model]})
        if seen is not None:
            seen.update(json.loads(request.content))
        return httpx.Response(200, text="".join(json.dumps(x) + "\n" for x in answer_lines))

    return Ollama(client(reply))


DONE = {"done": True, "done_reason": "stop", "prompt_eval_count": 11, "eval_count": 18, "message": {"content": ""}}


async def test_ollama_answers():
    seen = {}
    lines = [{"message": {"content": "Hi"}, "done": False}, DONE]
    assert await collect(ollama(lines, seen=seen)) == [Text("Hi"), End(11, 18)]
    assert seen["options"]["num_ctx"] == 8192 and "think" not in seen


async def test_ollama_keeps_thinking_apart():
    seen = {}
    lines = [{"message": {"thinking": "hmm", "content": ""}}, {"message": {"content": "Hi"}}, DONE]
    chunks = await collect(ollama(lines, ("completion", "thinking"), seen))
    assert chunks == [Thinking(), Text("Hi"), End(11, 18)] and seen["think"] is True


async def test_ollama_model_was_deleted():
    with pytest.raises(ProviderError) as caught:
        [c async for c in ollama([]).stream(HELLO, "other")]
    assert caught.value.reason is Reason.MODEL


async def test_ollama_closed_is_not_called_no_internet():
    def reply(_):
        raise httpx.ConnectError("refused")

    with pytest.raises(ProviderError) as caught:
        await Ollama(client(reply)).models()
    assert caught.value.reason is Reason.DOWN


async def test_ollama_hides_models_that_cannot_chat():
    assert await ollama([], ("embedding",)).models() == []


async def test_ollama_download_progress():
    steps = [{"status": "pulling manifest"}, {"status": "pulling", "total": 10, "completed": 4}, {"status": "success"}]
    assert [s async for s in ollama(steps).download("m")] == [{"done": 4, "total": 10}]
