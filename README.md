# Skiruter – Troms

Interaktivt kart over toppturer i snøskredregionene Tromsø, Lyngen, Indre Troms og Nord-Troms.
Åpne `index.html` i nettleseren (krever nett for bakgrunnskart). Siden publiseres med GitHub Pages.

- Turer: én linje fra startpunkt til topp, samme linje opp og ned. Alternative nedkjøringer er egne objekter.
- Redigering: blyant-knappen. Endringer lagres i nettleseren; bruk eksport (GeoJSON/GPX) for å ta vare på dem.
- `rutedata.json`: rutene med type, navn, topp, høydemeter, lengde og koordinater (WGS84).

## Kilder
- Ruter og turbeskrivelser: Fri Flyt (kart.friflyt.no), bearbeidet.
- Snøskredregion: NVE/Varsom API.
- Bakgrunnskart: Kartverket (cache.kartverket.no), Esri World Imagery, Kartverket NHM DTM 1 m (terrengskygge, WMS).
- Bratthet: NVE (kart.nve.no, Bratthet_snoskred).
- Høyder: Kartverket NHM DTM. Stedsnavn: Kartverket stedsnavn-API.
- Nullgradsgrense og prognose: DWD ICON (icon_seamless) via Open-Meteo (api.open-meteo.com), CC BY 4.0.
- Terreng for nullgradslaget: Terrarium-høydefliser, AWS Open Data (Mapzen).
- Værstasjoner: MET Norway, Frost API (frost.met.no), CC BY 4.0.
- Skredvarsel: NVE/Varsom API (api01.nve.no).

## Værdata
`skript/hent_vaer.py` kjøres hver time av `.github/workflows/vaer.yml` og skriver `data/vaer.json`,
som publiseres sammen med siden. Føremeldingen i «Oversikt» er regelbasert tekst laget av prognose,
målinger og skredvarsel. Workflowen krever hemmeligheten `FROST_CLIENT_ID` og at Pages-kilden er «GitHub Actions».
