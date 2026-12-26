"""Reproduce scanner/dashboard contention on a real temporary SQLite file."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
import tempfile
import threading
import time as clock
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

import bot
import context15
import live
import paper
import scanner
import wyckoff


def request(route, form=None):
    body=urlencode(form) if form else ''
    method='POST' if form else 'GET'
    raw=(f'{method} {route} HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nOrigin: {bot.url}\r\n'
         f'Content-Length: {len(body)}\r\n\r\n{body}')
    out=BytesIO()
    class Socket:
        def makefile(self,*args): return BytesIO(raw.encode())
        def sendall(self,b): out.write(b)
    bot.Handler(Socket(),('127.0.0.1',99),None)
    return int(out.getvalue().split()[1]),out.getvalue()


class Parallel(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name)
        for obj,key,value in [(bot,'path',self.root/'journal.sqlite3'),(live,'DATA',self.root),
                              (live,'HA',False),(live,'bars',{}),(live,'prices',{}),
                              (context15,'samples',{}),(scanner,'analysis_frames',{}),
                              (scanner,'watch',()),(scanner,'charts',{}),(scanner,'status',''),
                              (scanner,'observations',()),(wyckoff,'snapshot',{})]:
            self.enterContext(patch.object(obj,key,value))
        with closing(sqlite3.connect(bot.path)) as db,db:
            db.execute("CREATE TABLE old_data(value INTEGER)")
            db.execute("INSERT INTO old_data VALUES(7)")
            db.commit()
            bot.init(db)
            bot.init(db)

    def test_reports_on_demand(self):
        with patch.object(bot.research,'render',side_effect=AssertionError):
            code,html=request('/')
            self.assertEqual(code,200)
            self.assertIn(b'data-report="research"',html)
        with bot.report_lock:
            self.assertEqual(request('/report/research')[0],503)
            self.assertEqual(request('/')[0],200)
        for name in bot.REPORTS:
            code,data=request('/report/'+name)
            self.assertEqual(code,200)
            self.assertIn(f'<section id="{name}"'.encode(),data)
        self.assertEqual(request('/report/unknown')[0],404)

    def test_reader_during_write(self):
        with bot.write() as writer:
            writer.execute('UPDATE old_data SET value=9')
            with bot.reader() as db:
                self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0],'wal')
                self.assertEqual(db.execute('SELECT value FROM old_data').fetchone()[0],7)
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute('DELETE FROM old_data')
            for path in ('/','/live','/onderzoek.csv'):
                self.assertEqual(request(path)[0],200)
        with bot.reader() as db:
            self.assertEqual(db.execute('SELECT value FROM old_data').fetchone()[0],9)

    def test_live_stop_read_only(self):
        pair='Intraday PF_XBTUSD'
        s=paper.STEP
        with bot.write() as db:
            db.execute("""INSERT INTO trials(symbol,method,c3,side,seen,entry,stop,target,zone)
                VALUES(?,'B',?,'low',?,100,95,110,'')""",(pair,s,s))
        live.bars['PF_XBTUSD','15m']=[s,100,103,94,99,True]
        with bot.reader() as db:
            self.assertIn('SL geraakt',paper.dashboard(db,s+100)['blocked'][0][2])
            self.assertEqual(db.total_changes,0)
            hits=context15.live_hits(db,s+100)
        self.assertEqual(len(hits),1)
        with bot.write() as db:
            context15.invalidate(db,*hits[0])
        with bot.reader() as db:
            self.assertFalse(context15.live_hits(db,s+100))
            self.assertEqual(db.execute('SELECT count(*) FROM invalid_paper').fetchone()[0],1)

    def test_busy_http(self):
        with patch.object(bot,'reader',side_effect=sqlite3.OperationalError('database is locked')),patch('builtins.print'):
            for route in ('/','/live','/onderzoek.csv'):
                code,data=request(route)
                self.assertEqual(code,503)
                self.assertIn(b'Retry-After: 3',data)
        with patch.object(bot,'write',side_effect=sqlite3.OperationalError('database is locked')),patch('builtins.print'):
            self.assertEqual(request('/',dict(csrf=bot.key,examples=1))[0],503)

    def test_scanner_with_four_tabs(self):
        class Done(BaseException): pass
        start=threading.Barrier(5)
        def feed(route):
            if 'tickers' in route:
                return {'tickers':[dict(symbol=f'PF_TEST{i}USD',tag='perpetual',suspended=False,
                                        volumeQuote=i+1) for i in range(20)]}
            step=live.steps[route.split('/')[-1].split('?')[0]]
            end=int(route.split('from=')[1])*1000+98*step
            rows=[dict(time=end+i*step,open=100,high=101,low=99,close=100) for i in range(-98,1)]
            for bar,(o,h,l,c) in zip(rows[-4:],[(100,106,99,100),(100,105,97,102),
                                               (102,105,101,103),(103,105,102,104)]):
                bar.update(open=o,high=h,low=l,close=c)
            return {'candles':rows}
        class Clock:
            time=staticmethod(lambda: 1800000010)
            localtime=staticmethod(clock.localtime)
            strftime=staticmethod(clock.strftime)
            @staticmethod
            def sleep(seconds):
                if seconds>1: raise Done
        def tab():
            start.wait(timeout=10)
            for _ in range(5):
                for route in ('/','/live','/onderzoek.csv'):
                    self.assertEqual(request(route)[0],200)
                self.assertEqual(request('/',dict(csrf=bot.key,examples=1))[0],303)
        with patch.object(scanner,'time',Clock),patch.object(scanner,'get',feed),patch.object(scanner,'follow',bot.follow),patch.dict(live.options,markets=20),ThreadPoolExecutor(4) as pool:
            tabs=[pool.submit(tab) for _ in range(4)]
            start.wait(timeout=10)
            with self.assertRaises(Done):
                scanner.run(bot.save,bot.submit,bot.measure,bot.tracking)
            for task in tabs: task.result()
        self.assertIn('40/40',scanner.status)
        self.assertIn('· 0 fouten · 0 meetfouten',scanner.status)
        with bot.reader() as db:
            self.assertEqual(db.execute('SELECT count(DISTINCT symbol) FROM research').fetchone()[0],40)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
