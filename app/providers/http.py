"""Opens a streaming request and turns every network problem into one of our reasons."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from app.errors import ProviderError, Reason
from app.providers.read_error import read_error


@asynccontextmanager
async def network_errors():
    try:
        yield
    except httpx.TimeoutException:
        raise ProviderError(Reason.TIMEOUT) from None
    except (httpx.TransportError, httpx.InvalidURL):
        raise ProviderError(Reason.NETWORK) from None


async def lines(client: httpx.AsyncClient, url: str, body: dict, headers: dict) -> AsyncIterator[str]:
    async with network_errors():
        async with client.stream("POST", url, json=body, headers=headers) as reply:
            if reply.status_code != 200:
                raise read_error(reply.status_code, reply.headers, await reply.aread())
            async for line in reply.aiter_lines():
                if line.strip():
                    yield line


async def get_json(client: httpx.AsyncClient, url: str, headers: dict, params: dict | None = None):
    async with network_errors():
        reply = await client.get(url, headers=headers, params=params)
        if reply.status_code != 200:
            raise read_error(reply.status_code, reply.headers, reply.content)
        try:
            return reply.json()
        except ValueError:
            raise ProviderError(Reason.DOWN) from None
