"""FastAPI: ruteberegning, adressesøgning og servering af frontend + ø-data."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from email.utils import formatdate
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.compress import BR_STATIC, Encoded, accepted, respond
from api.geocode import AddressIndex
from api.insight import compute as compute_insight
from api.routing import Router
from api.security import SecurityMiddleware, serverfejl
from api.tiles import TILE_ZOOMS, IslandTiles

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data" / "fyn"))
STATIC_DIR = Path(os.environ.get("STATIC_DIR", ROOT / "web" / "dist"))

# Under uvicorn har kun "uvicorn.error" en handler; et barn af den kommer med i loggen
log = logging.getLogger("uvicorn.error").getChild("lyskryds")


class UdenQuery(logging.Filter):
    """Adgangsloggen får kun stien: query-strengen rummer adresser, ruter og GPS-positioner."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], args[2].split("?", 1)[0], args[3], args[4])
        return True


# uvicorn konfigurerer logningen, før appen importeres, og dictConfig fjerner ikke filtre
logging.getLogger("uvicorn.access").addFilter(UdenQuery())

STATS: dict | None = None
ROUTER: Router | None = None
ADDR: AddressIndex | None = None
TILES: IslandTiles | None = None
READY = False  # først True, når data er loadet og routeren er varmet op
DATA_FILES = ("signals.geojson",)  # øerne hentes som fliser fra /api/oer (#4, #8, #22)
DATA_CACHE: dict[str, tuple[Encoded, str]] = {}  # navn -> (komprimerbart indhold, Last-Modified)
DATA_CACHE_LOCK = threading.Lock()
ROUTE_CACHE_SIZE = 256
ROUTE_DECIMALS = 5  # ca. 1 m; nøglen til rute-cachen og koordinaterne ruten beregnes fra
WARM_TILES = os.environ.get("WARM_TILES", "1") != "0"  # forvarm ø-fliserne efter opstart (slås fra i tests)
MAX_SNAP_M = 3000  # længere fra vejnettet end det ligger punktet uden for regionen


def build_fingerprint() -> str:
    """Kort hash af API-koden, frontendens html-sider (peger på hashede assets) og dataenes
    statistik. Ændres ved ethvert deploy med nyt indhold, så et live-tjek kan se, at den
    nye version kører, og ikke kun at en version kører."""
    h = hashlib.blake2b(digest_size=6)
    for path in [*sorted((ROOT / "api").glob("*.py")), *sorted(STATIC_DIR.glob("*.html")), DATA_DIR / "stats.json"]:
        if path.exists():
            h.update(path.name.encode() + b"\0" + path.read_bytes())
    return h.hexdigest()


BUILD = build_fingerprint()


def _data_cached(name: str) -> tuple[Encoded, str] | None:
    """Del indlæsningen mellem opstartstråden og samtidige kald."""
    with DATA_CACHE_LOCK:
        cached = DATA_CACHE.get(name)
        if cached is None:
            path = DATA_DIR / name
            if not path.exists():
                return None
            cached = (Encoded(path.read_bytes(), "application/geo+json", br_quality=BR_STATIC),
                      formatdate(path.stat().st_mtime, usegmt=True))
            DATA_CACHE[name] = cached
        return cached


def load_data() -> None:
    """Loader graf, adresseindeks og statistik i memory og varmer routeren op."""
    global STATS, ROUTER, ADDR, TILES, READY
    READY = False
    t0 = time.perf_counter()
    if (DATA_DIR / "stats.json").exists():
        STATS = json.loads((DATA_DIR / "stats.json").read_text(encoding="utf-8"))
    # Adresseindekset og vejgrafen er uafhængige; begge skal være klar før health.
    with ThreadPoolExecutor(max_workers=1) as pool:
        address_path = DATA_DIR / "addresses.tsv.gz"
        address_job = pool.submit(AddressIndex, address_path) if address_path.exists() else None
        if (DATA_DIR / "graph.npz").exists():
            ROUTER = Router(DATA_DIR / "graph.npz")
        TILES = IslandTiles(ROUTER) if ROUTER is not None else None
        _tile_cached.cache_clear()
        _tile_index_cached.cache_clear()
        if TILES is not None and WARM_TILES:
            # oversigten (et par sekunder for hele landet) er det første, alle besøgende
            # henter: lav den før health melder klar, så de ikke laver den samtidig
            _tile_cached(None, 0, 0).variant("gzip")
        if address_job is not None:
            ADDR = address_job.result()
    files = {}
    for name in DATA_FILES:
        cached = _data_cached(name)
        if cached is not None:
            enc, _ = cached
            enc.variant("gzip")  # hurtig; brotli (sekunder) laves i baggrunden nedenfor
            files[name] = cached
    _route_cached.cache_clear()
    _oe_cached.cache_clear()
    _indsigt_cached.cache_clear()
    _opland_cached.cache_clear()
    # Varm routeren op efter de øvrige indlæsninger, lige før health melder klar.
    if ROUTER is not None:
        ROUTER.warmup()
    READY = True
    log.info("Data loadet og varmet op på %.1f s", time.perf_counter() - t0)
    threading.Thread(target=_brotli_data, args=(files,), daemon=True, name="brotli-data").start()


def _brotli_data(files: dict) -> None:
    """Brotli-komprimér datafilerne én gang; indtil da får klienterne gzip."""
    # Ø-fliserne: oversigten og de forenklede niveauer tager sekunder at lave for hele
    # landet; de laves her, så de første besøgende får dem færdige og brotli-komprimerede.
    # Fliserne i fuld detalje (mange og hurtige) laves først, når de hentes.
    if TILES is not None and WARM_TILES:
        warm = [z for z in sorted(TILE_ZOOMS) if TILE_ZOOMS[z].decimals < 6]
        keys = [(None, 0, 0)] + [(z, x, y) for z in warm for (x, y) in TILES.by_tile[z]]
        for key in keys:
            _tile_cached(*key).variant("br")
        # første indsigt-kald læser postdistrikterne for alle adresser og holder imens
        # adresseindeksets lås; det sker her i stedet for midt i en søgning
        if ROUTER is not None and ADDR is not None:
            _indsigt_cached()
    for enc, _ in files.values():
        enc.variant("br")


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
app.add_middleware(SecurityMiddleware)
app.add_exception_handler(Exception, serverfejl)


@app.get("/api/adresser")
def adresser(q: str = Query(..., min_length=2, max_length=120), limit: int = Query(8, ge=1, le=20)):
    if ADDR is None:
        raise HTTPException(503, "Adresseindeks mangler")
    return ADDR.search(q, limit=limit)


def _parse_lonlat(s: str) -> tuple[float, float]:
    parts = [float(x) for x in s.split(",")]
    if len(parts) != 2 or not all(map(math.isfinite, parts)):
        raise ValueError(s)
    # Hele Danmark inklusive Bornholm, med lidt plads ved kysterne.
    if not (7.9 <= parts[0] <= 15.3 and 54.5 <= parts[1] <= 57.9):
        raise HTTPException(422, "Koordinaterne ligger uden for Danmark")
    return round(parts[0], ROUTE_DECIMALS), round(parts[1], ROUTE_DECIMALS)


@lru_cache(maxsize=ROUTE_CACHE_SIZE)
def _route_cached(a: tuple[float, float], b: tuple[float, float], no_motorway: bool = False) -> Encoded:
    """Begge ruter som færdigt JSON-body. Fejl (HTTPException) caches ikke."""
    uden = ROUTER.route(a, b, avoid=True, no_motorway=no_motorway)
    normal = ROUTER.route(a, b, avoid=False, no_motorway=no_motorway)
    if "fejl" in uden:
        raise HTTPException(422, uden["fejl"])
    if max(uden["snap_m"]) > MAX_SNAP_M:
        raise HTTPException(422, "Adressen ligger for langt fra vejnettet i regionen")
    body = json.dumps({"uden_lyskryds": uden, "normal": normal},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return Encoded(body, "application/json")


@app.get("/api/rute")
def rute(request: Request, fra: str = Query(..., description="lon,lat"),
         til: str = Query(..., description="lon,lat"),
         undgaa: str | None = Query(None, description="'motorvej' undgår motorveje og -ramper (#19)")):
    if ROUTER is None:
        raise HTTPException(503, "Routing-graf mangler")
    try:
        a, b = _parse_lonlat(fra), _parse_lonlat(til)
    except ValueError:
        raise HTTPException(400, "fra/til skal være 'lon,lat'")
    if undgaa not in (None, "", "motorvej"):
        raise HTTPException(400, "undgaa kan kun være 'motorvej'")
    # Ruten afhænger kun af data i imaget, så den må gerne caches en time
    return respond(request, _route_cached(a, b, undgaa == "motorvej"), {"Cache-Control": "public, max-age=3600"})




def _punkt_tekst(lon: float, lat: float, adr: dict | None) -> str:
    if adr and adr["afstand_m"] <= 60:
        return adr["tekst"]
    if adr and adr["afstand_m"] <= 300:
        return f"Nær {adr['tekst']}"
    return f"Vej ved {lat:.5f}° N, {lon:.5f}° Ø".replace(".", ",")


@app.get("/api/punkt")
def punkt(p: str = Query(..., description="lon,lat, fx et klik på kortet")):
    """Nærmeste punkt på vejnettet og en læsbar betegnelse (nærmeste adresse)."""
    if ROUTER is None:
        raise HTTPException(503, "Routing-graf mangler")
    try:
        lon, lat = _parse_lonlat(p)
    except ValueError:
        raise HTTPException(400, "p skal være 'lon,lat'")
    vlon, vlat, s = ROUTER.snap_point(lon, lat)
    if s.dist_m > MAX_SNAP_M:
        raise HTTPException(422, "Punktet ligger for langt fra vejnettet i regionen")
    adr = ADDR.nearest(vlon, vlat) if ADDR is not None else None
    return {"lon": round(vlon, 6), "lat": round(vlat, 6), "vej_m": round(s.dist_m, 1),
            "tekst": _punkt_tekst(vlon, vlat, adr), "adresse": adr}


@lru_cache(maxsize=ROUTE_CACHE_SIZE)
def _oe_cached(lon: float, lat: float) -> tuple[dict, Encoded]:
    info = ROUTER.island_info(lon, lat, max_snap_m=MAX_SNAP_M)
    body = json.dumps(info, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return info, Encoded(body, "application/json")


@app.get("/api/oe")
def oe(request: Request, p: str = Query(..., description="lon,lat, fx en valgt adresse")):
    """Den lyskryds-fri ø et punkt ligger på, dens størrelse og vejen til større øer."""
    if ROUTER is None:
        raise HTTPException(503, "Routing-graf mangler")
    try:
        lon, lat = _parse_lonlat(p)
    except ValueError:
        raise HTTPException(400, "p skal være 'lon,lat'")
    info, enc = _oe_cached(lon, lat)
    if info["snap_m"] > MAX_SNAP_M:
        raise HTTPException(422, "Punktet ligger for langt fra vejnettet i regionen")
    return respond(request, enc, {"Cache-Control": "no-cache"})


OPLAND_MINUTTER = (5, 10, 20, 30)
OPLAND_HELE_OE_MAX_KM = 2000  # "hele øen" kun for øer, der kan tegnes i ét hug


@lru_cache(maxsize=64)
def _opland_cached(lon: float, lat: float, minutter: int | None) -> Encoded:
    if ROUTER.snap(lon, lat).dist_m > MAX_SNAP_M:
        raise HTTPException(422, "Punktet ligger for langt fra vejnettet i regionen")
    if minutter is None:
        info, _ = _oe_cached(lon, lat)
        if info.get("oe") is not None and info["oe"] >= 0 and info["km"] > OPLAND_HELE_OE_MAX_KM:
            raise HTTPException(422, "Øen er for stor til at vise hele; vælg et tidsloft")
    r = ROUTER.reachable(lon, lat, None if minutter is None else minutter * 60)
    body = {"type": "Feature",
            "geometry": {"type": "MultiLineString", "coordinates": r["lines"]},
            "properties": {"minutter": minutter, "km": r["km"], "kanter": r["kanter"],
                           "oe": r["oe"], "snap_m": r["snap_m"]}}
    return Encoded(json.dumps(body, separators=(",", ":")).encode("utf-8"), "application/geo+json")


@app.get("/api/opland")
def opland(request: Request, p: str = Query(..., description="lon,lat"),
           min: int | None = Query(None, description="tidsloft i minutter (5, 10, 20, 30); udeladt = hele øen")):
    """Vejene, man kan nå fra punktet uden at køre gennem et lyskryds (isokron, #18)."""
    if ROUTER is None:
        raise HTTPException(503, "Routing-graf mangler")
    try:
        lon, lat = _parse_lonlat(p)
    except ValueError:
        raise HTTPException(400, "p skal være 'lon,lat'")
    if min is not None and min not in OPLAND_MINUTTER:
        raise HTTPException(400, f"min skal være en af {', '.join(map(str, OPLAND_MINUTTER))}")
    return respond(request, _opland_cached(lon, lat, min), {"Cache-Control": "public, max-age=3600"})


@lru_cache(maxsize=4096)  # rummer alle fliser for hele Danmark
def _tile_cached(z: int | None, x: int, y: int) -> Encoded:
    fc = TILES.overview() if z is None else TILES.tile(z, x, y)
    return Encoded(json.dumps(fc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                   "application/geo+json", br_quality=BR_STATIC)


EMPTY_TILE = Encoded(b'{"type":"FeatureCollection","features":[]}', "application/geo+json")


def _tile_response(request: Request, z: int | None, x: int = 0, y: int = 0):
    if TILES is None:
        raise HTTPException(503, "Ø-data mangler")
    # fliser uden veje (havet, udlandet) er ens og må ikke fylde LRU-cachen, så en
    # crawler ikke kan skubbe oversigten og de forvarmede fliser ud
    if z is not None and (x, y) not in TILES.by_tile[z]:
        return respond(request, EMPTY_TILE, {"Cache-Control": "public, max-age=3600"}, fingerprint=BUILD)
    # brotli (kvalitet 11) laves i baggrunden; indtil da gzip
    return respond(request, _tile_cached(z, x, y), {"Cache-Control": "public, max-age=3600"},
                   lazy_br=False, fingerprint=BUILD)


@app.get("/api/oer/oversigt")
def oer_oversigt(request: Request):
    """Alle øer, forenklet til kortzoom under 8 (#4)."""
    return _tile_response(request, None)


@lru_cache(maxsize=1)
def _tile_index_cached() -> Encoded:
    body = json.dumps(TILES.index(), separators=(",", ":")).encode("utf-8")
    return Encoded(body, "application/json")


@app.get("/api/oer/indeks")
def oer_indeks(request: Request):
    """Km vej pr. ø-id (km[id]) og fliserne med indhold pr. flise-zoom, så kortet kender
    øernes størrelse og kun henter fliser, der findes."""
    if TILES is None:
        raise HTTPException(503, "Ø-data mangler")
    return respond(request, _tile_index_cached(), {"Cache-Control": "public, max-age=3600"}, fingerprint=BUILD)


@app.get("/api/oer/{z}/{x}/{y}")
def oer_flise(request: Request, z: int, x: int, y: int):
    """Øernes linjer i én web-mercator-flise (#8): z=9 og z=10 forenklet, z=11 fuld detalje."""
    if z not in TILE_ZOOMS:
        raise HTTPException(400, f"z skal være en af {', '.join(map(str, sorted(TILE_ZOOMS)))}")
    if not (0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise HTTPException(400, "x/y uden for flisenettet")
    return _tile_response(request, z, x, y)


@lru_cache(maxsize=1)
def _indsigt_cached() -> Encoded:
    body = compute_insight(ROUTER, ADDR, STATS)
    return Encoded(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), "application/json",
                   br_quality=BR_STATIC)  # beregnes én gang


@app.get("/api/indsigt")
def indsigt(request: Request):
    """Tal til indsigt-siden (#20): fragmentering pr. postdistrikt og de største øer."""
    if ROUTER is None or ADDR is None:
        raise HTTPException(503, "Data mangler")
    return respond(request, _indsigt_cached(), {"Cache-Control": "public, max-age=3600"})


@app.get("/api/health")
def health():
    if not READY:
        return JSONResponse({"status": "loader", "build": BUILD}, status_code=503)
    return {"status": "ok", "region": STATS["region"] if STATS else None, "build": BUILD}


@app.get("/api/stats")
def stats():
    if not STATS:
        raise HTTPException(404, "Ingen data bygget endnu")
    return STATS


@app.api_route("/data/{name}", methods=["GET", "HEAD"])
def data_file(request: Request, name: str):
    if name not in DATA_FILES:
        raise HTTPException(404)
    headers = {"Cache-Control": "public, max-age=3600"}
    cached = _data_cached(name)
    if cached is None:
        raise HTTPException(404)
    enc, last_modified = cached
    # brotli bruges først, når baggrundstråden har lavet den (ellers gzip)
    return respond(request, enc, {**headers, "Last-Modified": last_modified},
                   lazy_br=False, fingerprint=BUILD)


class Frontend(StaticFiles):
    """Vite-bygget: filer i assets/ har hash i navnet og må caches for altid. HTML-siderne
    peger på de hashede filer og skal altid genvalideres; uden header kan en browser
    heuristisk cache en gammel side (ud fra Last-Modified), der efter et deploy peger på
    assets, som ikke findes længere. Assets fik før kun Cloudflares 4 timers browser-cache.
    JS og CSS kan være forkomprimeret med brotli ved build; øvrige klienter får som før gzip."""

    async def get_response(self, path, scope):
        immutable = path.startswith("assets/")
        media_type = {".js": "text/javascript", ".css": "text/css"}.get(Path(path).suffix) if immutable else None
        resp = None
        if media_type:
            request = Request(scope)
            # Behold almindelig FileResponse til byte-intervaller og builds uden sidefiler.
            if "range" not in request.headers and "br" in accepted(request.headers.get("accept-encoding")):
                try:
                    resp = await super().get_response(path + ".br", scope)
                except StarletteHTTPException as exc:
                    if exc.status_code != 404:
                        raise
                if resp is not None and resp.status_code == 200:
                    resp.headers["Content-Encoding"] = "br"
                    resp.headers["Content-Type"] = media_type + "; charset=utf-8"
        if resp is None:
            resp = await super().get_response(path, scope)
        if resp.status_code in (200, 304):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable" if immutable else "no-cache"
            if media_type:
                resp.headers.add_vary_header("Accept-Encoding")
        return resp


@app.get("/indsigt", include_in_schema=False)
def indsigt_side():
    return RedirectResponse("/indsigt.html", status_code=308)


@app.get("/om", include_in_schema=False)
def om_side():
    return RedirectResponse("/om.html", status_code=308)


if STATIC_DIR.exists():
    app.mount("/", Frontend(directory=STATIC_DIR, html=True), name="static")
else:
    @app.get("/")
    def no_frontend():
        return JSONResponse({"status": "ok", "note": "frontend ikke bygget (web/dist mangler)"})
