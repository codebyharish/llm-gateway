"""The door for other apps: the same address shape as OpenAI's, so most tools already know how to use it.

It only does text chat. Pictures are refused, and `tools` (letting the AI press buttons) is ignored.
"""

import json
import time
import uuid
from collections.abc import Callable
from contextlib import aclosing

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app.errors import Reason
from app.providers.base import Message
from app.router import AI, Broke, Failed, Finished, Said, Started

AUTO = "auto"  # the model name that means "use my order"

_STATUS = {
    Reason.OWN_LIMIT: (429, "rate_limit_error"),
    Reason.LIMIT: (429, "rate_limit_error"),
    Reason.TOO_LONG: (400, "invalid_request_error"),
    Reason.BAD_REQUEST: (400, "invalid_request_error"),
}


class Question(BaseModel):
    model: str = AUTO
    messages: list[dict] = Field(min_length=1)
    stream: bool = False
    stream_options: dict | None = None
    max_tokens: int | None = Field(None, ge=1)
    max_completion_tokens: int | None = Field(None, ge=1)


class NotText(ValueError):
    pass


def read_messages(raw: list[dict]) -> list[Message]:
    messages = []
    for m in raw:
        content = m.get("content") or ""
        if isinstance(content, list):
            if any(not isinstance(p, dict) or p.get("type") != "text" for p in content):
                raise NotText("This gateway reads only text, not pictures or files.")
            content = "\n".join(str(p.get("text", "")) for p in content)
        role = {"developer": "system", "system": "system", "assistant": "assistant"}.get(m.get("role"), "user")
        if content:
            messages.append(Message(role, str(content)))
    if not messages:
        raise NotText("There is no text in this request.")
    return messages


def refuse(status: int, message: str, kind: str, retry_after: float | None = None) -> JSONResponse:
    headers = {"Retry-After": str(max(1, round(retry_after)))} if retry_after else None
    error = {"message": message, "type": kind, "param": None, "code": None}
    return JSONResponse({"error": error}, status, headers)


def openai_api(find_app: Callable, answer: Callable, ais: Callable[[], list[AI]]) -> APIRouter:
    api = APIRouter(prefix="/v1")

    def who(request: Request) -> dict | None:
        kind, _, key = request.headers.get("authorization", "").partition(" ")
        return find_app(key.strip()) if kind.lower() == "bearer" and key.strip() else None

    no_key = "This gateway key is not known. Make one in LLM Gateway, under Connect other apps."

    @api.get("/models")
    async def models(request: Request):
        if not who(request):
            return refuse(401, no_key, "authentication_error")
        names = [AUTO] + [a.id for a in ais() if not a.paused]
        return {"object": "list", "data": [
            {"id": n, "object": "model", "created": 0, "owned_by": "llm-gateway"} for n in names
        ]}  # fmt: skip

    @api.post("/chat/completions")
    async def chat(request: Request):
        app = who(request)
        if not app:
            return refuse(401, no_key, "authentication_error")
        try:
            question = Question.model_validate_json(await request.body())
            messages = read_messages(question.messages)
        except NotText as error:
            return refuse(400, str(error), "invalid_request_error")
        except ValidationError as error:  # say which part is wrong, but never repeat what was in it
            where = ", ".join(".".join(map(str, e["loc"])) or "body" for e in error.errors())
            return refuse(400, f"Please check this part of the request: {where}", "invalid_request_error")
        only = None if question.model == AUTO else question.model
        if only and only not in {a.id for a in ais()}:
            names = ", ".join([AUTO, *(a.id for a in ais())])
            return refuse(404, f"There is no model with this name here. Use one of: {names}", "invalid_request_error")

        length = question.max_completion_tokens or question.max_tokens
        events = answer(messages, app=app, only_ai=only, max_tokens=length)
        # Wait for the first word before replying, so that a failure can still have the right error number.
        async for event in events:
            if isinstance(event, Failed):
                status, kind = _STATUS.get(event.reason, (503, "service_unavailable"))
                return refuse(status, event.message, kind, event.retry_after)
            if isinstance(event, Started):
                break
            if await request.is_disconnected():
                await events.aclose()
                return refuse(499, "The app went away.", "cancelled")
        else:
            return refuse(503, "No answer came. Try again.", "service_unavailable")

        reply = {"id": f"chatcmpl-{uuid.uuid4().hex}", "created": int(time.time()), "model": event.ai.model}
        headers = {"x-gateway-ai": event.ai.id}
        if question.stream:
            usage = bool((question.stream_options or {}).get("include_usage"))
            return StreamingResponse(_stream(events, reply, usage), media_type="text/event-stream", headers=headers)

        text, end = [], None
        async with aclosing(events) as feed:
            async for event in feed:
                if isinstance(event, Said):
                    text.append(event.text)
                    if await request.is_disconnected():
                        return refuse(499, "The app went away.", "cancelled")
                elif isinstance(event, Broke):
                    return refuse(502, event.message, "api_error")
                elif isinstance(event, Finished):
                    end = event
        choice = {"index": 0, "message": {"role": "assistant", "content": "".join(text)}, "finish_reason": _why(end)}
        body = {**reply, "object": "chat.completion", "choices": [choice], "usage": _usage(end)}
        return JSONResponse(body, headers=headers)

    return api


def _why(end: Finished) -> str:
    return "length" if end.cut_short else "stop"


def _usage(end: Finished) -> dict:
    total = end.input_tokens + end.output_tokens
    return {"prompt_tokens": end.input_tokens, "completion_tokens": end.output_tokens, "total_tokens": total}


async def _stream(events, reply: dict, include_usage: bool):
    def piece(choices: list, **more) -> str:
        body = {**reply, "object": "chat.completion.chunk", "choices": choices, **more}
        return f"data: {json.dumps(body, ensure_ascii=False)}\n\n"

    def say(delta: dict, finish: str | None = None) -> str:
        return piece([{"index": 0, "delta": delta, "finish_reason": finish}])

    async with aclosing(events) as feed:
        yield say({"role": "assistant", "content": ""})
        async for event in feed:
            if isinstance(event, Said):
                yield say({"content": event.text})
            elif isinstance(event, Broke):  # no "stop" and no [DONE], so the app knows it is not complete
                error = {"message": event.message, "type": "api_error"}
                yield f"data: {json.dumps({'error': error})}\n\n"
                return
            elif isinstance(event, Finished):
                yield say({}, _why(event))
                if include_usage:
                    yield piece([], usage=_usage(event))
                yield "data: [DONE]\n\n"
