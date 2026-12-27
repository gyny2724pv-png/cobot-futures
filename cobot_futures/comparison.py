"""Forward-only comparison, independent of the approval and paper flows."""
import json
import experiment
import research
import tct
import wyckoff

RATES = (.00075,.001125,.0015)
MODELS = ('M1','M2','Bojan B','Wyckoff D')
DAY = 86400000


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS comparison(
        symbol TEXT, model TEXT, signal INTEGER, direction INTEGER, seen INTEGER,
        start INTEGER, distance REAL, detail TEXT, status TEXT DEFAULT 'Open',
        entry REAL, ended INTEGER, gross_r REAL, notional_r REAL,
        PRIMARY KEY(symbol,signal,model,direction))""")
    db.execute("CREATE INDEX IF NOT EXISTS comparison_open ON comparison(symbol) WHERE status='Open'")


def signals(rows, bars, slot, step):
    for model,d,stop,info in tct.detect(bars,step):
        yield model,d,[*info,stop]
    for field,shape,_ in experiment.shapes(rows,slot,step):
        yield 'Bojan B',1 if field=='low' else -1,[shape]
    wy = wyckoff.analyze(bars,'15m' if step==900000 else '1h',slot)
    for _,event,price,known,_ in wy.get('events',[]):
        if known==slot-step and event in ('SOS','SOW'):
            yield 'Wyckoff D',1 if event=='SOS' else -1,[event,price]


def outcome(data,start,slot,step,d,risk):
    # Replay at most 12 closed bars. A missing bar never implies a win.
    for t in range(start,min(start+12*step,slot),step):
        if t not in data:
            return 'Datagat',None,t,None,None
        _,o,h,l,c=data[t]
        if t==start:
            entry=o
            if min(entry-d*risk,entry+2*d*risk)<=0:
                return 'Ongeldig',o,t,None,None
        gap=d*(o-entry)/risk
        if gap<=-1:
            state,r='SL',gap
        elif gap>=2:
            state,r='TP',2
        elif d*((l if d==1 else h)-entry)<=-risk:
            state,r='SL',-1
        elif d*((h if d==1 else l)-entry)>=2*risk:
            state,r='TP',2
        elif t==start+11*step:
            state,r='Tijd',d*(c-entry)/risk
        else:
            continue
        return state,entry,t+step,r,entry/risk


def observe(db,symbol,rows,seen,step,allow):
    slot=seen//step*step
    data={}
    for row in rows:
        t=int(row['time'])
        if t>=slot or t%step:
            continue
        o,h,l,c=(float(row[k]) for k in ('open','high','low','close'))
        if t in data:
            return
        if 0<l<=min(o,c)<=max(o,c)<=h<1e10:
            data[t]=(t,o,h,l,c)
    if slot-step not in data:
        return
    active=db.execute("""SELECT rowid,start,direction,distance FROM comparison
        WHERE symbol=? AND status='Open' AND start<?""",(symbol,slot)).fetchall()
    for rid,start,d,risk in active:
        result=outcome(data,start,slot,step,d,risk)
        if result:
            db.execute("""UPDATE comparison SET status=?,entry=?,ended=?,gross_r=?,notional_r=?
                       WHERE rowid=?""",(*result,rid))
    if not allow or db.execute("SELECT 1 FROM comparison WHERE symbol=? AND signal=?",
                               (symbol,slot)).fetchone():
        return
    bars=sorted(data.values())[-96:]
    if len(bars)<15 or bars[0][0]!=slot-len(bars)*step:
        return
    risk=sum(max(b[2],a[4])-min(b[3],a[4]) for a,b in zip(bars[-15:],bars[-14:]))/14
    if risk<=0:
        return
    closed=[dict(time=t,open=o,high=h,low=l,close=c) for t,o,h,l,c in bars]
    for model,d,info in signals(closed,bars,slot,step):
        db.execute("""INSERT OR IGNORE INTO comparison
            (symbol,model,signal,direction,seen,start,distance,detail) VALUES(?,?,?,?,?,?,?,?)""",
            (symbol,model,slot,d,seen,slot+step,risk,json.dumps(info)))


def render(db,stamp):
    html=['''<section id="comparison"><h2>TCT · methoden vergelijken</h2>
    <p>Afzonderlijke simulatie vanaf 1.8.5 · <a href="./vergelijking.csv" download>CSV</a></p>
    <p>Start op de eerste nieuwe candle na waarneming. Stop 1 ATR (14, eenvoudig gemiddelde),
    doel 2R, maximaal 12 candles. Kosten per volledige trade over de openingswaarde.
    Geen extra funding of slippage. Winst betekent netto boven nul.</p>
    <small>Richtlijn per methode en profiel ≥100 afgerond verspreid over ≥30 UTC-dagen.
    Verschillende signalen kunnen overlappen. Dit is geen statistisch bewijs.</small>''']
    for profile in ('Intraday','Swing'):
        stats={}
        for rate in RATES:
            for model,n,days,opened,excluded,gross,win,net in db.execute("""
                SELECT model,count(gross_r),count(DISTINCT CASE WHEN gross_r IS NOT NULL THEN start/? END),
                sum(status='Open'),sum(status IN ('Datagat','Ongeldig')),avg(gross_r),
                avg(gross_r-?*notional_r>0),avg(gross_r-?*notional_r)
                FROM comparison WHERE symbol LIKE ? GROUP BY model""",(DAY,rate,rate,profile+' %')):
                stats[model,rate]=(n,days,opened,excluded,gross,win,net)
        ready=all(stats.get((model,RATES[0]),(0,0))[0]>=100 and
                  stats[model,RATES[0]][1]>=30 for model in MODELS)
        rows=[]
        for model in MODELS:
            for rate in RATES:
                n,days,opened,excluded,gross,win,net=stats.get((model,rate),(0,0,0,0,None,None,None))
                rows.append([model,f'{rate*100:g}%',n,days,opened,excluded,
                    f'{gross:+.3f}' if n else '—',f'{win:.1%}' if n else '—',
                    f'{net:+.3f}' if n else '—','Beoordelen' if n>=100 and days>=30 else 'Verzamelen'])
        html.extend([f'<h3>{profile}</h3>',research.table(
            'Methode|Kosten|N|Dagen|Open|Uitgesloten|Bruto R gem.|Winst|Netto R gem.|Status',rows)])
        if ready:
            html.append('<h4>Gemiddelde netto R per signaal · hoog naar laag</h4>')
            for rate in RATES:
                ranking=sorted(MODELS,key=lambda m: stats[m,rate][-1],reverse=True)
                scores=' · '.join(f'{m} {stats[m,rate][-1]:+.3f} R' for m in ranking)
                html.append(f'<p>{rate*100:g}% — {scores}</p>')
        else:
            html.append('<p>Meer metingen nodig voor een gezamenlijke rangschikking.</p>')
    recent=[(stamp(t),s,m,'Long' if d==1 else 'Short',state)
            for t,s,m,d,state in db.execute("""SELECT signal,symbol,model,direction,status
            FROM comparison WHERE model IN ('M1','M2') ORDER BY signal DESC LIMIT 20""")]
    html.extend(['<h3>Laatste TCT-signalen</h3>',research.table('Slot|Markt|Model|Richting|Status',recent)
                 if recent else 'Nog geen bevestigde TCT-signalen.','</section>'])
    return ''.join(html)
