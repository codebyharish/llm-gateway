"""The same hold and settle as app/limits/hold_settle.py, but in Redis, so all copies share one limit.

Each function below is one script that Redis runs from start to end with nothing in between. That does the job of
the lock in the app version, because a lock in one copy can't stop another copy.
"""

import uuid

import redis

from app.limits import Hold, LimitFull

MINUTE_MS = 60_000

# KEYS: when each hold was made, and how many tokens it has. ARGV: hold id, tokens, limit, one minute.
_HOLD = """
local t = redis.call('TIME')  -- the clock of Redis, because the copies' clocks can differ
local now = t[1] * 1000 + math.floor(t[2] / 1000)
for _, id in ipairs(redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', now - ARGV[4])) do
  redis.call('ZREM', KEYS[1], id)
  redis.call('HDEL', KEYS[2], id)
end
local used = 0
for _, n in ipairs(redis.call('HVALS', KEYS[2])) do used = used + n end
local needed = used + ARGV[2] - ARGV[3]
if needed > 0 then
  local freed, times = 0, redis.call('ZRANGE', KEYS[1], 0, -1, 'WITHSCORES')
  for i = 1, #times, 2 do
    freed = freed + redis.call('HGET', KEYS[2], times[i])
    if freed >= needed then return math.ceil(times[i + 1] + ARGV[4] - now) end
  end
  return tonumber(ARGV[4])
end
redis.call('ZADD', KEYS[1], now, ARGV[1])
redis.call('HSET', KEYS[2], ARGV[1], ARGV[2])
redis.call('PEXPIRE', KEYS[1], ARGV[4])
redis.call('PEXPIRE', KEYS[2], ARGV[4])
return 0
"""
_SETTLE = "if redis.call('HEXISTS', KEYS[1], ARGV[1]) == 1 then redis.call('HSET', KEYS[1], ARGV[1], ARGV[2]) end"


class LimitStoreDown(Exception):
    """Without Redis we can't know what is used, so we answer nobody instead of passing the limit."""


class RedisTokensPerMinute:
    def __init__(self, client: redis.Redis):
        self._hold = client.register_script(_HOLD)
        self._settle = client.register_script(_SETTLE)

    @staticmethod
    def _keys(app: str) -> list[str]:
        return [f"limit:{{{app}}}:times", f"limit:{{{app}}}:tokens"]

    def hold(self, app: str, tokens: int, limit: int) -> Hold:
        if tokens > limit:
            raise LimitFull(None)
        hold = Hold(uuid.uuid4().hex, app, tokens)
        try:
            wait_ms = self._hold(keys=self._keys(app), args=[hold.id, tokens, limit, MINUTE_MS])
        except redis.RedisError:
            raise LimitStoreDown from None
        if wait_ms:
            raise LimitFull(wait_ms / 1000)
        return hold

    def settle(self, hold: Hold, real_tokens: int) -> None:
        try:
            self._settle(keys=self._keys(hold.app)[1:], args=[hold.id, real_tokens])
        except redis.RedisError:
            pass  # the whole guess stays counted until its minute is over, which is the safe side
