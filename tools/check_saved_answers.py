"""How safe is "Reuse saved answers"? Needs Ollama with nomic-embed-text and llama3.2:3b.

    .venv\\Scripts\\python -m tools.check_saved_answers

Part 1 scores question pairs. Part 2 asks a real AI, asks again in other words, and adds up what was saved.
"""

import asyncio
import sys
import time
from operator import mul
from pathlib import Path

import httpx

from app.core import Core
from app.db import Database
from app.providers.base import Message
from app.providers.ollama import ADDRESS
from app.router import Finished, Said
from app.saved.answers import MODEL, SIMILAR, TASK
from app.saved.same_question import same_question
from tests.fakes import MemoryKeys

PAIRS = Path(__file__).parent.parent / "tests" / "data" / "question_pairs.txt"
LOCAL_MODEL = "llama3.2:3b"
Pair = tuple[bool, str, str, float]


def read_pairs() -> list[tuple[bool, str, str]]:
    rows = [x.split("|") for x in PAIRS.read_text("utf-8").splitlines() if x.strip() and not x.startswith("#")]
    return [(kind.strip() == "same", a.strip(), b.strip()) for kind, a, b in rows]


def score(name: str, pairs: list[Pair], reuse) -> None:
    same = [p for p in pairs if p[0]]
    other = [p for p in pairs if not p[0]]
    right, wrong = sum(map(reuse, same)), sum(map(reuse, other))
    print(f"   {name:<34} reused correctly {right:>2} of {len(same)}   WRONG answer reused {wrong:>2} of {len(other)}")


async def pairs_part(client: httpx.AsyncClient) -> None:
    rows = read_pairs()
    texts = [TASK + text for _, a, b in rows for text in (a, b)]
    reply = await client.post(f"{ADDRESS}/api/embed", json={"model": MODEL, "input": texts}, timeout=60)
    if reply.status_code != 200:
        sys.exit(f"Ollama could not do it: {reply.text[:300]}")
    v = reply.json()["embeddings"]  # all in one call, which is faster
    pairs: list[Pair] = [(*row, sum(map(mul, v[2 * i], v[2 * i + 1]))) for i, row in enumerate(rows)]
    print(f"{len(pairs)} question pairs, {sum(not p[0] for p in pairs)} of them need different answers")
    halves = {"First half (used to choose the settings)": pairs[0::2], "Second half (only for this score)": pairs[1::2]}
    for title, half in halves.items():
        print(f"\n{title}")
        for limit in (0.8, SIMILAR, 0.9, 0.95):
            score(f"similarity of {limit} or more alone", half, lambda p, limit=limit: p[3] >= limit)
        score("word check alone", half, lambda p: same_question(p[1], p[2]))
        score("both, as in the app", half, lambda p: p[3] >= SIMILAR and same_question(p[1], p[2]))
    bad = [p for p in pairs if not p[0] and p[3] >= SIMILAR and same_question(p[1], p[2])]
    print("\nWrong answers the app would reuse:", *([f"{a} -> {b}" for _, a, b, _ in bad] or ["none"]), sep="\n   ")


async def real_part() -> None:
    core = Core(Database(), MemoryKeys())
    core.ais.add("ollama", LOCAL_MODEL, 8192)
    core.settings.set("reuse_answers", True)
    seen, tokens, saved_time, reused = set(), 0, 0.0, 0
    todo = [(a, b) for same, a, b in read_pairs() if same and not (a in seen or seen.add(a))][:4]
    print(f"\nReal answers from {LOCAL_MODEL}, each question asked twice in different words:")
    for number, (a, b) in enumerate(todo):
        chat = f"first-{number}"
        core.chats.save(chat, [{"role": "user", "content": a}])
        await core.saved_answer(a, chat)
        began, words, used = time.monotonic(), [], 0
        async for event in core.answer([Message("user", a)]):
            if isinstance(event, Said):
                words.append(event.text)
            elif isinstance(event, Finished):
                used = event.input_tokens + event.output_tokens
        first_time = time.monotonic() - began
        about = {"state": "done", "ai_name": "This computer"}
        core.chats.add_answer(chat, 1, {"role": "assistant", "content": "".join(words), "about": about})
        began = time.monotonic()
        core.chats.save(f"second-{number}", [{"role": "user", "content": b}])
        if saved := await core.saved_answer(b, f"second-{number}"):
            assert saved.text == "".join(words)
            reused, tokens = reused + 1, tokens + used
            saved_time += first_time - (time.monotonic() - began)
    print(f"   {reused} of {len(todo)} reused. Saved {tokens} tokens and {saved_time:.1f} seconds.")
    await core.close()


async def main() -> int:
    began = time.monotonic()
    async with httpx.AsyncClient(trust_env=False) as client:
        await pairs_part(client)
    await real_part()
    print(f"\nFinished in {time.monotonic() - began:.0f} seconds.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.exit(asyncio.run(main()))
