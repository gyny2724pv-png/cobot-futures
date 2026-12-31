# 2.0.0 · Marktcontext

Maak voor de update een back-up inclusief appgegevens. Open **Marktcontext → Rapport laden** na een volledige scan. Nieuwe metingen beginnen bij installatie. Kwaliteit 1.9, het paperjournaal, goedkeuringen en de kostenbewaking blijven apart en ongewijzigd.

De laatste gesloten 15m-candle wordt afgezet tegen de vorige volledige UTC-week en twee voortschrijdende ranges (24 × 4H en 24 × 1H). De grenzen staan vast vóór de eerste van de drie patrooncandles. De richting vergelijkt twee blokken van zes volledige UTC-dagen en twee blokken van twaalf 4H-candles op hogere of lagere toppen en bodems. Ontbrekende data krijgen geen richting. De 4H-Wyckoff-fase is een afzonderlijke observatie.

Het rapport bewaart bij elk nieuw open Bojan B-signaal de oorspronkelijke context. Een actieve zone is een goedgekeurde zone die bij de scan beschikbaar was. Een reversal vereist een doorbraak met herstel op slot en een wick in of voorbij de buitenste 20% van de 4H-range. Trendvervolg vereist dezelfde dag- en 4H-richting en een terugtest in de passende helft. Beide vereisen een zone en een slot binnen de 4H-range. De voorwaarden zijn experimenteel. De resultaten gebruiken uitsluitend de bestaande B ATR 0,50-simulatie met 0,15% retourkosten plus slippage en ingestelde funding. Geen echte orders of automatische aanpassingen.

# 1.9.0 · Kwaliteit en kosten

Maak voor de update een Home Assistant-back-up inclusief appgegevens. Via **Kwaliteit 1.9 → Rapport laden** zie je nieuwe intradaymetingen en een herberekening van de historische papertrades. Geen liveorders. Bestaande goedkeuringen en de oorspronkelijke A/B-proef behouden hun rekenregels.

Nieuwe handmatige papertrades gebruiken 0,15% over de openingswaarde voor openen en sluiten samen. Tariefinstellingen boven 7,5 basispunten per kant blokkeren nieuwe goedkeuringen. CoBot toetst zowel bij het voorstel als bij de echte simulatieopening of de reservering inclusief tweemaal slippage maximaal 15% van de afstand tot de stop bedraagt. De positie wordt verkleind zodat deze kosten plus het koersverlies bij de geplande stop binnen 1% van het brutosaldo passen. Gaps en funding kunnen tot extra verlies leiden. Risico in de journaalregel is het resterende koersrisico. De historische scenario’s gebruiken de oorspronkelijke omvang en wijzigen het saldo niet.

De parallelle proef gebruikt 15m-signalen. A meet de eerste scan tijdens C3, B de volgende opening na observatie van het bevestigde patroon, C een limiet halverwege de high en low van C3 gedurende vier candles vanaf die opening. C kent geen TP toe op de vulcandle. De basisvariant B gebruikt de bestaande patroonstop zonder kostenfilter. Andere varianten toetsen de kosten. Vergelijk ATR14-marges van 0,25 tot 1,00, TCT, 1H-zone, halve exit op 1R en 2R, 30/40/30% op 1/2/3R en break-even op instapprijs vanaf de volgende candle bij 1R, 1,5R of een slot voorbij de voorafgaande range. Standaard 0,50 ATR, 2R en maximaal 12 candles. Stop gaat bij twijfel voor. A/B/C hebben soms verschillende signalen. Gelijk toont alleen gezamenlijke uitkomsten.

Score op het waarnemingsmoment (experimenteel): Bojan 15, hogere toppen en bodems of omgekeerd over twee blokken van drie 4H-candles 15, juiste rangehelft 10, actieve zone 20, sweep en reclaim 15, C3 door C2 10, recent Wyckoff-event 10, SMT-benadering versus BTC (voor BTC versus ETH) 5. Ontbrekende bevestigingen leveren geen punten op. De variant vanaf 80 vereist een actieve zone. Alleen de simulatie registreert deze selecties, de handmatige flow blijft apart. MAE en MFE gebruiken volledige candle-extremen. Na een stop worden de volgende 20 candles gevolgd zonder het resultaat te veranderen.

# 1.8.5 · TCT meten

Maak vooraf een back-up inclusief appgegevens. Kies na installatie **TCT meten → Rapport laden**. De nieuwe tabel start leeg. De scanner meet ook bij gesloten dashboard. Geen orders, wijziging van het papersaldo of herberekening van oude resultaten.

De experimentele detector zoekt in maximaal 96 gesloten candles naar een range met middentoets, een eerste afwijking met terugkeer en een derde test. M1 vereist een nieuwe afwijking. M2 vereist een interne sweep of aanraking van een nog ongeteste zone. Bevestiging vereist een lokale structuurbreuk op slot. Dit is een beperkte mechanische interpretatie met candleparen, lokale draaipunten en enkelvoudige zones. Geen volledige discretionaire of geneste structuuranalyse.

Vergelijk M1, M2, Bojan B en Wyckoff D (SOS/SOW) per 15m- of 1h-profiel. De aanvullende proef gebruikt de eerste nieuwe candleopening na observatie, 1 ATR stop, 2R doel en 12 candles. SL gaat bij twijfel voor. Gaps door de stop tellen tegen de opening. Elke kostenvariant geldt eenmaal over de openingswaarde. CSV bevat bruto R en openingswaarde in R. Netto R volgt uit bruto R min openingswaarde in R maal het gekozen tarief. De rangschikking vergelijkt gemiddelden op eigen signalen, geen identieke trades of bewijs van toekomstig rendement.

# 1.8.4 · Rapporten op verzoek

Onderzoek, SL/TP en Bojan A/B laden via Rapport laden. De scanner blijft onafhankelijk meten. Eén rapport tegelijk, met een tijdslimiet voor de databaseberekening. Het logboek vermeldt het openen van de database, de start van het dashboard en de tijd tot verzending van de pagina. De onderzoeksreeks blijft op 1.8.1.

# 1.8.3 · Gelijktijdig scannen en dashboardgebruik

CoBot schakelt het journaal en het Wyckoff-logboek op lokale opslag over naar SQLite WAL. Dashboard, livegegevens en CSV lezen alleen. De scanner, de stopcontrole en handmatige acties schrijven om de beurt naar het journaal. De stopcontrole draait elke twee seconden onafhankelijk van geopende tabbladen. Bij aanhoudende databasebezetting krijgt het dashboard HTTP 503. De liveweergave probeert opnieuw. Handmatige acties worden niet automatisch herhaald.

Maak voor de update een Home Assistant-back-up inclusief appgegevens. Verwijder geen databasebestanden of bijbehorende -wal en -shm-bestanden. Controleer na de herstart het saldo, de onderzoekshistorie en enkele volledige scans. De bestaande onderzoeksreeks blijft versiecode 1.8.1 gebruiken. Eerder ontbrekende metingen worden niet gereconstrueerd.

# 1.8.2 · Herstel van de liveweergave

Koersen en voorstellen blijven automatisch vernieuwen. Bij een onderbreking blijft de laatste selectie zichtbaar tot de kwartiergrens. Goedkeuren wordt geblokkeerd bij een fout of na tien seconden zonder actuele gegevens. CoBot probeert opnieuw verbinding te maken. De status vermeldt een time-out, HTTP-fout of verwerkingsfout afzonderlijk.

Gebruik Vernieuwen voor rapporten, saldo, zones en journaal. De pagina herlaadt niet langer automatisch elke 30 seconden. De onderzoeksreeks van 1.8.1 loopt door met dezelfde meetregels en versiecode in de CSV.

# 1.8.1 · Onderzoek en nettokosten

Nieuwe simulaties voor Bojan A en B, twaalf exitvarianten per methode, automatische TCT-zonevergelijking, uitsluitingen, Wyckoff-vervolgmetingen, context op drie intervallen en CSV-downloads. Paper Trading toont geschatte kosten en nettoresultaat naast bruto. De bestaande meetreeksen lopen apart door.

# 1.8.0 · Wyckoff-observatie

Fasen A–E, range en EQ, voorlopige gebeurtenissen en drie tijdframes. Apart observatielogboek zonder gewijzigde handelsregels.

# 1.7.0 · SL/TP-test

Nieuwe SL/TP-test met Candle, ATR en TCT. Aparte resultaten voor gelijke setups, afstanden, netto R, gesimuleerde kosten en uitsluitingen. Geen wijziging in de paperrekening of de A/B-regels.

# 1.6.0 · Marktcontext en controle vóór instap

XBTUSD als startmarkt, C1–C3, range met EQ, swingniveaus, vier contextcriteria en controle op datagaten en stopaanrakingen vóór instap.

# 1.5.0 · Grafiek en voorstellen

Marktfilter, grafiekniveaus, aftelklok, terugblik, meldingen in het dashboard en waarschuwingen bij tegengestelde voorstellen. Livecandles blijven zichtbaar bij vertraagde scans.

# 1.4.0 · Paper Trading

Handmatige paperrekening voor Intraday B met journaal en saldocurve.

# CoBot Futures

## 1.3.0

- Bojan A/B-analyse met afzonderlijke simulaties tijdens en na C3.
- Vergelijking per profiel en zonestatus, inclusief verdwenen patronen en gekoppelde resultaten.
- Het bestaande beslisjournal en de handmatige goedkeuring blijven behouden.

## 1.2.1

- Zoom met muis, trackpad of twee vingers. Sleep door de historie en dubbelklik voor reset.
- Lijngrafiek in de zijbalk en CoBot-logo op de apptegel.

## 1.2.0

- Home Assistant Ingress en een lokaal beslisjournal.
- Kraken Futures-marktdata via REST en WebSocket.
- Intraday en swing in simulatiemodus.
