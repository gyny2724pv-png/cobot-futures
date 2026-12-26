import unittest,live,bot,sqlite3,tempfile,threading,json,re
from unittest.mock import patch
from http.client import HTTPConnection
from urllib.parse import urlencode
from pathlib import Path
from contextlib import closing
class TestFeed(unittest.TestCase):
    def setUp(self):
        live.bars.clear();live.prices.clear()
        self.p='PF_XBTUSD'
        self.t=1800000000000
    def tick(self,t,x):
        return dict(feed='trade',time=t,price=x,product_id=self.p)
    def test_snapshot(self):
        t=self.t
        live.ingest(dict(feed='trade_snapshot',trades=[self.tick(t+2,105),self.tick(t,101)]),[self.p],t+3)
        live.ingest(self.tick(t+1,99),[self.p],t+3)
        self.assertEqual(live.bars[self.p,'15m'],[t,101,105,101,105,False])
    def test_rollover(self):
        t=self.t
        for tm,v in [(t,93),(t+1,101),(t+900000,95)]:
            live.ingest(self.tick(tm,v),[self.p],tm)
        self.assertEqual(live.bars[self.p,'15m'][1:5],[95]*4)
        self.assertEqual(live.bars[self.p,'1h'][1:5],[93,101,93,95])
    def test_seed(self):
        t=self.t
        live.seed(self.p,'1h',[dict(time=t,open=91,high=112,low=88,close=98)],t)
        live.ingest(self.tick(t+1,114),[self.p],t+1)
        self.assertEqual(live.bars[self.p,'1h'],[t,91,114,88,114,True])
    def test_filter(self):
        live.ingest(self.tick(self.t,10),[],self.t)
        self.assertFalse(live.prices)
    def test_ingress(self):
        with patch.object(live,'HA',True):
            h=object.__new__(bot.Handler)
            h.client_address=('127.0.0.1',1)
            self.assertFalse(h.local())
            h.client_address=('172.30.32.2',1)
            self.assertTrue(h.local())
    def test_http(self):
        with tempfile.TemporaryDirectory() as d:
            bot.path=Path(d)/'journal.sqlite3'
            with closing(sqlite3.connect(bot.path)) as db: bot.init(db)
            from io import BytesIO
            def req(path='/',form=None):
                body=urlencode(form) if form else ''
                head=('GET' if form is None else 'POST')+' '+path+' HTTP/1.1'
                raw=f'{head}\r\nHost: 127.0.0.1:8765\r\nOrigin: {bot.url}\r\nContent-Length: {len(body)}\r\n\r\n{body}'
                output=BytesIO()
                class Request:
                    def makefile(self,*args): return BytesIO(raw.encode())
                    def sendall(self,b): output.write(b)
                bot.Handler(Request(),('127.0.0.1',99),None)
                hdr,data=output.getvalue().decode().split('\r\n\r\n',1)
                return int(hdr.split()[1]),data
            code,html=req()
            self.assertEqual(code,200)
            self.assertIn('Onderzoek · 1.8.3',html)
            self.assertIn('version;symbol',req('/onderzoek.csv')[1])
            self.assertEqual(req('/onbekend.csv')[0],404)
            self.assertIn('stats',json.loads(req('/live')[1]))
            self.assertEqual(req(form={'examples':1})[0],403)
            key=re.search('name="csrf" value="([^"]+)"',html)[1]
            self.assertEqual(req(form=dict(csrf=key,examples=1))[0],303)
            self.assertIn('Zonevoorstellen (2)',req()[1])
            self.assertEqual(req('/tv/test')[0],404)
