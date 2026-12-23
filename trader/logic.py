"""Pure sizing, stops, PnL, FX, session and session rules."""

from __future__ import annotations

import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

def score_scale(impact: int, credibility: int, *, floor: float, ceil: float) -> float:
    """Map the average of the two 1–10 scores onto [floor, ceil]."""
    average = (max(1, min(10, impact)) + max(1, min(10, credibility))) / 2
    weight = (average - 1) / 9
    return floor + weight * (ceil - floor)


def size_notional(
    *,
    equity: float,
    cash: float,
    exposure: float,
    risk_per_trade: float,
    stop_pct: float,
    scale: float,
    max_position_pct: float,
    max_total_exposure: float,
    fee_rate: float,
    min_notional: float,
) -> tuple[float, str]:
    """EUR notional so a stop-out costs about risk_per_trade * scale of equity."""
    if equity <= 0 or cash <= 0 or stop_pct <= 0:
        return 0.0, "Insufficient equity"
    risk_budget = equity * risk_per_trade * scale
    raw = risk_budget / stop_pct
    position_cap = equity * max_position_pct
    exposure_room = equity * max_total_exposure - exposure
    affordable = cash / (1 + fee_rate)
    notional = min(raw, position_cap, exposure_room, affordable)
    notional = int(notional * 100) / 100
    if exposure_room <= min_notional:
        return 0.0, "Exposure cap reached"
    if affordable < min_notional:
        return 0.0, "Insufficient cash"
    if notional < min_notional:
        return 0.0, "Below minimum notional"
    return notional, "ok"


def slipped_price(mid: float, direction: str, side: str, slippage: float) -> float:
    """LONG buys higher and sells lower. SHORT sells lower and buys higher."""
    long_side = direction.upper() == "LONG"
    if side == "entry":
        factor = 1 + slippage if long_side else 1 - slippage
    else:
        factor = 1 - slippage if long_side else 1 + slippage
    return mid * factor


def volatility_stop_pct(atr: float | None, *, multiple: float, floor: float, cap: float, fallback: float) -> float:
    """ATR multiple, clamped. A zero multiple keeps the fixed fallback."""
    if multiple <= 0 or atr is None or atr <= 0:
        return fallback
    return min(cap, max(floor, atr * multiple))


def protective_prices(direction: str, entry: float, stop_pct: float, take_pct: float) -> tuple[float, float]:
    if direction.upper() == "LONG":
        return entry * (1 - stop_pct), entry * (1 + take_pct)
    return entry * (1 + stop_pct), entry * (1 - take_pct)


def trail_stop(direction: str, mark: float, entry: float, stop: float, trail_pct: float) -> float:
    """Ratchet the stop only after the trade is in profit."""
    if direction.upper() == "LONG":
        if mark <= entry:
            return stop
        return max(stop, mark * (1 - trail_pct))
    if mark >= entry:
        return stop
    return min(stop, mark * (1 + trail_pct))


def update_trailing_extremes(
    direction: str,
    mark: float,
    highest_price: float | None,
    lowest_price: float | None,
) -> tuple[float | None, float | None]:
    """Track highest (LONG) or lowest (SHORT) price observed since trailing activation."""
    if mark <= 0 or not math.isfinite(mark):
        return highest_price, lowest_price
    if direction.upper() == "LONG":
        new_high = mark if highest_price is None else max(float(highest_price), mark)
        return new_high, lowest_price
    new_low = mark if lowest_price is None else min(float(lowest_price), mark)
    return highest_price, new_low


def trailing_stop_hit(
    direction: str,
    mark: float,
    *,
    highest_price: float | None,
    lowest_price: float | None,
    trailing_stop_pct: float | None,
) -> bool:
    """True when mark retraces by trailing_stop_pct (fraction, e.g. 0.02 = 2%) from extreme."""
    if trailing_stop_pct is None or trailing_stop_pct <= 0 or mark <= 0 or not math.isfinite(mark):
        return False
    if direction.upper() == "LONG":
        if highest_price is None or highest_price <= 0:
            return False
        return mark <= float(highest_price) * (1 - float(trailing_stop_pct))
    if lowest_price is None or lowest_price <= 0:
        return False
    return mark >= float(lowest_price) * (1 + float(trailing_stop_pct))


def tighten_stop(
    direction: str,
    current_stop: float,
    new_stop: float,
    *,
    mark: float | None = None,
) -> float:
    """Tighten stop-loss closer to mark; never worsen/widen an existing stop."""
    if new_stop <= 0 or not math.isfinite(new_stop):
        return current_stop
    if direction.upper() == "LONG":
        if mark is not None and mark > 0 and new_stop >= mark:
            return current_stop
        return max(current_stop, new_stop)
    if mark is not None and mark > 0 and new_stop <= mark:
        return current_stop
    return min(current_stop, new_stop)


def exit_reason(
    direction: str,
    mark: float,
    stop: float,
    take: float,
    *,
    expired: bool,
    trailing: bool,
    initial_stop: float,
    trailing_stop_pct: float | None = None,
    highest_price: float | None = None,
    lowest_price: float | None = None,
) -> str | None:
    if trailing_stop_hit(
        direction,
        mark,
        highest_price=highest_price,
        lowest_price=lowest_price,
        trailing_stop_pct=trailing_stop_pct,
    ):
        return "TRAILING_STOP"
    hit_stop = mark <= stop if direction.upper() == "LONG" else mark >= stop
    hit_take = mark >= take if direction.upper() == "LONG" else mark <= take
    if hit_stop:
        moved = abs(stop - initial_stop) > 1e-9
        if trailing and moved:
            return "Trailing-Stop"
        return "Stop-Loss"
    if hit_take:
        return "Take-Profit"
    if expired:
        return "Time limit"
    return None


def trade_pnl(*, direction: str, entry: float, exit_price: float, qty: float, fee_rate: float) -> float:
    entry_fee = entry * qty * fee_rate
    exit_fee = exit_price * qty * fee_rate
    if direction.upper() == "LONG":
        gross = (exit_price - entry) * qty
    else:
        gross = (entry - exit_price) * qty
    return gross - entry_fee - exit_fee


def usd_to_eur(amount_usd: float, eur_per_usd: float) -> float:
    return amount_usd * eur_per_usd


def loss_limit_hit(day_start_equity: float, equity_now: float, limit_pct: float) -> bool:
    if day_start_equity <= 0 or limit_pct <= 0:
        return False
    return (equity_now - day_start_equity) <= -(abs(day_start_equity) * limit_pct)


def us_equity_open(now: datetime, timezone_name: str = "America/New_York") -> bool:
    local = now.astimezone(ZoneInfo(timezone_name))
    if local.weekday() >= 5:
        return False
    start = time(9, 30)
    end = time(16, 0)
    return start <= local.time() < end


def position_action(*, has_open: bool, alert_kind: str) -> str:
    if not has_open:
        return "open"
    if alert_kind == "upgrade":
        return "add"
    return "duplicate"


def asset_entry_conflict(
    *,
    direction: str,
    open_for_asset: list[dict],
    same_topic_open: bool,
    alert_kind: str,
    max_positions_per_asset: int = 1,
) -> str | None:
    """Prevent simultaneous LONG+SHORT or excessive concentration on the same asset."""
    wanted = direction.upper()
    if any(str(pos.get("direction") or "").upper() != wanted for pos in open_for_asset):
        return "opposite_position_open"
    if same_topic_open and alert_kind == "upgrade":
        return None
    if max_positions_per_asset > 0 and len(open_for_asset) >= max_positions_per_asset:
        return "max_positions_per_asset"
    return None


def horizon_key(horizon: str) -> str:
    if "swing" in (horizon or "").lower():
        return "swing"
    return "scalp"
