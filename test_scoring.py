import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from day_trade_101 import ET, FIELDS, WEIGHTS, bars, gate, history, model


class Scoring(unittest.TestCase):
    def setUp(self):
        starts = pd.date_range("2026-12-08 09:30", periods=3, freq="D", tz=ET)
        self.hours = pd.DataFrame(dict(market_open=starts, market_close=starts + pd.Timedelta(hours=1)))
        self.clock = starts[-1] + pd.Timedelta(minutes=40, seconds=30)
        index = starts.repeat(60) + pd.to_timedelta(list(range(60))*3, unit="min")
        price = 100 + np.sin(np.arange(len(index)))
        self.raw = pd.DataFrame(dict(zip(FIELDS, [price]*4+[100.])), index=index)

    def run_model(self, raw):
        return model(bars(raw, self.hours, self.clock))

    def test_completed_only_and_history(self):
        d = self.run_model(self.raw)
        self.assertEqual(d.index[-1], self.raw.index[159])
        pd.testing.assert_frame_equal(d, self.run_model(self.raw.iloc[:160]))
        self.assertTrue(d.iloc[120][["RSI","MACD","Signal"]].notna().all())
        self.assertEqual(d.iloc[120].VWAP, d.iloc[120].Close)
        self.assertTrue(np.isfinite(d.Score.iloc[135]))
        self.assertAlmostEqual(d.Score.iloc[-1], sum(d[k].iloc[-1]*w for k,w in WEIGHTS.items()))

    def test_gaps_and_zero_volume(self):
        raw = self.raw.drop(self.raw.index[[125, 158]])
        raw.loc[self.raw.index[159], "Volume"] = 0
        d = self.run_model(raw)
        self.assertTrue(d.iloc[158][FIELDS].isna().all())
        self.assertTrue(pd.isna(d.Volume.iloc[159]))
        self.assertAlmostEqual(d.VWAP.iloc[159], d.Close.iloc[120:158].mean())
        last = d.iloc[-1]
        self.assertTrue(pd.isna(last.RVOL))
        self.assertTrue(np.isfinite(last.RSI))
        self.assertTrue(pd.isna(last.Momentum))
        self.assertAlmostEqual(last.Score, .30*last["VWAP gap"] + .15*last.Trend)
        self.assertTrue(np.isfinite(d.Score.iloc[157]))
        self.raw.loc[self.raw.index[159], "Volume"] = 0
        last = self.run_model(self.raw).iloc[-1]
        self.assertAlmostEqual(last.Score, .35*last.Momentum + .30*last["VWAP gap"] + .15*last.Trend)

    def test_independent_and_stale(self):
        d = self.run_model(self.raw.iloc[120:])
        self.assertTrue(pd.isna(d.Score.iloc[8]))
        self.assertTrue(pd.isna(d.Trend.iloc[-1]))
        self.assertTrue(pd.isna(d.RVOL.iloc[-1]))
        self.assertTrue(np.isfinite(d.Score.iloc[-1]))
        self.assertIsNone(gate(self.hours,self.clock,d.index[-1],d.iloc[-1]))
        self.assertEqual(gate(self.hours,self.clock,d.index[-2],d.iloc[-2]), "Stale data")

    def test_cache_never_promotes_partial_minute(self):
        with patch("day_trade_101.yf.Ticker") as ticker:
            ticker.return_value.history.return_value = self.raw
            snapshot = history("TEST", self.clock.floor("min"))
            refreshed = history("TEST", self.clock.floor("min") + pd.Timedelta(minutes=1))
            self.assertEqual(refreshed.index[-1], self.raw.index[160])
        later = self.clock + pd.Timedelta(minutes=1)
        d = model(bars(snapshot, self.hours, later))
        stamp = d.Close.last_valid_index()
        self.assertEqual(stamp, self.raw.index[159])
        self.assertEqual(gate(self.hours, later, stamp, d.loc[stamp]), "Stale data")

    def test_partial_score_with_only_momentum(self):
        raw = self.raw.iloc[120:].copy()
        raw["Volume"] = np.nan
        d = self.run_model(raw)
        last = d.iloc[-1]
        self.assertTrue(d[["Volume", "VWAP", "RVOL"]].isna().all().all())
        self.assertAlmostEqual(last.Score, .35 * last.Momentum)
        self.assertTrue(pd.isna(d.Score.iloc[14]))
        self.assertTrue(pd.isna(d.RSI.iloc[13]))
        self.assertTrue(np.isfinite(d.RSI.iloc[14]))
        self.assertTrue(pd.isna(d.MACD.iloc[24]))
        self.assertTrue(np.isfinite(d.MACD.iloc[25]))
        self.assertTrue(pd.isna(d.Signal.iloc[32]))
        self.assertTrue(np.isfinite(d.Signal.iloc[33]))

    def test_sparse_recent_prices_disable_score(self):
        raw = self.raw.drop(self.raw.index[146:151])
        last = self.run_model(raw).iloc[-1]
        self.assertTrue(np.isfinite(last.Momentum))
        self.assertTrue(pd.isna(last.Score))
