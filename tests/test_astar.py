"""A* (#1) giver samme rute som scipys Dijkstra og bruges kun, hvor den er hurtigst."""

from pathlib import Path

import numpy as np
import pytest

from api import routing
from api.routing import Router

GRAPH = Path("data/fyn/graph.npz")


@pytest.fixture(scope="module")
def router():
    return Router(GRAPH)


def _pairs(r, n=40, seed=7):
    rng = np.random.default_rng(seed)
    nodes = rng.integers(0, r.nv, size=(n, 2))
    return [((float(r.v_lon[i]), float(r.v_lat[i])), (float(r.v_lon[j]), float(r.v_lat[j]))) for i, j in nodes]


@pytest.mark.parametrize("avoid", [True, False])
def test_astar_giver_samme_rute_som_dijkstra(router, monkeypatch, avoid):
    pairs = _pairs(router)
    monkeypatch.setattr(routing, "ASTAR_MAX_M", -1.0)  # kun Dijkstra
    ref = [router.route(a, b, avoid=avoid) for a, b in pairs]
    monkeypatch.setattr(routing, "ASTAR_MAX_EXPANDED", 10**9)
    monkeypatch.setattr(routing, "ASTAR_MAX_EXPANDED_UDEN", 10**9)
    monkeypatch.setattr(Router, "_use_astar", lambda self, *args: True)  # altid A*
    got = [router.route(a, b, avoid=avoid) for a, b in pairs]
    for (a, b), r1, r2 in zip(pairs, ref, got):
        assert ("fejl" in r1) == ("fejl" in r2), (a, b)
        if "fejl" in r1:
            continue
        assert r2["tid_s"] == pytest.approx(r1["tid_s"], abs=0.2), (a, b)
        assert r2["lyskryds"] == r1["lyskryds"], (a, b)
        assert r2["distance_m"] == pytest.approx(r1["distance_m"], rel=0.02, abs=5), (a, b)


def test_astar_bruges_kun_paa_korte_ture_og_samme_oe(router):
    nyborg, middelfart = (10.790238, 55.312702), (9.735533, 55.504578)  # ca. 70 km
    odense_a, odense_b = (10.388, 55.396), (10.42, 55.38)
    sa, sb = router.snap(*odense_a), router.snap(*odense_b)
    assert router._use_astar(False, sa, sb, odense_a, odense_b)
    same = router.e_island[sa.edge] == router.e_island[sb.edge] >= 0
    assert router._use_astar(True, sa, sb, odense_a, odense_b) == bool(same)
    svendborg = (10.6100, 55.0600)
    s1, s2 = router.snap(*nyborg), router.snap(*svendborg)
    assert router._use_astar(False, s1, s2, nyborg, svendborg)
    far = (nyborg[0] + 1.5, nyborg[1])  # ca. 95 km mod øst
    assert not router._use_astar(False, s1, s2, nyborg, far)
    sm = router.snap(*middelfart)
    assert router._use_astar(False, s1, sm, nyborg, middelfart)


def test_loftet_giver_dijkstra(router, monkeypatch):
    a, b = (10.388, 55.396), (10.42, 55.38)
    ref = router.route(a, b, avoid=False)
    monkeypatch.setattr(routing, "ASTAR_MAX_EXPANDED", 5)  # A* opgiver straks
    assert router._astar(False, [(router.e_u[0], 0.0, 0.0)], [(router.e_v[-1], 0.0, 1.0)]) is None
    assert router.route(a, b, avoid=False)["tid_s"] == ref["tid_s"]


def test_buernes_tid_respekterer_maksfart(router):
    # heuristikken er kun gyldig, hvis ingen bue er hurtigere end VMAX
    g = router.g_time.tocoo()
    d = np.hypot((router.v_lon[g.row] - router.v_lon[g.col]) * router._h_cos,
                 router.v_lat[g.row] - router.v_lat[g.col]) * np.radians(1) * routing.EARTH_R
    assert (d / g.data <= routing.VMAX_MS * (1 + 1e-9)).all()
