import sqlite3
import unittest
from unittest.mock import patch
import bot
import exits
import experiment
import paper
import research
import wyckoff
from test_experiment import KEY,S,bar


class Research(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.rows=[bar(i,100,101,99,100) for i in range(-24,0)]
        self.rows[0]=bar(-24,100,160,96,100)
        self.rows.extend([bar(0,100,106,99,100),bar(1,100,105,97,102),
                          bar(2,102,105,101,103),bar(3,103,105,102,104)])

    def scan(self,i):
        experiment.observe(self.db,KEY,self.rows[:25+i],i*S+100,S,bot.match)
        research.observe(self.db,KEY,self.rows[:25+i],i*S+100,S,True)

    def test_auto_isolated(self):
        self.db.execute("""INSERT INTO proposals(pair,kind,lo,hi,breakout,state)
                        VALUES(?,'Demand Range',96,98,?,'Open')""",(KEY,-4*S))
        self.scan(3)
        rows=dict(self.db.execute("SELECT model,status FROM research WHERE method='B'"))
        self.assertEqual(rows['TCT auto'],'Open')
        self.assertEqual(rows['TCT actief'],'Geen actieve 1H-zone')
        self.assertEqual(self.db.execute('SELECT count(*) FROM zones').fetchone()[0],0)
        self.assertEqual(self.db.execute('SELECT count(*) FROM paper').fetchone()[0],0)

    def test_pairs_and_restart(self):
        self.scan(2)
        self.scan(3)
        self.rows.append(bar(4,104,130,103,120))
        self.scan(4)
        self.scan(5)
        rows=self.db.execute("""SELECT method,gross,costs,net FROM research
            WHERE c3=? AND model='Candle' ORDER BY method""",(3*S,)).fetchall()
        self.assertEqual([r[0] for r in rows],['A','B'])
        for _,gross,cost,net in rows:
            self.assertGreater(cost,0)
            self.assertAlmostEqual(net,gross-cost)
        bot.init(self.db)
        self.assertIn('Candle',research.render(self.db,bot.stamp))
        self.assertIn(b'Candle',b''.join(research.export(self.db,'onderzoek')))
        self.assertEqual(self.db.execute("SELECT count(*) FROM research WHERE c3=? AND model='Candle'",(3*S,)).fetchone()[0],2)

    def test_variants(self):
        bars=[[i*S,100,100.1,99.9,100] for i in range(27)]
        args=(1,3,100,'high',100.1,bars,[],exits.settings())
        self.assertEqual(research.variant('Filter',*args)[1],'SL te krap')
        s,status=research.variant('Verruim',*args)
        self.assertEqual((status,s['stop'],s['tp']),('Open',101,97))
        exits.fill(s,101,1,0)
        self.assertAlmostEqual(s['gross']-s['costs'],-10)

    def test_swing_timeout(self):
        s,_=exits.plan('Candle',100,'low',95,[],[],exits.settings())
        self.assertEqual(exits.advance(s,[3*4*S,100,101,99,100],10,4*S),'Open')
        self.assertEqual(exits.advance(s,[11*4*S,100,101,99,100],10,4*S),'Tijd')

    def test_event_no_lookahead(self):
        snap={'PF_XBTUSD':{'15m':dict(close=S,side='Distributie',phase='C',
                                     events=[[0,'UTAD?',101,0,'C']])}}
        bars=[[0,100,120,90,100]]
        charts={'PF_XBTUSD':{'15m':bars}}
        with patch.object(wyckoff,'snapshot',snap):
            research.events(self.db,charts,S)
            self.assertEqual(research.context(KEY,S,'high')[1],'Mee')
            self.assertEqual(research.context(KEY,2*S,'high')[1],'Onbekend')
            bars.extend([[i*S,100,101,97,98] for i in range(1,5)])
            research.events(self.db,charts,5*S)
        rows=self.db.execute("SELECT horizon,move,mfe,mae FROM follow WHERE status='Klaar'").fetchall()
        self.assertEqual([[round(x) for x in r] for r in rows],[[4,2,3,-1]])

    def test_cost_lock(self):
        self.db.execute("""INSERT INTO paper(symbol,c3,side,start,cursor,risk,stop,status)
            VALUES(?,0,'low',?, ?,10,95,'Wacht')""",(KEY,S,S))
        rows=[bar(0,100,102,98,101),bar(1,100,101,99,100)]
        paper.observe(self.db,KEY,rows,S+1)
        rows[1]=bar(1,100,111,99,110)
        with patch.object(exits.live,'options',{'fee_bps':100}):
            paper.observe(self.db,KEY,rows,2*S)
        self.assertEqual(self.db.execute('SELECT costs,net FROM paper_cost').fetchone(),(.25,19.75))
        self.assertEqual(paper.balance(self.db),1020)
