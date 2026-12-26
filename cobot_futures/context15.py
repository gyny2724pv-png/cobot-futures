"""Intraday paper filters. No writes to the A/B observations."""
import threading
import live

STEP = 900000
WINDOW = 24
samples = {}
lock = threading.Lock()


def candle(b):
    o,h,l,c = (float(b[k]) for k in ('open','high','low','close'))
    if not 0 < l <= min(o,c) <= max(o,c) <= h < 1e10:
        raise ValueError('OHLC')
    return [int(b['time']),o,h,l,c]


def context(bars):
    prior = bars[:WINDOW]
    high = max(b[2] for b in prior)
    low = min(b[3] for b in prior)
    if high <= low:
        raise ValueError('Vlakke range')
    def pivot(field, sign):
        for i in range(len(prior)-3,1,-1):
            if all(sign*(prior[i][field]-prior[i+j][field])>0 for j in (-2,-1,1,2)):
                return [prior[i][0],prior[i][field]]
    return dict(high=high, low=low, eq=(high+low)/2, ph=pivot(2,1), pl=pivot(3,-1),
                pattern=bars[WINDOW:], start=prior[0][0])


def score(ctx,side,zone,entry):
    long = side=='low'
    _,second,third = ctx['pattern']
    swing = ctx['pl' if long else 'ph']
    extreme = min(b[3] for b in ctx['pattern']) if long else max(b[2] for b in ctx['pattern'])
    checks = {
        '1H-zone': bool(zone),
        'Discount' if long else 'Premium':
            ctx['low']<=entry<ctx['eq'] if long else ctx['eq']<entry<=ctx['high'],
        'Sweep + reclaim': bool(swing and (extreme<swing[1]<third[4] if long else
                                          extreme>swing[1]>third[4])),
        'C3 door C2': third[4]>second[2] if long else third[4]<second[3]
    }
    return checks


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS invalid_paper(
        symbol TEXT,c3 INTEGER,side TEXT,PRIMARY KEY(symbol,c3,side))""")


def hit(side,stop,bar):
    return bar[3]<=stop if side=='low' else bar[2]>=stop


def invalidate(db,symbol,slot,bar):
    for side,stop in db.execute("""SELECT side,stop FROM trials WHERE method='B'
            AND symbol=? AND c3=? AND outcome='Open'""",(symbol,slot)).fetchall():
        if hit(side,stop,bar):
            db.execute('INSERT OR IGNORE INTO invalid_paper VALUES(?,?,?)',(symbol,slot,side))
    db.execute("""UPDATE paper SET status='SL vóór instap',ended=start
        WHERE symbol=? AND start=? AND status='Wacht' AND
        ((side='low' AND stop>=?) OR (side='high' AND stop<=?))""",
        (symbol,slot+STEP,bar[3],bar[2]))


def sample(db,symbol,rows,seen):
    slot=seen//STEP*STEP
    ctx=bar=None
    try:
        by_time={int(b['time']):b for b in rows}
        bar=candle(by_time[slot])
        invalidate(db,symbol,slot,bar)
        closed=[candle(by_time[slot-i*STEP]) for i in range(WINDOW+3,0,-1)]
        ctx=context(closed)
    except (ValueError,TypeError,KeyError,OverflowError):
        pass
    with lock:
        samples[symbol]=(seen,bar,ctx)
        for k in list(samples):
            if samples[k][0]<slot-STEP:
                del samples[k]


def live_hits(db,now):
    """Snapshot touched levels without holding the live lock during SQL."""
    slot=now//STEP*STEP
    levels=db.execute("""SELECT symbol,side,stop FROM trials t
        WHERE method='B' AND c3=? AND outcome='Open' AND symbol LIKE 'Intraday %'
        AND NOT EXISTS (SELECT 1 FROM invalid_paper v WHERE v.symbol=t.symbol
        AND v.c3=t.c3 AND v.side=t.side)
        UNION ALL SELECT symbol,side,stop FROM paper WHERE status='Wacht' AND start=?""",
        (slot,slot+STEP)).fetchall()
    hits={}
    with live.lock:
        for symbol,side,stop in levels:
            bar=live.bars.get((symbol.split()[-1],'15m'))
            if bar and bar[0]==slot and hit(side,stop,bar):
                hits[symbol]=(symbol,slot,list(bar))
    return list(hits.values())


def inspect(db,now,rows,watch=None,*,persist=False):
    slot=now//STEP*STEP
    contexts,blocked,active={},[],[]
    with lock:
        data=samples.copy()
    waiting={r[0] for r in db.execute(
        "SELECT symbol FROM paper WHERE status='Wacht' AND start=?",(slot+STEP,))}
    for symbol in waiting.union(r[1] for r in rows):
        data.setdefault(symbol,(0,None,None))
    invalid=set(db.execute('SELECT symbol,side FROM invalid_paper WHERE c3=?',(slot,)))
    issues={}
    for symbol,(seen,bar,ctx) in data.items():
        key=symbol.split()[-1]
        with live.lock:
            tick=live.prices.get(key)
            running=list(live.bars.get((key,'15m'),()))
        if running and running[0]==slot:
            struck={(symbol,r[3]) for r in rows
                    if r[1]==symbol and hit(r[3],r[6],running)}
            if persist and struck-invalid:
                invalidate(db,symbol,slot,running)
            invalid.update(struck)
        if watch is not None and key not in watch:
            issues[symbol]="Geen actuele marktselectie"
        elif not ctx or not bar or bar[0]!=slot or seen>now:
            issues[symbol]='Datagat · wacht op 27 gesloten candles en actuele 15m-data'
        elif now-max(seen,tick[0] if tick and running and running[0]==slot else 0)>60000:
            issues[symbol]='Koersdata ouder dan 60 seconden'
        else:
            contexts[key]=ctx
    for row in rows:
        i,symbol,t,side,zone,e,s,g=row
        reason='SL geraakt vóór instap' if (symbol,side) in invalid else issues.get(symbol)
        if reason:
            blocked.append([symbol,side,reason])
        else:
            active.append((*row,score(contexts[symbol.split()[-1]],side,zone,e)))
    return active,blocked,contexts
