import bot, sqlite3, unittest
class Test(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        bot.zone(self.db,"PF_XBTUSD","Demand",94,95)
        self.x=dict(pair='PF_XBTUSD',time=bot.now(),entry=100,stop=95,target=110)
        self.assertEqual(bot.add(self.db,self.x,'Test'),1)
    def test_duplicate(self):
        self.assertEqual(bot.add(self.db,self.x,'Test'),0)
    def test_approval(self):
        self.assertIn('2.00 R',bot.page(self.db))
        self.assertEqual(bot.decide(self.db,1,'Goedgekeurd','<test>'),1)
        self.assertIn('&lt;test&gt;',bot.page(self.db))
        self.assertEqual(bot.decide(self.db,1,'Afgewezen',''),0)
    def test_reject(self):
        self.assertEqual(bot.decide(self.db,1,'Afgewezen',''),1)
    def test_expired(self):
        self.db.execute('UPDATE signals SET ts=0')
        self.assertEqual(bot.decide(self.db,1,'Goedgekeurd',''),0)
        self.assertIn('Verlopen',bot.page(self.db))
    def test_invalid(self):
        for change in [dict(stop=101),dict(time=0),dict(pair='OTHER'),dict(target=99)]:
            self.assertRaises(ValueError,bot.add,self.db,self.x|change,'Test')

class Scan(unittest.TestCase):
    def test_rank(self):
        rows=[dict(symbol=f'PF_C{i}USD',volumeQuote=i,tag='perpetual',suspended=i==23) for i in range(24)]
        self.assertEqual(bot.scanner.rank(rows),tuple(f'PF_C{i}USD' for i in range(22,2,-1)))
    def test_both(self):
        for inverse in (False,True):
            rows=[]
            for j,(a,b,c) in enumerate([(90,110,100)]*24+[(89,95,93),(92,101,100),(94,102,98)]):
                if inverse: a,b,c=200-b,200-a,200-c
                rows.append(dict(time=j*3600000,low=a,high=b,close=c))
            x=bot.scanner.setup('PF_ETHUSD',rows,27*3600000)
            self.assertEqual(x['stop'],111 if inverse else 89)
            self.assertEqual(x['target'],90 if inverse else 110)
            rows[-1]['close']=105 if inverse else 95
            self.assertIsNone(bot.scanner.setup('PF_ETHUSD',rows,27*3600000))

class Bojan(unittest.TestCase):
    def test_optional(self):
        H=bot.scanner.H
        for lows in [(8,6,7),(8,6,5)]:
            bars=[dict(time=j*H,low=v,high=12,open=9+j,close=10+j if j<2 else 11) for j,v in enumerate(lows)]
            before=list(bot.scanner.bojan(bars,3*H))
            self.assertEqual(len(before),1)
            for value in (4,9):
                data=bars+[dict(time=3*H,low=value,high=14,open=11,close=12)]
                self.assertEqual(before,list(bot.scanner.bojan(data,3*H)))
                later=[x for x in bot.scanner.bojan(data,4*H) if x[0]==3*H]
                self.assertEqual([x[:-1] for x in before],[x[:-1] for x in later])
                self.assertEqual(later[0][-1],value)
    def test_six_sketches(self):
        for mirror in (False,True):
            for name,third,mid in [('Links',7,11),('Midden',5,11),('Rechts',5,9)]:
                rows=[]
                for j,(l,o,c) in enumerate([(8,11,10),(6,10,mid),(third,mid,10)]):
                    h=14
                    if mirror: l,h,o,c=20-h,20-l,20-o,20-c
                    rows.append(dict(time=j*3600000,low=l,high=h,open=o,close=c))
                result=list(bot.scanner.bojan(rows,10800000))
                self.assertEqual(len(result),1)
                self.assertEqual(result[0][1],'high' if mirror else 'low')
                self.assertTrue(result[0][2].startswith(name))
                for k in (1,2):
                    copy=[dict(x) for x in rows]
                    copy[k]['open']+=0.01
                    self.assertIn('geen exacte match',next(bot.scanner.bojan(copy,10800000))[2])

class Zones(unittest.TestCase):
    def test_filter(self):
        for stop,kind in [(95,'Demand'),(105,'Supply')]:
            for typ,price,pair,ok in [(kind,stop,'PF_ETHUSD',True),(kind,stop+1,'PF_ETHUSD',False),(kind,stop,'PF_XBTUSD',False),('Supply' if kind=='Demand' else 'Demand',stop,'PF_ETHUSD',False)]:
                db=sqlite3.connect(':memory:')
                self.addCleanup(db.close)
                bot.init(db)
                bot.zone(db,pair,typ,price,price+2)
                bot.add(db,dict(pair='PF_ETHUSD',time=bot.now(),entry=100,stop=stop,target=300-2*stop),'Test')
                self.assertEqual('Goedkeuren · simulatie' in bot.page(db),ok)
                self.assertEqual(bool(bot.decide(db,1,'Goedgekeurd','')),ok)
    def test_remove_and_late(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        bot.init(db)
        bot.zone(db,'PF_ETHUSD','Supply',101,110)
        bot.add(db,dict(pair='PF_ETHUSD',time=bot.now(),entry=100,stop=105,target=90),'Test')
        db.execute('DELETE FROM zones')
        self.assertFalse(bot.decide(db,1,'Goedgekeurd',''))
        db.execute('UPDATE signals SET ts=ts-1000')
        bot.zone(db,'PF_ETHUSD','Supply',101,110)
        self.assertFalse(bot.decide(db,1,'Goedgekeurd',''))

class Review(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.p='PF_ETHUSD'
        self.v=(self.p,'Demand',94,96,10,110)
        bot.review.update(self.db,self.p,[self.v],11)
    def test_decisions(self):
        for action in ('Afwijzen','Goedkeuren'):
            with self.subTest(action=action):
                self.setUp()
                self.assertIn('Zone goedkeuren',bot.page(self.db))
                self.assertFalse(bot.match(self.db,self.p,'Demand',95,12))
                self.assertTrue(bot.review.review(self.db,1,action,13))
                bot.review.update(self.db,self.p,[self.v],14)
                self.assertFalse(bot.review.review(self.db,1,'Goedkeuren',15))
                self.assertFalse(bot.match(self.db,self.p,'Demand',95,12))
                self.assertEqual(bool(bot.match(self.db,self.p,'Demand',95,16)),action=='Goedkeuren')
                self.assertNotIn('Zone goedkeuren',bot.page(self.db))
    def test_expire(self):
        bot.review.update(self.db,self.p,[],12)
        self.assertFalse(bot.review.review(self.db,1,'Goedkeuren',13))
    def test_breakout(self):
        H=bot.scanner.H
        for sign in [1,-1]:
            seq=[(100,98,102,100)]*23+[(102,100,105,103),(102,96,103,97),(97,96,110,109),(109,106,111,108),(109,102,110,104)]
            rows=[]
            for j,(o,l,h,c) in enumerate(seq):
                if sign<0: o,l,h,c=200-o,200-h,200-l,200-c
                rows.append(dict(time=j*H,open=o,low=l,high=h,close=c))
            x=list(bot.scanner.proposals(self.p,rows,27*H))
            self.assertEqual(len(x),2)
            self.assertEqual(x[0][1],'Demand Range' if sign==1 else 'Supply Range')
            self.assertIn('Refined',x[1][1])
            self.assertFalse(list(bot.scanner.proposals(self.p,rows,28*H)))
            for ix,key,value in [(25,'close',104),(26,'low',102),(25,'open',98)]:
                data=[dict(b) for b in rows]
                data[ix]['high' if key=='low' and sign<0 else key]=value if sign>0 else 200-value
                self.assertEqual(len(list(bot.scanner.proposals(self.p,data,27*H))),{'close':0,'low':2,'open':1}[key])
    def test_two_blocks(self):
        H=bot.scanner.H
        seq=[(100,98,102,100)]*20+[(102,100,120,110),(103,92,104,94),(94,93,109,108),(108,106,110,109),(109,107,111,108),(108,108,124,122),(122,121,125,124)]
        rows=[dict(time=j*H,open=o,low=l,high=h,close=c) for j,(o,l,h,c) in enumerate(seq)]
        x=list(bot.scanner.proposals(self.p,rows,27*H))
        self.assertEqual(len(x),3)
        bot.review.update(self.db,self.p,x,15)
        self.assertIn('Refined',bot.page(self.db))
        bot.review.review(self.db,3,'Goedkeuren',16,['Sweep','POC/HVN'])
        self.assertIn('Sweep, POC/HVN',bot.page(self.db))
        self.assertTrue(bot.match(self.db,self.p,'Demand',94,17))
        self.assertFalse(bot.match(self.db,self.p,'Demand',110,17))

    def test_components(self):
        from scanner import evidence
        bars=[(10,9,11,10)]*2+[(11,9,12,10),(10,9,15,15),(15,12,16,13)]
        self.assertEqual(evidence(bars,3)[:3],(True,0,True))
        bars[3]=(10,9,15,11)
        self.assertEqual(evidence(bars,3)[:3],(True,0,False))
        bars[4]=(15,13,16,13)
        self.assertEqual(evidence(bars,3)[:3],(True,1,False))

    def test_no_gap_review(self):
        seq=[(100,98,102,100)]*23+[(102,100,105,103),(102,96,103,97),(97,96,110,109),(109,102,111,108)]
        rows=[dict(time=j*3600000,open=o,low=l,high=h,close=c) for j,(o,l,h,c) in enumerate(seq)]
        x=list(bot.scanner.proposals(self.p,rows,27*3600000))
        bot.review.update(self.db,self.p,x,15)
        for word in ('Al geraakt','FVG nee','Expansie ja','Engulfing ja'):
            self.assertIn(word,bot.page(self.db))
        bot.review.review(self.db,2,'Afwijzen',16)
        bot.review.update(self.db,self.p,[],17)
        self.assertIn('FVG nee',bot.page(self.db))
        rows[-2]['high']=150
        self.assertFalse(list(bot.scanner.proposals(self.p,rows,27*3600000)))

class Taps(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.p='PF_ETHUSD'
        self.H=bot.taps.H
    def scan(self,kind,bars):
        self.db.execute('INSERT INTO zones(pair,kind,lo,hi,created) VALUES(?,?,90,100,0)',(self.p,kind))
        self.rows=[dict(time=j*self.H,low=l,high=h,close=c) for j,(l,h,c) in enumerate(bars)]
        self.end=len(bars)*self.H
        for _ in range(2): bot.taps.scan(self.db,self.p,self.rows,self.end)
    def decide(self,a):
        return bot.taps.choose(self.db,1,self.end,a,'<test>',self.end)
    def test_partial(self):
        self.scan('Demand',[(96,110,101),(95,102,100),(101,105,104),(97,110,108)])
        self.assertIn('2 tap(s)',bot.page(self.db))
        self.assertFalse(bot.match(self.db,self.p,'Demand',94,self.end))
        self.assertTrue(self.decide('UNF'))
        self.assertFalse(self.decide('Behouden'))
        self.assertTrue(bot.match(self.db,self.p,'Demand',94,self.end))
        self.assertFalse(bot.match(self.db,self.p,'Demand',96,self.end))
        self.assertIn('&lt;test&gt;',bot.page(self.db))
    def test_supply(self):
        self.scan('Supply',[(88,93,89)])
        self.assertTrue(self.decide('UNF'))
        self.assertTrue(bot.match(self.db,self.p,'Supply',94,self.end))
        self.assertFalse(bot.match(self.db,self.p,'Supply',92,self.end))
    def test_close(self):
        self.scan('Demand',[(85,105,88)])
        self.assertIn('Slot voorbij zone',bot.page(self.db))
        self.assertFalse(self.decide('UNF'))
        self.assertTrue(self.decide('Intrekken'))
        self.assertFalse(bot.match(self.db,self.p,'Demand',95,self.end))
    def test_wick(self):
        self.scan('Supply',[(88,101,89)])
        self.assertNotIn('Slot voorbij zone',bot.page(self.db))
        self.assertTrue(self.decide('Behouden'))
        self.assertTrue(bot.match(self.db,self.p,'Supply',96,self.end))

class Profiles(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.x=dict(pair='PF_ETHUSD',time=bot.now(),stop=95,entry=100,target=110)
    def test_isolation(self):
        db=self.db
        db.execute("INSERT INTO zones(pair,kind,lo,hi,created) VALUES('Intraday PF_ETHUSD','Demand',94,96,0)")
        for profile in ('Intraday','Swing'):
            self.assertEqual(bot.add(db,dict(self.x,profile=profile),'Kraken'),1)
        self.assertFalse(bot.decide(db,2,'Goedgekeurd',''))
        self.assertTrue(bot.decide(db,1,'Goedgekeurd',''))
        self.assertIn('Intraday · 1 goedgekeurd',bot.page(db))
        self.assertIn('Swing · 0 goedgekeurd',bot.page(db))
    def test_expiry(self):
        with self.assertRaises(ValueError): bot.add(self.db,self.x,'Webhook')
        for profile in ('Intraday','Swing'):
            bot.add(self.db,dict(self.x,profile=profile),'Webhook')
        self.db.execute('UPDATE signals SET ts=ts-960000')
        self.assertFalse(bot.decide(self.db,1,'Afgewezen',''))
        self.assertTrue(bot.decide(self.db,2,'Afgewezen',''))
    def test_routing(self):
        H=3600000
        at=120*H+1234
        feeds={}
        for tf,step in [('15m',H//4),('1h',H),('4h',4*H)]:
            feeds[tf]=[dict(time=120*H+(j-27)*step,low=l,high=h,close=c,open=c) for j,(l,h,c) in enumerate([(90,110,100)]*24+[(89,95,93),(92,101,100),(94,102,98)])]
        saved=[]
        calls=[]
        for profile in ('Intraday','Swing'):
            bot.scanner.process('PF_ETHUSD',profile,at,feeds,saved.append,lambda *a:calls.append(a))
        self.assertEqual([x['profile'] for x in saved],['Intraday','Swing'])
        self.assertEqual([c[-1] for c in calls],[H//4,H])
    def test_chart(self):
        import json
        markets,zones=json.loads(bot.chart.snapshot(self.db))
        for key in ('DEMO_BTCUSD','DEMO_ETHUSD'):
            for tf in ('15m','1h','4h'):
                self.assertEqual(len(markets[key][tf]),96)
                for t,o,h,l,c in markets[key][tf]:
                    self.assertTrue(l<=min(o,c)<=max(o,c)<=h)
        self.assertIn('id="candles"',bot.page(self.db))
    def test_chart_layers(self):
        import json
        self.db.execute("INSERT INTO zones(pair,kind,lo,hi,created) VALUES('Intraday PF_ETHUSD','Demand',94,96,0)")
        bot.review.update(self.db,'Swing PF_ETHUSD',[('Swing PF_ETHUSD','Supply Range',100,110,12,98)],13)
        self.assertEqual(json.loads(bot.chart.snapshot(self.db))[1],[['Swing PF_ETHUSD','Supply',100,110,'Voorstel'],['Intraday PF_ETHUSD','Demand',94,96,'Actief']])
