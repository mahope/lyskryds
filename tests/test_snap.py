"""Snap til nærmeste vej skal være eksakt, også ved lange kanter med få geometripunkter (#7)."""

import numpy as np

from api.routing import Router


def make_router(tmp_path, edges):
    """edges: liste af ((lon0, lat0), (lon1, lat1)); hver kant får egne to knuder."""
    v = [p for e in edges for p in e]
    v_lon = np.array([p[0] for p in v]); v_lat = np.array([p[1] for p in v])
    n = len(edges)
    e_u = np.arange(0, 2 * n, 2, dtype=np.int32); e_v = e_u + 1
    e_len = np.full(n, 1000, dtype=np.float32)
    p = tmp_path / "graph.npz"
    np.savez(p, v_lon=v_lon, v_lat=v_lat, v_signal=np.zeros(2 * n, bool),
             v_cluster=np.full(2 * n, -1, np.int32), e_u=e_u, e_v=e_v, e_len=e_len,
             e_time=e_len / 10, e_ow=np.zeros(n, np.int8), e_island=np.zeros(n, np.int32),
             e_hw=np.zeros(n, np.uint8), g_start=np.arange(0, 2 * n + 1, 2, dtype=np.int64),
             g_lon=v_lon, g_lat=v_lat)
    return Router(p)


def test_lang_kant_findes_selv_med_mange_naermere_knuder(tmp_path):
    # Kant 0: lang vej (ca. 13 km) fra vest til øst, punktet ligger 5 m nord for dens midte.
    # Kant 1-12: korte stumper ca. 300 m syd for punktet; deres knuder er tættere på
    # punktet end den lange vejs endepunkter, så et k-nærmeste-punkter-opslag ser dem først.
    edges = [((10.0, 55.0), (10.2, 55.0))]
    for i in range(12):
        lon = 10.1 + (i - 6) * 0.0005
        edges.append(((lon, 54.9973), (lon + 0.0002, 54.9973)))
    r = make_router(tmp_path, edges)
    s = r.snap(10.1, 55.000045)
    assert s.edge == 0
    assert s.dist_m < 6
    assert abs(s.frac - 0.5) < 0.01


def test_snap_paa_fyn_er_eksakt_mod_brute_force():
    from pathlib import Path
    r = Router(Path("data/fyn/graph.npz"))
    rng = np.random.default_rng(7)
    pts = np.column_stack([rng.uniform(9.9, 10.8, 40), rng.uniform(55.0, 55.6, 40)])
    # brute force: afstand til alle segmenter
    xy = r._xy(r.g_lon, r.g_lat)
    seg_a = np.delete(xy, r.g_start[1:] - 1, axis=0)
    seg_b = np.delete(xy, r.g_start[:-1], axis=0)
    ab = seg_b - seg_a
    l2 = np.maximum((ab ** 2).sum(1), 1e-9)
    for lon, lat in pts:
        p = r._xy([lon], [lat])[0]
        t = np.clip(((p - seg_a) * ab).sum(1) / l2, 0, 1)
        d = np.sqrt(((seg_a + ab * t[:, None] - p) ** 2).sum(1)).min()
        assert abs(r.snap(lon, lat).dist_m - d) < 0.01
