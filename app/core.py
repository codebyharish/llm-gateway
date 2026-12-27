"""Puts the parts together. The desktop app and the server version both start from here."""

import asyncio
import ssl
import time
from collections.abc import Callable
from functools import cache

import httpx

from app import catalog, explain, prices
from app.ai_store import AIStore
from app.app_keys import AppKeys
from app.chats import Chats
from app.cooldown import Cooldowns
from app.db import Database
from app.errors import ProviderError, Reason
from app.keys import KeyStore, last_four, tidy_key
from app.limits.daily import TokensPerDay
from app.limits.guard import answer_within_limits
from app.limits.hold_settle import TokensPerMinute
from app.privacy.hide import HidingProvider
from app.providers.base import Message, Provider, Text
from app.providers.ollama import Ollama
from app.router import AI, Gateway
from app.saved import answers
from app.saved.answers import Embed, Saved, SavedAnswers
from app.settings import Settings
from app.usage import Record, SqliteUsage

Connect = Callable[[str, str | None], Provider]


@cache
def _certificates() -> ssl.SSLContext:
    return httpx.create_ssl_context()  # slow to load, so only once


class Refused(Exception):
    """The user asked for something that cannot be done. The message is safe to show."""

    def __init__(self, message: str, reason: Reason | None = None):
        super().__init__(message)
        self.reason = reason


class Core:
    def __init__(self, db: Database, keys: KeyStore, connect: Connect | None = None, embed: Embed | None = None):
        self.db = db
        self.keys = keys
        self.ais = AIStore(db)
        self.chats = Chats(db)
        self.settings = Settings(db)
        self.usage = SqliteUsage(db)
        self.cooldowns = Cooldowns()
        self.apps = AppKeys(db)
        self.per_minute = TokensPerMinute()
        self.per_day = TokensPerDay(self.usage.tokens_since)
        limits = httpx.Timeout(60, connect=10)
        self._online = httpx.AsyncClient(timeout=limits, verify=_certificates())
        # trust_env=False: never send local messages through a company or college proxy.
        # It is plain http on this computer, so there are no certificates to check.
        self._local = httpx.AsyncClient(
            timeout=httpx.Timeout(300, connect=3), trust_env=False, verify=False
        )
        self._connect = connect or (
            lambda kind, key: catalog.connect(kind, key, self._online, self._local)
        )
        ollama = Ollama(self._local)
        self.saved = SavedAnswers(db, embed or (lambda text: ollama.embed(answers.MODEL, text)))
        self.gateway = Gateway(
            ais=self.ais.all,
            connect=self.connect,
            usage=self.usage,
            cooldowns=self.cooldowns,
            key_refused=lambda ai_id: self.ais.change(ai_id, key_problem=True),
            price=prices.cost,
        )

    async def close(self) -> None:
        await self._online.aclose()
        await self._local.aclose()

    def connect(self, ai: AI) -> Provider:
        key = self.keys.get(ai.kind)
        if catalog.KINDS[ai.kind].needs_key and not key:
            raise ProviderError(Reason.KEY)
        provider = self._connect(ai.kind, key)
        return HidingProvider(provider) if self.hides_from(ai) else provider

    def hides_from(self, ai: AI) -> bool:
        return self.settings.get("hide_private") and catalog.leaves_this_computer(ai.kind, ai.model)

    def answer(self, messages: list[Message], *, app: dict | None = None, **more):
        """The one way in for every question, from our own window (app=None) and from other apps."""
        day = self.settings.get("daily_limit")
        return answer_within_limits(
            self.gateway,
            self.usage,
            messages,
            app=app["name"] if app else "chat",
            app_id=app["id"] if app else None,
            per_minute=(self.per_minute, app["tokens_per_minute"]) if app else None,
            per_day=(self.per_day, day) if day else None,
            **more,
        )

    async def saved_answer(self, question: str, chat_id: str) -> Saved | None:
        if not self.settings.get("reuse_answers"):
            return None
        began = time.monotonic()
        saved = await self.saved.find(question, chat_id)
        if saved:
            took = round((time.monotonic() - began) * 1000)
            name, model = saved.about.get("ai_name"), saved.about.get("model")
            self.usage.add(Record(
                app="chat", outcome="ok", ai_name=name, model=model, cost=0.0, saved_answer=True,
                first_word_ms=took, total_ms=took,
            ))  # fmt: skip
        return saved

    # My AIs

    def cards(self) -> list[dict]:
        cards = []
        for ai in self.ais.all():
            kind = catalog.KINDS[ai.kind]
            rest = self.cooldowns.resting(ai.id)
            status, seconds, why = "ready", None, None
            if ai.paused:
                status = "paused"
            elif ai.key_problem:
                status, why = "key_problem", "This key was refused. Check that you copied all of it."
            elif rest:
                status, seconds = "resting", round(self.cooldowns.seconds_left(rest))
                why = explain.why(ai.name, rest.reason) + "."
            cards.append(
                {
                    "id": ai.id, "name": ai.name, "maker": kind.maker, "model": ai.model,
                    "needs_key": kind.needs_key, "free_plan": ai.free_plan,
                    "last_four": last_four(self.keys.get(ai.kind)) if kind.needs_key else None,
                    "status": status, "seconds_left": seconds, "why": why,
                }
            )  # fmt: skip
        return cards

    async def add(self, kind_id: str, key: str | None = None, model: str | None = None) -> dict:
        """Test with a real call first, and save only if the key is good."""
        kind = catalog.KINDS.get(kind_id)
        if not kind:
            raise Refused("This app does not know that AI.")
        clean = tidy_key(key or "") if kind.needs_key else None
        provider = self._connect(kind_id, clean)
        try:
            models = await provider.models()
        except ProviderError as error:
            raise Refused(self._advice(kind.name, error), error.reason) from None
        if not models:
            raise Refused("Ollama has no models yet. Download one first.")
        by_id = {m.id: m for m in models}
        chosen = by_id.get(model or "") or by_id.get(kind.default_model) or models[0]
        warning = await self._try(kind_id, kind.name, provider, chosen.id)
        if clean:
            self.keys.set(kind_id, clean)
        self.ais.add(kind_id, chosen.id, chosen.context)
        return {"warning": warning}

    async def test(self, ai_id: str) -> dict:
        ai = self._ai(ai_id)
        try:
            warning = await self._try(ai.id, ai.name, self.connect(ai), ai.model)
        except (ProviderError, Refused) as problem:
            if problem.reason is Reason.KEY:
                self.ais.change(ai_id, key_problem=True)
            if isinstance(problem, Refused):
                raise
            raise Refused(self._advice(ai.name, problem), problem.reason) from None
        self.ais.change(ai_id, key_problem=False)
        return {"warning": warning}

    async def _try(self, ai_id: str, name: str, provider: Provider, model: str) -> str | None:
        """One short real message. A busy AI is only a warning, because its key can still be good."""
        chunks = provider.stream([Message("user", "Reply with the word: ready")], model)
        try:
            async with asyncio.timeout(provider.first_word_seconds):
                async for chunk in chunks:
                    if isinstance(chunk, Text) and chunk.text:
                        break
            self.cooldowns.worked(ai_id)
            return None
        except (TimeoutError, ProviderError) as problem:
            error = problem if isinstance(problem, ProviderError) else ProviderError(Reason.TIMEOUT)
            if error.reason not in (Reason.DOWN, Reason.LIMIT, Reason.TIMEOUT) or ai_id == "ollama":
                raise Refused(self._advice(name, error), error.reason) from None
            self.cooldowns.failed(ai_id, error)
            return explain.why(name, error.reason) + ". The key is fine, so try again in a minute."
        finally:
            await chunks.aclose()

    async def models(self, ai_id: str) -> list[dict]:
        ai = self._ai(ai_id)
        try:
            found = await self.connect(ai).models()
        except ProviderError as error:
            raise Refused(self._advice(ai.name, error), error.reason) from None
        return [{"id": m.id, "context": m.context} for m in found]

    async def choose_model(self, ai_id: str, model: str) -> None:
        found = {m["id"]: m for m in await self.models(ai_id)}
        if model not in found:
            raise Refused("That model is not available any more. Choose another one.")
        self.ais.change(ai_id, model=model, context=found[model]["context"])
        self.cooldowns.worked(ai_id)  # each model has its own limit

    def remove(self, ai_id: str) -> None:
        self.keys.delete(ai_id)  # the key first: if this fails, the card stays and the user can retry
        self.ais.remove(ai_id)
        self.cooldowns.worked(ai_id)

    def _ai(self, ai_id: str) -> AI:
        ai = self.ais.get(ai_id)
        if not ai:
            raise Refused("That AI is not in your list any more.")
        return ai

    @staticmethod
    def _advice(name: str, error: ProviderError) -> str:
        if name == "This computer" and error.reason is Reason.DOWN:
            return "Ollama is closed. Open Ollama, then try again."
        return {
            Reason.KEY: "This key was refused. Check that you copied all of it.",
            Reason.CREDIT: f"{name} says this account is out of credit. Add credit on its website.",
            Reason.NETWORK: f"Could not reach {name}. Check your internet connection.",
            Reason.MODEL: "This model is not available. Choose another one.",
        }.get(error.reason, explain.why(name, error.reason) + ". Try again in a minute.")

    # My data

    def export(self) -> dict:
        """Everything we have saved, except keys."""
        return {
            "chats": [{**c, "messages": self.chats.messages(c["id"])} for c in self.chats.find()],
            "usage": self.db.all("SELECT * FROM usage ORDER BY at"),
            "settings": self.settings.all(),
            "ais": [{"name": a.name, "model": a.model} for a in self.ais.all()],
        }

    def delete_everything(self) -> None:
        for kind in catalog.KINDS.values():
            if kind.needs_key:
                self.keys.delete(kind.id)
        tables = [r["name"] for r in self.db.all(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]  # fmt: skip
        with self.db.together():
            for table in tables:
                self.db.run(f"DELETE FROM {table}")
        self.db.tidy()
        self.cooldowns = self.gateway.cooldowns = Cooldowns()
