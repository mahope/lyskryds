"""Nøglefri adressesøgning på OSM-adressepunkter (pipeline -> addresses.tsv.gz).

DAWA lukkede 1/10-2026. De danske OSM-adresser er importeret fra DAR, så de dækker
det samme. Søgningen bruger et SQLite FTS5-indeks med præfiks-indeks:

- ordene kan stå i vilkårlig rækkefølge ("Odense Vestergade 10", "5000 Vestergade")
- et firecifret tal er et postnummer, andre tal er husnumre
- uden husnummer vises hver vej (vejnavn + postnummer) én gang
- "skt"/"sct" matcher også "Sankt", og accenter ignoreres ("alle" finder "Allé")

Indekset bygges én gang til en fil (`python -m api.geocode <tsv.gz> <sqlite>`, se
Dockerfile) eller i hukommelsen ved opstart, hvis filen mangler eller er forældet.
"""

from __future__ import annotations

import gzip
import hashlib
import math
import re
import sqlite3
import sys
import threading
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

EARTH_R = 6371008.8
SCHEMA_VERSION = "1"
_SPLIT = re.compile(r"[\s,]+")
_WORD = re.compile(r"\w+")
_SYNONYMS = {"skt": ("skt", "sankt"), "sct": ("sct", "sankt"), "sankt": ("sankt", "skt")}
_CANDIDATES = 400  # så mange træffere hentes fra FTS og rangeres i Python


def _norm(s: str) -> str:
    return s.lower().strip()


def _housekey(h: str) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", h)
    return (int(m.group(1)), m.group(2).lower()) if m else (10**6, h.lower())


def _digest(path: Path) -> str:
    return hashlib.blake2b(path.read_bytes(), digest_size=16).hexdigest()


def build(tsv: Path, conn: sqlite3.Connection) -> None:
    """Byg adresse- og vejtabeller med FTS5-indeks fra addresses.tsv.gz."""
    rows = []
    with gzip.open(tsv, "rt", encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) != 6:
                continue
            street, house, postcode, city, lon, lat = p
            rows.append((_norm(street), postcode, _housekey(house), street, house, city, float(lon), float(lat)))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))  # rowid-orden = vej, postnummer, husnummer
    tok = "tokenize = \"unicode61 remove_diacritics 2\", prefix = '1 2 3 4'"
    conn.executescript(f"""
        DROP TABLE IF EXISTS meta; DROP TABLE IF EXISTS addr; DROP TABLE IF EXISTS street;
        DROP TABLE IF EXISTS addr_fts; DROP TABLE IF EXISTS street_fts;
        CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE addr (id INTEGER PRIMARY KEY, street TEXT, house TEXT, postcode TEXT,
                           city TEXT, tekst TEXT, lon REAL, lat REAL);
        CREATE TABLE street (id INTEGER PRIMARY KEY, street TEXT, postcode TEXT, city TEXT,
                             tekst TEXT, lon REAL, lat REAL);
        CREATE VIRTUAL TABLE addr_fts USING fts5(street, house, postcode, city,
                             content='addr', content_rowid='id', {tok});
        CREATE VIRTUAL TABLE street_fts USING fts5(street, postcode, city,
                             content='street', content_rowid='id', {tok});
    """)
    addr, streets, seen = [], [], set()
    for i, (_, postcode, _, street, house, city, lon, lat) in enumerate(rows, start=1):
        tekst = f"{street} {house}, {postcode} {city}".strip().rstrip(",")
        addr.append((i, street, house, postcode, city, tekst, lon, lat))
        key = (street, postcode)
        if key not in seen:  # første (laveste) husnummer repræsenterer vejen
            seen.add(key)
            streets.append((len(streets) + 1, street, postcode, city, tekst, lon, lat))
    conn.executemany("INSERT INTO addr VALUES (?,?,?,?,?,?,?,?)", addr)
    conn.executemany("INSERT INTO street VALUES (?,?,?,?,?,?,?)", streets)
    conn.execute("INSERT INTO addr_fts(addr_fts) VALUES ('rebuild')")
    conn.execute("INSERT INTO street_fts(street_fts) VALUES ('rebuild')")
    conn.executemany("INSERT INTO meta VALUES (?,?)", [("schema", SCHEMA_VERSION), ("tsv", _digest(tsv))])
    conn.commit()


def _fts_term(token: str, column: str | None = None, prefix: bool = True) -> str:
    """FTS5-udtryk for ét søgeord (citeret, så specialtegn ikke tolkes som syntaks)."""
    words = _WORD.findall(token)
    if not words:
        return ""
    col = f"{column} : " if column else ""
    alts = _SYNONYMS.get(words[0], (words[0],)) if len(words) == 1 else (" ".join(words),)
    star = "*" if prefix else ""
    terms = [f'{col}"{a}"{star}' for a in alts]
    return terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")"


class AddressIndex:
    def __init__(self, path: Path, db_path: Path | None = None):
        db_path = db_path if db_path is not None else path.with_suffix("").with_suffix(".sqlite")
        conn = None
        if db_path.exists():
            conn = sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True, check_same_thread=False)
            try:
                meta = dict(conn.execute("SELECT k, v FROM meta").fetchall())
            except sqlite3.DatabaseError:
                meta = {}  # ikke et indeks fra build(): byg et nyt
            if meta.get("schema") != SCHEMA_VERSION or meta.get("tsv") != _digest(path):
                conn.close()
                conn = None  # forældet indeks: byg et nyt i hukommelsen
        if conn is None:
            conn = sqlite3.connect(":memory:", check_same_thread=False)
            build(path, conn)
        self._db = conn
        self._lock = threading.Lock()  # én forbindelse deles af FastAPI's tråde
        # postdistrikt pr. adresse som kode i _label_names (til districts(); laves ved første brug)
        self._label_codes: np.ndarray | None = None
        self._label_names: list[str] = []
        # læst direkte ind i et array: for hele Danmark (2,6 mio. adresser) ville en liste af
        # tupler koste flere hundrede MB undervejs
        n = conn.execute("SELECT COUNT(*) FROM addr").fetchone()[0]
        lonlat = np.fromiter(conn.execute("SELECT lon, lat FROM addr ORDER BY id"),
                             dtype=np.dtype((np.float64, 2)), count=n)
        self._n = n
        # KD-træ i meter (ækvidistant projektion) til omvendt opslag: nærmeste adresse
        self._coslat = math.cos(math.radians(float(lonlat[:, 1].mean()))) if self._n else 1.0
        self._tree = cKDTree(self._xy(lonlat[:, 0], lonlat[:, 1])) if self._n else None

    def _xy(self, lon, lat) -> np.ndarray:
        return np.column_stack([np.radians(lon) * self._coslat * EARTH_R, np.radians(lat) * EARTH_R])

    def _query(self, sql: str, args=()) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def nearest(self, lon: float, lat: float) -> dict | None:
        """Nærmeste adresse til et punkt: {tekst, lon, lat, afstand_m}."""
        if self._tree is None:
            return None
        d, i = self._tree.query(self._xy(np.array([lon]), np.array([lat]))[0])
        tekst, alon, alat = self._query("SELECT tekst, lon, lat FROM addr WHERE id = ?", (int(i) + 1,))[0]
        return {"tekst": tekst, "lon": alon, "lat": alat, "afstand_m": round(float(d), 1)}

    def districts(self, lon: np.ndarray, lat: np.ndarray) -> list[str]:
        """Postdistrikt ("5000 Odense C") for den nærmeste adresse til hvert punkt."""
        if self._tree is None:
            return [""] * len(lon)
        _, idx = self._tree.query(self._xy(np.asarray(lon), np.asarray(lat)))
        if self._label_codes is None:
            ids: dict[str, int] = {}
            with self._lock:
                rows = self._db.execute("SELECT postcode || ' ' || city FROM addr ORDER BY id")
                codes = np.fromiter((ids.setdefault(r[0], len(ids)) for r in rows), dtype=np.int32, count=self._n)
            self._label_names = list(ids)
            self._label_codes = codes
        names = self._label_names
        return [names[c] for c in self._label_codes[np.asarray(idx)].tolist()]

    def __len__(self) -> int:
        return self._n

    def search(self, q: str, limit: int = 8) -> list[dict]:
        tokens = [t for t in _SPLIT.split(_norm(q)) if _WORD.search(t)]
        if not tokens:
            return []
        words, houses, postcodes = [], [], []
        for t in tokens:
            if re.fullmatch(r"[1-9]\d{3}", t):
                postcodes.append(t)  # firecifret tal = postnummer (husnumre over 999 er sjældne)
            elif houses and t.isdigit() and len(t) < 4:
                postcodes.append(t)  # tal efter husnummeret: et postnummer, der skrives endnu
            elif t[0].isdigit():
                houses.append(t)
            else:
                words.append(t)
        parts = [_fts_term(w) for w in words]
        parts += [_fts_term(p, "postcode", prefix=len(p) < 4) for p in postcodes]
        table = "street"
        if houses:
            table = "addr"
            parts += [_fts_term(h, "house") for h in houses]
        match = " AND ".join(p for p in parts if p)
        if not match:
            return []
        cols = "t.id, t.street, t.postcode, t.city, t.tekst, t.lon, t.lat" + (", t.house" if houses else "")
        sql = (f"SELECT {cols} FROM {table}_fts f JOIN {table} t ON t.id = f.rowid "
               f"WHERE {table}_fts MATCH ? ORDER BY f.rowid LIMIT {_CANDIDATES}")
        # Kandidaterne kommer i vej-rækkefølge og skæres ved _CANDIDATES. Hent derfor først
        # dem, hvor vejnavnet matcher et søgeord, så "odense" ikke drukner i veje i Odense.
        street_terms = [t for t in (_fts_term(w, "street") for w in words) if t]
        queries = [f"({match}) AND ({' OR '.join(street_terms)})"] if street_terms else []
        rows, seen = [], set()
        try:
            for m in queries + [match]:
                for r in self._query(sql, (m,)):
                    if r[0] not in seen:
                        seen.add(r[0])
                        rows.append(r)
        except sqlite3.OperationalError:
            return []  # fx et søgeord, FTS5 ikke kan parse

        def rank(r):
            street_l = r[1].lower()
            text_words = set(_SPLIT.split(_norm(r[4])))
            exact_house = bool(houses) and r[7].lower() == houses[0]
            return (
                0 if exact_house or not houses else 1,               # præcist husnummer først
                0 if any(street_l.startswith(w) for w in words) else 1,  # vejnavnet begynder med et søgeord
                -sum(1 for t in tokens if t in text_words),          # flest hele ord
                r[0],                                                # vej, postnummer, husnummer
            )

        rows.sort(key=rank)
        return [{"tekst": r[4], "lon": r[5], "lat": r[6]} for r in rows[:limit]]


if __name__ == "__main__":
    # python -m api.geocode data/fyn/addresses.tsv.gz data/fyn/addresses.sqlite
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.unlink(missing_ok=True)
    with sqlite3.connect(dst) as c:
        build(src, c)
        c.execute("VACUUM")
    print(f"{dst}: {dst.stat().st_size / 1e6:.1f} MB")
