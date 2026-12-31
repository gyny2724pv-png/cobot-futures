import sqlite3
import tempfile
import unittest
import bot
import paper
import context15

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

        self.rows=[dict(time=i*S,open=100,high=104,low=96,close=100) for i in range(-26,2)]
        context15.sample(self.db,SYM,self.rows,S)
        self.addCleanup(context15.samples.clear)

    def enter(self):
        self.assertTrue(paper.approve(self.db,1,S+100))

    def scan(self,h,l,o=100,t=2,seen=3):
        paper.observe(self.db,SYM,[self.rows[-1],dict(time=t*S,open=o,high=h,low=l,close=o)],seen*S)

    def state(self):
        return self.db.execute('SELECT status,pnl FROM paper').fetchone()

    def test_follow_paper_after_restart(self):
        import quality
        self.enter()
        self.scan(111,94)
        bot.init(self.db)
        bars={i*S:[i*S,100,111 if i==22 else 101,99,100] for i in range(3,23)}
        for slot in (5,5,23,24):
            quality.follow_paper(self.db,SYM,slot*S,bars)
        self.assertEqual(self.db.execute('SELECT steps,hit FROM paper_follow').fetchone(),(20,1))
        self.assertIn('1/1',quality.paper_stats(self.db))

    def test_expired(self):
        self.assertFalse(paper.approve(self.db,1,2*S))

    def test_duplicate(self):
        self.enter()
        self.assertFalse(paper.approve(self.db,1,S+200))

    def test_future_only(self):
        self.enter()
        self.scan(103,97,t=1,seen=1)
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
        self.assertEqual(paper.balance(self.db),1019.52)
        self.assertIn('Gerealiseerd € +19.52',bot.page(self.db))
        self.assertEqual(self.db.execute('SELECT outcome FROM trials').fetchone(),('Open',))

    def test_short(self):
        self.db.execute("UPDATE trials SET side='high',stop=105,target=90")
        self.enter()
        self.scan(104,89)
        self.assertEqual(self.state(),('TP',19.34))

    def test_gap(self):
        self.enter()
        self.scan(103,97)
        self.scan(98,89,o=90,t=3,seen=4)
        self.assertEqual(self.state(),('SL',-19.34))

    def test_both(self):
        self.enter()
        self.scan(112,91)
        self.assertEqual(self.state(),('SL · beide',-9.67))
        self.assertEqual(self.db.execute('SELECT costs,net FROM paper_cost').fetchone(),(.33,-10))

    def test_expensive_open_after_approval(self):
        self.enter()
        self.scan(97,95.1,o=95.5)
        self.assertIn('Kosten boven',self.state()[0])
        self.assertEqual(paper.balance(self.db),1000)
        self.assertEqual(self.db.execute('SELECT count(*) FROM paper_cost').fetchone()[0],0)

    def test_filter_before_approval(self):
        from unittest.mock import patch
        with patch.dict(paper.exits.live.options,{'fee_bps':8}):
            self.assertFalse(paper.dashboard(self.db,S+100)['offers'])
            self.assertFalse(paper.approve(self.db,1,S+100))

    def test_invalid_open(self):
        self.enter()
        self.scan(99,90,o=92)
        self.assertEqual(self.state(),('Vervallen',None))

    def test_missing(self):
        self.enter()
        self.scan(110,90,t=3,seen=4)
        self.assertEqual(self.state(),('Datagat',None))

    def test_quarter_boundary(self):
        context15.sample(self.db,SYM,self.rows,2*S-10)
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

    def test_algo_short_stop_before_approval(self):
        self.db.execute("""UPDATE trials SET side='high',entry=0.10093,
                            stop=0.1012306,target=0.1003288""")
        bar=self.rows[-1]
        bar.update(open=.10093,low=.10085,high=.1013,close=.1013)
        context15.sample(self.db,SYM,self.rows,S+100)
        self.assertFalse(paper.approve(self.db,1,S+110))
        self.assertIn('SL geraakt',paper.dashboard(self.db,S+120)['blocked'][0][2])
        self.assertEqual(self.db.execute('SELECT outcome FROM trials').fetchone(),('Open',))

    def test_stop_touch_then_recovery(self):
        from unittest.mock import patch
        with patch.dict(context15.live.bars,{('PF_XBTUSD','15m'):[S,100,103,95,101,True]}):
            self.assertFalse(paper.approve(self.db,1,S+10))
        self.assertFalse(paper.dashboard(self.db,S+100)['offers'])

    def test_stop_after_approval(self):
        self.enter()
        self.rows[-1]['low']=95
        context15.sample(self.db,SYM,self.rows,S+200)
        self.assertEqual(self.state(),('SL vóór instap',None))
        self.assertEqual(paper.balance(self.db),1000)

    def test_closed_waiting_bar_checked_without_live_view(self):
        self.enter()
        self.rows[-1]['low']=94
        self.scan(111,99)
        self.assertEqual(self.state(),('SL vóór instap',None))

    def test_gap_in_context(self):
        context15.sample(self.db,SYM,self.rows[1:],S+1)
        self.assertFalse(paper.approve(self.db,1,S+2))
        self.assertIn('Datagat',paper.dashboard(self.db,S+2)['blocked'][0][2])
        context15.sample(self.db,SYM,self.rows,S+3)
        self.assertTrue(paper.approve(self.db,1,S+4))

    def test_stale_data(self):
        self.assertFalse(paper.approve(self.db,1,S+60001))
        self.assertFalse(paper.approve(self.db,1,S+10,()))

    def test_range_and_score(self):
        self.rows[6]['low']=94
        self.rows[15]['high']=106
        self.rows[25]['low']=93
        self.rows[26].update(high=106,close=105)
        ctx=context15.context([context15.candle(b) for b in self.rows[:-1]])
        self.assertEqual((ctx['eq'],ctx['pl'][1],ctx['ph'][1]),(100,94,106))
        self.assertEqual(sum(context15.score(ctx,'low','Demand',99).values()),4)
        self.assertFalse(context15.score(ctx,'high','',99)['Premium'])
        self.assertFalse(context15.score(ctx,'high','',107)['Premium'])

    def test_xbt_display_does_not_change_watch(self):
        from unittest.mock import patch
        with patch.object(bot.scanner,'watch',('PF_ETHUSD',)):
            self.assertEqual(bot.scanner.display_markets(),('PF_XBTUSD','PF_ETHUSD'))
            self.assertEqual(bot.scanner.watch,('PF_ETHUSD',))
        html=bot.page(self.db)
        self.assertIn("pair=bitcoin",html)
        self.assertNotIn('@boot',html)
