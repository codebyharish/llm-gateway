"""The numbers in the README come from here.

    .venv\\Scripts\\python -m tools.measure

1. The delay the gateway adds. A tiny AI stand-in on this computer answers at once, so all the time that is left
   is ours. We ask it directly and through the gateway, in turns, and compare the time to the first word.
2. How fast the app opens. Needs the built app: run installer/build.py first.
"""

import ctypes
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

from app.core import Core
from app.db import Database
from app.providers.openai_format import OpenAIFormat
from tests.fakes import MemoryKeys
from tools.check_real_ais import serve

ROOT = Path(__file__).parent.parent
APP = ROOT / "dist" / "LLM Gateway" / "LLM Gateway.exe"
TIMES = 300
OPENS = 5


class InstantAI(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        piece = {"choices": [{"index": 0, "delta": {"content": "Hi"}, "finish_reason": "stop"}]}
        body = f"data: {json.dumps(piece)}\n\ndata: [DONE]\n\n".encode()
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def first_word_ms(http: httpx.Client, url: str, headers: dict) -> float:
    body = {"model": "auto", "stream": True, "messages": [{"role": "user", "content": "Hello there"}]}
    began = time.perf_counter()
    with http.stream("POST", url, json=body, headers=headers) as reply:
        for line in reply.iter_lines():
            if '"Hi"' in line:
                took = (time.perf_counter() - began) * 1000
    return took


def gateway_delay() -> None:
    stand_in = ThreadingHTTPServer(("127.0.0.1", 0), InstantAI)
    threading.Thread(target=stand_in.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{stand_in.server_port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        core = Core(
            Database(Path(folder) / "gateway.db"), MemoryKeys(gemini="k"),
            lambda kind, key: OpenAIFormat(core._local, address, "k"),
        )  # fmt: skip
        core.ais.add("gemini", "stand-in", 100_000)
        core, server, http = serve(folder, core)
        _, key = core.apps.create("Measure", 100_000_000)
        ways = {
            "direct": (f"{address}/chat/completions", {}),
            "gateway": ("/v1/chat/completions", {"authorization": f"Bearer {key}"}),
        }
        took = {name: [] for name in ways}
        for _ in range(TIMES):  # in turns, so a busy moment on the computer hits both the same
            for name, (url, headers) in ways.items():
                took[name].append(first_word_ms(http, url, headers))
        server.should_exit = True
        time.sleep(0.5)
        core.db.close()
    added = statistics.median(took["gateway"]) - statistics.median(took["direct"])
    p95 = {name: statistics.quantiles(t, n=20)[-1] for name, t in took.items()}
    print(f"Delay the gateway adds: {added:.1f} ms in the middle case, {p95['gateway'] - p95['direct']:.1f} ms at p95")
    print(f"   ({TIMES} requests each way. Direct {statistics.median(took['direct']):.1f} ms, "
          f"through the gateway {statistics.median(took['gateway']):.1f} ms)")  # fmt: skip


def _is_open(pid: int) -> int | None:
    """The app's visible window, if it is there."""
    found = []
    user = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(window, _):
        owner = ctypes.c_ulong()
        user.GetWindowThreadProcessId(ctypes.c_void_p(window), ctypes.byref(owner))
        title = ctypes.create_unicode_buffer(50)
        user.GetWindowTextW(ctypes.c_void_p(window), title, 50)
        if owner.value == pid and title.value == "LLM Gateway" and user.IsWindowVisible(ctypes.c_void_p(window)):
            found.append(window)
        return True

    user.EnumWindows(each, None)
    return found[0] if found else None


def opening_time() -> None:
    if not APP.exists():
        print("How fast the app opens: not measured. Run installer/build.py first.")
        return
    windows, ready = [], []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for _ in range(OPENS):
            began = time.perf_counter()
            app = subprocess.Popen([APP], env={**os.environ, "LLMGATEWAY_DATA": folder})
            while not (window := _is_open(app.pid)):
                time.sleep(0.01)
            windows.append(time.perf_counter() - began)
            while True:
                try:
                    urllib.request.urlopen("http://127.0.0.1:8317/health", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.01)
            ready.append(time.perf_counter() - began)
            time.sleep(1)
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(window), 0x10, 0, 0)  # the same as pressing X
            app.wait(15)
    print(f"Window appears after {statistics.median(windows):.1f} s, ready to chat after {statistics.median(ready):.1f} s")
    print(f"   ({OPENS} starts. Ready: {', '.join(f'{r:.1f}' for r in ready)} s)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    gateway_delay()
    opening_time()
