"""/api/health viser et build-fingeraftryk, der skifter med koden, frontenden og dataene."""

from api import main


def test_health_har_build(monkeypatch):
    monkeypatch.setattr(main, "READY", True)
    svar = main.health()
    assert len(svar["build"]) == 12
    int(svar["build"], 16)


def test_fingeraftryk_skifter_med_indholdet(tmp_path, monkeypatch):
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "a.py").write_text("x = 1")
    dist = tmp_path / "dist"; dist.mkdir()
    (dist / "index.html").write_text('<script src="/assets/index-AAA.js">')
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "STATIC_DIR", dist)
    monkeypatch.setattr(main, "DATA_DIR", tmp_path / "data")
    f1 = main.build_fingerprint()
    assert main.build_fingerprint() == f1
    (dist / "index.html").write_text('<script src="/assets/index-BBB.js">')
    f2 = main.build_fingerprint()
    (tmp_path / "api" / "a.py").write_text("x = 2")
    f3 = main.build_fingerprint()
    assert len({f1, f2, f3}) == 3
