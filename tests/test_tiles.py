"""Ø-laget i fliser med zoom-afhængig forenkling (#4, #8)."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main
from api.tiles import LEVELS, TILE_ZOOMS, IslandTiles, clip, simplify, tile_bounds, tile_of


@pytest.fixture(scope="module")
def tiles():
    main.load_data()
    return IslandTiles(main.ROUTER)


def lines(tiles):
    """Ø-lagets linjer: én pr. kant i grafen, i fuld opløsning."""
    return [tiles.r.edge_coords(i) for i in range(len(tiles.owner))]


@pytest.fixture(scope="module")
def client():
    main.load_data()
    return TestClient(main.app)


def test_douglas_peucker():
    xy = np.array([[0, 0], [1, 0.1], [2, -0.1], [3, 0], [4, 3], [5, 0]], dtype=float)
    assert simplify(xy, 0.0).tolist() == list(range(6))
    assert simplify(xy, 0.5).tolist() == [0, 3, 4, 5]  # spidsen bevares, små udsving forsvinder


def test_douglas_peucker_maaler_til_segmentet():
    # punkt 1 ligger på linjen gennem 0 og 2, men langt ud over enden: skal bevares
    xy = np.array([[0, 0], [10, 0], [1, 0]], dtype=float)
    assert simplify(xy, 0.5).tolist() == [0, 1, 2]


def test_klipning():
    ln = np.array([[-1.0, 0.5], [0.5, 0.5], [0.5, 2.0], [0.8, 0.2]])
    parts = clip(ln, 0, 0, 1, 1)
    assert len(parts) == 2
    assert np.allclose(parts[0], [[0.0, 0.5], [0.5, 0.5], [0.5, 1.0]])
    assert np.allclose(parts[1], [[0.5 + 0.3 / 1.8, 1.0], [0.8, 0.2]])  # (0.5,2)-(0.8,0.2) skærer y=1
    inside = np.array([[0.1, 0.1], [0.9, 0.9]])
    assert clip(inside, 0, 0, 1, 1)[0] is inside
    assert clip(np.array([[2.0, 2.0], [3.0, 3.0]]), 0, 0, 1, 1) == []


def length(coords) -> float:
    c = np.asarray(coords)
    return float(np.hypot(*np.diff(c, axis=0).T).sum())


def test_fuld_detalje_er_hele_vejnettet_uden_dubletter(tiles):
    # Klippet i fliser skal den samlede længde være præcis den oprindelige: intet mangler
    # ved kanterne, og intet er med to gange.
    z = LEVELS["fuld"].tile_z
    got = sum(length(line) for (x, y) in tiles.by_tile[z]
              for f in tiles.tile(z, x, y)["features"] for line in f["geometry"]["coordinates"])
    assert got == pytest.approx(sum(length(ln) for ln in lines(tiles)), rel=1e-6)


def test_hver_linje_ligger_i_alle_fliser_den_beroerer(tiles):
    # Frontenden henter kun de fliser, udsnittet dækker (web/src/tiles.ts), så hvert punkt
    # af en linje skal ligge i en flise, der indeholder linjen.
    for z in TILE_ZOOMS:
        home: dict[int, set] = {}
        for key, idx in tiles.by_tile[z].items():
            for i in idx.tolist():
                home.setdefault(i, set()).add(key)
        all_lines = lines(tiles)
        assert len(home) == len(all_lines)
        for i, ln in enumerate(all_lines):
            x, y = tile_of(ln[:, 0], ln[:, 1], z)
            assert set(zip(x.tolist(), y.tolist())) <= home[i]


def test_oversigten_er_mindre_og_fliser_holder_sig_inden_for_kanten(tiles):
    orig = json.dumps(tiles.collection(None, LEVELS["fuld"]), separators=(",", ":")).encode()
    over = json.dumps(tiles.overview(), separators=(",", ":")).encode()
    assert len(over) < len(orig) / 2
    assert any(f["properties"]["id"] == 0 for f in tiles.overview()["features"])
    # en flise indeholder kun punkter inden for sine grænser
    z = LEVELS["fuld"].tile_z
    x, y = next(iter(tiles.by_tile[z]))
    w, so, e, n = tile_bounds(z, x, y)
    pts = np.array([p for f in tiles.tile(z, x, y)["features"] for line in f["geometry"]["coordinates"] for p in line])
    assert (pts[:, 0] >= w - 1e-6).all() and (pts[:, 0] <= e + 1e-6).all()
    assert (pts[:, 1] >= so - 1e-6).all() and (pts[:, 1] <= n + 1e-6).all()


def test_endpoints(client):
    idx = client.get("/api/oer/indeks").json()
    assert idx["km"][0] > 6000
    assert set(idx["fliser"]) == {str(z) for z in TILE_ZOOMS}
    assert idx["niveauer"] == [[0.0, None], [8.0, 9], [10.0, 10], [12.0, 11]]
    x, y = idx["fliser"]["11"][0]
    r = client.get(f"/api/oer/11/{x}/{y}", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    assert r.json()["features"]
    assert main.BUILD in r.headers["etag"]
    assert client.get(f"/api/oer/11/{x}/{y}", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get("/api/oer/oversigt").json()["type"] == "FeatureCollection"
    before = main._tile_cached.cache_info().currsize
    for x in range(5):  # fliser uden indhold: tomme svar, der ikke fylder cachen
        assert client.get(f"/api/oer/11/{x}/0").json()["features"] == []
    assert main._tile_cached.cache_info().currsize == before
    assert client.get("/api/oer/12/1/1").status_code == 400
    assert client.get("/api/oer/9/600/1").status_code == 400
