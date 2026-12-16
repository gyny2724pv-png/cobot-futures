# CoBot Futures 1.8.0

De app leest openbare Kraken Futures-data en registreert handmatige beslissingen. Geen account, sleutels, orders of echte posities. De demo gebruikt fictieve koersen. De strategiesignalen zijn experimenteel.

## Startcontrole

Open de webinterface. Controleer of een scan klaar is en bekijk het aantal profielscans en fouten. Bij 20 contracten zijn er 40 profielscans. Selecteer een PF_-contract, geen DEMO. Controleer de candle, het tijdstip en de streamstatus. Bij een onderbreking blijven historische candles mogelijk zichtbaar. Controleer de koers altijd opnieuw. Het dashboard vraagt de streamgegevens elke twee seconden op. De rest van de pagina ververst na 30 seconden tenzij een invoerveld of open beoordeling dat verhindert.

Intraday gebruikt zones op 1H en signalen op 15m. Swing gebruikt zones op 4H en signalen op 1H. De lopende candle is indicatief en kan na een herstart, gemiste trades of herverbinding onvolledig zijn. De scanner berekent voorstellen alleen met afgesloten REST-candles. De top 20 gebruikt de USD-omzet van actieve PF_…USD perpetuals en controleert geen accounttoegang of onderliggende activaklasse. De scanner loopt periodiek. Een nieuw signaal kan dus later verschijnen dan de candlesluiting.

## Gebruik

Keur een zone goed voordat je nieuwe signalen beoordeelt. Taps pauzeren een zone voor handmatige controle. Markeer Bojan handmatig voor goedkeuring. Het journal staat in /data/journal.sqlite3. Maak een back-up vóór updates of verwijdering. De app importeert geen bestaande Mac-database. TradingView-JSON kan handmatig worden geplakt. Er is geen publieke webhook. Laat beschermingsmodus ingeschakeld.

## Instellingen

- markets is het aantal contracten van 1 tot 20. Standaard 20.
- scan_seconds is de pauze tussen scans van 60 tot 900 seconden. Standaard 120.
- stream activeert openbare trades. Bij uitgeschakelde stream blijft de REST-scan werken.

Herstart na configuratiewijzigingen. De CPU-waarde meet het Python-proces ten opzichte van één kern, RAM is het piekgebruik van dat proces en vrije ruimte betreft het datavolume. Controleer ook het totale systeem in Home Assistant. Bij hoge belasting eerst minder markten en een langere pauze proberen. Stop de app als Home Assistant vertraagt.

Zie DOCS.md voor Paper Trading.

Zie DOCS.md voor de onafhankelijke SL/TP-test en instelbare kosten.

Zie [Wyckoff en updatecontrole](DOCS.md) en [releaseplanning](../Releases-CoBot.md).
