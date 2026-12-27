"""Any AI that speaks the OpenAI chat format. Gemini does too, at its own address."""

import json
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing

import httpx

from app.errors import ProviderError, Reason
from app.providers.base import Chunk, End, Message, Model, Text, Thinking
from app.providers.http import get_json, lines
from app.providers.read_error import read_error


class OpenAIFormat:
    first_word_seconds = 30

    def __init__(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        key: str,
        list_models: "Callable[[httpx.AsyncClient, str], object] | None" = None,
    ):
        self._client = client
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {key}"}
        self._key = key
        self._list_models = list_models

    async def stream(
        self, messages: list[Message], model: str, max_tokens: int | None = None
    ) -> AsyncIterator[Chunk]:
        body = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if max_tokens:
            body["max_tokens"] = max_tokens
        used: dict = {}
        finish = None
        url = f"{self._base}/chat/completions"
        async with aclosing(lines(self._client, url, body, self._headers)) as feed:
            async for line in feed:
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                piece = _parse(data)
                if piece.get("error"):
                    raise _error_inside_stream(piece)
                used = piece.get("usage") or used
                for choice in piece.get("choices") or []:
                    delta = choice.get("delta") or {}
                    finish = choice.get("finish_reason") or finish
                    if delta.get("content"):
                        yield Text(delta["content"])
                    elif delta.get("reasoning") or delta.get("reasoning_content"):
                        yield Thinking()
        if finish is None:  # the line went quiet before the AI said it was done
            raise ProviderError(Reason.DOWN)
        yield End(used.get("prompt_tokens"), _output(used), cut_short=finish == "length")

    async def models(self) -> list[Model]:
        if self._list_models:
            return await self._list_models(self._client, self._key)
        data = await get_json(self._client, f"{self._base}/models", self._headers)
        return [
            Model(m["id"], m.get("context_window") or m.get("context_length"))
            for m in data.get("data", [])
        ]


def _output(used: dict) -> int | None:
    """Hidden "thinking" is also paid for. Gemini leaves it out of completion_tokens but not out of the total."""
    out, total, prompt = (used.get(k) for k in ("completion_tokens", "total_tokens", "prompt_tokens"))
    if out is None or total is None or prompt is None:
        return out
    return max(out, total - prompt)


def _parse(data: str) -> dict:
    try:
        piece = json.loads(data)
    except ValueError:
        raise ProviderError(Reason.DOWN) from None
    if isinstance(piece, list):
        piece = piece[0] if piece else {}
    return piece if isinstance(piece, dict) else {}


def _error_inside_stream(piece: dict) -> ProviderError:
    error = piece["error"]
    code = error.get("code") if isinstance(error, dict) else None
    status = code if isinstance(code, int) and code >= 400 else 500
    return read_error(status, {}, json.dumps(piece))
