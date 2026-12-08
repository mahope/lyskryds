"""Vejvisning (#15) og "undgå motorvej" (#19)."""

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main, routing
from api.directions import directions, turn_text
from api.routing import Router

NAMES = np.array(["Vestergade", "Kongensgade", "160"])
COS = 0.57
NYBORG, MIDDELFART = (10.790238, 55.312702), (9.735533, 55.504578)


def line(*pts):
    return np.array(pts, dtype=float)


def test_sving_til_hoejre_venstre_og_ligeud():
    # mod nord, så mod øst (højre), så mod nord igen (venstre), så videre mod nord
    north = line([10.0, 55.0], [10.0, 55.001])
    east = line([10.0, 55.001], [10.002, 55.001])
    north2 = line([10.002, 55.001], [10.002, 55.002])
    north3 = line([10.002, 55.002], [10.002, 55.003])
    steps = directions([(0, 110, north), (1, 128, east), (0, 111, north2), (2, 111, north3)], NAMES, COS)
    assert [s["tekst"] for s in steps] == [
        "Kør ad Vestergade", "Drej til højre ad Kongensgade", "Drej til venstre ad Vestergade", "Fortsæt ad rute 160"]
    assert [s["m"] for s in steps] == [110, 128, 111, 111]


def test_samme_vej_laegges_sammen_og_korte_mellemstykker_forsvinder():
    a = line([10.0, 55.0], [10.0, 55.001])
    b = line([10.0, 55.001], [10.0, 55.0012])
    c = line([10.0, 55.0012], [10.0, 55.003])
    steps = directions([(0, 110, a), (0, 50, a), (2, 22, b), (0, 200, c)], NAMES, COS)
    assert len(steps) == 1 and steps[0]["m"] == 382 and steps[0]["navn"] == "Vestergade"


def test_uden_navn_og_skarpe_sving():
    assert turn_text(10) == "Fortsæt ad"
    assert turn_text(-45) == "Hold til venstre ad"
    assert turn_text(95) == "Drej til højre ad"
    assert turn_text(-170) == "Drej skarpt til venstre ad"
    steps = directions([(-1, 40, line([10.0, 55.0], [10.0, 55.0004]))], NAMES, COS)
    assert steps == [{"tekst": "Kør ad vej uden navn", "navn": None, "m": 40}]


@pytest.fixture(scope="module")
def router():
    return Router(Path("data/fyn/graph.npz"))


def test_rutens_vejvisning_summerer_til_distancen(router):
    for avoid in (True, False):
        r = router.route(NYBORG, MIDDELFART, avoid=avoid)
        steps = r["vejvisning"]
        assert steps[0]["tekst"].startswith("Kør ad")
        assert sum(s["m"] for s in steps) == pytest.approx(r["distance_m"], abs=len(steps))
        assert all(s["m"] > 0 for s in steps)


def _edges_on_route(router, r):
    """Kanterne under rutens geometri (midtpunkter mellem knæk snappes til nærmeste kant)."""
    c = np.array(r["geometri"]["coordinates"])
    mid = (c[1:] + c[:-1]) / 2
    return {router.snap(float(x), float(y)).edge for x, y in mid[::3]}


@pytest.mark.parametrize("avoid", [True, False])
@pytest.mark.parametrize("astar", [True, False])
def test_undgaa_motorvej(router, monkeypatch, avoid, astar):
    if not astar:
        monkeypatch.setattr(routing, "ASTAR_MAX_M", -1.0)
    mw = router.motorway_edges()
    assert mw.any()
    normal = router.route(NYBORG, MIDDELFART, avoid=avoid)
    r = router.route(NYBORG, MIDDELFART, avoid=avoid, no_motorway=True)
    assert mw[list(_edges_on_route(router, normal))].any()  # E20 er hurtigst
    assert not mw[list(_edges_on_route(router, r))].any()
    assert r["tid_s"] > normal["tid_s"]


def test_astar_og_dijkstra_ens_uden_motorvej(router, monkeypatch):
    a, b = (10.388, 55.396), (10.60, 55.06)  # Odense-Svendborg
    r1 = router.route(a, b, avoid=False, no_motorway=True)
    monkeypatch.setattr(routing, "ASTAR_MAX_M", -1.0)
    r2 = router.route(a, b, avoid=False, no_motorway=True)
    assert r1["tid_s"] == pytest.approx(r2["tid_s"], abs=0.2)


def test_api_undgaa():
    main.load_data()
    c = TestClient(main.app)
    q = f"fra={NYBORG[0]},{NYBORG[1]}&til={MIDDELFART[0]},{MIDDELFART[1]}"
    r0 = c.get(f"/api/rute?{q}").json()
    r1 = c.get(f"/api/rute?{q}&undgaa=motorvej").json()
    assert r1["normal"]["tid_s"] > r0["normal"]["tid_s"]
    assert r1["normal"]["vejvisning"]
    assert c.get(f"/api/rute?{q}&undgaa=bro").status_code == 400


def test_undgaa_motorvej_snapper_ikke_til_motorvejen(router):
    # punktet ligger tættest på E20; med "undgå motorvej" skal start og mål på en anden vej
    ved_e20 = (10.4706, 55.3524)
    mw = router.motorway_mask()
    assert mw[router.snap(*ved_e20).edge]
    s = router.snap(*ved_e20, exclude=mw)
    assert not mw[s.edge] and s.dist_m < 2000
    r = router.route(ved_e20, NYBORG, avoid=False, no_motorway=True)
    assert "fejl" not in r
    r = router.route(NYBORG, ved_e20, avoid=True, no_motorway=True)
    assert "fejl" not in r


def test_kort_foerste_trin_laegges_ind_i_det_naeste():
    stub = line([10.0, 55.0], [10.0001, 55.0])
    north = line([10.0001, 55.0], [10.0001, 55.002])
    steps = directions([(1, 6, stub), (0, 222, north)], NAMES, COS)
    assert steps == [{"tekst": "Kør ad Vestergade", "navn": "Vestergade", "m": 228}]
