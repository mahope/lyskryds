"""Ø-laget i fliser med zoom-afhængig forenkling (#4, #8).

islands.geojson (3,6 MB, 52.000 linjer) hentes ikke længere i ét hug. Kortet henter:

- en forenklet oversigt over hele regionen, når man er zoomet langt ud,
- fliser (web-mercator z/x/y) på mellemzoom med let forenkling,
- fliser i fuld detalje, når man er zoomet ind.

Hver linje hører til præcis én flise (den, dens første punkt ligger i), så fliser kan
lægges sammen uden dubletter. En linje kan række ud over sin flise; kortet henter derfor
også nabofliserne rundt om udsnittet. Forenklingen er Douglas-Peucker med en tolerance
på en halv pixel ved det højeste zoom, niveauet bruges til, og linjer kortere end
tolerancen udelades (de ville fylde under en pixel).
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


# Kortet vælger niveau efter zoom: < 9 oversigt, 9-11 fliser på z9, >= 11 fliser på z11
LEVELS = {
    "oversigt": Level("oversigt", None, 9.0, 4),
    "mellem": Level("mellem", 9, 11.0, 5),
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
        first = np.array([ln[0] for ln in lines]) if lines else np.zeros((0, 2))
        self.lat0 = float(first[:, 1].mean()) if lines else 0.0
        self._coslat = math.cos(math.radians(self.lat0))
        self.by_tile: dict[int, dict[tuple[int, int], np.ndarray]] = {}
        for z in TILE_ZOOMS:
            x, y = tile_of(first[:, 0], first[:, 1], z)
            key = x * (2 ** z) + y
            order = np.argsort(key, kind="stable")
            uk, start = np.unique(key[order], return_index=True)
            bounds = np.append(start, len(order))
            self.by_tile[z] = {(int(k // 2 ** z), int(k % 2 ** z)): order[bounds[i]:bounds[i + 1]]
                               for i, k in enumerate(uk)}

    def km(self) -> list[float]:
        """Km vej pr. ø-id (indeks = id; stumperne, id -1, er ikke med)."""
        n = max(self.props) + 1 if self.props else 0
        return [float(self.props[i]["km"]) if i in self.props else 0.0 for i in range(n)]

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
