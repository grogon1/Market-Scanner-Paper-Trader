"""Portable adaptations of the original paper sizing, stop, dedupe, fee/FX and loss-limit tests."""
import unittest
from trader.logic import (exit_reason,loss_limit_hit,position_action,protective_prices,
                          score_scale,size_notional,trade_pnl,usd_to_eur,us_equity_open)
from datetime import datetime,timezone


class PaperMathTests(unittest.TestCase):
    def size(self,impact,credibility,stop=.10):
        return size_notional(equity=1000,cash=1000,exposure=0,risk_per_trade=.02,stop_pct=stop,
            scale=score_scale(impact,credibility,floor=.5,ceil=1.0),max_position_pct=.25,
            max_total_exposure=.8,fee_rate=.001,min_notional=10)
    def test_size_scales_with_scores_and_caps_at_position_limit(self):
        self.assertEqual(self.size(10,10),(200.0,"ok"))
        self.assertEqual(self.size(1,1)[0],100.0)
        self.assertEqual(self.size(10,10,.015),(250.0,"ok"))
    def test_stop_take_and_exit_reasons(self):
        stop,take=protective_prices("LONG",100,.015,.03)
        self.assertEqual((stop,take),(98.5,103))
        self.assertEqual(exit_reason("LONG",98.4,stop,take,expired=False,trailing=False,initial_stop=stop),"Stop-Loss")
        self.assertEqual(exit_reason("LONG",103.1,stop,take,expired=False,trailing=False,initial_stop=stop),"Take-Profit")
        stop,take=protective_prices("SHORT",100,.015,.03)
        self.assertEqual(exit_reason("SHORT",96.9,stop,take,expired=False,trailing=False,initial_stop=stop),"Take-Profit")
        self.assertEqual(exit_reason("SHORT",100,stop,take,expired=True,trailing=False,initial_stop=stop),"Time limit")
    def test_dedupe_action_original_helper(self):
        self.assertEqual(position_action(has_open=False,alert_kind="alert"),"open")
        self.assertEqual(position_action(has_open=True,alert_kind="alert"),"duplicate")
        # The original helper supports add; the public engine intentionally suppresses a second fill.
        self.assertEqual(position_action(has_open=True,alert_kind="upgrade"),"add")
    def test_pnl_includes_both_fees_and_fx(self):
        self.assertAlmostEqual(trade_pnl(direction="LONG",entry=100,exit_price=103,qty=2,fee_rate=.001),6-.2-.206)
        self.assertAlmostEqual(trade_pnl(direction="SHORT",entry=100,exit_price=97,qty=2,fee_rate=.001),6-.2-.194)
        self.assertEqual(usd_to_eur(100,.92),92)
    def test_daily_loss_limit(self):
        self.assertTrue(loss_limit_hit(1000,940,.05))
        self.assertFalse(loss_limit_hit(1000,960,.05))
    def test_equity_market_hours(self):
        self.assertTrue(us_equity_open(datetime(2024,1,8,15,0,tzinfo=timezone.utc)))
        self.assertFalse(us_equity_open(datetime(2024,1,6,15,0,tzinfo=timezone.utc)))
        self.assertFalse(us_equity_open(datetime(2024,1,8,23,0,tzinfo=timezone.utc)))
