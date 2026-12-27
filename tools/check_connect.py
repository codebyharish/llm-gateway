"""Checks "Connect other apps" with real AIs: 20 requests at once, a stopped request, and OpenCode if it is here.

    .venv\\Scripts\\python -m tools.check_connect
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.catalog import KINDS
from tools.check_real_ais import env_keys, serve

OPENCODE = Path(os.environ["LOCALAPPDATA"]) / "Programs/ai.opencode.desktop/opencode-cli.exe"


def new_key(http, name: str, limit: int) -> dict:
    reply = http.post("/api/apps", json={"name": name, "tokens_per_minute": limit}).json()
    return {"authorization": f"Bearer {reply['key']}", "x-app-token": ""}


def twenty_at_once(http, core) -> bool:
    limit = 1500
    headers = new_key(http, "Twenty", limit)
    body = {"model": "ollama", "max_tokens": 60, "messages": [{"role": "user", "content": "Name one fruit."}]}

    def one(_):
        return http.post("/v1/chat/completions", headers=headers, json=body).status_code

    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(one, range(20)))
    rows = [r for r in core.usage.recent(200) if r["app"] == "Twenty" and r["outcome"] == "ok"]
    used = sum(r["input_tokens"] + r["output_tokens"] for r in rows)
    print(f"20 at once: {codes.count(200)} answered, {codes.count(429)} told to wait. Used {used} of {limit} tokens.")
    return set(codes) == {200, 429} and used <= limit


def stopped(http, core) -> bool:
    headers = new_key(http, "Stopper", 3000)
    app = core.apps.find(headers["authorization"].split()[1])
    body = {"model": "ollama", "stream": True, "max_tokens": 2500,
            "messages": [{"role": "user", "content": "Count from 1 to 500 in words."}]}  # fmt: skip
    with http.stream("POST", "/v1/chat/completions", headers=headers, json=body) as reply:
        words = 0
        for line in reply.iter_lines():
            words += '"content"' in line
            if words > 12:
                break  # leaving closes the connection, the same as pressing Stop
    deadline = time.time() + 10
    row = None
    while time.time() < deadline and not row:
        row = next((r for r in core.usage.recent(200) if r["app"] == "Stopper"), None)
        time.sleep(0.05)
    try:
        hold = core.per_minute.hold(app["id"], 2500, 3000)  # only fits if the unused tokens came back
        core.per_minute.settle(hold, 0)
        fits = True
    except Exception:
        fits = False
    print(f"Stopped: saved as {row and row['outcome']!r}, {row and row['output_tokens']} tokens. Rest given back: {fits}")
    return bool(row) and row["outcome"] == "stopped" and fits


def opencode(http, core, folder: str) -> bool:
    if not OPENCODE.exists():
        print("OpenCode is not installed, skipped.")
        return True
    headers = new_key(http, "OpenCode", 200_000)
    work = Path(folder) / "work"
    work.mkdir()
    provider = {"name": "LLM Gateway", "env": ["GATEWAY_KEY"],
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": str(http.base_url).rstrip("/") + "/v1"},
                "models": {"auto": {"name": "Auto"}}}  # fmt: skip
    (work / "opencode.json").write_text(json.dumps({"providers": {"gateway": provider}}))
    # Its own empty home, so it never reads or changes the user's OpenCode settings.
    home = {n: str(Path(folder) / "home") for n in (
        "HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")}  # fmt: skip
    env = {**os.environ, **home, "GATEWAY_KEY": headers["authorization"].split()[1]}
    command = [str(OPENCODE), "run", "--standalone", "--model", "gateway/auto", "Reply with one word: the colour of grass."]
    done = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=100, stdin=subprocess.DEVNULL)  # fmt: skip
    rows = [r for r in core.usage.recent(200) if r["app"] == "OpenCode"]
    print(f"OpenCode said: {done.stdout.strip()[-200:]!r} {done.stderr.strip()[-600:] if not rows else ''}")
    for r in rows:
        print("   its request:", {k: r[k] for k in ("ai_name", "outcome", "input_tokens", "output_tokens", "reason")})
    return "green" in done.stdout.lower() and any(r["outcome"] == "ok" for r in rows)


def main() -> int:
    keys = env_keys()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        core, server, http = serve(folder)
        for kind in KINDS.values():
            if keys.get(kind.id) or not kind.needs_key:
                print(kind.name, http.post("/api/ais", json={"kind": kind.id, "key": keys.get(kind.id)}).status_code)
        with ThreadPoolExecutor() as pool:  # OpenCode mostly waits for the online AI, so run it beside the others
            tool = pool.submit(opencode, http, core, folder)
            good = [twenty_at_once(http, core), stopped(http, core), tool.result()]
        server.should_exit = True
        time.sleep(0.5)
        core.db.close()
    print("ALL GOOD" if all(good) else f"SOMETHING FAILED {good}")
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.exit(main())
