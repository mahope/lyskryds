"""Cache-headers for frontenden: hashede assets for altid, HTML altid genvalideret."""

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(tmp_path_factory, monkeypatch_module):
    dist = tmp_path_factory.mktemp("dist")
    (dist / "assets").mkdir()
    (dist / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (dist / "indsigt.html").write_text("<!doctype html><title>y</title>", encoding="utf-8")
    (dist / "assets" / "main-abc123.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch_module.setenv("STATIC_DIR", str(dist))
    from api import main
    m = importlib.reload(main)  # STATIC_DIR læses ved import
    yield TestClient(m.app)
    monkeypatch_module.delenv("STATIC_DIR")
    importlib.reload(main)


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_html_genvalideres(client):
    for url in ("/", "/indsigt.html"):
        r = client.get(url)
        assert r.status_code == 200
        assert r.headers["cache-control"] == "no-cache"


def test_hashede_assets_caches_for_altid(client):
    r = client.get("/assets/main-abc123.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]
    r2 = client.get("/assets/main-abc123.js", headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304 and "immutable" in r2.headers["cache-control"]


def test_indsigt_uden_html(client):
    r = client.get("/indsigt", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "/indsigt.html"


def test_ukendt_fil_er_404_uden_cache(client):
    r = client.get("/assets/findes-ikke.js")
    assert r.status_code == 404
    assert "immutable" not in r.headers.get("cache-control", "")
