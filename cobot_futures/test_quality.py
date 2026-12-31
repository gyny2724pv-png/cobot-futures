import sqlite3
import unittest

import bot
import experiment
import quality as q
from test_experiment import KEY, S, bar


def setup(**kwargs):
    return dict(name='B',d=1,stop=95,fee=.0005,slip=.0001,funding=0,**kwargs)


class Quality(unittest.TestCase):
    def test_caps(self):
        opts = dict(fee=.00075,slip=0)
        self.assertFalse(q.guard(100,99,opts))
        self.assertTrue(q.guard(100,99.01,opts))
        self.assertTrue(q.guard(100,101,dict(opts,slip=.0001)))
        self.assertTrue(q.guard(100,90,dict(opts,fee=.000751)))
        self.assertTrue(q.guard(.7561,.7571784,opts))

    def test_stop_follow(self):
        s = setup()
        self.assertEqual(q.advance(s,[0,100,111,94,105]),'Volgen')
        self.assertAlmostEqual(q.net(s,.0015),-1)
        self.assertFalse(s['recovered'])
        for i in range(1,21):
            self.assertEqual(q.advance(s,[i*S,100,111,96,99]),'Volgen' if i<20 else 'SL')
        self.assertTrue(s['recovered'])
        self.assertAlmostEqual(q.net(s,.0015),-1)

    def test_short(self):
        s = dict(setup(),d=-1,stop=105)
        self.assertEqual(q.advance(s,[0,100,103,89,95]),'TP')
        self.assertAlmostEqual(q.net(s,.0015),(2-.034)/1.034)
        self.assertGreater(q.net(s,.00075),q.net(s,.001125))

    def test_limit_no_early_profit(self):
        s = setup(limit=100,expiry=3*S)
        self.assertEqual(q.advance(s,[0,102,115,99,103]),'Open')
        self.assertEqual(q.advance(s,[S,103,111,100,105]),'TP')
        s = setup(limit=100,expiry=3*S)
        self.assertEqual(q.advance(s,[3*S,102,115,101,103]),'Gemist')

    def test_partial_and_be(self):
        s=setup(levels=[[1,.5],[2,.5]],be=1)
        self.assertEqual(q.advance(s,[0,100,106,96,101]),'Open')
        self.assertEqual(q.advance(s,[S,101,102,98,99]),'Volgen')
        self.assertAlmostEqual(s['gross'],.5)

    def test_scan(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        bot.init(db)
        rows=[bar(i,100,101,99,100) for i in range(-24,0)]
        rows[0]=bar(-24,100,160,96,100)
        rows.extend([bar(0,100,106,99,100),bar(1,100,105,97,102),
                     bar(2,102,105,101,103),bar(3,103,105,102,104)])
        db.execute("INSERT INTO zones(pair,kind,lo,hi,created) VALUES(?,'Demand',96,98,1)",(KEY,))
        experiment.observe(db,KEY,rows,3*S+100,S,bot.match)
        for _ in range(2):
            q.observe(db,KEY,rows,3*S+100,True)
        self.assertEqual(db.execute("SELECT count(*) FROM quality WHERE model!='A'").fetchone()[0],15)
        bot.init(db)
        rows.append(bar(4,104,161,103,130))
        q.observe(db,KEY,rows,5*S,False)
        self.assertEqual(db.execute("SELECT status FROM quality WHERE model='TCT'").fetchone()[0],'TP')
        self.assertIn('B ATR 0.50',q.render(db,str))
        self.assertEqual(db.execute("SELECT count(*) FROM paper").fetchone()[0],0)
        self.assertIn('Kwaliteit',bot.page(db))
