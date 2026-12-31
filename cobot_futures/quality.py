"""Intraday forward lab. No orders, no mutations of reference observations."""
import json
from collections import defaultdict
from datetime import datetime, timezone
from html import escape

import context15
import exits
import research
import scanner
import wyckoff

STEP = 900000
RATES = (.00075, .001125, .0015)
MAX_RATE = RATES[-1]


def guard(entry, stop, opts):
    """Round trip, per opening notional. Reserve worst-case fee plus slip."""
    if 2 * opts['fee'] > MAX_RATE + 1e-12:
        return 'Tarief boven 0,15%'
    if (MAX_RATE + 2 * opts['slip']) * entry > .15 * abs(entry-stop) + 1e-12:
        return 'Kosten boven 15% van koersrisico'
    return ''


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS quality (
        symbol TEXT, signal INTEGER, side TEXT, model TEXT, score INTEGER,
        zone INTEGER, start INTEGER, status TEXT, state TEXT, result REAL,
        PRIMARY KEY(symbol,signal,side,model))""")
    db.execute("CREATE INDEX IF NOT EXISTS quality_live ON quality(symbol) WHERE status IN ('Open','Volgen')")
    db.execute("CREATE INDEX IF NOT EXISTS quality_seen ON trials(symbol,seen)")
    db.execute("CREATE TABLE IF NOT EXISTS paper_follow (trade INTEGER PRIMARY KEY, steps INTEGER, hit INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS protected_paper (trade INTEGER PRIMARY KEY)")


def recent(pair, tf, end, size):
    step = wyckoff.STEPS[tf]
    cutoff = end//step*step
    bars = [b for b in scanner.analysis_frames.get(pair, {}).get(tf, []) if b[0]<cutoff][-size:]
    if [b[0] for b in bars] == list(range(cutoff-size*step,cutoff,step)):
        return bars
    return []


def score(pair, bars, side, zone, entry, end):
    ctx = context15.context(bars[-27:])
    _, half, sweep, displacement = context15.score(ctx,side,zone,entry).values()
    long = side == 'low'
    htf = recent(pair,'4h',end,6)
    trend = bool(htf and all((max if k==2 else min)(b[k] for b in htf[-3:]) *
                 (1 if long else -1) > (max if k==2 else min)(b[k] for b in htf[:3]) *
                 (1 if long else -1) for k in (2,3)))
    events = wyckoff.analyze(bars,'15m',end).get('events',[])
    labels = ('Spring','LPS','BU') if long else ('UTAD','LPSY')
    wy = any(label.rstrip('?') in labels and end-4*STEP<=known<end
             for _,label,_,known,_ in events)
    peer = recent('PF_ETHUSD' if pair=='PF_XBTUSD' else 'PF_XBTUSD','15m',end,27)
    def breaks(seq):
        vals = [(-b[3] if long else b[2]) for b in seq]
        return max(vals[-3:]) > max(vals[:-3])
    smt = bool(peer and breaks(bars[-27:]) and not breaks(peer))
    return 15 + 15*trend + 20*bool(zone) + 10*half + 15*sweep + 10*displacement + 10*wy + 5*smt


def advance(s, bar):
    """Conservative order for ambiguous candles. BE moves on next bar only."""
    t,o,h,l,c = bar
    d = s['d']
    if 'follow' in s:
        s['follow'] += 1
        if (h>=s['target'] if d==1 else l<=s['target']):
            s['recovered'] = True
        return 'SL' if s['follow']==20 else 'Volgen'
    if 'entry' not in s:
        if 'prior' in s and context15.hit(s['side'],s['stop'],s.pop('prior')):
            return 'SL vóór instap'
        if 'limit' in s:
            if d*(o-s['stop'])<=0:
                return 'Vervallen'
            if (l>s['limit'] if d==1 else h<s['limit']):
                return 'Gemist' if t>=s['expiry'] else 'Open'
            o = min(o,s['limit']) if d==1 else max(o,s['limit'])
        distance = d*(o-s['stop'])
        if distance<=0 or o+2*d*distance<=0:
            return 'Vervallen'
        reason = guard(o,s['stop'],s)
        if reason and s['name']!='Basis B':
            return reason
        if s.get('struct'):
            plan, status = exits.plan('TCT',o,s['side'],s['stop'],s['bars'],s['areas'],s)
            if status!='Open':
                return status
            s['target'] = plan['tp']
            if 'tp1' in plan:
                s['levels'] = [[d*(plan['tp1']-o)/distance,.5],[d*(plan['tp']-o)/distance,.5]]
            else:
                s['levels'] = [[d*(plan['tp']-o)/distance,1]]
            del s['bars'],s['areas']
        s.setdefault('levels',[[2,1]])
        s.setdefault('target',o+d*distance*s['levels'][-1][0])
        s.update(entry=o,dist=distance,opened=t,left=1.,gross=0.,hours=0.,mae=0.,mfe=0.)
    e,dist = s['entry'],s['dist']
    gap = d*(o-e)/dist
    low,high = sorted((d*(l-e)/dist,d*(h-e)/dist))
    floor = d*(s['stop']-e)/dist
    age = (t-s['opened'])//STEP+1
    s['hours'] += s['left']*.25
    # Candle envelopes, including exit candle. No inferred pre-fill TP on C.
    s['mae'] = min(s['mae'],low)
    s['mfe'] = max(s['mfe'],high)
    def take(value):
        while s['levels'] and value>=s['levels'][0][0]-1e-10:
            level,part = s['levels'].pop(0)
            s['gross'] += level*part
            s['left'] -= part
    take(gap)
    if s['levels'] and low<=floor+1e-10:
        s['gross'] += min(gap,floor)*s['left']
        s.update(follow=0,recovered=False)
        return 'Volgen'
    if 'limit' not in s or age>1:
        take(high)
    if not s['levels']:
        return 'TP'
    if age>=12:
        s['gross'] += d*(c-e)/dist*s['left']
        return 'Tijd'
    if high>=s.get('be',1e30) or (s.get('breakout') and d*(c-s['breakout'])>0):
        s['stop'] = e
    return 'Open'


def net(s, rate):
    ratio = s['entry']/s['dist']
    slip = 2*s['slip']
    return (s['gross']-ratio*(rate+slip+s['hours']*s['funding']))/(1+ratio*(MAX_RATE+slip))


def observe(db,symbol,rows,seen,allow):
    slot = seen//STEP*STEP
    data = {}
    for row in rows:
        try:
            bar = context15.candle(row)
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
        if bar[0] in data:
            return
        data[bar[0]] = bar
    follow_paper(db,symbol,slot,data)
    for rid,raw in db.execute("""SELECT rowid,state FROM quality
            WHERE symbol=? AND status IN ('Open','Volgen') AND start<?""",(symbol,slot)).fetchall():
        s = json.loads(raw)
        if s['cursor']>=slot:
            continue
        for t in range(s['cursor'],slot,STEP):
            bar = data.get(t)
            if bar and s.pop('partial_bar',False):
                bar = [t,s['entry'],*bar[2:]]
            if 'entry' not in s and s['name']!='A' and 'checked' not in s:
                if t-STEP not in data:
                    bar = None
                else:
                    s['prior'] = data[t-STEP]
                    s['checked'] = True
            status = advance(s,bar) if bar else 'Datagat'
            s['cursor'] = t+STEP
            if status not in ('Open','Volgen'):
                break
        result = net(s,MAX_RATE) if status in ('TP','SL','Tijd','Volgen') or 'follow' in s else None
        db.execute('UPDATE quality SET state=?,status=?,result=? WHERE rowid=?',
                   (json.dumps(s),status,result,rid))
    if not allow or slot not in data:
        return
    signals = db.execute("""SELECT method,c3,side,entry,stop FROM trials
        WHERE symbol=? AND seen=? AND outcome='Open'""",(symbol,seen)).fetchall()
    if not signals:
        return
    bars = []
    for i in range(1,97):
        if slot-i*STEP not in data:
            break
        bars.insert(0,data[slot-i*STEP])
    if len(bars)<27 or exits.atr(bars)<=0:
        return
    areas = exits.zones(db,symbol,seen)
    for method,end,side,price,base in signals:
        d = 1 if side=='low' else -1
        extreme = base/(1-d*.0005)
        zone = any(k==('Demand' if d==1 else 'Supply') and lo<=extreme<=hi for k,lo,hi in areas)
        opts = dict(exits.settings(),buffer=.5)
        atr = exits.atr(bars)
        stop = extreme-d*.5*atr
        points = None
        def add(name, stop=stop, status='Open', **extra):
            state = dict(opts,name=name,d=d,side=side,stop=stop,cursor=slot+STEP,**extra)
            if min(stop,price)<=0 or d*(price-stop)<=0:
                status='Vervallen'
            if status=='Open' and context15.hit(side,stop,data[slot]):
                status='SL vóór instap'
            db.execute("INSERT OR IGNORE INTO quality VALUES(?,?,?,?,?,?,?,?,?,NULL)",
                       (symbol,end,side,name,points,zone,slot+STEP,status,json.dumps(state)))
        if method=='A':
            # First observed C3 price. Do not count highs/lows before this scan.
            s = dict(opts,name='A',d=d,stop=stop,cursor=slot+STEP)
            status = advance(s,[slot,price,price,price,price])
            if status=='Open':
                s['hours']=0
                s['cursor']=slot
                s['partial_bar']=True
                if data[slot][3]<=s['target']<=data[slot][2]:
                    status='Grens al geraakt'
            db.execute("INSERT OR IGNORE INTO quality VALUES(?,?,?,?,?,?,?,?,?,NULL)",
                       (symbol,end,side,'A',None,zone,slot,status,json.dumps(s)))
            continue
        try:
            points = score(symbol.split()[-1],bars,side,zone,price,slot)
        except ValueError:
            points = None
        add('Basis B',base)
        add('B kosten',base)
        for factor in (.25,.5,.75,1.):
            add(f'B ATR {factor:.2f}',extreme-d*factor*atr)
        add('C 50%',limit=(bars[-1][2]+bars[-1][3])/2,expiry=slot+4*STEP)
        add('Zone',status='Open' if zone else 'Geen zone')
        add('Score ≥80 + zone',status='Open' if zone and (points or 0)>=80 else 'Selectie')
        add('Halve exit',levels=[[1,.5],[2,.5]])
        add('Drie exits',levels=[[1,.3],[2,.4],[3,.3]])
        for level in (1,1.5):
            add(f'BE {level}R',be=level)
        add('BE structuur',breakout=(max if d==1 else min)(b[2 if d==1 else 3] for b in bars[-27:-3]))
        plan,status = exits.plan('TCT',price,side,base,bars,areas,opts)
        add('TCT',plan.get('stop',stop),status,struct=True,
            bars=bars[-27:] if status=='Open' else [],areas=areas if status=='Open' else [])


def render(db,stamp):
    groups = defaultdict(list)
    counts = defaultdict(int)
    excluded = defaultdict(int)
    paired = defaultdict(dict)
    for symbol,end,side,name,points,zone,status,raw,result in db.execute(
            """SELECT symbol,signal,side,model,score,zone,status,state,result
            FROM quality ORDER BY rowid DESC LIMIT 30000"""):
        counts[name] += 1
        if result is None:
            excluded[status] += 1
            continue
        s = json.loads(raw)
        groups[name].append(s)
        if name in ('A','B ATR 0.50','C 50%'):
            paired[symbol,end,side][name] = s
        if name=='B ATR 0.50':
            hour = datetime.fromtimestamp(end/1000,timezone.utc).hour
            band = ('?' if points is None else next(str(k)+'+' for k in (90,80,70,60,0) if points>=k))
            for key in (symbol.split()[-1], 'Long' if side=='low' else 'Short',
                        'Binnen' if zone else 'Buiten', 'Score '+band, f'UTC {hour//8*8:02}–{hour//8*8+8:02}'):
                groups['↳ '+key].append(s)
    for pair in paired.values():
        if len(pair)==3:
            for name,s in pair.items():
                groups['Gelijk · '+name].append(s)
    def summary(name, group):
        n = len(group)
        results = [net(s,MAX_RATE) for s in group]
        losses = -sum(min(0,r) for r in results)
        followed = [s for s in group if s.get('follow')==20]
        avg = lambda values: f'{sum(values)/n:+.2f}'
        return [name,n, f'{sum(r>0 for r in results)/n:.1%}',
                *[avg(net(s,r) for s in group) for r in RATES],
                f'{sum(max(0,r) for r in results)/losses:.2f}' if losses else '—',
                avg(s['mae'] for s in group),avg(s['mfe'] for s in group),
                f"{sum(s['recovered'] for s in followed)}/{len(followed)}"]
    def table(detail):
        return research.table('Model|N|Win netto|R 0,075%|R 0,1125%|R 0,15%|PF|MAE|MFE|TP na SL',
                              [summary(k,v) for k,v in sorted(groups.items()) if k.startswith('↳')==detail])
    reasons = ' · '.join(f'{escape(k)} {v}' for k,v in sorted(excluded.items()))
    return f"""<section id="quality"><h2>Kwaliteit · 1.9.0</h2>
    <p>Intraday 15m · {sum(counts.values())} modelmetingen (laatste 30.000). Meerdere varianten per signaal.
    Netto winrate en profit factor bij 0,15% retour plus slippage en ingestelde funding. N = gesloten simulaties.</p>
    {paper_stats(db)}
    {table(False)}
    <p>Basis B zonder kostenfilter. Gelijk = alleen dezelfde afgeronde A/B/C-signalen.
    TP na SL = doel alsnog geraakt binnen 20 volledige candles na stop / volledig gevolgd.
    MAE en MFE tonen de hele candle inclusief exit in bruto R.</p>
    <details><summary>B ATR 0,50 per markt, richting, UTC, zone en score</summary>{table(True)}</details>
    <details><summary>Open of buiten resultaat</summary><p>{reasons or 'Nog geen metingen'}</p></details>
    <p>Test vanaf installatie. Score ≥80 vereist een actieve zone. Geen automatische orders.</p></section>"""


def paper_stats(db):
    history = db.execute("""SELECT count(*), coalesce(sum(pnl),0),
        coalesce(sum(entry*risk/abs(entry-stop)),0) FROM paper
        WHERE pnl IS NOT NULL AND entry>0 AND stop<>entry""").fetchone()
    n,gross,volume = history
    comparison = research.table('Retour|Kosten|Na transactiekosten',
        [(f'{r*100:g}%',f'€ {r*volume:.2f}',f'€ {gross-r*volume:+.2f}') for r in RATES])
    total,hits,pending,gaps = db.execute("""SELECT count(*) FILTER(WHERE steps=20),
        count(*) FILTER(WHERE steps=20 AND hit),count(*) FILTER(WHERE steps BETWEEN 0 AND 19),
        count(*) FILTER(WHERE steps=-1) FROM paper_follow""").fetchone()
    return f"""<details><summary>Paper Trading · alle {n} berekenbare trades</summary>
        <p>Herberekening op oorspronkelijke positieomvang zonder extra slippage of funding.
        Het journaal blijft ongewijzigd.</p>{comparison}
        <p>Nieuwe paperstops · TP alsnog bereikt in 20 candles {hits}/{total} · nog bezig {pending}
        · datagat {gaps}</p></details>"""


def follow_paper(db,symbol,slot,data):
    pending = db.execute("""SELECT f.trade,f.steps,f.hit,p.ended,p.target,p.side
        FROM paper_follow f JOIN paper p ON p.id=f.trade
        WHERE p.symbol=? AND f.steps BETWEEN 0 AND 19""",(symbol,)).fetchall()
    for trade,steps,hit,end,target,side in pending:
        for t in range(end+steps*STEP,min(slot,end+20*STEP),STEP):
            if t not in data:
                steps=-1
                break
            hit = hit or (data[t][2]>=target if side=='low' else data[t][3]<=target)
            steps+=1
        db.execute('UPDATE paper_follow SET steps=?,hit=? WHERE trade=?',(steps,hit,trade))
