type MapView = { zoom: number; lat: number; lon: number; bearing?: number; pitch?: number };

export function parseMapHash(hash: string): MapView | null {
  const parts = hash.slice(1).split("/");
  if (!hash.startsWith("#") || parts.length < 3 || parts.length > 5 ||
      parts.some((p) => !p.trim() || !Number.isFinite(Number(p)))) return null;
  const [zoom, lat, lon, bearing, pitch] = parts.map(Number);
  if (zoom < -2 || zoom > 22 || Math.abs(lat) > 90 ||
      Math.abs(bearing ?? 0) > 180 || (pitch ?? 0) < 0 || (pitch ?? 0) > 60) return null;
  return { zoom, lat, lon, ...(bearing === undefined ? {} : { bearing }), ...(pitch === undefined ? {} : { pitch }) };
}

export function formatMapHash(view: MapView): string {
  const { zoom, lat, lon, bearing, pitch } = view;
  return "#" + [zoom, lat, lon, ...(bearing !== undefined || pitch !== undefined ? [bearing ?? 0] : []),
    ...(pitch === undefined ? [] : [pitch])].join("/");
}
