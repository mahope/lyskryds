"""Bevar ruterne fra før hukommelsesoptimeringen (a3029ab, data/fyn)."""
import json
from pathlib import Path

import numpy as np
import pytest

from api.routing import Router


@pytest.fixture(scope="module")
def router():
    return Router(Path("data/fyn/graph.npz"))


def test_astar_deler_csr_data(router):
    # En kopi af CSR-vægtene og indekserne koster RAM proportionalt med grafen.
    assert np.shares_memory(router._a_ptr, router.g_time.indptr)
    assert np.shares_memory(router._a_idx, router.g_time.indices)
    assert np.shares_memory(router._a_w[False], router.g_time.data)
    assert np.shares_memory(router._a_w[True], router.g_signal.data)
    assert router.e_u.itemsize == router.e_v.itemsize == router.arc_eid.itemsize == 4


@pytest.mark.parametrize("ref", json.loads(
    (Path(__file__).parent / "fixtures/ruter_fyn.json").read_text()))
def test_rute_som_foer(router, ref):
    r = router.route(ref["a"], ref["b"], avoid=ref["avoid"], no_motorway=ref["no_motorway"])
    assert r["tid_s"] == ref["tid_s"]
    assert r["lyskryds"] == ref["lyskryds"]
    coords = np.asarray(r["geometri"]["coordinates"])
    expected = np.asarray(ref["geometri"])
    assert coords.shape == expected.shape
    delta = (coords - expected) * [111_195 * router.coslat, 111_195]
    assert np.linalg.norm(delta, axis=1).max() <= 1
