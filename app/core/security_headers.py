"""Adds standard security headers to every response (pure ASGI middleware)."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Applied to every response.
BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",  # browser must trust our Content-Type, no guessing
    "X-Frame-Options": "DENY",  # nobody may embed this API in an iframe (clickjacking)
    "Referrer-Policy": "no-referrer",  # don't leak URLs to other sites
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",  # no device access
}
# For JSON endpoints: nothing may load or run from a response. Skipped for the Swagger
# pages, which legitimately need scripts and styles.
API_CSP = "default-src 'none'; frame-ancestors 'none'"
DOC_PREFIXES = ("/docs", "/redoc")
# Tells browsers to use HTTPS only. Sent only in production (it means nothing on http).
HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, hsts: bool = False) -> None:
        self.app = app
        self.hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_docs = scope["path"].startswith(DOC_PREFIXES)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in BASE_HEADERS.items():
                    headers.setdefault(name, value)  # never overwrite a header set deliberately
                if not is_docs:
                    headers.setdefault("Content-Security-Policy", API_CSP)
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", HSTS)
            await send(message)

        await self.app(scope, receive, send_with_headers)
