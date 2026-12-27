"""The AIs this app can use. Add one here only after it has answered a real message."""

from dataclasses import dataclass

import httpx

from app.providers import gemini
from app.providers.base import Provider
from app.providers.ollama import ADDRESS, Ollama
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


# These speak the same format as Gemini, but they have not answered a real message from us yet. They are not
# in the app. Put a key in .env, run tools.check_real_ais, and if it works move the entry up into KINDS.
WAITING = {
    k.id: k
    for k in (
        Kind(
            id="groq",
            name="Groq",
            maker="Groq",
            default_model="openai/gpt-oss-20b",
            key_page="https://console.groq.com/keys",
            steps=(
                "Open the key page and sign in. The name is Groq with a q. Grok is a different company.",
                "Press Create API Key, then copy the key.",
                "Paste it here.",
            ),
            free_plan=True,
        ),
        Kind(
            id="openrouter",
            name="OpenRouter",
            maker="OpenRouter",
            default_model="openrouter/free",
            key_page="https://openrouter.ai/keys",
            steps=("Open the key page and sign in.", "Press Create Key, then copy the key.", "Paste it here."),
            free_plan=True,
        ),
    )
}
_ADDRESSES = {
    "gemini": gemini.BASE_URL,
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}


def leaves_this_computer(kind: str, model: str) -> bool:
    """Ollama answers here, except for its "cloud" models, which run on Ollama's own computers."""
    return KINDS[kind].needs_key or model.endswith("cloud")


def connect(
    kind: str, key: str | None, online: httpx.AsyncClient, local: httpx.AsyncClient, ollama_address: str | None = None
) -> Provider:
    if kind in _ADDRESSES:
        lister = gemini.list_models if kind == "gemini" else None
        return OpenAIFormat(online, _ADDRESSES[kind], key or "", lister)
    if kind == "ollama":
        return Ollama(local, ollama_address or ADDRESS)
    raise KeyError(kind)
