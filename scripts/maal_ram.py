"""Mål API'ets RSS og ukachede ruter på Linux med samme adresseindeks som Docker."""
import argparse
import os
from pathlib import Path
import statistics
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RUTER = {
    "Odense": ((10.388, 55.396), (10.42, 55.38)),
    "Nyborg-Svendborg": ((10.790238, 55.312702), (10.61, 55.06)),
    "Nyborg-Middelfart": ((10.790238, 55.312702), (9.735533, 55.504578)),
    "Odense-Nyborg": ((10.388, 55.396), (10.790238, 55.312702)),
    "Esbjerg-Kolding": ((8.45, 55.47), (9.475, 55.49)),
}


def rss():
    return int(next(line.split()[1] for line in Path("/proc/self/status").read_text().splitlines()
                    if line.startswith("VmRSS:"))) / 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("indeks", type=Path, help="SQLite-indeks bygget fra data/dk uden for repoet")
    args = parser.parse_args()
    if not args.indeks.is_file():
        parser.error("Byg SQLite-indekset før målingen")
    os.environ["DATA_DIR"] = str(Path("data/dk").resolve())
    os.environ["WARM_TILES"] = "0"
    from api import main as api
    from api.geocode import AddressIndex

    def maalt(navn, funktion):
        def wrapper(*a, **kw):
            resultat = funktion(*a, **kw)
            print(f"{navn}: {rss():.1f} MiB", flush=True)
            return resultat
        return wrapper

    api.Router = maalt("Graf", api.Router)
    api.AddressIndex = maalt("Adresseindeks", lambda path: AddressIndex(path, args.indeks))
    api.IslandTiles = maalt("Fliseindeks", api.IslandTiles)
    api.load_data()
    for thread in threading.enumerate():
        if thread.name == "brotli-data":
            thread.join()
    print(f"Opstart: {rss():.1f} MiB")
    for navn, (a, b) in RUTER.items():
        tider, cpu = [], []
        for _ in range(10):
            start = time.perf_counter()
            cpu_start = time.process_time()
            for avoid in (True, False):
                rute = api.ROUTER.route(a, b, avoid=avoid)
                assert "fejl" not in rute, (navn, rute)
            tider.append((time.perf_counter() - start) * 1000)
            cpu.append((time.process_time() - cpu_start) * 1000)
        print(f"{navn}: {statistics.median(tider):.2f} ms (CPU {statistics.median(cpu):.2f} ms; begge varianter)")
    print(f"Efter 50 rutepar: {rss():.1f} MiB")


if __name__ == "__main__":
    main()
