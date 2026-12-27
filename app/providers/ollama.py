"""AIs that run on this computer, through Ollama."""

import json
from collections.abc import AsyncIterator
from contextlib import aclosing

import httpx

from app.errors import ProviderError, Reason
from app.providers.base import Chunk, End, Message, Model, Text, Thinking
from app.providers.http import get_json, lines, network_errors
from app.providers.read_error import read_error

ADDRESS = "http://127.0.0.1:11434"

# How much of the chat the AI reads. Ollama's own default is 4096 on small graphics cards, and it silently
# forgets the start of longer chats. 8192 still fits in 4 GB, and we can tell the user when it is full.
CONTEXT = 8192


class Ollama:
    first_word_seconds = 180  # loading the model from disk can be slow the first time

    def __init__(self, client: httpx.AsyncClient, address: str = ADDRESS):
        self._client = client
        self._address = address

    async def stream(
        self, messages: list[Message], model: str, max_tokens: int | None = None
    ) -> AsyncIterator[Chunk]:
        info = await self._installed(model)
        options: dict = {"num_ctx": min(CONTEXT, _reads(info) or CONTEXT)}
        if max_tokens:
            options["num_predict"] = max_tokens
        body: dict = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "options": options,
        }
        if "thinking" in info.get("capabilities", []):
            # Asking for the thinking makes Ollama keep it apart. Otherwise some models mix it into the answer.
            body["think"] = True
        async with aclosing(lines(self._client, f"{self._address}/api/chat", body, {})) as feed:
            async for line in feed:
                piece = json.loads(line)
                if piece.get("error"):
                    raise read_error(500, {}, line)
                message = piece.get("message") or {}
                if message.get("content"):
                    yield Text(message["content"])
                elif message.get("thinking"):
                    yield Thinking()
                if piece.get("done"):
                    yield End(
                        piece.get("prompt_eval_count"),
                        piece.get("eval_count"),
                        cut_short=piece.get("done_reason") == "length",
                    )
                    return
        raise ProviderError(Reason.DOWN)

    async def _installed(self, model: str) -> dict:
        for m in await self.installed():
            if m["name"] in (model, f"{model}:latest"):
                return m
        raise ProviderError(Reason.MODEL)

    async def installed(self) -> list[dict]:
        try:
            data = await get_json(self._client, f"{self._address}/api/tags", {})
        except ProviderError as error:
            # Ollama is on this computer, so "no network" really means "Ollama is closed".
            raise ProviderError(Reason.DOWN if error.reason is Reason.NETWORK else error.reason) from None
        return data.get("models", [])

    async def models(self) -> list[Model]:
        return [
            Model(m["name"], min(CONTEXT, _reads(m) or CONTEXT))
            for m in await self.installed()
            if "completion" in m.get("capabilities", ["completion"])
        ]

    async def embed(self, model: str, text: str) -> list[float]:
        """The text as a list of numbers. Gives up quickly, because somebody is waiting for an answer."""
        wait = httpx.Timeout(5, connect=0.3)
        async with network_errors():
            reply = await self._client.post(
                f"{self._address}/api/embed", json={"model": model, "input": text}, timeout=wait
            )
            if reply.status_code != 200:
                raise read_error(reply.status_code, reply.headers, reply.content)
            try:
                return reply.json()["embeddings"][0]
            except (ValueError, KeyError, IndexError):
                raise ProviderError(Reason.DOWN) from None

    async def download(self, model: str) -> AsyncIterator[dict]:
        """Yields {"done": bytes, "total": bytes} while the model downloads."""
        body = {"model": model}
        async with aclosing(lines(self._client, f"{self._address}/api/pull", body, {})) as feed:
            async for line in feed:
                piece = json.loads(line)
                if piece.get("error"):
                    raise ProviderError(Reason.DOWN)
                if piece.get("total"):
                    yield {"done": piece.get("completed", 0), "total": piece["total"]}
                if piece.get("status") == "success":
                    return
        raise ProviderError(Reason.DOWN)


def _reads(model: dict) -> int | None:
    return (model.get("details") or {}).get("context_length")
