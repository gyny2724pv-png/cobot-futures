import sqlite3
import unittest
from unittest.mock import patch

import bot
import market_context as mc
import scanner

T = mc.MONDAY + 3000*mc.WEEK
KEY = 'Intraday PF_XBTUSD'


def series(step):
    return [[T-i*step,100,110,90,100] for i in range(96,0,-1)]


class MarketTests(unittest.TestCase):
    def setUp(self):
        self.frames = {'4h':series(mc.FOUR),'1h':series(mc.H),'15m':series(mc.M)}
        self.frames['15m'][-1][3] = 88
        self.ctx=mc.snapshot(self.frames,T)

    def test_week_and_day_boundary(self):
        self.frames['4h'][-1][2]=140
        self.frames['1h'][-1][3]=80
        now=mc.snapshot(self.frames,T)
        self.assertEqual(now['week'],[90,110])
        self.assertEqual(now['inner'],[90,110])
        self.assertEqual(now['outer'],[90,110])
        self.assertEqual(now['daily'],'Gemengd')
        self.assertEqual(now['pattern'],[110,88,100])
        # Once C1 starts on Monday the preceding week is available.
        later=mc.snapshot(self.frames,T+3*mc.M)
        self.assertEqual(later['week'],[90,140])
        self.assertEqual(later['outer'],[90,140])

    def test_future_and_live_candles(self):
        for tf in self.frames:
            self.frames[tf].append([T,100,300,30,200])
        self.assertEqual(mc.snapshot(self.frames,T),self.ctx)

    def test_missing_and_duplicate(self):
        self.frames['1h'].pop(-4)
        self.frames['4h'].insert(-4,self.frames['4h'][-4])
        ctx=mc.snapshot(self.frames,T)
        self.assertIsNone(ctx['inner'])
        self.assertIsNone(ctx['outer'])
        self.assertEqual(mc.classify(ctx,'low','Demand')[0],'Onvoldoende data')

    def test_locations(self):
        for p,label in [(89,'Onder range'),(94,'Extreem laag'),(100,'Rond EQ'),
                        (106,'Extreem hoog'),(111,'Boven range')]:
            self.assertEqual(mc.location([90,110],p),label)
        self.assertIsNone(mc.bounds([[T,100,100,100,100]]))

    def test_reversal(self):
        self.assertEqual(mc.classify(self.ctx,'low','Demand'),('Reversal',True))
        self.assertEqual(mc.classify(self.ctx,'low','')[0],'Zonder actieve zone')
        short=dict(self.ctx,pattern=[112,90,100])
        self.assertEqual(mc.classify(short,'high','Supply'),('Reversal',True))
        short['pattern'][2]=111
        self.assertEqual(mc.classify(short,'high','Supply'),('Overige met zone',False))

    def test_continuation(self):
        for direction,side in [('Dalend','high'),('Stijgend','low')]:
            ctx=dict(self.ctx,daily=direction,trend=direction,pattern=[105,95,100])
            self.assertEqual(mc.classify(ctx,side,'Zone')[0],'Trendvervolg')
            ctx['trend']='Gemengd'
            self.assertEqual(mc.classify(ctx,side,'Zone')[0],'Overige met zone')

    def test_persistence(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        bot.init(db)
        db.execute("""INSERT INTO trials(symbol,c3,side,method,seen,zone,shape)
            VALUES(?,?,'low','B',?,'Demand','Links')""",(KEY,T,T+1))
        mc.observe(db,KEY,T+1,self.frames)
        bot.init(db)
        db.execute("UPDATE trials SET zone=''")
        mc.observe(db,KEY,T+1,self.frames)
        self.assertEqual(db.execute('SELECT category FROM market_bojan').fetchall(),[('Reversal',)])
        for name,value in [('B ATR 0.50',.5),('Basis B',-1)]:
            db.execute("INSERT INTO quality VALUES(?,?,'low',?,80,1,?,'TP','{}',?)",
                       (KEY,T,name,T+mc.M,value))
        with patch.object(scanner,'watch',('PF_XBTUSD',)):
            page=mc.render(db,str)
            self.assertIn('100.0%',page)
            self.assertIn('+0.500',page)
            self.assertIn('verouderd',page)
        self.assertEqual(db.execute('SELECT count(*) FROM paper').fetchone()[0],0)
