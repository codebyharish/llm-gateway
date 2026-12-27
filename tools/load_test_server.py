"""Starts the real team server with two copies, and stops one while it is busy. Needs Docker.

    .venv\\Scripts\\python -m tools.load_test_server

A stand-in for Ollama on this computer answers every question in about 0.3 seconds. So this tests our server and
not an AI, and it costs nothing. It uses its own names and port, so a running server is not touched.
"""

import json
import os
import secrets
import statistics
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ROOT = Path(__file__).parent.parent
PORT, AI_PORT = 8097, 11597
USED = (20, 100)  # the tokens that every answer costs
WORKERS, SECONDS = 30, 24
ENV = {
    **os.environ, "PORT": str(PORT), "POSTGRES_PASSWORD": secrets.token_hex(16), "AI_ORDER": "ollama",
    "OLLAMA_ADDRESS": f"http://host.docker.internal:{AI_PORT}",
}  # fmt: skip


class SlowAI(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(json.dumps({"models": [{"name": "llama3.2:3b"}]}).encode())

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        time.sleep(0.3)
        done = {"done": True, "prompt_eval_count": USED[0], "eval_count": USED[1]}
        self._send("\n".join(map(json.dumps, ({"message": {"content": "Hello"}}, done))).encode())

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True


def compose(*words: str) -> str:
    command = ["docker", "compose", "-p", "gateway-load-test", *words]
    done = subprocess.run(command, cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise SystemExit(done.stderr[-1500:])
    return done.stdout


def team(name: str, limit: int) -> dict:
    out = compose("exec", "-T", "gateway-1", "python", "-m", "server.teams", "add", name, str(limit))
    return {"authorization": f"Bearer {out.split()[-1]}"}


def sql(question: str) -> list[list[str]]:
    out = compose("exec", "-T", "postgres", "psql", "-U", "gateway", "-At", "-c", question)
    return [line.split("|") for line in out.split()]


def ask(http: httpx.Client, headers: dict) -> tuple[int | str, float]:
    body = {"model": "auto", "max_tokens": USED[1], "messages": [{"role": "user", "content": "Hi"}]}
    began = time.perf_counter()
    try:
        code: int | str = http.post("/v1/chat/completions", json=body, headers=headers).status_code
    except httpx.HTTPError as error:
        code = type(error).__name__
    return code, time.perf_counter() - began


def shared_limit(http: httpx.Client) -> bool:
    limit = 2000
    headers = team("limited", limit)
    with ThreadPoolExecutor(100) as pool:
        codes = Counter(code for code, _ in pool.map(lambda _: ask(http, headers), range(100)))
    time.sleep(1)  # usage is written in the background
    rows = sql("SELECT copy, SUM(input_tokens + output_tokens) FROM usage "
               "WHERE app = 'limited' AND outcome = 'ok' GROUP BY copy")  # fmt: skip
    used = [int(n) for _, n in rows]
    print(f"One limit of {limit} tokens for two copies, 100 requests at once:")
    print(f"   {codes[200]} answered, {codes[429]} told to wait. Used {' + '.join(map(str, used))} = {sum(used)} tokens")
    return len(used) == 2 and sum(used) <= limit and set(codes) == {200, 429}


def stop_one_copy(http: httpx.Client) -> bool:
    headers = team("busy", 1_000_000_000)
    began = time.perf_counter()
    results: list[tuple[float, int | str, float]] = []
    marks: list[tuple[float, str]] = []

    def work(_):
        while (at := time.perf_counter() - began) < SECONDS:
            results.append((at, *ask(http, headers)))

    def mark(what: str, *command: str) -> None:
        marks.append((time.perf_counter() - began, what))
        compose(*command)

    with ThreadPoolExecutor(WORKERS + 1) as pool:
        jobs = [pool.submit(work, n) for n in range(WORKERS)]
        time.sleep(5)
        mark("copy 1 is stopped, as in an update", "stop", "gateway-1")
        mark("copy 1 starts again", "start", "gateway-1")
        time.sleep(max(0, 15 - (time.perf_counter() - began)))
        mark("copy 2 is killed, as in a crash", "kill", "gateway-2")
        for job in jobs:
            job.result()
    codes = Counter(code for _, code, _ in results)
    times = sorted(t for _, code, t in results if code == 200)
    failed = {k: v for k, v in codes.items() if k != 200}
    print(f"\n{WORKERS} users asking without a break for {SECONDS} seconds:")
    for at, what in marks:
        print(f"   {at:4.1f} s  {what}")
    print(f"   {len(results)} requests, {codes[200]} answered, {sum(failed.values())} failed {failed or ''}")
    kill_at = marks[-1][0]
    early = sum(1 for at, code, _ in results if code != 200 and at < kill_at - 1)
    print(f"   Failed because of the stop: {early}. Because of the crash: {sum(failed.values()) - early}")
    p95 = times[int(len(times) * 0.95)]
    print(f"   Time per answer: {statistics.median(times):.2f} s in the middle, {p95:.2f} s at p95, {times[-1]:.2f} s worst")
    time.sleep(2)
    rows = int(sql("SELECT COUNT(*) FROM usage WHERE app = 'busy' AND outcome = 'ok'")[0][0])
    print(f"   Usage rows for them in PostgreSQL: {rows}")
    return early == 0 and codes[200] > 0.98 * len(results)


def main() -> int:
    threading.Thread(target=Server(("127.0.0.1", AI_PORT), SlowAI).serve_forever, daemon=True).start()
    try:
        compose("up", "-d", "--build", "--wait")
        limits = httpx.Limits(max_connections=200)
        with httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=60, limits=limits, trust_env=False) as http:
            print("Health:", http.get("/health").json())
            good = [shared_limit(http), stop_one_copy(http)]
    finally:
        compose("down", "--volumes")
    print("\nALL GOOD" if all(good) else f"\nSOMETHING FAILED {good}")
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.exit(main())
