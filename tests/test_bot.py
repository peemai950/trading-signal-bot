"""Unit tests for M15 indicators, strategy signal generation, and Telegram formatter."""

from __future__ import annotations

import unittest

from bot.config import DEFAULT_ASSETS
from bot.data_provider import Candle
from bot.indicators import atr, ema, macd, rsi
from bot.notifier import format_signal_message, record_alert, should_send_alert
from bot.strategy import analyze_m15


def _build_uptrend_pullback_candles() -> list[Candle]:
    """Synthesize 230 M15 candles in a realistic uptrend with an EMA pullback & bounce."""
    candles: list[Candle] = []
    price = 3400.0
    ts = 1_760_000_000

    # 216 bars oscillating uptrend so EMA 20 > EMA 50 > EMA 200 without extreme RSI
    pattern = [1.8, -1.0, 1.5, -0.9, 1.2, -0.8]
    for i in range(216):
        step = pattern[i % len(pattern)]
        o = price
        c = price + step
        h = max(o, c) + 0.7
        l = min(o, c) - 0.7
        candles.append(Candle(timestamp=ts + i * 900, open=o, high=h, low=l, close=c))
        price = c

    # 6-bar pullback down to touch EMA 20–50 zone (bringing RSI down to ~45)
    pullbacks = [-1.8, -2.0, -1.6, -1.4, -1.1, -0.7]
    for j, delta in enumerate(pullbacks):
        idx = 216 + j
        o = price
        c = price + delta
        h = max(o, c) + 0.4
        l = min(o, c) - 0.6
        candles.append(Candle(timestamp=ts + idx * 900, open=o, high=h, low=l, close=c))
        price = c

    # 2-bar bullish recovery & engulfing/rejection close back above EMA 20
    for j, delta in enumerate([2.5, 4.2]):
        idx = 222 + j
        o = price
        c = price + delta
        h = c + 0.3
        l = o - 1.6
        candles.append(Candle(timestamp=ts + idx * 900, open=o, high=h, low=l, close=c))
        price = c

    return candles


class TestTradingBot(unittest.TestCase):
    def test_indicators_basic(self) -> None:
        vals = [float(i) for i in range(1, 60)]
        e20 = ema(vals, 20)
        self.assertIsNone(e20[18])
        self.assertIsNotNone(e20[19])
        self.assertGreater(e20[-1], e20[19])

        r = rsi(vals, 14)
        self.assertIsNotNone(r[-1])
        self.assertGreater(r[-1], 90.0)

        m_line, s_line, hist = macd(vals)
        self.assertIsNotNone(hist[-1])

    def test_atr_positive(self) -> None:
        candles = _build_uptrend_pullback_candles()
        a = atr(candles, 14)
        self.assertIsNotNone(a[-1])
        self.assertGreater(a[-1], 0.0)

    def test_uptrend_pullback_generates_buy_signal(self) -> None:
        candles = _build_uptrend_pullback_candles()
        asset = DEFAULT_ASSETS["XAUUSD"]
        analysis = analyze_m15(asset, candles, source="UnitTest", min_score=70)
        self.assertIsNotNone(analysis)
        self.assertEqual(analysis.trend, "UPTREND")
        self.assertIsNotNone(analysis.signal)

        sig = analysis.signal
        self.assertEqual(sig.direction, "BUY")
        self.assertGreaterEqual(sig.score, 70)
        self.assertLess(sig.sl, sig.entry_end)
        self.assertLess(sig.entry_end, sig.entry_start)
        self.assertGreater(sig.tp1, sig.entry_start)
        self.assertGreater(sig.tp2, sig.tp1)

        msg = format_signal_message(sig)
        self.assertIn("ซื้อ (BUY) ทองคำ XAUUSD · M15", msg)
        self.assertIn("โซนเข้า:", msg)
        self.assertIn("ตัดขาดทุน (SL):", msg)
        self.assertIn("เป้า 1 (TP1):", msg)
        self.assertIn("เป้า 2 (TP2):", msg)
        self.assertIn("ความมั่นใจ:", msg)

    def test_cooldown_prevents_duplicates(self) -> None:
        candles = _build_uptrend_pullback_candles()
        analysis = analyze_m15(DEFAULT_ASSETS["XAUUSD"], candles, source="UnitTest", min_score=70)
        sig = analysis.signal
        self.assertIsNotNone(sig)

        state: dict = {}
        self.assertTrue(should_send_alert(state, sig, cooldown_minutes=60))
        record_alert(state, sig)
        self.assertFalse(should_send_alert(state, sig, cooldown_minutes=60))


if __name__ == "__main__":
    unittest.main()
