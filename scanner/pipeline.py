"""Stage-one freshness and deterministic URL/title dedupe, then topic/status gating."""
from datetime import datetime, timedelta, timezone
from scanner.config import Settings
from scanner.hashing import normalize_topic_key, title_hash, url_hash, sha256_text
from scanner.models import NewsItem
from scanner.storage import Store


def is_upgrade(previous, current):
    return previous in ("RUMOR", "LEAK") and current == "OFFICIAL"


class Pipeline:
    def __init__(self, settings: Settings, store: Store):
        self.settings = settings
        self.store = store

    def process(self, item: NewsItem, *, now: datetime | None = None):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Use timezone-aware evaluation times")
        age = now - item.published_at
        if age > timedelta(minutes=self.settings.max_age_minutes) or age < -timedelta(minutes=1):
            return "filtered_stale"
        url, title, topic = url_hash(item.url), title_hash(item.title), normalize_topic_key(item.topic_key)
        with self.store.transaction() as db:
            if db.execute("SELECT 1 FROM observations WHERE url_hash=?", (url,)).fetchone():
                return "filtered_duplicate"
            previous = db.execute("SELECT status FROM topics WHERE topic=?", (topic,)).fetchone()
            same_title = db.execute("SELECT status FROM observations WHERE title_hash=?", (title,)).fetchall()
            upgrade = previous is not None and is_upgrade(previous["status"], item.status)
            if previous is not None and not upgrade:
                decision = "filtered_duplicate"
            elif same_title and not upgrade:
                decision = "filtered_duplicate"
            elif item.impact < self.settings.min_impact or item.credibility < self.settings.min_credibility:
                decision = "filtered_threshold"
            else:
                decision = "upgrade" if upgrade else "alert"
                event_id = sha256_text(topic + ":" + decision)
                db.execute("INSERT INTO events(id,topic,status,kind,title,asset,direction,impact,credibility,source,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (event_id, topic, item.status, decision, item.title, item.asset, item.direction,
                     item.impact, item.credibility, item.source, now.isoformat())).close()
                db.execute("INSERT INTO topics VALUES (?,?) ON CONFLICT(topic) DO UPDATE SET status=excluded.status",
                           (topic,item.status)).close()
            db.execute("INSERT INTO observations VALUES (?,?,?,?,?)",
                       (url,title,topic,item.status,decision)).close()
            return decision

    def process_items(self, items, *, now=None):
        # Apply rumor before confirmation inside a batch; IDs remain stable across retries.
        return [self.process(item,now=now) for item in sorted(items,key=lambda item:item.status=="OFFICIAL")]
