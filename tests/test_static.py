"""Cache-headers for frontenden: hashede assets for altid, HTML altid genvalideret."""

import brotli
import pytest
from fastapi.testclient import TestClient
from fastapi.middleware.gzip import GZipMiddleware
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
    raw = b"console.log('lyskryds');" * 100
    (dist / "assets" / "main-xyz.js").write_bytes(raw)
    (dist / "assets" / "main-xyz.js.br").write_bytes(brotli.compress(raw))
    css = b"body { color: red; }" * 100
    (dist / "assets" / "main-xyz.css").write_bytes(css)
    (dist / "assets" / "main-xyz.css.br").write_bytes(brotli.compress(css))
    # Frontend-klassen monteret i en lille app, så api.main ikke skal genindlæses
    app = Starlette(routes=[Mount("/", main.Frontend(directory=dist, html=True))])
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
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


def test_om_uden_html():
    r = TestClient(main.app).get("/om", follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"] == "/om.html"


def test_robots_og_sitemap_naevner_alle_sider():
    from pathlib import Path
    public = Path(__file__).parent.parent / "web" / "public"
    assert "Sitemap: https://lyskryds.mahoje.dk/sitemap.xml" in (public / "robots.txt").read_text("utf-8")
    sitemap = (public / "sitemap.xml").read_text("utf-8")
    for side in ("/", "/indsigt.html", "/om.html"):
        assert f"<loc>https://lyskryds.mahoje.dk{side}</loc>" in sitemap
        assert (public.parent / ("index.html" if side == "/" else side.lstrip("/"))).exists()


def test_forkomprimerede_assets(client):
    url = "/assets/main-xyz.js"
    tags = {}
    for encoding in ("br", "gzip", "identity"):
        r = client.get(url, headers={"Accept-Encoding": encoding})
        assert r.status_code == 200
        assert r.content == b"console.log('lyskryds');" * 100
        assert r.headers.get("Content-Encoding", "identity") == encoding
        assert "javascript" in r.headers["Content-Type"]
        assert "immutable" in r.headers["Cache-Control"]
        assert "Accept-Encoding" in r.headers["Vary"]
        tags[encoding] = r.headers["ETag"]
        r2 = client.get(url, headers={"Accept-Encoding": encoding, "If-None-Match": r.headers["ETag"]})
        assert r2.status_code == 304
        assert "Accept-Encoding" in r2.headers["Vary"]
    assert tags["br"] != tags["identity"]
    assert client.get(url, headers={"Accept-Encoding": "br", "If-None-Match": tags["identity"]}).status_code == 200
    head = client.head(url, headers={"Accept-Encoding": "br"})
    assert head.headers["Content-Encoding"] == "br"
    assert head.content == b""
    css = client.get("/assets/main-xyz.css", headers={"Accept-Encoding": "br"})
    assert css.headers["Content-Encoding"] == "br"
    assert css.headers["Content-Type"].startswith("text/css")
    assert css.content == b"body { color: red; }" * 100


def test_forkomprimering_respekterer_fravalg_og_fallback(client):
    r = client.get("/assets/main-xyz.js", headers={"Accept-Encoding": "br;q=0, gzip"})
    assert r.headers["Content-Encoding"] == "gzip"
    r = client.get("/assets/main-abc123.js", headers={"Accept-Encoding": "br, gzip"})
    assert r.status_code == 200
    assert r.content == b"console.log(1)"
    assert "Content-Encoding" not in r.headers


def test_byteinterval_beholder_originalfil(client):
    r = client.get("/assets/main-xyz.js", headers={"Accept-Encoding": "br", "Range": "bytes=0-9"})
    assert r.status_code == 206
    assert "Content-Encoding" not in r.headers
    assert r.content == b"console.lo"
