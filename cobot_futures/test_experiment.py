import sqlite3
import unittest
import bot
import experiment

S=900000
KEY='Intraday PF_XBTUSD'

def bar(i,o,h,l,c):
    return dict(time=i*S,open=o,high=h,low=l,close=c)

class Forward(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.rows=[bar(0,100,106,99,100),bar(1,100,105,97,102),bar(2,102,105,101,103)]
        self.scan(2)

    def scan(self,i,allow=True):
        experiment.observe(self.db,KEY,self.rows,i*S+10000,S,bot.match,allow)

    def data(self):
        return self.db.execute('SELECT method,entry,outcome,result,confirmation FROM trials ORDER BY method').fetchall()

    def pair(self):
        self.rows.append(bar(3,103,105,102,104))
        self.scan(3)
        self.assertEqual(self.data(),[('A',103,'Open',None,'Bevestigd · Links'),('B',104,'Open',None,'')])

    def test_restart_and_first_price(self):
        bot.init(self.db)
        self.rows[-1]['close']=102
        self.scan(2)
        self.assertEqual(self.data(),[('A',103,'Open',None,'')])

    def test_disappears(self):
        self.rows[2]['low']=97
        self.rows.append(bar(3,103,105,102,104))
        self.scan(3)
        self.assertEqual(self.data()[0][-1],'Verdwenen')
        self.assertFalse(any(x[0]=='B' for x in self.data()))

    def test_tp_after_leaving_watchlist(self):
        self.pair()
        self.rows[3]['high']=121
        self.scan(4,False)
        self.assertEqual([x[3] for x in self.data()],[2,2])
        self.assertIn('1 afgeronde paren',bot.page(self.db))
        self.assertEqual(self.db.execute('SELECT count(*) FROM signals').fetchone()[0],0)

    def test_ambiguous(self):
        self.pair()
        self.rows[3].update(high=121,low=96)
        self.scan(4,False)
        self.assertTrue(all(x[2]=='Volgorde onbekend' and x[3] is None for x in self.data()))

    def test_missing(self):
        self.rows.append(bar(4,103,105,102,104))
        self.scan(4,False)
        self.assertEqual(self.data()[0][2],'Datagat')

    def test_stop(self):
        self.rows[2]['low']=95
        self.scan(3,False)
        self.assertEqual(self.data()[0][3],-1)

    def test_timeout(self):
        self.rows.extend(bar(i,103,104,102,103) for i in range(3,14))
        self.scan(14,False)
        self.assertEqual(self.data()[0][2:4],('Tijdslimiet',0))

    def test_short(self):
        rows=[bar(i,200-b['open'],200-b['low'],200-b['high'],200-b['close']) for i,b in enumerate(self.rows)]
        for i in [2,3]:
            experiment.observe(self.db,'Swing PF_ETHUSD',rows,i*S+100,S,bot.match)
            rows[2]['low']=80
        self.assertEqual(self.db.execute("SELECT side,result FROM trials WHERE symbol LIKE 'Swing%'").fetchone(),('high',2))

    def test_scanner_route(self):
        from unittest.mock import patch
        import scanner
        class Done(BaseException): pass
        def fetch(route):
            if 'tickers' in route:
                return {'tickers':[dict(symbol='PF_SOLUSD',tag='perpetual',suspended=False,volumeQuote=100)]}
            return {'candles':self.rows}
        def sleep(seconds):
            if seconds>1: raise Done
        def record(key,rows,seen,step,allow):
            experiment.observe(self.db,key,rows,seen,step,bot.match,allow)
        with patch.object(scanner,'get',fetch),patch.object(scanner.time,'time',return_value=1810),patch.object(scanner.time,'sleep',sleep),patch.object(scanner,'process',return_value=[]),patch.object(scanner.live,'seed'),patch('builtins.print'):
            with self.assertRaises(Done):
                scanner.run(None,None,record)
        self.assertEqual(self.db.execute("SELECT method,entry FROM trials WHERE symbol='Intraday PF_SOLUSD'").fetchall(),[('A',103)])
