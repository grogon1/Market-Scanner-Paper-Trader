"""Simulated collateral account. It cannot place orders at any broker."""
from datetime import datetime, timedelta, timezone
import math
from scanner.config import Settings
from scanner.storage import Store
from trader.logic import (score_scale, size_notional, slipped_price, protective_prices,
                          trade_pnl, loss_limit_hit, us_equity_open)


class PaperTrader:
    def __init__(self, store: Store, settings: Settings):
        self.store,self.settings=store,settings
        with store.transaction() as db:
            db.execute("INSERT OR IGNORE INTO account VALUES (1,?,NULL,?)",
                       (settings.starting_cash,settings.starting_cash)).close()

    @staticmethod
    def _equity(db):
        cash=db.execute("SELECT cash FROM account WHERE id=1").fetchone()[0]
        equity=cash
        for p in db.execute("SELECT * FROM positions WHERE closed_at IS NULL").fetchall():
            gain=(p["mark"]-p["entry"])*p["qty"]
            equity+=p["notional"]+(gain if p["direction"]=="LONG" else -gain)
        return cash,equity

    def _mark(self,db,quotes,now):
        s=self.settings
        for p in db.execute("SELECT * FROM positions WHERE closed_at IS NULL").fetchall():
            mark=quotes.get(p["asset"])
            if mark is None:
                continue
            if type(mark) not in (int,float) or not math.isfinite(mark) or mark<=0:
                raise ValueError("Invalid paper quote")
            db.execute("UPDATE positions SET mark=? WHERE id=?",(mark,p["id"])).close()
            closed_market=p["asset"] in s.equity_assets and not us_equity_open(now)
            if closed_market:
                continue
            long=p["direction"]=="LONG"
            stop=mark<=p["stop"] if long else mark>=p["stop"]
            take=mark>=p["take"] if long else mark<=p["take"]
            expiry=now-datetime.fromisoformat(p["opened_at"])>=timedelta(minutes=s.max_hold_minutes)
            if not (stop or take or expiry):
                continue
            reason="stop" if stop else "take" if take else "time_limit"
            price=slipped_price(mark,p["direction"],"exit",s.slippage)
            pnl=trade_pnl(direction=p["direction"],entry=p["entry"],exit_price=price,qty=p["qty"],fee_rate=s.fee_rate)
            db.execute("UPDATE positions SET closed_at=?,exit=?,pnl=?,reason=? WHERE id=?",
                       (now.isoformat(),price,pnl,reason,p["id"])).close()
            # Entry cost was already paid when collateral was reserved.
            db.execute("UPDATE account SET cash=cash+? WHERE id=1",
                       (p["notional"]+pnl+p["entry_fee"],)).close()

    def step(self, quotes, *, now=None):
        """Atomically mark, settle, claim pending events and record decisions. No real API."""
        now=now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Use timezone-aware evaluation times")
        s=self.settings
        for symbol,price in quotes.items():
            if type(price) not in (int,float) or not math.isfinite(price) or price<=0:
                raise ValueError("Invalid paper quote")
        decisions=[]
        with self.store.transaction() as db:
            # Snapshot at the start of the UTC day, before applying the first new mark.
            cash,equity=self._equity(db)
            acct=db.execute("SELECT * FROM account WHERE id=1").fetchone()
            day=now.astimezone(timezone.utc).date().isoformat()
            if acct["day"]!=day:
                db.execute("UPDATE account SET day=?,day_start_equity=? WHERE id=1",(day,equity)).close()
            self._mark(db,quotes,now)
            day_start=db.execute("SELECT day_start_equity FROM account WHERE id=1").fetchone()[0]
            for e in db.execute("SELECT * FROM events WHERE consumed=0 ORDER BY created_at,CASE kind WHEN 'alert' THEN 0 ELSE 1 END,id").fetchall():
                # WATCHLIST does not require a quote; no order is ever attempted.
                reason=None
                age=now-datetime.fromisoformat(e["created_at"])
                if age<timedelta(0):
                    continue
                if e["direction"]=="WATCHLIST":
                    reason="watchlist"
                elif age>timedelta(minutes=s.max_age_minutes):
                    reason="expired_signal"
                elif e["asset"] not in quotes or (e["asset"] in s.equity_assets and not us_equity_open(now)):
                    continue
                elif db.execute("SELECT 1 FROM positions WHERE topic=?",(e["topic"],)).fetchone():
                    reason="duplicate_topic"
                elif db.execute("SELECT 1 FROM positions WHERE asset=? AND closed_at IS NULL",(e["asset"],)).fetchone():
                    reason="asset_already_open"
                else:
                    cash,equity=self._equity(db)
                    if loss_limit_hit(day_start,equity,s.daily_loss_limit):
                        reason="daily_loss_limit"
                    else:
                        exposure=db.execute("SELECT COALESCE(SUM(notional),0) FROM positions WHERE closed_at IS NULL").fetchone()[0]
                        scale=score_scale(e["impact"],e["credibility"],floor=.5,ceil=1)
                        notional,why=size_notional(equity=equity,cash=cash,exposure=exposure,risk_per_trade=s.risk_per_trade,
                            stop_pct=s.stop_pct,scale=scale,max_position_pct=s.max_position_pct,
                            max_total_exposure=s.max_exposure,fee_rate=s.fee_rate,min_notional=s.min_notional)
                        if notional<=0:
                            reason=why
                        else:
                            direction=e["direction"]
                            entry=slipped_price(quotes[e["asset"]],direction,"entry",s.slippage)
                            stop,take=protective_prices(direction,entry,s.stop_pct,s.take_pct)
                            fee=notional*s.fee_rate
                            db.execute("INSERT INTO positions(event_id,topic,asset,direction,notional,qty,entry,stop,take,entry_fee,opened_at,mark) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                       (e["id"],e["topic"],e["asset"],direction,notional,notional/entry,entry,stop,take,fee,
                                        now.isoformat(),quotes[e["asset"]])).close()
                            db.execute("UPDATE account SET cash=cash-? WHERE id=1",(notional+fee,)).close()
                            reason="opened"
                db.execute("INSERT INTO trade_events VALUES (?,?)",(e["id"],reason)).close()
                db.execute("UPDATE events SET consumed=1 WHERE id=?",(e["id"],)).close()
                decisions.append((e["id"],reason))
            cash,equity=self._equity(db)
            db.execute("INSERT INTO curve VALUES (?,?) ON CONFLICT(ts) DO UPDATE SET equity=excluded.equity",
                       (now.isoformat(),equity)).close()
        return decisions

    def snapshot(self):
        with self.store.transaction(write=False) as db:
            cash,equity=self._equity(db)
            rows=lambda sql:[dict(r) for r in db.execute(sql).fetchall()]
            return {"paper_only":True,"cash":cash,"equity":equity,
              "events":rows("SELECT e.id,e.kind,e.status,e.title,e.asset,e.direction,e.source,e.created_at,t.reason FROM events e LEFT JOIN trade_events t ON e.id=t.event_id ORDER BY created_at DESC,id LIMIT 100"),
              "positions":rows("SELECT * FROM positions WHERE closed_at IS NULL ORDER BY id"),
              "trades":rows("SELECT * FROM positions WHERE closed_at IS NOT NULL ORDER BY id DESC LIMIT 100"),
              "curve":rows("SELECT * FROM (SELECT * FROM curve ORDER BY ts DESC LIMIT 240) ORDER BY ts")}
