# CoBot Futures | Releaseplanning

Voorstel van 16 december 2026. De data zijn streefdata voor proefversies. Bij onvoldoende testdata schuift de beoordeling door. Er is geen automatische installatie of livehandel gepland.

| Versie | Streefdatum | Inhoud | Controle voor vrijgave |
|---|---|---|---|
| 1.8.0 | 16 december 2026 | Wyckoff A–E, ranges en observaties | Back-up, HA-build, XBTUSD op drie intervallen, herstart en behoud van journal controleren |
| 1.9.0 | 6 januari 2027 | Volume per candle en inspanning versus prijsresultaat | Kraken-eenheid controleren, ontbrekend volume apart tonen, drempels uitsluitend uit eerdere candles berekenen |
| 2.0.0 | 27 januari 2027 | TCT 1, 2 en 1–2 koppelen aan Bojan en Wyckoff | Spiegeltests long/short, drie zonebezoeken onderscheiden van drie taps, fase C en D apart meten |
| 2.1.0 | 17 februari 2027 | Wyckoff als vierde SL/TP-model | Op gelijke signalen, risico en kosten vergelijken met Candle, ATR en TCT. Uitsluitingen apart tellen |

## Werkwijze

1. Bewaar vóór iedere update een back-up inclusief appgegevens. Leg versienummer, aantallen en open papertrades vast.
2. Vergelijk in de eerste week na installatie dagelijks enkele 4H-, 1H- en 15m-situaties op XBTUSD. Noteer het slottijdstip, het moment van waarneming, range, fase en afwijkingen van handmatige beoordeling. Neem ook mislukte uitbraken mee.
3. Beoordeel vóór 1.9.0 minimaal twintig verschillende structuren, liefst verdeeld over beide richtingen. Dit is een voorstel voor functionele controle. Herhaalde snapshots van dezelfde range tellen één keer.
4. Houd bestaande metingen intact. Gebruik bij latere koppelingen uitsluitend observaties die al waren opgeslagen toen het signaal ontstond. Rapporteer aantallen, netto R, drawdown en gemiste setups. Trek bij weinig onafhankelijke voorbeelden geen conclusie over rendement.
5. Bij regressie in scans of journaal de vorige versie en zo nodig de bijbehorende back-up terugzetten. Houd rekening met metingen sinds die back-up.
