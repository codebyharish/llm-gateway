"""Sends a few short messages to the real AIs, through the real app. Uses the keys in .env.

    .venv\\Scripts\\python -m tools.check_real_ais

It uses a temporary data folder, so it never touches your own chats or saved keys.
"""

import json
import socket
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import uvicorn

from app.catalog import KINDS, WAITING
from app.core import Core
from app.db import Database
from app.main import create_app


class KeysInMemory(dict):
    set = dict.__setitem__

    def delete(self, ai_id):
        self.pop(ai_id, None)


def env_keys() -> dict:
    lines = Path(".env").read_text("utf-8-sig").splitlines() if Path(".env").exists() else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.removesuffix("_API_KEY").lower(): value.strip() for name, value in pairs if value.strip()}


def serve(folder: str, core: Core | None = None):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    core = core or Core(Database(Path(folder) / "check.db"), KeysInMemory())
    config = uvicorn.Config(create_app(core, "check", port), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    http = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"x-app-token": "check"}, timeout=240)
    return core, server, http


def ask(http, messages, **more) -> dict:
    began, first, text, seen = time.time(), None, "", {}
    with http.stream("POST", "/api/chat", json={"messages": messages, **more}) as reply:
        for line in reply.iter_lines():
            event = json.loads(line)
            seen[event["type"]] = event
            if event["type"] == "said":
                first = first or time.time() - began
                text += event["text"]
    note = seen.get("started", {}).get("note")
    who = seen.get("started", {}).get("ai_name")
    print(f"   {who}: {text.strip()[:110]!r}")
    print(f"   note: {note!r}  first word: {first and round(first, 1)}s  end: {list(seen)[-1]}"
          + (f"  {seen['failed']['message']}" if "failed" in seen else ""))  # fmt: skip
    return {"text": text, "who": who, "note": note, "chat_id": seen["chat"]["chat_id"]}


def main() -> int:
    keys = env_keys()
    KINDS.update({name: kind for name, kind in WAITING.items() if name in keys})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        core, server, http = serve(folder)
        for kind in KINDS.values():
            if kind.needs_key and kind.id not in keys:
                print(f"{kind.name}: no key in .env, skipped")
                continue
            reply = http.post("/api/ais", json={"kind": kind.id, "key": keys.get(kind.id)}).json()
            print(f"{kind.name}: added. Warning: {reply.get('warning')} Error: {reply.get('error')}")

        ids = [a["id"] for a in http.get("/api/ais").json()]
        print("Asking each AI by itself, all at the same time:")
        sum_ = [{"role": "user", "content": "What is 2 + 3? One word."}]
        with ThreadPoolExecutor() as pool:
            good = all(r["text"] for r in pool.map(lambda i: ask(http, sum_, ask_ai=i), ids))

        if len(ids) > 1:
            print("Pausing the first AI in the middle of a chat:")
            chat = [{"role": "user", "content": "My name is Asha. Say hello to me in one short line."}]
            first = ask(http, chat)
            http.patch(f"/api/ais/{ids[0]}", json={"paused": True})
            history = http.get(f"/api/chats/{first['chat_id']}").json()
            question = {"role": "user", "content": "What is my name? One word."}
            second = ask(http, [*history, question], chat_id=first["chat_id"])
            good &= second["who"] != first["who"] and "asha" in second["text"].lower() and bool(second["note"])

        print("Usage rows:")
        for row in reversed(core.usage.recent()):
            print("  ", {k: row[k] for k in ("ai_name", "outcome", "input_tokens", "output_tokens", "first_word_ms")})
        server.should_exit = True
        time.sleep(0.5)
        core.db.close()
    print("ALL GOOD" if good else "SOMETHING FAILED")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
