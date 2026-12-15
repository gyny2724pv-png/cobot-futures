import sqlite3
import tempfile
import unittest
import bot
import paper

S = paper.STEP
SYM = 'Intraday PF_XBTUSD'


class PaperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name+'/journal.sqlite3'
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.db.execute("""INSERT INTO trials(symbol,c3,seen,method,entry,stop,target,zone,side)
                         VALUES(?,?,?,'B',100,95,110,'','low')""",(SYM,S,S))

    def enter(self):
        self.assertTrue(paper.approve(self.db,1,S+100))

    def scan(self,h,l,o=100,t=2,seen=3):
        paper.observe(self.db,SYM,[dict(time=t*S,open=o,high=h,low=l,close=o)],seen*S)

    def state(self):
        return self.db.execute('SELECT status,pnl FROM paper').fetchone()

    def test_expired(self):
        self.assertFalse(paper.approve(self.db,1,2*S))

    def test_duplicate(self):
        self.enter()
        self.assertFalse(paper.approve(self.db,1,S+200))

    def test_future_only(self):
        self.enter()
        self.scan(150,80,t=1,seen=1)
        self.assertEqual(self.state(),('Wacht',None))
        self.scan(115,98,seen=2)
        self.assertEqual(self.state(),('Open',None))

    def test_restart_long(self):
        self.enter()
        self.scan(111,99,o=102)
        self.db.commit()
        self.db.close()
        self.db=sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        bot.init(self.db)
        self.scan(117,98,t=3,seen=4)
        self.scan(117,98,t=3,seen=4)
        self.assertEqual(paper.balance(self.db),1020)
        self.assertIn('Gerealiseerd € +20.00',bot.page(self.db))
        self.assertEqual(self.db.execute('SELECT outcome FROM trials').fetchone(),('Open',))

    def test_short(self):
        self.db.execute("UPDATE trials SET side='high',stop=105,target=90")
        self.enter()
        self.scan(104,89)
        self.assertEqual(self.state(),('TP',20))

    def test_gap(self):
        self.enter()
        self.scan(103,97)
        self.scan(98,89,o=90,t=3,seen=4)
        self.assertEqual(self.state(),('SL',-20))

    def test_both(self):
        self.enter()
        self.scan(112,91)
        self.assertEqual(self.state(),('SL · beide',-10))

    def test_invalid_open(self):
        self.enter()
        self.scan(99,90,o=92)
        self.assertEqual(self.state(),('Vervallen',None))

    def test_missing(self):
        self.enter()
        self.scan(110,90,t=3,seen=4)
        self.assertEqual(self.state(),('Datagat',None))

    def test_quarter_boundary(self):
        before = paper.dashboard(self.db,2*S-1)
        self.assertEqual(before['deadline'],2*S)
        self.assertEqual(len(before['offers']),1)
        self.assertFalse(paper.dashboard(self.db,2*S)['offers'])
        self.assertEqual(len(paper.history(self.db,2*S)),1)
        self.assertFalse(paper.history(self.db,98*S))

    def test_approved_not_archived(self):
        self.enter()
        self.assertFalse(paper.history(self.db,2*S))
        self.assertEqual(paper.dashboard(self.db,2*S)['positions'][0][-1],'Wacht')
        self.scan(104,96,seen=2)
        self.assertEqual(paper.dashboard(self.db,2*S)['positions'][0][2:5],(100,95,110))

    def test_opposite_directions(self):
        self.db.execute("""INSERT INTO trials(symbol,c3,seen,method,entry,stop,target,zone,side)
                         VALUES(?,?,?,'B',100,105,90,'','high')""",(SYM,S,S))
        self.assertEqual(len(paper.dashboard(self.db,S)['offers']),2)
        self.enter()
        self.assertFalse(paper.approve(self.db,2,S+101))

    def test_history_excludes_rejected_measurements(self):
        self.db.execute("UPDATE trials SET outcome='Grens al geraakt'")
        self.assertFalse(paper.history(self.db,2*S))
