"""Adgangsloggen må ikke gemme adresser, ruter eller GPS-positioner fra query-strengen."""

import logging

from api import main


def _record(path: str) -> logging.LogRecord:
    # samme form som uvicorns adgangslog: (klient, metode, sti, http-version, status)
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                             '%s - "%s %s HTTP/%s" %d', ("1.2.3.4:5", "GET", path, "1.1", 200), None)


def test_query_fjernes():
    r = _record("/api/punkt?p=10.388123,55.396456")
    assert main.UdenQuery().filter(r)
    assert r.getMessage() == '1.2.3.4:5 - "GET /api/punkt HTTP/1.1" 200'


def test_sti_uden_query_er_uaendret():
    r = _record("/indsigt.html")
    main.UdenQuery().filter(r)
    assert "/indsigt.html" in r.getMessage()


def test_filteret_sidder_paa_uvicorns_adgangslog():
    assert any(isinstance(f, main.UdenQuery) for f in logging.getLogger("uvicorn.access").filters)
