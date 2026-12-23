"""Deterministic, entirely fictional offline demonstration."""
from datetime import datetime, timedelta, timezone
from scanner.models import NewsItem
from scanner.pipeline import Pipeline
from trader.engine import PaperTrader


def run_demo(pipeline: Pipeline, trader: PaperTrader):
    now=datetime(2024,1,8,15,0,tzinfo=timezone.utc)
    def story(suffix,title,topic,status,direction,asset="EXAMPLE"):
        return NewsItem("https://news.example.test/"+suffix,title,topic,status,direction,
                        asset,8,8,now,"synthetic")
    items=[
        story("first?utm_source=demo","Example supply update","supply-update","RUMOR","LONG"),
        story("first","Example supply update","supply-update","RUMOR","LONG"),
        story("official","Example supplier confirms update","supply-update","OFFICIAL","LONG"),
        story("watch","Example market notice","market-notice","RUMOR","WATCHLIST"),
    ]
    # Open on the first event; confirmation has its own event but no duplicate position.
    pipeline.process_items(items[:2],now=now)
    trader.step({"EXAMPLE":100},now=now)
    pipeline.process_items(items[2:],now=now+timedelta(minutes=1))
    trader.step({"EXAMPLE":101},now=now+timedelta(minutes=1))
    trader.step({"EXAMPLE":107},now=now+timedelta(minutes=10))
    return trader.snapshot()
