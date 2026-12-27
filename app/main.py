"""The web endpoints behind the app window. Only this computer can reach them (see security.py)."""

import json
import time
import uuid
import webbrowser
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import __version__, computer, explain, updates
from app.app_keys import USUAL_LIMIT
from app.catalog import KINDS
from app.core import Core, Refused
from app.errors import ProviderError, Reason
from app.keys import BadKey
from app.openai_api import openai_api
from app.privacy.hide import hide
from app.providers.base import Message
from app.providers.ollama import Ollama
from app.router import Broke, Failed, Finished, Said, Started, Waiting
from app.saved import answers
from app.security import LocalOnly

WEB = Path(__file__).parent.parent / "web" / "dist"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    about: dict = {}


class ChatRequest(BaseModel):
    chat_id: str | None = Field(None, max_length=64)
    messages: list[ChatMessage] = Field(min_length=1)
    ask_ai: str | None = None
    fresh: bool = False  # Retry and Ask again: never use a saved answer


class NewAI(BaseModel):
    kind: str
    key: str | None = None
    model: str | None = None


class ChangeAI(BaseModel):
    paused: bool | None = None
    free_plan: bool | None = None
    model: str | None = None


class Order(BaseModel):
    ids: list[str]


class ChangeSettings(BaseModel):
    theme: Literal["system", "light", "dark"] | None = None
    save_chats: bool | None = None
    hide_private: bool | None = None
    reuse_answers: bool | None = None
    daily_limit: int | None = Field(None, ge=1)


class Download(BaseModel):
    model: str


class NewApp(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    tokens_per_minute: int = Field(USUAL_LIMIT, ge=1, le=100_000_000)


class ChangeApp(BaseModel):
    tokens_per_minute: int = Field(ge=1, le=100_000_000)


class Link(BaseModel):
    url: str = Field(max_length=4000)


def problem(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": {"message": message}}, status)


def newly_hidden(sent: list[Message], chat: list[ChatMessage]) -> list[dict]:
    """What was hidden this time. Details that the user was already told about are left out."""
    told = {h.get("text") for m in chat for h in m.about.get("hidden") or []}
    return [{"text": h.text, "label": h.label} for h in hide(sent)[1] if h.text not in told]


def ndjson(events) -> StreamingResponse:
    async def body():
        async with aclosing(events) as feed:
            async for event in feed:
                yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(body(), media_type="application/x-ndjson")


def create_app(core: Core, token: str, port: int) -> FastAPI:
    ollama_started = []

    @asynccontextmanager
    async def life(_):
        yield
        await core.close()
        for process in ollama_started:  # stop only the Ollama that we started
            process.terminate()

    app = FastAPI(title="LLM Gateway", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
    app.state.core = core
    app.state.focus = lambda: None
    ollama = Ollama(core._local)

    @app.exception_handler(Refused)
    @app.exception_handler(BadKey)
    async def refused(_: Request, error: Exception):
        return problem(str(error))

    @app.exception_handler(RequestValidationError)
    async def wrong_shape(_: Request, error: RequestValidationError):
        # FastAPI's own reply repeats what was sent, and that could be a key or a message.
        return problem("The app sent something it should not have. Close it and open it again.", 422)

    @app.get("/health")
    async def health():
        return {"app": "llm-gateway", "version": __version__}

    @app.post("/focus")
    async def focus():
        """The user opened the app a second time, so bring the first window to the front."""
        app.state.focus()
        return {"ok": True}

    # Start-up

    @app.get("/api/state")
    async def state():
        kinds = [
            {
                "id": k.id, "name": k.name, "maker": k.maker, "needs_key": k.needs_key,
                "key_page": k.key_page, "steps": k.steps, "good_to_know": k.good_to_know,
            }
            for k in KINDS.values()
        ]  # fmt: skip
        return {
            "version": __version__, "ais": core.cards(), "kinds": kinds,
            "settings": core.settings.all(),
        }  # fmt: skip

    @app.post("/api/open")
    async def open_link(link: Link):
        """Open in the normal browser. Only web pages: other kinds of links could start programs."""
        if not link.url.lower().startswith(("https://", "http://")):
            return problem("Only web links can be opened.")
        webbrowser.open(link.url)
        return {"ok": True}

    # My AIs

    @app.get("/api/ais")
    async def cards():
        return core.cards()

    @app.post("/api/ais")
    async def add(new: NewAI):
        result = await core.add(new.kind, new.key, new.model)
        return {**result, "ais": core.cards()}

    @app.put("/api/ais/order")
    async def reorder(order: Order):
        core.ais.reorder(order.ids)
        return core.cards()

    @app.patch("/api/ais/{ai_id}")
    async def change(ai_id: str, new: ChangeAI):
        if new.model:
            await core.choose_model(ai_id, new.model)
        values = new.model_dump(exclude_none=True, exclude={"model"})
        core.ais.change(ai_id, **values)
        return core.cards()

    @app.post("/api/ais/{ai_id}/test")
    async def test(ai_id: str):
        began = time.monotonic()
        result = await core.test(ai_id)
        return {**result, "seconds": round(time.monotonic() - began, 1), "ais": core.cards()}

    @app.get("/api/ais/{ai_id}/models")
    async def models(ai_id: str):
        return await core.models(ai_id)

    @app.delete("/api/ais/{ai_id}")
    async def remove(ai_id: str):
        core.remove(ai_id)
        return core.cards()

    # The AI on this computer

    @app.get("/api/ollama")
    async def ollama_facts():
        try:
            installed = [m.id for m in await ollama.models()]
            names = {m["name"].removesuffix(":latest") for m in await ollama.installed()}
            running = True
        except ProviderError:
            installed, names, running = [], set(), False
        memory, disk = computer.memory_gb(), computer.free_disk_gb()
        return {
            "found": running or computer.ollama_program() is not None, "running": running,
            "installed": installed, "memory_gb": round(memory, 1), "free_gb": round(disk, 1),
            "similar": {"model": answers.MODEL, "ready": answers.MODEL in names},
            "choices": computer.choices(memory, disk),
        }  # fmt: skip

    @app.post("/api/ollama/start")
    async def ollama_start():
        process = computer.start_ollama()
        if not process:
            return problem("Ollama is not installed yet.")
        ollama_started.append(process)
        return {"ok": True}

    @app.post("/api/ollama/download")
    async def ollama_download(wanted: Download):
        if wanted.model not in {answers.MODEL, *(m.id for m in computer.LOCAL_MODELS)}:
            return problem("This app cannot download that model.")

        async def events():
            try:
                async for step in ollama.download(wanted.model):
                    yield {"type": "progress", **step}
                yield {"type": "done"}
            except ProviderError as error:
                offline = error.reason is Reason.NETWORK
                text = "Ollama is closed. Open it and try again." if offline else (
                    "The download stopped. Check your internet and try again. It continues from where it was."
                )  # fmt: skip
                yield {"type": "failed", "message": text}

        return ndjson(events())

    # Chat

    @app.post("/api/chat")
    async def chat(request: ChatRequest):
        return ndjson(answer(request))

    async def answer(request: ChatRequest):
        chat_id = request.chat_id or uuid.uuid4().hex
        keep = core.settings.get("save_chats")
        if keep:
            core.chats.save(chat_id, [m.model_dump() for m in request.messages])
        yield {"type": "chat", "chat_id": chat_id, "saved": keep}
        previous = next(
            (m.about.get("ai_id") for m in reversed(request.messages) if m.role == "assistant"), None
        )
        first = request.messages[0]
        if len(request.messages) == 1 and first.role == "user" and not request.fresh and not request.ask_ai:
            if saved := await core.saved_answer(first.content, chat_id):
                keys = ("ai_id", "ai_name", "model", "at", "hidden")
                about = {k: saved.about[k] for k in keys if k in saved.about} | {"saved": True}
                yield {"type": "started", **about}
                yield {"type": "said", "text": saved.text}
                yield {"type": "finished", "message": None}
                if keep:
                    answer = {"role": "assistant", "content": saved.text, "about": about | {"state": "done"}}
                    core.chats.add_answer(chat_id, 1, answer)
                return
        said, about = [], {"state": "stopped", "at": round(time.time())}
        messages = [Message(m.role, m.content) for m in request.messages if m.content]
        events = core.answer(messages, previous_ai=previous, only_ai=request.ask_ai)
        try:
            async with aclosing(events) as feed:
                async for event in feed:
                    match event:
                        case Waiting(ai):
                            yield {"type": "waiting", "name": ai.name}
                        case Started(ai, note):
                            about |= {"ai_id": ai.id, "ai_name": ai.name, "model": ai.model, "note": note}
                            if core.hides_from(ai):
                                about["hidden"] = newly_hidden(messages, request.messages)
                            yield {"type": "started", **about}
                        case Said(text):
                            said.append(text)
                            yield {"type": "said", "text": text}
                        case Broke(message):
                            about |= {"state": "broke", "message": message}
                            yield {"type": "broke", "message": message}
                        case Finished():
                            about |= {"state": "done", "message": event.cut_short}
                            yield {"type": "finished", "message": event.cut_short}
                        case Failed():
                            longer = event.longer_ai
                            yield {
                                "type": "failed", "message": event.message,
                                "ask_ai": {"id": longer.id, "name": longer.name} if longer else None,
                            }  # fmt: skip
        finally:  # also runs when the user presses Stop or closes the window
            if keep and said:
                answer = {"role": "assistant", "content": "".join(said), "about": about}
                core.chats.add_answer(chat_id, len(request.messages), answer)

    @app.get("/api/chats")
    async def chats(search: str = ""):
        return core.chats.find(search)

    @app.get("/api/chats/{chat_id}")
    async def one_chat(chat_id: str):
        messages = core.chats.messages(chat_id)
        return problem("This chat was deleted.", 404) if messages is None else messages

    @app.delete("/api/chats/{chat_id}")
    async def delete_chat(chat_id: str):
        core.chats.delete(chat_id)
        return {"ok": True}

    # Connect other apps

    @app.get("/api/apps")
    async def apps():
        return {"address": f"http://127.0.0.1:{port}/v1", "apps": core.apps.all()}

    @app.post("/api/apps")
    async def new_app(new: NewApp):
        _, key = core.apps.create(new.name.strip() or "App", new.tokens_per_minute)
        return {"key": key, "apps": core.apps.all()}

    @app.patch("/api/apps/{app_id}")
    async def change_app(app_id: str, new: ChangeApp):
        core.apps.set_limit(app_id, new.tokens_per_minute)
        return core.apps.all()

    @app.delete("/api/apps/{app_id}")
    async def delete_app(app_id: str):
        core.apps.delete(app_id)
        return core.apps.all()

    app.include_router(openai_api(core.apps.find, core.answer, core.ais.all))

    # Usage

    @app.get("/api/usage")
    async def usage(days: int = Query(7, ge=1, le=366)):
        rows = [
            {**row, "why": explain.reason_alone(row["reason"]) if row["reason"] else None}
            for row in core.usage.recent(50)
        ]
        return {**core.usage.summary(days), "recent": rows}

    # Settings and my data

    @app.patch("/api/settings")
    async def settings(new: ChangeSettings):
        for name in new.model_fields_set:
            core.settings.set(name, getattr(new, name))
        return core.settings.all()

    @app.post("/api/updates")
    async def check_updates():
        return await updates.check(core._online)

    @app.post("/api/export")
    async def export():
        folder = Path.home() / "Downloads"
        folder.mkdir(exist_ok=True)
        path = folder / f"LLM Gateway data {time.strftime('%Y-%m-%d %H%M%S')}.json"
        path.write_text(json.dumps(core.export(), ensure_ascii=False, indent=2), encoding="utf-8")
        return {"path": str(path)}

    @app.delete("/api/data")
    async def delete_data():
        core.delete_everything()
        return {"ok": True}

    # The screens. Any other address under /api or /v1 is a mistake, not a page.

    @app.get("/{path:path}", include_in_schema=False)
    async def screen(path: str):
        if path.startswith(("api/", "v1/")):
            return problem("There is nothing at this address.", 404)
        file = (WEB / path).resolve()
        if path and file.is_file() and file.is_relative_to(WEB.resolve()):
            return FileResponse(file)
        if (WEB / "index.html").is_file():
            return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
        return problem("The screens are not built yet. Run: cd web, then npm run build", 404)

    app.add_middleware(LocalOnly, port=port, token=token)
    return app
