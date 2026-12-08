"""Adresseindeks med SQLite FTS5 (#6): ordrækkefølge, postnumre, synonymer og fart."""

import gzip
import sqlite3
import time
from pathlib import Path

import pytest

from api.geocode import AddressIndex, build

TSV = Path("data/fyn/addresses.tsv.gz")


@pytest.fixture(scope="module")
def idx():
    return AddressIndex(TSV, db_path=Path("/nonexistent.sqlite"))


def tekster(idx, q, n=3):
    return [r["tekst"] for r in idx.search(q)[:n]]


def test_vej_og_husnummer(idx):
    assert tekster(idx, "Vestergade 10 Odense")[0] == "Vestergade 10, 5000 Odense C"
    assert tekster(idx, "torvet 1 nyborg")[0] == "Torvet 1, 5800 Nyborg"


def test_ordraekkefoelge_er_ligegyldig(idx):
    assert tekster(idx, "odense vestergade")[0] == "Vestergade 1, 5000 Odense C"
    assert tekster(idx, "5000 vestergade")[0] == "Vestergade 1, 5000 Odense C"
    assert tekster(idx, "Middelfart Østergade 1")[0] == "Østergade 1, 5500 Middelfart"


def test_uden_husnummer_vises_hver_vej_en_gang(idx):
    res = tekster(idx, "vestergade", n=8)
    keys = [(t.split(" ")[0], t.split(", ")[1]) for t in res]
    assert len(keys) == len(set(keys)) == 8


def test_synonymer_og_accenter(idx):
    assert tekster(idx, "skt knuds gade")[0].startswith("Sankt Knuds Gade")
    assert tekster(idx, "h c andersens gade")[0].startswith("H.C. Andersens Gade")
    assert any("Allé" in t for t in tekster(idx, "rasmussens alle", n=8))
    assert tekster(idx, "ågade")[0].startswith("Ågade")


def test_syntaks_i_soegningen_giver_ikke_fejl(idx):
    for q in ['"', "*", "a AND", "NEAR(", "x:y", "-", "^"]:
        assert isinstance(idx.search(q), list)


def test_hurtig(idx):
    t = time.perf_counter()
    for q in ["ve", "vestergade 1", "odense", "5000", "skt", "10"]:
        idx.search(q)
    assert (time.perf_counter() - t) / 6 < 0.05


def test_faerdigbygget_fil_bruges_og_foraeldet_genbygges(tmp_path):
    tsv = tmp_path / "a.tsv.gz"
    with gzip.open(tsv, "wt", encoding="utf-8") as f:
        f.write("Testvej\t1\t5000\tOdense C\t10.0\t55.0\n")
    db = tmp_path / "a.sqlite"
    with sqlite3.connect(db) as c:
        build(tsv, c)
    assert tekster(AddressIndex(tsv, db), "testvej 1") == ["Testvej 1, 5000 Odense C"]
    with gzip.open(tsv, "wt", encoding="utf-8") as f:  # data ændret: filen er forældet
        f.write("Nyvej\t2\t5000\tOdense C\t10.0\t55.0\n")
    idx2 = AddressIndex(tsv, db)
    assert tekster(idx2, "nyvej") == ["Nyvej 2, 5000 Odense C"]
    assert tekster(idx2, "testvej") == []


def test_delvist_postnummer_efter_husnummer(idx):
    for q in ["Vestergade 10, 5", "Vestergade 10, 50", "Vestergade 10, 500", "Vestergade 10, 5000"]:
        assert "Vestergade 10, 5000 Odense C" in tekster(idx, q, n=8), q


def test_veje_der_begynder_med_ordet_kommer_foerst(idx):
    assert tekster(idx, "odense")[0].startswith("Odense")
    assert tekster(idx, "svendborg")[0].startswith("Svendborg")


def test_fil_uden_meta_genbygges(tmp_path):
    tsv = tmp_path / "a.tsv.gz"
    with gzip.open(tsv, "wt", encoding="utf-8") as f:
        f.write("Testvej\t1\t5000\tOdense C\t10.0\t55.0\n")
    db = tmp_path / "a.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE x (y)")
    assert tekster(AddressIndex(tsv, db), "testvej 1") == ["Testvej 1, 5000 Odense C"]
