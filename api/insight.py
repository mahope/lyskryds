"""Tal til indsigt-siden (#20): hvor fragmenteret er hvert postdistrikt af lyskryds, og
hvilke er de største lyskryds-fri øer.

Hver vejkant hører til postdistriktet for den adresse, der ligger nærmest kantens midte.
For et distrikt er sammenhængen den andel af distriktets vej, der ligger på én og samme
ø (den største ø i distriktet), og fragmenteringen er resten: vej, man ikke kan nå fra
distriktets største ø uden at passere et lyskryds (eller som ligger på stumper mellem to
lyskryds). Lyskryds tælles som klynger (som på kortet) og hører til distriktet for deres
første signalnode.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np

from api.geocode import AddressIndex
from api.routing import Router

MIN_KM = 25.0  # mindre distrikter (fx rene sommerhusområder) er for små til at sammenligne


def _district_point(router: Router, addr: AddressIndex, district: str, edge: int) -> dict:
    coords = np.round(router.edge_coords(edge), 5)
    labels = addr.districts(coords[:, 0], coords[:, 1])
    # Søg fra midten af vejens geometri mod enderne.
    for i in sorted(range(len(coords)), key=lambda i: abs(i - (len(coords) - 1) / 2)):
        if labels[i] == district:
            return {"lon": float(coords[i, 0]), "lat": float(coords[i, 1])}
    return {}


def compute(router: Router, addr: AddressIndex, stats: dict | None) -> dict:
    u, v = router.e_u, router.e_v
    mid_lon = (router.v_lon[u] + router.v_lon[v]) / 2
    mid_lat = (router.v_lat[u] + router.v_lat[v]) / 2
    e_dist = addr.districts(mid_lon, mid_lat)
    e_km = router.e_len.astype(np.float64) / 1000
    e_isl = router.e_island if router.e_island is not None else np.full(len(u), -1)

    km = defaultdict(float)
    by_island: dict[str, Counter] = defaultdict(Counter)
    island_dist: dict[int, Counter] = defaultdict(Counter)
    # Søg først på distriktets længste vejkant.
    representative: dict[str, tuple[float, int]] = {}
    for i, (d, k, isl) in enumerate(zip(e_dist, e_km.tolist(), e_isl.tolist())):
        if d not in representative or k > representative[d][0]:
            representative[d] = (k, i)
        km[d] += k
        by_island[d][isl] += k
        if isl >= 0:
            island_dist[isl][d] += k

    # lyskryds pr. distrikt: én klynge = ét lyskryds, placeret ved dens første signalnode
    sig = np.nonzero(router.v_signal)[0]
    clusters: dict[int, int] = {}
    for n in sig.tolist():
        clusters.setdefault(int(router.v_cluster[n]), n)
    nodes = np.array(list(clusters.values()), dtype=np.int64)
    sig_dist = Counter(addr.districts(router.v_lon[nodes], router.v_lat[nodes])) if len(nodes) else Counter()

    distrikter = []
    for d, total in km.items():
        if total < MIN_KM or not d:
            continue
        isl = by_island[d]
        largest = max((k for i, k in isl.items() if i >= 0), default=0.0)
        n_isl = sum(1 for i, k in isl.items() if i >= 0 and k >= 0.1)
        n_sig = sig_dist.get(d, 0)
        _, edge = representative[d]
        point = _district_point(router, addr, d, edge)
        if not point:
            # Endepunkternes gennemsnit kan tilhøre distriktet, selv om geometrien ikke gør.
            for other, label in enumerate(e_dist):
                if label == d and other != edge:
                    point = _district_point(router, addr, d, other)
                    if point:
                        break
        distrikter.append({
            **point,
            "navn": d,
            "km": round(total, 1),
            "lyskryds": n_sig,
            "lyskryds_pr_100km": round(n_sig / total * 100, 2),
            "oer": n_isl,
            "fragmentering": round(1 - largest / total, 3),
            "andel_stor_oe": round(isl.get(0, 0.0) / total, 3),
        })
    distrikter.sort(key=lambda r: (-r["fragmentering"], r["navn"]))

    top = []
    for i, k in enumerate(router.island_km[:10].tolist()):
        where = island_dist.get(i, Counter()).most_common(3)
        top.append({"oe": i, "km": round(k, 1), "distrikter": [d for d, _ in where]})

    s = stats or {}
    return {
        "region": s.get("region"),
        "built": s.get("built"),
        "veje_km": s.get("veje_km"),
        "lyskryds": s.get("lyskryds"),
        "oer": s.get("oer"),
        "stoerste_oe_andel": s.get("stoerste_oe_andel"),
        "min_km": MIN_KM,
        "distrikter": distrikter,
        "top_oer": top,
    }
