"""The gateway for a team: the same core as the app, without the screens."""

import os
import socket
from collections.abc import Callable
from contextlib import asynccontextmanager

import httpx
import psycopg
import redis
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import catalog, prices
from app.errors import ProviderError, Reason
from app.keys import EnvKeys, KeyStore
from app.limits import Limiter
from app.limits.guard import answer_within_limits
from app.openai_api import openai_api, refuse
from app.providers.base import Provider
from app.router import AI, Gateway
from app.usage import UsageStore
from server.postgres import Postgres, PostgresUsage, TeamKeys
from server.redis_limit import LimitStoreDown, RedisTokensPerMinute


def ais_from_environment(env=os.environ) -> list[AI]:
    """AI_ORDER=gemini,ollama says who is asked first. GEMINI_MODEL and so on choose another model."""
    ais, paid = [], env.get("PAID_KEYS", "").split(",")
    for name in filter(None, (n.strip() for n in env.get("AI_ORDER", "gemini,ollama").split(","))):
        kind = catalog.KINDS.get(name)
        if not kind:
            raise SystemExit(f"AI_ORDER has an AI that this gateway does not know: {name}")
        if kind.needs_key and not env.get(f"{name.upper()}_API_KEY"):
            print(f"{kind.name} is left out, because {name.upper()}_API_KEY is empty.", flush=True)
            continue
        model = env.get(f"{name.upper()}_MODEL") or kind.default_model
        ais.append(AI(name, name, kind.name, model, free_plan=kind.free_plan and name not in paid))
    if not ais:
        raise SystemExit("There is no AI to use. Set GEMINI_API_KEY, or put ollama in AI_ORDER.")
    return ais


def create_server(
    ais: list[AI],
    connect: Callable[[AI], Provider],
    usage: UsageStore,
    limiter: Limiter,
    find_team: Callable[[str], dict | None],
    health: Callable[[], dict[str, bool]],
    lifespan=None,
) -> FastAPI:
    app = FastAPI(title="LLM Gateway", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    refused: set[str] = set()  # AIs whose key was refused. A new key needs a restart anyway
    gateway = Gateway(
        ais=lambda: [a for a in ais if a.id not in refused] or ais,
        connect=connect, usage=usage, key_refused=refused.add, price=prices.cost,
    )  # fmt: skip

    def answer(messages, *, app: dict, **more):
        return answer_within_limits(
            gateway, usage, messages, app=app["name"], app_id=app["id"],
            per_minute=(limiter, app["tokens_per_minute"]), **more,
        )  # fmt: skip

    app.include_router(openai_api(find_team, answer, lambda: ais))

    @app.exception_handler(LimitStoreDown)
    @app.exception_handler(psycopg.OperationalError)
    async def store_down(_: Request, error: Exception):
        return refuse(503, "The gateway can't reach its own database. Try again in a minute.", "service_unavailable", 5)

    @app.get("/health")
    def is_healthy():
        parts = health()
        return JSONResponse({"copy": socket.gethostname(), **parts}, 200 if all(parts.values()) else 503)

    return app


def from_environment() -> FastAPI:
    db, health_db = Postgres(), Postgres()
    db.make_tables()
    store = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2, socket_connect_timeout=2)
    usage, keys = PostgresUsage(Postgres()), EnvKeys()
    online = httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10))
    local = httpx.AsyncClient(timeout=httpx.Timeout(300, connect=3), trust_env=False)

    def health() -> dict[str, bool]:
        parts = {"redis": True, "postgres": True}
        try:
            store.ping()
        except redis.RedisError:
            parts["redis"] = False
        try:
            health_db.run("SELECT 1")
        except psycopg.Error:
            parts["postgres"] = False
        return parts

    @asynccontextmanager
    async def lifespan(_):
        yield  # when it stops, the open answers have ended by now, so every usage row can be written
        usage.close()
        await online.aclose()
        await local.aclose()

    return create_server(
        ais_from_environment(), connector(keys, online, local), usage, RedisTokensPerMinute(store),
        TeamKeys(db).find, health, lifespan,
    )  # fmt: skip


def connector(keys: KeyStore, online: httpx.AsyncClient, local: httpx.AsyncClient) -> Callable[[AI], Provider]:
    def connect(ai: AI) -> Provider:
        key = keys.get(ai.kind)
        if catalog.KINDS[ai.kind].needs_key and not key:
            raise ProviderError(Reason.KEY)
        return catalog.connect(ai.kind, key, online, local, os.environ.get("OLLAMA_ADDRESS"))

    return connect
