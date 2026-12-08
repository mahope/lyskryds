"""FastAPI: ruteberegning, adressesøgning og servering af frontend + ø-data."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.geocode import AddressIndex
from api.routing import Router

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data" / "fyn"))
STATIC_DIR = Path(os.environ.get("STATIC_DIR", ROOT / "web" / "dist"))

log = logging.getLogger("lyskryds")

STATS: dict | None = None
ROUTER: Router | None = None
ADDR: AddressIndex | None = None
READY = False  # først True, når data er loadet og routeren er varmet op


def load_data() -> None:
    """Loader graf, adresseindeks og statistik i memory og varmer routeren op."""
    global STATS, ROUTER, ADDR, READY
    READY = False
    t0 = time.perf_counter()
    if (DATA_DIR / "stats.json").exists():
        STATS = json.loads((DATA_DIR / "stats.json").read_text(encoding="utf-8"))
    if (DATA_DIR / "graph.npz").exists():
        ROUTER = Router(DATA_DIR / "graph.npz")
        ROUTER.warmup()
    if (DATA_DIR / "addresses.tsv.gz").exists():
        ADDR = AddressIndex(DATA_DIR / "addresses.tsv.gz")
    READY = True
    log.info("Data loadet og varmet op på %.1f s", time.perf_counter() - t0)


def _log_load_fejl(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        log.error("Load af data fejlede; health forbliver 503", exc_info=task.exception())


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Loades i en tråd, så event-loopen kan svare (health = 503) imens.
    task = asyncio.create_task(asyncio.to_thread(load_data))
    task.add_done_callback(_log_load_fejl)
    yield
    # Tråden kan ikke afbrydes, men vi venter ikke på den ved nedlukning.
    task.cancel()


app = FastAPI(title="Lyskryds", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


@app.get("/api/adresser")
def adresser(q: str = Query(..., min_length=2, max_length=120), limit: int = Query(8, ge=1, le=20)):
    if ADDR is None:
        raise HTTPException(503, "Adresseindeks mangler")
    return ADDR.search(q, limit=limit)


@app.get("/api/rute")
def rute(fra: str = Query(..., description="lon,lat"), til: str = Query(..., description="lon,lat")):
    if ROUTER is None:
        raise HTTPException(503, "Routing-graf mangler")
    try:
        a = tuple(float(x) for x in fra.split(","))
        b = tuple(float(x) for x in til.split(","))
        assert len(a) == 2 and len(b) == 2
    except (ValueError, AssertionError):
        raise HTTPException(400, "fra/til skal være 'lon,lat'")
    uden = ROUTER.route(a, b, avoid=True)
    normal = ROUTER.route(a, b, avoid=False)
    if "fejl" in uden:
        raise HTTPException(422, uden["fejl"])
    if max(uden["snap_m"]) > 3000:
        raise HTTPException(422, "Adressen ligger for langt fra vejnettet i regionen")
    return {"uden_lyskryds": uden, "normal": normal}


@app.get("/api/health")
def health():
    if not READY:
        return JSONResponse({"status": "loader"}, status_code=503)
    return {"status": "ok", "region": STATS["region"] if STATS else None}


@app.get("/api/stats")
def stats():
    if not STATS:
        raise HTTPException(404, "Ingen data bygget endnu")
    return STATS


@app.get("/data/{name}")
def data_file(name: str):
    if name not in ("islands.geojson", "signals.geojson"):
        raise HTTPException(404)
    path = DATA_DIR / name
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="application/geo+json",
                        headers={"Cache-Control": "public, max-age=3600"})


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
else:
    @app.get("/")
    def no_frontend():
        return JSONResponse({"status": "ok", "note": "frontend ikke bygget (web/dist mangler)"})
