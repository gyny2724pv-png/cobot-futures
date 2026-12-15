import json
import sqlite3
import unittest
from unittest.mock import patch
import bot
import exits
import experiment
from test_experiment import bar, KEY, S


class ExitModels(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.rows=[bar(i,100,101,99,100) for i in range(-24,0)]
        self.rows[0]=bar(-24,100,160,96,100)
        self.rows.extend([bar(0,100,106,99,100),bar(1,100,105,97,102),
                          bar(2,102,105,101,103),bar(3,103,105,102,104)])
        self.closed=[exits.context15.candle(b) for b in self.rows[:-1]]
        self.area=[('Demand',96,98)]

    def begin(self,zone=True):
        if zone:
            self.db.execute("INSERT INTO zones(pair,kind,lo,hi,created) VALUES(?,'Demand',96,98,1)",(KEY,))
        experiment.observe(self.db,KEY,self.rows,3*S+100,S,bot.match)
        self.orig=self.db.execute('SELECT * FROM trials').fetchall()
        exits.observe(self.db,KEY,self.rows,3*S+100,True)

    def state(self,name='TCT'):
        status,raw,net=self.db.execute('SELECT status,state,net FROM exit_lab WHERE model=?',(name,)).fetchone()
        return status,json.loads(raw),net

    def scan(self,i):
        exits.observe(self.db,KEY,self.rows,i*S+100,False)

    def test_isolation_and_paired_results(self):
        self.begin()
        self.assertEqual(self.db.execute("SELECT count(*) FROM exit_lab").fetchone()[0],3)
        self.assertEqual(self.state()[1]['tp1'],128)
        self.rows[-1]['high']=161
        self.scan(4)
        for m in exits.MODELS:
            status,s,net=self.state(m)
            self.assertEqual(status,'TP')
            self.assertAlmostEqual(net,s['gross']-s['costs'])
            self.assertGreater(s['costs'],0)
        self.assertEqual(self.db.execute('SELECT * FROM trials').fetchall(),self.orig)
        self.assertEqual(bot.paper.balance(self.db),1000)
        self.assertIn('Alle drie</td><td>1',bot.page(self.db))

    def test_atr_true_range(self):
        bars=[[i,10,11,9,10] for i in range(15)]
        bars[-1]=[14,15,16,14,15]
        self.assertAlmostEqual(exits.atr(bars),(13*2+6)/14)

    def test_no_zone(self):
        self.begin(False)
        self.assertEqual(self.state()[0],'Geen actieve 1H-zone')
        self.rows[-1]['low']=90
        self.scan(4)
        self.assertIn('Candle + ATR</td><td>1',bot.page(self.db))
        self.assertIn('Alle drie</td><td>0',bot.page(self.db))

    def test_short(self):
        bars=[[t,300-o,300-l,300-h,300-c] for t,o,h,l,c in self.closed]
        s,status=exits.plan('TCT',196,'high',204,bars,[('Supply',202,204)],exits.settings())
        self.assertEqual(status,'Open')
        self.assertGreater(s['stop'],204)
        self.assertEqual(s['tp'],140)
        self.assertEqual(exits.advance(s,[3*S,196,197,139,145],3*S+1),'TP')
        self.assertTrue(s['partial'])
        self.assertGreater(s['gross'],0)

    def test_opposing_zone(self):
        for price,status in [(115,'Doel onder 2R'),(126,'Open')]:
            s,result=exits.plan('TCT',104,'low',96,self.closed,
                                self.area+[('Supply',price,price+2)],exits.settings())
            self.assertEqual(result,status)
            self.assertEqual(s['tp'],price)
            self.assertNotIn('tp1',s)

    def test_partial_restart_and_stop(self):
        self.begin()
        self.rows[-1]['high']=130
        self.scan(4)
        state=self.state()
        self.assertTrue(state[1]['partial'])
        self.assertIsNone(state[2])
        bot.init(self.db)
        self.scan(4)
        self.assertEqual(state,self.state())
        self.rows.append(bar(4,110,112,90,100))
        self.scan(5)
        status,s,net=self.state()
        self.assertEqual(status,'SL')
        self.assertAlmostEqual(s['gross'],s['qty']*((128-104)+(s['stop']-104))/2)

    def test_same_bar_unknown(self):
        self.begin()
        self.rows[-1].update(high=131,low=90)
        self.scan(4)
        self.assertEqual(self.state()[0],'Volgorde onbekend')
        self.assertIsNone(self.state()[2])

    def test_horizon_and_funding(self):
        with patch.dict(exits.live.options,{'funding_bps_hour':2}):
            self.begin()
        self.rows.extend(bar(i,104,105,103,104) for i in range(4,15))
        self.scan(14)
        self.assertEqual(self.state()[0],'Open')
        self.scan(15)
        status,s,net=self.state()
        self.assertEqual(status,'Tijd')
        self.assertAlmostEqual(net,-104*s['qty']*(.0012+.0002*(12*S-100)/3600000))

    def test_size_and_costs(self):
        self.begin()
        self.assertLess(self.state()[1]['qty'],self.state('Candle')[1]['qty'])
        self.rows[-1]['low']=89
        self.scan(4)
        for name in exits.MODELS:
            self.assertAlmostEqual(self.state(name)[2],-10)

    def test_gap_stop(self):
        self.begin()
        self.rows.append(bar(4,80,85,79,84))
        self.scan(5)
        self.assertLess(self.state()[2],-10)

    def test_gap_data(self):
        self.begin()
        self.rows.append(bar(5,100,104,99,102))
        self.scan(6)
        self.assertEqual(self.state()[0],'Datagat')

    def test_no_backfill_or_duplicates(self):
        self.begin()
        exits.observe(self.db,KEY,self.rows,3*S+100,True)
        self.assertEqual(self.db.execute('SELECT count(*) FROM exit_lab').fetchone()[0],3)
        self.db.execute('DELETE FROM exit_lab')
        exits.observe(self.db,KEY,self.rows,3*S+101,True)
        self.assertEqual(self.db.execute('SELECT count(*) FROM exit_lab').fetchone()[0],0)

    def test_distance_table_and_docker(self):
        from pathlib import Path
        self.begin()
        self.rows[-1]['low']=90
        self.scan(4)
        html=bot.page(self.db)
        self.assertIn('id="exitlab"',html)
        self.assertIn(f"{100*(104-97*.9995)/104:.3f}%",html)
        self.assertIn('exits.py',Path('Dockerfile').read_text())
        self.assertNotIn('@exitlab',html)

    def test_partial_profit_requires_weighted_two_r(self):
        self.closed[0][2]=125
        s,status=exits.plan('TCT',104,'low',96,self.closed,self.area,exits.settings())
        self.assertEqual(status,'Open')
        self.assertNotIn('tp1',s)
        self.assertGreaterEqual(s['rr'],2)

    def test_settings_frozen(self):
        self.begin()
        with patch.dict(exits.live.options,{'fee_bps':50,'atr_percent':200}):
            self.rows[-1]['low']=90
            self.scan(4)
        _,state,net=self.state()
        self.assertEqual(state['fee'],.0005)
        self.assertEqual(state['buffer'],.5)
        self.assertAlmostEqual(net,-10)
