# 1.8.3 · Gelijktijdig scannen en dashboardgebruik

CoBot schakelt het journaal en het Wyckoff-logboek op lokale opslag over naar SQLite WAL. Dashboard, livegegevens en CSV lezen alleen. De scanner, de stopcontrole en handmatige acties schrijven om de beurt naar het journaal. De stopcontrole draait elke twee seconden onafhankelijk van geopende tabbladen. Bij aanhoudende databasebezetting krijgt het dashboard HTTP 503. De liveweergave probeert opnieuw. Handmatige acties worden niet automatisch herhaald.

Maak voor de update een Home Assistant-back-up inclusief appgegevens. Verwijder geen databasebestanden of bijbehorende -wal en -shm-bestanden. Controleer na de herstart het saldo, de onderzoekshistorie en enkele volledige scans. De bestaande onderzoeksreeks blijft versiecode 1.8.1 gebruiken. Eerder ontbrekende metingen worden niet gereconstrueerd.

# 1.8.2 · Herstel van de liveweergave

Koersen en voorstellen blijven automatisch vernieuwen. Bij een onderbreking blijft de laatste selectie zichtbaar tot de kwartiergrens. Goedkeuren wordt geblokkeerd bij een fout of na tien seconden zonder actuele gegevens. CoBot probeert opnieuw verbinding te maken. De status vermeldt een time-out, HTTP-fout of verwerkingsfout afzonderlijk.

Gebruik Vernieuwen voor rapporten, saldo, zones en journaal. De pagina herlaadt niet langer automatisch elke 30 seconden. De onderzoeksreeks van 1.8.1 loopt door met dezelfde meetregels en versiecode in de CSV.

# 1.8.1 · Onderzoek

Werk de bestaande installatie bij met behoud van /data. Het journaal krijgt drie extra tabellen. De bestaande A/B-analyse, SL/TP-test en paperrekening blijven doorlopen. Controleer na de eerste volledige scan het tabblad Onderzoek. Vernieuw voor nieuwe resultaten. Lege tabellen wachten op afgeronde metingen. Er worden geen orders geplaatst.

## Meetregels

- Elke nieuwe Bojan-waarneming krijgt een vastgelegde eerste prijs. A gebruikt de voorlopige derde candle, B de gesloten derde candle en de eerst waargenomen prijs daarna. Intraday gebruikt 15m, Swing 1h. Het einde volgt uiterlijk bij het slot van de twaalfde candle inclusief de instap. Bij een onduidelijke volgorde of een datagat volgt uitsluiting. Het aantal bruikbare paren verschilt per model.
- Candle en ATR mikken op 2R bruto. Filter en Verruim gebruiken de ATR-stop met drempels 0,75% bij 2R, 1% bij 2R of 3R en 1,5% bij 3R. Filter weigert smallere stops. Verruim verplaatst de stop en herberekent de positie. De afstand tot het einddoel volgt de aangepaste stop.
- TCT actief gebruikt goedgekeurde zones. TCT auto voegt open voorstellen uit de laatste verwerkte zonescan toe, zonder goedkeuring. Zone-intervallen zijn 1h en 4h. Beide varianten volgen de bestaande TCT-regels voor rangehelft, swing, ATR-buffer, EQ en tegenzone.
- Home Assistant-configuratie gebruikt fee_bps en slippage_bps per uitvoering, funding_bps_hour als vaste kosten per uur en atr_percent als ATR-buffer. 1 basispunt is 0,01%. Standaard 5, 1, 0 en 50. Dit zijn aannames. Het model gebruikt lineaire posities zonder valutaomrekening. Bij € 10 risico is de hoeveelheid gelijk aan 10 gedeeld door de som van stopafstand en geschatte in- en uitstapkosten per eenheid. Funding en gaps kunnen het verlies vergroten.
- Paper Trading blijft op de bruto 1%-risicobasis. Nieuwe paperposities krijgen vaste tarieven bij instap, lopende posities bij de eerste verwerking na de update. Eerder gesloten posities blijven buiten de nettotelling. Funding loopt tot het slot van de uitstapcandle.
- De context bij de meting gebruikt alleen gesloten 4h-, 1h- en 15m-candles. Mee of tegen vergt minimaal één fase C, D of E. Fasen A en B geven geen richting. Een ontbrekend interval staat als ? in de export. Het Wyckoff-onderzoek volgt nieuw waargenomen gebeurtenissen vanaf het bevestigingsslot. Positieve beweging is omhoog bij accumulatie en omlaag bij distributie. Alleen beschikbare markten met volledige vervolgdata tellen mee. Bij verwijdering uit de watchlist kan een meting open blijven.
- CSV-bestanden gebruiken UTF-8, puntkomma en tijd in milliseconden sinds de Unix-epoch. Onderzoek bevat de parameters en deeluitstappen in state. Koppel paperkosten.trade aan paper.id. De exports zijn lokaal via het dashboard beschikbaar. De nieuwe tabellen groeien met het aantal signalen.

# 1.8.0 · Wyckoff op de grafiek

Maak een back-up inclusief appgegevens. Werk de bestaande app bij, wacht op een volledige scan en open PF_XBTUSD. Controleer 4h, 1h en 15m. Schakel Wyckoff uit om de oorspronkelijke grafiek te zien. De schakelaar verbergt alleen de weergave. Bij terugscrollen wordt de actuele analyse verborgen. Controleer na een herstart het journaal, de paperrekening en de SL/TP-test.

De gekleurde vlakken beginnen na herkenning. Een stip staat op het oorspronkelijke koerspunt. Een draaipunt vereist één latere gesloten candle. Gouden lijnen geven de grenzen en het midden vanaf de bevestiging van AR. De gebeurtenissen onder de grafiek blijven leesbaar als labels op de grafiek te dicht bij elkaar liggen.

## Experimentele prijsregels

- A. Mogelijke verkoopclimax (SC) bij een nieuwe bodem tegenover vijf voorgangers, een lager slot dan vijf candles terug, minstens gemiddelde candlehoogte en een hogere volgende bodem. De automatische reactie (AR) is een lokale top boven de climaxcandle binnen twaalf candles.
- B. Een secundaire test (ST) is een lokale bodem in de onderste 30% van de range. De richting blijft voorlopig.
- C. Een doorsteek met slot terug binnen de range geeft Spring?. Een hogere lokale bodem na herstel tot EQ kan ook als interne test gelden in de onderste 40%. Zonder uitbraak vervalt de kandidaat na zes candles.
- D. Een slot boven de bovengrens na B of C geeft SOS. Een terugtest tot maximaal 10% van de range boven de grens met behoud op slot geeft BU. Een slot terug onder de grens beëindigt dit scenario.
- E. Minimaal twee candles na de uitbraak moet de hele candle boven de range liggen en het slot boven de uitbraaktop.
- Voor distributie gelden de omgekeerde regels met BC, UTAD, SOW en LPSY. Bij tegengestelde hypothesen krijgt de verst ontwikkelde fase voorrang. Gelijke fasen laten de richting open. Deze drempels zijn ontwerpkeuzes, geen gevalideerde beursregels.

Elk interval wordt zelfstandig bekeken over 12 tot 96 aaneengesloten gesloten candles. Oudere structuren kunnen buiten beeld vallen. Geen volumeanalyse of koppeling aan orders. Alleen de eerste geldige momentopname per markt, interval en slot wordt bewaard in wyckoff.sqlite3, maximaal 90 dagen bij normale werking. Geen reconstructie van gemiste scans. De bestaande handelsdatabase blijft gescheiden.

# 1.7.0 · SL/TP-test

Maak een back-up inclusief appgegevens en werk de bestaande installatie bij. Open SL/TP-test. Na de eerste nieuwe Intraday B-meting verschijnen de modellen in Laatste 60 modelmetingen. De nieuwe tabel exit_lab gebruikt dezelfde lokale database. Geen terugwerkende invulling, handmatige goedkeuring, orders of boekingen op de paperrekening. De bestaande A/B-analyse rapporteert bruto zoals voorheen.

## Eerlijk vergelijken

Instap is de eerste actuele B-waarneming na een gesloten 15m-C3 waarvan de oorspronkelijke candlegrenzen nog schoon zijn. Anders dan bij de handmatig goedgekeurde papertrade wordt niet gewacht tot C5. Alle modellen starten op dezelfde indicatieve prijs. Een nieuw model waarvan een grens al in de instapcandle is geraakt valt af. Bij een datagat of onbekende volgorde van stop en doel volgt uitsluiting. Een gap voorbij de stop gebruikt de openingsprijs. Winstdoelen worden tegen de doelprijs gewaardeerd. Maximaal twaalf 15m-candles inclusief de instapcandle, daarna sluit het restant op de slotprijs.

Lees eerst de tabel met gelijke setups. Per groep tellen uitsluitend volledig afgeronde waarnemingen met gelijke markt, C3 en richting. De rij voor drie modellen kan lang leeg blijven als je geen bijpassende Intraday-zones hebt goedgekeurd. De tweede tabel bevat alle individuele metingen en kan verschillende marktselecties omvatten. Overlappende observaties zijn geen portefeuillerendement.

## Niveaus

- Candle gebruikt het Bojan-uiterste plus 0,05% en een doel op tweemaal de stopafstand.
- ATR gebruikt hetzelfde uiterste met een buffer van standaard 0,5 × de gemiddelde true range over 14 gesloten candles tot en met C3. Het doel blijft tweemaal de stopafstand.
- TCT gebruikt een mechanische benadering van structuur. Het patroonuiterste moet binnen een actieve, goedgekeurde 1H-zone liggen. De instap moet in discount voor long of premium voor short liggen, binnen de 24 candles vóór C1. De stop ligt voorbij de verste grens van patroon, zone en laatst bevestigde swing met dezelfde ATR-buffer. Het eerste obstakel is de rangegrens of een dichterbij gelegen actieve tegenzone. Bij minder dan 2R bruto koersruimte valt de setup af. Een halve exit op EQ geldt alleen als EQ tussen entry en doel ligt én het gewogen doel ten minste 2R bruto blijft. Anders gaat alles naar het einddoel. Geen verplaatsing van de stop.

## Kosten en omvang

De rekenwaarde is € 10 per onafhankelijke simulatie. De virtuele hoeveelheid is 10 gedeeld door de koersafstand tot de stop plus de geschatte kosten per eenheid bij in- en uitstap op de stop. Het overzicht toont de nominale omvang in euro-equivalent bij vaste 1:1 omrekening. Een koerssprong of funding kan het verlies groter maken. Geen hefboomlimiet, liquidatie, contractafronding of valutaconversie. De brutoverhouding van 1:2 garandeert geen 2R netto.

Alle instellingen gelden voor nieuwe waarnemingen. De totalen combineren eerder opgeslagen instellingen. Houd instellingen tijdens één vergelijking gelijk. 1 basispunt (bp) is 0,01%.

| Optie | Standaard | Betekenis |
|---|---:|---|
| atr_percent | 50 | Percentage van ATR14 als buffer |
| fee_bps | 5 | Veronderstelde takerkosten per uitvoering over de uitgevoerde waarde |
| slippage_bps | 1 | Geschatte extra kosten per uitvoering |
| funding_bps_hour | 0 | Optionele vaste kosten per uur over de initiële nominale waarde van het betreffende deel |

Funding is een scenario, geen actuele verrekening met Kraken. Voor intrabar-exits telt de tijd tot candlesluiting. Bij een opening voorbij de grens telt de openingstijd. De standaardfee is gebaseerd op het [EEA-tarief voor derivaten bij Kraken](https://support.kraken.com/articles/fees-for-derivatives-trading-eea). Controleer je eigen tarief. De laatste 60 modelmetingen tonen de gebruikte waarden.

# 1.6.0 · Marktcontext en controle vóór instap

Bij een nieuwe start opent Intraday op PF_XBTUSD, ook als je eerder de demo koos. Tijdens het laden blijft de grafiek leeg tot Kraken data levert. De automatische paginavernieuwing behoudt een gekozen echte markt. XBTUSD buiten de volumeselectie is alleen extra grafiekdata en verandert de A/B-selectie niet.

Kies Intraday → 15m → Range en swings. De referentie bestaat uit 24 gesloten candles direct vóór het patroon. Premium ligt boven EQ, discount eronder. Een swing vereist een strikt hoger of lager uiterste dan de twee candles links en rechts. Alleen de laatste bevestigde top en bodem van de referentie worden getekend. Dit zijn mogelijke liquiditeitsniveaus. Bij actieve voorstellen zijn de drie patroonkaarsen gemarkeerd.

De vier even zwaar gewogen controles zijn een passende actieve 1H-zone bij detectie, de indicatieve entry binnen de juiste rangehelft (long discount, short premium), een sweep door het patroon met C3-slot terug voorbij de swing en een C3-slot boven de C2-high voor long of onder de C2-low voor short. De score is beschrijvend en is geen gekalibreerde kans of automatische handelsregel.

Goedkeuring vereist 27 aaneengesloten geldige afgesloten candles, een actuele 15m-candle en een scan of actuele tick van maximaal 60 seconden oud. Bij een langere scaninterval zonder recente trades kunnen voorstellen tijdelijk geblokkeerd zijn. Na een scan kan een datagat verdwijnen. Een waargenomen stopaanraking in de wachtcandle blijft ongeldig, ook bij koersherstel. Bij een geopend dashboard verwerkt de server nieuwe data bij verversing, anders bij scans. De server controleert opnieuw bij goedkeuring en de afgesloten wachtcandle wordt vóór de simulatie gecontroleerd. Zonder die candle volgt Datagat. Geen saldo-effect bij afwijzing. De A/B-meetregels blijven gelijk.

Maak voor de update een back-up en werk de bestaande installatie bij. De tabel invalid_paper wordt automatisch toegevoegd. Er worden geen echte orders geplaatst.

# 1.5.0 · Grafiek en voorstellen

Selecteer een markt in de grafiek. De stip geeft een actueel Intraday-voorstel aan. Met Alle markten zie je de overige voorstellen. Bij tegengestelde richtingen kies je met Bekijk op grafiek welke niveaus je wilt bekijken. Deze knop keurt niets goed. De lijnen tonen indicatieve niveaus tot de kwartiergrens of de feitelijke simulatie na instap. Ze verdwijnen bij terugscrollen. De rode en groene vlakken zijn zones.

Het geopende dashboard controleert elke twee seconden op wijzigingen. Nieuwe voorstellen na de eerste meting verschijnen boven de grafiek. Geen externe pushmeldingen. De aftelklok gebruikt de servertijd. De terugblik reconstrueert de laatste 24 uur uit B-metingen bij het laden van de pagina. Vernieuw voor de nieuwste historie. Een ontbrekende candle wordt gemeld en waar mogelijk na de scan aangevuld. Gedeeltelijke candles zijn alleen voor weergave.

# 1.4.0 · Paper Trading

Maak een back-up inclusief appgegevens en werk de bestaande installatie bij zonder verwijderen. Dezelfde journal.sqlite3 krijgt een aparte tabel paper. Controleer na de herstart of je A/B-historie zichtbaar is.

Open Paper Trading en vernieuw de pagina na een scan. Alleen open Intraday B-metingen uit de huidige 15m-periode komen in aanmerking. De zone bij het patroon krijgt voorrang in de lijst. Buiten zones kun je ook oefenen. Eén actieve positie per markt. Goedkeuring geldt voor de eerstvolgende candleopening (C5), tot die tijd staat de positie op Wacht. De getoonde indicatie komt uit de eerste B-meting. De stop blijft gelijk. Bij opening op of voorbij de stop of een onhaalbaar koersdoel vervalt de instap.

Start € 1.000. Brutoresultaat in euro is het bij goedkeuring vastgelegde risico (1% van gerealiseerd saldo) maal (exit − entry) / (entry − stop). Risico per markt telt op. Geen wisselkoersen, kosten, funding, liquidatie of slippage. Geen tijdslimiet. Bij een gap door SL geldt de openingsprijs, bij TP maximaal 2R. Beide grenzen geraakt zonder bekende volgorde betekent SL. Verwerking volgt na candlesluiting bij de volgende scan. Een ontbrekende gesloten candle beëindigt de simulatie zonder resultaat. De curve toont gerealiseerd saldo. Vernieuw voor nieuwe posities en resultaten. Er is geen externe melding of order.

# A/B-analyse in 1.3.0

Maak vóór de update een Home Assistant-back-up inclusief de app. Werk de bestaande app bij met dezelfde slug en repository. Verwijder de app niet. Controleer na de start of het menu A/B-analyse en de teller meetfouten zichtbaar zijn. De tabel trials wordt automatisch toegevoegd aan /data/journal.sqlite3. Oude signalen worden niet achteraf ingevuld.

A gebruikt de eerste scan waarin de lopende C3 het patroon vertoont. B gebruikt de eerste beschikbare scan na sluiting, tijdens C4. De simulatie gebruikt de laatste koers uit de opgehaalde candle. Bij een lange scaninterval kunnen korte patronen worden gemist. Zonder lopende candle is er geen instap. De eerste waarneming per methode, markt, profiel, C3 en richting blijft staan. Een andere variant bij sluiting telt als bevestiging van dezelfde richting. Een openingsverschil telt niet als match.

De actieve zone wordt bij waarneming gekoppeld aan het uiterste van de drie candles. Ook patronen buiten zones worden gemeten. Stop op 0,05% voorbij dat uiterste, doel op twee keer de afstand tot de stop. Na twaalf candles inclusief instap volgt waardering op slot. Een opening voorbij de stop telt tegen de openingsprijs. Een opening voorbij het doel telt voor 2R. Beide grenzen in dezelfde candle zonder bekende volgorde, ontbrekende data en een grens die in de instapcandle al geraakt was, worden apart gehouden. Kosten, funding, liquiditeit en slippage ontbreken. Resultaten zijn bruto simulaties. Er worden geen orders geplaatst.

Alleen gesloten candles bepalen de uitslag. Ook na vertrek uit de top 20 worden open metingen gevolgd. De gepaarde vergelijking omvat uitsluitend patronen met twee geldige eindresultaten, ongeacht zone en variant. Gebruik ook de volledige groepen om het effect van verdwenen patronen te zien.

# CoBot Futures 1.2.0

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
