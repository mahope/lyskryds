// Flise-matematik til ø-laget (#4, #8). Ingen DOM eller MapLibre, så den kan testes med node.

/** Flise-zoom ud fra kortets zoom (som LEVELS i api/tiles.py): oversigt (null) under 9,
 * forenklede fliser på z9 til zoom 11 og på z10 til zoom 12, fuld detalje (z11) derover. */
export function tileZoomFor(zoom: number): number | null {
  if (zoom < 9) return null;
  if (zoom < 11) return 9;
  return zoom < 12 ? 10 : 11;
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
 * Fliserne, udsnittet dækker. En linje ligger i alle fliser, den berører (api/tiles.py), så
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
