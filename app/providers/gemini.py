"""Google Gemini's model list. Chatting itself uses the OpenAI format (see openai_format.py)."""

import re

import httpx

from app.providers.base import Model
from app.providers.http import get_json

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
_LIST_URL = "https://generativelanguage.googleapis.com/v1beta/models"

# The list also has models for images, music, speech and robots. We only want the ones for chatting.
_NOT_FOR_CHAT = re.compile(
    r"image|tts|audio|live|transcribe|omni|robotics|computer-use|banana|lyria|research|antigravity"
    r"|embedding|customtools|veo|imagen|aqa"
)


async def list_models(client: httpx.AsyncClient, key: str) -> list[Model]:
    # The key goes in a header, not in the address, because addresses end up in logs.
    data = await get_json(client, _LIST_URL, {"x-goog-api-key": key}, {"pageSize": 1000})
    return [
        Model(m["name"].removeprefix("models/"), m.get("inputTokenLimit"))
        for m in data.get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
        and not _NOT_FOR_CHAT.search(m["name"])
    ]
