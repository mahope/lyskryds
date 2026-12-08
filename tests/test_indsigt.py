"""/api/indsigt: fragmentering pr. postdistrikt og de største øer (#20)."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import main


@pytest.fixture(scope="module")
def data():
    main.load_data()
    c = TestClient(main.app)
    r = c.get("/api/indsigt", headers={"Accept-Encoding": "br"})
    assert r.status_code == 200 and r.headers["content-encoding"] == "br"
    return r.json()


def test_noegletal_fra_stats(data):
    assert data["region"] == "fyn"
    assert data["lyskryds"] == main.STATS["lyskryds"]
    assert data["veje_km"] == main.STATS["veje_km"]


def test_distrikter(data):
    rows = {r["navn"]: r for r in data["distrikter"]}
    assert len(rows) > 40
    assert all(r["km"] >= data["min_km"] for r in rows.values())
    odense = rows["5000 Odense C"]
    assert odense["lyskryds"] > 50  # flest lyskryds ligger i Odense C
    assert odense["fragmentering"] > 0.4
    assert rows["5970 Ærøskøbing"]["lyskryds"] == 0 and rows["5970 Ærøskøbing"]["fragmentering"] == 0
    for r in rows.values():
        assert 0 <= r["fragmentering"] <= 1 and 0 <= r["andel_stor_oe"] <= 1
        assert r["fragmentering"] <= 1 - r["andel_stor_oe"] + 1e-9  # den store ø er højst den største
    # hvert lyskryds tælles i præcis ét distrikt (små distrikter er ikke med i listen)
    assert sum(r["lyskryds"] for r in rows.values()) <= main.STATS["lyskryds"]


def test_top_oer(data):
    top = data["top_oer"]
    assert [o["oe"] for o in top] == list(range(10))
    assert top[0]["km"] == pytest.approx(main.STATS["stoerste_oe_km"], abs=0.1)
    assert any("Rudkøbing" in d for d in top[1]["distrikter"])  # Langeland


def test_distriktskoordinater(data):
    for row in data["distrikter"]:
        lon, lat = row["lon"], row["lat"]
        assert 9 < lon < 12 and 54 < lat < 56
        assert main.ROUTER.snap(lon, lat).dist_m < 1, row["navn"]
    rows = data["distrikter"]
    labels = main.ADDR.districts(np.array([r["lon"] for r in rows]), np.array([r["lat"] for r in rows]))
    assert labels == [r["navn"] for r in rows]
    odense = next(r for r in data["distrikter"] if r["navn"] == "5000 Odense C")
    assert 10.3 < odense["lon"] < 10.5 and 55.3 < odense["lat"] < 55.5
