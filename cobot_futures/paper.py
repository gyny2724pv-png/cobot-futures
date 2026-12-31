"""Local practice account. Only closed 15m candles can settle a position."""
from html import escape
import context15
import exits
import quality

STEP = 900000


def init(db):
    context15.init(db)
    db.execute("""CREATE TABLE IF NOT EXISTS paper_cost(
        trade INTEGER PRIMARY KEY, fee REAL, slip REAL, funding REAL, costs REAL, net REAL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS paper(
        id INTEGER PRIMARY KEY, symbol TEXT, c3 INTEGER, side TEXT, zone TEXT,
        approved INTEGER, start INTEGER, cursor INTEGER, risk REAL, stop REAL,
        entry REAL, target REAL, status TEXT DEFAULT 'Wacht', exit REAL,
        ended INTEGER, pnl REAL, UNIQUE(symbol,c3))""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS paper_active ON paper(symbol)
                  WHERE status IN ('Open','Wacht')""")


    db.execute("CREATE INDEX IF NOT EXISTS paper_lookup ON trials(method,c3,symbol)")


def dashboard(db, now, watch=None):
    active,blocked,contexts = context15.inspect(db,now,candidates(db,now),watch)
    for offer in active.copy():
        reason = quality.guard(offer[5],offer[6],exits.settings())
        if reason:
            blocked.append([offer[1],offer[3],reason])
            active.remove(offer)
    positions = db.execute("""SELECT symbol,side,entry,stop,target,status FROM paper
        WHERE status IN ('Open','Wacht')""").fetchall()
    return dict(offers=active, blocked=blocked, contexts=contexts, positions=positions, deadline=(now//STEP+1)*STEP)


def history(db, now):
    # Reconstruct eligible B observations, never present them as actionable.
    end = now//STEP*STEP
    return db.execute("""SELECT symbol,c3,side,entry,stop,target FROM trials t
        WHERE method='B' AND symbol LIKE 'Intraday %' AND c3>=? AND c3<?
        AND outcome!='Grens al geraakt'
        AND NOT EXISTS (SELECT 1 FROM invalid_paper v WHERE v.symbol=t.symbol AND v.c3=t.c3 AND v.side=t.side)
        AND NOT EXISTS (SELECT 1 FROM paper p WHERE p.symbol=t.symbol AND
        (p.c3=t.c3 OR (p.approved<=t.seen AND (p.ended IS NULL OR p.ended>=t.c3+?))))
        ORDER BY c3 DESC""",(end-96*STEP,end,STEP)).fetchall()


def balance(db):
    return round(1000 + db.execute('SELECT coalesce(sum(pnl),0) FROM paper').fetchone()[0], 2)


def candidates(db, now):
    return db.execute("""SELECT rowid,symbol,c3,side,zone,entry,stop,target FROM trials
        WHERE method='B' AND symbol LIKE 'Intraday %' AND outcome='Open'
        AND c3=? AND seen<=? AND NOT EXISTS
        (SELECT 1 FROM paper p WHERE p.symbol=trials.symbol AND
        (p.c3=trials.c3 OR p.status IN ('Open','Wacht')))
        ORDER BY zone<>'' DESC, symbol""", (now//STEP*STEP, now)).fetchall()


def approve(db, rid, now, watch=None):
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    risk = round(balance(db)*.01, 2)
    for i, symbol, c3, side, zone, quote, stop, _, checks in context15.inspect(db,now,candidates(db,now),watch,persist=True)[0]:
        if i == rid and risk > 0 and not quality.guard(quote,stop,exits.settings()):
            start = c3 + STEP
            db.execute("""INSERT INTO paper(symbol,c3,side,zone,approved,start,cursor,risk,stop)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (symbol,c3,side,zone,now,start,start,risk,stop))
            db.execute("INSERT INTO protected_paper VALUES(last_insert_rowid())")
            return True
    return False


def observe(db, symbol, rows, seen):
    trade = db.execute("""SELECT id,side,start,cursor,risk,stop,entry,target FROM paper
                          WHERE symbol=? AND status IN ('Open','Wacht')""",(symbol,)).fetchone()
    if not trade:
        return
    i,side,start,cursor,risk,stop,entry,target = trade
    protected = db.execute('SELECT 1 FROM protected_paper WHERE trade=?',(i,)).fetchone()
    sign = 1 if side == 'low' else -1
    bars = {int(b['time']): b for b in rows}
    if entry is None and seen>=start:
        try:
            prior=context15.candle(bars[start-STEP])
        except (KeyError,ValueError,TypeError,OverflowError):
            db.execute("UPDATE paper SET status='Datagat',ended=? WHERE id=?",(start,i))
            return
        if context15.hit(side,stop,prior):
            db.execute("UPDATE paper SET status='SL vóór instap',ended=? WHERE id=?",(start,i))
            return
    for t in range(cursor, seen//STEP*STEP+1, STEP):
        if t not in bars:
            if t < seen//STEP*STEP:
                db.execute("UPDATE paper SET status='Datagat',ended=? WHERE id=?", (t,i))
            break
        o,h,l,c = (float(bars[t][k]) for k in ('open','high','low','close'))
        if not 0 < l <= min(o,c) <= max(o,c) <= h < 1e10:
            break
        if entry is None:
            entry = o
            target = entry + 2*(entry-stop)
            if sign*(entry-stop) <= 0 or target <= 0:
                db.execute("UPDATE paper SET status='Vervallen',ended=? WHERE id=?", (t,i))
                break
            if protected:
                opts = exits.settings()
                reason = quality.guard(entry,stop,opts)
                if reason:
                    db.execute("UPDATE paper SET status=?,ended=? WHERE id=?",(reason,t,i))
                    break
                risk /= 1 + entry*(quality.MAX_RATE+2*opts['slip'])/abs(entry-stop)
                db.execute("UPDATE paper SET risk=? WHERE id=?",(risk,i))
                db.execute("INSERT INTO paper_cost(trade,fee,slip,funding) VALUES(?,?,?,?)",
                           (i,quality.MAX_RATE/2,opts['slip'],opts['funding']))
            db.execute("UPDATE paper SET entry=?,target=?,status='Open' WHERE id=?",
                       (entry,target,i))
        opts=exits.settings()
        db.execute("INSERT OR IGNORE INTO paper_cost(trade,fee,slip,funding) VALUES(?,?,?,?)",
                   (i,opts['fee'],opts['slip'],opts['funding']))
        if t+STEP > seen:
            break
        sl,tp = (l<=stop,h>=target) if sign==1 else (h>=stop,l<=target)
        if sign*(o-stop) <= 0:
            status,price = 'SL',o
        elif sign*(o-target) >= 0:
            status,price = 'TP',target
        elif sl:
            status,price = ('SL · beide' if tp else 'SL'),stop
        elif tp:
            status,price = 'TP',target
        else:
            db.execute('UPDATE paper SET cursor=? WHERE id=?',(t+STEP,i))
            continue
        if status.startswith('SL'):
            db.execute("INSERT OR IGNORE INTO paper_follow VALUES(?,0,0)",(i,))
        pnl = round(risk*(price-entry)/(entry-stop),2)
        fee,slip,funding=db.execute("SELECT fee,slip,funding FROM paper_cost WHERE trade=?",(i,)).fetchone()
        costs=round(risk/abs(entry-stop)*((2*entry if protected else entry+price)*(fee+slip)+entry*funding*(t+STEP-start)/3600000),2)
        db.execute("UPDATE paper_cost SET costs=?,net=? WHERE trade=?",(costs,round(pnl-costs,2),i))
        db.execute('UPDATE paper SET status=?,exit=?,ended=?,pnl=? WHERE id=?',
                   (status,price,t+STEP,pnl,i))
        break


def curve(values):
    lo,hi = min(values),max(values)
    points = ' '.join(f'{4+592*i/(len(values)-1):.2f},{84-76*(v-lo)/(hi-lo or 1):.2f}'
                      for i,v in enumerate(values))
    return f'''<svg viewBox="0 0 600 92" style="width:100%;max-width:680px" role="img"
    aria-label="Gerealiseerd saldo per trade"><polyline points="{points}" fill="none"
    stroke="#55dbb6" stroke-width="2"/></svg><br><small>Laag € {lo:.2f} · Hoog € {hi:.2f}</small>'''


def render(db, now, stamp):
    values = [1000]
    wins = 0
    for pnl, in db.execute('SELECT pnl FROM paper WHERE pnl IS NOT NULL ORDER BY ended,id'):
        values.append(values[-1]+pnl)
        wins += pnl > 0
    count = len(values)-1
    rate = f'{wins/count:.1%}' if count else '—'
    cash = values[-1]
    measured,fees,net=db.execute("SELECT count(net),coalesce(sum(costs),0),coalesce(sum(net),0) FROM paper_cost").fetchone()
    def label(symbol,side):
        return escape(symbol.split()[-1]) + (' · Long' if side=='low' else ' · Short')
    def fmt(x):
        return '—' if x is None else f'{x:.9g}'
    archive = ''.join(f'''<tr data-market="{escape(sym.split()[-1])}">
        <td>{stamp(t+STEP)}</td><td>{label(sym,side)}</td><td>{fmt(e)}</td>
        <td>{fmt(s)}</td><td>{fmt(g)}</td></tr>'''
        for sym,t,side,e,s,g in history(db,now))
    rows = []
    for sym,side,zone,start,risk,e,s,g,state,x,end,pnl,cost,after in db.execute("""
        SELECT symbol,side,zone,start,risk,entry,stop,target,status,exit,ended,pnl,costs,net
        FROM paper LEFT JOIN paper_cost ON trade=paper.id ORDER BY ended IS NULL DESC,id DESC LIMIT 100"""):
        result = '—' if pnl is None else f'€ {pnl:+.2f}'
        cells = [label(sym,side),state,stamp(start),fmt(e),fmt(s),fmt(g),f'€ {risk:.2f}',
                 fmt(x),stamp(end) if end else '—',result,'—' if cost is None else f'€ {cost:.2f}',
                 '—' if after is None else f'€ {after:+.2f}',escape(zone) or 'Buiten']
        rows.append('<tr>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    return f'''<section id="paper"><div class="bar"><strong>Paper Trading</strong>
    <em>SIMULATIE</em><a href="./#paper">Vernieuwen</a></div>
    <h2>€ {cash:.2f} saldo · bruto</h2><div class="bar">Gerealiseerd € {cash-1000:+.2f}
    <span>{count} gesloten</span><span>Winrate {rate}</span><span>Risico per trade € {max(0,cash*.01):.2f}</span></div>
    <p>Vanaf 1.8.1 · {measured} afgesloten met kostenschatting · Kosten € {fees:.2f} · Nettoresultaat € {net:+.2f}.
    Historische trades zonder tarieven blijven buiten dit totaal. Risico volgt het brutosaldo.</p>
    {curve(values) if count else '<p>De saldocurve verschijnt na de eerste afgeronde trade.</p>'}
    <h3>Intraday · Bojan B na sluiting C3</h3>
    <small>1H-zones eerst · 2R bruto. Nieuwe goedkeuringen vanaf 1.9.0 reserveren 0,15% retour over de openingswaarde plus slippage binnen 1% risico. Maximaal 15% van het koersrisico aan kosten inclusief slippage. Gaps en funding kunnen het verlies vergroten.
    Goedkeuring geldt tot de volgende kwartiergrens. Instap op de volgende 15m-open, TP wordt herberekend.
    SL en TP worden na candlesluiting verwerkt. Bij beide in één candle telt SL eerst, tenzij de opening uitsluitsel geeft.</small>
    <div class="bar"><strong id="marketFilter"></strong><span id="clock"></span>
    <button id="allOffers" type="button">Alle markten</button></div>
    <details><summary>Hoe lees ik de score en de grafiek?</summary>
    <p>Eén punt per vinkje. Een actieve 1H-zone bij het patroon, de indicatieve instap in de juiste helft van de range, een doorbraak van de vorige swing met een slot terug erbinnen en een C3-slot voorbij het uiterste van C2. De score bepaalt geen goedkeuring.</p>
    <p>Intraday 15m · 24 candles vóór C1 vormen de range. EQ is het midden. Een top of bodem steekt uit boven of onder twee candles aan beide kanten. De lijnen tonen mogelijke liquiditeit. Een stopaanraking vóór de instap trekt de papertrade in, ook na goedkeuring.</p></details>
    <p id="blockedPaper" style="color:#ffcb86" hidden></p>
    <div id="offers">Voorstellen laden…</div>
    <template id="approve"><form method="post"><button name="paper">Papertrade goedkeuren</button></form></template>
    <details id="archive"><summary>Verlopen voorstellen · 24 uur</summary>
    <small>Gereconstrueerd uit B-metingen, zonder goedgekeurde setups. Indicatieve niveaus.</small>
    <div style="overflow:auto"><table><tr><th>Verlopen om</th><th>Markt</th><th>Entry</th><th>SL</th><th>TP</th></tr>
    {archive}</table></div><p id="noHistory">Geen verlopen voorstellen.</p></details>
    <h3>Posities en journaal · laatste 100</h3><div style="overflow:auto"><table><tr>
    <th>Markt</th><th>Status</th><th>Start</th><th>Entry</th><th>SL</th><th>TP</th>
    <th>Risico</th><th>Exit</th><th>Einde</th><th>Bruto</th><th>Kosten</th><th>Netto</th><th>Zone</th></tr>
    {''.join(rows)}</table></div><small>Datagat, SL vóór instap of vervallen instap telt niet mee in het saldo.</small></section>'''
