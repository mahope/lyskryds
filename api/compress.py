"""Forkomprimerede svar (brotli/gzip) med ETag, så store data og ruter fylder mindre over wire.

`Encoded` holder ét svar-body i rå form og komprimerer det højst én gang pr. kodning.
`respond` vælger kodning ud fra Accept-Encoding (brotli før gzip) og svarer 304, når
klientens If-None-Match matcher. Svar med Content-Encoding springes over af GZipMiddleware.
"""

from __future__ import annotations

import gzip
import hashlib
import threading

import brotli
from fastapi import Request, Response

# Brotli-kvalitet: 11 er langsom (sekunder for øerne), men giver ca. en tredjedel mindre
# end gzip. Den bruges til statiske data, der komprimeres én gang. Ruter bruger 5.
BR_STATIC = 11
BR_DYNAMIC = 5


class Encoded:
    def __init__(self, raw: bytes, media_type: str, br_quality: int = BR_DYNAMIC):
        self.raw = raw
        self.media_type = media_type
        self.br_quality = br_quality
        self.digest = hashlib.blake2b(raw, digest_size=12).hexdigest()
        self._variants: dict[str, bytes] = {}
        self._lock = threading.Lock()

    def variant(self, encoding: str) -> bytes:
        """Body i den ønskede kodning ('br', 'gzip' eller 'identity'), komprimeret ved første brug."""
        if encoding == "identity":
            return self.raw
        body = self._variants.get(encoding)
        if body is None:
            with self._lock:
                body = self._variants.get(encoding)
                if body is None:
                    if encoding == "br":
                        body = brotli.compress(self.raw, quality=self.br_quality)
                    else:
                        body = gzip.compress(self.raw, compresslevel=6, mtime=0)
                    self._variants[encoding] = body
        return body

    def has(self, encoding: str) -> bool:
        return encoding == "identity" or encoding in self._variants

    def etag(self, encoding: str) -> str:
        """Stærkt ETag pr. repræsentation (hver kodning er sine egne bytes)."""
        return f'"{self.digest}"' if encoding == "identity" else f'"{self.digest}-{encoding}"'

    def matches(self, if_none_match: str | None) -> bool:
        """Matcher If-None-Match nogen af svarets repræsentationer? (W/ fra proxyer ignoreres)"""
        if not if_none_match:
            return False
        if if_none_match.strip() == "*":
            return True
        for tag in if_none_match.split(","):
            tag = tag.strip().removeprefix("W/").strip('"')
            if tag.split("-")[0] == self.digest:
                return True
        return False


def accepted(header: str | None) -> set[str]:
    """Kodninger klienten accepterer. q=0 afviser, også når `*` ellers ville tillade den."""
    qs: dict[str, float] = {}
    for part in (header or "").split(","):
        name, _, params = part.strip().partition(";")
        name = name.strip().lower()
        if not name:
            continue
        q = 1.0
        for p in params.split(";"):
            k, _, v = p.strip().partition("=")
            if k.strip() == "q":
                try:
                    q = float(v)
                except ValueError:
                    q = 0.0
        qs[name] = q
    out = {n for n, q in qs.items() if q > 0 and n != "*"}
    if qs.get("*", 0) > 0:
        out |= {n for n in ("br", "gzip") if n not in qs}
    return out


def choose(request: Request, enc: Encoded, lazy_br: bool = True) -> str:
    acc = accepted(request.headers.get("accept-encoding"))
    # lazy_br=False: brug kun brotli, når den allerede er beregnet (statiske data komprimeres i baggrunden)
    if "br" in acc and (lazy_br or enc.has("br")):
        return "br"
    if "gzip" in acc:
        return "gzip"
    return "identity"


def respond(request: Request, enc: Encoded, headers: dict[str, str] | None = None,
            lazy_br: bool = True) -> Response:
    encoding = choose(request, enc, lazy_br)
    h = {"ETag": enc.etag(encoding), "Vary": "Accept-Encoding", **(headers or {})}
    if enc.matches(request.headers.get("if-none-match")):
        return Response(status_code=304, headers=h)
    if encoding != "identity":
        h["Content-Encoding"] = encoding
    return Response(enc.variant(encoding), media_type=enc.media_type, headers=h)
