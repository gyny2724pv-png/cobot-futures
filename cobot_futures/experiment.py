"""Forward-only paper observations. Never writes to the order or approval flows."""
from html import escape
import scanner

def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS trials(
      symbol TEXT, method TEXT, c3 INTEGER, side TEXT, shape TEXT, seen INTEGER,
      zone TEXT, entry REAL, stop REAL, target REAL, cursor INTEGER,
      outcome TEXT DEFAULT 'Open', result REAL, confirmation TEXT DEFAULT '',
      PRIMARY KEY(symbol,method,c3,side))""")
    db.execute('CREATE INDEX IF NOT EXISTS running ON trials(outcome,symbol)')

def shapes(rows, end, step):
    for t, field, label, values, _ in scanner.bojan(rows,end,step):
        name=label.split(' · ')[0]
        if t==end and name in ('Links','Midden','Rechts'):
            yield field,name,(min if field=='low' else max)(values)

def settle(db,symbol,bars,slot,step):
    active=db.execute("""SELECT rowid,entry,stop,target,cursor,seen FROM trials
                         WHERE symbol=? AND outcome='Open'""",(symbol,)).fetchall()
    for rid,entry,stop,target,start,seen in active:
        state,r='Open',None
        direction=1 if entry>stop else -1
        limit=seen//step*step+12*step
        for t in range(start,min(slot,limit),step):
            if t not in bars:
                state='Datagat'
                break
            o,h,l,c=bars[t]
            first=t==seen//step*step
            # Initial extremes at entry are strictly between both boundaries.
            # An earlier open cannot fill a position created later in the bar.
            if not first and direction*(o-stop)<=0:
                state,r='SL',(o-entry)/(entry-stop)
                break
            if not first and direction*(o-target)>=0:
                state,r='TP',2
                break
            sl,tp=(l<=stop,h>=target) if direction==1 else (h>=stop,l<=target)
            if sl and tp:
                state='Volgorde onbekend'
                break
            if sl or tp:
                state,r=('SL',-1) if sl else ('TP',2)
                break
            if t+step==limit:
                state,r='Tijdslimiet',(c-entry)/(entry-stop)
        db.execute('UPDATE trials SET cursor=?,outcome=?,result=? WHERE rowid=?',
                   (slot,state,r,rid))

def observe(db,symbol,rows,seen,step,match,allow=True):
    slot=seen//step*step
    bars={}
    valid=[]
    for b in rows:
        t=int(b['time'])
        o,h,l,c=(float(b[k]) for k in ('open','high','low','close'))
        if t<=slot and 0<l<=min(o,c)<=max(o,c)<=h<1e10:
            bars[t]=(o,h,l,c)
            valid.append(b)
    if not bars or max(bars)<slot-step:
        return
    settle(db,symbol,bars,slot,step)
    for rid,end,field in db.execute("""SELECT rowid,c3,side FROM trials WHERE symbol=?
            AND method='A' AND confirmation='' AND c3<=?""",(symbol,slot)).fetchall():
        status='Onbekend'
        if all(end-i*step in bars for i in (1,2,3)):
            status='Verdwenen'
            for f,name,_ in shapes(valid,end,step):
                if f==field:
                    status='Bevestigd · '+name
        db.execute('UPDATE trials SET confirmation=? WHERE rowid=?',(status,rid))
    if not allow or slot not in bars:
        return
    _,high,low,entry=bars[slot]
    for method,end in [('A',slot+step),('B',slot)]:
        for field,name,extreme in shapes(valid,end,step):
            sign=1 if field=='low' else -1
            zone=match(db,symbol,'Demand' if sign==1 else 'Supply',extreme,seen)
            stop=extreme*(1-sign*0.0005)
            risk=sign*(entry-stop)
            target=entry+sign*2*risk
            if risk<=0 or target<=0:
                continue
            # Avoid crediting touches from before the sample.
            clean=(low>stop and high<target) if sign==1 else (high<stop and low>target)
            db.execute("""INSERT OR IGNORE INTO trials
              (symbol,method,c3,side,shape,seen,zone,entry,stop,target,cursor,outcome)
              VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
              (symbol,method,end,field,name,seen,zone,entry,stop,target,slot,
               'Open' if clean else 'Grens al geraakt'))

def render(db,stamp):
    rows=[]
    for profile,m,zone,n,opened,tp,sl,timeout,valid,total,avg in db.execute("""
        SELECT substr(symbol,1,instr(symbol,' ')-1),method,zone!='',count(*),
        sum(outcome='Open'),sum(outcome='TP'),sum(outcome='SL'),
        sum(outcome='Tijdslimiet'),count(result),sum(result),avg(result)
        FROM trials GROUP BY 1,2,3 ORDER BY 1,3 DESC,2"""):
        values=[profile,m,'Binnen' if zone else 'Buiten',n,opened,tp,sl,timeout,
                n-opened-valid,f'{total:+.2f}' if valid else '–',f'{avg:+.2f}' if valid else '–']
        rows.append('<tr>'+''.join(f'<td>{x}</td>' for x in values)+'</tr>')
    yes,no,pending,unknown=db.execute("""SELECT count(*) FILTER(WHERE confirmation LIKE 'Bevestigd%'),
        count(*) FILTER(WHERE confirmation='Verdwenen'),count(*) FILTER(WHERE confirmation=''),
        count(*) FILTER(WHERE confirmation='Onbekend') FROM trials WHERE method='A'""").fetchone()
    pairs,early,late=db.execute("""SELECT count(*),avg(a.result),avg(b.result)
        FROM trials a JOIN trials b USING(symbol,c3,side)
        WHERE a.method='A' AND b.method='B' AND a.result IS NOT NULL AND b.result IS NOT NULL""").fetchone()
    paired=(f'{pairs} afgeronde paren · gemiddeld A {early:+.2f} R · B {late:+.2f} R'
            if pairs else 'Nog geen afgeronde paren')
    history=[]
    for sym,m,end,field,name,seen,z,e,s,t,state,r,confirm in db.execute(
        'SELECT symbol,method,c3,side,shape,seen,zone,entry,stop,target,outcome,result,confirmation FROM trials ORDER BY seen DESC,rowid DESC LIMIT 50'):
        value='' if r is None else f' · {r:+.2f} R'
        history.append(f'<p><strong>{m} · {escape(sym)} · {field} {name}</strong> · {state}{value}<br>'
          f'{stamp(seen)} · C3 sluit {stamp(end)} · {escape(z or "Buiten actieve zone")} · {confirm}<br>'
          f'Entry {e:.8g} · Stop {s:.8g} · Doel {t:.8g}</p>')
    table='<table><tr>'+''.join(f'<th>{x}</th>' for x in
        ['Profiel','Methode','Zone','Aantal','Open','TP','SL','Tijd','Uitgesloten','Totaal R','Gem. R'])+'</tr>'+''.join(rows)+'</table>'
    return f"""<section id="analyse"><h1>Bojan · A/B-analyse</h1>
    <p>A tijdens C3 · B na sluiting C3 · Simulatie vanaf installatie · Vernieuw voor nieuwe data</p>
    <strong>A bij sluiting</strong> · {yes} bevestigd in dezelfde richting · {no} verdwenen · {pending} in afwachting · {unknown} onbekend
    <div style="overflow:auto">{table if rows else 'Wachten op eerste patroon'}</div>
    <p>Zelfde markt, profiel, C3 en richting · {paired}</p>
    <small>Bruto R zonder kosten, funding of slippage. Alleen afgeronde, eenduidige metingen tellen mee.
    De groepen kunnen verschillende patronen bevatten.</small>
    <details><summary>Meetregels en laatste 50 metingen</summary>
    Eerste scanprijs per methode, richting en C3. Stop 0,05% voorbij het uiterste van C1–C3.
    Doel 2R. Afrekening op gesloten candles, uiterlijk bij het slot van de twaalfde inclusief de instapcandle.
    Bij datagaten, eerder geraakte grenzen of onduidelijke volgorde volgt uitsluiting.
    Zone op het meetmoment. Bevestiging betekent dat dezelfde richting bij sluiting herkenbaar bleef.
    {''.join(history)}</details></section>"""
