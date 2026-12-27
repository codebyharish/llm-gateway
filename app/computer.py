"""Facts about this computer: memory, free disk space, and whether Ollama is here."""

import ctypes
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

GB = 1024**3


@dataclass(frozen=True)
class LocalModel:
    id: str
    download_gb: float  # from ollama.com/library, checked on 2026-12-27
    about: str


LOCAL_MODELS = (
    LocalModel("llama3.2:3b", 2.0, "Good for everyday questions"),
    LocalModel("llama3.2:1b", 1.3, "Smaller and faster, for older computers"),
)
WINDOWS_NEEDS_GB = 4
WORKING_SPACE_GB = 2


def memory_gb() -> float:
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")
        ]

    status = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.total / GB


def free_disk_gb() -> float:
    folder = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    while not folder.exists():
        folder = folder.parent
    return shutil.disk_usage(folder).free / GB


def choices(memory: float, disk: float) -> list[dict]:
    """The models we suggest, each with an honest "will it fit?"."""
    result = []
    for m in LOCAL_MODELS:
        fits_memory = memory - WINDOWS_NEEDS_GB >= m.download_gb + WORKING_SPACE_GB
        fits_disk = disk >= m.download_gb + WORKING_SPACE_GB
        problem = None
        if not fits_disk:
            problem = f"Not enough free space. It needs {m.download_gb + WORKING_SPACE_GB:.0f} GB."
        elif not fits_memory:
            problem = "This computer does not have enough memory, so it would be very slow."
        result.append({"id": m.id, "download_gb": m.download_gb, "about": m.about, "problem": problem})
    return result


def ollama_program() -> str | None:
    usual = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return shutil.which("ollama") or (str(usual) if usual.exists() else None)


def start_ollama() -> subprocess.Popen | None:
    program = ollama_program()
    if not program:
        return None
    return subprocess.Popen(
        [program, "serve"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
