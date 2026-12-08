"""Ø-laget i fliser med zoom-afhængig forenkling (#4, #8)."""

import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main
from api.tiles import LEVELS, TILE_ZOOMS, IslandTiles, simplify, tile_of

ISLANDS = Path("data/fyn/islands.geojson")


@pytest.fixture(scope="module")
def tiles():
    return IslandTiles(ISLANDS)


@pytest.fixture(scope="module")
def client():
    main.load_data()
    return TestClient(main.app)


def test_douglas_peucker():
    xy = np.array([[0, 0], [1, 0.1], [2, -0.1], [3, 0], [4, 3], [5, 0]], dtype=float)
    assert simplify(xy, 0.0).tolist() == list(range(6))
    assert simplify(xy, 0.5).tolist() == [0, 3, 4, 5]  # spidsen bevares, små udsving forsvinder


def test_hver_linje_ligger_i_alle_fliser_den_beroerer(tiles):
    # Frontenden henter kun de fliser, udsnittet dækker (web/src/tiles.ts), så hvert punkt
    # af en linje skal ligge i en flise, der indeholder linjen.
    for z in TILE_ZOOMS:
        home: dict[int, set] = {}
        for key, idx in tiles.by_tile[z].items():
            for i in idx.tolist():
                home.setdefault(i, set()).add(key)
        assert len(home) == len(tiles.lines)
        for i, ln in enumerate(tiles.lines):
            x, y = tile_of(ln[:, 0], ln[:, 1], z)
            assert set(zip(x.tolist(), y.tolist())) <= home[i]


def test_oversigten_er_mindre_og_fuld_detalje_er_uaendret(tiles):
    orig = ISLANDS.read_bytes()
    over = json.dumps(tiles.overview(), separators=(",", ":")).encode()
    assert len(over) < len(orig) / 3
    assert any(f["properties"]["id"] == 0 for f in tiles.overview()["features"])
    # fuld detalje: hver linje kommer uforandret med (afrundet til 6 decimaler)
    z = LEVELS["fuld"].tile_z
    got = {json.dumps(line) for (x, y) in tiles.by_tile[z]
           for f in tiles.tile(z, x, y)["features"] for line in f["geometry"]["coordinates"]}
    assert got == {json.dumps(np.round(ln, 6).tolist()) for ln in tiles.lines}


def test_endpoints(client):
    idx = client.get("/api/oer/indeks").json()
    assert idx["km"][0] > 6000
    assert set(idx["fliser"]) == {str(z) for z in TILE_ZOOMS}
    x, y = idx["fliser"]["11"][0]
    r = client.get(f"/api/oer/11/{x}/{y}", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    assert r.json()["features"]
    assert client.get(f"/api/oer/11/{x}/{y}", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get("/api/oer/oversigt").json()["type"] == "FeatureCollection"
    assert client.get("/api/oer/11/0/0").json()["features"] == []  # flise uden indhold
    assert client.get("/api/oer/12/1/1").status_code == 400
    assert client.get("/api/oer/9/600/1").status_code == 400
