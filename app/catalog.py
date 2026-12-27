"""The AIs this app can use. Add one here only after it has answered a real message."""

from dataclasses import dataclass

import httpx

from app.providers import gemini
from app.providers.base import Provider
from app.providers.ollama import Ollama
from app.providers.openai_format import OpenAIFormat


@dataclass(frozen=True)
class Kind:
    id: str
    name: str
    maker: str
    default_model: str
    key_page: str | None = None  # None means it needs no key
    steps: tuple[str, ...] = ()
    good_to_know: str = ""
    free_plan: bool = False

    @property
    def needs_key(self) -> bool:
        return self.key_page is not None


KINDS = {
    k.id: k
    for k in (
        Kind(
            id="gemini",
            name="Gemini",
            maker="Google",
            default_model="gemini-3.5-flash-lite",
            key_page="https://aistudio.google.com/api-keys",
            steps=(
                "Open the key page and sign in with your Google account.",
                "Press Create API key, then copy the key.",
                "Paste it here. You do not need to turn on billing.",
            ),
            good_to_know="On the free plan, Google may use your chats to improve its products. "
            "Do not send private information.",
            free_plan=True,
        ),
        Kind(
            id="ollama",
            name="This computer",
            maker="Ollama",
            default_model="llama3.2:3b",
            good_to_know="Your messages stay on this computer.",
            free_plan=True,
        ),
    )
}


def connect(kind: str, key: str | None, online: httpx.AsyncClient, local: httpx.AsyncClient) -> Provider:
    if kind == "gemini":
        return OpenAIFormat(online, gemini.BASE_URL, key or "", gemini.list_models)
    if kind == "ollama":
        return Ollama(local)
    raise KeyError(kind)
