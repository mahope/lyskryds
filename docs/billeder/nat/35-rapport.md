# Tilgængelighedsrevision (#35)

Axe-core 4.10.3 og Playwright Core 1.58.2, Chromium/Chrome 151, lokal FastAPI
med standarddata for Fyn. Begge målinger er ved 1280 × 900 med reduceret
bevægelse. Indsigt har tabellen med alle postdistrikter foldet ud.

| Tilstand | Før: regler / elementer | Efter: regler / elementer |
| --- | ---: | ---: |
| Forside uden rute, med Danmark i tal åbent | 0 / 0 | 0 / 0 |
| Rute Odense–Nyborg | 0 / 0 | 0 / 0 |
| Rute, hvor den hurtigste er skjult | 1 / 6 | 0 / 0 |
| Indsigt | 1 / 3 | 0 / 0 |
| I alt | 2 / 9 | 0 / 0 |

- WCAG 1.4.3: Statistikken på skjulte ruter blev dæmpet til blot 1,93–2,87:1.
  Kun den dekorative linje dæmpes nu, ikke teksten.
- Landmarks: Tre tabelområder og deres omgivende sektioner havde ens navne.
  Sektionernes overskrifter og tabellernes navngivne rulleområder er bevaret.
- WCAG 2.4.1, 2.4.7 og 2.4.11: Springlink, hovedlandmark, fokusindikator og
  rulleafstand til det fastgjorte panelhoved.
- WCAG 1.4.4: Tekststørrelser i rem og fleksible ruteelementer.
- WCAG 4.1.3: En kort, separat status for ruteberegningen.
- Respektér reduceret bevægelse ved kortets bevægelser og spinneren.

De rå axe-fund er i `35-axe-foer.json` og `35-axe-efter.json`.
Skærmbillederne har navnene `35-foer-*.png` og `35-efter-*.png`.

## Gentag målingen

Byg webdelen og kør fra repoets rod med Playwright Core og axe-core tilgængelige
lokalt. De er ikke nye afhængigheder i projektets lockfil.

```sh
PLAYWRIGHT_CORE=/sti/til/playwright-core \
AXE_CORE=/sti/til/axe.min.js \
CHROMIUM_EXECUTABLE=/sti/til/chromium \
node scripts/audit-tilgaengelighed.cjs efter
```

Scriptet starter og stopper selv den lokale server. Det kontrollerer også
springlink via Tab og Enter, den annoncerede rutestatus, vis/skjul,
spinnerens animation og vandret overløb ved 200 % tekststørrelse (1280 px
og 320 px) samt ved 320 px i normal tekststørrelse. Indsigt kontrolleres
ligeledes ved 320 px og 200 % tekst.

Axe er en automatiseret delrevision, ikke en certificering. Faktisk oplæsning
med NVDA/VoiceOver, manuelle kortinteraktioner, andre browsere og produktionsdata
er ikke verificeret.
