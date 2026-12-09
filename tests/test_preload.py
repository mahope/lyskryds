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
    graf_faerdig = threading.Event()
    adresse_faerdig = threading.Event()
    rigtig_index = main.AddressIndex
    rigtig_router = main.Router.__init__
    rigtig_warmup = main.Router.warmup

    def indeks(*args):
        adresse_startet.set()
        assert graf_faerdig.wait(10), "Grafen blev ikke indlæst parallelt"
        assert main.health().status_code == 503
        resultat = rigtig_index(*args)
        adresse_faerdig.set()
        return resultat

    def router(self, *args):
        assert adresse_startet.wait(10)
        rigtig_router(self, *args)
        graf_faerdig.set()

    def warmup(router):
        assert adresse_faerdig.is_set(), "Routeren opvarmes før adresseindekset er klar"
        assert main.health().status_code == 503
        rigtig_warmup(router)

    monkeypatch.setattr(main, "AddressIndex", indeks)
    monkeypatch.setattr(main.Router, "__init__", router)
    monkeypatch.setattr(main.Router, "warmup", warmup)
    main.load_data()
    assert main.READY
    assert main.health()["status"] == "ok"
    assert main.ADDR.search("Odense")
