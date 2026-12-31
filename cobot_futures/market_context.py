"""Read-only strategy overlay. Only closed candles and point-in-time zone labels."""
import json
import time

import research
import scanner
import wyckoff

M = 900000
H = 4*M
FOUR = 4*H
DAY = 24*H
WEEK = 7*DAY
MONDAY = 4*DAY  # Unix epoch was Thursday UTC.


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS market_latest(
        symbol TEXT PRIMARY KEY, slot INTEGER, payload TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS market_bojan(
        symbol TEXT, signal INTEGER, side TEXT, payload TEXT, category TEXT,
        PRIMARY KEY(symbol,signal,side))""")
    db.execute('CREATE INDEX IF NOT EXISTS market_recent ON market_bojan(signal DESC)')


def window(rows, end, step, count):
    cutoff = end//step*step
    start = cutoff-count*step
    part = [r for r in rows if start<=r[0]<cutoff]
    if [r[0] for r in part] != list(range(start,cutoff,step)):
        return []
    if not all(0<l<=min(o,c)<=max(o,c)<=h<1e10 for _,o,h,l,c in part):
        return []
    return part


def aggregate(rows):
    return [rows[0][0],rows[0][1],max(b[2] for b in rows),
            min(b[3] for b in rows),rows[-1][4]]


def trend(rows):
    if not rows:
        return 'Onbekend'
    n = len(rows)//2
    a,b = aggregate(rows[:n]),aggregate(rows[n:])
    if b[2]>a[2] and b[3]>a[3]:
        return 'Stijgend'
    if b[2]<a[2] and b[3]<a[3]:
        return 'Dalend'
    return 'Gemengd'


def bounds(rows):
    if not rows:
        return None
    _,_,hi,lo,_ = aggregate(rows)
    return [lo,hi] if hi>lo else None


def location(area,price):
    if not area or price is None:
        return 'Onbekend'
    lo,hi = area
    pct = (price-lo)/(hi-lo)
    if pct<0:
        return 'Onder range'
    if pct>1:
        return 'Boven range'
    if pct<=.2:
        return 'Extreem laag'
    if pct>=.8:
        return 'Extreem hoog'
    return 'Discount' if pct<.382 else 'Premium' if pct>.618 else 'Rond EQ'


def snapshot(frames,slot):
    # Freeze reference levels before C1, even when C3 closes on an HTF boundary.
    before = slot-3*M
    four = frames.get('4h',[])
    monday = (before-MONDAY)//WEEK*WEEK+MONDAY
    week = bounds(window(four,monday,FOUR,42))
    history = window(four,before,FOUR,24)
    daily = window(four,before//DAY*DAY,FOUR,72)
    days = [aggregate(daily[i:i+6]) for i in range(0,len(daily),6)]
    internal = window(frames.get('1h',[]),before,H,24)
    pattern = window(frames.get('15m',[]),slot,M,3)
    current = window(four,slot,FOUR,72)
    wy = wyckoff.analyze(current,'4h',slot) if current else {}
    phase = (wy['side']+' '+wy['phase']) if wy.get('phase') else ('Geen fase' if current else 'Onbekend')
    return dict(week=week,daily=trend(days),trend=trend(history),
                outer=bounds(history),inner=bounds(internal),phase=phase,
                pattern=aggregate(pattern)[2:] if pattern else None)


def classify(ctx,side,zone):
    long = side=='low'
    pattern = ctx['pattern']
    if not pattern or not ctx['outer'] or not ctx['inner'] or ctx['daily']=='Onbekend':
        return 'Onvoldoende data',False
    high,low,close = pattern
    edge = low if long else high
    lo,hi = ctx['outer']
    # A wick beyond the range is allowed only on a close back inside.
    extreme = (edge<=lo+.2*(hi-lo) if long else edge>=hi-.2*(hi-lo))
    inside = lo<=close<=hi
    sweep = any(low<a<close if long else high>b>close for a,b in (ctx['inner'],ctx['outer']))
    if not zone:
        return 'Zonder actieve zone',sweep
    aligned = ctx['daily']==ctx['trend']==('Stijgend' if long else 'Dalend')
    if extreme and inside and sweep:
        return 'Reversal',sweep
    if aligned and inside and lo<=edge<=hi and (edge<=(hi+lo)/2 if long else edge>=(hi+lo)/2):
        return 'Trendvervolg',sweep
    return 'Overige met zone',sweep


def observe(db,symbol,seen,frames):
    slot = seen//M*M
    ctx = snapshot(frames,slot)
    db.execute("""INSERT INTO market_latest VALUES(?,?,?)
        ON CONFLICT(symbol) DO UPDATE SET slot=excluded.slot,payload=excluded.payload
        WHERE excluded.slot>=market_latest.slot""",(symbol,slot,json.dumps(ctx)))
    for side,zone,shape in db.execute("""SELECT side,zone,shape FROM trials
            WHERE symbol=? AND c3=? AND method='B' AND seen=? AND outcome='Open'""",
            (symbol,slot,seen)):
        category,sweep = classify(ctx,side,zone)
        payload = dict(ctx,sweep=sweep,zone=zone or '—',shape=shape)
        db.execute('INSERT OR IGNORE INTO market_bojan VALUES(?,?,?,?,?)',
                   (symbol,slot,side,json.dumps(payload),category))


def levels(area,price):
    if not area or price is None:
        return 'Onbekend'
    lo,hi = area
    return f'{100*(price-lo)/(hi-lo):.1f}% · {location(area,price)}'


def render(db,stamp):
    latest = []
    details = []
    active = set(scanner.display_markets())
    current = int(time.time()*1000)//M*M
    for symbol,t,raw in db.execute('SELECT symbol,slot,payload FROM market_latest ORDER BY symbol'):
        pair = symbol.split()[-1]
        if pair not in active:
            continue
        ctx = json.loads(raw)
        price = ctx['pattern'][-1] if ctx['pattern'] else None
        label = stamp(t) if t==current else stamp(t)+' · verouderd'
        latest.append([pair,label,ctx['daily'],ctx['trend'],levels(ctx['outer'],price),
                       levels(ctx['inner'],price),ctx['phase'],levels(ctx['week'],price)])
        for label,key in [('Vorige week','week'),('4H','outer'),('1H','inner')]:
            if ctx[key]:
                lo,hi = ctx[key]
                details.append([pair,label,*[f'{lo+(hi-lo)*p:.8g}' for p in (0,.2,.382,.5,.618,.8,1)]])
    groups = []
    for category,n,closed,wins,avg in db.execute("""SELECT m.category,count(*),count(q.result),
            sum(q.result>0),avg(q.result) FROM market_bojan m LEFT JOIN quality q
            ON q.symbol=m.symbol AND q.signal=m.signal AND q.side=m.side AND q.model='B ATR 0.50'
            GROUP BY m.category ORDER BY m.category"""):
        groups.append([category,n,closed,f'{wins/closed:.1%}' if closed else '—',
                       f'{avg:+.3f}' if closed else '—'])
    journal = []
    for symbol,t,side,raw,category in db.execute("""SELECT symbol,signal,side,payload,category
            FROM market_bojan ORDER BY signal DESC LIMIT 50"""):
        ctx=json.loads(raw)
        long = side=='low'
        edge = ctx['pattern'][1 if long else 0] if ctx['pattern'] else None
        journal.append([stamp(t),symbol.split()[-1],'Long' if long else 'Short',ctx['shape'],
                        category,ctx['daily'],ctx['trend'],levels(ctx['outer'],edge),ctx['zone'],
                        '—' if category=='Onvoldoende data' else 'Ja' if ctx['sweep'] else 'Nee',ctx['phase']])
    table = research.table
    overview = table('Markt|15m-slot|Dag|4H|4H-range|1H-range|Wyckoff 4H|Vorige week',latest) if latest else '<p>Wacht op de eerste actieve marktscan.</p>'
    return f"""<section id="market"><h2>Marktcontext · 2.0.0</h2>
    <p>Alleen observatie · laatste gesloten 15m-candle per markt. Controleer de tijd van de scan.
    Percentages tonen de positie van het slot in de range. Onder 0% of boven 100% ligt buiten de range.</p>
    {overview}
    <details><summary>Rangegrenzen en equilibrium</summary>
    {table('Markt|Periode|Low|20%|38,2%|EQ|61,8%|80%|High',details)}</details>
    <h3>Bojan B per context</h3>
    <p>Vanaf installatie · dezelfde B ATR 0,50-proef als Kwaliteit 1.9. De nettoresultaten gebruiken
    0,15% retour plus ingestelde slippage en funding. Signalen zonder resultaat tellen niet mee in de winrate.</p>
    {table('Context|Signalen|Afgerond|Winrate netto|Gem. netto R',groups)}
    <details open><summary>Laatste 50 formaties · positie van de wick</summary>
    {table('C3-slot|Markt|Richting|Vorm|Context|Dag|4H|Wick in 4H|1H-zone|Sweep + herstel|Wyckoff',journal)}</details>
    <details><summary>Hoe bepaalt CoBot de context?</summary>
    <p>Vóór C1 vastgezet: de voorgaande UTC-week, 12 volledige UTC-dagen, 24 gesloten 4H- en 24 gesloten 1H-candles.
    De trend vergelijkt de hoogste en laagste koers van twee gelijke blokken. Wyckoff gebruikt 72 gesloten
    4H-candles tot en met het observatiemoment en is een apart kenmerk.</p>
    <p>Reversal vereist een actieve zone, een wick in of voorbij de buitenste 20% van de 4H-range,
    een doorbraak en herovering van de 1H- of 4H-grens en een slot binnen de 4H-range.
    Trendvervolg vereist een actieve zone, dezelfde dag- en 4H-richting en een terugtest in de juiste rangehelft.
    Reversal heeft voorrang. De percentages zijn proefgrenzen. Geen wijzigingen aan voorstellen of orders.</p></details></section>"""
