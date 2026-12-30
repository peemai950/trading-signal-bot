"""Walk-forward M15 backtest simulator for verifying strategy behavior on recent data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from bot.config import AssetConfig
from bot.data_provider import Candle
from bot.strategy import evaluate_bar, precompute_indicators


@dataclass
class BacktestSummary:
    symbol: str
    candles_tested: int
    total_signals: int
    tp1_wins: int
    tp2_wins: int
    sl_losses: int
    open_trades: int
    win_rate_tp1: float
    net_r_tp1: float  # Assuming 100% exit at TP1 (+1.5R) vs SL (-1R)
    net_r_split: float  # Assuming 50% at TP1 (+1.5R) & 50% at TP2 (+2.5R), BE after TP1


def run_backtest(
    asset: AssetConfig,
    candles: List[Candle],
    source: str,
    min_score: int = 70,
    cooldown_bars: int = 4,
) -> BacktestSummary:
    """Simulate M15 signals sequentially with no look-ahead bias."""
    min_bars = 205
    if len(candles) <= min_bars + 5:
        return BacktestSummary(asset.code, len(candles), 0, 0, 0, 0, 0, 0.0, 0.0, 0.0)

    bundle = precompute_indicators(candles)

    total_signals = 0
    tp1_wins = 0
    tp2_wins = 0
    sl_losses = 0
    open_trades = 0
    net_r_tp1 = 0.0
    net_r_split = 0.0

    last_signal_bar = -999

    for idx in range(min_bars, len(candles) - 1):
        if idx - last_signal_bar < cooldown_bars:
            continue

        analysis = evaluate_bar(
            asset=asset,
            candles=candles,
            bundle=bundle,
            i=idx,
            source=source,
            min_score=min_score,
        )
        if not analysis or not analysis.signal:
            continue

        sig = analysis.signal
        total_signals += 1
        last_signal_bar = idx

        # Simulate outcome over future candles (up to 48 bars = 12 hours max hold)
        hit_tp1 = False
        hit_tp2 = False
        hit_sl = False

        for future in candles[idx + 1 : min(len(candles), idx + 49)]:
            if sig.direction == "BUY":
                # Conservative ordering: check SL before TP if both touched in same candle
                if not hit_tp1 and future.low <= sig.sl:
                    hit_sl = True
                    break
                if future.high >= sig.tp1:
                    hit_tp1 = True
                if future.high >= sig.tp2:
                    hit_tp2 = True
                    break
                if hit_tp1 and future.low <= sig.price:
                    # Breakeven stop on second half after TP1 hit
                    break
            else:
                if not hit_tp1 and future.high >= sig.sl:
                    hit_sl = True
                    break
                if future.low <= sig.tp1:
                    hit_tp1 = True
                if future.low <= sig.tp2:
                    hit_tp2 = True
                    break
                if hit_tp1 and future.high >= sig.price:
                    break

        if hit_tp2:
            tp1_wins += 1
            tp2_wins += 1
            net_r_tp1 += 1.5
            net_r_split += 2.0  # 0.5 * 1.5R + 0.5 * 2.5R
        elif hit_tp1:
            tp1_wins += 1
            net_r_tp1 += 1.5
            net_r_split += 0.75  # 0.5 * 1.5R + 0.5 * 0R (BE)
        elif hit_sl:
            sl_losses += 1
            net_r_tp1 -= 1.0
            net_r_split -= 1.0
        else:
            open_trades += 1

    decided = tp1_wins + sl_losses
    win_rate = (tp1_wins / decided * 100.0) if decided > 0 else 0.0

    return BacktestSummary(
        symbol=asset.code,
        candles_tested=len(candles) - min_bars,
        total_signals=total_signals,
        tp1_wins=tp1_wins,
        tp2_wins=tp2_wins,
        sl_losses=sl_losses,
        open_trades=open_trades,
        win_rate_tp1=win_rate,
        net_r_tp1=net_r_tp1,
        net_r_split=net_r_split,
    )
