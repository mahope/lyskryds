# Lyskryds

Et lille, sjovt kortprojekt (ikke-kommercielt).

To ting:

1. **Rute uden lyskryds.** Tast to danske adresser ind og se den hurtigste bilrute
   mellem dem, der undgår alle lyskryds (signalregulerede kryds). Findes der ingen
   rute helt uden lyskryds, vises ruten med *færrest* lyskryds, og antallet siges.
2. **Danmarks lyskryds-fri øer.** Et kort der viser de maksimale "øer" af veje, man
   kan køre imellem i bil uden nogensinde at passere et lyskryds. Farvelagt pr. ø.
   Byerne fragmenteres af lyskryds; på landet og via motorvejene hænger store
   områder sammen.

## Status

- M0: skelet, Dockerfile og en "det virker"-side.

## Kør det

Lokalt (Python 3.14 via `uv`, Node 24 + pnpm 12):

```sh
uv sync                                  # API-afhængigheder
(cd web && pnpm install && pnpm build)   # frontend -> web/dist
uv run uvicorn api.main:app --port 8000  # API + statisk frontend på :8000
```

Frontend med hot reload: `cd web && pnpm dev` (proxyer `/api` og `/data` til :8000).

Docker (ét image, multi-stage):

```sh
docker build -t lyskryds .
docker run -p 8000:8000 lyskryds          # PORT kan sættes med -e PORT=...
```

Miljøvariabler:

| Variabel     | Default            | Betydning                         |
|--------------|--------------------|-----------------------------------|
| `PORT`       | `8000`             | Port uvicorn lytter på            |
| `DATA_DIR`   | `data/fyn`         | Mappe med præberegnede data       |
| `STATIC_DIR` | `web/dist`         | Bygget frontend                   |

Endpoints: `GET /api/health`, `GET /api/stats`, `GET /data/islands.geojson`,
`GET /data/signals.geojson`.

## Data
- Vejnet og lyskryds: OpenStreetMap (Geofabrik `denmark-latest.osm.pbf`).
  Lyskryds = OSM-noder med `highway=traffic_signals` på det kørbare vejnet.
- Basemap: OpenFreeMap eller anden nøglefri MapLibre-style.

## Teknik
- `pipeline/` — Python (pyosmium + numpy/scipy/shapely): parser pbf, bygger
  routing-graf, markerer lyskryds-noder, beregner sammenhængskomponenter (øer).
- `api/` — FastAPI: ruteberegning + adressesøgning. Serverer også frontend og data.
- `web/` — MapLibre GL JS (Vite): ø-kortet + to adressefelter + ruten.

Deployes på `lyskryds.mahoje.dk` via Dokploy (håndteres af orchestratoren).
