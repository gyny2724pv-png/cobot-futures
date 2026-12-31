import market_context
import quality
import comparison
import live
import chart
import research
import experiment
import exits
import paper
import context15
from contextlib import closing, contextmanager
import taps
import review
import scanner
import json, sqlite3, time, secrets, re, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import datetime
from html import escape
from urllib.parse import parse_qs

root = Path(__file__).resolve().parent
boot = secrets.token_hex(8)
key = secrets.token_urlsafe()
url = 'http://127.0.0.1:8765'
def now():
    return int(time.time()*1000)

def ttl(pair):
    return 900000 if pair.startswith('Intraday ') else 3600000

def add(db, data, source):
    pair, ts, entry, stop, target = [data[k] for k in ('pair','time','entry','stop','target')]
    if not re.fullmatch(r'PF_[A-Z0-9]+USD|DEMO_(BTC|ETH)USD', pair):
        raise ValueError
    profile=data.get('profile')
    if profile is not None:
        if profile not in scanner.PROFILES: raise ValueError
        pair=profile+' '+pair
    elif source in ('Handmatig','Webhook','Kraken'):
        raise ValueError
    if type(ts)!=int or not now()-ttl(pair) < ts <= now()+5000:
        raise ValueError
    if not all(type(v) in (float,int) for v in (stop,entry,target)) or not (0<min(stop,target)<entry<max(stop,target)<1e10):
        raise ValueError
    return db.execute("INSERT OR IGNORE INTO signals(source,pair,ts,entry,stop,target) VALUES(?,?,?,?,?,?)",
                      (source,pair,ts,entry,stop,target)).rowcount

def zone(db,pair,kind,lo,hi):
    if not re.fullmatch(r'PF_[A-Z0-9]+USD|DEMO_(BTC|ETH)USD',pair) or kind not in ('Demand','Supply') or not 0<lo<hi<1e10:
        raise ValueError
    db.execute('INSERT INTO zones(pair,kind,lo,hi,created) VALUES(?,?,?,?,?)',(pair,kind,lo,hi,now()))

def match(db,pair,kind,price,t):
    row=db.execute('SELECT id,lo,hi FROM zones WHERE id NOT IN (SELECT zone FROM taps WHERE pending=1) AND pair=? AND kind=? AND lo<=? AND hi>=? AND created<=? ORDER BY id DESC LIMIT 1',(pair,kind,price,price,t)).fetchone()
    return f'MM {kind} #{row[0]} · {row[1]}–{row[2]}' if row else ''

def decide(db, i, action, note):
    if action not in ('Goedgekeurd','Afgewezen'):
        raise ValueError
    if action=='Goedgekeurd':
        if not db.in_transaction: db.execute('BEGIN IMMEDIATE')
        record=db.execute('SELECT pair,entry,stop,ts FROM signals WHERE id=?',(i,)).fetchone()
        if not record: return 0
        pair,e,s,ts=record
        location=match(db,pair,'Demand' if s<e else 'Supply',s,ts)
        if not location: return 0
        note=location+' · '+note
    t=now()
    return db.execute("UPDATE signals SET status=?,note=?,decision=? WHERE id=? AND status IS NULL AND ts>CASE WHEN pair LIKE 'Intraday %' THEN ? ELSE ? END",
                      (action,note[:300],t,i,t-900000,t-3600000)).rowcount

def stamp(t):
    return datetime.fromtimestamp(t/1000).strftime('%d-%m %H:%M:%S')

REPORTS = {
    'market': (market_context, 'Marktcontext · 2.0.0'),
    'quality': (quality, 'Kwaliteit · 1.9.0'),
    'comparison': (comparison, 'TCT · methoden vergelijken'),
    'research': (research, 'Onderzoek · 1.8.5'),
    'exitlab': (exits, 'SL/TP-test'),
    'analyse': (experiment, 'Bojan · A/B-analyse'),
}
report_lock = threading.Lock()


def page(db, *, defer_reports=False):
    html=(root/'index.html').read_text()
    pending, history=[],[]
    zones=''.join(f'<form method="post">{pair} · {kind} #{i} · {lo}–{hi} <button class="alt" name="remove" value="{i}">Verwijder</button></form>' for i,pair,kind,lo,hi in db.execute('SELECT id,pair,kind,lo,hi FROM zones'))
    blocked=0
    for i,src,pair,t,e,s,g,status,note,d in db.execute('SELECT * FROM signals ORDER BY ts DESC,id DESC'):
        if not status and t+ttl(pair)<=now():
            status='Verlopen'
        side='LONG' if s<e else 'SHORT'
        row=f'<article><small>{src} · {"15m" if ttl(pair)==900000 else "1H"} {side} · {stamp(t)}</small><h2>{pair} <b>{(g-e)/(e-s):.2f} R</b></h2><p>Entry <strong>{e:.10g}</strong>　 Stop <strong>{s:.10g}</strong>　 Doel <strong>{g:.10g}</strong></p>'
        if status:
            history.append(row+f'<strong>{status}</strong> {stamp(d) if d else ""} {escape(note or "")}</article>')
        else:
            location=match(db,pair,'Demand' if s<e else 'Supply',s,t)
            if not location:
                blocked+=1
                continue
            row+=f'<p>{location}</p>'
            pending.append(row+f"""<small>Geldig tot {stamp(t+ttl(pair))}</small>
            <form method="post"><input type="hidden" name="id" value="{i}">
            <input name="note" maxlength="300" placeholder="Waarom neem je deze setup wel of niet?">
            <label><input style="width:auto" type="checkbox" name="bojan" value="ja"> Bojan High/Low handmatig bevestigd</label><br>
            <button name="action" value="Goedgekeurd">Goedkeuren · simulatie</button>
            <button class="alt" name="action" value="Afgewezen">Afwijzen</button></form></article>""")
    shapes=[]
    for symbol,t,field,label,values,extra in scanner.observations:
        levels=' → '.join(f'{v:.10g}' for v in values)
        tail='' if extra is None else f' · C4 {field} {extra:.10g}'
        location=match(db,symbol,'Demand' if field=='low' else 'Supply',(min if field=='low' else max)(values),t)
        label+=' · '+(location or 'Buiten actieve zones')
        shapes.append(f'<p>{symbol} · {stamp(t)} · {field} · {label}<br>{levels}{tail}</p>')
    stats=[]
    for profile in scanner.PROFILES:
        counts=dict(db.execute("SELECT status,count(*) FROM signals WHERE pair LIKE ? AND source!='Voorbeeld' AND status IS NOT NULL GROUP BY status",(profile+' %',)))
        stats.append(f"{profile} · {counts.get('Goedgekeurd',0)} goedgekeurd · {counts.get('Afgewezen',0)} afgewezen")
    for name,(module,title) in REPORTS.items():
        content = (f'<section id="{name}"><h2>{title}</h2>'
                   f'<button type="button" data-report="{name}">Rapport laden</button></section>'
                   if defer_reports else module.render(db,stamp))
        html=html.replace('@'+name,content)
    return html.replace("@boot",boot).replace("@paper",paper.render(db,now(),stamp)).replace("@data",chart.snapshot(db)).replace("@stats","<br>".join(stats)).replace("@review",taps.render(db,stamp)+review.render(db,stamp)).replace('@zones',zones or 'Geen actieve zones').replace('@blocked',str(blocked)).replace('@shapes',''.join(shapes) or 'Geen waarnemingen beschikbaar.').replace('@scan' ,scanner.status).replace('@watch',' · '.join(scanner.watch)).replace('@count',str(len(pending))).replace('@cards',''.join(pending) or 'Geen open signalen.').replace('@journal',''.join(history) or 'Nog geen beslissingen.')

writer = threading.Lock()
path = live.DATA/'journal.sqlite3'


@contextmanager
def reader():
    # Bound read latency below the dashboard's six-second timeout.
    with closing(sqlite3.connect(path, timeout=2)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        yield db


@contextmanager
def write():
    # Acquire the write reservation before doing any reads. Never retry
    # a partially executed approval or hold this lock during network I/O.
    if not writer.acquire(timeout=10):
        raise sqlite3.OperationalError('database writer busy')
    try:
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db
    finally:
        writer.release()


def monitor_stops():
    while True:
        time.sleep(2)
        try:
            t=now()
            with reader() as db:
                hits=context15.live_hits(db,t)
            if hits:
                with write() as db:
                    for symbol,slot,bar in hits:
                        context15.invalidate(db,symbol,slot,bar)
        except Exception as exc:
            print('Stopcontrole mislukt:',exc,flush=True)


class Conflict(Exception):
    pass


class Handler(BaseHTTPRequestHandler):
    def database_error(self,exc):
        print('Dashboard',self.command,getattr(exc,'sqlite_errorname',type(exc).__name__),exc,flush=True)
        if getattr(self,'streaming',False):
            self.close_connection=True
            return
        busy=any(word in str(exc).lower() for word in ('locked','busy'))
        body=('Database tijdelijk bezet. Probeer het over enkele seconden opnieuw.' if busy else
              'Databasefout. Controleer het CoBot-logboek.').encode()
        self.send_response(503 if busy else 500)
        if busy:
            self.send_header('Retry-After','3')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type','text/plain; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self,*args): pass
    def local(self):
        if live.HA: return self.client_address[0]=='172.30.32.2'
        return self.headers.get('Host')=='127.0.0.1:8765'
    def do_GET(self):
        try:
            started=time.monotonic()
            if self.path=='/': print('Dashboard aangevraagd',flush=True)
            self.read_dashboard()
            if self.path=='/': print(f'Dashboard verzonden in {time.monotonic()-started:.2f} s',flush=True)
        except sqlite3.Error as exc:
            self.database_error(exc)
        except (BrokenPipeError,ConnectionResetError):
            self.close_connection=True

    def read_dashboard(self):
        if not self.local(): return self.send_error(404)
        if self.path in {'/'+k+'.csv' for k in research.EXPORTS}:
            name=self.path[1:-4]
            with reader() as db:
                chunks=research.export(db,name)
                header=next(chunks)
                self.send_response(200)
                self.send_header('Content-Type','text/csv; charset=utf-8')
                self.send_header('Content-Disposition',f'attachment; filename="cobot-{name}.csv"')
                self.send_header('Cache-Control','no-store')
                self.send_header('Connection','close')
                self.end_headers()
                self.streaming=self.close_connection=True
                self.wfile.write(header)
                for chunk in chunks:
                    self.wfile.write(chunk)
            return
        if self.path.startswith('/report/') and self.path[8:] in REPORTS:
            if not report_lock.acquire(blocking=False):
                return self.send_error(503,'Rapport bezig')
            try:
                with reader() as db:
                    deadline=time.monotonic()+45
                    db.set_progress_handler(lambda: int(time.monotonic()>deadline),10000)
                    body=REPORTS[self.path[8:]][0].render(db,stamp).encode()
                mime='text/html; charset=utf-8'
            finally:
                report_lock.release()
        elif self.path=='/live':
            data=live.snapshot(scanner.display_markets())
            with reader() as db:
                data.update(paper.dashboard(db,data['now'],scanner.watch))
            data['wyckoff']=scanner.wyckoff.snapshot
            data['tail']={k:{tf:bars[-3:] for tf,bars in frames.items()}
                          for k,frames in scanner.charts.items()}
            body=json.dumps(data,allow_nan=False).encode()
            mime='application/json'
        elif self.path=='/':
            with reader() as db:
                body=page(db,defer_reports=True).replace('<form method="post">',f'<form method="post"><input type="hidden" name="csrf" value="{key}">').encode()
            mime='text/html; charset=utf-8'
        else: return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-store')
        if not live.HA: self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        if not self.local() or self.path!='/': return self.send_error(403)
        if not live.HA and self.headers.get('Origin')!=url: return self.send_error(403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=8192: raise ValueError
            body=self.rfile.read(n).decode()
            form={k:v[0] for k,v in parse_qs(body).items()}
            if form.get('csrf')!=key: return self.send_error(403)
            with write() as db:
                rejected=False
                if 'paper' in form:
                    if not paper.approve(db,int(form['paper']),now(),scanner.watch):
                        rejected=True
                elif 'tap' in form:
                    if not taps.choose(db,int(form['z']),int(form['until']),form['tap'],form.get('note',''),now()):
                        raise Conflict(409,'Vernieuw de zonebeoordeling')
                elif 'proposal' in form:
                    if not review.review(db,int(form['proposal']),form['review'],now(),[v for n,v in enumerate(review.CHECKS) if f'check{n}' in form]):
                        raise Conflict(409,'Voorstel al beoordeeld of vervallen')
                elif 'examples' in form:
                    t=now()
                    for pair,kind,l,h,c in [('DEMO_BTCUSD','Demand',79000,79500,80200),('DEMO_ETHUSD','Supply',3040,3060,2990)]:
                        pair=('Intraday ' if kind=='Demand' else 'Swing ')+pair
                        review.update(db,pair,[(pair,kind,l,h,t,c)],t)
                elif 'remove' in form:
                    db.execute('DELETE FROM zones WHERE id=?',(int(form['remove']),))
                elif 'demo' in form:
                    add(db,dict(profile='Intraday',pair='DEMO_BTCUSD',time=now(),entry=80000,stop=79200,target=82000),'Voorbeeld')
                elif 'short' in form:
                    add(db,dict(profile='Swing',pair='DEMO_ETHUSD',time=now(),entry=3000,stop=3050,target=2900),'Voorbeeld')
                elif 'payload' in form:
                    add(db,json.loads(form['payload']),'Handmatig')
                elif form.get('action')=='Goedgekeurd' and form.get('bojan')!='ja':
                    raise Conflict(400,'Bevestig eerst de Bojan-controle')
                elif not decide(db,int(form['id']),form['action'],('Bojan bevestigd · ' if 'bojan' in form else '')+form.get('note','')):
                    raise Conflict(409,'Geen actieve zone, al verwerkt of verlopen')
            if rejected:
                return self.send_error(409,'Setup verlopen, geblokkeerd of verwerkt. Vernieuw het dashboard')
        except Conflict as exc:
            return self.send_error(*exc.args)
        except sqlite3.Error as exc:
            return self.database_error(exc)
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
            return self.send_error(400,'Controleer paar, tijd en prijsniveaus')
        self.send_response(303)
        self.send_header('Location','./#paper' if 'paper' in form else './')
        self.end_headers()

def init(db):
    # Only switch journal mode on startup, before HTTP and scanning begin.
    db.execute('PRAGMA busy_timeout=10000')
    mode=db.execute('PRAGMA journal_mode=WAL').fetchone()[0]
    if mode not in ('wal','memory'):
        raise sqlite3.OperationalError('WAL niet beschikbaar: '+mode)
    review.init(db)
    research.init(db)
    comparison.init(db)
    experiment.init(db)
    exits.init(db)
    paper.init(db)
    quality.init(db)
    market_context.init(db)
    taps.init(db)
    db.execute('CREATE TABLE IF NOT EXISTS zones(id INTEGER PRIMARY KEY AUTOINCREMENT,pair TEXT,kind TEXT,lo REAL,hi REAL,created INTEGER)')
    db.execute('CREATE TABLE IF NOT EXISTS signals(id INTEGER PRIMARY KEY, source TEXT,pair TEXT,ts INTEGER,entry REAL,stop REAL,target REAL,status TEXT,note TEXT,decision INTEGER,UNIQUE(pair,ts))')

def save(signal):
    with write() as db:
        add(db,signal,'Kraken')


def submit(pair,candidates,rows,end,step):
    with write() as db:
        review.update(db,pair,candidates,now())
        taps.scan(db,pair,rows,end,step)


def tracking():
    with reader() as db:
        return {r[0].split()[1] for r in db.execute(
            "SELECT DISTINCT symbol FROM trials WHERE outcome='Open' OR (method='A' AND confirmation='') UNION SELECT symbol FROM paper WHERE status IN ('Open','Wacht') UNION SELECT symbol FROM research WHERE status='Open' UNION SELECT symbol FROM exit_lab WHERE status='Open' UNION SELECT symbol FROM comparison WHERE status='Open' UNION SELECT p.symbol FROM paper p JOIN paper_follow f ON f.trade=p.id WHERE f.steps BETWEEN 0 AND 19 UNION SELECT symbol FROM quality WHERE status IN ('Open','Volgen')")}


def measure(symbol,rows,seen,step,allow):
    with write() as db:
        experiment.observe(db,symbol,rows,seen,step,match,allow)
    if symbol.startswith("Intraday "):
        with write() as db:
            context15.sample(db,symbol,rows,seen)
            paper.observe(db,symbol,rows,seen)
        with write() as db:
            exits.observe(db,symbol,rows,seen,allow)
    with write() as db:
        research.observe(db,symbol,rows,seen,step,allow)
    with write() as db:
        comparison.observe(db,symbol,rows,seen,step,allow)
    if symbol.startswith("Intraday "):
        with write() as db:
            quality.observe(db,symbol,rows,seen,allow)
        if allow:
            frames = scanner.analysis_frames.get(symbol.split()[-1],{})
            with write() as db:
                market_context.observe(db,symbol,seen,frames)


def follow(charts,end):
    with write() as db:
        research.events(db,charts,end)

if __name__=='__main__':
    print('CoBot 2.0.0 · database openen',flush=True)
    with closing(sqlite3.connect(path,timeout=10)) as db, db: init(db)
    print('Database gereed · dashboard starten',flush=True)
    dashboard=ThreadingHTTPServer(('0.0.0.0',8099) if live.HA else ('127.0.0.1',8765),Handler)
    print('CoBot Futures 2.0.0 · simulatie ·', 'Ingress' if live.HA else url)
    threading.Thread(target=live.run,args=(scanner.display_markets,),daemon=True).start()
    threading.Thread(target=monitor_stops,daemon=True).start()
    scanner.follow=follow
    threading.Thread(target=scanner.run,args=(save,submit,measure,tracking),daemon=True).start()
    if not live.HA: webbrowser.open(url)
    dashboard.serve_forever()
