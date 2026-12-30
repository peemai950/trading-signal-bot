"""M15 Trend-Pullback Confluence Strategy with automatic Entry Zone, SL, TP1, TP2."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from bot.config import AssetConfig
from bot.data_provider import Candle
from bot.indicators import atr, ema, macd, recent_swing_high, recent_swing_low, rsi


@dataclass
class TradeSignal:
    """Actionable trading signal with entry zone and risk/reward targets."""

    symbol: str
    display_name: str
    direction: str  # "BUY" or "SELL"
    timeframe: str
    price: float
    entry_start: float
    entry_end: float
    sl: float
    tp1: float
    tp2: float
    score: int
    rsi_value: float
    atr_value: float
    candle_timestamp: int
    decimals: int
    source: str
    reasons: List[str] = field(default_factory=list)


@dataclass
class MarketAnalysis:
    """Summary of current market condition for a symbol (with optional signal)."""

    symbol: str
    display_name: str
    price: float
    trend: str  # "UPTREND", "DOWNTREND", "SIDEWAYS"
    rsi_value: float
    atr_value: float
    ema20: float
    ema50: float
    ema200: float
    score: int
    source: str
    candle_timestamp: int
    decimals: int
    signal: Optional[TradeSignal] = None
    notes: List[str] = field(default_factory=list)


def _is_bullish_rejection(candle: Candle) -> bool:
    """Detect bullish pin bar / hammer or strong bullish close."""
    total_range = candle.high - candle.low
    if total_range <= 0:
        return False
    body = candle.close - candle.open
    lower_wick = min(candle.open, candle.close) - candle.low
    close_pos = (candle.close - candle.low) / total_range
    # Strong green candle closing near top OR long lower rejection wick
    return (body > 0 and close_pos >= 0.62) or (lower_wick >= 0.45 * total_range and close_pos >= 0.55)


def _is_bearish_rejection(candle: Candle) -> bool:
    """Detect bearish pin bar / shooting star or strong bearish close."""
    total_range = candle.high - candle.low
    if total_range <= 0:
        return False
    body = candle.open - candle.close
    upper_wick = candle.high - max(candle.open, candle.close)
    close_pos = (candle.high - candle.close) / total_range
    return (body > 0 and close_pos >= 0.62) or (upper_wick >= 0.45 * total_range and close_pos >= 0.55)


def _is_bullish_engulfing(prev: Candle, curr: Candle) -> bool:
    return (
        prev.close < prev.open
        and curr.close > curr.open
        and curr.close >= prev.open
        and curr.open <= prev.close
    )


def _is_bearish_engulfing(prev: Candle, curr: Candle) -> bool:
    return (
        prev.close > prev.open
        and curr.close < curr.open
        and curr.close <= prev.open
        and curr.open >= prev.close
    )


@dataclass
class IndicatorBundle:
    """Precomputed technical indicators aligned to a candle list."""

    ema20: List[Optional[float]]
    ema50: List[Optional[float]]
    ema200: List[Optional[float]]
    rsi14: List[Optional[float]]
    atr14: List[Optional[float]]
    macd_hist: List[Optional[float]]


def precompute_indicators(candles: List[Candle]) -> IndicatorBundle:
    """Precompute all indicators once in O(N) time."""
    closes = [c.close for c in candles]
    _, _, macd_hist = macd(closes, 12, 26, 9)
    return IndicatorBundle(
        ema20=ema(closes, 20),
        ema50=ema(closes, 50),
        ema200=ema(closes, 200),
        rsi14=rsi(closes, 14),
        atr14=atr(candles, 14),
        macd_hist=macd_hist,
    )


def analyze_m15(
    asset: AssetConfig,
    candles: List[Candle],
    source: str,
    min_score: int = 70,
    timeframe: str = "M15",
) -> Optional[MarketAnalysis]:
    """Analyze M15 candles and produce a MarketAnalysis + optional TradeSignal.

    Requires at least 205 candles so EMA 200 is fully stabilized.
    """
    if len(candles) < 205:
        return None
    bundle = precompute_indicators(candles)
    return evaluate_bar(
        asset=asset,
        candles=candles,
        bundle=bundle,
        i=len(candles) - 1,
        source=source,
        min_score=min_score,
        timeframe=timeframe,
    )


def evaluate_bar(
    asset: AssetConfig,
    candles: List[Candle],
    bundle: IndicatorBundle,
    i: int,
    source: str,
    min_score: int = 70,
    timeframe: str = "M15",
) -> Optional[MarketAnalysis]:
    """Evaluate the strategy at a specific bar index i using precomputed indicators."""
    if i < 204 or i >= len(candles):
        return None

    curr = candles[i]
    prev = candles[i - 1]
    prev2 = candles[i - 2]

    e20 = bundle.ema20[i]
    e50 = bundle.ema50[i]
    e200 = bundle.ema200[i]
    e50_prev = bundle.ema50[i - 4]
    rsi_curr = bundle.rsi14[i]
    rsi_prev = bundle.rsi14[i - 1]
    rsi_prev2 = bundle.rsi14[i - 2]
    atr_curr = bundle.atr14[i]
    hist_curr = bundle.macd_hist[i]
    hist_prev = bundle.macd_hist[i - 1]

    if None in (
        e20,
        e50,
        e200,
        e50_prev,
        rsi_curr,
        rsi_prev,
        rsi_prev2,
        atr_curr,
        hist_curr,
        hist_prev,
    ):
        return None

    if atr_curr <= 0:
        return None

    # Determine trend regime
    full_uptrend = e20 > e50 > e200 and curr.close > e200
    full_downtrend = e20 < e50 < e200 and curr.close < e200

    if full_uptrend:
        trend = "UPTREND"
    elif full_downtrend:
        trend = "DOWNTREND"
    else:
        trend = "SIDEWAYS"

    score = 0
    reasons: List[str] = []
    notes: List[str] = []
    direction: Optional[str] = None

    if trend == "UPTREND":
        direction = "BUY"

        # 1. Trend Alignment & Slope (max 30 pts)
        score += 22
        reasons.append("เทรนด์ขาขึ้นชัดเจน (EMA 20 > 50 > 200)")
        if e50 > e50_prev:
            score += 8
        else:
            notes.append("EMA 50 ยังไม่ชันขึ้นชัดเจน")

        # 2. Pullback to EMA 20–50 value zone + bounce (max 25 pts)
        recent_lows = [curr.low, prev.low, prev2.low]
        touched_zone = min(recent_lows) <= e20 + 0.35 * atr_curr
        held_above_e50 = min(recent_lows) >= e50 - 0.6 * atr_curr
        closed_above_e20 = curr.close > e20

        if touched_zone and held_above_e50 and closed_above_e20:
            score += 25
            reasons.append("ราคาย่อแตะโซน EMA 20–50 แล้วดีดกลับเหนือ EMA 20")
        elif touched_zone and curr.close > prev.close:
            score += 14
            reasons.append("ราคาทดสอบโซนแนวรับ EMA และเริ่มฟื้นตัว")
        else:
            notes.append("ยังไม่ได้จังหวะย่อแตะโซน EMA 20–50")

        # 3. RSI Momentum Pullback Filter (max 20 pts)
        rsi_turning_up = rsi_curr > rsi_prev
        rsi_in_sweet_spot = 40.0 <= rsi_curr <= 65.0
        rsi_dipped = min(rsi_prev, rsi_prev2) <= 55.0

        if rsi_turning_up and rsi_in_sweet_spot and rsi_dipped:
            score += 20
            reasons.append(f"RSI ({rsi_curr:.1f}) ย่อแล้วหักหัวขึ้น ไม่ Overbought")
        elif rsi_turning_up and rsi_curr < 68.0:
            score += 10
            reasons.append(f"RSI ({rsi_curr:.1f}) แรงซื้อกำลังเพิ่มขึ้น")
        elif rsi_curr >= 70.0:
            score -= 15
            notes.append(f"RSI สูงเกินไป ({rsi_curr:.1f}) เสี่ยงไล่ราคา")
        else:
            notes.append(f"RSI ({rsi_curr:.1f}) ยังไม่หักหัวขึ้น")

        # 4. MACD Momentum Confirmation (max 15 pts)
        if hist_curr > hist_prev and hist_curr > 0:
            score += 15
            reasons.append("MACD Momentum ฝั่งซื้อกำลังเร่งตัว")
        elif hist_curr > hist_prev:
            score += 10
            reasons.append("MACD Histogram เริ่มหักหัวขึ้น")
        else:
            notes.append("MACD ยังไม่หนุนฝั่งซื้อ")

        # 5. Price Action Candle Trigger (max 10 pts)
        if _is_bullish_engulfing(prev, curr):
            score += 10
            reasons.append("แท่งเทียน Bullish Engulfing กลืนกินขาขึ้น")
        elif _is_bullish_rejection(curr):
            score += 10
            reasons.append("แท่งเทียนปิดยืนยันแรงซื้อ / ปฏิเสธราคาด้านล่าง")
        else:
            notes.append("รอแท่งเทียนปิดยืนยันแรงซื้อชัดเจนกว่านี้")

    elif trend == "DOWNTREND":
        direction = "SELL"

        # 1. Trend Alignment & Slope (max 30 pts)
        score += 22
        reasons.append("เทรนด์ขาลงชัดเจน (EMA 20 < 50 < 200)")
        if e50 < e50_prev:
            score += 8
        else:
            notes.append("EMA 50 ยังไม่ลาดลงชัดเจน")

        # 2. Pullback to EMA 20–50 resistance zone + rejection (max 25 pts)
        recent_highs = [curr.high, prev.high, prev2.high]
        touched_zone = max(recent_highs) >= e20 - 0.35 * atr_curr
        held_below_e50 = max(recent_highs) <= e50 + 0.6 * atr_curr
        closed_below_e20 = curr.close < e20

        if touched_zone and held_below_e50 and closed_below_e20:
            score += 25
            reasons.append("ราคาเด้งแตะโซนต้าน EMA 20–50 แล้วถูกกดลงต่ำกว่า EMA 20")
        elif touched_zone and curr.close < prev.close:
            score += 14
            reasons.append("ราคาทดสอบโซนต้าน EMA และเริ่มอ่อนแรง")
        else:
            notes.append("ยังไม่ได้จังหวะเด้งแตะโซนต้าน EMA 20–50")

        # 3. RSI Momentum Pullback Filter (max 20 pts)
        rsi_turning_down = rsi_curr < rsi_prev
        rsi_in_sweet_spot = 35.0 <= rsi_curr <= 60.0
        rsi_bounced = max(rsi_prev, rsi_prev2) >= 45.0

        if rsi_turning_down and rsi_in_sweet_spot and rsi_bounced:
            score += 20
            reasons.append(f"RSI ({rsi_curr:.1f}) เด้งแล้วหักหัวลง ไม่ Oversold")
        elif rsi_turning_down and rsi_curr > 32.0:
            score += 10
            reasons.append(f"RSI ({rsi_curr:.1f}) แรงขายกำลังเพิ่มขึ้น")
        elif rsi_curr <= 30.0:
            score -= 15
            notes.append(f"RSI ต่ำเกินไป ({rsi_curr:.1f}) เสี่ยงขายก้นเหว")
        else:
            notes.append(f"RSI ({rsi_curr:.1f}) ยังไม่หักหัวลง")

        # 4. MACD Momentum Confirmation (max 15 pts)
        if hist_curr < hist_prev and hist_curr < 0:
            score += 15
            reasons.append("MACD Momentum ฝั่งขายกำลังเร่งตัว")
        elif hist_curr < hist_prev:
            score += 10
            reasons.append("MACD Histogram เริ่มหักหัวลง")
        else:
            notes.append("MACD ยังไม่หนุนฝั่งขาย")

        # 5. Price Action Candle Trigger (max 10 pts)
        if _is_bearish_engulfing(prev, curr):
            score += 10
            reasons.append("แท่งเทียน Bearish Engulfing กลืนกินขาลง")
        elif _is_bearish_rejection(curr):
            score += 10
            reasons.append("แท่งเทียนปิดยืนยันแรงขาย / ปฏิเสธราคาด้านบน")
        else:
            notes.append("รอแท่งเทียนปิดยืนยันแรงขายชัดเจนกว่านี้")
    else:
        notes.append("ตลาด Sideways (EMA 20/50/200 ยังไม่เรียงตัว)")

    score = max(0, min(100, score))

    signal: Optional[TradeSignal] = None
    if direction is not None and score >= min_score:
        # Must also have a real pullback/trigger rather than pure trend alignment alone
        if direction == "BUY":
            entry_start = curr.close
            entry_end = curr.close - 0.35 * atr_curr
            entry_mid = (entry_start + entry_end) / 2.0

            swing_lo = recent_swing_low(candles[:i], lookback=20, wing=2)
            raw_sl = swing_lo - 0.2 * atr_curr
            min_risk = 1.2 * atr_curr
            max_risk = 2.4 * atr_curr
            risk = max(min_risk, min(max_risk, entry_mid - raw_sl))
            sl = entry_mid - risk
            tp1 = entry_mid + 1.5 * risk
            tp2 = entry_mid + 2.5 * risk
        else:
            entry_start = curr.close
            entry_end = curr.close + 0.35 * atr_curr
            entry_mid = (entry_start + entry_end) / 2.0

            swing_hi = recent_swing_high(candles[:i], lookback=20, wing=2)
            raw_sl = swing_hi + 0.2 * atr_curr
            min_risk = 1.2 * atr_curr
            max_risk = 2.4 * atr_curr
            risk = max(min_risk, min(max_risk, raw_sl - entry_mid))
            sl = entry_mid + risk
            tp1 = entry_mid - 1.5 * risk
            tp2 = entry_mid - 2.5 * risk

        signal = TradeSignal(
            symbol=asset.code,
            display_name=asset.display_name,
            direction=direction,
            timeframe=timeframe,
            price=curr.close,
            entry_start=entry_start,
            entry_end=entry_end,
            sl=sl,
            tp1=tp1,
            tp2=tp2,
            score=score,
            rsi_value=rsi_curr,
            atr_value=atr_curr,
            candle_timestamp=curr.timestamp,
            decimals=asset.decimals,
            source=source,
            reasons=reasons,
        )

    return MarketAnalysis(
        symbol=asset.code,
        display_name=asset.display_name,
        price=curr.close,
        trend=trend,
        rsi_value=rsi_curr,
        atr_value=atr_curr,
        ema20=e20,
        ema50=e50,
        ema200=e200,
        score=score,
        source=source,
        candle_timestamp=curr.timestamp,
        decimals=asset.decimals,
        signal=signal,
        notes=notes,
    )
