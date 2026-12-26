import live
import wyckoff
import json, time, re, math
from urllib.request import urlopen
H=3600000
charts={}
status='Wachten op Kraken'
watch=()
follow=None
analysis_frames={}
def get(route):
    with urlopen('https://futures.kraken.com/'+route,timeout=6) as r:
        return json.load(r)

def rank(rows):
    amounts={}
    for x in rows:
        name=x['symbol'].upper()
        if re.fullmatch('PF_[A-Z0-9]+USD',name) and x.get('tag')=='perpetual' and x.get('suspended') is False:
            v=float(x.get('volumeQuote') or 0)
            if math.isfinite(v) and v>0: amounts[name]=v
    return tuple(sorted(amounts,key=amounts.get,reverse=True)[:20])

def setup(pair,rows,end,H=H):
    bars={int(x['time']):x for x in rows}
    seq=[]
    for t in range(end-27*H,end,H):
        l,h,c=[float(bars[t][k]) for k in ('low','high','close')]
        if not 0<l<=c<=h<1e10: raise ValueError
        seq.append((l,h,c))
    lo=min(x[0] for x in seq[:-3])
    hi=max(x[1] for x in seq[:-3])
    (a,b,c),(d,e,f),(g,h,i)=seq[-3:]
    if not lo<c<hi: return
    if a<lo and b<hi and d>a and f>b and a<g<=b<i and max(e,h)<hi:
        return dict(pair=pair,time=end,entry=i,stop=a,target=hi)
    if b>hi and a>lo and e<b and f<a and b>h>=a>i and min(d,g)>lo:
        return dict(pair=pair,time=end,entry=i,stop=b,target=lo)

PROFILES={'Intraday':('1h',H,'15m',H//4),'Swing':('4h',4*H,'1h',H)}

def process(pair,profile,at,feeds,save,submit):
    zone_tf,z,entry_tf,e=PROFILES[profile]
    ze=at//z*z
    ee=at//e*e
    key=profile+' '+pair
    zones=list(proposals(key,feeds[zone_tf],ze,z))
    bars=feeds[entry_tf]
    signal=setup(pair,bars,ee,e)
    submit(key,zones,bars,ee,e)
    if signal: save(dict(signal,profile=profile))
    return [(key,*item) for item in bojan(bars,ee,e)]

def display_markets():
    return tuple(dict.fromkeys(('PF_XBTUSD',*watch))) if watch else ()


def run(save,submit,measure=None,tracking=set):
    global status,watch,observations,charts
    while True:
        try:
            end=int(time.time()*1000)
            watch=rank(get('derivatives/api/v3/tickers')['tickers'])[:live.options['markets']]
            if not watch: raise ValueError
            done=errors=0
            found=[]
            fresh={}
            tracked=tracking()
            display=display_markets()
            for pair in (*display,*sorted(tracked-set(display))):
                status=f'Scan bezig · {done} van {2*len(watch)} profielscans'
                feeds={}
                sampled={}
                for tf,step in [('15m',H//4),('1h',H),('4h',4*H)]:
                    if tf=="4h" and pair not in display: continue
                    started=int(time.time()*1000)
                    until=end//step*step//1000
                    try:
                        feeds[tf]=get(f'api/charts/v1/trade/{pair}/{tf}?from={until-98*step//1000}')['candles']
                        seen=int(time.time()*1000)
                        if started//step==seen//step:
                            sampled[tf]=seen
                        if pair in display: live.seed(pair,tf,feeds[tf],seen)
                    except Exception as exc:
                        print(pair,tf,type(exc).__name__)
                    time.sleep(.35)
                analysis_frames.clear()
                if pair in display:
                    fresh[pair]={}
                    for tf,step in [('15m',H//4),('1h',H),('4h',4*H)]:
                        try:
                            candles=sorted([[int(b['time'])]+[float(b[k]) for k in ('open','high','low','close')] for b in feeds[tf] if int(b['time'])+step<=end])[-96:]
                            if candles and all(0<l<=min(o,c)<=max(o,c)<=h<1e10 for _,o,h,l,c in candles):
                                fresh[pair][tf]=candles
                        except (KeyError,ValueError,TypeError): pass
                    analysis_frames[pair]=fresh[pair]
                if measure and (pair in watch or pair in tracked):
                    for profile,(_,_,tf,step) in PROFILES.items():
                        if tf in sampled:
                            try:
                                measure(profile+' '+pair,feeds[tf],sampled[tf],step,pair in watch)
                            except Exception as exc:
                                print('Meetfout',pair,profile,type(exc).__name__,getattr(exc,'sqlite_errorname',''))
                                errors+=1
                if pair not in display: continue
                if pair not in watch: continue
                for profile in PROFILES:
                    try:
                        found.extend(process(pair,profile,end,feeds,save,submit))
                        done+=1
                    except Exception as exc:
                        print(pair,profile,type(exc).__name__,getattr(exc,"sqlite_errorname",""))
            charts=fresh
            try:
                wyckoff.observe(fresh,end,live.DATA/'wyckoff.sqlite3')
            except Exception as exc:
                wyckoff.snapshot={}
                print('Wyckoff niet beschikbaar',type(exc).__name__)
            if follow:
                try:
                    follow(fresh,end)
                except Exception as exc:
                    errors+=1
                    print('Wyckoff-vervolg',type(exc).__name__)
            observations=tuple(found)
            status=f'{done}/{2*len(watch)} profielscans · start {time.strftime("%H:%M",time.localtime(end/1000))} · {2*len(watch)-done} fouten · {errors} meetfouten'
        except Exception as exc:
            charts={}
            wyckoff.snapshot={}
            observations=()
            watch=()
            status='Geen actuele Kraken-data · '+type(exc).__name__
        print(status)
        time.sleep(live.options['scan_seconds'])

observations=()
def bojan(rows,end,H=H):
    """Show closed three-bar wick shapes and the next bar separately."""
    bars={int(x['time']):x for x in rows}
    for offset in (0,1):
        close=end-offset*H
        times=[close-i*H for i in (3,2,1)]
        if any(t not in bars for t in times): continue
        first,second,third=[bars[t] for t in times]
        x,y,z,w,last=map(float,(first['close'],second['open'],second['close'],third['open'],third['close']))
        if not all(math.isfinite(v) and v>0 for v in (x,y,z,w,last)): continue
        for field,sign in [('low',1),('high',-1)]:
            a,b,c=[sign*float(bars[t][field]) for t in times]
            if not (b<a and c!=b): continue
            if x!=y or z!=w:
                label='Openingsverschil · geen exacte match'
            elif sign*(z-x)>0:
                label='Links' if c>b else 'Midden'
            elif sign*(z-x)<0 and c<b:
                label='Rechts'
            else:
                continue
            info=f'{label} · C1 slot/C2 open {x}/{y} · C2 slot/C3 open {z}/{w} · C3 slot {last}'
            fourth=float(bars[close][field]) if offset else None
            yield close,field,info,tuple(sign*v for v in (a,b,c)),fourth

def evidence(bars,i):
    # Supply is mirrored by the caller. Measure the expansion independently.
    a,_,prev_high,b=bars[i-1]
    o,l,h,c=bars[i]
    engulf=b<a and o<=b and c>=a and c>o
    gap=max(0.0,bars[i+1][1]-prev_high)
    share=(c-o)/(h-l) if h>l else 0
    reference=sum(q[2]-q[1] for q in bars[i-3:i])/3
    ratio=(c-o)/reference if reference>0 else 0
    expansion=share>=0.65 and ratio>=1
    return engulf,gap,expansion,share,ratio

def describe(e):
    engulf,gap,expansion,share,ratio=e
    return (f"Engulfing {'ja' if engulf else 'nee'} · FVG {format(gap,'.8g')+' USD' if gap else 'nee'}"
            f" · Expansie {'ja' if expansion else 'nee'} (body {share:.1%}, {ratio:.2f}×)")

def proposals(pair,rows,end,H=H):
    """Closed 1H range and refined candidates."""
    by_time={int(x['time']):x for x in rows}
    seq=[]
    for t in range(end-27*H,end,H):
        o,l,h,c=(float(by_time[t][k]) for k in ('open','low','high','close'))
        if not 0<l<=min(o,c)<=max(o,c)<=h<1e10:
            raise ValueError('OHLC')
        seq.append((o,l,h,c))
    for sign,kind in [(1,'Demand'),(-1,'Supply')]:
        # Mirror supply so that both sides use the same comparisons.
        bars=seq if sign==1 else [(-o,-h,-l,-c) for o,l,h,c in seq]
        for j in range(4,len(bars)-1):
            o,_,_,c=bars[j]
            if c<=o: continue
            breakout=evidence(bars,j)
            if not (breakout[1] or breakout[2]): continue
            # Latest intact pivot high with a subsequent pullback.
            pivot=next((k for k in range(j-2,0,-1)
                        if bars[k][2]>bars[k-1][2] and
                        bars[k][2]>max(b[2] for b in bars[k+1:j])),None)
            if pivot is None: continue
            top=bars[pivot][2]
            base=min(b[1] for b in bars[pivot+1:j])
            if not (o<=top<c and base<bars[pivot][1]): continue
            t=end-(len(bars)-1-j)*H
            def emit(label,low,high,index):
                later=bars[index+1:]
                if any(x[3]<low for x in later): return
                touched=any(x[1]<=high for x in later)
                # Retain only the first confirmation-bar tap for manual review.
                if any(x[1]<=high for x in later[1:]): return
                a,b=(low,high) if sign==1 else (-high,-low)
                message='Uitbraak · '+describe(breakout)
                if label!='Range':
                    message+=' | OB · '+describe(evidence(bars,index))
                message+=' | '+('Al geraakt op bevestigingscandle' if touched else 'Ongeraakt')
                yield pair,kind+' '+label,a,b,t,sign*c,message
            yield from emit('Range',base,top,j)
            for k in range(pivot+1,j):
                a,l,h,b=bars[k]
                if not base<=l<h<=top: continue
                engulf,gap,expansion,_,_=evidence(bars,k+1)
                if engulf and (gap or expansion):
                    yield from emit('Refined '+str(t-(j-k+1)*H),l,h,k+1)
