"""Sikkerhedsheadere og et fælles klientbudget for beregninger."""
from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, PlainTextResponse

CSP = (
    "default-src 'self'; script-src 'self' https://stats.mahoje.dk; style-src 'self' 'unsafe-inline'; "
    "connect-src 'self' https://tiles.openfreemap.org https://stats.mahoje.dk; "
    "img-src 'self' data: blob: https://tiles.openfreemap.org; "
    "font-src 'self' https://tiles.openfreemap.org; worker-src blob: 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
# FastAPIs eksisterende dokumentationssider indlæser deres egne CDN-scripts.
DOCS_CSP = CSP.replace("script-src 'self'", "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net").replace(
    "style-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com"
).replace("font-src 'self'", "font-src 'self' https://fonts.gstatic.com").replace(
    "img-src 'self'", "img-src 'self' https://fastapi.tiangolo.com https://cdn.jsdelivr.net"
)
LIMITED_PATHS = {"/api/rute", "/api/opland", "/api/punkt"}


class Klientbudget:
    def __init__(self, capacity=30, max_clients=10000):
        self.capacity = capacity
        self.refill = capacity / 60
        self.max_clients = max_clients
        self.clients = OrderedDict()
        self.lock = Lock()

    def retry_after(self, client: str) -> int:
        with self.lock:
            now = monotonic()
            # Efter et minut er et ubrugt budget fuldt igen. Begræns også
            # hukommelsen ved mange forskellige klienter.
            while self.clients:
                _, (_, latest) = next(iter(self.clients.items()))
                if now - latest < 60:
                    break
                self.clients.popitem(last=False)
            if client not in self.clients and len(self.clients) >= self.max_clients:
                return 60
            tokens, latest = self.clients.get(client, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - latest) * self.refill)
            retry = 0 if tokens >= 1 else max(1, ceil((1 - tokens) / self.refill))
            self.clients[client] = (tokens - 1 if retry == 0 else tokens, now)
            self.clients.move_to_end(client)
            return retry


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.budget = Klientbudget()

    async def dispatch(self, request, call_next):
        retry = 0
        if request.url.path.rstrip("/") in LIMITED_PATHS:
            # Uvicorn har allerede behandlet X-Forwarded-For fra betroede
            # proxyer (FORWARDED_ALLOW_IPS). Læs aldrig headeren direkte.
            retry = self.budget.retry_after(request.client.host if request.client else "ukendt")
        if retry:
            response = JSONResponse(
                {"detail": "For mange forespørgsler. Prøv igen om lidt."},
                status_code=429, headers={"Retry-After": str(retry), "Cache-Control": "no-store"},
            )
        else:
            response = await call_next(request)
        return sikkerhedsheadere(request, response)


def sikkerhedsheadere(request, response):
    response.headers["Content-Security-Policy"] = (
        DOCS_CSP if request.url.path in {"/api/docs", "/redoc", "/docs/oauth2-redirect"} else CSP
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "geolocation=(self), camera=(), microphone=(), payment=(), usb=(), "
        "accelerometer=(), gyroscope=(), magnetometer=(), autoplay=(), "
        "display-capture=(), clipboard-read=(), clipboard-write=(self), "
        "encrypted-media=(), fullscreen=(), midi=(), picture-in-picture=(), "
        "screen-wake-lock=(), xr-spatial-tracking=()"
    )
    response.headers["X-Frame-Options"] = "DENY"
    return response


async def serverfejl(request, exc):
    # Starlettes ydre ServerErrorMiddleware kalder handleren ved uventede fejl.
    return sikkerhedsheadere(request, PlainTextResponse("Internal Server Error", status_code=500))
