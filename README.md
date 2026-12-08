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

## Data
- Vejnet og lyskryds: OpenStreetMap (Geofabrik `denmark-latest.osm.pbf`).
  Lyskryds = OSM-noder med `highway=traffic_signals` på det kørbare vejnet.
- Adressesøgning/geokodning: DAWA (Danmarks Adressers Web API, `dawa.aws.dk`) —
  gratis, ingen nøgle.
- Basemap: OpenFreeMap eller anden nøglefri MapLibre-style.

## Teknik (arkitektur-forslag)
- `pipeline/` — Python (pyosmium/osmium + networkx/scipy): parser pbf, bygger
  routing-graf, markerer lyskryds-noder, beregner sammenhængskomponenter (øer),
  eksporterer GeoJSON/MBTiles + en serialiseret graf.
- `api/` — FastAPI: ruteberegning (Dijkstra med leksikografisk cost: først antal
  lyskryds, så rejsetid) + DAWA-proxy. Serverer også det statiske frontend.
- `web/` — MapLibre GL JS (Vite): ø-kortet + to adressefelter + ruten.

Deployes på `lyskryds.mahoje.dk` via Dokploy (håndteres af orchestratoren).
