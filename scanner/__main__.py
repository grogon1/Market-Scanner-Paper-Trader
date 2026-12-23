"""Offline demo or explicit input import. No live trading mode exists."""
from argparse import ArgumentParser
from datetime import datetime,timezone
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from scanner.config import load_settings
from scanner.pipeline import Pipeline
from scanner.sources import read_json,read_rss
from scanner.storage import Store
from trader.demo import run_demo
from trader.dashboard import make_server
from trader.engine import PaperTrader


def main():
    parser=ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo",action="store_true",help="isolated synthetic demo")
    mode.add_argument("--input",type=Path,help="local JSON event file")
    mode.add_argument("--rss",action="store_true",help="read explicitly configured RSS once, WATCHLIST only")
    parser.add_argument("--config",type=Path,default=os.environ.get("PAPER_MARKET_CONFIG") or None)
    parser.add_argument("--db",type=Path,help="required for persistent import; use a new dedicated database")
    parser.add_argument("--quotes",type=Path,help="JSON map of synthetic/input symbol prices")
    parser.add_argument("--serve",action="store_true")
    parser.add_argument("--port",type=int,default=8810)
    args=parser.parse_args()
    settings=load_settings(args.config)
    if args.demo and (args.db or args.quotes):
        parser.error("Demo uses a disposable database and synthetic quotes only")
    if not args.demo and not args.db:
        parser.error("Choose a dedicated database path for the public edition")
    with TemporaryDirectory(prefix="paper-market-") as temp:
        store=Store(args.db or Path(temp)/"demo.sqlite")
        trader=PaperTrader(store,settings)
        pipeline=Pipeline(settings,store)
        if args.demo:
            snapshot=run_demo(pipeline,trader)
        else:
            now=datetime.now(timezone.utc)
            items=read_json(args.input) if args.input else [item for url in settings.rss_urls for item in read_rss(url)]
            pipeline.process_items(items,now=now)
            if args.quotes and args.quotes.stat().st_size>1048576:
                parser.error("Quote file too large")
            quotes=json.loads(args.quotes.read_text()) if args.quotes else {}
            if not isinstance(quotes,dict):
                parser.error("Quotes must be a JSON mapping")
            trader.step(quotes,now=now)
            snapshot=trader.snapshot()
        print(json.dumps({"paper_only":True,"events":len(snapshot["events"]),"trades":len(snapshot["trades"]),"equity":snapshot["equity"]}),flush=True)
        if args.serve:
            print(f"Dashboard: http://localhost:{args.port}",flush=True)
            with make_server(trader,args.port) as httpd:
                try:
                    httpd.serve_forever()
                except KeyboardInterrupt:
                    pass

if __name__=="__main__":
    main()
