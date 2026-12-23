"""Original normalization regression and concurrent transactional event dedupe."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scanner.hashing import normalize_title,normalize_url,title_hash,url_hash
from scanner.storage import Store
from scanner.config import Settings
from scanner.models import NewsItem
from scanner.pipeline import Pipeline
from trader.engine import PaperTrader

NOW=datetime(2024,1,8,15,0,tzinfo=timezone.utc)
def item(suffix="a",title="Example supply update",topic="supply-update",status="RUMOR",stamp=NOW):
    return NewsItem("https://news.example.test/"+suffix,title,topic,status,"LONG","EXAMPLE",8,8,stamp,"synthetic")


class DedupeTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.path=Path(self.temp.name)/"test.sqlite"
        self.store=Store(self.path)
        self.settings=Settings()
        self.pipe=Pipeline(self.settings,self.store)
    def tearDown(self):
        self.temp.cleanup()
    def test_normalization_original(self):
        self.assertEqual(normalize_url("https://Example.com/a/?utm_source=x&id=1#frag"),
                         normalize_url("https://example.com/a?id=1"))
        self.assertEqual(url_hash("https://Example.com/a/?utm_source=x"),url_hash("https://example.com/a"))
        self.assertEqual(normalize_title("Example 🚀 ETF!!!"),normalize_title("example etf"))
        self.assertEqual(title_hash("Example: Market Notice"),title_hash("example market notice"))
    def test_duplicate_url_title_topic_and_upgrade(self):
        self.assertEqual(self.pipe.process(item("a?utm_source=x"),now=NOW),"alert")
        self.assertEqual(self.pipe.process(item(),now=NOW),"filtered_duplicate")
        self.assertEqual(self.pipe.process(item("b",topic="other"),now=NOW),"filtered_duplicate")
        self.assertEqual(self.pipe.process(item("c","Different title",status="LEAK"),now=NOW),"filtered_duplicate")
        self.assertEqual(self.pipe.process(item("d","Confirmed update",status="OFFICIAL"),now=NOW),"upgrade")
        self.assertEqual(self.pipe.process(item("e","Repeated confirmation",status="OFFICIAL"),now=NOW),"filtered_duplicate")
    def test_freshness_boundary(self):
        self.assertEqual(self.pipe.process(item(stamp=NOW-timedelta(minutes=60,seconds=1)),now=NOW),"filtered_stale")
        self.assertEqual(self.pipe.process(item(stamp=NOW-timedelta(minutes=60)),now=NOW),"alert")
    def test_multi_writer_scanner_and_trader_dedup(self):
        trader=PaperTrader(self.store,self.settings)
        tasks=[("scan",i) if i%2==0 else ("trade",i) for i in range(32)]
        def simultaneous(task):
            what,i=task
            if what=="scan":
                return Pipeline(self.settings,self.store).process(item(str(i),title=f"Story {i}"),now=NOW)
            return trader.step({"EXAMPLE":100},now=NOW)
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes=list(pool.map(simultaneous,tasks))
        trader.step({"EXAMPLE":100},now=NOW)
        self.assertEqual(outcomes.count("alert"),1)
        state=trader.snapshot()
        self.assertEqual(len(state["events"]),1)
        self.assertEqual(len(state["positions"]),1)
        # Reopening reproduces persisted state, no duplicate fill.
        reopened=PaperTrader(Store(self.path),self.settings)
        self.assertEqual(reopened.step({"EXAMPLE":100},now=NOW),[])
        self.assertEqual(len(reopened.snapshot()["positions"]),1)
    def test_failed_write_rolls_back_and_next_writer_recovers(self):
        with self.assertRaises(RuntimeError):
            with self.store.transaction() as db:
                db.execute("INSERT INTO topics VALUES (?,?)",("temp","RUMOR"))
                raise RuntimeError("forced rollback")
        with self.store.transaction(write=False) as db:
            self.assertIsNone(db.execute("SELECT * FROM topics WHERE topic='temp'").fetchone())
        self.assertEqual(self.pipe.process(item(),now=NOW),"alert")
