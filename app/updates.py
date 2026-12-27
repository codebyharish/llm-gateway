"""Asks GitHub if there is a newer version. Runs only when the user presses "Check for updates"."""

import re

import httpx

from app import __version__
from app.errors import ProviderError
from app.providers.http import get_json

REPO = "codebyharish/llm-gateway"
PAGE = f"https://github.com/{REPO}/releases/latest"


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


async def check(client: httpx.AsyncClient, now: str = __version__) -> dict:
    try:
        latest = await get_json(client, f"https://api.github.com/repos/{REPO}/releases/latest", {})
        version = latest["tag_name"].lstrip("v")
    except (ProviderError, KeyError, AttributeError, TypeError):
        return {"state": "unknown", "message": "Could not ask GitHub for the newest version. Try again later."}
    if _numbers(version) > _numbers(now):
        return {"state": "new", "message": f"Version {version} is ready to download.", "page": PAGE}
    return {"state": "latest", "message": "You have the newest version."}
