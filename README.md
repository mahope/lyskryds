# Lyskryds

**Kør gennem Danmark uden at holde for rødt.** Lyskryds finder den hurtigste bilrute
mellem to danske adresser, der ikke kører gennem et eneste lyskryds, og viser på et
kort, hvor meget af landet man kan køre rundt i uden et.

**Prøv det:** [lyskryds.mahoje.dk](https://lyskryds.mahoje.dk) ·
[Danmark i tal](https://lyskryds.mahoje.dk/indsigt.html) ·
[Om Lyskryds](https://lyskryds.mahoje.dk/om.html)

Et lille, ikke-kommercielt hobbyprojekt fra [Mahoje](https://mahoje.dk). Gratis, uden
reklamer og uden cookies. Koden er MIT og ligger på
[GitHub](https://github.com/mahope/lyskryds).

![Ruten Nyborg-Middelfart uden et eneste lyskryds: 3 minutter og 2,1 km længere end den hurtigste rute, som har 5 lyskryds](docs/billeder/rute-lys.webp)

## Hvad kan den?

**Rute uden lyskryds.** Skriv to adresser, eller sæt dem med et klik på kortet. Den grønne
rute undgår alle lyskryds; findes der ingen vej helt uden om, får du ruten med færrest og
antallet. Den hurtigste almindelige rute vises stiplet ved siden af, og én linje fortæller,
hvad omvejen koster ("3 min og 2,1 km længere, men 5 lyskryds færre").

**Lyskryds-fri øer.** De farvede vejnet på kortet er "øer": veje, man kan køre rundt på
uden at passere et lyskryds. På landet og via motorvejene hænger 91 % af Danmarks veje
sammen. Inde i byerne deler lyskrydsene vejnettet op i tusindvis af små øer.

<table>
  <tr>
    <td width="50%"><img src="docs/billeder/oversigt.webp" alt="Hele Danmark: den store ø i dæmpet blågrå, mindre øer i farver og et rødt tæthedslag, hvor lyskrydsene klumper sig"></td>
    <td width="50%"><img src="docs/billeder/oer-odense.webp" alt="Odense tæt på: mange små farvede øer adskilt af røde lyskryds"></td>
  </tr>
  <tr>
    <td>Hele landet: tæthedslaget viser, hvor lyskrydsene klumper sig.</td>
    <td>Odense: hvert lyskryds deler vejnettet.</td>
  </tr>
</table>

**Og mere til:**

- **Hvor langt når jeg herfra?** Tegner de veje, du kan nå uden lyskryds på 5, 10, 20
  eller 30 minutter.
- **Vejvisning** trin for trin, **Undgå motorvej** og **Hent GPX** til OsmAnd, Organic
  Maps eller Garmin.
- **Del ruten** via telefonens delingsmenu; rute og kortudsnit ligger i linket.
- **Min position** som startpunkt, og klik på et lyskryds for adresse og OpenStreetMap-link.
- **Danmark i tal:** de mest opdelte postdistrikter, flest lyskryds pr. 100 km vej og de
  største lyskryds-fri øer, med sortérbare tabeller.
- **Lys og mørk tilstand**, som følger systemet eller dit eget valg, og et bundark på mobil,
  der kan trækkes i tre højder.
- **Installérbar som app** (PWA), tastaturgenveje (`/` og `?`) og tilgængelighed efter
  WCAG 2.2 AA.

<table>
  <tr>
    <td width="58%"><img src="docs/billeder/rute-moerk.webp" alt="Samme rute i mørk tilstand"></td>
    <td width="42%" rowspan="2"><img src="docs/billeder/mobil.webp" alt="Ruten på mobil med resultatet i et bundark under kortet"></td>
  </tr>
  <tr>
    <td><img src="docs/billeder/indsigt.webp" alt="Danmark i tal: nøgletal og de 15 mest fragmenterede postdistrikter, med 8000 Aarhus C øverst"></td>
  </tr>
</table>

## Sådan virker det, kort fortalt

Vejnet, lyskryds og adresser kommer fra OpenStreetMap. En Python-pipeline bygger en
retningsbestemt vejgraf for hele Danmark og markerer lyskrydsene. Ruten findes med en
straf pr. lyskryds, der er større end enhver køretid, så søgningen først minimerer antal
lyskryds og derefter tid. Øerne er grafens sammenhængskomponenter, når lyskrydsene skæres
væk. API'et er FastAPI, kortet MapLibre GL med OpenFreeMap som baggrund. Detaljerne står
nedenfor.

| Del | Teknik |
|---|---|
| `pipeline/` | Python (pyosmium, numpy, scipy, shapely): pbf → graf, lyskryds, øer, adresseindeks |
| `api/` | FastAPI: rute (A* + scipy-Dijkstra), adressesøgning, opland, indsigt; serverer også frontenden |
| `web/` | Vite + TypeScript + MapLibre GL, uden framework |
| Drift | Docker på Dokploy, `lyskryds.mahoje.dk` |

## Funktioner i detaljer

- Rute og sammenligning (M3, #23): ruten med færrest lyskryds og den hurtigste rute side om
  side, med tid, distance og lyskryds pr. rute; hver rute kan skjules. Ruten gemmes i
  URL'en (`?fra=lon,lat&til=lon,lat&ft=…&tt=…`), så den kan deles.
- Adressefelterne er en tilgængelig combobox (piletaster, Enter, Esc, søger-, ingen-træffer-
  og fejltilstand), og Fra/Til kan byttes. Nålen i et felt sætter punktet med et klik på
  kortet; klikket snappes til nærmeste vej og navngives efter nærmeste adresse.
- Ø-info: under en valgt adresse står, hvilken ø den ligger på, hvor meget vej øen har, og
  hvor mange lyskryds, minutter og km der er til den nærmeste større ø og til den store ø.
- Opland uden lyskryds: fra ø-popup'en eller "Vis oplandet herfra" under en adresse (#21).
  Uden tidsloft virker det på øer op til 2.000 km vej (alle undtagen den store ø).
  Ensretning tæller med, så oplandet kan være mindre end øen (fra Langeland når man ca.
  77 % af øens veje).
- Vejvisning (#15): vejnavn, retning ved hvert skift og afstand. Retningen beregnes ud fra
  kursen ca. 30 m før og efter skiftet; korte mellemstykker under 50 m er ikke et trin.
- Undgå motorvej (#19): begge ruter uden motorveje og ramper (Nyborg-Middelfart: 1 t 40 min
  uden lyskryds i stedet for 50 min); gemmes som `&undgaa=motorvej`.
- GPX-eksport: spor plus waypoints for Fra, Til og lyskryds på ruten, bygget i browseren.
- Del ruten (#28) via Web Share, udklipsholder eller manuel kopi.
- Kortudsnittet ligger i URL-hashen; `/` fokuserer Fra, `?` viser tastaturgenveje, som kan
  slås fra (#29).
- Min position (#25) finder nærmeste vej, også mens du vælger Til på kortet.
- Lyskryds-popup (#27): nærmeste adresse, antal signalnoder og link til OpenStreetMap.
- Tæthedslag (#26): under ca. zoom 10 et rødt heatmap, der toner over i prikkerne ved zoom 8-10.
- Danmark i tal (`/indsigt.html`, #20, #32): nøgletal, sortérbare tabeller, filter på
  postdistrikt, top 15-diagram og kortlinks til hvert distrikt.
- Om-side (`/om.html`): hvad sitet er, data, privatliv og hvem der står bag. Adgangsloggen
  gemmer kun stien, ikke query-strengen med adresser, ruter og positioner (`UdenQuery`). `robots.txt` og
  `sitemap.xml` peger søgemaskiner på de tre sider.
- Måling: de tre sider tæller sidevisninger med vores egen Umami (`stats.mahoje.dk`), uden
  cookies og uden hændelser. Vite-tilføjelsen `web/maaling.mjs` sætter scripts ind i
  produktionsbygget, og trackeren tæller kun på `lyskryds.mahoje.dk`. `web/public/maaling.js`
  vasker alt, før det sendes: kun stien, sidens faste titel, henvisningens origin og sti og
  korte værdier i `utm_source`, `utm_medium`, `utm_campaign` og `ref`. Adresser, rute og
  kortudsnit i URL'en sendes aldrig. Én indlæsning er én sidevisning. Website-id'et ligger i
  samme fil, så trackeren ikke kan sende noget, hvis vasken mangler. CSP'en i
  `api/security.py` tillader kun `stats.mahoje.dk` til script og kald.
- Lys og mørk tilstand (#24) følger systemet eller et gemt valg, også på indsigt-siden.
- PWA (#30): installérbar, med en offline-side; kort og ruter kræver net.
- Delingskort (#31): danske beskrivelser, kortbillede og trafiklysikon.
- Tilgængelighed (#35): tastaturfokus, springlink, rutestatus til skærmlæsere og tabeller,
  der kan læses ved tekstforstørrelse.
- Ydelse: Brotli-forkomprimeret JS og CSS (#36, 17,5 % mindre JS-payload), ETag og 304 på
  data og API-svar (#37), hashede filer caches i et år, lavere RAM i API'et (#38).
- Sikkerhed (#41): CSP og sikkerhedsheadere (også ved serverfejl), 30 beregningskald pr. IP
  pr. minut, koordinatgrænser for Danmark. Klient-IP'en læses af uvicorn fra
  `X-Forwarded-For`; Docker-imaget stoler på alle proxyer (`--forwarded-allow-ips=*`), fordi
  containeren kun kan nås gennem Traefik. Uden det ville alle besøgende dele Traefiks IP og
  ét fælles budget. En forfalsket header kan omgå grænsen, men ikke andet.
- Docker (#40): kun runtime i slutimaget (1,57 → 1,24 GB, komprimeret 365 → 282 MB). Vejgraf
  og adresseindeks indlæses samtidig, og routeren varmes op lige før health melder klar.
  Median fra containerstart til health 200: 6,4 → 4,7 s; første rute i Odense 77 → 73 ms
  (otte friske starter pr. image; et første forsøg uden sen opvarmning gjorde første rute
  langsommere, 135 → 156 ms).
- Ventetilstande (#34): mens serveren varmer op efter en deploy, siger kortet det og prøver
  selv igen; en offlinebesked står i panelets header, og rutefejl skelner mellem serverfejl,
  timeout, manglende forbindelse og ingen rute, med Prøv igen ved de forbigående.
- Bundark på mobil (#33): træk panelet mellem tre højder eller tryk på håndtaget; det holder
  sig fri af kortkontrollerne og har altid mindst 64 px, så håndtaget kan nås.

<details>
<summary>Historik: milepæle</summary>

- M0: skelet, Dockerfile og en "det virker"-side.
- M1: data-pipeline for startregionen Fyn (Fyn, Langeland, Tåsinge, Ærø).
- M2: ø-kortet (MapLibre GL + OpenFreeMap Positron), nabo-øer i hver sin farve og lyskryds
  som røde prikker.
- M3: A→B-ruten med adresse-autocomplete og sammenligning med den hurtigste rute.
- Design-runde: eget kartografisk udtryk med Overpass, en fri font tegnet efter
  vejskilteskrift. Den største ø er dæmpet blågrå, de mindre øer har en farveblindvenlig
  palet uden rød og grøn (forbeholdt lyskryds og ruten).
- Hele Danmark (#11): sitet kører på hele landet (`data/dk`); `data/fyn` bruges af testene og
  til hurtig lokal udvikling. "Gå til" hopper til regioner (#12).

</details>

## Målinger og beregning

### Første kort (#36)

Lokal Playwright-måling mod Fyn, median af tre kolde mobilindlæsninger
(390 × 844, CPU 4×, 1,6 Mbit/s ned, 750 kbit/s op, 150 ms forsinkelse).
Korttiden måles ved MapLibres første fuldt tegnede grundkort (`load`).

| Måling | Før | Efter |
|---|---:|---:|
| LCP | 540 ms | 532 ms |
| Første tegnede kort | 13,98 s | 13,58 s |
| JS inkl. worker, gzip | 460,4 kB | 460,4 kB |
| JS inkl. worker, komprimeret payload | 460,4 kB (gzip) | 379,9 kB (Brotli) |

Den komprimerede JS-payload er 17,5 % mindre; LCP er i praksis uændret.
JS-størrelserne er summen af svarindholdet for hver unik lokal JS-URL (inkl.
worker) fundet under navigationerne, hentet separat med `Accept-Encoding: gzip`
eller `br, gzip`. Det er ikke browserens samlede netværkstrafik.

Gentag førmålingen i en separat arbejdskopi med commit
`a3029ab4d12a2e5f6c0e7d9b112609a5a46c6734` som udgangspunkt. Tilføj kun
målescriptet og markeringen `performance.mark("kort-klar")` som første linje
i kortets `load`-handler, præcis som ved eftermålingen. Behold den oprindelige
server og Vite-konfiguration:

```sh
git diff a3029ab4d12a2e5f6c0e7d9b112609a5a46c6734 b4461933b9fd415d384a9f1f1fdd385872637a08 -- web/src/main.ts scripts/maal-frontend.cjs | git apply
```

Eftermålingen bruger commit `b4461933b9fd415d384a9f1f1fdd385872637a08`
uden yderligere ændringer. Kør i begge arbejdskopier:

```sh
uv sync --frozen
(cd web && pnpm install --frozen-lockfile && pnpm build)
node scripts/maal-frontend.cjs
```

Playwright med Chromium skal være tilgængelig i Nodes modulsti.
Det er en lokal måling, ikke en måling af Cloudflares produktionscache.

### Rute-eksempler, Fyn

| Fra → til | Færrest lyskryds | Hurtigste rute |
|---|---|---|
| Torvet 1, Nyborg → Østergade 1, Middelfart | **0 lyskryds**, 50 min, 77,6 km | 5 lyskryds, 47 min, 75,5 km |
| Vestergade 10, Odense C → Centrumpladsen 1, Svendborg | **1 lyskryds**, 63 min, 64,8 km | 13 lyskryds, 30 min, 44,1 km |
| Kongensgade 1, Odense C → Rugårdsvej 200, Odense NV | **4 lyskryds**, 30 min, 20,7 km | 13 lyskryds, 5 min, 3,4 km |

### Sådan beregnes ruten
Dijkstra over den retningsbestemte graf (ensretning respekteres) med kantvægten
`rejsetid + 10⁷ s × [kanten ender i en signalnode]`. Fordi 10⁷ s overstiger
enhver realistisk køretid, er costen i praksis leksikografisk: først færrest
passerede signalnoder, derefter kortest tid. Start og mål snappes til det
nærmeste punkt på en vej, og ruten må forlade kanten i begge ender.
Snap bruger et KD-træ over vejgeometrien, fortættet så der højst er 25 m mellem
to indekspunkter langs en vej (455.000 punkter på Fyn). Et radiusopslag omkring
det nærmeste indekspunkt finder alle kandidatveje, så snap er eksakt, også ved
lange lige vejstykker, og tager ca. 0,2 ms.
Det rapporterede antal lyskryds er antallet af forskellige lyskryds-klynger
langs ruten. Ruten minimerer signalnoder, så et kryds tegnet med mange noder
"koster" lidt mere end et kryds med én node. Det er en bevidst forenkling.

Søgningen (#1) er en hybrid. På korte ture (luftlinje under 80 km) bruges A* i ren Python
med `heapq` og luftlinje / 130 km/t som heuristik; den stopper, når målet er fundet, og
udvider kun en lille del af grafen. Uden lyskryds bruges A* kun, når start og mål ligger på
samme ø (så findes der som regel en rute uden lyskryds). Ellers, og når A* når sit loft
(40.000 udvidede knuder, 15.000 uden lyskryds), bruges scipys Dijkstra (C), som altid
regner hele grafen igennem. Grunden: lyskrydsstraffen på 10⁷ s kan ikke ses af
heuristikken, så en rute, der skal gennem et lyskryds, får A* til at udvide hele øen
(1,5-2 s i Python mod 0,1-0,2 s i scipy). Heuristikken er admissibel: buernes tid er
mindst længde / 130 km/t, og øst-vest-afstande regnes med cos ved den nordligste bredde.
En test sammenligner A* og Dijkstra på tilfældige ruter i begge varianter.

Målt på hele Danmark (ms pr. rute, scipy alene → hybrid):

| Rute | Uden lyskryds | Hurtigste |
|---|---|---|
| Odense, 4 km | 218 → 189 (scipy) | 194 → 8 (A*) |
| Aarhus C, 2 km | 190 → 201 (scipy) | 185 → 3 (A*) |
| København, Nørrebro-Valby, 5 km | 101 → 100 (scipy) | 93 → 16 (A*) |
| Nyborg-Middelfart, 78 km | 105 → 29 (A*) | 91 → 55 (A*) |
| Esbjerg-Kolding, 72 km | 199 → 249 (A* når loftet) | 193 → 37 (A*) |
| København-Aarhus, 300 km | 117 → 111 (scipy) | 103 → 105 (scipy) |
| Skagen-Gedser, 590 km | 208 → 217 (scipy) | 200 → 194 (scipy) |

`/api/rute` beregner altid begge varianter, og summen pr. kald er aldrig blevet langsommere
(Odense 412 → 197 ms, Esbjerg-Kolding 392 → 286 ms).

### Ø-statistik, Fyn (OSM-udtræk 2026-12-08)

| | |
|---|---|
| Lyskryds (klynger af signalnoder inden for 40 m) | 346 |
| Signalnoder på kørbare veje | 2.395 |
| Kørbart vejnet | 8.554 km |
| Lyskryds-fri øer | 452 (98 over 1 km vej) |
| Største ø | 6.815 km vej (80 % af nettet) |
| Næststørste øer | 681, 247, 221, 74 km |
| Mindste ø | 3 m (et stykke mellem to lyskryds) |

## Kør det

Lokalt (Python 3.15 via `uv`, Node 24 + pnpm 12):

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

Endpoints:
- `GET /api/health`: `503` mens grafen loades og routeren varmes op ved opstart, `200`
  når den er klar (første rute er derfor lige så hurtig som de efterfølgende;
  Docker-HEALTHCHECK følger den). Svaret har `build`: et kort fingeraftryk af
  API-koden, frontendens index.html og dataene, så et deploy kan bekræftes live
- `GET /api/stats`
- `GET /api/adresser?q=Vestergade 10 Odense`: adresseforslag `[{tekst, lon, lat}]`.
  Søgningen bruger et SQLite FTS5-indeks: ordene kan stå i vilkårlig rækkefølge
  ("Odense Vestergade 10", "5000 Vestergade"), et firecifret tal er et postnummer
  (tal efter husnummeret matcher postnummeret, mens det skrives), veje hvis navn
  begynder med et søgeord kommer først,
  "skt" matcher "Sankt", og accenter ignoreres ("alle" finder "Allé"). Uden husnummer
  vises hver vej én gang. Indekset bygges i Docker-imaget
  (`python -m api.geocode data/dk/addresses.tsv.gz data/dk/addresses.sqlite`, ca.
  0,3 s at åbne) og ellers i hukommelsen ved opstart (ca. 3 s for Fyn). Opslag tager
  under 5 ms.
- `GET /api/punkt?p=lon,lat`: nærmeste punkt på vejnettet til et klik: `{lon, lat, vej_m,
  tekst, adresse}`, hvor `tekst` er nærmeste adresse (inden for 60 m), "Nær …" (inden
  for 300 m) eller koordinaterne. `422`, hvis punktet ligger over 3 km fra en vej
- `GET /api/oe?p=lon,lat`: den lyskryds-fri ø et punkt ligger på: `{oe, km, andel, oer,
  til_stoerre_oe, til_stor_oe}`. `oe` er ø-id efter størrelse (0 = den store ø, -1 =
  stump mellem to lyskryds). `til_stoerre_oe` og `til_stor_oe` er `{oe, km, tid_s,
  distance_m, lyskryds}` for vejen til den nærmeste større ø hhv. den store ø, valgt med
  færrest lyskryds og derefter kortest tid (null på den store ø, på stumper og uden
  vejforbindelse, fx Ærø). Svarene caches som ruterne
- `GET /api/indsigt`: tal til indsigt-siden: nøgletal fra `stats.json`, `distrikter` (pr.
  postdistrikt med mindst 25 km vej: `km`, `lyskryds`, `lyskryds_pr_100km`, `oer`,
  `fragmentering`, `andel_stor_oe`, samt `lon` og `lat` for et repræsentativt punkt på
  vejgeometrien i distriktet, udeladt hvis intet sådant punkt findes) og `top_oer`
  (de ti største øer med de distrikter, de mest ligger i). En vej hører til postdistriktet
  for den nærmeste adresse til kantens midte, et lyskryds (klynge) til distriktet for sin
  første signalnode. Fragmentering er
  den andel af distriktets vej, der ikke ligger på distriktets største ø. Beregnes ved
  første kald (ca. 0,4 s) og caches
- `GET /api/opland?p=lon,lat&min=10`: oplandet uden lyskryds som GeoJSON-Feature med en
  `MultiLineString` og `{minutter, km, kanter, oe, snap_m}`. `min` er 5, 10, 20 eller 30;
  udeladt giver hele øen, men kun for øer op til 2.000 km vej (ellers `422`). Dijkstra
  kører i grafen med lyskryds-straf og en grænse under straffen, og kanterne tegnes så
  langt tiden rækker, helt hen til lyskrydset. Komprimeret og cachet som ruterne
  (30 min fra Nyborg: ca. 0,3 s første gang, 170 KB med brotli)
- `GET /api/rute?fra=lon,lat&til=lon,lat[&undgaa=motorvej]`: `{uden_lyskryds, normal}`,
  begge med `tid_s`, `distance_m`, `lyskryds`, `lyskryds_punkter` (signalnoder),
  `lyskryds_kryds` (ét punkt pr. passeret lyskryds), `oe` (ø-id ved start og mål),
  `geometri` (GeoJSON) og `vejvisning` (`[{tekst, navn, m}]`, se ovenfor). Med
  `undgaa=motorvej` søges i en graf uden motorvejsbuer (bygges ved første brug, også til
  A*); andre værdier giver `400`. Koordinaterne afrundes til 5 decimaler (ca. 1 m), og de
  seneste 256 ruter holdes i en LRU-cache, så et gentaget kald (fx en delt rute-URL)
  svarer uden ny beregning. Svaret må caches en time (`Cache-Control`).
- `GET /api/oer/oversigt`, `GET /api/oer/{z}/{x}/{y}` og `GET /api/oer/indeks`: ø-laget
  i fliser (#4, #8), som kortet henter efter zoom. Under zoom 8 en forenklet oversigt
  over hele regionen, ved zoom 8-10 web-mercator-fliser på z9, ved zoom 10-12 fliser på
  z10, alle forenklet med Douglas-Peucker (en halv til en hel pixel), og fra zoom 12
  fliser på z11 i fuld detalje. En linje klippes ved flisekanten og ligger i alle fliser, den
  berører, så kortet kun henter de fliser, udsnittet dækker, og intet tegnes to gange.
  `indeks` giver `{km, niveauer, fliser}`: km vej pr. ø-id (stumperne, id -1, er ikke én
  ø og er ikke med), niveauerne som `[laveste kortzoom, flise-zoom]` (null = oversigten),
  som kortet vælger ud fra, og fliserne med indhold. Laget bygges direkte fra
  routing-grafen (#22); hver kant er én linje med sin ø. For hele landet fylder oversigten
  ca. 0,5 MB med brotli, og et udsnit på zoom 9 over København er 6-8 fliser på z9.
  Oversigten laves, før `/api/health` melder klar, og de forenklede fliser forvarmes lige
  efter opstart (`WARM_TILES=0` slår begge dele fra). Fliserne i fuld detalje laves ved
  første kald og caches. Tomme fliser (hav, udland) svarer med en tom samling uden at
  fylde cachen.
- `GET /data/signals.geojson` (også `HEAD`): lyskrydsene, som hentes hele.
  `islands.geojson` findes ikke længere (#22): ø-laget kommer fra `/api/oer`.
- `GET /api/docs`: OpenAPI-dokumentation

Komprimering: `/api/rute`, `/api/oer/*` og `/data/*` sendes med brotli, når klienten accepterer
det (`Accept-Encoding: br`), ellers gzip. Datafilerne komprimeres én gang ved
opstart eller første kald: gzip med det samme og brotli (kvalitet 11) i baggrunden.
Svarene deler en svag ETag på tværs af kodninger, og `If-None-Match` giver `304`.
Øvrige JSON-svar over 1 KB gzippes.

Browser-cache for frontenden: filerne i `assets/` har hash i navnet og sendes med
`Cache-Control: public, max-age=31536000, immutable`. HTML-siderne sendes med `no-cache`,
så en browser altid får de nye asset-navne efter et deploy (uden header kan browseren
heuristisk cache en gammel side, der peger på assets, som ikke findes længere). Assets fik
før kun Cloudflares 4 timers browser-cache.
`/indsigt` sender videre til `/indsigt.html`.

Tests: `uv run pytest` (API og routing) og `cd web && pnpm test` (frontend-moduler med
`node --test`). CI (`.forgejo/workflows/ci.yml`) kører begge dele, pyflakes-tjek (ruff
`--select F`) og frontend-buildet ved hvert push til Forgejo, på alle grene. API- og web-jobbene kører parallelt.
- CI genbruger uv- og pnpm-pakkecaches; API-testene deler Fyns graf og adresseindeks, men nulstiller svarcaches mellem testene.

Røgtest mod en kørende server: `./scripts/smoke.sh http://127.0.0.1:8000`.

## Pipeline

```sh
curl -L -o raw/denmark-latest.osm.pbf https://download.geofabrik.de/europe/denmark-latest.osm.pbf
uv sync --all-groups
uv run --group pipeline python pipeline/build.py --pbf raw/denmark-latest.osm.pbf --region dk --out data/dk
uv run --group pipeline python pipeline/build.py --pbf raw/denmark-latest.osm.pbf --region fyn --out data/fyn
```

pbf'en streames med pyosmium; nodekoordinater ligger i et disk-indeks
(`sparse_file_array`), og vejdata i kompakte arrays. Regionen er en polygon i
`pipeline/regions.py` (i stedet for `osmium extract`, som ikke er installeret);
`--region dk` gemmer hele landet. Hele pbf'en (499 MB) læses i begge tilfælde.

Målt 8/12-26 (#9) på en server med 16 GB RAM:

| | Hele Danmark | Fyn |
|---|---|---|
| Pipeline | 2 min 35 s, maks. 1,1 GB RAM | 2 min 23 s, ca. 1 GB RAM |
| Output (`graph.npz` + adresser) | 33 MB + 29 MB | 3,5 MB + 2,8 MB |
| Knuder / kanter | 491.921 / 569.170 | 45.243 / 52.503 |
| Lyskryds / øer | 3.995 / 4.978 | 346 / 452 |
| Adresseindeks i Docker-imaget | 514 MB, 30 s, 2,2 GB RAM | – |
| API efter opstart (RSS) | ca. 0,8 GB (7 s opstart) | ca. 0,4 GB |
| Rute (begge varianter) | 3-250 ms hver (A* på korte ture) | – |
| Ø-info (`/api/oe`) | 0,6-0,7 s (caches) | – |
| Opland 30 min | 0,2 s | 0,3 s |
| Indsigt | 2,3 s (caches) | 0,4 s |
| Oversigt over øerne | 0,5 MB med brotli | – |

Routing er hurtig nok på hele landet; korte ture går med A* (se "Sådan beregnes ruten").

Output i `data/<region>/`:
- `graph.npz`: routing-graf med knuder (kryds, vejender, signalnoder) og kanter
  med længde, rejsetid, ensretning, vejtype, vejnavn (`e_name` ind i `names`; ellers
  vejnummeret, fx "E20"), ø-id og forenklet geometri. Pr. ø: km vej (`i_km`) og
  farveindeks (`i_color`, valgt så nabo-øer får forskellig farve). Ø-id efter størrelse;
  -1 er stumper mellem to signaler. Ø-laget bygges af API'et ud fra grafen, så der er
  ikke længere en `islands.geojson` (#22).
- `signals.geojson`: ét punkt pr. lyskryds (klynge).
- `addresses.tsv.gz`: adressepunkter til søgningen.
- `stats.json`: tallene ovenfor.

### Valg og definitioner
- **Kørbare veje:** `highway` ∈ motorway, trunk, primary, secondary, tertiary,
  unclassified, residential, living_street + `*_link`. `service`, private veje
  (`access`/`motor_vehicle`/`motorcar` = no/private) og `area=yes` er udeladt.
- **Ensretning:** `oneway=yes/1/true/-1`; motorvej og rundkørsler er implicit ensrettede.
- **Rejsetid:** `maxspeed` (inkl. `DK:urban/rural/motorway`) eller en default pr.
  vejtype, ganget med 0,8 (0,9 på motorvej) for kryds og trafik.
- **Lyskryds:** noder med `highway=traffic_signals`. Fodgængerlys
  (`crossing=traffic_signals` / `crossing:signals=yes`) tæller også, men kun når
  de ligger på en kørbar vej, for et rødt lys stopper bilen uanset formålet.
  Lys på rene fortove og stier påvirker intet, fordi de ikke er i vejnettet.
- **Lyskryds vs. signalnoder:** OSM tegner ofte ét kryds som flere signalnoder
  (én pr. tilkørsel). Noder inden for 40 m samles til ét lyskryds til tælling og visning.
- **Øer:** signalnoderne fjernes, og resten af grafen deles i sammenhængende
  komponenter (uden hensyn til ensretning, dvs. svag sammenhæng).

## Data
- Vejnet og lyskryds: OpenStreetMap (Geofabrik `denmark-latest.osm.pbf`),
  © OpenStreetMap-bidragydere, ODbL.
- Adresser: OSM-adressepunkter fra samme udtræk. DAWA (`dawa.aws.dk`) lukkede
  1/10-2026, og Dataforsyningens afløser kræver token. De danske OSM-adresser er
  importeret fra DAR og dækker det samme.
- Basemap: OpenFreeMap eller anden nøglefri MapLibre-style.

## API-hukommelse

Målt før (a3029ab) og efter på Linux med `data/dk`, samme forudbyggede SQLite-adresseindeks som i Docker,
uden baggrundsforvarmning af ø-fliser (`WARM_TILES=0`). RSS er målt i friske
processer; rutetider er medianen af 10 ukachede beregninger af begge
rutevarianter pr. strækning (50 rutepar i alt).

| Måling | Før | Efter |
| --- | ---: | ---: |
| RSS efter grafens opbygning (MiB) | 603,5 | 515,3 |
| RSS efter adresseindeks (MiB) | 703,0 | 632,9 |
| RSS efter fliseindeks (MiB) | 705,1 | 634,9 |
| RSS efter opstart (MiB) | 720,3 | 650,2 |
| RSS efter 50 rutepar (MiB) | 720,4 | 650,2 |
| Odense (ms) | 153,97 | 132,16 |
| Nyborg-Svendborg (ms) | 43,32 | 42,78 |
| Nyborg-Middelfart (ms) | 51,80 | 48,72 |
| Odense-Nyborg (ms) | 201,88 | 174,11 |
| Esbjerg-Kolding (ms) | 47,83 | 45,22 |

Ca. 10 % mindre RSS efter opstart. Vægte og koordinater beholder deres
64-bit præcision. Målingen omfatter ikke forvarmede fliser og indsigt;
rutetider varierer med maskinens belastning.

Gentag fra repoets rod uden at ændre de committede data:

```sh
uv run python -m api.geocode data/dk/addresses.tsv.gz /tmp/lyskryds-maal.sqlite
uv run python scripts/maal_ram.py /tmp/lyskryds-maal.sqlite
```

## Licens

Koden er udgivet under **MIT** (se [`LICENSE`](LICENSE)). Kartografiske data er
OpenStreetMap, © OpenStreetMap-bidragydere, under ODbL. Den licens gælder data,
ikke koden. Basemap-tiles leveres af OpenFreeMap. Bidrag og forks er velkomne.
