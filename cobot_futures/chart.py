import json, random, time
import scanner

def demo(step,eth):
    end=int(time.time()*1000)//step*step
    rng=random.Random(18)
    anchors=[78800,80200,79700,81200,80600,81600,80300,79260,80000]
    def price(x): return round(3000-(x-80000)/15,2) if eth else round(x,1)
    bars=[]
    prev=anchors[0]
    for i in range(96):
        j=i//12
        close=anchors[j]+(anchors[j+1]-anchors[j])*((i%12+1)/12)+rng.uniform(-220,220)
        if i==95: close=80000
        a,b=price(prev),price(close)
        wick=round(rng.uniform(40,190)/(15 if eth else 1),2)
        bars.append([end-(96-i)*step,a,max(a,b)+wick,min(a,b)-wick,b])
        prev=close
    return bars

def snapshot(db):
    markets={s:{tf:demo(step,s=='DEMO_ETHUSD') for tf,step in [('15m',900000),('1h',3600000),('4h',14400000)]} for s in ['DEMO_BTCUSD','DEMO_ETHUSD']}
    markets.update(scanner.charts)
    zones=[]
    for pair,k,l,h in db.execute("SELECT pair,kind,lo,hi FROM proposals WHERE state='Open'"):
        zones.append([pair,k.split()[0],l,h,'Voorstel'])
    for pair,k,l,h,p in db.execute("SELECT pair,kind,lo,hi,pending FROM zones LEFT JOIN taps ON id=zone"):
        zones.append([pair,k,l,h,'Pauze' if p else 'Actief'])
    return json.dumps([markets,zones],allow_nan=False).replace('<','\\u003c')
