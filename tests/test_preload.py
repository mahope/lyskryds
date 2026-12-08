"""Preload: health er rød (503), indtil grafen er loadet og routeren varmet op."""

import asyncio
import threading

from api import main


def test_health_roed_indtil_data_er_loadet(monkeypatch):
    frigiv = threading.Event()
    rigtig = main.load_data

    def langsom_load():
        frigiv.wait(10)
        rigtig()

    monkeypatch.setattr(main, "load_data", langsom_load)
    monkeypatch.setattr(main, "READY", False)

    async def forloeb():
        async with main.lifespan(main.app):
            assert main.health().status_code == 503
            frigiv.set()
            for _ in range(600):
                if main.READY:
                    break
                await asyncio.sleep(0.1)
        return main.health()

    svar = asyncio.run(forloeb())
    assert main.READY
    assert svar["status"] == "ok"
    assert main.ROUTER is not None


def test_load_data_varmer_routeren_op(monkeypatch):
    kald = []
    rigtig = main.Router.warmup
    monkeypatch.setattr(main.Router, "warmup", lambda self: (kald.append(1), rigtig(self)))
    main.load_data()
    assert kald == [1]
    assert main.READY


def test_load_fejl_logges_og_health_forbliver_roed(monkeypatch, caplog):
    def fejl():
        raise RuntimeError("korrupt graf")

    monkeypatch.setattr(main, "load_data", fejl)
    monkeypatch.setattr(main, "READY", False)

    async def forloeb():
        async with main.lifespan(main.app):
            await asyncio.sleep(0.3)
            return main.health()

    with caplog.at_level("ERROR", logger="lyskryds"):
        svar = asyncio.run(forloeb())
    assert svar.status_code == 503
    assert any(r.exc_info and "korrupt graf" in str(r.exc_info[1]) for r in caplog.records)


def test_adresseindeks_og_router_loades_samtidig(monkeypatch):
    adresse_startet = threading.Event()
    warmup_faerdig = threading.Event()
    rigtig_index = main.AddressIndex
    rigtig_warmup = main.Router.warmup

    def indeks(*args):
        adresse_startet.set()
        assert warmup_faerdig.wait(10), "Routeren blev ikke varmet op parallelt"
        assert main.health().status_code == 503
        return rigtig_index(*args)

    def warmup(router):
        assert adresse_startet.wait(10)
        assert main.health().status_code == 503
        rigtig_warmup(router)
        warmup_faerdig.set()

    monkeypatch.setattr(main, "AddressIndex", indeks)
    monkeypatch.setattr(main.Router, "warmup", warmup)
    main.load_data()
    assert main.READY
    assert main.health()["status"] == "ok"
    assert main.ADDR.search("Odense")
