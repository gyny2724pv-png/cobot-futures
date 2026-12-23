"""Forward-only Intraday B experiment, independent of trials and paper balances."""
import json
from html import escape
import context15
import live

STEP = context15.STEP
MODELS = ('Candle', 'ATR', 'TCT')
RISK = 10.0


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS exit_lab(
      symbol TEXT, c3 INTEGER, side TEXT, model TEXT, seen INTEGER,
      status TEXT, state TEXT, sl_pct REAL, tp_pct REAL, gross REAL, costs REAL, net REAL,
      PRIMARY KEY(symbol,c3,side,model))""")
    db.execute("CREATE INDEX IF NOT EXISTS exit_active ON exit_lab(symbol,status)")
    db.execute("CREATE INDEX IF NOT EXISTS exit_recent ON exit_lab(seen)")


def settings():
    return dict(buffer=live.options.get('atr_percent',50)/100,
                fee=live.options.get('fee_bps',5)/10000,
                slip=live.options.get('slippage_bps',1)/10000,
                funding=live.options.get('funding_bps_hour',0)/10000)


def atr(bars):
    # Simple mean of 14 true ranges, ending at closed C3.
    return sum(max(b[2],a[4])-min(b[3],a[4])
               for a,b in zip(bars[-15:-1],bars[-14:]))/14


def zones(db,symbol,seen):
    return db.execute("""SELECT kind,lo,hi FROM zones WHERE pair=? AND created<=?
        AND id NOT IN (SELECT zone FROM taps WHERE pending=1) ORDER BY id DESC""",
        (symbol,seen)).fetchall()


def plan(model,entry,side,base_stop,closed,areas,opts):
    long = side=='low'
    d = 1 if long else -1
    state = dict(opts,entry=entry,d=d,partial=False,gross=0.,costs=0.)
    stop = base_stop
    first = target = None
    if model!='Candle':
        if len(closed)<15:
            return state,'ATR-data ontbreken'
        value = atr(closed)
        state['atr']=value
        if value<=0:
            return state,'Geen volatiliteit'
        extreme = min(b[3] for b in closed[-3:]) if long else max(b[2] for b in closed[-3:])
        anchor = extreme
        if model=='TCT':
            if len(closed)<27:
                return state,'Range ontbreekt'
            try:
                ctx=context15.context(closed[-27:])
            except ValueError:
                return state,'Vlakke range'
            kind='Demand' if long else 'Supply'
            zone=next(((lo,hi) for k,lo,hi in areas if k==kind and lo<=extreme<=hi),None)
            if not zone:
                return state,'Geen actieve 1H-zone'
            if not (ctx['low']<=entry<ctx['eq'] if long else ctx['eq']<entry<=ctx['high']):
                return state,'Buiten juiste rangehelft'
            pivot=ctx['pl' if long else 'ph']
            anchors=[extreme,zone[0 if long else 1]]
            if pivot:
                anchors.append(pivot[1])
            anchor=(min if long else max)(anchors)
            # Do not project through an intervening opposite zone.
            if any(k!=kind and lo<=entry<=hi for k,lo,hi in areas):
                return state,'In tegenzone'
            levels=[ctx['high' if long else 'low']]
            levels.extend(lo if long else hi for k,lo,hi in areas if k!=kind)
            target=min((v for v in levels if d*(v-entry)>0),key=lambda v:abs(v-entry))
            first=ctx['eq']
        stop=anchor-d*opts['buffer']*value
    distance=d*(entry-stop)
    if target is None:
        target=entry+2*d*distance
    state.update(stop=stop,tp=target)
    if distance<=0 or min(stop,target)<=0:
        return state,'Ongeldige niveaus'
    rr=d*(target-entry)/distance
    if model=='TCT' and rr<2-1e-10:
        return state,'Doel onder 2R'
    if first is not None and d*(first-entry)>0 and d*(target-first)>0:
        if (d*(first-entry)/distance+rr)/2>=2:
            state['tp1']=first
            rr=(d*(first-entry)/distance+rr)/2
    rate=opts['fee']+opts['slip']
    qty=RISK/(distance+rate*(entry+stop))
    state.update(qty=qty,rr=rr,costs=qty*entry*rate)
    return state,'Open'


def fill(s,price,fraction,elapsed):
    amount=s['qty']*fraction
    s['gross']+=amount*s['d']*(price-s['entry'])
    s['costs']+=amount*(price*(s['fee']+s['slip'])+
                        s['entry']*s['funding']*elapsed/3600000)
    s['exit']=price


def advance(s,bar,seen,step=STEP):
    t,o,h,l,c=bar
    d=s['d']
    first=seen//step*step==t
    size=.5 if s['partial'] else 1.
    elapsed=t+step-seen
    if not first and d*(o-s['stop'])<=0:
        fill(s,o,size,t-seen)
        return 'SL'
    if not first and 'tp1' in s and not s['partial'] and d*(o-s['tp1'])>=0:
        fill(s,s['tp1'],.5,t-seen)
        s['partial']=True
        size=.5
    if not first and d*(o-s['tp'])>=0:
        fill(s,s['tp'],size,t-seen)
        return 'TP'
    bad,good=(l,h) if d==1 else (h,l)
    sl=d*(bad-s['stop'])<=0
    tp=d*(good-s['tp'])>=0
    half='tp1' in s and not s['partial'] and d*(good-s['tp1'])>=0
    if sl and (tp or half):
        return 'Volgorde onbekend'
    if sl:
        fill(s,s['stop'],size,elapsed)
        return 'SL'
    if half:
        fill(s,s['tp1'],.5,elapsed)
        s['partial']=True
        size=.5
    if tp:
        fill(s,s['tp'],size,elapsed)
        return 'TP'
    if t>=(seen//step+11)*step:
        fill(s,c,size,elapsed)
        return 'Tijd'
    return 'Open'


def observe(db,symbol,rows,seen,allow):
    slot=seen//STEP*STEP
    bars={}
    for b in rows:
        try:
            bar=context15.candle(b)
            bars[bar[0]]=bar
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    if not bars or max(bars)<slot-STEP:
        return
    for rid,start,raw in db.execute("""SELECT rowid,seen,state FROM exit_lab
            WHERE symbol=? AND status='Open'""",(symbol,)).fetchall():
        s=json.loads(raw)
        if s['cursor']>=slot:
            continue
        for t in range(s['cursor'],slot,STEP):
            status=advance(s,bars[t],start) if t in bars else 'Datagat'
            s['cursor']=t+STEP
            if status!='Open':
                break
        result=(None,None,None)
        if status in ('TP','SL','Tijd'):
            result=(s['gross'],s['costs'],s['gross']-s['costs'])
        db.execute('UPDATE exit_lab SET status=?,state=?,gross=?,costs=?,net=? WHERE rowid=?',
                   (status,json.dumps(s),*result,rid))
    if not allow or slot not in bars:
        return
    signals=db.execute("""SELECT side,entry,stop FROM trials WHERE symbol=? AND c3=?
        AND method='B' AND outcome='Open' AND seen=?""",(symbol,slot,seen)).fetchall()
    if not signals:
        return
    closed=[]
    for i in range(1,28):
        if slot-i*STEP not in bars:
            break
        closed.insert(0,bars[slot-i*STEP])
    areas=zones(db,symbol,seen)
    for side,entry,stop in signals:
        for model in MODELS:
            s,status=plan(model,entry,side,stop,closed,areas,settings())
            s['cursor']=slot
            if status=='Open':
                low,high=bars[slot][3],bars[slot][2]
                if not low<=entry<=high:
                    status='Datagat'
                elif any(low<=v<=high for v in [s['stop'],s.get('tp1',s['tp'])]):
                    status='Grens al geraakt'
            sl_pct=tp_pct=None
            if status=='Open':
                sl_pct=100*abs(entry-s['stop'])/entry
                tp_pct=100*abs(entry-s['tp'])/entry
            db.execute("""INSERT OR IGNORE INTO exit_lab
                (symbol,c3,side,model,seen,status,state,sl_pct,tp_pct) VALUES(?,?,?,?,?,?,?,?,?)""",
                (symbol,slot,side,model,seen,status,json.dumps(s),sl_pct,tp_pct))


def render(db,stamp):
    def table(headers,body):
        head=''.join(f'<th>{v}</th>' for v in headers.split('|'))
        rows=''.join('<tr>'+''.join(f'<td>{escape(str(v))}</td>' for v in row)+'</tr>' for row in body)
        return f'<div style="overflow:auto"><table><tr>{head}</tr>{rows}</table></div>'
    summary=[]
    for name in MODELS:
        n,opened,done,wins,gross,costs,net,avg=db.execute("""SELECT count(*),
            count(CASE WHEN status='Open' THEN 1 END),count(net),count(CASE WHEN net>0 THEN 1 END),
            sum(gross),sum(costs),sum(net),avg(net) FROM exit_lab WHERE model=?""",(name,)).fetchone()
        summary.append([name,opened,done,n-done-opened,f'{wins/done:.1%}' if done else '—',
                        *[f'{x:.2f}' if x is not None else '—' for x in (gross,costs,net)],
                        f'{avg/RISK:+.3f}' if done else '—'])
    overview=table('Model|Open|Gesloten|Uitgesloten|Winst %|Bruto €|Kosten €|Netto €|Gem. netto R',summary)
    pairs=[]
    for size in (2,3):
        compared=db.execute("""WITH matched AS (
                SELECT symbol,c3,side FROM exit_lab WHERE net IS NOT NULL
                AND (?=3 OR model!='TCT') GROUP BY symbol,c3,side HAVING count(*)=?)
            SELECT model,count(*),avg(sl_pct),avg(tp_pct),avg(costs),avg(net)
            FROM exit_lab JOIN matched USING(symbol,c3,side)
            WHERE (?=3 OR model!='TCT') GROUP BY model""",(size,size,size))
        values={r[0]:r[1:] for r in compared}
        for name in MODELS[:size]:
            n,sl,tp,cost,r=values.get(name,(0,None,None,None,None))
            pairs.append(['Candle + ATR' if size==2 else 'Alle drie',n,name,
                          *[f'{x:.3f}%' if n else '—' for x in (sl,tp)],
                          f'€ {cost:.2f}' if n else '—',f'{r/RISK:+.3f} R' if n else '—'])
    matched=table('Zelfde setups|Aantal|Model|Afstand SL|Afstand einddoel|Kosten|Netto R',pairs)
    reasons=table('Model|Reden uitsluiting|Aantal',db.execute("""SELECT model,status,count(*)
        FROM exit_lab WHERE net IS NULL AND status!='Open' GROUP BY model,status ORDER BY count(*) DESC"""))
    log=[]
    for t,symbol,side,model,status,raw,net in db.execute("""SELECT seen,symbol,side,model,status,state,net
            FROM exit_lab ORDER BY seen DESC,rowid DESC LIMIT 60"""):
        s=json.loads(raw)
        def fmt(key):
            return f'{s[key]:.8g}' if key in s else '—'
        log.append([stamp(t),symbol.split()[-1],'Long' if side=='low' else 'Short',model,
                    'EQ geraakt · open' if status=='Open' and s.get('partial') else status,
                    fmt('entry'),fmt('stop'),fmt('tp1'),fmt('tp'),fmt('atr'),
                    f"{s['rr']:.2f}" if 'rr' in s else '—',
                    f"{s['qty']*s['entry']:.2f}" if 'qty' in s else '—',
                    'Ja' if s['partial'] else '—',fmt('exit'),
                    f'{net:+.2f}' if net is not None else '—',
                    '/'.join(f"{s[k]*10000:g}" for k in ('fee','slip','funding')),
                    f"{s['buffer']:.2f}"])
    history=table('Scan|Markt|Richting|Model|Status|Entry|SL|EQ ½|Doel|ATR14|Bruto RR|Omvang €|½ uit|Laatste exit|Netto €|Kosten bp¹|ATR ×',log)
    o=settings()
    return f"""<section id="exitlab"><div class="bar"><strong>SL/TP · drie modellen</strong>
    <em>SIMULATIE</em><a href="./#exitlab">Vernieuwen</a></div>
    <p>Intraday B · nieuwe metingen vanaf 1.7 · € 10 risico per model · geen effect op je paperrekening</p>
    <h3>Vergelijkbare resultaten</h3>{matched}
    <small>Alleen dezelfde markt, richting en C3 met een einde voor elk vergeleken model. Afstanden vanaf de instap, kosten en netto R zijn gemiddelden. Een streepje betekent dat er nog geen vergelijkbare uitkomst is.</small>
    <h3>Alle metingen per model</h3>{overview}
    <small>De selecties verschillen. Kijk voor een onderlinge vergelijking naar de bovenste tabel. 1R = € 10.</small>
    <details><summary>Regels en kosten</summary>
    <p>Candle gebruikt het patroon met 0,05% marge. ATR gebruikt het patroon met {o['buffer']:.2f} × ATR14.
    Beide mikken op 2R bruto op basis van koersafstand. TCT vereist een actieve 1H-zone en de juiste rangehelft.
    De stop ligt voorbij patroon, zone en laatste bevestigde swing met dezelfde ATR-buffer.
    Doel is de rangegrens of een eerdere tegenzone. Halve exit op EQ alleen als het gewogen doel minstens 2R bruto blijft.</p>
    <p>Instap bij eerste geldige B-waarneming na C3. Maximaal 12 kwartiercandles inclusief instap.
    Onbekende volgorde en ontbrekende candles tellen niet mee. De stop blijft na EQ gelijk.</p>
    <p>¹ Basispunten voor nieuwe metingen · fee {o['fee']*10000:g} en slippage {o['slip']*10000:g} per uitvoering,
    funding {o['funding']*10000:g} per uur. 1 bp = 0,01%. Instelbaar in de appconfiguratie.
    Kosten zijn schattingen. Eerdere metingen behouden hun instellingen en blijven in de totalen.</p></details>
    <p>Voor TCT moet een bijpassende Intraday-zone zijn goedgekeurd. Voorgestelde en gepauzeerde zones tellen niet mee.</p>
    <details><summary>Waarom vielen setups af?</summary>{reasons}</details>
    <details><summary>Laatste 60 modelmetingen</summary>{history}</details></section>"""
