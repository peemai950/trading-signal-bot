"""Pure-Python technical indicators (EMA, RSI, ATR, MACD, Swing Levels)."""

from __future__ import annotations

from typing import List, Optional, Tuple

from bot.data_provider import Candle


def ema(values: List[float], period: int) -> List[Optional[float]]:
    """Calculate Exponential Moving Average seeded with an initial SMA."""
    n = len(values)
    result: List[Optional[float]] = [None] * n
    if period <= 0 or n < period:
        return result

    sma = sum(values[:period]) / period
    result[period - 1] = sma
    k = 2.0 / (period + 1)
    prev = sma
    for i in range(period, n):
        curr = (values[i] - prev) * k + prev
        result[i] = curr
        prev = curr
    return result


def rsi(closes: List[float], period: int = 14) -> List[Optional[float]]:
    """Calculate Wilder's Relative Strength Index (RSI)."""
    n = len(closes)
    result: List[Optional[float]] = [None] * n
    if period <= 0 or n <= period:
        return result

    gains: List[float] = []
    losses: List[float] = []
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    result[period] = 100.0 if avg_loss == 0 else 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))

    for i in range(period + 1, n):
        delta = closes[i] - closes[i - 1]
        gain = max(delta, 0.0)
        loss = max(-delta, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            result[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            result[i] = 100.0 - (100.0 / (1.0 + rs))
    return result


def atr(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    """Calculate Wilder's Average True Range (ATR)."""
    n = len(candles)
    result: List[Optional[float]] = [None] * n
    if period <= 0 or n <= period:
        return result

    trs: List[float] = [candles[0].high - candles[0].low]
    for i in range(1, n):
        prev_close = candles[i - 1].close
        tr = max(
            candles[i].high - candles[i].low,
            abs(candles[i].high - prev_close),
            abs(candles[i].low - prev_close),
        )
        trs.append(tr)

    first_atr = sum(trs[1 : period + 1]) / period
    result[period] = first_atr
    prev_atr = first_atr
    for i in range(period + 1, n):
        curr = (prev_atr * (period - 1) + trs[i]) / period
        result[i] = curr
        prev_atr = curr
    return result


def macd(
    closes: List[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    """Calculate MACD line, signal line, and histogram."""
    n = len(closes)
    ema_fast = ema(closes, fast)
    ema_slow = ema(closes, slow)

    macd_line: List[Optional[float]] = [None] * n
    valid_macd_values: List[float] = []
    valid_indices: List[int] = []
    for i in range(n):
        if ema_fast[i] is not None and ema_slow[i] is not None:
            val = ema_fast[i] - ema_slow[i]
            macd_line[i] = val
            valid_macd_values.append(val)
            valid_indices.append(i)

    signal_line: List[Optional[float]] = [None] * n
    histogram: List[Optional[float]] = [None] * n
    sig_vals = ema(valid_macd_values, signal)
    for idx, sig_v in zip(valid_indices, sig_vals):
        if sig_v is not None and macd_line[idx] is not None:
            signal_line[idx] = sig_v
            histogram[idx] = macd_line[idx] - sig_v

    return macd_line, signal_line, histogram


def recent_swing_low(candles: List[Candle], lookback: int = 24, wing: int = 2) -> float:
    """Find the most recent swing low within the lookback window (fallback to window min)."""
    window = candles[-lookback:] if len(candles) >= lookback else candles
    if len(window) < 2 * wing + 1:
        return min(c.low for c in window)

    # Search backwards for the latest confirmed pivot low
    for i in range(len(window) - 1 - wing, wing - 1, -1):
        low_i = window[i].low
        if all(low_i <= window[i - w].low for w in range(1, wing + 1)) and all(
            low_i <= window[i + w].low for w in range(1, wing + 1)
        ):
            return low_i
    return min(c.low for c in window[-10:])


def recent_swing_high(candles: List[Candle], lookback: int = 24, wing: int = 2) -> float:
    """Find the most recent swing high within the lookback window (fallback to window max)."""
    window = candles[-lookback:] if len(candles) >= lookback else candles
    if len(window) < 2 * wing + 1:
        return max(c.high for c in window)

    for i in range(len(window) - 1 - wing, wing - 1, -1):
        high_i = window[i].high
        if all(high_i >= window[i - w].high for w in range(1, wing + 1)) and all(
            high_i >= window[i + w].high for w in range(1, wing + 1)
        ):
            return high_i
    return max(c.high for c in window[-10:])
