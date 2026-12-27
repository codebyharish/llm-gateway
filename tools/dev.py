"""For developers: runs the app core without its window, so `npm run dev` can show the screens.

    .venv\\Scripts\\python -m tools.dev [data folder] [--add]

--add puts in the AIs whose keys are in .env. Keys stay in memory here, not in Credential Manager.
The token is fixed, so never use this for everyday chatting.
"""

import asyncio
import sys
from pathlib import Path

import uvicorn

from app.catalog import KINDS
from app.core import Core
from app.db import Database
from app.main import create_app
from tools.check_real_ais import KeysInMemory, env_keys

PORT = 8318


async def main() -> None:
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    saved = env_keys()
    core = Core(Database(Path(names[0] if names else ".dev-data") / "gateway.db"), KeysInMemory(saved))
    if "--add" in sys.argv:
        for kind in KINDS.values():
            if not core.ais.get(kind.id) and (saved.get(kind.id) or not kind.needs_key):
                context = {m.id: m.context for m in await core._connect(kind.id, saved.get(kind.id)).models()}
                model = kind.default_model if kind.default_model in context else next(iter(context))
                core.ais.add(kind.id, model, context[model])
    print(f"Built screens: http://127.0.0.1:{PORT}/#token=dev")
    config = uvicorn.Config(create_app(core, "dev", PORT), host="127.0.0.1", port=PORT, log_level="warning")
    await uvicorn.Server(config).serve()


if __name__ == "__main__":
    asyncio.run(main())
