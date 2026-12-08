"""Nøglefri adressesøgning på OSM-adressepunkter (pipeline -> addresses.tsv.gz).

DAWA lukkede 1/10-2026. De danske OSM-adresser er importeret fra DAR, så de dækker
det samme. Søgningen er en simpel præfikssøgning: første ord afgrænser vejnavnet
via binær søgning, resten af ordene skal være præfiks af et ord i adressen.
"""

from __future__ import annotations

import bisect
import gzip
import math
import re
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

EARTH_R = 6371008.8
_SPLIT = re.compile(r"[\s,]+")


def _norm(s: str) -> str:
    return s.lower().strip()


def _housekey(h: str) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", h)
    return (int(m.group(1)), m.group(2).lower()) if m else (10**6, h.lower())


class AddressIndex:
    def __init__(self, path: Path):
        rows = []
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) != 6:
                    continue
                street, house, postcode, city, lon, lat = p
                rows.append((_norm(street), postcode, _housekey(house), street, house, city,
                             float(lon), float(lat)))
        rows.sort(key=lambda r: (r[0], r[1], r[2]))
        self.street = [r[0] for r in rows]
        self.text = [f"{r[3]} {r[4]}, {r[1]} {r[5]}".strip().rstrip(",") for r in rows]
        self.search_words = [_SPLIT.split(_norm(t)) for t in self.text]
        self.lon = [r[6] for r in rows]
        self.lat = [r[7] for r in rows]
        # KD-træ i meter (ækvidistant projektion) til omvendt opslag: nærmeste adresse
        lon_a, lat_a = np.array(self.lon), np.array(self.lat)
        self._coslat = math.cos(math.radians(float(lat_a.mean()))) if len(rows) else 1.0
        self._tree = cKDTree(self._xy(lon_a, lat_a)) if len(rows) else None

    def _xy(self, lon, lat) -> np.ndarray:
        return np.column_stack([np.radians(lon) * self._coslat * EARTH_R, np.radians(lat) * EARTH_R])

    def nearest(self, lon: float, lat: float) -> dict | None:
        """Nærmeste adresse til et punkt: {tekst, lon, lat, afstand_m}."""
        if self._tree is None:
            return None
        d, i = self._tree.query(self._xy(np.array([lon]), np.array([lat]))[0])
        return {"tekst": self.text[i], "lon": self.lon[i], "lat": self.lat[i], "afstand_m": round(float(d), 1)}

    def __len__(self) -> int:
        return len(self.street)

    def search(self, q: str, limit: int = 8, scan_cap: int = 60000) -> list[dict]:
        tokens = [t for t in _SPLIT.split(_norm(q)) if t]
        if not tokens:
            return []
        first = tokens[0]
        lo = bisect.bisect_left(self.street, first)
        hi = bisect.bisect_left(self.street, first + "￿")
        out = []
        seen_streets: set[str] = set()
        has_number = any(t[0].isdigit() for t in tokens[1:])
        for i in range(lo, min(hi, lo + scan_cap)):
            words = self.search_words[i]
            if not all(any(w.startswith(t) for w in words) for t in tokens[1:]):
                continue
            if not has_number:
                # uden husnummer: vis hver vej (vejnavn + postnr) én gang
                key = self.text[i].split(",")[-1] + "|" + self.street[i]
                if key in seen_streets:
                    continue
                seen_streets.add(key)
            exact = sum(1 for t in tokens if t in words)
            out.append((-exact, len(out), i))
            if len(out) >= 300:
                break
        out.sort()
        return [{"tekst": self.text[i], "lon": self.lon[i], "lat": self.lat[i]}
                for _, _, i in out[:limit]]
