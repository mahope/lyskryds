export type Addr = { tekst: string; lon: number; lat: number };

export function currentPosition(geo: Pick<Geolocation, "getCurrentPosition"> | undefined): Promise<[number, number]> {
  return new Promise((resolve, reject) => {
    const unavailable = "Vi kan ikke finde din position. Prøv igen, eller skriv din adresse.";
    if (!geo) {
      reject(new Error(unavailable));
      return;
    }
    geo.getCurrentPosition(
      ({ coords }) => resolve([coords.longitude, coords.latitude]),
      (err) => reject(new Error(err.code === 1
        ? "Giv tilladelse til din position i browseren, eller skriv din adresse."
        : unavailable)),
      { timeout: 10_000 },
    );
  });
}

// Både kortklik og egen position bruger samme opslag på vejnettet.
export async function roadPoint(lon: number, lat: number, request: typeof fetch = fetch): Promise<Addr | null> {
  const r = await request(`/api/punkt?p=${lon.toFixed(6)},${lat.toFixed(6)}`);
  if (r.status === 422) return null;
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}
