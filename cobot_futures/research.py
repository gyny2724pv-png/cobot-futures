"""Forward simulations only. Never approve a zone or place a trade."""
import csv
import io
import json
from html import escape
import context15
import exits
import wyckoff
import scanner

VERSION = '1.8.1'  # Keep the existing experiment cohort across dashboard-only updates.
VARIANTS = [('Candle',0,2), ('ATR',0,2), ('TCT actief',0,2), ('TCT auto',0,2)]
for minimum, reward in [(0.75,2),(1,2),(1,3),(1.5,3)]:
    for mode in ('Filter','Verruim'):
        VARIANTS.append((f'{mode} {minimum:g}% {reward}R',minimum,reward))


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS research(
        version TEXT,symbol TEXT,c3 INTEGER,side TEXT,method TEXT,model TEXT,
        seen INTEGER,context TEXT,confluence TEXT,zone TEXT,status TEXT,
        entry REAL,stop REAL,target REAL,state TEXT,gross REAL,costs REAL,net REAL,ended INTEGER,
        PRIMARY KEY(version,symbol,c3,side,method,model))""")
    db.execute("CREATE INDEX IF NOT EXISTS research_live ON research(symbol,status)")
    db.execute("CREATE INDEX IF NOT EXISTS research_pending ON research(status) WHERE status='Open'")
    db.execute("""CREATE TABLE IF NOT EXISTS follow(
        version TEXT,pair TEXT,tf TEXT,event TEXT,direction INTEGER,detected INTEGER,
        price REAL,horizon INTEGER,status TEXT,move REAL,mfe REAL,mae REAL,
        PRIMARY KEY(version,pair,tf,event,detected,horizon))""")
    db.execute("CREATE INDEX IF NOT EXISTS follow_live ON follow(pair,tf,status)")


def events(db,charts,end):
    for pair,frames in charts.items():
        for tf,rows in frames.items():
            step=wyckoff.STEPS[tf]
            close=end//step*step
            bars={r[0]:r for r in rows if r[0]<close}
            detail=wyckoff.snapshot.get(pair,{}).get(tf,{})
            if detail.get('close')==close and close-step in bars:
                for _,label,_,known,_ in detail.get('events',[]):
                    if known+step!=close:
                        continue
                    d=1 if detail['side']=='Accumulatie' else -1
                    for n in (4,8,12,24):
                        db.execute("""INSERT OR IGNORE INTO follow VALUES
                            (?,?,?,?,?,?,?,?,'Open',NULL,NULL,NULL)""",
                            (VERSION,pair,tf,label,d,close,bars[known][4],n))
            pending=db.execute("""SELECT rowid,detected,price,direction,horizon FROM follow
                WHERE pair=? AND tf=? AND status='Open' AND detected+horizon*?<=?""",
                (pair,tf,step,close)).fetchall()
            for rid,start,p,d,n in pending:
                future=[bars.get(start+i*step) for i in range(n)]
                if None in future:
                    db.execute("UPDATE follow SET status='Datagat' WHERE rowid=?",(rid,))
                    continue
                moves=[100*d*(v/p-1) for b in future for v in b[2:4]]
                db.execute("""UPDATE follow SET status='Klaar',move=?,mfe=?,mae=? WHERE rowid=?""",
                           (100*d*(future[-1][4]/p-1),max(0,max(moves)),min(0,min(moves)),rid))


def context(symbol,seen,side):
    snapshot=wyckoff.snapshot.get(symbol.split()[1],{})
    labels=[]
    signs=[]
    for tf in ('4h','1h','15m'):
        item=snapshot.get(tf,{})
        step=wyckoff.STEPS[tf]
        frames=scanner.analysis_frames.get(symbol.split()[1],{})
        cutoff=seen//step*step
        if item.get('close')!=cutoff and tf in frames:
            rows=frames[tf]
            if rows and rows[-1][0]+step==cutoff:
                item=dict(wyckoff.analyze(rows,tf,seen),close=cutoff)
        if item.get('close')!=cutoff:
            labels.append(tf+' ?')
        elif 'phase' not in item:
            labels.append(tf+' —')
        else:
            labels.append(tf+' '+item['side']+' '+item['phase'])
            if item['phase'] in ('C','D','E'):
                signs.append((item['side']=='Accumulatie')==(side=='low'))
    group=('Gemengd' if False in signs and True in signs else 'Mee' if True in signs
           else 'Tegen' if signs else 'Onbekend' if any('?' in v for v in labels) else 'Geen C–E')
    return ' / '.join(labels),group


def variant(name,minimum,reward,entry,side,stop,bars,areas,opts):
    base='TCT' if name.startswith('TCT') else 'Candle' if name=='Candle' else 'ATR'
    s,status=exits.plan(base,entry,side,stop,bars,areas,opts)
    if status!='Open' or not minimum:
        return s,status
    distance=abs(entry-s['stop'])
    if distance<entry*minimum/100:
        if name.startswith('Filter'):
            return s,'SL te krap'
        distance=entry*minimum/100
    d=s['d']
    sl=entry-d*distance
    tp=entry+d*reward*distance
    if min(sl,tp)<=0:
        return s,'Ongeldige niveaus'
    rate=s['fee']+s['slip']
    qty=exits.RISK/(distance+rate*(entry+sl))
    s.update(stop=sl,tp=tp,rr=reward,qty=qty,costs=qty*entry*rate)
    return s,status


def observe(db,symbol,rows,seen,step,allow):
    slot=seen//step*step
    bars={}
    for b in rows:
        try:
            r=context15.candle(b)
            bars[r[0]]=r
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    if not bars or max(bars)<slot-step:
        return
    pending=db.execute("""SELECT rowid,seen,state FROM research
        WHERE symbol=? AND status='Open'""",(symbol,)).fetchall()
    for rid,start,raw in pending:
        s=json.loads(raw)
        if s['cursor']>=slot:
            continue
        for t in range(s['cursor'],slot,step):
            status=exits.advance(s,bars[t],start,step) if t in bars else 'Datagat'
            s['cursor']=t+step
            if status!='Open':
                break
        result=(None,None,None)
        if status in ('TP','SL','Tijd'):
            result=(s['gross'],s['costs'],s['gross']-s['costs'])
        db.execute("""UPDATE research SET status=?,state=?,gross=?,costs=?,net=?,ended=? WHERE rowid=?""",
                   (status,json.dumps(s),*result,None if status=='Open' else t+step,rid))
    if not allow or slot not in bars:
        return
    signals=db.execute("""SELECT method,c3,side,entry,stop FROM trials
        WHERE symbol=? AND c3 IN (?,?) AND seen=?""",(symbol,slot,slot+step,seen)).fetchall()
    if not signals:
        return
    active=exits.zones(db,symbol,seen)
    auto=active+[(k.split()[0],lo,hi) for k,lo,hi in db.execute(
        """SELECT kind,lo,hi FROM proposals WHERE pair=? AND state='Open'
           AND breakout+?<=? ORDER BY breakout DESC""",(symbol,4*step,seen))]
    for method,end,side,entry,stop in signals:
        # Only the observed part of C3 is available to A. B uses the final candle.
        history=[]
        for i in range(1,28):
            if end-i*step not in bars:
                break
            history.insert(0,bars[end-i*step])
        ctx,group=context(symbol,seen,side)
        kind='Demand' if side=='low' else 'Supply'
        extreme=stop/(.9995 if side=='low' else 1.0005)
        zone=next((label for label,areas in [('Actief',active),('Voorstel',auto)]
                   if any(k==kind and lo-1e-10<=extreme<=hi+1e-10 for k,lo,hi in areas)),'Buiten')
        for name,minimum,reward in VARIANTS:
            s,status=variant(name,minimum,reward,entry,side,stop,history,
                             auto if name=='TCT auto' else active,exits.settings())
            s['cursor']=slot
            if status=='Open':
                low,high=bars[slot][3],bars[slot][2]
                if not low<=entry<=high:
                    status='Datagat'
                elif any(low<=v<=high for v in (s['stop'],s.get('tp1',s['tp']))):
                    status='Grens al geraakt'
            db.execute("""INSERT OR IGNORE INTO research VALUES
                (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL,NULL)""",
                (VERSION,symbol,end,side,method,name,seen,ctx,group,zone,status,
                 entry,s.get('stop'),s.get('tp'),json.dumps(s)))


EXPORTS={'vergelijking':'comparison','onderzoek':'research','wyckoff':'follow','bojan':'trials','lab':'exit_lab',
         'paper':'paper','paperkosten':'paper_cost'}


def export(db,key):
    cursor=db.execute('SELECT * FROM '+EXPORTS[key])
    out=io.StringIO()
    writer=csv.writer(out,delimiter=';')
    writer.writerow([c[0] for c in cursor.description])
    yield out.getvalue().encode('utf-8-sig')
    while rows:=cursor.fetchmany(256):
        out.seek(0)
        out.truncate()
        for row in rows:
            writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@'))
                             else v for v in row])
        yield out.getvalue().encode()


def table(headers,rows):
    head=''.join('<th>'+v+'</th>' for v in headers.split('|'))
    body=''.join('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>' for row in rows)
    return ('<div style="overflow:auto"><table><tr>'+head+'</tr>'+body+'</table></div>'
            if body else '<p>Nog geen afgeronde metingen.</p>')


def render(db,stamp):
    start=db.execute('SELECT min(seen) FROM research').fetchone()[0]
    links=' · '.join(f'<a href="./{k}.csv" download>{k}</a>' for k in EXPORTS)
    def summary(fields,header,condition='1'):
        rows=db.execute(f"""SELECT {fields},count(*),avg(net>0),avg(abs(entry-stop)/entry),
            avg(abs(target-entry)/entry),avg(costs),avg(net)/10,
            sum(max(net,0))/nullif(-sum(min(net,0)),0)
            FROM research r WHERE net IS NOT NULL AND {condition} GROUP BY {fields}""")
        return table(header+'|N|Winst|SL|TP|Kosten|Netto R|Profit factor',
                     [(*keys,f'{win:.1%}',f'{sl:.3%}',f'{tp:.3%}',f'€ {cost:.2f}',f'{net:+.3f}',
                       '—' if pf is None else f'{pf:.2f}') for *keys,win,sl,tp,cost,net,pf in rows])
    profile="substr(symbol,1,instr(symbol,' ')-1)"
    fields=profile+',model,method'
    paired=summary(fields,'Profiel|Model|Methode',"""EXISTS(
        SELECT 1 FROM research b WHERE b.version=r.version AND b.symbol=r.symbol AND b.c3=r.c3
        AND b.side=r.side AND b.model=r.model AND b.method=CASE r.method WHEN 'A' THEN 'B' ELSE 'A' END
        AND b.net IS NOT NULL)""")
    comparison=table('Profiel|Methode|Model|N|Winst model|Winst Candle|R model|R Candle|Verschil R',
        [(profile_name,method,model,n,f'{w:.1%}',f'{base_w:.1%}',f'{r:+.3f}',f'{base:+.3f}',f'{r-base:+.3f}')
         for profile_name,method,model,n,w,base_w,r,base in db.execute("""SELECT
         substr(r.symbol,1,instr(r.symbol,' ')-1),r.method,r.model,count(*),
         avg(r.net>0),avg(b.net>0),avg(r.net)/10,avg(b.net)/10
         FROM research r JOIN research b USING(version,symbol,c3,side,method)
         WHERE r.model!='Candle' AND b.model='Candle' AND r.net IS NOT NULL AND b.net IS NOT NULL
         GROUP BY 1,2,3""")])
    vanished=table('Profiel|Model|A bij sluiting|N|Netto R',
        [(pf,m,status,n,f'{r:+.3f}') for pf,m,status,n,r in db.execute("""SELECT
         substr(r.symbol,1,instr(r.symbol,' ')-1),r.model,
         CASE WHEN t.confirmation LIKE 'Bevestigd%' THEN 'Bevestigd' ELSE t.confirmation END,
         count(*),avg(r.net)/10 FROM research r JOIN trials t USING(symbol,c3,side,method)
         WHERE r.method='A' AND r.net IS NOT NULL GROUP BY 1,2,3""")])
    groups=summary(profile+',method,zone,confluence','Profiel|Methode|Zone|Wyckoff',"model='ATR'")
    tct=summary(profile+',method,confluence','Profiel|Methode|Wyckoff',"model='TCT auto'")
    reasons=table('Profiel|Model|Methode|Reden|Aantal',db.execute(f"""SELECT {fields},status,count(*)
        FROM research WHERE net IS NULL AND status!='Open' GROUP BY {fields},status"""))
    wy=table('TF|Gebeurtenis|Richting|Candles|N|Positief|Slot|MFE|MAE',
        [(tf,e,'Long' if d==1 else 'Short',n,k,f'{win:.1%}',f'{m:+.2f}%',f'{f:.2f}%',f'{a:.2f}%')
         for tf,e,d,n,k,win,m,f,a in db.execute("""SELECT tf,event,direction,horizon,count(*),
         avg(move>0),avg(move),avg(mfe),avg(mae) FROM follow WHERE status='Klaar'
         GROUP BY tf,event,direction,horizon""")])
    opts=exits.settings()
    return f"""<section id="research"><h2>Onderzoek · 1.8.5</h2>
    <p>Simulatie vanaf {stamp(start) if start else 'eerste nieuwe signaal'} · € 10 risico · 12 candles ·
    <a href="./#research">Vernieuwen</a></p>
    <p>Home Assistant-opties in basispunten · fee {opts['fee']*10000:g} en slippage {opts['slip']*10000:g}
    per uitvoering · funding {opts['funding']*10000:g} per uur. Vastgelegd bij instap.</p>
    <h3>A en B op dezelfde setups per model</h3>{paired}
    <small>Alleen afgeronde paren. SL en einddoel zijn gemiddelde afstanden. Winst betekent netto boven nul.
    Filter slaat te krappe stops over. Verruim vergroot de afstand en past de positie aan.
    ATR bij A gebruikt de voorlopige derde candle. TCT auto omvat actieve zones en open voorstellen.</small>
    <details><summary>SL/TP versus Candle op dezelfde setups</summary>{comparison}</details>
    <details><summary>Bojan A bij sluiting van C3</summary>{vanished}</details>
    <details><summary>Alle afgeronde metingen · verschillende selecties</summary>{summary(fields,'Profiel|Model|Methode')}</details>
    <details><summary>Wyckoff en zones bij instap</summary>
    <p>4h, 1h en 15m · alleen fase C–E telt als richting. Gemengd betekent tegengestelde richtingen.
    Ontbrekende frames staan met ? in de export. Fase C is voorlopig.</p>
    <h3>ATR per zone</h3>{groups}<h3>TCT auto</h3>{tct}</details>
    <details><summary>Redenen voor uitsluiting</summary>{reasons}</details>
    <details><summary>Wyckoff na 4, 8, 12 en 24 candles</summary>
    <p>Vanaf het bevestigingsslot in de richting van het scenario. Gemiddelde slotbeweging,
    maximale gunstige (MFE) en ongunstige (MAE) beweging. Geen handelsresultaat.</p>{wy}</details>
    <p>CSV downloaden · {links}</p></section>"""
