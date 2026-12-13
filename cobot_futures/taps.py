from html import escape
H=3600000

def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS taps(
    zone INTEGER PRIMARY KEY, through INTEGER, extreme REAL, count INTEGER,
    pending INTEGER, broken INTEGER, gap INTEGER, inside INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS taplog(
    zone INTEGER, ts INTEGER, summary TEXT, choice TEXT, note TEXT)""")

def scan(db,pair,rows,end,H=H):
    bars={int(b['time']):b for b in rows}
    for i,kind,l,h,start in db.execute('SELECT id,kind,lo,hi,created FROM zones WHERE pair=?',(pair,)).fetchall():
        demand=kind=='Demand'
        state=db.execute('SELECT * FROM taps WHERE zone=?',(i,)).fetchone()
        _,t,x,n,pending,broken,gap,inside=state or (i,start//H*H,h if demand else l,0,0,0,0,0)
        if end<=t: continue
        if t<end-27*H:
            gap=pending=1
            t=end-27*H
        for k in range(t,end,H):
            if k not in bars:
                gap=pending=1
                inside=0
                continue
            b=bars[k]
            low,high,c=map(float,(b['low'],b['high'],b['close']))
            if not 0<low<=c<=high: raise ValueError
            touch=low<=h and high>=l
            through=low<=l if demand else high>=h
            if touch or through:
                pending=1
                if k<start: gap=1
                if touch and not inside: n+=1
                x=max(l,min(x,low)) if demand else min(h,max(x,high))
                if (c<l if demand else c>h): broken=1
            inside=int(touch)
        db.execute('INSERT OR REPLACE INTO taps VALUES(?,?,?,?,?,?,?,?)',
                   (i,end,x,n,pending,broken,gap,inside))

def view(row):
    i,p,k,l,h,t,x,n,broken,gap=row
    a,b=(l,x) if k=='Demand' else (x,h)
    unf=a<b and (a,b)!=(l,h) and not gap
    msg=f'#{i} {p} · {k} {l:g}–{h:g} · {n} tap(s) · {100*(1-(b-a)/(h-l)):.1f}% geraakt'
    if broken: msg+=' · Slot voorbij zone'
    if gap: msg+=' · Onvolledige historie of goedkeuringsperiode'
    if unf: msg+=f' · UNF {a:.10g}–{b:.10g}'
    return msg,(a,b) if unf else None

SQL="""SELECT id,pair,kind,lo,hi,through,extreme,count,broken,gap
FROM zones JOIN taps ON id=zone WHERE pending=1"""

def choose(db,i,t,action,note,now):
    if not db.in_transaction: db.execute('BEGIN IMMEDIATE')
    row=db.execute(SQL+' AND id=? AND through=?',(i,t)).fetchone()
    if not row or action not in ('Behouden','UNF','Intrekken'): return False
    msg,unf=view(row)
    if action=='UNF':
        if not unf: return False
        db.execute('UPDATE zones SET lo=?,hi=? WHERE id=?',(*unf,i))
    if action=='Intrekken':
        db.execute('DELETE FROM zones WHERE id=?',(i,))
    db.execute('UPDATE taps SET pending=0,broken=0 WHERE zone=?',(i,))
    db.execute('INSERT INTO taplog VALUES(?,?,?,?,?)',(i,now,msg,action,note[:300]))
    return True

def render(db,stamp):
    cards=[]
    for row in db.execute(SQL):
        msg,unf=view(row)
        button='<button name="tap" value="UNF">Alleen UNF</button>' if unf else ''
        cards.append(f"""<article>{msg}<br><small>Gecontroleerd tot {stamp(row[5])}</small>
        <form method="post"><input type="hidden" name="z" value="{row[0]}">
        <input type="hidden" name="until" value="{row[5]}">
        <input name="note" placeholder="Structuur, sweep of reactie">
        <button name="tap" value="Behouden">Hele zone behouden</button>{button}
        <button class="alt" name="tap" value="Intrekken">Intrekken</button></form></article>""")
    log=''.join(f'<p>{stamp(t)} · {s} · {a} · {escape(n)}</p>' for t,s,a,n in db.execute('SELECT ts,summary,choice,note FROM taplog ORDER BY rowid DESC LIMIT 30'))
    return f'<h2>Zone opnieuw beoordelen ({len(cards)})</h2>'+''.join(cards)+'<details><summary>Laatste 30 besluiten na een tap</summary>'+log+'</details>'
