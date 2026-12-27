# LLM Gateway for a team

The same gateway as the app, without the chat screens. Two copies run side by side and share one token limit for
each team.

```
your tools  ->  door (nginx)  ->  gateway-1 or gateway-2  ->  Gemini or Ollama
                                        |            |
                                  Redis: limits   PostgreSQL: usage and team keys
```

## Start it

1. Install [Docker](https://docs.docker.com/get-docker/).
2. Copy `.env.example` to `.env` and fill it in.
3. Start it, then make a key for each team. You see the key only once.

```powershell
docker compose up -d --wait
```

```powershell
docker compose run --rm gateway-1 python -m server.teams add design 20000
```

Your tools use the address `http://127.0.0.1:8080/v1`, the team's key, and the model name `auto`. The number is the
team's limit in tokens per minute. `list` and `remove` work in the same way as `add`.

`http://127.0.0.1:8080/health` says if a copy can reach Redis and PostgreSQL. Stop everything with
`docker compose down`. Usage and team keys stay until you add `--volumes`.

## Good to know

- AI keys are read from `.env`. They are never written to the database or the logs.
- If Redis is away, nobody gets an answer, because then nobody can check the limits.
- If PostgreSQL is away, a team that asked in the last 10 seconds still gets answers. After that nobody does, because
  the team keys can't be checked. Usage rows wait in memory, and are lost if the copy crashes meanwhile.
- Each copy finds out by itself that an AI is resting. Only the token limits are shared.
- Redis keeps the limits in memory. If it restarts, every team starts a new minute.

## What happened in the load test

`python -m tools.load_test_server`, on one laptop, on 2026-12-27. A stand-in answered in 0.3 seconds, so this
measures the server and not an AI.

| Test | Result |
| --- | --- |
| 100 requests at once, one limit of 2,000 tokens, two copies | 14 answered, 86 told to wait, 1,680 tokens used |
| 30 users for 24 seconds, and copy 1 is stopped and started again | 0 requests failed because of it |
| In the same run, copy 2 is killed like in a crash | 13 of 1,923 requests failed: the ones it was answering |
| Usage rows in PostgreSQL | 1,910, the same as the answered requests |

## Before you put it on the internet

It listens only on this computer, on purpose. To open it to others, you need at least:

- HTTPS in front of it, for example with Caddy. Without it, anyone on the way can read the team keys.
- A firewall that lets in only HTTPS, and a plan for updates and backups.
