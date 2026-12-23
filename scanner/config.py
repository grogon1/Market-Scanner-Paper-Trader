"""Portable configuration; no deployment paths, credentials, or live broker settings."""
from dataclasses import dataclass
from pathlib import Path
import ipaddress
import json
import re
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    max_age_minutes: int = 60
    min_impact: int = 5
    min_credibility: int = 6
    starting_cash: float = 10000
    risk_per_trade: float = .005
    stop_pct: float = .03
    take_pct: float = .06
    max_position_pct: float = .10
    max_exposure: float = .50
    fee_rate: float = .001
    slippage: float = .001
    daily_loss_limit: float = .03
    min_notional: float = 10
    equity_assets: tuple[str, ...] = ("EXAMPLE",)
    rss_urls: tuple[str, ...] = ()
    max_hold_minutes: int = 120

    def __post_init__(self):
        if not (1 <= self.max_age_minutes <= 1440 and 1 <= self.max_hold_minutes <= 1440):
            raise ValueError("Invalid freshness or hold time")
        if not (1 <= self.min_impact <= 10 and 1 <= self.min_credibility <= 10):
            raise ValueError("Scores must be 1..10")
        for value in (self.risk_per_trade, self.stop_pct, self.take_pct, self.max_position_pct,
                      self.max_exposure, self.daily_loss_limit):
            if not 0 < value < 1:
                raise ValueError("Risk fractions must be between zero and one")
        for value in (self.fee_rate, self.slippage):
            if not 0 <= value < .1:
                raise ValueError("Invalid cost fraction")
        if not 0 < self.starting_cash <= 1e9 or not 0 < self.min_notional <= self.starting_cash:
            raise ValueError("Invalid starting cash or minimum")
        if len(self.equity_assets) > 500 or len(self.rss_urls) > 20:
            raise ValueError("Too many assets or sources")
        for asset in self.equity_assets:
            if not re.fullmatch(r"[A-Z][A-Z0-9._-]{0,15}", asset):
                raise ValueError("Invalid asset symbol")
        for url in self.rss_urls:
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.fragment or parts.query:
                raise ValueError("RSS sources must be credential-free HTTPS URLs without query or fragment")
            # Operator-controlled public DNS source names only.
            try:
                ipaddress.ip_address(parts.hostname)
            except ValueError:
                if "." not in parts.hostname or parts.hostname.endswith(".local"):
                    raise ValueError("Use a public HTTPS source domain")
            else:
                raise ValueError("Literal network addresses are not supported")


def load_settings(path: Path | None) -> Settings:
    if path is None:
        return Settings()
    raw = path.read_text(encoding="utf-8")
    try:
        values = json.loads(raw)
    except ValueError:
        try:
            import yaml
        except ModuleNotFoundError as e:
            raise ValueError("Install the YAML extra or use a JSON-compatible YAML configuration") from e
        values = yaml.safe_load(raw)
    if not isinstance(values, dict):
        raise ValueError("Expected configuration mapping")
    for key in ("equity_assets", "rss_urls"):
        if key in values:
            if not isinstance(values[key], list):
                raise ValueError(f"{key} must be a list")
            values[key] = tuple(values[key])
    return Settings(**values)
