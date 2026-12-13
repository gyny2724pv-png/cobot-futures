"""Public trades only. Open candles are never used by scanner.process."""
import json, time, threading, shutil, os, sys, resource
from pathlib import Path
HA=os.getenv('COBOT_HA')=='1'
DATA=Path('/data') if HA else Path(__file__).parent
options={'markets':20,'scan_seconds':120,'stream':True}
if HA:
    options.update(json.loads((DATA/'options.json').read_text()))
steps={'15m':900000,'1h':3600000,'4h':14400000}
bars={}
prices={}
lock=threading.Lock()
state='Wacht op marktselectie' if options['stream'] else 'Stream uit'
started=time.monotonic()
sample=(started,time.process_time(),0)

def seed(pair,tf,rows,now):
    step=steps[tf]
    t=now//step*step
    for b in rows:
        if int(b['time'])!=t: continue
        o,h,l,c=[float(b[k]) for k in ('open','high','low','close')]
        if not 0<l<=min(o,c)<=max(o,c)<=h<1e10: return
        with lock:
            current=bars.get((pair,tf))
            if current and current[0]>t: return
            if current and current[0]==t:
                h=max(h,current[2]); l=min(l,current[3])
                if prices.get(pair,[0])[0]>=now: c=current[4]
            bars[pair,tf]=[t,o,h,l,c,True]
        return

def ingest(msg,watch,now):
    if msg.get('event') in ('error','subscribe_failed'): raise ValueError('subscription')
    ticks=msg.get('trades',[]) if msg.get('feed')=='trade_snapshot' else [msg]
    with lock:
        for tick in sorted(ticks,key=lambda x:x.get('time',0)):
            p=tick.get('product_id')
            if tick.get('feed')!='trade' or p not in watch: continue
            t=int(tick['time']); v=float(tick['price'])
            if not (0<v<1e10 and now-14400000<=t<=now+5000): continue
            if t<prices.get(p,[0])[0]: continue
            prices[p]=[t,v]
            for tf,step in steps.items():
                slot=t//step*step
                b=bars.get((p,tf))
                if not b or b[0]<slot:
                    bars[p,tf]=[slot,v,v,v,v,False]
                elif b[0]==slot:
                    b[2]=max(b[2],v); b[3]=min(b[3],v); b[4]=v

def run(watch):
    global state
    if not options['stream']: return
    delay=2
    while True:
        targets=tuple(sorted(watch()))
        if not targets:
            state='Wacht op marktselectie'
            time.sleep(2); continue
        ws=None
        try:
            import websocket
            state='Verbinden'
            ws=websocket.create_connection('wss://futures.kraken.com/ws/v1',timeout=10)
            ws.send(json.dumps(dict(event='subscribe',feed='trade',product_ids=targets)))
            ping=time.monotonic()
            while targets==tuple(sorted(watch())):
                raw=ws.recv()
                if not raw: raise ConnectionError
                msg=json.loads(raw)
                ingest(msg,targets,int(time.time()*1000))
                if msg.get('feed') in ('trade','trade_snapshot'):
                    state='Verbonden'; delay=2
                if time.monotonic()-ping>20:
                    ws.send('{"event":"ping"}'); ping=time.monotonic()
        except Exception as exc:
            state='Opnieuw verbinden · '+type(exc).__name__
            print(state)
            time.sleep(delay); delay=min(60,delay*2)
        finally:
            if ws:
                try: ws.close()
                except Exception: pass

def snapshot(watch):
    global sample
    now=int(time.time()*1000)
    with lock:
        u,c,last=sample
        if time.monotonic()-u>=2:
            dt=time.monotonic()-u
            sample=(time.monotonic(),time.process_time(),round(100*(time.process_time()-c)/dt,1))
        memory=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1048576 if sys.platform=='darwin' else 1024)
        return dict(state=state,now=now,stats=f'App CPU {sample[2]}% · RAM-piek {memory:.0f} MB · {shutil.disk_usage(DATA).free/1e9:.1f} GB vrij · {int((time.monotonic()-started)/60)} min actief',
                    ticks={p:prices[p] for p in watch if p in prices},
                    bars={p:{tf:bars[p,tf] for tf,s in steps.items() if (p,tf) in bars and bars[p,tf][0]==now//s*s} for p in watch})
