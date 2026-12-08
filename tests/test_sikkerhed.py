"""Sikkerhedsheadere, klientbudget og koordinatgrænser."""
import pytest
from fastapi.testclient import TestClient

from api import main


@pytest.mark.parametrize("url", ["/", "/api/health", "/api/findes-ikke"])
def test_sikkerhedsheadere(url):
    r = TestClient(main.app).get(url)
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert "worker-src blob: 'self'" in csp
    assert "https://tiles.openfreemap.org" in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_klientbudget_paa_tvaers_af_endpoints():
    a = TestClient(main.app, client=("192.0.2.1", 123))
    b = TestClient(main.app, client=("192.0.2.2", 123))
    for _ in range(10):
        for path in ("/api/rute", "/api/opland", "/api/punkt"):
            assert a.get(path).status_code == 422  # manglende parametre
    r = a.get("/api/punkt")
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0
    assert r.headers["cache-control"] == "no-store"
    assert "detail" in r.json()
    assert b.get("/api/punkt").status_code == 422
    assert a.get("/api/health").status_code != 429


@pytest.mark.parametrize("path", [
    "/api/rute?fra=0,0&til=10,55",
    "/api/rute?fra=10,55&til=16,55",
    "/api/punkt?p=10,58",
    "/api/opland?p=10,54",
    "/api/oe?p=0,55",
])
def test_bbox_foer_routing(monkeypatch, path):
    # Ingen grafmetoder må kaldes for punkter uden for Danmark.
    monkeypatch.setattr(main, "ROUTER", object())
    r = TestClient(main.app, client=("192.0.2.3", 123)).get(path)
    assert r.status_code == 422
    assert "Danmark" in r.json()["detail"]


def test_budget_genopfyldes(monkeypatch):
    from api import security

    now = 100.0
    monkeypatch.setattr(security, "monotonic", lambda: now)
    budget = security.Klientbudget(capacity=30)
    for _ in range(30):
        assert budget.retry_after("klient") == 0
    assert budget.retry_after("klient") == 2
    now += 1
    assert budget.retry_after("klient") == 1
    now += 1
    assert budget.retry_after("klient") == 0
    now += 60
    assert budget.retry_after("klient") == 0
