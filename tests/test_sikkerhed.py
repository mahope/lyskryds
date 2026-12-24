"""Sikkerhedsheadere, klientbudget og koordinatgrænser."""
import pytest
from fastapi.testclient import TestClient

from api import main, security


@pytest.mark.parametrize("url", ["/", "/api/health", "/api/findes-ikke"])
def test_sikkerhedsheadere(url):
    r = TestClient(main.app).get(url)
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp
    assert "worker-src blob: 'self'" in csp
    assert "https://tiles.openfreemap.org" in csp
    direktiver = dict(d.strip().split(" ", 1) for d in csp.split(";"))
    assert direktiver["script-src"] == "'self' https://stats.mahoje.dk"
    assert direktiver["connect-src"] == "'self' https://tiles.openfreemap.org https://stats.mahoje.dk"
    assert csp.count("stats.mahoje.dk") == 2  # kun script og kald
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_sikkerhedsheadere_ved_uventet_serverfejl(monkeypatch):
    def fejl():
        raise RuntimeError("Syntetisk testfejl")

    monkeypatch.setattr(main, "ROUTER", object())
    monkeypatch.setattr(main, "ADDR", object())
    monkeypatch.setattr(main, "_indsigt_cached", fejl)
    r = TestClient(main.app, raise_server_exceptions=False).get("/api/indsigt")
    assert r.status_code == 500
    assert "Syntetisk testfejl" not in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_klientbudget_paa_tvaers_af_endpoints(monkeypatch):
    now = security.monotonic()
    monkeypatch.setattr(security, "monotonic", lambda: now)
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


def test_betroet_proxy_giver_separate_klientbudgetter(monkeypatch):
    from uvicorn import Config

    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "192.0.2.10")
    config = Config(main.app, proxy_headers=True)
    config.load()
    proxy = TestClient(config.loaded_app, client=("192.0.2.10", 123))
    direct = TestClient(config.loaded_app, client=("192.0.2.11", 123))
    first = {"X-Forwarded-For": "198.51.100.1"}
    second = {"X-Forwarded-For": "198.51.100.2"}
    now = security.monotonic()
    monkeypatch.setattr(security, "monotonic", lambda: now)
    for _ in range(30):
        assert proxy.get("/api/punkt", headers=first).status_code == 422
        assert direct.get("/api/punkt", headers=second).status_code == 422
    assert proxy.get("/api/punkt", headers=first).status_code == 429
    assert proxy.get("/api/punkt", headers=second).status_code == 422
    assert direct.get("/api/punkt", headers=second).status_code == 429
