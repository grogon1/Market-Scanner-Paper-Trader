"""Explicit local JSON input and optional operator-selected HTTPS RSS; no news/broker credentials."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import json
import xml.etree.ElementTree as ET
import urllib.request
from urllib.parse import urlsplit
from scanner.hashing import title_hash
from scanner.models import NewsItem


def read_json(path: Path):
    if path.stat().st_size > 1024*1024:
        raise ValueError("Input file too large")
    data=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data,list) or len(data)>1000:
        raise ValueError("Expected up to 1000 input events")
    return [NewsItem.from_dict(row) for row in data]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def read_rss(url):
    # URL is from a trusted local configuration, never supplied by a dashboard client.
    req = urllib.request.Request(url,headers={"User-Agent":"PaperMarketMonitor/0.1"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as rsp:
        raw = rsp.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError("RSS response exceeds limit")
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML declarations are not supported")
    root=ET.fromstring(raw)
    items=[]
    for node in root.findall(".//item")[:100]:
        title=node.findtext("title") or ""
        link=node.findtext("link") or ""
        date=node.findtext("pubDate") or ""
        try:
            stamp=parsedate_to_datetime(date)
            # Unscored RSS is WATCHLIST only, never an automated trade.
            items.append(NewsItem(link,title,title_hash(title)[:48],"RUMOR","WATCHLIST",
                                  "EXAMPLE",5,6,stamp, urlsplit(url).hostname or "rss"))
        except (ValueError,TypeError):
            continue
    return items
