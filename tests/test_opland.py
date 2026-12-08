"""/api/opland: vejene, man kan nå uden at køre gennem et lyskryds (isokron, #18)."""

import pytest
from fastapi.testclient import TestClient

from api import main
from tests.test_routing import A, make_graph


@pytest.fixture(scope="module")
def client():
    main.load_data()
    return TestClient(main.app)


def test_lille_graf_hele_oeen_og_helt_hen_til_lyskrydset(tmp_path):
    # 0 -(640 m)- 1(lyskryds) -(640 m)- 2 og 0 -(2400 m)- 3 -(2400 m)- 2, 10 m/s
    r = make_graph(tmp_path, signal_on_short=True)
    o = r.reachable(*A)
    # alt kan nås: kanterne ind til lyskrydset køres helt hen til det, fra begge sider
    assert o["km"] == pytest.approx(6.08, abs=0.01)
    assert o["kanter"] == 3  # startkanten tælles ikke med


def test_lille_graf_tidsloft(tmp_path):
    r = make_graph(tmp_path, signal_on_short=True)
    o = r.reachable(*A, max_s=100)
    # A ligger 32 m fra knude 0: 608 m mod lyskrydset, 32 m tilbage og 968 m ad den lange vej
    assert o["km"] == pytest.approx(0.608 + 0.032 + 0.968, abs=0.01)


def test_lille_graf_ensretning(tmp_path):
    # den lange vej er ensrettet 2 -> 3 -> 0, så fra A når man kun hen til lyskrydset
    r = make_graph(tmp_path, signal_on_short=True, oneway_long=-1)
    assert r.reachable(*A)["km"] == pytest.approx(0.64, abs=0.01)


def test_lille_graf_rundtur_tilbage_paa_ensrettet_startkant(tmp_path):
    # Start midt på den ensrettede kant 0 -> 3: stykket bag startpunktet nås via en
    # rundtur (3 -> 2 -> 1 -> 0) og skal med, så hele grafen er oplandet.
    r = make_graph(tmp_path, signal_on_short=False, oneway_long=1)
    o = r.reachable(10.005, 55.01)
    assert o["km"] == pytest.approx(6.08, abs=0.01)


def test_tidsloft_giver_voksende_opland(client):
    km = [client.get(f"/api/opland?p=10.79,55.3127&min={m}").json()["properties"]["km"]
          for m in (5, 10, 20)]
    assert 0 < km[0] < km[1] < km[2]


def test_geojson_og_cache_headers(client):
    r = client.get("/api/opland?p=10.79,55.3127&min=5", headers={"Accept-Encoding": "br"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/geo+json")
    assert r.headers["content-encoding"] == "br"
    assert "max-age" in r.headers["cache-control"]
    d = r.json()
    assert d["geometry"]["type"] == "MultiLineString"
    assert d["properties"]["minutter"] == 5 and d["properties"]["oe"] == 0
    lon, lat = d["geometry"]["coordinates"][0][0]
    assert 9.5 < lon < 11.2 and 54.7 < lat < 55.7
    assert client.get("/api/opland?p=10.79,55.3127&min=5",
                      headers={"If-None-Match": r.headers["etag"], "Accept-Encoding": "br"}).status_code == 304


def test_hele_oeen_paa_en_lille_oe(client):
    oe = client.get("/api/oe?p=10.70,54.94").json()  # Langeland
    d = client.get("/api/opland?p=10.70,54.94").json()["properties"]
    assert d["minutter"] is None and d["oe"] == oe["oe"]
    # Øer regnes uden retning; ensretning kan lukke dele af øen af fra et givet punkt
    # (Langeland: ca. 77 %), men oplandet bliver aldrig større end øen.
    assert 0.5 * oe["km"] < d["km"] <= oe["km"] + 0.01


def test_fejl(client):
    assert client.get("/api/opland?p=10.79,55.3127").status_code == 422  # den store ø
    assert client.get("/api/opland?p=10.79,55.3127&min=7").status_code == 400
    assert client.get("/api/opland?p=a,b&min=5").status_code == 400
    assert client.get("/api/opland?p=11.5,55.9&min=5").status_code == 422
