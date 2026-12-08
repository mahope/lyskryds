"""Vejvisning til ruten (#15): vejnavne i rækkefølge med afstand og retning i hvert sving.

Ruten består af stykker (kantdele) med et vejnavn-id; stykker med samme navn lægges sammen
til ét trin, og retningen ved hvert skift beregnes ud fra kursen lige før og lige efter."""

from __future__ import annotations

import math

import numpy as np

UNNAMED = "vej uden navn"
LOOKAHEAD_M = 30.0  # kursen måles over de første/sidste ca. 30 m af et trin
SHORT_M = 50.0  # kortere mellemstykker mellem to stykker af samme vej er ikke et trin
FIRST_MIN_M = 15.0  # et kortere første trin (snappet til en sidevej) lægges ind i det næste


def _bearing(p: np.ndarray, q: np.ndarray, coslat: float) -> float:
    """Kurs i grader (0 = nord, 90 = øst) fra p til q (lon, lat)."""
    dx = (q[0] - p[0]) * coslat
    dy = q[1] - p[1]
    return math.degrees(math.atan2(dx, dy)) % 360


def _end_point(coords: np.ndarray, coslat: float, from_start: bool) -> tuple[np.ndarray, np.ndarray] | None:
    """To punkter ca. LOOKAHEAD_M fra hinanden i starten (eller slutningen) af en linje."""
    c = coords if from_start else coords[::-1]
    if len(c) < 2:
        return None
    p = c[0]
    m_per_deg = 111_320.0
    for q in c[1:]:
        d = math.hypot((q[0] - p[0]) * coslat, q[1] - p[1]) * m_per_deg
        if d >= LOOKAHEAD_M:
            return (p, q) if from_start else (q, p)
    q = c[-1]
    if (q == p).all():
        return None
    return (p, q) if from_start else (q, p)


def _label(names, nid: int) -> str:
    """Vejens navn; et rent vejnummer (OSM ref, fx "160") skrives "rute 160"."""
    if nid < 0 or names is None:
        return UNNAMED
    n = str(names[nid])
    return f"rute {n}" if n.isdigit() else n


def turn_text(delta: float) -> str:
    """Retning ud fra kursændringen i grader (positiv = mod højre)."""
    a = abs(delta)
    side = "højre" if delta > 0 else "venstre"
    if a < 30:
        return "Fortsæt ad"
    if a < 60:
        return f"Hold til {side} ad"
    if a < 140:
        return f"Drej til {side} ad"
    return f"Drej skarpt til {side} ad"


def directions(pieces: list[tuple[int, float, np.ndarray]], names, coslat: float) -> list[dict]:
    """pieces: (navn-id, længde i m, koordinater) i kørselsrækkefølge -> [{tekst, navn, m}]."""
    steps: list[list] = []  # [navn-id, meter, [koordinat-arrays]]
    for nid, length, coords in pieces:
        if length <= 0 or len(coords) == 0:
            continue
        if steps and steps[-1][0] == nid:
            steps[-1][1] += length
            steps[-1][2].append(coords)
        else:
            steps.append([nid, length, [coords]])
    # et kort mellemstykke mellem to stykker af samme vej (fx et kryds med et vejnummer) er
    # ikke et trin: det lægges sammen med vejen på begge sider
    i = 1
    while i < len(steps) - 1:
        if steps[i][1] < SHORT_M and steps[i - 1][0] == steps[i + 1][0]:
            prev, mid, nxt = steps[i - 1], steps[i], steps[i + 1]
            prev[1] += mid[1] + nxt[1]
            prev[2].extend(mid[2] + nxt[2])
            del steps[i:i + 2]
        else:
            i += 1
    if len(steps) > 1 and steps[0][1] < FIRST_MIN_M:
        first = steps.pop(0)
        steps[0][1] += first[1]
        steps[0][2] = first[2] + steps[0][2]
    out = []
    prev_end = None
    for i, (nid, length, parts) in enumerate(steps):
        coords = np.concatenate(parts)
        navn = _label(names, nid)
        if i == 0:
            tekst = "Kør ad"
        else:
            start = _end_point(coords, coslat, True)
            if prev_end is None or start is None:
                tekst = "Fortsæt ad"
            else:
                d = _bearing(*start, coslat) - _bearing(*prev_end, coslat)
                tekst = turn_text((d + 180) % 360 - 180)
        prev_end = _end_point(coords, coslat, False)
        out.append({"tekst": f"{tekst} {navn}", "navn": None if nid < 0 or names is None else navn,
                    "m": round(float(length))})
    return out
