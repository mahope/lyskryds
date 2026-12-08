"""Cache-headers for frontenden: hashede assets for altid, HTML altid genvalideret."""

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.routing import Mount

from api import main


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    dist = tmp_path_factory.mktemp("dist")
    (dist / "assets").mkdir()
    (dist / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    (dist / "indsigt.html").write_text("<!doctype html><title>y</title>", encoding="utf-8")
    (dist / "assets" / "main-abc123.js").write_text("console.log(1)", encoding="utf-8")
    # Frontend-klassen monteret i en lille app, så api.main ikke skal genindlæses
    app = Starlette(routes=[Mount("/", main.Frontend(directory=dist, html=True))])
    return TestClient(app)


def test_html_genvalideres(client):
    for url in ("/", "/index.html", "/indsigt.html"):
        r = client.get(url)
        assert r.status_code == 200
        assert r.headers["cache-control"] == "no-cache"
        repeat = client.get(url, headers={"If-None-Match": r.headers["etag"]})
        assert repeat.status_code == 304 and repeat.content == b""
        assert repeat.headers["cache-control"] == "no-cache"


def test_hashede_assets_caches_for_altid(client):
    r = client.get("/assets/main-abc123.js")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=31536000, immutable"
    r2 = client.get("/assets/main-abc123.js", headers={"If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304 and "immutable" in r2.headers["cache-control"]


def test_ukendt_fil_er_404_uden_cache(client):
    r = client.get("/assets/findes-ikke.js")
    assert r.status_code == 404
    assert "immutable" not in r.headers.get("cache-control", "")


def test_indsigt_uden_html():
    r = TestClient(main.app).get("/indsigt", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "/indsigt.html"
