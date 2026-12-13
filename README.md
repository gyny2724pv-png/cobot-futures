# CoBot Futures

Home Assistant-app voor het volgen van Kraken USD-perpetuals. De app gebruikt publieke marktgegevens. Alle besluiten zijn simulaties. Er worden geen orders uitgevoerd.

## Installatie

1. Kopieer de URL van deze GitHub-repository.
2. Open in Home Assistant **Instellingen → Apps → App installeren**.
3. Kies **⋮ → Repositories**, plak de URL en kies **Toevoegen**.
4. Zoek CoBot Futures en kies **Installeren**. De eerste build haalt Python en websocket-client op. Hiervoor is internettoegang nodig.
5. Start de app, open de webinterface en kies eventueel **Weergeven in zijbalk**.

Ondersteunde architectuur is amd64. De app gebruikt Ingress en bewaart het journal in de eigen datamap. Er zijn geen API-sleutels of extra routerpoorten nodig.

Zie de [handleiding](cobot_futures/DOCS.md) voor de startcontrole en instellingen. [Sweep.pine](Sweep.pine) is optioneel voor TradingView. De koppeling met TradingView ondersteunt handmatige JSON-invoer.

## Testen

Voer vanuit de hoofdmap `python3 -m unittest discover -s cobot_futures` uit. De tests gebruiken voorbeeldgegevens. Controleer de container en de liveverbinding afzonderlijk op de doelmachine.
