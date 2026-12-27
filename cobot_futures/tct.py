"""Experimental causal detector. Input: ascending closed [time,O,H,L,C] bars."""


def leg(bars, start, end, sign):
    for i in range(start, end):
        a,b = bars[i:i+2]
        if (sign*(a[3]-a[0]) > 0 and sign*(b[3]-b[0]) > 0
                and sign*(b[3]-a[3]) > 0 and (b[1]-a[1])*(b[2]-a[2]) > 0):
            return True
    return False


def reclaim(bars, i, floor, top):
    for j in range(i,min(i+2,len(bars))):
        _,h,l,c = bars[j]
        if h > top or c < floor-.30*(top-floor):
            break
        if c >= floor:
            return j
    return None


def protected(bars, second, peak, third):
    lows = [b[2] for b in bars]
    # Only levels still untouched at the start of the final decline.
    levels = [lows[i] for i in range(second+1,peak)
              if lows[i] < lows[i-1] and lows[i] < min(lows[i+1:peak+1])]
    if levels and lows[third] < min(levels):
        return 'sweep'
    zones = []
    for i in range(second,peak-1):
        a,b,c = bars[i:i+3]
        if a[3]<a[0] and b[3]>b[0] and c[2]>a[1] and min(lows[i+2:peak+1])>a[1]:
            zones.append((min(a[2],b[2]),a[1]))
    if zones:
        lo,hi = min(zones)
        if lo <= lows[third] <= hi:
            return 'zone'


def detect(rows, step):
    if len(rows)<10 or step<=0:
        return []
    if any(t != rows[-1][0]-(len(rows)-1-i)*step or not 0<l<=min(o,c)<=max(o,c)<=h<1e10
           for i,(t,o,h,l,c) in enumerate(rows)):
        return []
    hits = []
    for sign in (1,-1):
        bars = [(o,h,l,c) if sign==1 else (-o,-l,-h,-c) for _,o,h,l,c in rows]
        result = search(bars)
        if result:
            model,a,b,c,level,why = result
            hits.append((model,sign,sign*bars[c][2],
                         [rows[a][0],rows[b][0],rows[c][0],sign*level,why]))
    return hits


def search(bars):
    highs = [b[1] for b in bars]
    lows = [b[2] for b in bars]
    n = len(bars)
    for a in range(n-8,1,-1):
        floor = lows[a]
        if floor>=min(lows[a-1],lows[a+1]) or not leg(bars,max(0,a-5),a,-1):
            continue
        x = next((i for i in range(a+1,n) if lows[i]<floor),n)
        if x>=n-4 or x<a+4:
            continue
        p = max(range(a+1,x),key=highs.__getitem__)
        top = highs[p]
        if (not leg(bars,a,p,1) or not leg(bars,p,x-1,-1)
                or min(lows[p+1:x],default=top)>(floor+top)/2):
            continue
        back = reclaim(bars,x,floor,top)
        if back is None:
            continue
        b = min(range(x,back+1),key=lows.__getitem__)
        if max(highs[back+1:])>top:
            continue
        # First new excursion takes precedence over a later, lower low.
        y = next((i for i in range(back+1,n) if lows[i]<=lows[b]),None)
        if y is not None:
            if lows[y]==lows[b]:
                continue
            recovered = reclaim(bars,y,lows[b],top)
            if recovered is None or recovered>=n-1:
                continue
            c = min(range(y,recovered+1),key=lows.__getitem__)
            model,why = 'M1','deviation'
        else:
            c = next((i for i in range(n-2,back+2,-1)
                      if lows[i]<lows[i-1] and lows[i]<min(lows[i+1:])),None)
            if c is None:
                continue
            model,why = 'M2',None
        if c<=back+2 or min(lows[c+1:])<=lows[c]:
            continue
        peak = max(range(back+1,c),key=highs.__getitem__)
        if not leg(bars,b,peak,1) or not leg(bars,peak,c,-1):
            continue
        if model=='M2':
            why = protected(bars,b,peak,c)
            if not why:
                continue
        pivot = next((i for i in range(c-1,peak,-1)
                      if highs[i]>max(highs[i-1],highs[i+1])),peak)
        level = highs[pivot]
        if bars[-1][3]>level and all(row[3]<=level for row in bars[pivot+1:-1]):
            return model,a,b,c,level,why
