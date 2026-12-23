from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import http.client
import json
import subprocess
import sys
import threading
import unittest
from scanner.config import Settings,load_settings
from scanner.storage import Store
from scanner.pipeline import Pipeline
from trader.engine import PaperTrader
from trader.demo import run_demo
from trader.dashboard import make_server
from tests.test_dedupe import NOW,item


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/"paper.sqlite")
        self.settings=Settings()
        self.trader=PaperTrader(self.store,self.settings)
        self.pipeline=Pipeline(self.settings,self.store)
    def tearDown(self):
        self.temp.cleanup()
    def test_example_config_and_demo(self):
        self.assertEqual(load_settings(Path("config.example.yaml")),Settings())
        first=run_demo(self.pipeline,self.trader)
        self.assertEqual(len(first["events"]),3)
        self.assertEqual(len(first["trades"]),1)
        self.assertEqual(first["positions"],[])
        self.assertEqual(len({e["id"] for e in first["events"]}),3)
        self.assertIn("duplicate_topic",{e["reason"] for e in first["events"]})
        self.assertEqual(len(self.trader.step({"EXAMPLE":107},now=NOW+timedelta(minutes=10))),0)
        self.assertEqual(first,self.trader.snapshot())
    def test_market_hours_queue_and_expiry(self):
        weekend=datetime(2024,1,6,15,0,tzinfo=timezone.utc)
        self.pipeline.process(item(stamp=weekend),now=weekend)
        self.assertEqual(self.trader.step({"EXAMPLE":100},now=weekend),[])
        self.assertEqual(self.trader.snapshot()["positions"],[])
        self.trader.step({"EXAMPLE":100},now=NOW)
        self.assertEqual(self.trader.snapshot()["events"][0]["reason"],"expired_signal")
    def test_http_dashboard_is_local_and_read_only(self):
        run_demo(self.pipeline,self.trader)
        server=make_server(self.trader,0)
        th=threading.Thread(target=server.serve_forever,daemon=True); th.start()
        def req(path,method="GET",headers=None):
            with self.subTest(path=path):
                conn=http.client.HTTPConnection("localhost",server.server_port,timeout=3)
                try:
                    conn.request(method,path,headers=headers or {})
                    r=conn.getresponse();return r.status,r.read()
                finally:conn.close()
        try:
            for path in ("/","/dashboard.js","/dashboard.css","/api/state"):
                self.assertEqual(req(path)[0],200)
            state=json.loads(req("/api/state")[1]);self.assertEqual(len(state["events"]),3)
            self.assertTrue(state["paper_only"])
            self.assertEqual(req("/api/state","POST")[0],405)
            self.assertEqual(req("/../scanner/config.py")[0],404)
            self.assertEqual(req("/",headers={"Host":"example.test"})[0],403)
        finally:
            server.shutdown();server.server_close();th.join()
    def test_cli_demo_subprocess(self):
        r=subprocess.run([sys.executable,"-m","scanner","--demo"],check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(r.stdout)["events"],3)
