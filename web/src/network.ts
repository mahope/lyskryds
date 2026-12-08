// Health skal være klar, før vi henter data. Ventetiden vokser, men højst til 16 s.
export async function waitForHealth(
  onWaiting: (state: "warming" | "error" | "connection") => void,
  request: typeof fetch = fetch,
  sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms)),
): Promise<void> {
  let delay = 1000;
  for (;;) {
    let state: "warming" | "error" | "connection" = "connection";
    try {
      const response = await request("/api/health", { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (response.status === 200) return;
      state = response.status === 503 ? "warming" : "error";
    } catch {
      // Serveren kan også være helt utilgængelig under genstart.
    }
    onWaiting(state);
    await sleep(delay);
    delay = Math.min(delay * 2, 16000);
  }
}

type ErrorKind = "server" | "timeout" | "no-route" | "connection" | "input";

export class RouteError extends Error {
  readonly kind: ErrorKind;
  constructor(kind: ErrorKind, message: string) {
    super(message);
    this.kind = kind;
  }
}

export async function routeRequest<T>(url: string, request: typeof fetch = fetch, timeout = 15000): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const r = await request(url, { signal: ctrl.signal });
    if (r.status >= 500) throw new RouteError("server", "Serveren kunne ikke beregne ruten lige nu. Prøv igen om lidt.");
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      if (r.status === 422 && err.detail === "Ingen rute fundet mellem de to punkter")
        throw new RouteError("no-route", "Der er ingen sammenhængende bilvej mellem de to punkter. Det kan skyldes en manglende færgeforbindelse eller fravalg af motorveje. Prøv andre punkter eller ruteindstillinger.");
      throw new RouteError("input", typeof err.detail === "string" ? err.detail : "Tjek de valgte adresser, og prøv igen.");
    }
    return await r.json() as T;
  } catch (e) {
    if (ctrl.signal.aborted) throw new RouteError("timeout", "Ruten tog for lang tid at beregne. Prøv igen.");
    if (e instanceof RouteError) throw e;
    throw new RouteError("connection", "Der er ingen forbindelse til serveren. Prøv igen om lidt.");
  } finally {
    clearTimeout(timer);
  }
}
