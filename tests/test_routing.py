"""Leksikografisk cost: færrest lyskryds først, derefter tid."""

import numpy as np

from api.routing import Router


def make_graph(tmp_path, signal_on_short: bool, oneway_long: int = 0):
    # 0 --(kort, via 1)--> 2  og  0 --(lang, via 3)--> 2
    #        1 (lyskryds?)                3 (aldrig lyskryds)
    v_lon = np.array([10.00, 10.01, 10.02, 10.01])
    v_lat = np.array([55.00, 55.00, 55.00, 55.02])
    v_signal = np.array([False, signal_on_short, False, False])
    e_u = np.array([0, 1, 0, 3], dtype=np.int32)
    e_v = np.array([1, 2, 3, 2], dtype=np.int32)
    e_len = np.array([640, 640, 2400, 2400], dtype=np.float32)
    e_time = e_len / 10
    e_ow = np.array([0, 0, oneway_long, oneway_long], dtype=np.int8)
    g_start = np.arange(0, 9, 2, dtype=np.int64)
    g_lon = np.concatenate([[v_lon[u], v_lon[v]] for u, v in zip(e_u, e_v)])
    g_lat = np.concatenate([[v_lat[u], v_lat[v]] for u, v in zip(e_u, e_v)])
    p = tmp_path / "graph.npz"
    np.savez(p, v_lon=v_lon, v_lat=v_lat, v_signal=v_signal,
             v_cluster=np.where(v_signal, 0, -1).astype(np.int32),
             e_u=e_u, e_v=e_v, e_len=e_len, e_time=e_time, e_ow=e_ow,
             e_island=np.zeros(4, dtype=np.int32), e_hw=np.zeros(4, dtype=np.uint8),
             g_start=g_start, g_lon=g_lon, g_lat=g_lat)
    return Router(p)


A = (10.0005, 55.0)   # lige ved knude 0
B = (10.0195, 55.0)   # lige ved knude 2


def test_avoids_signal_even_if_slower(tmp_path):
    r = make_graph(tmp_path, signal_on_short=True)
    uden = r.route(A, B, avoid=True)
    normal = r.route(A, B, avoid=False)
    assert uden["lyskryds"] == 0
    assert normal["lyskryds"] == 1
    assert uden["tid_s"] > normal["tid_s"]


def test_fastest_when_no_signals(tmp_path):
    r = make_graph(tmp_path, signal_on_short=False)
    uden = r.route(A, B, avoid=True)
    assert uden["lyskryds"] == 0
    assert uden["distance_m"] < 1500


def test_minimum_count_when_unavoidable(tmp_path):
    # den lange vej er ensrettet den forkerte vej (2 -> 3 -> 0), så lyskrydset må passeres
    r = make_graph(tmp_path, signal_on_short=True, oneway_long=-1)
    uden = r.route(A, B, avoid=True)
    assert uden["lyskryds"] == 1
    assert uden["distance_m"] < 1500


def test_one_point_per_junction_and_islands(tmp_path):
    r = make_graph(tmp_path, signal_on_short=True)
    normal = r.route(A, B, avoid=False)
    assert normal["lyskryds_kryds"] == [[10.01, 55.0]]
    assert normal["oe"] == [0, 0]
    uden = r.route(A, B, avoid=True)
    assert uden["lyskryds_kryds"] == []
