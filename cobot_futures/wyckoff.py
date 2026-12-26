"""Price-only observations. Never read or write the trading journal."""
import json
import sqlite3
import time

STEPS = {'15m': 900000, '1h': 3600000, '4h': 14400000}
snapshot = {}


def structure(rows, sign):
    # Reflect distribution so the same rules handle both directions.
    up = sign == 1
    bars = [(h, l, c) if up else (-l, -h, -c) for _, o, h, l, c in rows]
    state = None
    for i in range(6, len(bars)):
        h, l, c = bars[i]
        # A pivot becomes observable only after its right neighbour closes.
        p = i - 1
        ph, pl, pc = bars[p]
        prior = bars[p-5:p]
        bottom = pl < l and pl < min(b[1] for b in prior)
        top = ph > h and ph > bars[p-1][0]

        def mark(name, phase, index, value, reason):
            state.update(phase=phase, reason=reason)
            state['events'].append([rows[index][0], name, sign*value, rows[i][0], phase])

        if state is None:
            if bottom and prior[0][2] > pc and ph-pl >= sum(b[0]-b[1] for b in prior)/5:
                floor = pl
                start = p
                ceiling = breakout = None
                state = dict(side='Accumulatie' if up else 'Distributie', events=[])
                mark('SC?' if up else 'BC?', 'A', p, pl, 'Wacht op automatische reactie')
            continue
        if ceiling is None:
            if l < floor or i-start > 12:
                state = None
            elif top and p >= start+2 and ph > bars[start][0]:
                ceiling = ph
                reaction = p
                state.update(low=min(sign*floor, sign*ceiling), high=max(sign*floor, sign*ceiling))
                mark('AR', 'A', p, ph, 'Wacht op secundaire test')
            continue
        width = ceiling-floor
        phase = state['phase']
        if breakout is not None:
            if c < ceiling:
                state = None
            elif phase == 'D' and not state.get('retest') and l <= ceiling + .1*width:
                mark('BU' if up else 'LPSY', 'D', i, l, 'Terugtest houdt · wacht op vervolg')
                state['retest'] = True
            if state and phase == 'D' and i >= breakout+2 and c > bars[breakout][0] and l > ceiling:
                mark('↑' if up else '↓', 'E', i, c, 'Vervolg buiten de range')
            continue
        if c < floor or (phase == 'A' and c > ceiling):
            state = None
        elif c > ceiling:
            breakout = i
            mark('SOS' if up else 'SOW', 'D', i, c, 'Uitbraak op slot · wacht op terugtest of vervolg')
        elif phase == 'A':
            if p > reaction and pl < bars[p-1][1] and pl < l and floor <= pl <= floor+.3*width:
                test = p
                mark('ST', 'B', p, pl, 'Range in opbouw · richting open')
        elif l < floor:
            mark('Spring?' if up else 'UTAD?', 'C', i, l, 'Grens heroverd · uitbraak ontbreekt')
        elif phase == 'B' and p >= test+2 and bars[test][1] < pl <= floor+.4*width:
            if pl < min(l, bars[p-1][1]) and max(b[0] for b in bars[test+1:p]) >= floor+.5*width:
                mark('LPS?' if up else 'LPSY?', 'C', p, pl, 'Interne test · uitbraak ontbreekt')
        elif phase == 'C' and i-candidate >= 6:
            mark('B?', 'B', i, c, 'Geen uitbraak binnen zes candles')
        if state and state['phase'] == 'C' and (phase != 'C' or l < floor):
            candidate = i
    return state


def analyze(rows, tf, end):
    step = STEPS[tf]
    close = end//step*step
    bars = [r for r in rows if r[0]+step <= close][-96:]
    if len(bars) < 12:
        return dict(reason='Te weinig gesloten candles')
    for j, (t,o,h,l,c) in enumerate(bars):
        if t != close-(len(bars)-j)*step or not 0 < l <= min(o,c) <= max(o,c) <= h < 1e10:
            return dict(reason='Datagat of ongeldige candle')
    options = [s for s in (structure(bars, 1), structure(bars, -1)) if s]
    if not options:
        return dict(reason='Geen duidelijke structuur')
    rank = max(s['phase'] for s in options)
    best = [s for s in options if s['phase'] == rank]
    if len(best) > 1:
        return dict(reason='Tegengestelde scenario’s · richting open')
    return best[0]


def observe(charts, end, path):
    global snapshot
    result = {}
    seen = int(time.time()*1000)
    from contextlib import closing
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        if db.execute('PRAGMA journal_mode').fetchone()[0]!='wal':
            db.execute('PRAGMA journal_mode=WAL').fetchone()
        db.execute("""CREATE TABLE IF NOT EXISTS observations(
            pair TEXT, tf TEXT, closed INTEGER, seen INTEGER, detail TEXT,
            PRIMARY KEY(pair,tf,closed))""")
        db.execute("CREATE INDEX IF NOT EXISTS by_close ON observations(closed)")
        for pair, frames in charts.items():
            result[pair] = {}
            for tf, rows in frames.items():
                close = end//STEPS[tf]*STEPS[tf]
                detail = analyze(rows, tf, end)
                if detail['reason'] not in ('Datagat of ongeldige candle', 'Te weinig gesloten candles'):
                    db.execute('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)',
                               (pair, tf, close, seen, json.dumps(detail)))
                    detail = json.loads(db.execute('SELECT detail FROM observations WHERE pair=? AND tf=? AND closed=?',
                                                   (pair,tf,close)).fetchone()[0])
                result[pair][tf] = dict(detail, close=close)
        db.execute('DELETE FROM observations WHERE closed < ?', (end-90*86400000,))
    snapshot = result
