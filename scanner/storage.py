"""Atomic scanner memory + outbox. No shared async connection or open cursor crosses threads."""
from contextlib import contextmanager, closing
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    url_hash TEXT PRIMARY KEY, title_hash TEXT NOT NULL, topic TEXT NOT NULL,
    status TEXT NOT NULL, decision TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS title_idx ON observations(title_hash);
CREATE TABLE IF NOT EXISTS topics (topic TEXT PRIMARY KEY, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, status TEXT NOT NULL, kind TEXT NOT NULL,
    title TEXT NOT NULL, asset TEXT NOT NULL, direction TEXT NOT NULL,
    impact INTEGER NOT NULL, credibility INTEGER NOT NULL, source TEXT NOT NULL,
    created_at TEXT NOT NULL, consumed INTEGER DEFAULT 0,
    UNIQUE (topic, kind)
);
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK(id=1), cash REAL NOT NULL, day TEXT,
    day_start_equity REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL, topic TEXT NOT NULL,
    asset TEXT NOT NULL, direction TEXT NOT NULL, notional REAL NOT NULL, qty REAL NOT NULL,
    entry REAL NOT NULL, stop REAL NOT NULL, take REAL NOT NULL, entry_fee REAL NOT NULL,
    opened_at TEXT NOT NULL, mark REAL NOT NULL, closed_at TEXT, exit REAL, pnl REAL, reason TEXT
);
CREATE TABLE IF NOT EXISTS trade_events (
    event_id TEXT PRIMARY KEY, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS curve (
    ts TEXT PRIMARY KEY, equity REAL NOT NULL
);
"""


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL").close()
            db.executescript(SCHEMA).close()

    def connect(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=5000").close()
        return db

    @contextmanager
    def transaction(self, *, write=True):
        """Begin IMMEDIATE before reads if writing; every cursor/connection closes in-thread."""
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN").close()
            try:
                yield db
                db.commit()
            except BaseException:
                if db.in_transaction:
                    db.rollback()
                raise
