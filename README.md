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
