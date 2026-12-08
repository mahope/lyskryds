"""Ø-laget i fliser med zoom-afhængig forenkling (#4, #8).

Laget bygges direkte fra routing-grafen (én linje pr. kant) og hentes ikke i ét hug
(for hele Danmark er det 569.000 linjer). Kortet henter:

- en forenklet oversigt over hele regionen, når man er zoomet langt ud,
- fliser (web-mercator z/x/y) på mellemzoom med let forenkling,
- fliser i fuld detalje, når man er zoomet ind.

En linje ligger i alle fliser, dens udstrækning berører, og klippes ved flisekanten, så
kortet kun skal hente de fliser, udsnittet dækker, og intet tegnes to gange (det ville
ses, når en rute dæmper øerne). Forenklingen er Douglas-Peucker med en tolerance på en
halv pixel i 256-px-fliser ved niveauets max_zoom (det er en hel pixel på MapLibres kort,
der regner zoom i 512-px-fliser), og linjer kortere end tolerancen udelades. Forenklingen sker på hele linjen før
klipningen, så stykkerne i to nabofliser mødes præcis i kanten.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

EARTH_R = 6_371_008.8
M_PER_PX_Z0 = 2 * math.pi * 6_378_137 / 256  # web-mercator ved ækvator, 256-px fliser


@dataclass(frozen=True)
class Level:
    name: str
    tile_z: int | None  # None = oversigt over hele regionen
    min_zoom: float     # laveste kortzoom, niveauet bruges fra
    max_zoom: float     # zoom, tolerancen regnes ved (se modulets docstring); inf = ingen forenkling
    decimals: int


# Kortet vælger niveau efter zoom ud fra "niveauer" i /api/oer/indeks: under zoom 8 en
# oversigt over hele landet, 8-10 fliser på z9, 10-12 på z10, fra 12 fuld detalje på z11.
# De to grove niveauer forenkles ud fra en zoom en halv til en hel under deres øvre
# grænse, så de ved grænsen er op til ca. 2 pixel grove på kortet: for hele Danmark fylder
# oversigten så ca. 0,5 MB med brotli i stedet for 1,3 MB, og den tungeste z9-flise
# (København) ca. 0,3 MB.
LEVELS = {
    "oversigt": Level("oversigt", None, 0.0, 7.0, 3),
    "fjern": Level("fjern", 9, 8.0, 9.5, 4),
    "naer": Level("naer", 10, 10.0, 12.0, 5),
    "fuld": Level("fuld", 11, 12.0, math.inf, 6),
}
TILE_ZOOMS = {lv.tile_z: lv for lv in LEVELS.values() if lv.tile_z is not None}


def tile_of(lon: np.ndarray, lat: np.ndarray, z: int) -> tuple[np.ndarray, np.ndarray]:
    n = 2 ** z
    x = np.floor((lon + 180.0) / 360.0 * n).astype(np.int64)
    lr = np.radians(lat)
    y = np.floor((1.0 - np.log(np.tan(lr) + 1.0 / np.cos(lr)) / math.pi) / 2.0 * n).astype(np.int64)
    return np.clip(x, 0, n - 1), np.clip(y, 0, n - 1)


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """(vest, syd, øst, nord) i grader for en web-mercator-flise."""
    n = 2 ** z
    lat = lambda yy: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))  # noqa: E731
    return x / n * 360 - 180, lat(y + 1), (x + 1) / n * 360 - 180, lat(y)


def clip(ln: np.ndarray, w: float, s: float, e: float, n: float) -> list[np.ndarray]:
    """Klip en linje til rektanglet (Liang-Barsky pr. segment); sammenhængende stykker."""
    if ln[:, 0].min() >= w and ln[:, 0].max() <= e and ln[:, 1].min() >= s and ln[:, 1].max() <= n:
        return [ln]
    out: list[list] = []
    cur: list = []
    for (x0, y0), (x1, y1) in zip(ln[:-1].tolist(), ln[1:].tolist()):
        dx, dy = x1 - x0, y1 - y0
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, x0 - w), (dx, e - x0), (-dy, y0 - s), (dy, n - y0)):
            if p == 0:
                if q < 0:
                    ok = False
                    break
            else:
                t = q / p
                if p < 0:
                    t0 = max(t0, t)
                else:
                    t1 = min(t1, t)
        if not ok or t0 > t1:
            if cur:
                out.append(cur); cur = []
            continue
        a = (x0 + t0 * dx, y0 + t0 * dy)
        b = (x0 + t1 * dx, y0 + t1 * dy)
        if not cur:
            cur = [a]
        elif cur[-1] != a:
            out.append(cur); cur = [a]
        cur.append(b)
        if t1 < 1.0:  # segmentet forlader rektanglet
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return [np.asarray(c) for c in out if len(c) >= 2]


def tolerance_m(level: Level, lat: float) -> float:
    if math.isinf(level.max_zoom):
        return 0.0
    return 0.5 * M_PER_PX_Z0 * math.cos(math.radians(lat)) / 2 ** level.max_zoom


def simplify(xy: np.ndarray, tol: float) -> np.ndarray:
    """Douglas-Peucker på punkter i meter; returnerer de indeks, der beholdes."""
    n = len(xy)
    if n <= 2 or tol <= 0:
        return np.arange(n)
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        p, q = xy[a], xy[b]
        seg = q - p
        pts = xy[a + 1:b] - p
        l2 = float(seg @ seg)
        # afstand til segmentet (ikke den uendelige linje), så punkter ud over enderne tæller
        t = np.clip((pts @ seg) / l2, 0.0, 1.0) if l2 > 0 else np.zeros(len(pts))
        diff = pts - t[:, None] * seg
        d = np.hypot(diff[:, 0], diff[:, 1])
        i = int(np.argmax(d))
        if d[i] > tol:
            m = a + 1 + i
            keep[m] = True
            stack.append((a, m))
            stack.append((m, b))
    return np.nonzero(keep)[0]


class IslandTiles:
    """Ø-laget bygget direkte fra routing-grafen: hver kant er en linje med kantens ø-id.

    Linjerne er views i grafens geometri-arrays (ingen kopi pr. linje), så det skalerer til
    hele Danmark (ca. en halv million kanter)."""

    def __init__(self, router):
        self.r = router
        n = len(router.e_u)
        self.owner = (router.e_island if router.e_island is not None else np.full(n, -1)).astype(np.int32)
        gs = router.g_start
        self.lo = np.column_stack([np.minimum.reduceat(router.g_lon, gs[:-1]), np.minimum.reduceat(router.g_lat, gs[:-1])])
        self.hi = np.column_stack([np.maximum.reduceat(router.g_lon, gs[:-1]), np.maximum.reduceat(router.g_lat, gs[:-1])])
        self.lat0 = float(self.lo[:, 1].mean()) if n else 0.0
        self._coslat = math.cos(math.radians(self.lat0))
        # øernes egenskaber: km og farveindeks (fra pipelinen); stumperne (id -1) samlet
        km = router.island_km
        colors = router.i_color if router.i_color is not None else np.arange(len(km)) % 8
        stub_km = float(router.e_len[self.owner < 0].sum() / 1000)
        self.props: dict[int, dict] = {-1: {"id": -1, "km": round(stub_km, 2), "c": -1}}
        for i in range(len(km)):
            self.props[i] = {"id": i, "km": round(float(km[i]), 2), "c": int(colors[i])}
        self.by_tile: dict[int, dict[tuple[int, int], np.ndarray]] = {z: self._assign(z) for z in TILE_ZOOMS}

    def _assign(self, z: int) -> dict[tuple[int, int], np.ndarray]:
        """Kanter pr. flise: alle fliser, kantens bbox berører (y vokser mod syd)."""
        x0, y1 = tile_of(self.lo[:, 0], self.lo[:, 1], z)
        x1, y0 = tile_of(self.hi[:, 0], self.hi[:, 1], z)
        n = 2 ** z
        single = (x0 == x1) & (y0 == y1)
        keys = [x0[single] * n + y0[single]]
        ids = [np.nonzero(single)[0]]
        for i in np.nonzero(~single)[0].tolist():  # få kanter krydser en flisekant
            xs, ys = np.meshgrid(np.arange(x0[i], x1[i] + 1), np.arange(y0[i], y1[i] + 1))
            keys.append((xs * n + ys).ravel())
            ids.append(np.full(xs.size, i))
        key = np.concatenate(keys)
        idx = np.concatenate(ids).astype(np.int64)
        order = np.argsort(key, kind="stable")
        key, idx = key[order], idx[order]
        uk, start = np.unique(key, return_index=True)
        bounds = np.append(start, len(key))
        return {(int(k // n), int(k % n)): idx[bounds[j]:bounds[j + 1]] for j, k in enumerate(uk.tolist())}

    def km(self) -> list[float]:
        """Km vej pr. ø-id (indeks = id; stumperne, id -1, er ikke én ø og er ikke med)."""
        return [round(float(k), 2) for k in self.r.island_km]

    def index(self) -> dict:
        """Øernes størrelse, flise-niveauerne pr. kortzoom og fliserne med indhold."""
        return {"km": self.km(),
                "niveauer": [[lv.min_zoom, lv.tile_z] for lv in LEVELS.values()],
                "fliser": {str(z): sorted([x, y] for x, y in self.by_tile[z]) for z in sorted(self.by_tile)}}

    def _xy(self, ln: np.ndarray) -> np.ndarray:
        return np.column_stack([np.radians(ln[:, 0]) * self._coslat * EARTH_R, np.radians(ln[:, 1]) * EARTH_R])

    def collection(self, idx: np.ndarray | None, level: Level,
                   bounds: tuple[float, float, float, float] | None = None) -> dict:
        """FeatureCollection med én MultiLineString pr. ø for kanterne idx (None = alle),
        klippet til bounds (vest, syd, øst, nord), hvis givet."""
        idx = np.arange(len(self.owner)) if idx is None else idx
        tol = tolerance_m(level, self.lat0)
        if tol > 0 and len(idx):
            # kanter under en pixel på dette niveau udelades (vektoriseret før løkken)
            d = self.hi[idx] - self.lo[idx]
            diag = np.hypot(d[:, 0] * math.radians(1) * self._coslat * EARTH_R, d[:, 1] * math.radians(1) * EARTH_R)
            idx = idx[diag >= tol]
        groups: dict[int, list] = {}
        for i in idx.tolist():
            ln = self.r.edge_coords(i)
            if tol > 0:
                ln = ln[simplify(self._xy(ln), tol)]
            for part in clip(ln, *bounds) if bounds is not None else [ln]:
                groups.setdefault(int(self.owner[i]), []).append(np.round(part, level.decimals).tolist())
        return {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": self.props[oid],
             "geometry": {"type": "MultiLineString", "coordinates": coords}}
            for oid, coords in groups.items()]}

    def overview(self) -> dict:
        return self.collection(None, LEVELS["oversigt"])

    def tile(self, z: int, x: int, y: int) -> dict:
        level = TILE_ZOOMS[z]
        idx = self.by_tile[z].get((x, y), np.zeros(0, dtype=np.int64))
        return self.collection(idx, level, tile_bounds(z, x, y))
