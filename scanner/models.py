"""Validated, source-independent market-event records."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
from urllib.parse import urlsplit
from scanner.hashing import normalize_title, normalize_topic_key


@dataclass(frozen=True)
class NewsItem:
    url: str
    title: str
    topic_key: str
    status: str
    direction: str
    asset: str
    impact: int
    credibility: int
    published_at: datetime
    source: str = "import"

    def __post_init__(self):
        parts = urlsplit(self.url)
        if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
            raise ValueError("Expected a credential-free HTTP(S) URL")
        if len(self.url) > 2048 or len(self.title) > 500 or not normalize_title(self.title):
            raise ValueError("Invalid URL/title length")
        if not normalize_topic_key(self.topic_key) or len(self.topic_key) > 80:
            raise ValueError("Invalid topic")
        if self.status not in {"RUMOR", "LEAK", "OFFICIAL"}:
            raise ValueError("Invalid status")
        if self.direction not in {"LONG", "SHORT", "WATCHLIST"}:
            raise ValueError("Invalid direction")
        if not re.fullmatch(r"[A-Z][A-Z0-9._-]{0,15}", self.asset):
            raise ValueError("Invalid asset")
        if type(self.impact) is not int or type(self.credibility) is not int or not (1 <= self.impact <= 10 and 1 <= self.credibility <= 10):
            raise ValueError("Invalid score")
        if self.published_at.tzinfo is None:
            raise ValueError("Timestamp must include a timezone")
        if not self.source or len(self.source) > 100:
            raise ValueError("Invalid source label")

    @classmethod
    def from_dict(cls, data):
        values = dict(data)
        values["published_at"] = datetime.fromisoformat(values["published_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
        return cls(**values)
