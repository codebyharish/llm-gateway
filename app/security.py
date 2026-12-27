"""Keeps websites and other programs out.

Any website open in the user's browser can try to send requests to 127.0.0.1. Three checks stop that:
1. Host:   must be our own address. This stops "DNS rebinding", where evil.com pretends to be 127.0.0.1.
2. Origin: browsers always say which site a request came from. If it is not us, we refuse.
3. Token:  our own window gets a random token each time the app starts. Without it, /api is closed.
Other apps use /v1 with a gateway key instead (see app_keys.py).
"""

import hmac
import json

from starlette.datastructures import Headers

TOKEN_HEADER = "x-app-token"

_PAGE_RULES = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
_SAFE_HEADERS = [
    (b"content-security-policy", _PAGE_RULES.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-resource-policy", b"same-origin"),
]


class LocalOnly:
    def __init__(self, app, port: int, token: str):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self.origins = {f"http://{h}" for h in self.hosts}
        self.token = token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        problem = self._problem(scope)
        if problem:
            return await _refuse(send, *problem)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *_SAFE_HEADERS]}
            await send(message)

        await self.app(scope, receive, send_with_headers)

    def _problem(self, scope) -> tuple[int, str] | None:
        if scope["type"] != "http":
            return 403, "Not allowed."
        headers = Headers(scope=scope)
        if headers.get("host") not in self.hosts:
            return 403, "Wrong address. Open the app from its own window."
        origin = headers.get("origin")
        if origin is not None and origin not in self.origins:
            return 403, "Websites are not allowed to use this app."
        if scope["path"].startswith("/api/"):
            given = headers.get(TOKEN_HEADER, "").encode()
            if not hmac.compare_digest(given, self.token):
                return 401, "Close the app and open it again."
        return None


async def _refuse(send, status: int, message: str) -> None:
    body = json.dumps({"error": {"message": message, "type": "not_allowed"}}).encode()
    head = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": head})
    await send({"type": "http.response.body", "body": body})
