"""Byg routing-graf, lyskryds-fri øer og adresseindeks fra et OSM-pbf-udtræk.

Kør:  uv run --group pipeline python pipeline/build.py --pbf raw/denmark-latest.osm.pbf \
          --region fyn --out data/fyn

pbf'en streames med pyosmium. Nodekoordinater ligger i et disk-baseret indeks
(sparse_file_array), så RAM-forbruget holdes nede. Vejdata samles i kompakte
array.array-buffere og bearbejdes bagefter med numpy/scipy.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import tempfile
import time
from array import array

import numpy as np
import osmium
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from regions import REGIONS, point_in_polygon

DRIVE = {
    "motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
    "residential", "living_street",
    "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
}
# km/t når maxspeed mangler
DEFAULT_SPEED = {
    "motorway": 120, "trunk": 90, "primary": 75, "secondary": 65, "tertiary": 55,
    "unclassified": 50, "residential": 35, "living_street": 10,
    "motorway_link": 60, "trunk_link": 50, "primary_link": 45,
    "secondary_link": 40, "tertiary_link": 35,
}
NAMED_SPEED = {"dk:urban": 50, "dk:rural": 80, "dk:motorway": 130, "dk:living_street": 15}
BLOCKED_ACCESS = {"no", "private"}
CLUSTER_RADIUS_M = 40.0  # signalnoder tættere end dette regnes som samme lyskryds
EARTH_R = 6371008.8


def parse_speed(tags, hw: str) -> float:
    raw = (tags.get("maxspeed") or "").strip().lower()
    speed = None
    if raw:
        if raw in NAMED_SPEED:
            speed = NAMED_SPEED[raw]
        else:
            num = raw.split()[0].split(";")[0]
            try:
                speed = float(num)
                if "mph" in raw:
                    speed *= 1.609
            except ValueError:
                speed = None
    if not speed or speed <= 0:
        speed = DEFAULT_SPEED[hw]
    # lidt under skiltet hastighed i snit (kryds, sving, trafik)
    return max(5.0, speed * (0.9 if hw.startswith("motorway") else 0.8))


def oneway_dir(tags, hw: str) -> int:
    """1 = kun frem, -1 = kun bagud, 0 = begge veje."""
    ow = (tags.get("oneway") or "").lower()
    if ow in ("yes", "true", "1"):
        return 1
    if ow == "-1" or ow == "reverse":
        return -1
    if ow == "no":
        return 0
    if hw == "motorway" or tags.get("junction") in ("roundabout", "circular"):
        return 1
    return 0


def is_signal(tags) -> bool:
    if tags.get("highway") == "traffic_signals":
        return True
    # fodgængerlys der ligger på en kørbar vej stopper også biler
    if tags.get("crossing") == "traffic_signals" or tags.get("crossing:signals") == "yes":
        return True
    return False


class Collector(osmium.SimpleHandler):
    def __init__(self, region, addr_out):
        super().__init__()
        self.region = region
        self.signals: set[int] = set()
        self.addr_out = addr_out
        self.n_addr = 0
        # vejbuffere
        self.refs = array("q")
        self.lons = array("d")
        self.lats = array("d")
        self.way_start = array("q", [0])
        self.way_speed = array("f")
        self.way_oneway = array("b")
        self.way_hw = array("B")
        self.hw_codes = {h: i for i, h in enumerate(sorted(DRIVE))}

    def inside(self, lon, lat) -> bool:
        if self.region is None:
            return True
        return point_in_polygon(lon, lat, self.region)

    def node(self, n):
        tags = n.tags
        if len(tags) == 0:
            return
        if is_signal(tags):
            self.signals.add(n.id)
        if "addr:housenumber" in tags and "addr:street" in tags:
            loc = n.location
            if not loc.valid() or not self.inside(loc.lon, loc.lat):
                return
            self.addr_out.write(
                "\t".join((
                    tags.get("addr:street"), tags.get("addr:housenumber"),
                    tags.get("addr:postcode", ""), tags.get("addr:city", ""),
                    f"{loc.lon:.6f}", f"{loc.lat:.6f}",
                )).replace("\n", " ") + "\n"
            )
            self.n_addr += 1

    def way(self, w):
        tags = w.tags
        hw = tags.get("highway")
        if hw not in DRIVE:
            return
        if tags.get("area") == "yes":
            return
        if tags.get("access") in BLOCKED_ACCESS or tags.get("motor_vehicle") in BLOCKED_ACCESS \
                or tags.get("motorcar") in BLOCKED_ACCESS:
            return
        speed = parse_speed(tags, hw)
        ow = oneway_dir(tags, hw)
        code = self.hw_codes[hw]
        # del vejen op i sammenhængende stykker inden for regionen
        run_refs, run_lon, run_lat = [], [], []

        def flush():
            if len(run_refs) >= 2:
                self.refs.extend(run_refs)
                self.lons.extend(run_lon)
                self.lats.extend(run_lat)
                self.way_start.append(len(self.refs))
                self.way_speed.append(speed)
                self.way_oneway.append(ow)
                self.way_hw.append(code)
            run_refs.clear(); run_lon.clear(); run_lat.clear()

        for nd in w.nodes:
            loc = nd.location
            if not loc.valid() or not self.inside(loc.lon, loc.lat):
                flush()
                continue
            if run_refs and run_refs[-1] == nd.ref:
                continue
            run_refs.append(nd.ref); run_lon.append(loc.lon); run_lat.append(loc.lat)
        flush()


def seg_lengths(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Haversine-længde (m) mellem på hinanden følgende punkter."""
    lo1, la1 = np.radians(lon[:-1]), np.radians(lat[:-1])
    lo2, la2 = np.radians(lon[1:]), np.radians(lat[1:])
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


def greedy_colors(n: int, pairs: set[tuple[int, int]], k: int = 8) -> np.ndarray:
    adj: list[set[int]] = [set() for _ in range(n)]
    for a, b in pairs:
        adj[a].add(b); adj[b].add(a)
    colors = np.zeros(n, dtype=np.int16)
    for i in range(n):  # øer er sorteret efter størrelse; de store vælger først
        used = {colors[j] for j in adj[i] if j < i}
        c = (i % k)
        for step in range(k):
            cand = (i + step) % k
            if cand not in used:
                c = cand
                break
        colors[i] = c
    return colors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pbf", required=True)
    ap.add_argument("--region", default="fyn", help="regionsnavn eller 'dk' for hele landet")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    region = None if args.region == "dk" else REGIONS[args.region]
    t0 = time.time()

    # ---------- 1. stream pbf ----------
    addr_path = os.path.join(args.out, "addresses.tsv.gz")
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(args.out))) as tmp, \
            gzip.open(addr_path, "wt", encoding="utf-8", compresslevel=6) as addr_out:
        h = Collector(region, addr_out)
        idx = os.path.join(tmp, "nodes.idx")
        h.apply_file(args.pbf, locations=True, idx=f"sparse_file_array,{idx}")
    print(f"[{time.time()-t0:.0f}s] veje={len(h.way_start)-1} vejnoder={len(h.refs)} "
          f"signaltags={len(h.signals)} adresser={h.n_addr}")

    refs = np.frombuffer(h.refs, dtype=np.int64)
    lons = np.frombuffer(h.lons, dtype=np.float64)
    lats = np.frombuffer(h.lats, dtype=np.float64)
    wstart = np.frombuffer(h.way_start, dtype=np.int64)
    wspeed = np.frombuffer(h.way_speed, dtype=np.float32)
    wow = np.frombuffer(h.way_oneway, dtype=np.int8)
    whw = np.frombuffer(h.way_hw, dtype=np.uint8)
    hw_names = sorted(DRIVE)
    nways = len(wstart) - 1
    del h.refs, h.lons, h.lats

    # ---------- 2. vælg graf-knuder ----------
    uniq, counts = np.unique(refs, return_counts=True)
    is_vertex_id = counts > 1
    sig_ids = np.fromiter(h.signals, dtype=np.int64)
    is_vertex_id |= np.isin(uniq, sig_ids)
    endpoints = np.concatenate([refs[wstart[:-1]], refs[wstart[1:] - 1]])
    is_vertex_id |= np.isin(uniq, endpoints)
    vert_ids = uniq[is_vertex_id]
    pos = np.searchsorted(vert_ids, refs)
    pos[pos >= len(vert_ids)] = 0
    point_is_vertex = vert_ids[pos] == refs
    point_vidx = np.where(point_is_vertex, pos, -1)
    nv = len(vert_ids)
    v_lon = np.zeros(nv); v_lat = np.zeros(nv)
    v_lon[point_vidx[point_is_vertex]] = lons[point_is_vertex]
    v_lat[point_vidx[point_is_vertex]] = lats[point_is_vertex]
    v_signal = np.isin(vert_ids, sig_ids)
    print(f"[{time.time()-t0:.0f}s] knuder={nv} lyskrydsnoder={int(v_signal.sum())}")

    # ---------- 3. kanter ----------
    seglen = np.zeros(len(refs))
    seglen[:-1] = seg_lengths(lons, lats)
    e_u, e_v, e_len, e_time, e_ow, e_hw = (array("i"), array("i"), array("f"),
                                           array("f"), array("b"), array("B"))
    e_gstart = array("q", [0])
    g_lon, g_lat = array("d"), array("d")
    for w in range(nways):
        s, e = int(wstart[w]), int(wstart[w + 1])
        vpos = np.nonzero(point_is_vertex[s:e])[0] + s
        mps = float(wspeed[w]) / 3.6
        for a, b in zip(vpos[:-1], vpos[1:]):
            length = float(seglen[a:b].sum())
            e_u.append(int(point_vidx[a])); e_v.append(int(point_vidx[b]))
            e_len.append(length); e_time.append(length / mps)
            e_ow.append(int(wow[w])); e_hw.append(int(whw[w]))
            g_lon.extend(lons[a:b + 1]); g_lat.extend(lats[a:b + 1])
            e_gstart.append(len(g_lon))
    e_u = np.frombuffer(e_u, dtype=np.int32); e_v = np.frombuffer(e_v, dtype=np.int32)
    e_len = np.frombuffer(e_len, dtype=np.float32); e_time = np.frombuffer(e_time, dtype=np.float32)
    e_ow = np.frombuffer(e_ow, dtype=np.int8); e_hw = np.frombuffer(e_hw, dtype=np.uint8)
    e_gstart = np.frombuffer(e_gstart, dtype=np.int64)
    g_lon = np.frombuffer(g_lon, dtype=np.float64); g_lat = np.frombuffer(g_lat, dtype=np.float64)
    ne = len(e_u)
    del refs, lons, lats, seglen
    print(f"[{time.time()-t0:.0f}s] kanter={ne} geometripunkter={len(g_lon)}")

    # ---------- 4. lyskryds-klynger ----------
    sig_idx = np.nonzero(v_signal)[0]
    v_cluster = np.full(nv, -1, dtype=np.int32)
    n_clusters = 0
    if len(sig_idx):
        lat0 = math.radians(float(v_lat[sig_idx].mean()))
        xy = np.column_stack([np.radians(v_lon[sig_idx]) * math.cos(lat0) * EARTH_R,
                              np.radians(v_lat[sig_idx]) * EARTH_R])
        pairs = cKDTree(xy).query_pairs(CLUSTER_RADIUS_M, output_type="ndarray")
        m = len(sig_idx)
        g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(m, m)) if len(pairs) \
            else coo_matrix((m, m))
        n_clusters, lab = connected_components(g, directed=False)
        v_cluster[sig_idx] = lab

    # ---------- 5. øer ----------
    usable = (~v_signal[e_u]) & (~v_signal[e_v]) & (e_u != e_v)
    g = coo_matrix((np.ones(int(usable.sum())), (e_u[usable], e_v[usable])), shape=(nv, nv))
    _, comp = connected_components(g, directed=False)
    # øens id for hver kant: fra en ikke-signal-ende; kant mellem to signaler = -1
    e_comp = np.where(~v_signal[e_u], comp[e_u], np.where(~v_signal[e_v], comp[e_v], -1))
    has_edge = e_comp >= 0
    comp_km = np.bincount(e_comp[has_edge], weights=e_len[has_edge], minlength=comp.max() + 1) / 1000
    comp_edges = np.bincount(e_comp[has_edge], minlength=comp.max() + 1)
    live = np.nonzero(comp_edges > 0)[0]
    order = live[np.argsort(-comp_km[live], kind="stable")]
    rank = np.full(comp.max() + 1, -1, dtype=np.int32)
    rank[order] = np.arange(len(order), dtype=np.int32)
    e_island = np.where(has_edge, rank[np.maximum(e_comp, 0)], -1).astype(np.int32)
    n_islands = len(order)
    isl_km = comp_km[order]
    isl_edges = comp_edges[order]

    # nabo-øer: to øer der rører samme lyskryds-klynge
    touch: dict[int, set[int]] = {}
    for col_e, col_v in ((e_u, e_v), (e_v, e_u)):
        msk = v_signal[col_v] & (e_island >= 0)
        for isl, cl in zip(e_island[msk], v_cluster[col_v[msk]]):
            touch.setdefault(int(cl), set()).add(int(isl))
    adj_pairs = set()
    for s in touch.values():
        s = sorted(s)
        for i in range(len(s)):
            for j in range(i + 1, min(len(s), i + 8)):
                adj_pairs.add((s[i], s[j]))
    colors = greedy_colors(n_islands, adj_pairs)
    print(f"[{time.time()-t0:.0f}s] øer={n_islands} klynger={n_clusters}")

    # ---------- 6. geometri (forenklet) ----------
    lines = shapely.linestrings(np.column_stack([g_lon, g_lat]),
                                indices=np.repeat(np.arange(ne), np.diff(e_gstart)))
    simp = shapely.simplify(lines, 0.00002, preserve_topology=False)
    coords, cidx = shapely.get_coordinates(simp, return_index=True)
    s_start = np.concatenate([[0], np.cumsum(np.bincount(cidx, minlength=ne))]).astype(np.int64)
    coords = np.round(coords, 6)

    # graf til API'et
    np.savez_compressed(
        os.path.join(args.out, "graph.npz"),
        v_lon=v_lon, v_lat=v_lat, v_signal=v_signal, v_cluster=v_cluster,
        e_u=e_u, e_v=e_v, e_len=e_len, e_time=e_time, e_ow=e_ow, e_hw=e_hw,
        e_island=e_island, g_start=s_start, g_lon=coords[:, 0], g_lat=coords[:, 1],
    )

    # ø-GeoJSON: én MultiLineString pr. ø (+ en for signal-mellemstykker)
    by_isl = np.argsort(e_island, kind="stable")
    bounds = np.searchsorted(e_island[by_isl], np.arange(-1, n_islands + 1))

    def r5(a):
        return [[round(float(x), 5), round(float(y), 5)] for x, y in a]

    feats = []
    for isl in range(-1, n_islands):
        es = by_isl[bounds[isl + 1]:bounds[isl + 2]]
        if len(es) == 0:
            continue
        mls = [r5(coords[s_start[e]:s_start[e + 1]]) for e in es]
        props = {"id": int(isl)}
        if isl >= 0:
            props.update(km=round(float(isl_km[isl]), 2), c=int(colors[isl]),
                         edges=int(isl_edges[isl]))
        else:
            props.update(km=round(float(e_len[es].sum() / 1000), 2), c=-1)
        feats.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "MultiLineString", "coordinates": mls}})
    with open(os.path.join(args.out, "islands.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, separators=(",", ":"))

    sig_feats = []
    for cl in range(n_clusters):
        members = sig_idx[v_cluster[sig_idx] == cl]
        sig_feats.append({"type": "Feature", "properties": {"n": int(len(members))},
                          "geometry": {"type": "Point", "coordinates": [
                              round(float(v_lon[members].mean()), 6),
                              round(float(v_lat[members].mean()), 6)]}})
    with open(os.path.join(args.out, "signals.geojson"), "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": sig_feats}, f, separators=(",", ":"))

    small = isl_km < 1.0
    stats = {
        "region": args.region,
        "built": time.strftime("%Y-%m-%d"),
        "lyskryds": int(n_clusters),
        "lyskrydsnoder": int(v_signal.sum()),
        "veje_km": round(float(e_len.sum() / 1000), 1),
        "oer": int(n_islands),
        "oer_over_1km": int((~small).sum()),
        "stoerste_oe_km": round(float(isl_km[0]), 1) if n_islands else 0,
        "stoerste_oe_andel": round(float(isl_km[0] / isl_km.sum()), 3) if n_islands else 0,
        "mindste_oe_km": round(float(isl_km[-1]), 3) if n_islands else 0,
        "top10_km": [round(float(x), 1) for x in isl_km[:10]],
        "knuder": int(nv), "kanter": int(ne),
    }
    with open(os.path.join(args.out, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False))
    print(f"[{time.time()-t0:.0f}s] færdig")


if __name__ == "__main__":
    main()
