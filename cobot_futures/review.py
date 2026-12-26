CHECKS=['Structuurbreuk','Flip S2D/D2S','Sweep','POC/HVN','Inducement','Wyckoff / MM','Chain']
def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS evidence(proposal INTEGER PRIMARY KEY,detail TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS checks(proposal INTEGER PRIMARY KEY,items TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS proposals(
        id INTEGER PRIMARY KEY,pair TEXT,kind TEXT,lo REAL,hi REAL,
        breakout INTEGER,price REAL,state TEXT DEFAULT 'Open',decided INTEGER,
        UNIQUE(pair,kind,breakout))""")

def update(db,pair,candidates,ts):
    db.execute("UPDATE proposals SET state='Vervallen',decided=? WHERE pair=? AND state='Open'",(ts,pair))
    for values in candidates:
        if values[0]!=pair: raise ValueError
        db.execute("""INSERT INTO proposals(pair,kind,lo,hi,breakout,price)
        VALUES(?,?,?,?,?,?) ON CONFLICT(pair,kind,breakout) DO UPDATE SET
        state='Open',decided=NULL WHERE state='Vervallen' AND decided=?
        AND lo=excluded.lo AND hi=excluded.hi AND price=excluded.price""",(*values[:6],ts))
        if len(values)>6:
            db.execute("""INSERT OR REPLACE INTO evidence SELECT id,? FROM proposals
            WHERE pair=? AND kind=? AND breakout=? AND state='Open'""",(values[6],values[0],values[1],values[4]))

def review(db,i,action,ts,items=()):
    if action not in ('Goedkeuren','Afwijzen'): raise ValueError
    state='Goedgekeurd' if action=='Goedkeuren' else 'Afgewezen'
    if not db.execute("UPDATE proposals SET state=?,decided=? WHERE id=? AND state='Open'",(state,ts,i)).rowcount:
        return False
    db.execute("INSERT INTO checks VALUES(?,?)",(i,', '.join(k for k in CHECKS if k in items)))
    if state=='Goedgekeurd':
        db.execute("INSERT INTO zones(pair,kind,lo,hi,created) SELECT pair,CASE WHEN kind LIKE 'Demand%' THEN 'Demand' ELSE 'Supply' END,lo,hi,? FROM proposals WHERE id=?",(ts,i))
    return True

def render(db,stamp):
    cards=[]
    log=[]
    for i,p,k,l,h,t,c,state,d in db.execute("SELECT * FROM proposals ORDER BY breakout DESC,id DESC"):
        if state!='Open' and len(log)>=30: continue
        if 'Refined ' in k: k=k.split(' Refined')[0]+' Refined · OB '+stamp(int(k.split()[-1]))
        info=f'{p} · {k} · {l:.10g}–{h:.10g}'
        detail=db.execute("SELECT detail FROM evidence WHERE proposal=?",(i,)).fetchone()
        if detail: info+='<br><small>'+detail[0]+'</small>'
        if state=='Open':
            reason='boven de range' if k.startswith('Demand') else 'onder de range'
            options=''.join(f'<label><input type="checkbox" name="check{n}" value="1" style="width:auto">{name}</label>　' for n,name in enumerate(CHECKS))
            cards.append(f"""<article><small>{"4H" if p.startswith("Swing ") else "1H"} · Uitbraakslot {stamp(t)}</small><h3>{info}</h3>
            Slot {c:.10g} {reason}. Controleer context en actuele koers.
            <form method="post"><input type="hidden" name="proposal" value="{i}">
            <p>Handmatig vastgesteld</p>{options}<br><button name="review" value="Goedkeuren">Zone goedkeuren</button>
            <button class="alt" name="review" value="Afwijzen">Afwijzen</button></form></article>""")
        elif len(log)<30:
            marks=db.execute('SELECT items FROM checks WHERE proposal=?',(i,)).fetchone()
            if marks and marks[0]: info+=' · '+marks[0]
            log.append(f'<p>{stamp(d)} · {info} · {state}</p>')
    return f'<h2>Zonevoorstellen ({len(cards)})</h2>'+(''.join(cards) or 'Geen open voorstellen.')+'<details><summary>Laatste 30 zonebesluiten en vervallen voorstellen</summary>'+''.join(log)+'</details>'
