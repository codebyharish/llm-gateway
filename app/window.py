"""Opens the app window. The window comes first and the rest loads behind it, so it feels quick."""

import ctypes
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
import winreg
from pathlib import Path

import webview

PORT = 8317  # other apps use this address, so it should stay the same
OTHER_DATA = os.environ.get("LLMGATEWAY_DATA")  # for tests: a different folder, and different saved keys
DATA = Path(OTHER_DATA or Path(os.environ["LOCALAPPDATA"]) / "LLMGateway")
KEYS = f"LLMGateway-{OTHER_DATA}" if OTHER_DATA else "LLMGateway"
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

LOADING = """<!doctype html><html><head><style>
  body { margin: 0; height: 100vh; display: grid; place-items: center; background: #f4f6f4; color: #56625c;
         font: 15px 'Segoe UI Variable Text', 'Segoe UI', sans-serif; }
  @media (prefers-color-scheme: dark) { body { background: #121614; color: #a0ada6; } }
</style></head><body><p role="status">%s</p></body></html>"""


def is_ours(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as reply:
            return json.load(reply).get("app") == "llm-gateway"
    except (OSError, ValueError):
        return False


def is_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def already_open() -> bool:
    """Windows keeps this name for as long as the first window is open."""
    # The installer looks for this second name, so it can ask the user to close the app first.
    already_open.for_installer = ctypes.windll.kernel32.CreateMutexW(None, False, "LLMGatewayIsOpen")
    already_open.lock = ctypes.windll.kernel32.CreateMutexW(None, False, f"LLMGateway-{DATA}".replace("\\", "/"))
    return ctypes.windll.kernel32.GetLastError() == 183


def has_webview2() -> bool:
    """The part of Windows that draws our window. Windows 11 always has it, old Windows 10 may not."""
    places = [(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\"), (winreg.HKEY_CURRENT_USER, "Software\\")]
    for root, start in places:
        try:
            with winreg.OpenKey(root, start + WEBVIEW2) as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def offer_webview2() -> None:
    text = (
        "LLM Gateway needs Microsoft Edge WebView2. It is free and comes from Microsoft, but it is missing "
        "on this computer.\n\nOpen Microsoft's download page now?"
    )
    if ctypes.windll.user32.MessageBoxW(None, text, "LLM Gateway", 0x44) == 6:  # Yes and No, 6 is Yes
        webbrowser.open("https://developer.microsoft.com/microsoft-edge/webview2/")


def show_first_window() -> None:
    for port in range(PORT, PORT + 10):
        if is_ours(port):
            request = urllib.request.Request(f"http://127.0.0.1:{port}/focus", method="POST")
            urllib.request.urlopen(request, timeout=3).close()
            return


class App:
    def __init__(self):
        self.server = None
        self.thread = None

    def start(self, window: webview.Window) -> None:
        try:
            self._start(window)
        except Exception:
            window.load_html(LOADING % "LLM Gateway could not start. Close it and open it again.")
            raise

    def _start(self, window: webview.Window) -> None:
        import uvicorn

        from app.core import Core
        from app.db import Database
        from app.keys import WindowsKeys
        from app.main import create_app

        port = next(p for p in range(PORT, PORT + 10) if is_free(p))
        token = secrets.token_urlsafe(32)
        core = Core(Database(DATA / "gateway.db"), WindowsKeys(KEYS))
        web = create_app(core, token, port)
        web.state.focus = lambda: (window.restore(), window.show())
        # log_config=None: no logs at all, so nothing private can end up in one.
        config = uvicorn.Config(web, host="127.0.0.1", port=port, log_config=None, access_log=False)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.01)
        theme = core.settings.get("theme")
        window.load_url(f"http://127.0.0.1:{port}/#token={token}&theme={theme}")

    def stop(self) -> None:
        if self.server:
            self.server.should_exit = True
            self.thread.join(timeout=3)


def main() -> None:
    if "--delete-my-data" in sys.argv:
        from app.clean_up import clean_up
        from app.keys import WindowsKeys

        clean_up(DATA, WindowsKeys(KEYS))
        return
    if already_open():
        show_first_window()
        return
    if not has_webview2():
        offer_webview2()
        return
    app = App()
    window = webview.create_window(
        "LLM Gateway", html=LOADING % "Opening LLM Gateway",
        width=1100, height=760, min_size=(480, 560), text_select=True, zoomable=True,
    )  # fmt: skip
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.start(app.start, window, gui="edgechromium", private_mode=True)
    app.stop()
