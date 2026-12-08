"""Brotli/gzip-komprimering, ETag/304 og LRU-cache på ruter (#5)."""

import gzip
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import brotli
import pytest
from fastapi.testclient import TestClient

from api import main
from api.compress import Encoded, accepted

NYBORG = "10.790238,55.312702"
MIDDELFART = "9.735533,55.504578"


@pytest.fixture(scope="module")
def client():
    main.load_data()
    # vent på baggrundskomprimeringen, så brotli-varianten af datafilerne findes
    for enc, _ in main.DATA_CACHE.values():
        enc.variant("br")
    return TestClient(main.app)


def test_accepted_respekterer_q0():
    assert accepted("gzip, deflate, br;q=0") == {"gzip", "deflate"}
    assert accepted("br;q=0.5, *;q=0.1") == {"br", "gzip"}
    assert accepted("br;q=0, *") == {"gzip"}
    assert accepted(None) == set()


def test_statiske_data_faar_gzip_indtil_brotli_er_klar():
    from api.compress import choose

    class Req:
        headers = {"accept-encoding": "br, gzip"}

    enc = Encoded(b"x" * 5000, "text/plain")
    assert choose(Req(), enc, lazy_br=False) == "gzip"
    enc.variant("br")
    assert choose(Req(), enc, lazy_br=False) == "br"
    assert choose(Req(), Encoded(b"y", "text/plain")) == "br"  # dynamiske svar komprimeres straks


def test_encoded_komprimerer_en_gang():
    enc = Encoded(b"x" * 5000, "text/plain")
    br1 = enc.variant("br")
    assert enc.variant("br") is br1
    assert brotli.decompress(br1) == b"x" * 5000
    assert gzip.decompress(enc.variant("gzip")) == b"x" * 5000


def test_data_som_brotli_gzip_og_ukomprimeret(client):
    raw = (main.DATA_DIR / "signals.geojson").read_bytes()
    br = client.get("/data/signals.geojson", headers={"Accept-Encoding": "br, gzip"})
    assert br.headers["content-encoding"] == "br"
    assert br.headers["vary"] == "Accept-Encoding"
    assert "last-modified" in br.headers
    gz = client.get("/data/signals.geojson", headers={"Accept-Encoding": "gzip"})
    assert gz.headers["content-encoding"] == "gzip"
    assert br.content == raw and gz.content == raw  # httpx dekomprimerer selv
    assert int(br.headers["content-length"]) < int(gz.headers["content-length"]) < len(raw)
    ingen = client.get("/data/signals.geojson", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in ingen.headers
    assert ingen.content == raw


def test_data_etag_giver_304(client):
    r = client.get("/data/signals.geojson", headers={"Accept-Encoding": "gzip"})
    etag = r.headers["etag"]
    r2 = client.get("/data/signals.geojson", headers={"Accept-Encoding": "gzip", "If-None-Match": etag})
    assert r2.status_code == 304
    assert r2.content == b""
    r3 = client.get("/data/signals.geojson", headers={"If-None-Match": '"forkert"'})
    assert r3.status_code == 200


def test_data_head(client):
    r = client.head("/data/signals.geojson")
    assert r.status_code == 200
    assert "last-modified" in r.headers


def test_rute_caches_og_komprimeres(client):
    main._route_cached.cache_clear()
    url = f"/api/rute?fra={NYBORG}&til={MIDDELFART}"
    r1 = client.get(url, headers={"Accept-Encoding": "br"})
    assert r1.status_code == 200
    assert r1.headers["content-encoding"] == "br"
    assert r1.json()["uden_lyskryds"]["lyskryds"] == 0
    # samme rute med koordinater, der kun afviger under afrundingen, er et cache-hit
    r2 = client.get(f"/api/rute?fra=10.7902381,55.3127019&til={MIDDELFART}")
    info = main._route_cached.cache_info()
    assert (info.hits, info.misses) == (1, 1)
    assert r2.json() == r1.json()
    repeat = client.get(url, headers={"Accept-Encoding": "br", "If-None-Match": r1.headers["etag"]})
    assert repeat.status_code == 304 and repeat.content == b""
    assert repeat.headers["vary"] == "Accept-Encoding"
    assert repeat.headers["cache-control"] == "public, max-age=3600"


def test_rute_fejl_caches_ikke(client):
    main._route_cached.cache_clear()
    for _ in range(2):
        r = client.get("/api/rute?fra=12.0,57.5&til=12.0,57.6")  # langt fra Fyn
        assert r.status_code == 422
    assert main._route_cached.cache_info().currsize == 0


@pytest.mark.parametrize("bad", ["10.0", "a,b", "10,55,1", "nan,55", "inf,55"])
def test_rute_ugyldige_koordinater(client, bad):
    assert client.get(f"/api/rute?fra={bad}&til={MIDDELFART}").status_code == 400


@pytest.mark.parametrize("url", ["/data/signals.geojson", "/api/oer/oversigt",
                                 "/api/oer/indeks", "/api/oer/11/0/0"])
def test_data_etag_foelger_build(client, monkeypatch, url):
    headers = {"Accept-Encoding": "gzip"}
    first = client.get(url, headers=headers)
    assert first.status_code == 200
    assert main.BUILD in first.headers["etag"]
    conditional = {**headers, "If-None-Match": first.headers["etag"]}
    repeat = client.get(url, headers=conditional)
    assert repeat.status_code == 304 and repeat.content == b""
    assert repeat.headers["vary"] == "Accept-Encoding"
    assert repeat.headers["cache-control"] == "public, max-age=3600"
    monkeypatch.setattr(main, "BUILD", "nyt-build")
    changed = client.get(url, headers=conditional)
    assert changed.status_code == 200
    assert changed.headers["etag"] != first.headers["etag"]


def test_oe_etag(client):
    url = f"/api/oe?p={NYBORG}"
    first = client.get(url, headers={"Accept-Encoding": "br"})
    assert first.status_code == 200
    repeat = client.get(url, headers={"Accept-Encoding": "br", "If-None-Match": first.headers["etag"]})
    assert repeat.status_code == 304 and repeat.content == b""
    assert repeat.headers["vary"] == "Accept-Encoding"
    assert repeat.headers["cache-control"] == "no-cache"
    assert client.get(url, headers={"If-None-Match": '"forkert"'}).status_code == 200


def test_data_under_opstart_genvalideres(client, monkeypatch):
    url = "/data/signals.geojson"
    ready = client.get(url, headers={"Accept-Encoding": "gzip"})
    monkeypatch.setattr(main, "DATA_CACHE", {})
    reads = []
    compressions = []
    read_bytes = Path.read_bytes
    compress = gzip.compress

    def count_read(path):
        if path == main.DATA_DIR / "signals.geojson":
            reads.append(path)
        return read_bytes(path)

    def count_compress(*args, **kwargs):
        compressions.append(1)
        return compress(*args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", count_read)
    monkeypatch.setattr(gzip, "compress", count_compress)
    headers = {"Accept-Encoding": "gzip"}
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.get(url, headers=headers), range(4)))
    for first in responses:
        assert first.status_code == 200
        assert first.content == ready.content
        assert first.headers["content-encoding"] == "gzip"
        assert first.headers["etag"] == ready.headers["etag"]
    repeat = client.get(url, headers={**headers, "If-None-Match": ready.headers["etag"]})
    assert repeat.status_code == 304 and repeat.content == b""
    assert len(reads) == 1
    assert len(compressions) == 1
    main.load_data()
    assert len(reads) == 1
    after_load = client.get(url, headers=headers)
    assert after_load.headers["etag"] == ready.headers["etag"]
    assert after_load.content == ready.content


def test_etag_paa_tvaers_af_kodninger(client):
    url = "/data/signals.geojson"
    first = client.get(url, headers={"Accept-Encoding": "gzip"})
    # Samme indhold med forskellige kodninger må kun dele en svag validator.
    assert first.headers["etag"].startswith("W/")
    br = client.get(url, headers={"Accept-Encoding": "br"})
    assert br.headers["content-encoding"] == "br"
    assert br.headers["etag"] == first.headers["etag"]
    repeat = client.get(url, headers={"Accept-Encoding": "br", "If-None-Match": first.headers["etag"]})
    assert repeat.status_code == 304 and repeat.content == b""
    assert repeat.headers["vary"] == "Accept-Encoding"
