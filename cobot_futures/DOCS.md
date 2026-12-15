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
