// Flise-matematik til ø-laget (#4, #8). Ingen DOM eller MapLibre, så den kan testes med node.

/** Niveauerne som [laveste kortzoom, flise-zoom]; flise-zoom null = oversigten. Serveren
 * sender dem i /api/oer/indeks ("niveauer", LEVELS i api/tiles.py); dette er standarden. */
export type Levels = [number, number | null][];
export const DEFAULT_LEVELS: Levels = [[0, null], [8, 9], [10, 10], [12, 11]];

/** Flise-zoom ud fra kortets zoom: det sidste niveau, hvis laveste zoom er nået. */
export function tileZoomFor(zoom: number, levels: Levels = DEFAULT_LEVELS): number | null {
  let z: number | null = null;
  for (const [min, tz] of levels) if (zoom >= min) z = tz;
  return z;
}

export function lonToX(lon: number, z: number): number {
  const n = 2 ** z;
  return Math.min(n - 1, Math.max(0, Math.floor(((lon + 180) / 360) * n)));
}

export function latToY(lat: number, z: number): number {
  const n = 2 ** z;
  const r = (lat * Math.PI) / 180;
  const y = Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * n);
  return Math.min(n - 1, Math.max(0, y));
}

/**
 * Fliserne, udsnittet dækker. En linje ligger (klippet) i alle fliser, den berører (api/tiles.py), så
 * de giver alle linjer, der kan ses. Kun fliser i `existing` (dem med indhold) kommer med.
 */
export function tilesFor(
  bbox: { west: number; south: number; east: number; north: number },
  z: number,
  existing: Set<string>,
): string[] {
  const x0 = lonToX(bbox.west, z), x1 = lonToX(bbox.east, z);
  const y0 = latToY(bbox.north, z), y1 = latToY(bbox.south, z);
  const out: string[] = [];
  for (let x = x0; x <= x1; x++)
    for (let y = y0; y <= y1; y++) {
      const key = `${z}/${x}/${y}`;
      if (existing.has(key)) out.push(key);
    }
  return out;
}
