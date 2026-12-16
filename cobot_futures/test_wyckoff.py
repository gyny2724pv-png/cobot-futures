import sqlite3
import tempfile
import unittest
from pathlib import Path
import wyckoff as w

STEP=w.STEPS['1h']


def sample():
    values=[135,132,129,126,123,119,115,111,103,109,117,112,105,110,115,106,103,110,114,123,126,122,121,126]
    rows=[]
    for i,c in enumerate(values):
        o=values[i-1] if i else 138
        # Narrow bodies with variable wicks for clearly separated pivots.
        o=(o+c)/2
        h=120 if i==10 else max(o,c)+1
        l={8:100,12:102,16:97,22:120}.get(i,min(o,c)-1)
        rows.append([i*STEP,o,h,l,c])
    return rows


class Wyckoff(unittest.TestCase):
    def test_both_directions(self):
        for short in (False,True):
            rows=sample()
            if short:
                rows=[[t,240-o,240-l,240-h,240-c] for t,o,h,l,c in rows]
            for n,p in [(12,'A'),(14,'B'),(17,'C'),(20,'D'),(23,'D'),(24,'E')]:
                s=w.analyze(rows,'1h',n*STEP)
                self.assertEqual(s.get('phase'),p,s)
                self.assertEqual(s,w.analyze(rows[:n],'1h',n*STEP))
            self.assertEqual([e[1] for e in s['events']],['BC?','AR','ST','UTAD?','SOW','LPSY','↓'] if short else ['SC?','AR','ST','Spring?','SOS','BU','↑'])
    def test_internal(self):
        r=sample()
        r[16][1:]=[106,107,104,105]
        self.assertEqual(w.analyze(r,'1h',18*STEP)['events'][-1][1],'LPS?')
    def test_fail(self):
        r=sample()
        r[20][1:]=[123,124,111,112]
        self.assertNotIn(w.analyze(r,'1h',21*STEP).get('phase'),('D','E'))
    def test_gap(self):
        for i in [3,-1]:
            r=sample()
            r.pop(i)
            self.assertIn('Datagat',w.analyze(r,'1h',24*STEP)['reason'])
    def test_log(self):
        self.addCleanup(setattr,w,'snapshot',w.snapshot)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.sqlite3'
            r=sample()
            for _ in range(2):
                w.observe({'X':{'1h':r}},24*STEP,p)
                r[-1][1:]=[120,121,110,111]
                self.assertEqual(w.snapshot['X']['1h']['phase'],'E')
            with sqlite3.connect(p) as db:
                self.assertEqual(db.execute('select count(*) from observations').fetchone()[0],1)
            db.close()
    def test_expiry(self):
        r=sample()[:17]
        r.extend([[i*STEP,110,115,108,111] for i in range(17,23)])
        self.assertEqual(w.analyze(r,'1h',23*STEP)['phase'],'B')
    def test_frames(self):
        for tf,step in w.STEPS.items():
            r=[[i*step,*b[1:]] for i,b in enumerate(sample())]
            self.assertEqual(w.analyze(r,tf,len(r)*step)['phase'],'E')
            self.assertNotIn('phase',w.analyze(r[:8],tf,8*step))
            r[-1][2]=0
            self.assertNotIn('phase',w.analyze(r,tf,len(r)*step))
