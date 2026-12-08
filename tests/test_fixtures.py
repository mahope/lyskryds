"""Den fælles API-fixture genbruger data, men ikke svar mellem testene."""

import pytest

from api import main


@pytest.fixture(scope="module")
def foerste_fixtures():
    # Hold referencerne levende mellem testkaldene, så identitet kan sammenlignes.
    return {}


@pytest.mark.parametrize("forsog", [1, 2])
def test_client_bruger_faelles_graf(client, router, fyn_data, foerste_fixtures, forsog):
    assert foerste_fixtures.setdefault("data", fyn_data) is fyn_data
    assert foerste_fixtures.setdefault("router", router) is router
    assert main.ROUTER is router
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("forsog", [1, 2])
def test_client_starter_med_tom_rutecache(client, forsog):
    assert main._route_cached.cache_info().currsize == 0
    r = client.get("/api/rute?fra=10.790238,55.312702&til=9.735533,55.504578")
    assert r.status_code == 200
    assert main._route_cached.cache_info().currsize == 1
