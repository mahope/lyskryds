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


def test_foerste_rute_efter_load_virker():
    if not main.READY:
        main.load_data()
    r = main.ROUTER
    a = (float(r.v_lon[0]), float(r.v_lat[0]))
    b = (float(r.v_lon[r.nv // 2]), float(r.v_lat[r.nv // 2]))
    assert "fejl" not in r.route(a, b, avoid=True)
