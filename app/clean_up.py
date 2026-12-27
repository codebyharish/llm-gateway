"""Removes the user's keys and data. The uninstaller runs this, but only if the user says yes."""

from pathlib import Path

from app.catalog import KINDS, WAITING
from app.keys import KeyStore


def clean_up(folder: Path, keys: KeyStore) -> None:
    for kind in {**KINDS, **WAITING}:
        keys.delete(kind)
    for name in ("gateway.db", "gateway.db-wal", "gateway.db-shm"):  # only our own files, never the whole folder
        (folder / name).unlink(missing_ok=True)
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
