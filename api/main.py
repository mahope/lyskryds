"""FastAPI: ruteberegning, adressesøgning og servering af frontend + ø-data."""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data" / "fyn"))
STATIC_DIR = Path(os.environ.get("STATIC_DIR", ROOT / "web" / "dist"))

app = FastAPI(title="Lyskryds", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)

STATS: dict | None = None
if (DATA_DIR / "stats.json").exists():
    STATS = json.loads((DATA_DIR / "stats.json").read_text(encoding="utf-8"))


@app.get("/api/health")
def health():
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
