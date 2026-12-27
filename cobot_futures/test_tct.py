import sqlite3
import unittest
from unittest.mock import patch
import comparison as lab
import tct

STEP=900000
BASE=[(110,111,106,107),(107,108,102,103),(103,104,100,101),
      (101,108,101,107),(107,114,106,113),(113,120,112,118),
      (118,119,111,112),(112,114,105,106),(106,108,98,102),
      (102,109,101,108),(108,112,107,111)]
TAIL=[(111,113,109,110),(110,111,103,104),(104,106,96,101),(101,116,100,115)]
M2=[(111,112,104,106),(106,111,105,110),(110,114,109,113),
    (113,115,111,112),(112,113,106,107),(107,108,102,104),(104,118,103,117)]


def bars(seq):
    return [[i*STEP,*row] for i,row in enumerate(seq)]


def feed(seq):
    return [dict(time=t,open=o,high=h,low=l,close=c) for t,o,h,l,c in bars(seq)]


class Detector(unittest.TestCase):
    def test_both_directions_and_prefixes(self):
        for model,tail in [('M1',TAIL),('M2',M2)]:
            seq=BASE+tail
            for sign in [1,-1]:
                data=bars(seq if sign==1 else [(220-o,220-l,220-h,220-c) for o,h,l,c in seq])
                for i in range(len(data)):
                    self.assertFalse(tct.detect(data[:i],STEP))
                hit,=tct.detect(data,STEP)
                self.assertEqual(hit[:2],(model,sign))
                self.assertEqual(hit[3][-1],'sweep' if model=='M2' else 'deviation')

    def test_rejections(self):
        for i,row in [(8,(106,108,90,91)),(8,(106,121,98,102)),
                      (-2,(104,106,98,101)),(-1,(101,116,100,113))]:
            seq=BASE+TAIL
            seq[i]=row
            self.assertFalse(tct.detect(bars(seq),STEP))
        self.assertFalse(tct.detect(bars(BASE+TAIL)[1:6]+bars(BASE+TAIL)[7:],STEP))
        self.assertFalse(tct.detect(bars(BASE+M2[-4:]),STEP))

    def test_zone_only(self):
        seq=BASE[:9]+[(102,111,101,110),(110,114,109,113)]+M2[-4:]
        hit,=tct.detect(bars(seq),STEP)
        self.assertEqual((hit[0],hit[3][-1]),('M2','zone'))

    def test_reclaim(self):
        self.assertEqual(tct.reclaim([(102,104,97,99),(99,108,96,105)],0,100,120),1)
        self.assertIsNone(tct.reclaim([(102,104,97,99)]*2,0,100,120))


class Forward(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        lab.init(self.db)
        lab.init(self.db)

    def test_forward_and_restart(self):
        seq=BASE+M2
        n=len(seq)
        symbol='Intraday TEST'
        for _ in range(2):
            lab.observe(self.db,symbol,feed(seq+[(100,500,10,102)]),n*STEP+1,STEP,True)
        self.assertEqual(self.db.execute("SELECT start,status FROM comparison WHERE model='M2'").fetchall(),
                         [((n+1)*STEP,'Open')])
        seq.extend([(100,500,10,102),(100,150,99,140)])
        lab.observe(self.db,symbol,feed(seq),len(seq)*STEP,STEP,False)
        self.assertEqual(self.db.execute("SELECT entry,gross_r FROM comparison WHERE model='M2'").fetchone(),(100,2))

    def test_costs_once(self):
        self.db.execute("""INSERT INTO comparison(symbol,signal,model,direction,start,status,gross_r,notional_r)
            VALUES('Intraday TEST',0,'M1',1,0,'TP',2,100)""")
        for _ in range(2):
            html=lab.render(self.db,str)
            for net in ('+1.925','+1.887','+1.850'):
                self.assertIn(net,html)
        self.assertEqual(self.db.execute('SELECT gross_r FROM comparison').fetchone()[0],2)

    def test_ranking_threshold(self):
        for model in lab.MODELS:
            for i in range(100):
                self.db.execute("""INSERT INTO comparison(symbol,signal,model,direction,start,status,gross_r,notional_r)
                    VALUES('Swing TEST',?,?,1,?,'Tijd',?,100)""",(i,model,i*lab.DAY,lab.MODELS.index(model)/10))
                if i==98:
                    self.assertNotIn('hoog naar laag',lab.render(self.db,str))
        html=lab.render(self.db,str)
        self.assertEqual(html.count('hoog naar laag'),1)
        self.assertIn('Wyckoff D +0.150 R · Bojan B +0.050 R',html)

    def test_exits(self):
        for d in (1,-1):
            self.assertEqual(lab.outcome({0:(0,100,105,95,101)},0,1,1,d,2)[3],-1)
            self.assertEqual(lab.outcome({},0,1,1,d,2)[0],'Datagat')
            self.assertEqual(lab.outcome({i:(i,100,101,99,100) for i in range(12)},0,12,1,d,2)[0],'Tijd')

    def test_reference_models(self):
        rows=BASE+M2
        t=len(rows)*STEP
        with patch.object(lab.wyckoff,'analyze',return_value={'events':[[0,'SOW',100,t-STEP,'D']]}), patch.object(lab.experiment,'shapes',return_value=[('low','Links',100)]):
            self.assertEqual([x[:2] for x in lab.signals(feed(rows),bars(rows),t,STEP)],
                             [('M2',1),('Bojan B',1),('Wyckoff D',-1)])
