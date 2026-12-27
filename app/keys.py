"""Where AI keys live. On Windows that is Credential Manager, and nowhere else."""

import os
from typing import Protocol

SERVICE = "LLMGateway"


class KeyStore(Protocol):
    def get(self, ai_id: str) -> str | None: ...
    def set(self, ai_id: str, key: str) -> None: ...
    def delete(self, ai_id: str) -> None: ...


class WindowsKeys:
    def __init__(self, service: str = SERVICE):
        # Name the Windows store directly. If keyring chose for us, it could pick a plain text file.
        from keyring.backends.Windows import WinVaultKeyring

        self._vault = WinVaultKeyring()
        self._service = service

    def get(self, ai_id: str) -> str | None:
        return self._vault.get_password(self._service, ai_id)

    def set(self, ai_id: str, key: str) -> None:
        self._vault.set_password(self._service, ai_id, key)

    def delete(self, ai_id: str) -> None:
        if self.get(ai_id) is not None:
            self._vault.delete_password(self._service, ai_id)


class EnvKeys:
    """For the server version: GEMINI_API_KEY and so on. Read only."""

    def get(self, ai_id: str) -> str | None:
        return os.environ.get(f"{ai_id.upper()}_API_KEY") or None

    def set(self, ai_id: str, key: str) -> None:
        raise NotImplementedError("Set keys with environment variables.")

    def delete(self, ai_id: str) -> None:
        raise NotImplementedError("Set keys with environment variables.")


class BadKey(ValueError):
    """The text is clearly not a key. The message is safe to show and never contains the text."""


def tidy_key(text: str) -> str:
    key = text.strip().strip("\"'").strip()
    if not key:
        raise BadKey("Paste your key first.")
    if len(key) < 12 or len(key) > 1000 or not key.isascii() or any(c.isspace() for c in key):
        raise BadKey("This does not look like a key. Copy all of it and paste it again.")
    return key


def last_four(key: str | None) -> str | None:
    return key[-4:] if key else None
