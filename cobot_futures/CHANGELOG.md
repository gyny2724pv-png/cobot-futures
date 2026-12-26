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
