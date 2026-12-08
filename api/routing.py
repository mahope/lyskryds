"""Ruteberegning med leksikografisk cost: (antal lyskrydsnoder, rejsetid).

Grafen kommer fra pipeline/build.py (graph.npz). Hver kant u->v koster
rejsetid + BIG * [v er lyskrydsnode]. BIG er større end enhver realistisk
rejsetid, så A*-søgningen minimerer først antallet af passerede lyskrydsnoder og
derefter tiden. Start/mål snappes til nærmeste punkt på en kant, og ruten kan
gå ud ad begge ender af kanten.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

BIG = 1.0e7  # sekunder (~116 døgn) pr. lyskrydsnode
EARTH_R = 6371008.8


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
        self.g_start = d["g_start"]; self.g_lon = d["g_lon"]; self.g_lat = d["g_lat"]
        self.nv = len(self.v_lon)
        self.lat0 = float(np.radians(np.mean(self.v_lat)))
        self.coslat = float(np.cos(self.lat0))

        # retningsbestemte buer
        fwd = self.e_ow >= 0
        bwd = self.e_ow <= 0
        ids = np.arange(len(self.e_u))
        src = np.concatenate([self.e_u[fwd], self.e_v[bwd]])
        dst = np.concatenate([self.e_v[fwd], self.e_u[bwd]])
        eid = np.concatenate([ids[fwd], ids[bwd]])
        keep = src != dst
        src, dst, eid = src[keep], dst[keep], eid[keep]
        t = np.maximum(self.e_time[eid], 0.01)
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
        # A* kører i ren Python; lister er markant hurtigere at indeksere end numpy-arrays
        self._adj = {
            avoid: (g.indptr.tolist(), g.indices.tolist(), g.data.tolist())
            for avoid, g in ((True, self.g_signal), (False, self.g_time))
        }
        vx, vy = self._xy(self.v_lon, self.v_lat).T
        self._vx, self._vy = vx.tolist(), vy.tolist()
        # højeste hastighed i grafen (m/s) med lidt luft, så heuristikken aldrig overvurderer
        self.vmax = float(np.max(self.e_len / np.maximum(self.e_time, 0.01))) * 1.05
        # ø pr. knude (-2 = lyskrydsnode eller ukendt). Øerne er sammenhængende komponenter
        # uden lyskrydsnoder, så fra en knude på en anden ø end målet skal ruten mindst
        # igennem én lyskrydsnode.
        v_isl = np.full(self.nv, -2, dtype=np.int64)
        if self.e_island is not None:
            for end in (self.e_u, self.e_v):
                ok = (self.e_island >= 0) & ~self.v_signal[end].astype(bool)
                v_isl[end[ok]] = self.e_island[ok]
        self._v_isl = v_isl.tolist()

        # KD-træ over alle geometripunkter (i meter) til snapping
        n_pts = np.diff(self.g_start)
        self.pt_edge = np.repeat(np.arange(len(self.e_u)), n_pts)
        self.tree = cKDTree(self._xy(self.g_lon, self.g_lat))

    def warmup(self) -> None:
        """Ét rutekald i begge moduser, så første rigtige kald ikke betaler opstartsomkostninger."""
        a = (float(self.v_lon[0]), float(self.v_lat[0]))
        b = (float(self.v_lon[self.nv // 2]), float(self.v_lat[self.nv // 2]))
        for avoid in (True, False):
            self.route(a, b, avoid=avoid)

    def _astar(self, starts, ends, goal, goal_snap_m: float, avoid: bool,
               goal_island: int | None = None, bound: float = math.inf):
        """A* fra flere startknuder (med startomkostning) til flere slutknuder (med slutomkostning).

        Heuristikken har to dele, som begge er tilladelige og konsistente:
        - tid: max(0, luftlinje til `goal` - målets snapafstand) / vmax. Det snappede målpunkt
          ligger højst snapafstanden fra `goal`, og ingen kant køres hurtigere end vmax.
        - lyskryds (kun når de undgås): BIG for en knude på en anden ø end målkanten
          (`goal_island`), for derfra skal ruten mindst igennem én lyskrydsnode.
        Resultatet er derfor det samme som med Dijkstra, men med langt færre ekspanderede knuder.

        Returnerer (cost, startindeks, knudesti, slutandel) eller None, hvis intet er
        billigere end `bound`. Antal ekspanderede knuder gemmes i `last_expanded` (måling).
        """
        indptr, indices, weights = self._adj[avoid]
        vx, vy, v_isl = self._vx, self._vy, self._v_isl
        gx, gy = self._xy([goal[0]], [goal[1]])[0].tolist()
        inv_v = 1.0 / self.vmax
        hypot = math.hypot
        push, pop = heapq.heappush, heapq.heappop
        goal_isl = goal_island if avoid else None

        def h(n: int) -> float:
            t = max(0.0, hypot(vx[n] - gx, vy[n] - gy) - goal_snap_m) * inv_v
            if goal_isl is not None and v_isl[n] != -2 and v_isl[n] != goal_isl:
                t += BIG
            return t

        dist: dict[int, float] = {}
        pred: dict[int, int] = {}
        origin: dict[int, int] = {}  # startknude -> indeks i starts
        heap: list[tuple[float, float, int]] = []
        for si, (node, cost, _) in enumerate(starts):
            if cost < dist.get(node, math.inf):
                dist[node] = cost; pred[node] = -1; origin[node] = si
                push(heap, (cost + h(node), cost, node))
        end_cost: dict[int, tuple[float, float]] = {}
        for node, cost, f in ends:
            if cost < end_cost.get(node, (math.inf, 0.0))[0]:
                end_cost[node] = (cost, f)

        best, best_end, expanded = bound, -1, 0
        while heap:
            f, g, u = pop(heap)
            if f >= best:
                break
            if g > dist[u]:
                continue
            expanded += 1
            ec = end_cost.get(u)
            if ec is not None and g + ec[0] < best:
                best, best_end = g + ec[0], u
            for k in range(indptr[u], indptr[u + 1]):
                v = indices[k]
                ng = g + weights[k]
                if ng < dist.get(v, math.inf):
                    dist[v] = ng; pred[v] = u
                    push(heap, (ng + h(v), ng, v))
        self.last_expanded = expanded
        if best_end < 0:
            return None
        nodes = [best_end]
        while pred[nodes[-1]] >= 0:
            nodes.append(pred[nodes[-1]])
        nodes.reverse()
        return best, origin[nodes[0]], nodes, end_cost[best_end][1]

    def _xy(self, lon, lat):
        lon = np.asarray(lon, dtype=np.float64); lat = np.asarray(lat, dtype=np.float64)
        return np.column_stack([np.radians(lon) * self.coslat * EARTH_R, np.radians(lat) * EARTH_R])

    def edge_coords(self, e: int) -> np.ndarray:
        s, t = self.g_start[e], self.g_start[e + 1]
        return np.column_stack([self.g_lon[s:t], self.g_lat[s:t]]).astype(np.float64)

    def snap(self, lon: float, lat: float) -> Snap:
        p = self._xy([lon], [lat])[0]
        _, idxs = self.tree.query(p, k=8)
        best = None
        for e in {int(self.pt_edge[i]) for i in np.atleast_1d(idxs)}:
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

    def route(self, a: tuple[float, float], b: tuple[float, float], avoid: bool = True) -> dict:
        sa, sb = self.snap(*a), self.snap(*b)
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
        bound = best[0] if best is not None else math.inf
        goal_isl = int(self.e_island[eb]) if self.e_island is not None else None
        found = self._astar(starts, ends, b, sb.dist_m, avoid, goal_isl, bound)
        if found is not None:
            c, si, nodes, ef = found
            best = (c, si, nodes, (starts[si][2], ef))
        if best is None:
            return {"fejl": "Ingen rute fundet mellem de to punkter"}

        coords = []
        time_s = 0.0; length = 0.0; path_nodes: list[int] = []
        if best[1] is None:
            coords = self._partial(ea, sa.frac, sb.frac).tolist()
            time_s = abs(sb.frac - sa.frac) * self.e_time[ea]
            length = abs(sb.frac - sa.frac) * self.e_len[ea]
        else:
            nodes, (sf, ef) = best[2], best[3]
            path_nodes = nodes
            coords.extend(self._partial(ea, sa.frac, sf).tolist())
            time_s += abs(sf - sa.frac) * self.e_time[ea]
            length += abs(sf - sa.frac) * self.e_len[ea]
            for u, v in zip(nodes[:-1], nodes[1:]):
                k = np.searchsorted(self.arc_key, u * self.nv + v)
                e = int(self.arc_eid[k])
                c = self.edge_coords(e)
                if self.e_u[e] != u:
                    c = c[::-1]
                coords.extend(c.tolist())
                time_s += self.e_time[e]; length += self.e_len[e]
            coords.extend(self._partial(eb, ef, sb.frac).tolist())
            time_s += abs(ef - sb.frac) * self.e_time[eb]
            length += abs(ef - sb.frac) * self.e_len[eb]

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
        }
