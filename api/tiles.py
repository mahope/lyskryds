"""Ø-laget i fliser med zoom-afhængig forenkling (#4, #8).

islands.geojson (3,6 MB, 52.000 linjer) hentes ikke længere i ét hug. Kortet henter:

- en forenklet oversigt over hele regionen, når man er zoomet langt ud,
- fliser (web-mercator z/x/y) på mellemzoom med let forenkling,
- fliser i fuld detalje, når man er zoomet ind.

En linje ligger i alle fliser, dens udstrækning berører, så kortet kun skal hente de
fliser, udsnittet dækker. Linjer over en flisekant kommer derfor med i begge fliser og
tegnes oven i hinanden, hvilket ikke kan ses. Forenklingen er Douglas-Peucker med en
tolerance på en halv pixel ved det højeste zoom, niveauet bruges til, og linjer kortere
end tolerancen udelades (de ville fylde under en pixel).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

EARTH_R = 6_371_008.8
M_PER_PX_Z0 = 2 * math.pi * 6_378_137 / 256  # web-mercator ved ækvator, 256-px fliser


@dataclass(frozen=True)
class Level:
    name: str
    tile_z: int | None  # None = oversigt over hele regionen
    max_zoom: float     # højeste kortzoom, niveauet bruges op til (styrer tolerancen)
    decimals: int


# Kortet vælger niveau efter zoom (web/src/tiles.ts): < 9 oversigt, 9-11 fliser på z9,
# 11-12 fliser på z10, >= 12 fliser på z11 i fuld detalje
LEVELS = {
    "oversigt": Level("oversigt", None, 9.0, 4),
    "mellem": Level("mellem", 9, 11.0, 5),
    "naer": Level("naer", 10, 12.0, 5),
    "fuld": Level("fuld", 11, math.inf, 6),
}
TILE_ZOOMS = {lv.tile_z: lv for lv in LEVELS.values() if lv.tile_z is not None}


def tile_of(lon: np.ndarray, lat: np.ndarray, z: int) -> tuple[np.ndarray, np.ndarray]:
    n = 2 ** z
    x = np.floor((lon + 180.0) / 360.0 * n).astype(np.int64)
    lr = np.radians(lat)
    y = np.floor((1.0 - np.log(np.tan(lr) + 1.0 / np.cos(lr)) / math.pi) / 2.0 * n).astype(np.int64)
    return np.clip(x, 0, n - 1), np.clip(y, 0, n - 1)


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
        if l2 == 0.0:
            d = np.hypot(pts[:, 0], pts[:, 1])
        else:
            d = np.abs(pts[:, 0] * seg[1] - pts[:, 1] * seg[0]) / math.sqrt(l2)
        i = int(np.argmax(d))
        if d[i] > tol:
            m = a + 1 + i
            keep[m] = True
            stack.append((a, m))
            stack.append((m, b))
    return np.nonzero(keep)[0]


class IslandTiles:
    def __init__(self, path: Path):
        gj = json.loads(path.read_text(encoding="utf-8"))
        self.props: dict[int, dict] = {}
        lines: list[np.ndarray] = []
        owner: list[int] = []
        for f in gj["features"]:
            p = f["properties"]
            self.props[int(p["id"])] = p
            for line in f["geometry"]["coordinates"]:
                lines.append(np.asarray(line, dtype=np.float64))
                owner.append(int(p["id"]))
        self.lines = lines
        self.owner = np.asarray(owner, dtype=np.int32)
        lo = np.array([ln.min(0) for ln in lines]) if lines else np.zeros((0, 2))
        hi = np.array([ln.max(0) for ln in lines]) if lines else np.zeros((0, 2))
        self.lat0 = float(lo[:, 1].mean()) if lines else 0.0
        self._coslat = math.cos(math.radians(self.lat0))
        self.by_tile: dict[int, dict[tuple[int, int], np.ndarray]] = {}
        for z in TILE_ZOOMS:
            # fliserne, hver linjes udstrækning (bbox) berører; y vokser mod syd
            x0, y1 = tile_of(lo[:, 0], lo[:, 1], z)
            x1, y0 = tile_of(hi[:, 0], hi[:, 1], z)
            tiles: dict[tuple[int, int], list[int]] = {}
            for i in range(len(lines)):
                for x in range(int(x0[i]), int(x1[i]) + 1):
                    for y in range(int(y0[i]), int(y1[i]) + 1):
                        tiles.setdefault((x, y), []).append(i)
            self.by_tile[z] = {k: np.asarray(v, dtype=np.int64) for k, v in tiles.items()}

    def km(self) -> list[float]:
        """Km vej pr. ø-id (indeks = id; stumperne, id -1, er ikke med)."""
        n = max(self.props) + 1 if self.props else 0
        return [float(self.props[i]["km"]) if i in self.props else 0.0 for i in range(n)]

    def index(self) -> dict:
        """Øernes størrelse og de fliser, der har indhold, pr. flise-zoom."""
        return {"km": self.km(),
                "fliser": {str(z): sorted([x, y] for x, y in self.by_tile[z]) for z in sorted(self.by_tile)}}

    def _xy(self, ln: np.ndarray) -> np.ndarray:
        return np.column_stack([np.radians(ln[:, 0]) * self._coslat * EARTH_R, np.radians(ln[:, 1]) * EARTH_R])

    def collection(self, idx: np.ndarray | None, level: Level) -> dict:
        """FeatureCollection med én MultiLineString pr. ø for linjerne idx (None = alle)."""
        idx = np.arange(len(self.lines)) if idx is None else idx
        tol = tolerance_m(level, self.lat0)
        groups: dict[int, list] = {}
        for i in idx.tolist():
            ln = self.lines[i]
            if tol > 0:
                xy = self._xy(ln)
                if float(np.hypot(*(xy.max(0) - xy.min(0)))) < tol:
                    continue  # under en pixel på dette niveau
                ln = ln[simplify(xy, tol)]
            groups.setdefault(int(self.owner[i]), []).append(np.round(ln, level.decimals).tolist())
        return {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": self.props[oid],
             "geometry": {"type": "MultiLineString", "coordinates": coords}}
            for oid, coords in groups.items()]}

    def overview(self) -> dict:
        return self.collection(None, LEVELS["oversigt"])

    def tile(self, z: int, x: int, y: int) -> dict:
        level = TILE_ZOOMS[z]
        idx = self.by_tile[z].get((x, y), np.zeros(0, dtype=np.int64))
        return self.collection(idx, level)
