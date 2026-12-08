"""/api/punkt: klik på kortet -> nærmeste vejpunkt og adresse (#14)."""

import pytest
from fastapi.testclient import TestClient

from api import main


@pytest.fixture(scope="module")
def client():
    main.load_data()
    return TestClient(main.app)


def test_klik_ved_adresse_giver_vejpunkt_og_adresse(client):
    # lige ved Torvet 1, Nyborg
    r = client.get("/api/punkt?p=10.79024,55.31270")
    assert r.status_code == 200
    d = r.json()
    assert d["vej_m"] < 60
    assert "Nyborg" in d["tekst"]
    assert d["adresse"]["afstand_m"] < 300
    # vejpunktet ligger på vejen, dvs. snap fra vejpunktet er ~0 m
    assert main.ROUTER.snap(d["lon"], d["lat"]).dist_m < 0.5


def test_klik_langt_ude_i_vandet_afvises(client):
    r = client.get("/api/punkt?p=11.5,55.9")  # Kattegat
    assert r.status_code == 422


@pytest.mark.parametrize("bad", ["10.0", "a,b", "nan,55"])
def test_ugyldigt_punkt(client, bad):
    assert client.get(f"/api/punkt?p={bad}").status_code == 400


def test_tekst_uden_naer_adresse_er_koordinater():
    assert main._punkt_tekst(10.17015, 55.38383, None) == "Vej ved 55,38383° N, 10,17015° Ø"
    assert main._punkt_tekst(1, 2, {"tekst": "A 1", "afstand_m": 100.0}) == "Nær A 1"
    assert main._punkt_tekst(1, 2, {"tekst": "A 1", "afstand_m": 10.0}) == "A 1"
