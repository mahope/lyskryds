"""Startregioner som simple polygoner (lon, lat).

Fyn: Fyn med Langeland, Tåsinge, Ærø og småøerne. Linjen mod vest går midt i
Lillebælt, så Fredericia/Snoghøj og Als holdes ude; mod øst skæres ved Sprogø.
"""

REGIONS: dict[str, list[tuple[float, float]]] = {
    "fyn": [
        (9.82, 55.60), (9.745, 55.53), (9.70, 55.48), (9.70, 55.40),
        (10.10, 54.95), (10.10, 54.70), (11.00, 54.70), (11.00, 55.65),
        (10.60, 55.68),
    ],
}


def point_in_polygon(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside
