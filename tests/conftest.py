import os

import pytest

# Forvarmning af ø-fliserne ville konkurrere om CPU'en med testene.
# Fliserne laves stadig, når de hentes.
os.environ.setdefault("WARM_TILES", "0")

from fastapi.testclient import TestClient

from api import main


def _ryd_svarcaches():
    for cache in (main._route_cached, main._oe_cached, main._opland_cached,
                  main._tile_cached, main._indsigt_cached):
        cache.cache_clear()


@pytest.fixture(scope="session")
def fyn_data():
    # Bevar den rigtige indlæsning, men isolér api.main's globale tilstand fra
    # preload-testene, som selv skal kunne indlæse data og teste opstarten.
    with pytest.MonkeyPatch.context() as mp:
        for navn in ("STATS", "ROUTER", "ADDR", "TILES", "READY"):
            mp.setattr(main, navn, getattr(main, navn))
        mp.setattr(main, "DATA_CACHE", {})
        main.load_data()
        for enc, _ in main.DATA_CACHE.values():
            enc.variant("br")
        data = {navn: getattr(main, navn) for navn in
                ("STATS", "ROUTER", "ADDR", "TILES", "READY", "DATA_CACHE")}
        _ryd_svarcaches()
    return data


@pytest.fixture(scope="session")
def router(fyn_data):
    # Grafen læses kun; routing-testene ændrer algoritmevalg via monkeypatch.
    return fyn_data["ROUTER"]


@pytest.fixture
def client(fyn_data, monkeypatch):
    for navn, vaerdi in fyn_data.items():
        monkeypatch.setattr(main, navn, vaerdi)
    # Hver test får kolde svarcaches, så tidligere kald ikke kan skjule fejl.
    _ryd_svarcaches()
    c = TestClient(main.app)
    try:
        yield c
    finally:
        c.close()
        _ryd_svarcaches()
