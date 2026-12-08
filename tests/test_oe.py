"""/api/oe: ø-info for en adresse: hvilken ø, hvor stor, og vejen til den store ø (#17)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main
from tests.test_routing import make_graph


@pytest.fixture(scope="module")
def client():
    main.load_data()
    return TestClient(main.app)


def test_paa_den_store_oe(client):
    d = client.get("/api/oe?p=10.790238,55.312702").json()  # Torvet 1, Nyborg
    assert d["oe"] == 0
    assert d["km"] > 6000
    assert 0.7 < d["andel"] < 0.9
    assert d["til_stor_oe"] is None
    assert d["til_stoerre_oe"] is None


def test_lille_oe_har_vej_til_den_store(client):
    d = client.get("/api/oe?p=10.70,54.94").json()  # Langeland, næststørste ø
    assert d["oe"] == 1
    t = d["til_stor_oe"]
    assert t["lyskryds"] >= 1  # man kan ikke nå en anden ø uden et lyskryds
    assert t["distance_m"] > 1000 and t["tid_s"] > 60
    assert d["til_stoerre_oe"]["oe"] == 0  # næststørste ø: den nærmeste større er den store


def test_naermeste_stoerre_oe_er_stoerre_og_naermere(client):
    d = client.get("/api/oe?p=10.3830,55.3959").json()  # lille ø i Odense C
    s, b = d["til_stoerre_oe"], d["til_stor_oe"]
    assert s["km"] > d["km"]
    assert (s["lyskryds"], s["tid_s"]) <= (b["lyskryds"], b["tid_s"])


def test_oe_uden_vejforbindelse(client):
    d = client.get("/api/oe?p=10.40,54.88").json()  # Ærø: kun færge
    assert d["oe"] not in (0, -1)
    assert d["til_stor_oe"] is None
    assert d["til_stoerre_oe"] is None


def test_fejl(client):
    assert client.get("/api/oe?p=11.5,55.9").status_code == 422
    assert client.get("/api/oe?p=a,b").status_code == 400


def test_oe_stoerrelse_og_knude_oe_paa_lille_graf(tmp_path):
    # 0 -1(lyskryds)- 2 og 0 -3- 2: uden lyskryds på kant 3 er alt én ø
    r = make_graph(tmp_path, signal_on_short=True)
    assert r.v_island[1] == -1  # lyskrydsnoder hører ikke til en ø
    assert np.isclose(r.island_km.sum(), (640 * 2 + 2400 * 2) / 1000)
    info = r.island_info(10.0005, 55.0)
    assert info["oe"] == 0 and info["til_stor_oe"] is None
