"""Ruteberegning med leksikografisk cost: (antal lyskrydsnoder, rejsetid).

Grafen kommer fra pipeline/build.py (graph.npz). Hver kant u->v koster
rejsetid + BIG * [v er lyskrydsnode]. BIG er større end enhver realistisk
rejsetid, så Dijkstra minimerer først antallet af passerede lyskrydsnoder og
derefter tiden. Start/mål snappes til nærmeste punkt på en kant, og ruten kan
gå ud ad begge ender af kanten.
"""

from __future__ import annotations

import heapq
import math
import threading
from array import array
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from api.directions import directions

BIG = 1.0e7  # sekunder (~116 døgn) pr. lyskrydsnode
EARTH_R = 6371008.8
MOTORWAY = {"motorway", "motorway_link"}  # vejtyper, "undgå motorvej" fjerner (#19)
SNAP_SPACING_M = 25.0  # max afstand mellem snap-indekspunkter langs en kant
# A* (#1): højeste fart, en bue må have (buernes tid klemmes til mindst længde / VMAX, så
# luftlinje / VMAX aldrig overvurderer resten af turen, og A* finder den bedste rute).
VMAX_MS = 130 / 3.6
# A* bruges, når luftlinjen er kortere end dette; længere ture udvider så stor en del af
# grafen, at scipys Dijkstra (C) er hurtigere end en søgning i Python.
ASTAR_MAX_M = 80_000.0
# Sikkerhedsloft: når A* har udvidet så mange knuder, opgives den, og Dijkstra tager over.
ASTAR_MAX_EXPANDED = 40_000
# Lavere loft uden lyskryds: selv på samme ø kan ensretning tvinge ruten gennem et lyskryds
# (fx Esbjerg-Kolding), og det opdager A* først efter at have udvidet hele den del af øen,
# der kan nås uden lyskryds. En vellykket rute på 70 km bruger ca. 7.500 knuder.
ASTAR_MAX_EXPANDED_UDEN = 15_000


def _arr(code: str, a: np.ndarray) -> array:
    """numpy-array som array.array (samme bytes, ingen Python-objekt pr. element)."""
    out = array(code)
    out.frombytes(np.ascontiguousarray(a, dtype={"q": np.int64, "d": np.float64}[code]).tobytes())
    return out


@dataclass
class Snap:
    edge: int
    frac: float  # 0 = ved u, 1 = ved v (andel af kantens længde)
    dist_m: float


class Router:
    def __init__(self, path: Path):
        d = np.load(path)
        self.v_lon = d["v_lon"]; self.v_lat = d["v_lat"]
        self.v_signal = d["v_signal"]; self.v_cluster = d["v_cluster"]
        self.e_u = d["e_u"].astype(np.int64); self.e_v = d["e_v"].astype(np.int64)
        self.e_len = d["e_len"].astype(np.float64); self.e_time = d["e_time"].astype(np.float64)
        self.e_ow = d["e_ow"]
        self.e_island = d["e_island"] if "e_island" in d.files else None
        # fra nyere pipeline-byg: øernes farveindeks, vejtype og vejnavne pr. kant
        self.i_color = d["i_color"] if "i_color" in d.files else None
        self.e_hw = d["e_hw"] if "e_hw" in d.files else None
        self.hw_names = [str(x) for x in d["hw_names"]] if "hw_names" in d.files else []
        self.e_name = d["e_name"] if "e_name" in d.files else None
        self.names = d["names"] if "names" in d.files else None
        self.g_start = d["g_start"]; self.g_lon = d["g_lon"]; self.g_lat = d["g_lat"]
        self.nv = len(self.v_lon)
        self.lat0 = float(np.radians(np.mean(self.v_lat)))
        self.coslat = float(np.cos(self.lat0))

        # km vej pr. ø og ø pr. knude (-1 = lyskrydsnode / ingen ø). En ikke-signal-knude
        # har kun kanter på sin egen ø, fordi øerne er komponenter uden lyskrydsnoder.
        self.island_km = np.zeros(0)
        self.v_island = np.full(self.nv, -1, dtype=np.int32)
        if self.e_island is not None:
            has = self.e_island >= 0
            self.island_km = (d["i_km"].astype(np.float64) if "i_km" in d.files
                              else np.bincount(self.e_island[has], weights=self.e_len[has]) / 1000)
            for end in (self.e_u, self.e_v):
                ok = has & ~self.v_signal[end].astype(bool)
                self.v_island[end[ok]] = self.e_island[ok]

        # retningsbestemte buer
        fwd = self.e_ow >= 0
        bwd = self.e_ow <= 0
        ids = np.arange(len(self.e_u))
        src = np.concatenate([self.e_u[fwd], self.e_v[bwd]])
        dst = np.concatenate([self.e_v[fwd], self.e_u[bwd]])
        eid = np.concatenate([ids[fwd], ids[bwd]])
        keep = src != dst
        src, dst, eid = src[keep], dst[keep], eid[keep]
        t = np.maximum(self.e_time[eid], np.maximum(self.e_len[eid] / VMAX_MS, 0.01))
        # behold kun den hurtigste af parallelle buer
        order = np.lexsort((t, dst, src))
        src, dst, eid, t = src[order], dst[order], eid[order], t[order]
        first = np.ones(len(src), dtype=bool)
        first[1:] = (src[1:] != src[:-1]) | (dst[1:] != dst[:-1])
        src, dst, eid, t = src[first], dst[first], eid[first], t[first]
        self.arc_key = src * self.nv + dst  # sorteret
        self.arc_eid = eid
        sig = self.v_signal[dst].astype(np.float64)
        self.g_signal = csr_matrix((t + BIG * sig, (src, dst)), shape=(self.nv, self.nv))
        self.g_time = csr_matrix((t, (src, dst)), shape=(self.nv, self.nv))
        # buerne gemmes, så grafer uden motorvej kan bygges, første gang nogen beder om dem (#19)
        self._arcs = (src, dst, t, sig)
        self._no_mw: dict[bool, csr_matrix] = {}
        self._no_mw_lock = threading.Lock()
        self._a_w_no_mw: dict[bool, array] = {}
        self._mw_mask: np.ndarray | None = None
        # samme graf til A* som kompakte array-arrays (hurtig indeksering fra Python uden en
        # Python-float pr. bue): fælles struktur, vægte med og uden lyskrydsstraf
        assert (self.g_signal.indptr == self.g_time.indptr).all()
        self._a_ptr = _arr("q", self.g_time.indptr)
        self._a_idx = _arr("q", self.g_time.indices)
        self._a_w = {True: _arr("d", self.g_signal.data), False: _arr("d", self.g_time.data)}
        self._a_lon = _arr("d", np.radians(self.v_lon))
        self._a_lat = _arr("d", np.radians(self.v_lat))
        # cos ved den nordligste bredde: øst-vest-afstande undervurderes da overalt
        self._h_cos = float(np.cos(np.radians(self.v_lat.max()))) if self.nv else 1.0
        # sekunder pr. radian i heuristikken; 1 % margin til afrunding i kantlængderne
        self._h_k = 0.99 * EARTH_R / VMAX_MS

        # KD-træ til snapping over alle geometripunkter plus fortættede punkter, så der
        # højst er SNAP_SPACING_M mellem to indekspunkter langs enhver kant
        self.pt_xy, self.pt_edge = self._snap_points()
        self.tree = cKDTree(self.pt_xy)

    def _snap_points(self) -> tuple[np.ndarray, np.ndarray]:
        xy = self._xy(self.g_lon, self.g_lat)
        n_edges = len(self.e_u)
        pt_edge = np.repeat(np.arange(n_edges, dtype=np.int32), np.diff(self.g_start))
        # segmenter: punkt i -> i+1 inden for samme kant
        same = pt_edge[:-1] == pt_edge[1:]
        a, b, seg_edge = xy[:-1][same], xy[1:][same], pt_edge[:-1][same]
        k = np.maximum(np.ceil(np.sqrt(((b - a) ** 2).sum(1)) / SNAP_SPACING_M).astype(np.int64), 1)
        # punkter ved t = j/k for j = 1..k-1 (endepunkterne er allerede med)
        extra = k - 1
        seg_idx = np.repeat(np.arange(len(k), dtype=np.int32), extra)
        j = np.arange(extra.sum()) - np.repeat(np.cumsum(extra) - extra, extra) + 1
        t = (j / k[seg_idx])[:, None]
        dense = a[seg_idx] + (b[seg_idx] - a[seg_idx]) * t
        return np.vstack([xy, dense]), np.concatenate([pt_edge, seg_edge[seg_idx]])

    def warmup(self) -> None:
        """Ét rutekald i begge moduser, så første rigtige kald ikke betaler opstartsomkostninger."""
        a = (float(self.v_lon[0]), float(self.v_lat[0]))
        b = (float(self.v_lon[self.nv // 2]), float(self.v_lat[self.nv // 2]))
        for avoid in (True, False):
            self.route(a, b, avoid=avoid)

    def _xy(self, lon, lat):
        lon = np.asarray(lon, dtype=np.float64); lat = np.asarray(lat, dtype=np.float64)
        return np.column_stack([np.radians(lon) * self.coslat * EARTH_R, np.radians(lat) * EARTH_R])

    def edge_coords(self, e: int) -> np.ndarray:
        s, t = self.g_start[e], self.g_start[e + 1]
        return np.column_stack([self.g_lon[s:t], self.g_lat[s:t]]).astype(np.float64)

    def island_info(self, lon: float, lat: float, max_snap_m: float = math.inf) -> dict:
        """Hvilken lyskryds-fri ø et punkt ligger på, hvor stor den er, og vejen videre.

        Øen findes ud fra den kant, punktet snappes til (-1 = en stump mellem to lyskryds).
        For en ø, der ikke er den store (id 0), findes vejen til den nærmeste større ø og
        til den store ø; begge krydser mindst ét lyskryds. Ligger punktet længere end
        `max_snap_m` fra vejnettet, eller på en stump, springes vejene over.
        """
        s = self.snap(lon, lat)
        if self.e_island is None:
            return {"oe": None, "snap_m": round(s.dist_m, 1)}
        isl = int(self.e_island[s.edge])
        total = float(self.island_km.sum())
        km = float(self.island_km[isl]) if isl >= 0 else float(self.e_len[s.edge]) / 1000
        out = {"oe": isl, "km": round(km, 3), "andel": round(km / total, 4) if total else 0.0,
               "oer": len(self.island_km), "snap_m": round(s.dist_m, 1),
               "til_stoerre_oe": None, "til_stor_oe": None}
        if isl <= 0 or s.dist_m > max_snap_m:
            return out
        # Kun de ender af startkanten, man må køre ud ad (ensretning)
        ow = int(self.e_ow[s.edge])
        starts = sorted({int(n) for n, ok in ((self.e_u[s.edge], ow <= 0), (self.e_v[s.edge], ow >= 0)) if ok})
        # Mål: knuder på en større ø hhv. den store ø. Fra hvert mål vælges den nærmeste knude
        # både med færrest signalnoder (g_signal) og hurtigst (g_time). Ruterne minimerer
        # signalnoder, ikke kryds, så alle kombinationer af mål og rutetype prøves, og den
        # med færrest kryds (derefter kortest tid) vises.
        node_km = np.where(self.v_island >= 0, self.island_km[np.maximum(self.v_island, 0)], -1.0)
        targets = {"til_stoerre_oe": node_km > km, "til_stor_oe": self.v_island == 0}
        dists = [dijkstra(g, directed=True, indices=starts, min_only=True) for g in (self.g_signal, self.g_time)]
        routes: dict[int, list[dict]] = {}
        for key, mask in targets.items():
            cand = []
            for dist in dists:
                d = np.where(mask, dist, np.inf)
                node = int(np.argmin(d))
                if not np.isfinite(d[node]):
                    continue  # ingen vejforbindelse (fx Ærø, kun færge)
                goal = (float(self.v_lon[node]), float(self.v_lat[node]))
                if node not in routes:  # samme mål for begge nøgler beregnes kun én gang
                    routes[node] = [r for r in (self.route((lon, lat), goal, avoid=a) for a in (True, False))
                                    if "fejl" not in r]
                cand += [(r, node) for r in routes[node]]
            if cand:
                r, node = min(cand, key=lambda c: (c[0]["lyskryds"], c[0]["tid_s"]))
                oe = int(self.v_island[node])
                out[key] = {"oe": oe, "km": round(float(self.island_km[oe]), 1), "tid_s": r["tid_s"],
                            "distance_m": r["distance_m"], "lyskryds": r["lyskryds"]}
        return out

    def reachable(self, lon: float, lat: float, max_s: float | None = None) -> dict:
        """Lyskryds-frit opland: de veje, man kan køre ad fra punktet uden at passere en
        lyskrydsnode, evt. inden for `max_s` sekunder.

        Dijkstra kører i grafen med lyskryds-straf og en grænse under straffen (BIG), så
        ingen sti gennem en lyskrydsnode kommer med. Ensretning respekteres. En kant er med
        fra den nåede ende, så langt tiden rækker; man må køre helt hen til et lyskryds.
        Returnerer {lines: [[[lon, lat], ...], ...], km, kanter, snap_m, oe}.
        """
        s = self.snap(lon, lat)
        e0 = s.edge
        limit = min(max_s if max_s is not None else math.inf, BIG * 0.5)
        ow0 = int(self.e_ow[e0])
        # startknuder: ender af startkanten, man må køre hen til (ikke ind i et lyskryds)
        starts, cost = [], []
        for node, f_end, ok in ((self.e_u[e0], 0.0, ow0 <= 0), (self.e_v[e0], 1.0, ow0 >= 0)):
            t = abs(f_end - s.frac) * self.e_time[e0]
            if ok and not self.v_signal[node] and t <= limit:
                starts.append(int(node)); cost.append(t)
        lines: list[list[list[float]]] = []
        km = 0.0
        # selve startkanten, så langt man kan nå direkte i hver tilladt retning (som
        # intervaller af kanten; resten kan nås via en rundtur og lægges til nedenfor)
        start_iv: list[tuple[float, float]] = []
        for f_end, ok in ((0.0, ow0 <= 0), (1.0, ow0 >= 0)):
            if not ok:
                continue
            span = abs(f_end - s.frac)
            reach = span if self.e_time[e0] <= 0 else min(span, limit / self.e_time[e0])
            f1 = s.frac + (reach if f_end > s.frac else -reach)
            start_iv.append((min(s.frac, f1), max(s.frac, f1)))
        dist = np.full(self.nv, np.inf)
        if starts:
            # én søgning pr. start (få knuder), min over starter inkl. startomkostning
            d = dijkstra(self.g_signal, directed=True, indices=starts, limit=limit)
            dist = np.min(np.atleast_2d(d) + np.array(cost)[:, None], axis=0)
            dist[dist > limit] = np.inf
        # Andel af hver kant, der nås fra u-enden (fa) og fra v-enden (fb), med ensretning
        t = np.maximum(self.e_time, 1e-9)
        with np.errstate(invalid="ignore"):
            fa = np.where((self.e_ow >= 0) & np.isfinite(dist[self.e_u]), (limit - dist[self.e_u]) / t, 0.0)
            fb = np.where((self.e_ow <= 0) & np.isfinite(dist[self.e_v]), (limit - dist[self.e_v]) / t, 0.0)
        fa = np.clip(np.nan_to_num(fa, posinf=1.0), 0, 1); fb = np.clip(np.nan_to_num(fb, posinf=1.0), 0, 1)
        # startkanten: foreningen af det direkte stykke og stykkerne fra enderne
        start_iv += [(0.0, float(fa[e0])), (1.0 - float(fb[e0]), 1.0)]
        merged: list[list[float]] = []
        for a, b in sorted(iv for iv in start_iv if iv[1] > iv[0]):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        for a, b in merged:
            lines.append(np.round(self._partial(e0, a, b), 5).tolist())
            km += (b - a) * self.e_len[e0] / 1000
        fa[e0] = fb[e0] = 0.0
        n_edges = 0
        for e in np.nonzero((fa > 0) | (fb > 0))[0].tolist():
            if fa[e] + fb[e] >= 1.0:
                parts = [(0.0, 1.0)]
            else:
                parts = [(f0, f1) for f0, f1, f in ((0.0, fa[e], fa[e]), (1.0, 1.0 - fb[e], fb[e])) if f > 0]
            for f0, f1 in parts:
                coords = self.edge_coords(e) if (f0, f1) == (0.0, 1.0) else self._partial(e, f0, f1)
                lines.append(np.round(coords, 5).tolist())
                km += abs(f1 - f0) * self.e_len[e] / 1000
            n_edges += 1
        isl = int(self.e_island[e0]) if self.e_island is not None else None
        return {"lines": lines, "km": round(km, 2), "kanter": n_edges, "snap_m": round(s.dist_m, 1), "oe": isl}

    def snap_point(self, lon: float, lat: float) -> tuple[float, float, Snap]:
        """Nærmeste punkt på vejnettet som (lon, lat, snap)."""
        s = self.snap(lon, lat)
        p = self._partial(s.edge, s.frac, s.frac)[0]
        return float(p[0]), float(p[1]), s

    def snap(self, lon: float, lat: float, exclude: np.ndarray | None = None) -> Snap:
        """Nærmeste punkt på en kant; exclude er en maske over kanter, der ikke må vælges
        (fx motorvejene, når ruten skal undgå dem, så den ikke starter på en motorvej)."""
        p = self._xy([lon], [lat])[0]
        # Nærmeste indekspunkt ligger d0 væk, så den nærmeste vej er højst d0 væk, og et
        # af dens indekspunkter ligger højst SNAP_SPACING_M / 2 længere ude. Alle kanter
        # med et punkt inden for den radius er derfor kandidater, og resultatet er eksakt.
        if exclude is None:
            d0, _ = self.tree.query(p)
        else:
            d0 = self._nearest_allowed(p, exclude)
        idxs = self.tree.query_ball_point(p, d0 + SNAP_SPACING_M / 2 + 1e-6)
        best = None
        for e in {int(self.pt_edge[i]) for i in idxs}:
            if exclude is not None and exclude[e]:
                continue
            xy = self._xy(*self.edge_coords(e).T)
            a, b = xy[:-1], xy[1:]
            ab = b - a
            l2 = np.maximum((ab ** 2).sum(1), 1e-9)
            tt = np.clip(((p - a) * ab).sum(1) / l2, 0, 1)
            proj = a + ab * tt[:, None]
            dist = np.sqrt(((proj - p) ** 2).sum(1))
            k = int(np.argmin(dist))
            seg = np.sqrt(l2)
            along = seg[:k].sum() + seg[k] * tt[k]
            frac = float(along / max(seg.sum(), 1e-9))
            if best is None or dist[k] < best.dist_m:
                best = Snap(e, frac, float(dist[k]))
        return best

    def _nearest_allowed(self, p: np.ndarray, exclude: np.ndarray) -> float:
        """Afstanden til det nærmeste indekspunkt på en kant, der ikke er udelukket."""
        k = 16
        while True:
            k = min(k, len(self.pt_edge))
            d, i = self.tree.query(p, k=k)
            ok = ~exclude[self.pt_edge[np.atleast_1d(i)]]
            if ok.any():
                return float(np.atleast_1d(d)[np.argmax(ok)])
            if k == len(self.pt_edge):
                return float(np.atleast_1d(d)[0])  # alt er udelukket: tag det nærmeste
            k *= 8

    def _partial(self, e: int, f0: float, f1: float) -> np.ndarray:
        """Geometri langs kant e fra andel f0 til f1 (f0 > f1 = baglæns)."""
        c = self.edge_coords(e)
        xy = self._xy(*c.T)
        cum = np.concatenate([[0], np.cumsum(np.sqrt((np.diff(xy, axis=0) ** 2).sum(1)))])
        total = max(cum[-1], 1e-9)

        def at(f):
            d = f * total
            i = int(np.clip(np.searchsorted(cum, d) - 1, 0, len(c) - 2))
            seg = max(cum[i + 1] - cum[i], 1e-9)
            r = (d - cum[i]) / seg
            return c[i] + (c[i + 1] - c[i]) * r, i

        p0, i0 = at(min(f0, f1)); p1, i1 = at(max(f0, f1))
        pts = np.vstack([p0, c[i0 + 1:i1 + 1], p1])
        return pts if f0 <= f1 else pts[::-1]

    def motorway_edges(self) -> np.ndarray:
        """Kanter med vejtype motorvej eller motorvejsrampe (tom uden vejtyper i grafen)."""
        if self.e_hw is None:
            return np.zeros(len(self.e_u), dtype=bool)
        codes = [i for i, h in enumerate(self.hw_names) if h in MOTORWAY]
        return np.isin(self.e_hw, codes)

    def motorway_mask(self) -> np.ndarray:
        """motorway_edges(), beregnet én gang."""
        m = self._mw_mask
        if m is None:
            m = self._mw_mask = self.motorway_edges()
        return m

    def _graph(self, avoid: bool, no_motorway: bool) -> csr_matrix:
        if not no_motorway:
            return self.g_signal if avoid else self.g_time
        with self._no_mw_lock:
            g = self._no_mw.get(avoid)
            if g is None:
                src, dst, t, sig = self._arcs
                keep = ~self.motorway_mask()[self.arc_eid]
                w = (t + BIG * sig) if avoid else t
                g = csr_matrix((w[keep], (src[keep], dst[keep])), shape=(self.nv, self.nv))
                self._no_mw[avoid] = g
            return g

    def _astar_weights(self, avoid: bool, no_motorway: bool) -> array:
        """Buernes vægte til A* (samme rækkefølge som CSR-grafen, der er sorteret efter
        (fra, til) uden dubletter, ligesom arc_eid); uden motorvej er motorvejsbuerne uendelige."""
        if not no_motorway:
            return self._a_w[avoid]
        with self._no_mw_lock:
            w = self._a_w_no_mw.get(avoid)
            if w is None:
                data = np.array(self._a_w[avoid], dtype=np.float64)
                data[self.motorway_mask()[self.arc_eid]] = math.inf
                w = self._a_w_no_mw[avoid] = _arr("d", data)
            return w

    def _astar(self, avoid: bool, starts: list, ends: list,
               no_motorway: bool = False) -> tuple[float, int, int, list[int]] | None:
        """A* med heapq og luftlinje / VMAX som heuristik (#1).

        starts/ends: [(knude, omkostning, ...)]. Giver (omkostning, start-indeks, slutknude,
        knuderne fra start til slut) eller None, hvis loftet over udvidede knuder nås."""
        ptr, idx = self._a_ptr, self._a_idx
        w = self._astar_weights(avoid, no_motorway)
        lon, lat, cl, k = self._a_lon, self._a_lat, self._h_cos, self._h_k
        targets = [(lon[n], lat[n]) for n, *_ in ends]
        ecost: dict[int, float] = {}
        for n, c, *_ in ends:
            ecost[n] = min(c, ecost.get(n, math.inf))
        hyp = math.hypot

        def h(v: int) -> float:
            x, y = lon[v], lat[v]
            return min(hyp((x - tx) * cl, y - ty) for tx, ty in targets) * k

        g: dict[int, float] = {}
        pred: dict[int, int] = {}
        origin: dict[int, int] = {}
        heap: list[tuple[float, float, int]] = []
        for si, (n, c, *_) in enumerate(starts):
            if c < g.get(n, math.inf):
                g[n] = c; pred[n] = -1; origin[n] = si
                heap.append((c + h(n), c, n))
        heapq.heapify(heap)
        push, pop = heapq.heappush, heapq.heappop
        best, best_node, expanded = math.inf, -1, 0
        cap = min(ASTAR_MAX_EXPANDED, ASTAR_MAX_EXPANDED_UDEN) if avoid else ASTAR_MAX_EXPANDED
        while heap:
            f, gu, u = pop(heap)
            if f >= best:
                break  # heuristikken overvurderer aldrig: intet i køen kan slå best
            if gu > g[u]:
                continue  # forældet indgang
            expanded += 1
            if expanded > cap:
                return None
            ec = ecost.get(u)
            if ec is not None and gu + ec < best:
                best, best_node = gu + ec, u
            for i in range(ptr[u], ptr[u + 1]):
                v = idx[i]
                nc = gu + w[i]
                if nc < g.get(v, math.inf):
                    g[v] = nc; pred[v] = u
                    push(heap, (nc + h(v), nc, v))
        if best_node < 0:
            return (math.inf, -1, -1, [])
        nodes = [best_node]
        while pred[nodes[-1]] >= 0:
            nodes.append(pred[nodes[-1]])
        nodes.reverse()
        # startknuden er en af starts; find den med dette g (den der gav stien)
        si = next(i for i, (n, c, *_) in enumerate(starts) if n == nodes[0] and c == g[nodes[0]])
        return best, si, best_node, nodes

    def _use_astar(self, avoid: bool, sa: "Snap", sb: "Snap", a, b) -> bool:
        """A* når turen er kort, og (uden lyskryds) start og mål ligger på samme ø: så findes
        en rute uden lyskryds, og A* holder sig inden for øen. Skal ruten gennem lyskryds,
        udvider A* hele øen, fordi straffen ikke indgår i heuristikken; der er Dijkstra bedst."""
        # luftlinjen mellem de kanter, der er snappet til (ikke de indtastede punkter, som kan
        # ligge langt fra vejnettet); en kantende er tæt nok til valget
        ua, ub = self.e_u[sa.edge], self.e_u[sb.edge]
        d = math.hypot((self.v_lon[ua] - self.v_lon[ub]) * self.coslat,
                       self.v_lat[ua] - self.v_lat[ub]) * math.radians(1) * EARTH_R
        if d > ASTAR_MAX_M:
            return False
        if not avoid:
            return True
        if self.e_island is None:
            return False
        ia, ib = int(self.e_island[sa.edge]), int(self.e_island[sb.edge])
        return ia >= 0 and ia == ib

    def route(self, a: tuple[float, float], b: tuple[float, float], avoid: bool = True,
              no_motorway: bool = False) -> dict:
        exclude = self.motorway_mask() if no_motorway else None
        sa, sb = self.snap(*a, exclude=exclude), self.snap(*b, exclude=exclude)
        graph = self._graph(avoid, no_motorway)
        ea, eb = sa.edge, sb.edge
        # startender: (knude, startomkostning, andel vi kører til)
        starts = []
        for node, f_end in ((self.e_u[ea], 0.0), (self.e_v[ea], 1.0)):
            ow = self.e_ow[ea]
            if (f_end == 1.0 and ow < 0) or (f_end == 0.0 and ow > 0):
                continue
            t = abs(f_end - sa.frac) * self.e_time[ea]
            starts.append((int(node), t + (BIG if avoid and self.v_signal[node] else 0.0), f_end))
        ends = []
        for node, f_end in ((self.e_u[eb], 0.0), (self.e_v[eb], 1.0)):
            ow = self.e_ow[eb]
            if (f_end == 1.0 and ow > 0) or (f_end == 0.0 and ow < 0):
                continue
            ends.append((int(node), abs(f_end - sb.frac) * self.e_time[eb], f_end))
        if not starts or not ends:
            return {"fejl": "Kunne ikke finde vej ved start eller mål"}

        best = None
        if ea == eb:  # samme kant: kør direkte langs den
            ow = self.e_ow[ea]
            if ow == 0 or (ow > 0 and sb.frac >= sa.frac) or (ow < 0 and sb.frac <= sa.frac):
                best = (abs(sb.frac - sa.frac) * self.e_time[ea], None, None, None)
        found = (self._astar(avoid, starts, ends, no_motorway)
                 if self._use_astar(avoid, sa, sb, a, b) else None)
        astar_nodes: list[int] | None = None
        if found is not None:
            c, si, enode, nodes = found
            if np.isfinite(c) and (best is None or c < best[0]):
                ef = min((e for e in ends if e[0] == enode), key=lambda e: e[1])[2]
                best = (c, si, enode, (starts[si][2], ef))
                astar_nodes = nodes
        else:
            idx = [s[0] for s in starts]
            dist, pred = dijkstra(graph, directed=True, indices=idx, return_predecessors=True)
            for si, (snode, scost, sf) in enumerate(starts):
                for enode, ecost, ef in ends:
                    c = scost + dist[si, enode] + ecost
                    if np.isfinite(c) and (best is None or c < best[0]):
                        best = (c, si, enode, (sf, ef))
        if best is None:
            return {"fejl": "Ingen rute fundet mellem de to punkter"}

        coords = []
        time_s = 0.0; length = 0.0; path_nodes: list[int] = []
        pieces: list[tuple[int, float, np.ndarray]] = []  # (vejnavn-id, meter, koordinater)

        def piece(e: int, c: np.ndarray, m: float) -> None:
            pieces.append((int(self.e_name[e]) if self.e_name is not None else -1, float(m), c))

        if best[1] is None:
            part = self._partial(ea, sa.frac, sb.frac)
            coords = part.tolist()
            time_s = abs(sb.frac - sa.frac) * self.e_time[ea]
            length = abs(sb.frac - sa.frac) * self.e_len[ea]
            piece(ea, part, length)
        else:
            si, enode, (sf, ef) = best[1], best[2], best[3]
            snode = starts[si][0]
            if astar_nodes is not None and best[1] is not None and astar_nodes[-1] == enode:
                nodes = astar_nodes
            else:
                nodes = [enode]
                while nodes[-1] != snode:
                    p = pred[si, nodes[-1]]
                    if p < 0:
                        return {"fejl": "Intern fejl i rutesporing"}
                    nodes.append(int(p))
                nodes.reverse()
            path_nodes = nodes
            part = self._partial(ea, sa.frac, sf)
            coords.extend(part.tolist())
            time_s += abs(sf - sa.frac) * self.e_time[ea]
            length += abs(sf - sa.frac) * self.e_len[ea]
            piece(ea, part, abs(sf - sa.frac) * self.e_len[ea])
            for u, v in zip(nodes[:-1], nodes[1:]):
                k = np.searchsorted(self.arc_key, u * self.nv + v)
                e = int(self.arc_eid[k])
                c = self.edge_coords(e)
                if self.e_u[e] != u:
                    c = c[::-1]
                coords.extend(c.tolist())
                time_s += self.e_time[e]; length += self.e_len[e]
                piece(e, c, self.e_len[e])
            part = self._partial(eb, ef, sb.frac)
            coords.extend(part.tolist())
            time_s += abs(ef - sb.frac) * self.e_time[eb]
            length += abs(ef - sb.frac) * self.e_len[eb]
            piece(eb, part, abs(ef - sb.frac) * self.e_len[eb])

        sig_nodes = [n for n in path_nodes if self.v_signal[n]]
        # lyskryds = antal skift ind i en ny klynge af signalnoder langs ruten
        # og ét kortpunkt pr. passeret lyskryds (midt i klyngens noder på ruten)
        lyskryds = 0; last = -2
        groups: list[list[int]] = []
        for n in sig_nodes:
            cl = int(self.v_cluster[n])
            if cl != last:
                lyskryds += 1
                last = cl
                groups.append([])
            groups[-1].append(n)
        kryds = [[round(float(np.mean(self.v_lon[g])), 6), round(float(np.mean(self.v_lat[g])), 6)]
                 for g in groups]
        oe = ([int(self.e_island[ea]), int(self.e_island[eb])]
              if self.e_island is not None else None)
        signal_pts = [[float(self.v_lon[n]), float(self.v_lat[n])] for n in sig_nodes]
        # fjern dubletpunkter
        dedup = [coords[0]] if coords else []
        for c in coords[1:]:
            if c != dedup[-1]:
                dedup.append(c)
        return {
            "tid_s": round(float(time_s), 1),
            "distance_m": round(float(length), 1),
            "lyskryds": lyskryds,
            "lyskrydsnoder": len(sig_nodes),
            "lyskryds_punkter": signal_pts,
            "lyskryds_kryds": kryds,
            "oe": oe,
            "geometri": {"type": "LineString",
                         "coordinates": [[round(x, 6), round(y, 6)] for x, y in dedup]},
            "snap_m": [round(sa.dist_m, 1), round(sb.dist_m, 1)],
            "vejvisning": directions(pieces, self.names, self.coslat),
        }
