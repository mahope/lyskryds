"""Grafen fra pipelinen har vejnavne og ø-farver (#15, #22)."""

from pathlib import Path

import numpy as np

from api.routing import Router

GRAPH = Path("data/fyn/graph.npz")


def test_vejnavne_pr_kant():
    r = Router(GRAPH)
    assert r.e_name is not None and r.names is not None
    assert len(r.e_name) == len(r.e_u)
    names = set(r.names.tolist())
    assert {"Vestergade", "Rugårdsvej", "E20"} <= names  # æøå bevares; motorvejen har sit vejnummer
    assert ((r.e_name >= -1) & (r.e_name < len(r.names))).all()
    assert (r.e_name >= 0).mean() > 0.8  # langt de fleste veje har et navn


def test_oe_farver_og_km():
    d = np.load(GRAPH)
    assert len(d["i_color"]) == len(d["i_km"]) == int(d["e_island"].max()) + 1
    assert d["i_km"][0] == d["i_km"].max()  # ø 0 er den største
    assert "islands.geojson" not in {p.name for p in GRAPH.parent.iterdir()}
