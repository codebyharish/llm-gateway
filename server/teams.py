"""Add, list and remove teams.

docker compose run --rm gateway-1 python -m server.teams add design 20000
docker compose run --rm gateway-1 python -m server.teams list
docker compose run --rm gateway-1 python -m server.teams remove design
"""

import sys

import psycopg

from server.postgres import Postgres, TeamKeys


def main(words: list[str]) -> int:
    db = Postgres()
    db.make_tables()
    teams = TeamKeys(db)
    match words:
        case ["add", name, limit] if limit.isdigit() and int(limit) > 0:
            try:
                key = teams.create(name, int(limit))
            except psycopg.errors.UniqueViolation:
                print(f"There is already a team called {name}.")
                return 1
            print(f"Key for {name}, {limit} tokens per minute. Copy it now, it is never shown again:\n{key}")
        case ["list"]:
            for t in teams.all():
                print(f"{t['name']}: key ending in {t['last_four']}, {t['tokens_per_minute']} tokens per minute")
        case ["remove", name]:
            print(f"Removed {name}." if teams.remove(name) else f"There is no team called {name}.")
        case _:
            print(__doc__.strip())
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
